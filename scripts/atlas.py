#!/usr/bin/env python3
"""Local, deterministic Whisper corpus preparation and extraction validation.

No inference: the index preserves canonical text and indexes it verbatim. The
canonical source's diagnostic/discarded ASR records remain metadata, not segments.
Run `atlas.py --help`; all paths in extraction artifacts are relative to atlas/.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import os
import re
from pathlib import Path
import shutil
import sqlite3
import tempfile

PROJECT = Path(__file__).resolve().parent.parent
DEFAULT_ATLAS = PROJECT / 'atlas'
SCHEMA_VERSION = 1
OWNED_SIZE = 200
CONTEXT_SIZE = 25


def canonical_sources():
    root = Path('/Users/sergio/Downloads')
    return [(i, root / 'Weakest Beast Tamer - Parts 01-10' / f'Part {i:02d}' /
             f'Weakest Beast Tamer - Part {i:02d} - Whisper.json') for i in range(1, 11)] + [
        (11, root / 'Weakest Beast Tamer - Part 11 - Whisper' /
         'Weakest Beast Tamer - Part 11 - Whisper.json')]


def supplementary_sources():
    return [
        (12, Path('/Users/sergio/.codex/attachments/7d2f8ac9-c8c0-4acb-bb3e-b1950e466da7/Texto pegado.txt')),
        (13, Path('/Users/sergio/.codex/attachments/caae3740-f4f0-4eb4-8c4b-4eccc1043a4e/Texto pegado.txt')),
    ]


VISIBLE_TIME = re.compile(r'^(?P<label>(?:[0-9]+:[0-5][0-9]:[0-5][0-9]|[0-9]+:[0-5][0-9]))')
CHAPTER = re.compile(r'^Capítulo ([0-9]+): (.+)$')
FOOTER = 'Sincronizar con el tiempo del video'


def spanish_time_label(total):
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    components = []
    for value, singular, plural in ((hours,'hora','horas'),(minutes,'minuto','minutos'),(seconds,'segundo','segundos')):
        if value:
            components.append(f'{value} {singular if value == 1 else plural}')
    if not components:
        return '0 segundos'
    return ', '.join(components[:-1]) + ' y ' + components[-1] if len(components) > 1 else components[0]


def parse_supplement(raw, part):
    """Lossless line journal plus explicit timestamp-derived text segments."""
    decoded = raw.decode('utf-8')
    journal, rows, chapters, unknown = [], [], [], []
    previous_start = -1
    for line_number, raw_line in enumerate(decoded.splitlines(keepends=True), 1):
        line = raw_line.rstrip('\r\n')
        entry = dict(line_number=line_number,raw_line=raw_line)
        match = VISIBLE_TIME.match(line)
        chapter = CHAPTER.fullmatch(line)
        if match:
            label = match['label']
            parts = [int(x) for x in label.split(':')]
            start = parts[-1] + 60*parts[-2] + (3600*parts[-3] if len(parts)==3 else 0)
            accessibility = spanish_time_label(start)
            remainder = line[len(label):]
            if not remainder.startswith(accessibility):
                entry.update(kind='unparsed',reason='duplicated accessibility label mismatch',visible_timestamp=label)
                unknown.append(line_number)
            elif start < previous_start:
                entry.update(kind='unparsed',reason='timestamp decreases',visible_timestamp=label)
                unknown.append(line_number)
            else:
                text = remainder[len(accessibility):]
                if not text:
                    entry.update(kind='unparsed',reason='empty timestamped text',visible_timestamp=label)
                    unknown.append(line_number)
                else:
                    segment_id = f'P{part:02d}-S{len(rows)+1:06d}'
                    rows.append(dict(id=segment_id,part=part,index=len(rows),start=start,end=None,text=text))
                    entry.update(kind='segment',segment_id=segment_id,visible_timestamp=label,
                                 accessibility_label=accessibility,start=start,text=text)
                    previous_start = start
        elif chapter:
            event = dict(id=f'P{part:02d}-C{len(chapters)+1:06d}',line_number=line_number,
                         chapter_number=int(chapter[1]),title=chapter[2],raw_line=raw_line,
                         start=None,timing='header has no explicit timestamp; no dialogue attribution')
            chapters.append(event)
            entry.update(kind='chapter',chapter_id=event['id'])
        elif line == FOOTER:
            entry.update(kind='excluded_interface_footer',reason='explicit YouTube interface footer, not story text')
        elif line == '':
            entry.update(kind='blank')
        else:
            entry.update(kind='unparsed',reason='nonempty line has no recognized timestamp/header/footer')
            unknown.append(line_number)
        journal.append(entry)
    for previous, following in zip(rows, rows[1:]):
        previous['end'] = following['start']
    return rows, journal, chapters, unknown


def supplement_record(part, path, raw):
    rows, journal, chapters, unknown = parse_supplement(raw, part)
    if unknown:
        raise ValueError(f'unparsed supplementary lines in {path}: {unknown[:20]} ({len(unknown)} total); no promotion')
    if not rows:
        raise ValueError(f'no supplementary transcript segments: {path}')
    counts = dict(sorted(Counter(e['kind'] for e in journal).items()))
    metadata = dict(source_format='youtube_accessibility_text',source_quality='lower_youtube_autotranscript',
        part_order='provisional_user',canonical_part_number_confirmed=False,
        timing=dict(start='visible YouTube timestamp, integer seconds',
                    end='next timestamp start; derived interval boundary, not precise speech end',
                    last_end=None,last_end_unknown=True,precision_seconds=1),
        raw_coverage=dict(total_lines=len(journal),classified_lines=len(journal),unparsed_nonempty_lines=0,
                          counts=counts,original_bytes=len(raw),raw_bytes_preserved=True),
        chapter_events=len(chapters),journal_path=f'supplementary/P{part:02d}-parse-journal.jsonl',
        raw_copy_path=f'supplementary/P{part:02d}-raw.txt',chapters_path=f'supplementary/P{part:02d}-chapters.json')
    return dict(part=part,path=str(path),sha256=digest(raw),bytes=len(raw),segment_count=len(rows),
                word_count=sum(len(r['text'].split()) for r in rows),
                diagnostic_discarded_segment_count=0,metadata=metadata),rows


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(json_bytes(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def timestamp(seconds):
    if seconds is None:
        return 'unknown'
    millis = round(seconds * 1000)
    hours, remainder = divmod(millis, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    secs, ms = divmod(remainder, 1000)
    return f'{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}'


def segment_line(row):
    return f"[{row['id']} | {timestamp(row['start'])}–{timestamp(row['end'])}] {row['text']}"


def load_sources(sources):
    result = []
    seen = set()
    for part, supplied_path in sources:
        if part in seen or not isinstance(part, int) or part < 1:
            raise ValueError(f'duplicate or invalid part: {part}')
        seen.add(part)
        path = Path(supplied_path).resolve()
        raw = path.read_bytes()
        if path.suffix.lower() == '.txt':
            result.append(supplement_record(part,path,raw))
            continue
        data = json.loads(raw)
        if data.get('complete') is not True:
            raise ValueError(f'incomplete source: {path}')
        if not isinstance(data.get('segments'), list) or not data['segments']:
            raise ValueError(f'missing canonical segments: {path}')
        rows = []
        for index, segment in enumerate(data['segments']):
            if not isinstance(segment.get('text'), str):
                raise ValueError(f'non-string source text: {path} #{index}')
            start, end = segment.get('start'), segment.get('end')
            if (isinstance(start, bool) or isinstance(end, bool) or
                not isinstance(start, (float, int)) or not isinstance(end, (float, int)) or
                not math.isfinite(start) or not math.isfinite(end) or start < 0 or end < start):
                raise ValueError(f'invalid source time: {path} #{index}')
            rows.append(dict(id=f'P{part:02d}-S{index + 1:06d}', part=part, index=index,
                             start=start, end=end, text=segment['text']))
        warnings = data.get('quality_warnings', [])
        metadata = {k: v for k, v in data.items() if k != 'segments'}
        record = dict(part=part, path=str(path), sha256=digest(raw), bytes=len(raw),
                      segment_count=len(rows), word_count=sum(len(r['text'].split()) for r in rows),
                      diagnostic_discarded_segment_count=sum(len(w.get('discarded_segments', [])) for w in warnings),
                      metadata=metadata)
        result.append((record, rows))
    return sorted(result, key=lambda pair: pair[0]['part'])


def make_windows(part, rows, owned_size=OWNED_SIZE, context_size=CONTEXT_SIZE):
    if owned_size < 1 or context_size < 0:
        raise ValueError('invalid window sizes')
    result = []
    for number, first in enumerate(range(0, len(rows), owned_size), 1):
        stop = min(len(rows), first + owned_size)
        context_first, context_stop = max(0, first-context_size), min(len(rows), stop+context_size)
        window_id = f'P{part:02d}-W{number:04d}'
        result.append(dict(id=window_id, part=part, owned_first_id=rows[first]['id'],
                           owned_last_id=rows[stop-1]['id'], owned_segment_count=stop-first,
                           context_first_id=rows[context_first]['id'], context_last_id=rows[context_stop-1]['id'],
                           path=f'windows/{window_id}.txt',
                           owned_words=sum(len(r['text'].split()) for r in rows[first:stop])))
    return result


def create_database(path, loaded, windows):
    conn = sqlite3.connect(path)
    conn.executescript('''
      PRAGMA foreign_keys=ON;
      CREATE TABLE sources(part INTEGER PRIMARY KEY,path TEXT NOT NULL,sha256 TEXT NOT NULL,
        segment_count INTEGER NOT NULL,word_count INTEGER NOT NULL,metadata_json TEXT NOT NULL);
      CREATE TABLE segments(id TEXT PRIMARY KEY,part INTEGER NOT NULL REFERENCES sources(part),
        source_index INTEGER NOT NULL,start REAL NOT NULL,end REAL,text TEXT NOT NULL,
        UNIQUE(part,source_index));
      CREATE TABLE windows(id TEXT PRIMARY KEY,part INTEGER NOT NULL REFERENCES sources(part),
        owned_first_id TEXT NOT NULL REFERENCES segments(id),owned_last_id TEXT NOT NULL REFERENCES segments(id),
        owned_segment_count INTEGER NOT NULL,context_first_id TEXT NOT NULL REFERENCES segments(id),
        context_last_id TEXT NOT NULL REFERENCES segments(id),path TEXT NOT NULL,owned_words INTEGER NOT NULL);
      CREATE TABLE window_ownership(segment_id TEXT PRIMARY KEY REFERENCES segments(id),
        window_id TEXT NOT NULL REFERENCES windows(id));
      CREATE INDEX ownership_window ON window_ownership(window_id);
      CREATE VIRTUAL TABLE segment_fts USING fts5(id UNINDEXED,text,tokenize='unicode61');
      CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
    ''')
    conn.execute('INSERT INTO metadata VALUES (?,?)', ('schema_version', str(SCHEMA_VERSION)))
    for record, rows in loaded:
        conn.execute('INSERT INTO sources VALUES (?,?,?,?,?,?)',
                     (record['part'], record['path'], record['sha256'], record['segment_count'],
                      record['word_count'], json.dumps(record['metadata'], ensure_ascii=False, sort_keys=True)))
        conn.executemany('INSERT INTO segments VALUES (?,?,?,?,?,?)',
                         [(r['id'], r['part'], r['index'], r['start'], r['end'], r['text']) for r in rows])
        conn.executemany('INSERT INTO segment_fts(id,text) VALUES (?,?)', [(r['id'], r['text']) for r in rows])
    for window in windows:
        conn.execute('INSERT INTO windows VALUES (?,?,?,?,?,?,?,?,?)', tuple(window[k] for k in (
            'id','part','owned_first_id','owned_last_id','owned_segment_count','context_first_id',
            'context_last_id','path','owned_words')))
        first, last = id_index(window['owned_first_id']), id_index(window['owned_last_id'])
        conn.executemany('INSERT INTO window_ownership VALUES (?,?)',
                         [(f"P{window['part']:02d}-S{i+1:06d}",window['id']) for i in range(first,last+1)])
    conn.commit()
    if conn.execute('PRAGMA foreign_key_check').fetchall():
        raise ValueError('database foreign-key failure')
    conn.close()


def id_index(segment_id):
    return int(segment_id.rsplit('-S', 1)[1]) - 1


def verify(atlas, sources=None):
    atlas = Path(atlas)
    manifest = json.loads((atlas / 'manifest.json').read_text())
    if manifest['schema_version'] != SCHEMA_VERSION:
        raise ValueError('unsupported corpus schema; refusing resume')
    configured = [(r['part'], Path(r['path'])) for r in manifest['sources']]
    loaded = load_sources(sources if sources is not None else configured)
    actual = [(r['part'], r['path'], r['sha256']) for r, _ in loaded]
    expected = [(r['part'], r['path'], r['sha256']) for r in manifest['sources']]
    if actual != expected:
        raise ValueError('source hash/path/part mismatch; refusing resume; preserve prior extraction provenance')
    for relative, expected_hash in manifest['output_hashes'].items():
        if digest((atlas / relative).read_bytes()) != expected_hash:
            raise ValueError(f'generated artifact hash mismatch: {relative}')
    windows = json.loads((atlas / 'windows.json').read_text())
    conn = sqlite3.connect(f'file:{atlas / "corpus.sqlite"}?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
        raise ValueError('SQLite integrity check failed')
    expected_ids = []
    for record, rows in loaded:
        on_disk = [json.loads(line) for line in (atlas / f"corpus/parts/P{record['part']:02d}.jsonl").read_text().splitlines()]
        if rows != on_disk:
            raise ValueError('canonical JSONL mismatch')
        db_rows = conn.execute('SELECT id,part,source_index AS "index",start,end,text FROM segments WHERE part=? ORDER BY source_index',
                               (record['part'],)).fetchall()
        if [dict(r) for r in db_rows] != rows:
            raise ValueError('canonical database text mismatch')
        db_source = conn.execute('SELECT sha256,path FROM sources WHERE part=?', (record['part'],)).fetchone()
        if db_source['sha256'] != record['sha256'] or db_source['path'] != record['path']:
            raise ValueError('database source provenance mismatch')
        expected_ids.extend(r['id'] for r in rows)
    owner_ids = [r[0] for r in conn.execute('SELECT segment_id FROM window_ownership ORDER BY segment_id')]
    if sorted(expected_ids) != owner_ids:
        raise ValueError('missing/extra ownership or source segment')
    if conn.execute('SELECT count(*) FROM segments').fetchone()[0] != len(expected_ids):
        raise ValueError('unexpected database segments')
    if conn.execute('SELECT count(*) FROM segment_fts').fetchone()[0] != len(expected_ids):
        raise ValueError('FTS count mismatch')
    expected_windows = [w for record, rows in loaded for w in make_windows(record['part'], rows,
                       manifest['window_policy']['owned_segments'], manifest['window_policy']['context_segments_each_side'])]
    if expected_windows != windows:
        raise ValueError('window partition mismatch')
    for window in windows:
        db_window = conn.execute('SELECT * FROM windows WHERE id=?', (window['id'],)).fetchone()
        if db_window is None or dict(db_window) != window:
            raise ValueError(f'database window mismatch: {window["id"]}')
        owned = [r[0] for r in conn.execute('SELECT segment_id FROM window_ownership WHERE window_id=? ORDER BY segment_id', (window['id'],))]
        desired = [f"P{window['part']:02d}-S{i+1:06d}" for i in range(id_index(window['owned_first_id']), id_index(window['owned_last_id'])+1)]
        if owned != desired:
            raise ValueError(f'window ownership mismatch: {window["id"]}')
    conn.close()
    return manifest


def build(atlas=DEFAULT_ATLAS, sources=None, owned_size=OWNED_SIZE, context_size=CONTEXT_SIZE):
    atlas = Path(atlas)
    if sources is None:
        sources = [(r['part'],Path(r['path'])) for r in json.loads((atlas/'manifest.json').read_text())['sources']] if (atlas/'manifest.json').exists() else canonical_sources()
    if (atlas / 'manifest.json').exists():
        manifest = verify(atlas, sources)
        if manifest['window_policy'] != dict(owned_segments=owned_size, context_segments_each_side=context_size):
            raise ValueError('window policy mismatch; refusing resume')
        return manifest
    loaded = load_sources(sources)
    atlas.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.prepare-', dir=atlas))
    try:
        (stage / 'corpus/parts').mkdir(parents=True)
        (stage / 'windows').mkdir()
        windows = []
        for record, rows in loaded:
            if record['metadata'].get('source_format') == 'youtube_accessibility_text':
                raw = Path(record['path']).read_bytes()
                if digest(raw) != record['sha256']:
                    raise ValueError('supplement source changed during preparation')
                parsed_rows,journal,chapters,unknown = parse_supplement(raw,record['part'])
                if unknown or parsed_rows != rows:
                    raise ValueError('supplement parse changed during preparation')
                supplementary = stage/'supplementary'
                supplementary.mkdir(exist_ok=True)
                (stage/record['metadata']['raw_copy_path']).write_bytes(raw)
                (stage/record['metadata']['journal_path']).write_text(
                    ''.join(json.dumps(entry,ensure_ascii=False,separators=(',',':'))+'\n' for entry in journal),encoding='utf-8')
                atomic_json(stage/record['metadata']['chapters_path'],chapters)
            label = f"P{record['part']:02d}"
            (stage / f'corpus/parts/{label}.jsonl').write_text(
                ''.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + '\n' for r in rows), encoding='utf-8')
            (stage / f'corpus/part-{label}.txt').write_text('\n'.join(segment_line(r) for r in rows)+'\n', encoding='utf-8')
            for window in make_windows(record['part'], rows, owned_size, context_size):
                windows.append(window)
                first, last = id_index(window['owned_first_id']), id_index(window['owned_last_id'])
                left, right = id_index(window['context_first_id']), id_index(window['context_last_id'])
                header = [f"WINDOW: {window['id']}", f"SOURCE_PART: {label}",
                          f"OWNED: {window['owned_first_id']}..{window['owned_last_id']} ({window['owned_segment_count']} segments; {window['owned_words']} whitespace-delimited words)",
                          f"CONTEXT_INCLUDED: {window['context_first_id']}..{window['context_last_id']}",
                          f'CONTEXT_BEFORE: {first-left} segments', f'CONTEXT_AFTER: {right-last} segments',
                          'Only OWNED segments count toward extraction review coverage. Context may be cited.', '']
                lines = [('OWNED ' if first <= i <= last else 'CONTEXT ') + segment_line(rows[i]) for i in range(left, right+1)]
                (stage / window['path']).write_text('\n'.join(header + lines)+'\n', encoding='utf-8')
        atomic_json(stage / 'windows.json', windows)
        create_database(stage / 'corpus.sqlite', loaded, windows)
        hashes = {str(p.relative_to(stage)): digest(p.read_bytes()) for p in sorted(stage.rglob('*')) if p.is_file()}
        manifest = dict(schema_version=SCHEMA_VERSION, sources=[r for r, _ in loaded],
                        window_policy=dict(owned_segments=owned_size,context_segments_each_side=context_size),
                        totals=dict(parts=len(loaded),segments=sum(len(rows) for _,rows in loaded),
                                    words=sum(r['word_count'] for r,_ in loaded),windows=len(windows)),
                        text_policy='Canonical segment text is verbatim Unicode; no strip, correction, merge or omission.',
                        word_count_policy='Python str.split whitespace-delimited tokens',
                        output_hashes=hashes)
        atomic_json(stage / 'manifest.json', manifest)
        # Each file is replaced atomically; manifest is the final completion marker.
        for p in sorted(stage.rglob('*')):
            if not p.is_file() or p.name == 'manifest.json':
                continue
            dest = atlas / p.relative_to(stage)
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(p, dest)
        if not (atlas / 'Progreso.json').exists():
            atomic_json(atlas / 'Progreso.json', dict(schema_version=SCHEMA_VERSION, corpus_indexed=True,
                semantic_extraction_complete=False, reviewed_owned_segments=0,
                reviewed_extraction_windows=0, attribution_review_complete=False,
                total_segments=manifest['totals']['segments'],total_windows=len(windows),
                total_words=manifest['totals']['words'], total_parts=len(loaded),
                source_hashes={f"P{r['part']:02d}":r['sha256'] for r,_ in loaded}))
        (atlas / 'extractions').mkdir(exist_ok=True)
        os.replace(stage / 'manifest.json', atlas / 'manifest.json')
    finally:
        shutil.rmtree(stage)
    verify(atlas, sources)
    return manifest


def similarity_fingerprints(rows):
    words = re.findall(r'\w+', ' '.join(r['text'] for r in rows).casefold())
    signatures = set()
    for index in range(max(0,len(words)-7)):
        signature = hashlib.blake2b(' '.join(words[index:index+8]).encode('utf-8'),digest_size=8).digest()
        if signature[0] < 4:  # Content-based 1/64 sampling; independent of line/segment boundaries.
            signatures.add(signature)
    return len(words),signatures,digest(' '.join(words).encode('utf-8'))


def reject_near_copies(loaded, new_parts):
    fingerprints = {r['part']:similarity_fingerprints(rows) for r,rows in loaded}
    comparisons = []
    for part in sorted(new_parts):
        count, signatures, text_hash = fingerprints[part]
        for other,(other_count,other_signatures,other_hash) in sorted(fingerprints.items()):
            if other >= part:
                continue
            overlap = len(signatures & other_signatures) / max(1,min(len(signatures),len(other_signatures)))
            length_ratio = min(count,other_count) / max(1,max(count,other_count))
            comparisons.append(dict(part=part,compared_part=other,sampled_8gram_containment=round(overlap,6),word_length_ratio=round(length_ratio,6)))
            if text_hash == other_hash or (overlap >= .9 and length_ratio >= .8):
                raise ValueError(f'obvious near-entire transcript copy: P{part:02d} vs P{other:02d}; refusing append')
    return dict(method='casefolded Unicode word 8-grams; content-hash 1/64 sample; overlap >=0.90 and length ratio >=0.80 rejects',
                comparisons=comparisons,obvious_near_entire_copy_detected=False)


def recover_extension(atlas):
    transaction = atlas/'.append-transaction'
    journal_path = transaction/'transaction.json'
    if not transaction.exists():
        return
    if not journal_path.exists():
        # No promotion can happen until the complete rollback journal exists.
        shutil.rmtree(transaction)
        return
    journal = json.loads(journal_path.read_text())
    current_manifest = atlas/'manifest.json'
    committed = current_manifest.exists() and digest(current_manifest.read_bytes()) == journal['new_manifest_sha256']
    if not committed:
        for action in journal['actions']:
            dest = atlas/action['path']
            backup = transaction/'backups'/action['path']
            if action['existed']:
                dest.parent.mkdir(parents=True,exist_ok=True)
                # Preserve backups until every rollback replacement succeeds.
                atomic_write_bytes(dest,backup.read_bytes())
            elif dest.exists():
                dest.unlink()
    shutil.rmtree(transaction)


def atomic_write_bytes(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name = tempfile.mkstemp(prefix='.'+path.name,dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def promote_extension(atlas,stage):
    transaction = atlas/'.append-transaction'
    transaction.mkdir()
    paths = [p for p in sorted(stage.rglob('*')) if p.is_file()]
    # Completion manifest is always the last file promoted.
    paths.sort(key=lambda p:p.name == 'manifest.json')
    actions = []
    for source in paths:
        relative = source.relative_to(stage)
        dest = atlas/relative
        if dest.exists() and digest(dest.read_bytes()) == digest(source.read_bytes()):
            continue
        action = dict(path=str(relative),existed=dest.exists())
        if dest.exists():
            backup = transaction/'backups'/relative
            backup.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(dest,backup)
        actions.append(action)
    atomic_json(transaction/'transaction.json',dict(new_manifest_sha256=digest((stage/'manifest.json').read_bytes()),actions=actions))
    try:
        for action in actions:
            relative = action['path']
            dest = atlas/relative
            dest.parent.mkdir(parents=True,exist_ok=True)
            os.replace(stage/relative,dest)
    finally:
        # An interrupted process leaves the journal for the next append invocation.
        recover_extension(atlas)


def append_supplements(atlas=DEFAULT_ATLAS, supplements=None):
    atlas = Path(atlas)
    recover_extension(atlas)
    old = verify(atlas)
    existing = [(r['part'],Path(r['path'])) for r in old['sources']]
    supplied = supplementary_sources() if supplements is None else supplements
    accepted = dict(existing)
    for part,path in supplied:
        path = Path(path).resolve()
        if part in accepted and accepted[part] != path:
            raise ValueError(f'changed existing source P{part:02d}; prefix-only append required')
    additions = [(part,Path(path).resolve()) for part,path in supplied if part not in accepted]
    if not additions:
        return old
    max_part = max(accepted)
    new_parts = [part for part,_ in additions]
    if len(set(new_parts)) != len(new_parts) or new_parts != list(range(max_part+1,max_part+1+len(new_parts))):
        raise ValueError('supplement extension must append contiguous new part numbers without changing prefix')
    loaded = load_sources(existing+additions)
    audit = reject_near_copies(loaded,set(new_parts))
    stage = Path(tempfile.mkdtemp(prefix='.extension-',dir=atlas))
    try:
        new = build(stage,existing+additions,
                    old['window_policy']['owned_segments'],old['window_policy']['context_segments_each_side'])
        if new['sources'][:len(old['sources'])] != old['sources']:
            raise ValueError('existing source manifest prefix changed; refusing promotion')
        old_windows = json.loads((atlas/'windows.json').read_text())
        new_windows = json.loads((stage/'windows.json').read_text())
        if new_windows[:len(old_windows)] != old_windows:
            raise ValueError('existing window prefix changed; refusing promotion')
        for relative,expected_hash in old['output_hashes'].items():
            if relative not in ('corpus.sqlite','windows.json') and digest((stage/relative).read_bytes()) != expected_hash:
                raise ValueError(f'existing artifact changed: {relative}')
        # Both old and staged corpora are checked against the same original inputs.
        verify(atlas)
        verify(stage)
        current_progress = json.loads((atlas/'Progreso.json').read_text())
        current_progress.update(total_segments=new['totals']['segments'],total_windows=new['totals']['windows'],
                                total_words=new['totals']['words'],total_parts=new['totals']['parts'],
                                source_hashes={f"P{r['part']:02d}":r['sha256'] for r in new['sources']},
                                semantic_extraction_complete=False,attribution_review_complete=False)
        atomic_json(stage/'Progreso.json',current_progress)
        audit_path = 'supplementary/duplicate-audit.json'
        atomic_json(stage/audit_path,audit)
        new['output_hashes'][audit_path] = digest((stage/audit_path).read_bytes())
        new['extension'] = dict(policy='exact prefix-only append; existing segment IDs/text/windows preserved',
                                provisional_parts=new_parts,previous_source_parts=len(old['sources']))
        atomic_json(stage/'manifest.json',new)
        promote_extension(atlas,stage)
        verify(atlas)
        for relative,expected_hash in old['output_hashes'].items():
            if relative not in ('corpus.sqlite','windows.json') and digest((atlas/relative).read_bytes()) != expected_hash:
                raise ValueError(f'post-append prefix artifact mismatch: {relative}')
        return new
    finally:
        shutil.rmtree(stage)


def registry_ids(registry):
    if registry is None:
        return set()
    if isinstance(registry, dict):
        if 'entities' in registry:
            return registry_ids(registry['entities'])
        # Support both an entity record and an ID-keyed registry.
        if 'id' in registry or 'local_id' in registry:
            return {registry.get('id', registry.get('local_id'))}
        return set(registry)
    if isinstance(registry, list):
        return set().union(*(registry_ids(r) if isinstance(r, dict) else {r} for r in registry))
    raise ValueError('registry must be entity array, entity record or ID-keyed object')


def validate_artifact(artifact, windows, segments, registry=None):
    errors = []
    if not isinstance(artifact, dict):
        return ['artifact must be an object']
    window = next((w for w in windows if w['id'] == artifact.get('window_id')), None)
    if window is None:
        return [f'unknown window_id: {artifact.get("window_id")!r}']
    for field in ('reviewed_segment_ids','entities','claims','utterances','scenes','notes'):
        if not isinstance(artifact.get(field), list):
            errors.append(f'{field} must be an array')
    reviewed = artifact.get('reviewed_segment_ids', [])
    if not isinstance(reviewed, list):
        reviewed = []
    if any(not isinstance(r, str) for r in reviewed):
        errors.append('reviewed_segment_ids must contain string IDs only')
        reviewed = [r for r in reviewed if isinstance(r, str)]
    if len(set(reviewed)) != len(reviewed):
        errors.append('duplicate reviewed_segment_ids')
    expected = {f"P{window['part']:02d}-S{i+1:06d}" for i in range(id_index(window['owned_first_id']),id_index(window['owned_last_id'])+1)}
    context = {f"P{window['part']:02d}-S{i+1:06d}" for i in range(id_index(window['context_first_id']),id_index(window['context_last_id'])+1)}
    missing, extra = expected-set(reviewed), set(reviewed)-expected
    if missing:
        errors.append(f'missing owned review IDs: {len(missing)} ({sorted(missing)[:3]})')
    if extra:
        errors.append(f'non-owned reviewed IDs: {len(extra)} ({sorted(extra)[:3]})')
    entities = artifact.get('entities', [])
    entities = entities if isinstance(entities, list) else []
    local_ids = [e.get('local_id') for e in entities if isinstance(e,dict) and isinstance(e.get('local_id'),str)]
    if len(set(local_ids)) != len(local_ids):
        errors.append('duplicate entity local_id')
    known = set(local_ids) | registry_ids(registry)

    def walk(value, location='$'):
        if isinstance(value, list):
            for index,item in enumerate(value):
                walk(item, f'{location}[{index}]')
        elif isinstance(value, dict):
            refs = value.get('refs')
            if refs is not None:
                if not isinstance(refs, list) or not refs or any(not isinstance(r,str) for r in refs):
                    errors.append(f'{location}.refs must be a nonempty array of segment IDs')
                    refs = []
                for ref in refs:
                    if ref not in segments:
                        errors.append(f'{location}: unknown reference {ref}')
                    elif ref not in context:
                        errors.append(f'{location}: reference outside window context {ref}')
                if len(set(refs)) != len(refs):
                    errors.append(f'{location}: duplicate references')
            if 'quote' in value:
                quote = value['quote']
                if not isinstance(quote, str) or not quote:
                    errors.append(f'{location}.quote must be a nonempty exact string')
                elif not refs or any(ref not in segments for ref in refs):
                    errors.append(f'{location}.quote requires valid refs')
                else:
                    # Permit common boundary delimiters; every segment's raw text stays intact.
                    cited = [segments[r]['text'] for r in refs]
                    if not any(quote in separator.join(cited) for separator in (' ', '', '\n')):
                        errors.append(f'{location}.quote is not an exact substring of cited raw text')
            if 'speaker' in value:
                speaker = value['speaker']
                if isinstance(speaker,dict):
                    speaker = speaker.get('id', speaker.get('local_id'))
                if speaker is not None and (not isinstance(speaker,str) or speaker not in known):
                    errors.append(f'{location}: unknown resolved speaker {speaker!r}; use null with attribution/candidates when unresolved')
            for key,item in value.items():
                if key not in ('refs','reviewed_segment_ids'):
                    walk(item, f'{location}.{key}')
    walk(artifact)
    for field in ('claims','utterances','scenes'):
        for index,entry in enumerate(artifact.get(field, []) if isinstance(artifact.get(field),list) else []):
            if not isinstance(entry,dict) or not entry.get('refs'):
                errors.append(f'{field}[{index}] requires evidence refs')
    return errors


def validate_files(atlas, paths, registry_path=None):
    verify(atlas)
    windows = json.loads((atlas/'windows.json').read_text())
    registry = json.loads(Path(registry_path).read_text()) if registry_path else None
    conn = sqlite3.connect(f'file:{atlas / "corpus.sqlite"}?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    segments = {r['id']:dict(r) for r in conn.execute('SELECT * FROM segments')}
    conn.close()
    results = []
    window_ids = set()
    for path in paths:
        try:
            artifact = json.loads(Path(path).read_text())
            errors = validate_artifact(artifact, windows, segments, registry)
            window_id = artifact.get('window_id') if isinstance(artifact, dict) else None
            if window_id in window_ids:
                errors.append(f'duplicate extraction for window {window_id}')
            window_ids.add(window_id)
        except (ValueError, TypeError, KeyError) as exc:
            errors = [str(exc)]
        results.append(dict(path=str(path), valid=not errors, errors=errors))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--atlas', type=Path, default=DEFAULT_ATLAS)
    commands = parser.add_subparsers(dest='command',required=True)
    commands.add_parser('build', help='Build once; subsequent runs verify sources and immutable outputs')
    commands.add_parser('append-supplements', help='Append accepted provisional YouTube transcripts without changing existing IDs/windows')
    commands.add_parser('verify', help='Verify source hashes, verbatim text, SQLite and full unique partition')
    validate = commands.add_parser('validate', help='Validate extraction evidence and exact owned review coverage')
    validate.add_argument('paths', nargs='*', type=Path)
    validate.add_argument('--registry', type=Path, help='JSON entity registry for resolved speaker IDs')
    search = commands.add_parser('search', help='FTS5 corpus search; indexes text without inference')
    search.add_argument('query')
    search.add_argument('--limit', type=int, default=20)
    args = parser.parse_args()
    try:
        if args.command in ('build','verify','append-supplements'):
            manifest = append_supplements(args.atlas) if args.command == 'append-supplements' else (build(args.atlas) if args.command == 'build' else verify(args.atlas))
            print(json.dumps(dict(ok=True,command=args.command,**manifest['totals']),ensure_ascii=False))
        elif args.command == 'validate':
            paths = args.paths or sorted((args.atlas/'extractions').glob('*.json'))
            if not paths:
                raise ValueError('no extraction artifacts to validate')
            results = validate_files(args.atlas, paths, args.registry)
            print(json.dumps(results,ensure_ascii=False,indent=2))
            return 0 if all(r['valid'] for r in results) else 1
        else:
            conn = sqlite3.connect(f'file:{args.atlas / "corpus.sqlite"}?mode=ro', uri=True)
            conn.row_factory = sqlite3.Row
            rows = conn.execute('SELECT s.* FROM segment_fts f JOIN segments s ON s.id=f.id WHERE segment_fts MATCH ? LIMIT ?',
                                (args.query,args.limit)).fetchall()
            print(json.dumps([dict(r) for r in rows],ensure_ascii=False,indent=2))
            conn.close()
    except (OSError,ValueError,KeyError,sqlite3.Error) as exc:
        parser.exit(1, f'ERROR: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

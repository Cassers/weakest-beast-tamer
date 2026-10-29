#!/usr/bin/env python3
"""Validate extraction evidence and render a resumable, explicitly partial atlas."""
from __future__ import annotations

import collections
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import tempfile
import os
import reconcile_atlas
import display_atlas

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'atlas'


def read(path):
    return json.loads(path.read_text())


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
        f.write(value)
        f.flush()
        os.fsync(f.fileno())
        temp = Path(f.name)
    temp.replace(path)


def dump(path, value):
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def stamp(seconds):
    if seconds is None:
        return 'fin desconocido'
    whole = int(seconds)
    return f'{whole // 3600:02}:{whole // 60 % 60:02}:{whole % 60:02}'


def markdown_link(label, path, line=None):
    return f'[{label}](<{path}{":" + str(line) if line else ""}>)'


def citation(refs, segments):
    result = []
    for ref in refs:
        s = segments[ref]
        path = ROOT / 'corpus' / f'part-P{s["part"]:02}.txt'
        result.append(markdown_link(f'{ref} · {stamp(s["start"])}', path, s['index'] + 1))
    return ', '.join(result)


def is_exact(value, refs, segments):
    if not isinstance(value, str) or not value or not refs:
        return False
    texts = [segments[r]['text'] for r in refs]
    return any(value in separator.join(texts) for separator in (' ', '', '\n'))


def exact_spans(quote, refs, segments, source_info, supplementary_lines):
    """Recover Unicode spans without altering source strings or inventing word timing."""
    if not isinstance(quote, str) or not quote.strip():
        raise ValueError('Empty evidence quote')
    for separator in (' ', '', '\n'):
        text = separator.join(segments[r]['text'] for r in refs)
        matches = [m.start() for m in re.finditer(re.escape(quote), text)]
        if not matches:
            continue
        candidates = []
        for begin in matches:
            finish, cursor, spans = begin + len(quote), 0, []
            for ref in refs:
                segment = segments[ref]
                length = len(segment['text'])
                left, right = max(begin, cursor), min(finish, cursor + length)
                if left < right:
                    a, b = left - cursor, right - cursor
                    source = source_info[segment['part']]
                    span = {'segment_id': ref, 'source_path': source['path'],
                            'source_sha256': source['sha256'], 'char_start': a,
                            'char_end': b, 'quote': segment['text'][a:b],
                            'segment_start': segment['start'], 'segment_end': segment['end'],
                            'time_origin': 'part_relative_seconds',
                            'source_quality': source.get('metadata', {}).get('source_quality', 'local_whisper'),
                            'part_order': source.get('metadata', {}).get('part_order', 'confirmed_selection')}
                    if ref in supplementary_lines:
                        raw = supplementary_lines[ref]
                        offset = raw['raw_line'].find(segment['text'])
                        if offset < 0:
                            raise ValueError(f'Parsed supplementary text not found in original raw line: {ref}')
                        span.update(json_pointer=None, raw_line_number=raw['line_number'],
                                    source_char_start=offset + a, source_char_end=offset + b)
                    else:
                        span['json_pointer'] = f'/segments/{segment["index"]}/text'
                    spans.append(span)
                cursor += length + len(separator)
            candidates.append(spans)
        return {'span_selection_status': 'exact' if len(candidates) == 1 else 'ambiguous_repetition',
                'spans': candidates[0] if len(candidates) == 1 else [],
                'candidate_spans': candidates if len(candidates) > 1 else []}
    raise ValueError('Evidence quote not contained in supplied source references')


def slug(value):
    return re.sub(r'[^a-z0-9_-]+', '-', str(value).lower()).strip('-') or 'sin-id'


def entity_id(entity):
    return entity.get('local_id') or entity.get('id') or entity.get('entity_id')


def speaker_id(record):
    values = [display_atlas._speaker_binding(record[key])
              for key in ('speaker', 'speaker_id') if key in record]
    if len(values) == 2 and values[0] != values[1]:
        raise ValueError('Conflicting speaker/speaker_id bindings')
    return values[0] if values else None


def load_reconciliation(paths, snapshot_path, acceptance_path, expected_acceptance_sha256=None):
    """Only an exact frozen checkpoint set and explicit ledger may be rendered."""
    if bool(snapshot_path) != bool(acceptance_path):
        raise ValueError('Reconciliation requires both snapshot and acceptance ledger')
    if not snapshot_path:
        return [read(path) for path in paths], None
    snapshot = reconcile_atlas.load_snapshot(PROJECT, snapshot_path)
    ledger_path = Path(acceptance_path)
    if not ledger_path.is_absolute():
        ledger_path = PROJECT / ledger_path
    ledger_bytes = ledger_path.read_bytes()
    if expected_acceptance_sha256 is not None and hashlib.sha256(ledger_bytes).hexdigest() != expected_acceptance_sha256:
        raise ValueError('Active reconciliation ledger hash changed before projection')
    ledger = reconcile_atlas.parse_json(ledger_bytes, str(ledger_path))
    projection = reconcile_atlas.project(snapshot, ledger)
    expected = {str(path.relative_to(PROJECT)) for path in paths}
    if set(projection['projected_checkpoints']) != expected:
        raise ValueError('Reconciliation snapshot must cover every current extraction checkpoint exactly')
    projection['input_snapshot']['acceptance_file_sha256'] = hashlib.sha256(ledger_bytes).hexdigest()
    projection['renderer_code_snapshot'] = {
        str(Path(__file__).resolve()): hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        str(Path(reconcile_atlas.__file__).resolve()): hashlib.sha256(Path(reconcile_atlas.__file__).read_bytes()).hexdigest(),
    }
    return [projection['projected_checkpoints'][str(path.relative_to(PROJECT))] for path in paths], projection


def active_reconciliation_snapshot(paths, manifest):
    """Freeze current production under one explicitly pinned parent ledger.

    New extraction files can enter the snapshot; new editorial decisions never
    enter it unless the parent changes the separately hash-pinned ledger.
    """
    config_path = PROJECT / 'editorial' / 'reconciliation' / 'active-render.json'
    if not config_path.exists():
        if (ROOT / 'reconciliacion.json').exists():
            raise ValueError('Existing reconciled atlas requires its active ledger or an explicit snapshot')
        return None, None, None
    config = read(config_path)
    if config.get('schema_version') != 1:
        raise ValueError('Unknown active reconciliation configuration')
    ledger_path = Path(config['acceptance_path'])
    if not ledger_path.is_absolute():
        ledger_path = PROJECT / ledger_path
    ledger_bytes = ledger_path.read_bytes()
    if hashlib.sha256(ledger_bytes).hexdigest() != config['acceptance_sha256']:
        raise ValueError('Active reconciliation ledger hash changed; parent review required')
    ledger = reconcile_atlas.parse_json(ledger_bytes, str(ledger_path))
    sources = []
    for source in manifest['sources']:
        corpus_path = ROOT / 'corpus' / 'parts' / f'P{source["part"]:02d}.jsonl'
        sources.append({'path': str(corpus_path.relative_to(PROJECT)),
                        'sha256': hashlib.sha256(corpus_path.read_bytes()).hexdigest(), 'format': 'segments_jsonl'})
        sources.append({'path': source['path'], 'sha256': source['sha256'], 'part': source['part'],
                        'format': 'json' if Path(source['path']).suffix.lower() == '.json' else 'text'})
    snapshot = {'schema_version': 1, 'sources': sources,
        'checkpoints': [{'path': str(path.relative_to(PROJECT)),
                         'sha256': hashlib.sha256(path.read_bytes()).hexdigest()} for path in paths],
        'reviews': [{'path': row['path'], 'sha256': row['sha256']} for row in ledger['reviews']]}
    snapshot_bytes = reconcile_atlas.json_bytes(snapshot)
    digest = hashlib.sha256(snapshot_bytes).hexdigest()
    snapshot_path = PROJECT / 'editorial' / 'reconciliation' / 'render-snapshots' / f'{digest}.json'
    if snapshot_path.exists():
        if snapshot_path.read_bytes() != snapshot_bytes:
            raise ValueError('Frozen renderer snapshot differs from its content identity')
    else:
        atomic(snapshot_path, snapshot_bytes.decode('utf-8'))
    return snapshot_path, ledger_path, config['acceptance_sha256']


def annotation_index(projection, segments):
    """Validate all annotation metadata before any derived atlas output is written."""
    result = collections.defaultdict(list)
    if not projection:
        return result
    known = {(row['checkpoint'], row['record_kind'], row['record_id'])
             for row in projection['record_lineage'] if row.get('record_id')}
    for item in projection['epistemic_annotations']:
        key = (item.get('checkpoint'), item.get('record_kind'), item.get('record_id'))
        if key not in known:
            raise ValueError(f'Unknown reconciliation annotation record: {key}')
        for field in ('proposal_id', 'expected_before', 'proposed_after'):
            value = item.get(field)
            nullable = field != 'proposal_id' and field in item and value is None
            if not nullable and (not isinstance(value, str) or not value):
                raise ValueError(f'Invalid reconciliation annotation {field}: {key}')
        prior = item.get('preserve_epistemic_fact')
        if not isinstance(prior, dict) or not isinstance(prior.get('mistaken_label'), str):
            raise ValueError(f'Invalid reconciliation recognition metadata: {key}')
        refs = prior.get('revealed_correction_refs', [])
        if not isinstance(refs, list) or any(not isinstance(ref, str) or ref not in segments for ref in refs):
            raise ValueError(f'Invalid reconciliation revelation references: {key}')
        result[key].append(item)
    return result


def output_destinations(registry, original_registry, projection, directories):
    """Preflight slugs before publication; aliases may share only their own identity."""
    owners, profiles, dialogues = {}, {}, {}

    def reserve(path, canonical):
        previous = owners.setdefault(path, canonical)
        if previous != canonical:
            raise ValueError(f'Atlas output path collision: {path}: {previous} / {canonical}')

    for eid, entity in registry.items():
        path = ROOT / directories.get(entity.get('kind'), 'otros') / f'{slug(eid)}.md'
        dialogue = ROOT / 'dialogos' / f'{slug(eid)}.md'
        reserve(path, eid)
        reserve(dialogue, eid)
        profiles[eid], dialogues[eid] = path, dialogue
    aliases = []
    if projection:
        for original, canonical in projection['canonical_map'].items():
            if original == canonical:
                continue
            entity = original_registry[original]
            path = ROOT / directories.get(entity.get('kind'), 'otros') / f'{slug(original)}.md'
            dialogue = ROOT / 'dialogos' / f'{slug(original)}.md'
            reserve(path, canonical)
            reserve(dialogue, canonical)
            aliases.append((original, canonical, path if path != profiles[canonical] else None,
                            dialogue if dialogue != dialogues[canonical] else None))
    return profiles, dialogues, aliases


def active_presentation_policy():
    """Require an external parent pin; never silently abandon published routing."""
    config = PROJECT / 'editorial/reconciliation/active-display.json'
    if not config.exists():
        if (ROOT / 'presentacion.json').exists():
            raise ValueError('Published presentation requires its active parent policy')
        return None
    selected = reconcile_atlas.parse_json(config.read_bytes(), str(config))
    if selected.get('schema_version') != 1 or selected.get('identity_or_fact_acceptance') is not False:
        raise ValueError('Invalid active presentation configuration')
    return display_atlas.load_policy(PROJECT,
        contract_path=selected['contract_path'],
        expected_contract_sha256=selected['contract_sha256'])


def source_metadata(parts, source_info):
    """Small exact descriptors; complete manifest remains authoritative."""
    result = []
    for part in sorted(set(parts)):
        source = source_info[part]
        meta = source.get('metadata', {})
        result.append({'part': part, 'source_path': source['path'], 'source_sha256': source['sha256'],
            'metadata': {k: meta[k] for k in ('source_quality', 'source_format', 'part_order',
                'canonical_part_number_confirmed') if k in meta},
            'manifest_reference': str(ROOT / 'manifest.json')})
    return result


def display_context(record, policy, source_info, segments):
    if policy is None:
        return ''
    meta = source_metadata([segments[r]['part'] for r in refs_of(record)], source_info)
    route = policy.temporal_route(record, source_metadata=meta)
    result = '\nPresentación temporal: ' + route['label'] + '. '
    result += 'Orden de revelación y tiempo de la historia se conservan por separado.\n\n'
    for field in route['context_fields']:
        value = field['value']
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        result += f'- {field["label"]} (`{field["field"]}`): {value}.\n'
    if not any(record.get(k) is not None for k in ('story_onset', 'story_end', 'duration', 'duration_literal')):
        result += '- Inicio, fin o duración no precisados en este registro; no se deducen de la posición de revelación.\n'
    if record.get('form_id') is not None or record.get('form') is not None:
        result += '- La forma o escena literal no autoriza combinar anatomías de sujetos distintos.\n'
    # Preserve record-specific epistemic/visual constraints not covered by the
    # policy's common facets. Unknown fields remain verbatim metadata, not facts
    # inferred by this renderer. Main text/quotes/refs already appear alongside.
    covered = {field['field'] for field in route['context_fields']}
    covered.update({'refs', 'evidence_refs', 'quote', 'text', 'basis', 'modality', 'event_ids',
                    'claim_id', 'utterance_id', 'event_id', 'scene_id', 'id', 'attribution_refs'})
    for key in ('value', 'description', 'summary', 'event', 'label'):
        if isinstance(record.get(key), str):
            covered.add(key)
            break
    additional = {key: value for key, value in record.items() if key not in covered and not key.startswith('_')}
    if additional:
        result += '\n<details><summary>Matices y contexto conservados del registro</summary>\n\n'
        result += '```json\n' + json.dumps(additional, ensure_ascii=False, indent=2) + '\n```\n\n</details>\n'
    for source in meta:
        metadata = source['metadata']
        if metadata.get('source_quality') or metadata.get('part_order') or metadata.get('canonical_part_number_confirmed') is False:
            result += (f'- Fuente P{source["part"]:02}: ' +
                '; '.join(f'{k}: {v}' for k, v in metadata.items()) + '.\n')
    return result + '\n'


def bound_record_references(record, collection, registry, lineage_row=None):
    """Navigation from typed roles only. A mention never manufactures presence/kinship."""
    refs = collections.defaultdict(set)
    if lineage_row is not None:
        for binding in lineage_row['bindings']:
            value = binding['canonical']
            if isinstance(value, str) and value in registry:
                refs[value].add(binding['json_pointer'])
        return refs
    # Non-reconciled intake uses only these explicit root roles. Nested arbitrary
    # strings, literal names, quote text and species descriptions are never scanned.
    keys = ('subject', 'object_entity', 'object_id', 'speaker', 'speaker_id', 'participants',
            'participant_ids', 'entity_ids', 'setting_ids', 'place_ids', 'mentioned_entities',
            'mentioned_setting_ids', 'candidates', 'speaker_candidates', 'addressees',
            'instructor_ids', 'instructor_candidates', 'learner_ids', 'reporter', 'reporter_id',
            'inference_holder', 'observer', 'species_id', 'tamer_id')
    for key in keys:
        if key not in record:
            continue
        value = record[key]
        if key in ('speaker', 'speaker_id') and isinstance(value, dict):
            value = display_atlas._speaker_binding(value)
        values = value if isinstance(value, list) else [value]
        for index, item in enumerate(values):
            if isinstance(item, str) and item in registry:
                refs[item].add('/' + key + ('/' + str(index) if isinstance(value, list) else ''))
    return refs


def scene_importance(scene):
    value = scene.get('importance') if 'importance' in scene else scene.get('narrative_importance')
    if value is None:
        return 'No evaluada por separado todavía.'
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


def presentation_reserved_outputs(routes, scenes):
    names = ('Indice.md', 'cronologia.md', 'evidencia-para-ilustracion.md',
        'reconciliacion.md', 'notas-y-dudas.md', 'dialogos/pendientes.md', 'escenas/Indice.md',
        'entidades.json', 'datos.json', 'evidencias.json', 'evidencias-originales.json',
        'cobertura-semantica.json', 'observaciones-identidad.json', 'entidades-originales.json',
        'observaciones-identidad-originales.json', 'reconciliacion.json', 'pendientes-identidad.json',
        'notas-y-dudas.json', 'Progreso.json', 'presentacion.json')
    result = [(ROOT / name, 'fixed:' + name) for name in names]
    for family in {route['family'] for route in routes.values()} | {'actores-con-intervenciones'}:
        result.append((ROOT / 'indices' / (family + '.md'), 'family:' + family))
    for scene in scenes:
        result.append((ROOT / 'escenas' / (slug(scene['_id']) + '.md'), 'scene:' + scene['_id']))
        # Serialize supported original scalar/list/map context before publishing.
        scene_importance(scene)
    return result


def presentation_destinations(registry, original_registry, projection, directories, routes, policy, reserved=()):
    """Reserve every new, legacy and secondary URL before publishing one page."""
    owners, profiles, dialogues, aliases = {}, {}, {}, []
    occupied_directories = set()
    root = ROOT.resolve()
    def reserve(path, owner):
        if not path.resolve().is_relative_to(root):
            raise ValueError(f'Atlas output path escapes root: {path}')
        if ROOT.is_symlink() or not ROOT.is_dir():
            raise ValueError('Atlas output root must be a real directory')
        current = ROOT
        parts = path.relative_to(ROOT).parts
        for index, part in enumerate(parts):
            current = current / part
            if current.is_symlink():
                raise ValueError(f'Atlas output path contains symlink: {current}')
            if current.exists():
                if index < len(parts) - 1 and not current.is_dir():
                    raise ValueError(f'Atlas output ancestor is not directory: {current}')
                if index == len(parts) - 1 and not current.is_file():
                    raise ValueError(f'Atlas output file destination is not regular file: {current}')
        # Slugs are ASCII; casefold also catches macOS case-insensitive collisions
        # against fixed Indice.md / pendientes.md files before emission.
        key = str(path.relative_to(ROOT)).casefold()
        parents = [str(parent).casefold() for parent in Path(key).parents if str(parent) != '.']
        if key in occupied_directories or any(parent in owners for parent in parents):
            raise ValueError(f'Atlas file/directory output path collision: {path}')
        occupied_directories.update(parents)
        old = owners.setdefault(key, owner)
        if old != owner:
            raise ValueError(f'Atlas output path collision: {path}: {old} / {owner}')
    for path, owner in reserved:
        reserve(path, owner)
    for eid in registry:
        profile = ROOT / routes[eid]['directory'] / f'{slug(eid)}.md'
        dialogue = ROOT / 'dialogos' / f'{slug(eid)}.md'
        reserve(profile, eid); reserve(dialogue, eid)
        profiles[eid], dialogues[eid] = profile, dialogue
    map_ids = projection['canonical_map'] if projection else {eid: eid for eid in original_registry}
    emitted = set()
    for original, canonical in map_ids.items():
        original_entity = original_registry[original]
        legacy = ROOT / directories.get(original_entity.get('kind'), 'otros') / f'{slug(original)}.md'
        proposed = ROOT / policy.kind_route(original_entity.get('kind'))['directory'] / f'{slug(original)}.md'
        secondary = [ROOT / item['directory'] / f'{slug(original)}.md'
                     for item in routes[canonical]['secondary_navigation'] if item['directory'] != 'dialogos/']
        for alias_path in [legacy, proposed] + secondary:
            reserve(alias_path, canonical)
            key = str(alias_path).casefold()
            if alias_path != profiles[canonical] and key not in emitted:
                aliases.append((original, canonical, alias_path, None));emitted.add(key)
        dialogue = ROOT / 'dialogos' / f'{slug(original)}.md'
        reserve(dialogue, canonical)
        key = str(dialogue).casefold()
        if dialogue != dialogues[canonical] and key not in emitted:
            aliases.append((original, canonical, None, dialogue));emitted.add(key)
    return profiles, dialogues, aliases


def reconciliation_notes(record, segments):
    result = ''
    for item in record.get('_reconciliation_annotations', []):
        prior = item.get('preserve_epistemic_fact', {})
        result += (f'\n**Reconocimiento narrado conservado:** «{prior.get("mistaken_label", "identificación previa")}». '
                   f'Solo el vínculo `{item["expected_before"]}` → `{item["proposed_after"]}` de este registro '
                   f'se corrigió en esta proyección (`{item["proposal_id"]}`). '
                   'Las palabras originales, la intención y el orden de revelación se conservan.\n\n')
        refs = prior.get('revealed_correction_refs', [])
        if refs:
            result += 'Evidencia de la revelación: ' + citation(refs, segments) + '\n\n'
    for binding in record.get('_reconciliation_bindings', []):
        result += (f'\nVínculo derivado `{binding["json_pointer"]}`: `{binding["original"]}` '
                   f'→ `{binding["canonical"]}`. Decisiones: '
                   + ', '.join(binding.get('decision_ids', [])) + '.\n')
    return result


def refs_of(record):
    return record.get('refs', record.get('evidence_refs', []))


def sort_key(record):
    return tuple(refs_of(record)) or ('ZZZ',)


def narrative_time(record):
    keys = ('story_time_literal', 'story_time', 'story_onset', 'story_end',
            'duration_literal', 'duration', 'temporal_mode', 'temporal_basis', 'form_id')
    values = [f'{k}: {record[k]}' for k in keys if record.get(k) is not None]
    return '; '.join(values) if values else 'Momento de la historia no especificado; véase la posición de revelación.'


def prose(record):
    for key in ('value', 'description', 'summary', 'event', 'label', 'text'):
        value = record.get(key)
        if isinstance(value, str):
            return value
    return json.dumps(record, ensure_ascii=False)


LABELS = {
    'appearance': 'Aspecto físico y evidencia para ilustración',
    'physical_description': 'Aspecto físico y evidencia para ilustración',
    'physical': 'Aspecto físico y evidencia para ilustración',
    'clothing': 'Aspecto físico y evidencia para ilustración',
    'attire': 'Aspecto físico y evidencia para ilustración',
    'hair': 'Aspecto físico y evidencia para ilustración',
    'eyes': 'Aspecto físico y evidencia para ilustración',
    'skin': 'Aspecto físico y evidencia para ilustración',
    'build': 'Aspecto físico y evidencia para ilustración',
    'height': 'Aspecto físico y evidencia para ilustración',
    'motivation': 'Motivaciones, temores y conflictos',
    'goal': 'Motivaciones, temores y conflictos',
    'desire': 'Motivaciones, temores y conflictos',
    'fear': 'Motivaciones, temores y conflictos',
    'inner_conflict': 'Motivaciones, temores y conflictos',
    'trigger': 'Motivaciones, temores y conflictos',
    'relationship': 'Parentescos y relaciones',
    'kinship': 'Parentescos y relaciones',
    'interaction': 'Interacciones',
    'conduct': 'Conducta, postura y modales',
    'posture': 'Conducta, postura y modales',
    'body_language': 'Conducta, postura y modales',
    'etiquette': 'Conducta, postura y modales',
    'manner': 'Conducta, postura y modales',
    'speech_register': 'Conducta, postura y modales',
    'social_conduct': 'Conducta, postura y modales',
    'embodied_habit': 'Conducta, postura y modales',
    'training': 'Formación y entrenamientos',
    'formal_training': 'Formación y entrenamientos',
    'informal_training': 'Formación y entrenamientos',
    'discipline': 'Formación y entrenamientos',
    'upbringing': 'Formación y entrenamientos',
    'place_description': 'Descripción del lugar y sus cambios',
    'architecture': 'Descripción del lugar y sus cambios',
    'place_change': 'Descripción del lugar y sus cambios',
    'morphology': 'Aspecto físico y evidencia para ilustración',
    'anatomy': 'Aspecto físico y evidencia para ilustración',
    'age': 'Edad y etapa vital',
    'ability': 'Habilidades y limitaciones',
    'rank': 'Rango y evolución',
    'habitat': 'Hábitat',
    'background': 'Historia y contexto',
}


def category(record):
    predicate = str(record.get('predicate', record.get('category', 'otros')))
    for prefix, title in LABELS.items():
        if predicate == prefix or predicate.startswith(prefix + '.') or predicate.startswith(prefix + '_'):
            return title
    domains = record.get('reviewed_domains', [])
    if 'appearance_body_language' in domains:
        return 'Aspecto físico y evidencia para ilustración'
    if 'motivations' in domains:
        return 'Motivaciones, temores y conflictos'
    if 'upbringing_conduct_training' in domains:
        return 'Formación y entrenamientos'
    return predicate.replace('_', ' ').capitalize()


def categories(record):
    """A sourced claim can serve several views without changing its subject or meaning."""
    result = {category(record)}
    domain_titles = {'motivations': 'Motivaciones, temores y conflictos',
                     'upbringing_conduct_training': 'Formación y entrenamientos',
                     'appearance_body_language': 'Aspecto físico y evidencia para ilustración'}
    for domain in record.get('reviewed_domains', []):
        if domain in domain_titles:
            result.add(domain_titles[domain])
    return sorted(result)


def record_markdown(record, segments, record_id):
    refs = refs_of(record)
    basis = record.get('basis', 'no clasificada')
    modality = record.get('modality', 'no clasificada')
    text = f'- **{record_id}** · {prose(record)}\n\n'
    text += f'  Base: `{basis}`; modalidad: `{modality}`. {narrative_time(record)}\n\n'
    if record.get('quote'):
        text += '\n'.join('  > ' + line for line in record['quote'].splitlines()) + '\n\n'
    text += '  Evidencia: ' + citation(refs, segments) + '\n'
    if record.get('event_ids'):
        text += '\n  Eventos: ' + ', '.join(record['event_ids']) + '.\n'
    text += reconciliation_notes(record, segments)
    return text


def main(reconciliation_snapshot=None, acceptance_path=None):
    spec = importlib.util.spec_from_file_location('atlas_tooling', PROJECT / 'scripts' / 'atlas.py')
    tooling = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tooling)
    tooling.verify(ROOT)
    policy = active_presentation_policy()
    manifest = read(ROOT / 'manifest.json')
    source_info = {s['part']: s for s in manifest['sources']}
    supplementary_lines = {}
    for source in source_info.values():
        path = source.get('metadata', {}).get('journal_path')
        if path:
            for line in (ROOT / path).read_text().splitlines():
                entry = json.loads(line)
                if entry.get('kind') == 'segment':
                    supplementary_lines[entry['segment_id']] = entry
    segments = {}
    for path in sorted((ROOT / 'corpus' / 'parts').glob('P*.jsonl')):
        for line in path.read_text().splitlines():
            row = json.loads(line)
            segments[row['id']] = row
    windows = read(ROOT / 'windows.json')
    window_map = {w['id']: w for w in windows}
    paths = sorted((ROOT / 'extractions').glob('P*-W*.json'))
    expected_acceptance_sha256 = None
    if not reconciliation_snapshot and not acceptance_path:
        reconciliation_snapshot, acceptance_path, expected_acceptance_sha256 = active_reconciliation_snapshot(paths, manifest)
    artifacts, projection = load_reconciliation(paths, reconciliation_snapshot, acceptance_path, expected_acceptance_sha256)
    registry, collisions, identity_observations = {}, [], collections.defaultdict(list)
    lineage = {}
    annotations = annotation_index(projection, segments)
    if projection:
        lineage = {(r['checkpoint'], r['record_kind'], r['record_id']): r
                   for r in projection['record_lineage'] if r['record_id']}
    for artifact, path in zip(artifacts, paths):
        for entity in artifact.get('entities', []):
            eid = entity_id(entity)
            if not eid:
                raise ValueError(f'Entity without ID: {path}')
            previous = registry.get(eid)
            if previous and previous.get('kind') != entity.get('kind'):
                raise ValueError(f'Entity kind collision: {eid}')
            if previous and previous.get('name') != entity.get('name'):
                collisions.append({'entity': eid, 'labels': [previous.get('name'), entity.get('name')],
                                   'status': 'label_variation_requires_review', 'window': artifact['window_id']})
            registry.setdefault(eid, entity)
            identity_observations[eid].append({'window_id': artifact['window_id'],
                                               'artifact': str(path), 'record': entity})
    seen_windows, reviewed = set(), set()
    facts, utterances, events, scenes, extraction_notes = [], [], [], [], []
    evidence_rows, original_evidence, coverage_rows, seen_record_ids = [], [], [], set()
    for artifact, path in zip(artifacts, paths):
        errors = tooling.validate_artifact(artifact, windows, segments, {'entities': list(registry.values())})
        if errors:
            raise ValueError(f'{path}: {errors}')
        wid = artifact['window_id']
        if wid in seen_windows:
            raise ValueError(f'Duplicate reviewed window: {wid}')
        seen_windows.add(wid)
        reviewed.update(artifact['reviewed_segment_ids'])
        coverage = artifact.get('coverage', artifact.get('segment_coverage', []))
        if coverage:
            coverage_ids = [c.get('segment_id') for c in coverage]
            if len(coverage_ids) != len(set(coverage_ids)) or set(coverage_ids) != set(artifact['reviewed_segment_ids']):
                raise ValueError(f'{wid}: segment coverage ledger does not match owned review IDs')
            coverage_rows.extend(coverage)
        else:
            coverage_rows.extend({'segment_id': sid, 'owner_window_id': wid,
                                  'review_status': 'domain_ledger_missing'} for sid in artifact['reviewed_segment_ids'])
        for entry in artifact.get('evidence', []):
            for span in entry.get('spans', []):
                segment = segments[span['segment_id']]
                source = source_info[segment['part']]
                if (segment['text'][span['char_start']:span['char_end']] != span['quote']
                    or span.get('source_sha256') != source['sha256']
                    or span.get('source_path') != source['path']
                    or span.get('segment_start') != segment['start']
                    or span.get('segment_end') != segment['end']):
                    raise ValueError(f'{wid}: invalid original Unicode evidence span')
            original_evidence.append(entry)
        for note in artifact.get('notes', []):
            extraction_notes.append({'window_id': wid, 'note': note, 'artifact': str(path)})
        for field, target in [('claims', facts), ('utterances', utterances),
                              ('chronology', events), ('scenes', scenes)]:
            for index, raw in enumerate(artifact.get(field, [])):
                record = dict(raw)
                refs = refs_of(record)
                if not refs or any(r not in segments for r in refs):
                    raise ValueError(f'{wid}/{field}/{index}: invalid or absent refs')
                quote = record.get('quote')
                if field == 'utterances':
                    quote = record.get('text')
                    if not is_exact(quote, refs, segments):
                        raise ValueError(f'{wid}/utterance/{index}: speech is not exact source text')
                    record.setdefault('quote', quote)
                    attribution_refs = record.get('attribution_refs', [])
                    if speaker_id(record) and not attribution_refs:
                        raise ValueError(f'{wid}/utterance/{index}: resolved speaker lacks attribution evidence')
                    if attribution_refs:
                        window = window_map[wid]
                        if any(r not in segments or not window['context_first_id'] <= r <= window['context_last_id'] for r in attribution_refs):
                            raise ValueError(f'{wid}/utterance/{index}: unknown attribution reference')
                        # Keep the extractor's attribution evidence (including
                        # its basis, selected quote and evidence IDs) intact.
                        record['derived_attribution_evidence'] = exact_spans(
                            ' '.join(segments[r]['text'] for r in attribution_refs),
                            attribution_refs, segments, source_info, supplementary_lines)
                if field == 'claims' and not is_exact(quote, refs, segments):
                    raise ValueError(f'{wid}/claim/{index}: missing exact supporting quote')
                # Ownership belongs to the first evidence span, never context-only output.
                if refs[0] not in artifact['reviewed_segment_ids']:
                    raise ValueError(f'{wid}/{field}/{index}: first evidence is context-owned')
                record['_id'] = next((record[k] for k in ('event_id', 'claim_id', 'utterance_id', 'scene_id', 'id') if record.get(k)), f'{wid}-{field}-{index + 1:04}')
                # Similar text can describe different viewpoints or observations.
                # Stable records survive projection even when bindings converge.
                key = (field, record['_id'])
                if key in seen_record_ids:
                    raise ValueError(f'Duplicate {field} record ID: {record["_id"]}')
                seen_record_ids.add(key)
                record['_window_id'] = wid
                record['_source_artifact'] = str(path)
                if projection:
                    cp_path = str(path.relative_to(PROJECT))
                    item = lineage.get((cp_path, field, record['_id']))
                    if item:
                        changed = [b for b in item['bindings']
                                   if b['original'] != b['canonical'] or b.get('scoped_proposal')]
                        if changed:
                            record['_reconciliation_bindings'] = changed
                    if annotations[(cp_path, field, record['_id'])]:
                        record['_reconciliation_annotations'] = annotations[(cp_path, field, record['_id'])]
                target.append(record)
                if quote:
                    evidence_rows.append({'record_id': record['_id'], 'refs': refs, 'quote': quote,
                                          'owner_window_id': wid, 'artifact': str(path),
                                          'original_evidence_ids': record.get('evidence_ids', []),
                                          **exact_spans(quote, refs, segments, source_info, supplementary_lines)})
    event_ids = [e['_id'] for e in events]
    if len(set(event_ids)) != len(event_ids):
        raise ValueError('Duplicate chronology event IDs')
    event_id_set = set(event_ids)
    for record in facts + utterances + scenes:
        if record.get('subject') is not None and record['subject'] not in registry:
            raise ValueError(f'Unknown claim subject: {record["subject"]}')
        missing_events = set(record.get('event_ids', [])) - event_id_set
        if missing_events:
            raise ValueError(f'Unresolved event reference in {record["_id"]}: {missing_events}')
    original_registry = dict(registry)
    original_identity_observations = dict(identity_observations)
    if projection:
        registry, identity_observations = {}, collections.defaultdict(list)
        for group in projection['canonical_groups']:
            canonical = group['canonical_id']
            entity = dict(original_registry[canonical])
            entity['name'] = group['display_label']
            entity['original_member_ids'] = group['member_ids']
            registry[canonical] = entity
            for member in group['member_ids']:
                for observation in original_identity_observations[member]:
                    identity_observations[canonical].append({**observation,
                        'original_entity_id': member, 'canonical_entity_id': canonical})
    unresolved = [u for u in utterances if not speaker_id(u)]
    basis_counts = dict(collections.Counter(f.get('basis', 'unknown') for f in facts))
    progress = {
        'status': 'extraction_complete_review_pending' if len(seen_windows) == len(windows) else 'in_progress',
        'corpus_indexed': True,
        'semantic_extraction_complete': len(seen_windows) == len(windows),
        'reviewed_owned_segments': len(reviewed), 'total_segments': len(segments),
        'reviewed_extraction_windows': len(seen_windows), 'total_windows': len(windows),
        'semantic_coverage_percent': round(100 * len(reviewed) / len(segments), 4),
        'attribution_review_complete': False, 'entities': len(registry), 'claims': len(facts),
        'utterances': len(utterances), 'unattributed_utterances': len(unresolved),
        'events': len(events), 'scenes': len(scenes), 'basis_counts': basis_counts,
        'pending_windows': sorted(set(window_map) - seen_windows),
        'reconciliation_applied': projection is not None,
        'original_entity_ids': len(original_registry),
        'notes': 'La cobertura de lectura no garantiza corrección semántica ni integridad del audio original.'
    }
    warning = (f'> Atlas en construcción: {len(seen_windows)}/{len(windows)} ventanas, '
               f'{len(reviewed)}/{len(segments)} segmentos revisados '
               f'({progress["semantic_coverage_percent"]}%). Las fichas solo cubren esa lectura.\n\n')
    by_subject, incoming = collections.defaultdict(list), collections.defaultdict(list)
    for fact in facts:
        by_subject[fact.get('subject')].append(fact)
        target = fact.get('object_entity') or fact.get('object_id')
        if isinstance(fact.get('object'), dict):
            target = target or fact['object'].get('entity_id') or fact['object'].get('id')
        if target in registry:
            incoming[target].append(fact)
    dialogue_by_speaker, dialogue_by_addressee = collections.defaultdict(list), collections.defaultdict(list)
    for line in utterances:
        dialogue_by_speaker[speaker_id(line)].append(line)
        for addressee in line.get('addressees', []):
            if isinstance(addressee, str) and addressee in registry:
                dialogue_by_addressee[addressee].append(line)
    directories = {'character': 'personajes', 'creature_individual': 'personajes',
                   'species': 'bestiario', 'place': 'lugares', 'group': 'grupos', 'object': 'objetos'}
    routes, reference_index = {}, collections.defaultdict(list)
    if policy:
        for eid, entity in registry.items():
            parts = [int(item['window_id'][1:3]) for item in identity_observations[eid]]
            routes[eid] = policy.entity_route(entity, stable_entity_id=eid,
                attributed_lines=dialogue_by_speaker[eid], source_metadata=source_metadata(parts, source_info))
        reserved = presentation_reserved_outputs(routes, scenes)
        profile_paths, dialogue_paths, aliases = presentation_destinations(
            registry, original_registry, projection, directories, routes, policy, reserved)
        # All temporal shapes/role navigation and evidence-gated display routes
        # are computed before any output. Source data is only read, never patched.
        for collection, records in [('claims', facts), ('utterances', utterances), ('chronology', events), ('scenes', scenes)]:
            for record in records:
                policy.temporal_route(record)
                cp = str(Path(record['_source_artifact']).relative_to(PROJECT))
                row = lineage.get((cp, collection, record['_id'])) if projection else None
                for eid, roles in bound_record_references(record, collection, registry, row).items():
                    reference_index[eid].append((collection, record, sorted(roles)))
    else:
        profile_paths, dialogue_paths, aliases = output_destinations(registry, original_registry, projection, directories)
    def render_record(record, source_segments, record_id):
        return record_markdown(record, source_segments, record_id) + display_context(record, policy, source_info, source_segments)

    index_rows, illustration = [], ['# Evidencia visual para ilustración\n\n', warning]
    for eid, entity in sorted(registry.items(), key=lambda pair: str(pair[1].get('name', pair[0]))):
        name = entity.get('name', eid)
        directory = routes[eid]['directory'].rstrip('/') if policy else directories.get(entity.get('kind'), 'otros')
        dest = profile_paths[eid]
        title = f'# {name}\n\n' + warning
        title += f'ID: `{eid}`. Tipo: `{entity.get("kind", "desconocido")}`.\n\n'
        if projection:
            title += 'Referencias originales conservadas: ' + ', '.join(
                f'`{member}`' for member in entity['original_member_ids']) + '.\n\n'
        if policy:
            route = routes[eid]
            title += 'Presentación: ' + route['family_label'] + '. Tipo original conservado; esta navegación no decide identidad ni realidad.\n\n'
            if route['badges'] or route['issues']:
                title += '; '.join(route['badges'] + route['issues']) + '.\n\n'
            for source in route['source_metadata']:
                if source['metadata']:
                    title += f'Fuente P{source["part"]:02}: ' + json.dumps(source['metadata'], ensure_ascii=False) + '.\n\n'
        title += '## Identidad y variantes\n\n'
        title += 'Las variantes conservan la propuesta y la evidencia del extractor; no alteran el texto original.\n\n'
        title += '```json\n' + json.dumps(identity_observations[eid], ensure_ascii=False, indent=2) + '\n```\n\n'
        grouped = collections.defaultdict(list)
        for fact in by_subject[eid]:
            for label in categories(fact):
                grouped[label].append(fact)
        for label, records in sorted(grouped.items()):
            title += f'## {label}\n\n'
            for fact in sorted(records, key=sort_key):
                title += render_record(fact, segments, fact['_id']) + '\n'
        if not any('Aspecto' in k for k in grouped):
            title += '## Aspecto físico\n\nNo hay rasgos físicos extraídos en las ventanas revisadas; no equivale a ausencia en el corpus completo.\n\n'
        if incoming[eid]:
            title += '## Relaciones y pertenencias que apuntan a esta ficha\n\n'
            for fact in sorted(incoming[eid], key=sort_key):
                subject = fact.get('subject')
                source_entity = registry.get(subject, {})
                title += f'Dirección original: `{subject}` ({source_entity.get("name", "sujeto pendiente")}) → `{eid}`.\n\n'
                title += render_record(fact, segments, fact['_id']) + '\n'
        if policy and reference_index[eid]:
            title += '## Referencias en registros y escenas\n\n'
            title += 'Cada vínculo conserva su rol original. Mención, candidato, destinatario o recuerdo no prueban presencia, parentesco ni instrucción.\n\n'
            for collection, record, roles in sorted(reference_index[eid], key=lambda item: (sort_key(item[1]), item[0], item[1]['_id'])):
                target = ROOT / 'escenas' / (slug(record['_id']) + '.md') if collection == 'scenes' else ROOT / 'cronologia.md' if collection == 'chronology' else profile_paths.get(record.get('subject')) if collection == 'claims' else dialogue_paths.get(speaker_id(record), ROOT / 'dialogos/pendientes.md')
                reference = markdown_link(record['_id'], target) if target else f'`{record["_id"]}`'
                title += f'- {reference} · `{collection}` · roles: ' + ', '.join(f'`{role}`' for role in roles) + '. ' + citation(refs_of(record), segments) + '\n'
            title += '\n'
        title += '## Cronología y cambios\n\n'
        linked_ids = {x for fact in by_subject[eid] + incoming[eid] for x in fact.get('event_ids', [])}
        if policy:
            for collection, record, roles in reference_index[eid]:
                linked_ids.update(record.get('event_ids', []))
                if collection == 'chronology':
                    linked_ids.add(record['_id'])
        for scene in scenes:
            scene_entities = set()
            for key in ('setting_ids', 'place_ids', 'participants', 'participant_ids'):
                value = scene.get(key, [])
                scene_entities.update([value] if isinstance(value, str) else value)
            if eid in scene_entities:
                linked_ids.update(scene.get('event_ids', []))
        linked = [e for e in events if e['_id'] in linked_ids or any(eid in e.get(key, []) for key in ('participants', 'participant_ids', 'entity_ids', 'place_ids', 'setting_ids'))]
        title += 'Orden de revelación; las fechas o intervalos de la historia se muestran solo cuando están sustentados.\n\n'
        for event in sorted(linked, key=sort_key):
            if directory.startswith('lugares') and event.get('temporal_mode') in {'flashback', 'retrospective_report', 'anticipation', 'uncertain'}:
                title += 'Asociación por escena/revelación o previsión: no determina por sí sola el lugar histórico de un recuerdo ni un cambio ya realizado.\n\n'
            title += render_record(event, segments, event['_id']) + '\n'
        if not linked:
            title += 'Sin eventos vinculados extraídos todavía.\n\n'
        dialogue_path = dialogue_paths[eid]
        dialogue = f'# Diálogos y pensamientos atribuidos: {name}\n\n' + warning
        lines = dialogue_by_speaker[eid]
        for line in sorted(lines, key=sort_key):
            dialogue += f'## {line["_id"]} · {line.get("kind", "uncertain")}\n\n'
            dialogue += '> ' + line['text'].replace('\n', '\n> ') + '\n\n'
            dialogue += f'Atribución: `{line.get("attribution", "sin clasificar")}`. Evidencia: {citation(refs_of(line), segments)}\n\n'
            if line.get('attribution_refs'):
                dialogue += 'Evidencia del hablante: ' + citation(line['attribution_refs'], segments) + '\n\n'
            dialogue += reconciliation_notes(line, segments)
            dialogue += display_context(line, policy, source_info, segments)
        if not lines:
            dialogue += 'No hay líneas atribuidas en las ventanas revisadas.\n'
        atomic(dialogue_path, dialogue)
        title += '## Diálogos\n\n' + markdown_link(f'{len(lines)} líneas atribuidas en la lectura actual', dialogue_path) + '\n\n'
        if dialogue_by_addressee[eid]:
            title += '## Intervenciones dirigidas a este personaje\n\n'
            for line in sorted(dialogue_by_addressee[eid], key=sort_key):
                title += f'- {line["_id"]}; hablante `{speaker_id(line)}`; {citation(refs_of(line), segments)}.\n'
            title += '\n'
        title += '## Pendientes\n\nLos rasgos no registrados, las variantes y las atribuciones dudosas requieren revisión. No completar con decisiones de diseño.\n'
        atomic(dest, title)
        index_rows.append(f'- {markdown_link(str(name), dest)} · {entity.get("kind")} · {len(by_subject[eid])} datos · {len(lines)} líneas.\n')
        physical = [f for f in by_subject[eid] if any('Aspecto' in label or label in {'Descripción del lugar y sus cambios', 'Conducta, postura y modales', 'Edad y etapa vital'} for label in categories(f))]
        if physical:
            illustration.append(f'## {name}\n\n')
            for fact in sorted(physical, key=sort_key):
                illustration.append(render_record(fact, segments, fact['_id']) + '\n')
    if projection or policy:
        # Old links remain addressable; they point to the reviewed canonical
        # ficha rather than leaving stale, apparently independent characters.
        for original, canonical, alias_path, alias_dialogue in aliases:
            canonical_entity = registry[canonical]
            alias = '# Referencia de identidad conservada\n\n' + warning
            alias += f'ID original: `{original}`. Referencia canónica: `{canonical}`.\n\n'
            alias += markdown_link(str(canonical_entity['name']), profile_paths[canonical]) + '\n\n'
            alias += 'La observación original y las decisiones se conservan en el registro de reconciliación.\n'
            if alias_path is not None:
                atomic(alias_path, alias)
            if alias_dialogue is not None:
                atomic(alias_dialogue, alias + '\n' + markdown_link(
                    'Diálogos de la referencia canónica', dialogue_paths[canonical]) + '\n')
    timeline = '# Cronología general\n\n' + warning
    timeline += 'Se conserva el orden de revelación. El tiempo de la historia puede ser relativo, retrospectivo o desconocido; no se inventan fechas.\n\n'
    for event in sorted(events, key=sort_key):
        timeline += render_record(event, segments, event['_id']) + '\n'
    atomic(ROOT / 'cronologia.md', timeline)
    atomic(ROOT / 'evidencia-para-ilustracion.md', ''.join(illustration))
    scenes_index = '# Escenas revisadas\n\n' + warning
    for scene in sorted(scenes, key=sort_key):
        path = ROOT / 'escenas' / f'{slug(scene["_id"])}.md'
        body = f'# {scene["_id"]}\n\n' + warning + prose(scene) + '\n\n'
        body += reconciliation_notes(scene, segments)
        body += narrative_time(scene) + '\n\n' + display_context(scene, policy, source_info, segments)
        body += '## Personajes y lugares registrados\n\n'
        for field in ('setting_ids', 'place_ids', 'participants', 'participant_ids', 'mentioned_entities'):
            values = scene.get(field, [])
            if isinstance(values, str):
                values = [values]
            if values:
                body += f'- `{field}`: ' + ', '.join(markdown_link(str(registry[v].get('name', v)), profile_paths[v]) + f' (`{v}`)' if v in profile_paths else f'`{v}`' for v in values if isinstance(v, str)) + '\n'
        body += '\n## Eventos\n\n'
        for event in events:
            if event['_id'] in scene.get('event_ids', []):
                body += render_record(event, segments, event['_id']) + '\n'
        body += '## Importancia narrativa\n\n'
        body += scene_importance(scene) + '\n\n'
        body += '## Evidencia\n\n' + citation(refs_of(scene), segments) + '\n'
        atomic(path, body)
        scenes_index += '- ' + markdown_link(f'{scene["_id"]}: {prose(scene)[:140]}', path) + '\n'
    atomic(ROOT / 'escenas' / 'Indice.md', scenes_index)
    dialogue_text = '# Diálogos de atribución pendiente\n\n' + warning
    for line in sorted(unresolved, key=sort_key):
        dialogue_text += f'## {line["_id"]}\n\n> {line["text"]}\n\n'
        dialogue_text += f'Candidatos: `{line.get("candidates", [])}`. {citation(refs_of(line), segments)}\n\n'
        dialogue_text += reconciliation_notes(line, segments)
        dialogue_text += display_context(line, policy, source_info, segments)
    atomic(ROOT / 'dialogos' / 'pendientes.md', dialogue_text)
    dump(ROOT / 'entidades.json', {'entities': list(registry.values())})
    dump(ROOT / 'datos.json', {'claims': facts, 'utterances': utterances, 'chronology': events, 'scenes': scenes})
    dump(ROOT / 'evidencias.json', evidence_rows)
    dump(ROOT / 'evidencias-originales.json', original_evidence)
    dump(ROOT / 'cobertura-semantica.json', coverage_rows)
    dump(ROOT / 'observaciones-identidad.json', dict(identity_observations))
    if projection:
        dump(ROOT / 'entidades-originales.json', {'entities': list(original_registry.values())})
        dump(ROOT / 'observaciones-identidad-originales.json', original_identity_observations)
        # Full provenance and pending queues are kept once, independently of
        # display grouping and the complete record arrays in datos.json.
        metadata = {k: v for k, v in projection.items() if k != 'projected_checkpoints'}
        metadata['publication_status'] = 'partial_editorial_projection_not_final_atlas'
        dump(ROOT / 'reconciliacion.json', metadata)
        summary = '# Reconciliación editorial aplicada\n\n' + warning
        summary += (f'{len(projection["identity_lineage"])} decisiones y '
                    f'{len(projection["scoped_correction_lineage"])} correcciones acotadas aceptadas explícitamente. '
                    f'{len(projection["pending_decisions"])} decisiones, '
                    f'{len(projection["pending_proposals"])} propuestas y '
                    f'{len(projection["routing_issues"])} referencias sin adaptador conservadas como pendientes.\n\n')
        summary += ('Los cambios de participante físico no modifican las palabras, intenciones o identificaciones equivocadas narradas. '
                    'Las observaciones, los registros y su evidencia se mantienen; esta proyección parcial no es la verificación final del atlas.\n\n')
        summary += markdown_link('Procedencia completa, linaje y dudas pendientes', ROOT / 'reconciliacion.json') + '\n'
        atomic(ROOT / 'reconciliacion.md', summary)
    dump(ROOT / 'pendientes-identidad.json', collisions)
    dump(ROOT / 'notas-y-dudas.json', extraction_notes)
    notes_text = '# Notas y dudas de extracción\n\n' + warning
    for item in extraction_notes:
        notes_text += f'## {item["window_id"]}\n\n'
        note = item['note']
        notes_text += (note if isinstance(note, str) else json.dumps(note, ensure_ascii=False, indent=2)) + '\n\n'
        notes_text += markdown_link('Registro original de extracción', Path(item['artifact'])) + '\n\n'
    atomic(ROOT / 'notas-y-dudas.md', notes_text)
    presentation_links = ''
    if policy:
        families = collections.defaultdict(list)
        for eid, route in routes.items():
            families[route['family']].append(eid)
        navigation = {'schema_version': 1, 'status': 'partial_presentation_not_final_atlas',
            'policy_inputs': policy.input_hashes(), 'module_sha256': hashlib.sha256(Path(display_atlas.__file__).read_bytes()).hexdigest(),
            'renderer_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'identity_or_fact_acceptance': False, 'entity_routes': routes,
            'limits': ['Secondary navigation shares stable IDs; no additional identity or species membership.',
                       'Temporal labels retain revelation order; unresolved constraints stay unresolved.']}
        dump(ROOT / 'presentacion.json', navigation)
        for family, ids in sorted(families.items()):
            label = routes[ids[0]]['family_label']
            path = ROOT / 'indices' / (family + '.md')
            body = '# ' + label + '\n\n' + warning + 'Navegación; los tipos y estados originales se conservan en cada ficha.\n\n'
            body += ''.join('- ' + markdown_link(str(registry[eid].get('name', eid)), profile_paths[eid]) + f' · `{eid}` · tipo `{registry[eid].get("kind")}`.\n' for eid in sorted(ids))
            atomic(path, body)
            presentation_links += '- ' + markdown_link(label, path) + '\n'
        path = ROOT / 'indices/actores-con-intervenciones.md'
        body = '# Interlocutores con intervenciones atribuidas\n\n' + warning
        body += 'Una ficha por identidad. Habla, pensamiento y registro incierto conservan su canal; una candidatura o mención no incorpora aquí.\n\n'
        for eid, route in sorted(routes.items()):
            if route['secondary_navigation']:
                proofs = route['secondary_navigation'][0]['evidence']
                body += '- ' + markdown_link(str(registry[eid].get('name', eid)), profile_paths[eid]) + f' · `{eid}` · ' + ', '.join(proof['utterance_id'] for proof in proofs) + '.\n'
        atomic(path, body)
        presentation_links += '- ' + markdown_link('Interlocutores con intervenciones atribuidas', path) + '\n'
        progress['presentation_applied'] = True
        progress['presentation_pending_kind_ids'] = [eid for eid, r in routes.items() if r['status'] == 'pending']
    dump(ROOT / 'Progreso.json', progress)
    atomic(ROOT / 'Indice.md', '# Atlas narrativo de Weakest Beast Tamer\n\n' + warning +
           '- ' + markdown_link('Cronología general', ROOT / 'cronologia.md') + '\n' +
           '- ' + markdown_link('Evidencia para ilustración', ROOT / 'evidencia-para-ilustracion.md') + '\n' +
           '- ' + markdown_link('Diálogos pendientes de atribuir', ROOT / 'dialogos' / 'pendientes.md') + '\n\n' +
           '- ' + markdown_link('Notas, variantes y dudas de lectura', ROOT / 'notas-y-dudas.md') + '\n\n' +
           '- ' + markdown_link('Escenas revisadas', ROOT / 'escenas' / 'Indice.md') + '\n\n' +
           ('- ' + markdown_link('Reconciliación, procedencia y dudas pendientes', ROOT / 'reconciliacion.md') + '\n\n' if projection else '') +
           ('## Índices por tipo\n\n' + presentation_links + '\n' if policy else '') +
           '## Fichas\n\n' + ''.join(index_rows) + '\n## Límites\n\n' +
           'Las partes 12 y 13 son transcripciones de YouTube de menor calidad y su numeración es provisional. '
           'Los diálogos conservan el inglés original. Este atlas no incorpora canon externo ni diseños inventados.\n')
    print(json.dumps({k: v for k, v in progress.items() if k != 'pending_windows'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reconciliation-snapshot', type=Path)
    parser.add_argument('--acceptance', type=Path)
    args = parser.parse_args()
    main(args.reconciliation_snapshot, args.acceptance)

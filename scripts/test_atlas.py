"""Evidence/coverage tests use tiny local canonical fixtures, no network or installs."""
import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

import atlas


class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output = self.root/'atlas'
        self.sources = []
        self.raw = {}
        for part, size in [(1, 7), (2, 3)]:
            segments = [dict(start=i*1.25,end=i*1.25+1,text=f'  Word {part}:{i}. “Raw”\t ') for i in range(size)]
            # Exercise embedded Unicode, whitespace, newlines and punctuation losslessness.
            segments[1]['text'] = '¿Exact?\n  New line — café.  '
            self.raw[part] = segments
            path = self.root/f'part-{part}.json'
            path.write_text(json.dumps(dict(complete=True,source=dict(model='fixture'),segments=segments)), encoding='utf-8')
            self.sources.append((part,path))
        self.manifest = atlas.build(self.output,self.sources,owned_size=3,context_size=1)
        self.windows = json.loads((self.output/'windows.json').read_text())
        self.rows = {}
        for part,_ in self.sources:
            for line in (self.output/f'corpus/parts/P{part:02d}.jsonl').read_text().splitlines():
                row = json.loads(line)
                self.rows[row['id']] = row

    def tearDown(self):
        self.temp.cleanup()

    def artifact(self, window_index=0):
        window = self.windows[window_index]
        owned = [f"P{window['part']:02d}-S{i+1:06d}" for i in range(atlas.id_index(window['owned_first_id']),atlas.id_index(window['owned_last_id'])+1)]
        return dict(window_id=window['id'],reviewed_segment_ids=owned,entities=[],claims=[],utterances=[],scenes=[],notes=[])

    def validate(self, data, registry=None):
        return atlas.validate_artifact(data,self.windows,self.rows,registry)

    def test_verbatim_unicode_and_full_partition(self):
        counts = {1:0,2:0}
        for row in self.rows.values():
            self.assertEqual(row['text'].encode('utf-8'),self.raw[row['part']][row['index']]['text'].encode('utf-8'))
            counts[row['part']] += 1
        self.assertEqual(counts,{1:7,2:3})
        self.assertEqual([w['owned_segment_count'] for w in self.windows],[3,3,1,3])
        owners = []
        for w in self.windows:
            owners += self.artifact(self.windows.index(w))['reviewed_segment_ids']
        self.assertEqual(sorted(owners),sorted(self.rows))
        self.assertEqual(len(owners),len(set(owners)))
        conn = sqlite3.connect(self.output/'corpus.sqlite')
        self.assertEqual(conn.execute('SELECT count(*) FROM window_ownership').fetchone()[0],10)
        self.assertEqual(conn.execute("SELECT count(*) FROM segment_fts WHERE segment_fts MATCH 'café'").fetchone()[0],2)
        conn.close()
        self.assertEqual(atlas.verify(self.output)['totals']['segments'],10)

    def test_context_exact_boundary_and_final_small_window(self):
        middle, final = self.windows[1:3]
        self.assertEqual((middle['context_first_id'],middle['context_last_id']),('P01-S000003','P01-S000007'))
        self.assertEqual(final['owned_segment_count'],1)
        self.assertEqual(final['context_last_id'],'P01-S000007')
        text = (self.output/middle['path']).read_text()
        self.assertIn('CONTEXT [P01-S000003',text)
        self.assertIn('OWNED [P01-S000004',text)
        self.assertNotIn('P02-S',text)

    def test_idempotent_no_mutation(self):
        before = {str(p.relative_to(self.output)):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.output.rglob('*') if p.is_file()}
        same = atlas.build(self.output,self.sources,owned_size=3,context_size=1)
        after = {str(p.relative_to(self.output)):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.output.rglob('*') if p.is_file()}
        self.assertEqual(self.manifest,same)
        self.assertEqual(before,after)

    def test_hash_mismatch_rejects_resume_and_validation(self):
        path = self.sources[0][1]
        data = json.loads(path.read_text());data['segments'][0]['text'] += ' changed'
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'mismatch'):
            atlas.build(self.output,self.sources,owned_size=3,context_size=1)
        with self.assertRaisesRegex(ValueError,'mismatch'):
            atlas.validate_files(self.output,[])

    def test_generated_tamper_rejected(self):
        (self.output/'windows/P01-W0001.txt').write_text('tampered')
        with self.assertRaisesRegex(ValueError,'artifact hash mismatch'):
            atlas.verify(self.output)

    def test_valid_quote_refs_and_registry(self):
        data = self.artifact()
        data['claims'] = [dict(subject='e1',predicate='sample',value='fixture',basis='explicit',refs=['P01-S000002'],quote='New line — café.')]
        data['utterances'] = [dict(refs=['P01-S000001'],text='Word',kind='speech',speaker='known',candidates=[],attribution='resolved')]
        self.assertEqual(self.validate(data,{'entities':[{'id':'known'}]}),[])
        self.assertTrue(any('unknown resolved speaker' in e for e in self.validate(data)))
        data['utterances'][0]['speaker'] = None
        self.assertEqual(self.validate(data),[])

    def test_coverage_missing_duplicate_extra_unknown(self):
        data = self.artifact()
        data['reviewed_segment_ids'].pop()
        self.assertTrue(any('missing owned' in e for e in self.validate(data)))
        data = self.artifact();data['reviewed_segment_ids'].append('P01-S000001')
        self.assertTrue(any('duplicate reviewed' in e for e in self.validate(data)))
        data = self.artifact();data['reviewed_segment_ids'].append('P01-S000004')
        self.assertTrue(any('non-owned reviewed' in e for e in self.validate(data)))
        data = self.artifact();data['window_id'] = 'P01-W9999'
        self.assertTrue(any('unknown window' in e for e in self.validate(data)))

    def test_context_allowed_but_never_owned_or_other_parts(self):
        data = self.artifact()
        data['claims'] = [dict(refs=['P01-S000004'],quote='Word 1:3.')]
        self.assertEqual(self.validate(data),[])
        data['claims'][0]['refs'] = ['P02-S000001']
        self.assertTrue(any('outside window' in e for e in self.validate(data)))
        data['claims'][0]['refs'] = ['P01-S999999']
        self.assertTrue(any('unknown reference' in e for e in self.validate(data)))

    def test_fabricated_quote_and_missing_refs_rejected(self):
        data = self.artifact()
        data['claims'] = [dict(refs=['P01-S000001'],quote='Made up.')]
        self.assertTrue(any('not an exact substring' in e for e in self.validate(data)))
        data['claims'] = [dict(quote='Word')]
        self.assertTrue(any('requires valid refs' in e for e in self.validate(data)))
        self.assertTrue(any('requires evidence refs' in e for e in self.validate(data)))

    def test_quote_preserves_whitespace(self):
        data = self.artifact()
        data['claims'] = [dict(refs=['P01-S000002'],quote='¿Exact? New line')]
        self.assertTrue(any('not an exact substring' in e for e in self.validate(data)))
        data['claims'][0]['quote'] = '¿Exact?\n  New line'
        self.assertEqual(self.validate(data),[])

    def test_progress_truthful_zero(self):
        progress = json.loads((self.output/'Progreso.json').read_text())
        self.assertTrue(progress['corpus_indexed'])
        self.assertFalse(progress['semantic_extraction_complete'])
        self.assertEqual(progress['reviewed_owned_segments'],0)

    def test_supplement_timestamp_labels_headers_and_raw_journal(self):
        raw = ("Capítulo 1: Sample title\n"
               "0:011 segundoOne second.\n"
               "1:081 minuto y 8 segundosMinute sample.\n"
               "1:00:001 horaHour sample.\n"
               "10:04:4310 horas, 4 minutos y 43 segundosLong sample.\n"
               "\nSincronizar con el tiempo del video").encode('utf-8')
        rows,journal,chapters,unknown = atlas.parse_supplement(raw,12)
        self.assertEqual(unknown,[])
        self.assertEqual([r['start'] for r in rows],[1,68,3600,36283])
        self.assertEqual([r['end'] for r in rows],[68,3600,36283,None])
        self.assertEqual([r['text'] for r in rows],['One second.','Minute sample.','Hour sample.','Long sample.'])
        self.assertEqual(''.join(e['raw_line'] for e in journal).encode('utf-8'),raw)
        self.assertEqual(len(chapters),1)
        self.assertIsNone(chapters[0]['start'])
        self.assertEqual(journal[-1]['kind'],'excluded_interface_footer')

    def test_supplement_unknown_lines_and_invalid_time_fail_without_omission(self):
        raw = b'0:000 segundosKnown.\nUnexplained content\n0:0119 segundosWrong duplicated label.\n'
        rows,journal,chapters,unknown = atlas.parse_supplement(raw,12)
        self.assertEqual(unknown,[2,3])
        self.assertEqual(''.join(e['raw_line'] for e in journal).encode(),raw)
        self.assertEqual(len(rows),1)
        with self.assertRaisesRegex(ValueError,'unparsed supplementary lines'):
            atlas.supplement_record(12,self.root/'test.txt',raw)

    def test_extension_preserves_prefix_semantics_and_extractions(self):
        original = {path: (self.output/path).read_bytes() for path in self.manifest['output_hashes'] if path not in ('corpus.sqlite','windows.json')}
        old_windows = copy.deepcopy(self.windows)
        progress = json.loads((self.output/'Progreso.json').read_text())
        progress.update(reviewed_owned_segments=7,reviewed_extraction_windows=2,custom_editorial_status='preserve')
        atlas.atomic_json(self.output/'Progreso.json',progress)
        extraction = self.output/'extractions/preserved.json'
        extraction.write_text('{"not": "touched by corpus builder"}')
        supplement = self.root/'supplement.txt'
        supplement.write_text('Capítulo 1: Added title\n0:000 segundosA distinct extra scene.\n0:055 segundosAnother segment.\nSincronizar con el tiempo del video',encoding='utf-8')
        updated = atlas.append_supplements(self.output,[(3,supplement)])
        self.assertEqual(updated['sources'][:2],self.manifest['sources'])
        self.assertEqual(updated['totals']['segments'],12)
        self.assertEqual(json.loads((self.output/'windows.json').read_text())[:len(old_windows)],old_windows)
        for path,raw in original.items():
            self.assertEqual((self.output/path).read_bytes(),raw)
        self.assertEqual(extraction.read_text(),'{"not": "touched by corpus builder"}')
        progress_after = json.loads((self.output/'Progreso.json').read_text())
        self.assertEqual(progress_after['reviewed_owned_segments'],7)
        self.assertEqual(progress_after['custom_editorial_status'],'preserve')
        self.assertEqual(progress_after['total_parts'],3)
        self.assertEqual(atlas.append_supplements(self.output,[(3,supplement)]),updated)
        self.assertIsNone(json.loads((self.output/'corpus/parts/P03.jsonl').read_text().splitlines()[-1])['end'])
        self.assertEqual((self.output/'supplementary/P03-raw.txt').read_bytes(),supplement.read_bytes())
        self.assertIn('unknown]',(self.output/'windows/P03-W0001.txt').read_text())

    def test_extension_changed_prefix_rejected(self):
        with self.assertRaisesRegex(ValueError,'changed existing source'):
            atlas.append_supplements(self.output,[(2,self.root/'other.txt')])
        with self.assertRaisesRegex(ValueError,'contiguous'):
            atlas.append_supplements(self.output,[(4,self.root/'other.txt')])

    def test_duplicate_copy_rejected(self):
        loaded = atlas.load_sources(self.sources)
        copied_record = dict(loaded[0][0],part=3)
        with self.assertRaisesRegex(ValueError,'near-entire transcript copy'):
            atlas.reject_near_copies(loaded+[(copied_record,loaded[0][1])],{3})

    def test_atomic_extension_rolls_back_interrupted_promotion(self):
        stage = self.root/'stage'
        stage.mkdir()
        old_manifest = (self.output/'manifest.json').read_bytes()
        old_progress = (self.output/'Progreso.json').read_bytes()
        (stage/'manifest.json').write_text('{"replacement":true}')
        (stage/'Progreso.json').write_text('{"changed":true}')
        (stage/'new-file.txt').write_text('new artifact')
        real_replace = atlas.os.replace
        def fail_new(source,dest):
            if Path(dest).name == 'new-file.txt':
                raise OSError('simulated promotion failure')
            return real_replace(source,dest)
        with mock.patch.object(atlas.os,'replace',side_effect=fail_new):
            with self.assertRaisesRegex(OSError,'simulated'):
                atlas.promote_extension(self.output,stage)
        self.assertEqual((self.output/'manifest.json').read_bytes(),old_manifest)
        self.assertEqual((self.output/'Progreso.json').read_bytes(),old_progress)
        self.assertFalse((self.output/'new-file.txt').exists())
        self.assertFalse((self.output/'.append-transaction').exists())
        atlas.verify(self.output)

    def test_policy_mismatch_rejects_resume(self):
        with self.assertRaisesRegex(ValueError,'policy mismatch'):
            atlas.build(self.output,self.sources,owned_size=4,context_size=1)


if __name__ == '__main__':
    unittest.main()

"""Evidence corruption and material rendering-regression tests, no real corpus edits."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

import atlas
import render_atlas as render


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = {
            'P01-S000001': dict(id='P01-S000001', part=1, index=0, start=0, end=1, text='😀 “Café,”'),
            'P01-S000002': dict(id='P01-S000002', part=1, index=1, start=1, end=2, text='Ren said. No. No.'),
        }
        self.sources = {1: dict(path='/fixture.json', sha256='frozen')}

    def test_unicode_spans_cross_boundaries_and_keep_source_identity(self):
        refs = list(self.rows)
        result = render.exact_spans('Café,” Ren said.', refs, self.rows, self.sources, {})
        self.assertEqual(result['span_selection_status'], 'exact')
        self.assertEqual([s['quote'] for s in result['spans']], ['Café,”', 'Ren said.'])
        self.assertEqual(result['spans'][0]['char_start'], 3)
        for span in result['spans']:
            original = self.rows[span['segment_id']]
            self.assertEqual(original['text'][span['char_start']:span['char_end']], span['quote'])
            self.assertEqual(span['source_sha256'], 'frozen')
            self.assertEqual(span['json_pointer'], f'/segments/{original["index"]}/text')

    def test_repetition_not_silently_assigned_first_occurrence(self):
        result = render.exact_spans('No.', ['P01-S000002'], self.rows, self.sources, {})
        self.assertEqual(result['span_selection_status'], 'ambiguous_repetition')
        self.assertEqual(len(result['candidate_spans']), 2)
        self.assertEqual(result['spans'], [])

    def test_paraphrase_and_whitespace_only_are_rejected(self):
        for quote in ('Cafe', '   '):
            with self.assertRaises(ValueError):
                render.exact_spans(quote, ['P01-S000001'], self.rows, self.sources, {})

    def test_supplement_uses_original_line_offsets_and_unknown_end(self):
        row = dict(id='P12-S000001', part=12, index=0, start=0, end=None, text='Huge surprise.')
        raw = dict(line_number=2, raw_line='0:000 segundosHuge surprise.\n')
        result = render.exact_spans('surprise.', [row['id']], {row['id']: row},
            {12: dict(path='/pasted.txt', sha256='pasted', metadata={'source_quality': 'lower_youtube_autotranscript'})}, {row['id']: raw})
        span = result['spans'][0]
        self.assertEqual(raw['raw_line'][span['source_char_start']:span['source_char_end']], 'surprise.')
        self.assertIsNone(span['json_pointer'])
        self.assertIsNone(span['segment_end'])
        self.assertEqual(span['raw_line_number'], 2)


class RenderingRegressionTests(unittest.TestCase):
    def test_alias_observations_inbound_edges_scene_events_and_notes_survive(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            (project / 'scripts').mkdir()
            shutil.copyfile(Path(atlas.__file__), project / 'scripts' / 'atlas.py')
            source = project / 'source.json'
            source.write_text(json.dumps({'complete': True, 'segments': [
                dict(start=0, end=1, text='Ren said: hello.'),
                dict(start=1, end=2, text='His parents watched in the hall.'),
                dict(start=2, end=3, text='Rin danced in formal clothes.'),
            ]}))
            output = project / 'atlas'
            atlas.build(output, [(1, source)], owned_size=2, context_size=1)
            extract = output / 'extractions'
            extract.mkdir(exist_ok=True)
            entities = [dict(local_id='ren', name='Ren', kind='character', aliases=[]),
                        dict(local_id='parents', name='Parents', kind='group', aliases=[]),
                        dict(local_id='hall', name='Hall', kind='place', aliases=[])]
            first = dict(window_id='P01-W0001', reviewed_segment_ids=['P01-S000001', 'P01-S000002'],
                entities=entities, claims=[dict(claim_id='C1', subject='parents', object_entity='ren',
                    predicate='relationship', value='Son sus padres.', refs=['P01-S000002'],
                    quote='His parents watched in the hall.', basis='explicit', event_ids=['E1'])],
                utterances=[dict(utterance_id='U1', speaker='ren', refs=['P01-S000001'], text='hello.',
                    kind='speech', attribution_refs=['P01-S000001'])],
                scenes=[dict(scene_id='SC1', refs=['P01-S000001'], description='En el salón.',
                    setting_ids=['hall'], event_ids=['E1'])],
                chronology=[dict(event_id='E1', refs=['P01-S000001'], description='Saludo.', participants=['ren'])],
                notes=['No fusionar Jean y Ron sin evidencia.'])
            second = dict(window_id='P01-W0002', reviewed_segment_ids=['P01-S000003'],
                entities=[dict(local_id='ren', name='Ren', kind='character', aliases=['Rin'])],
                claims=[dict(claim_id='C2', subject='ren', predicate='clothing', value='Ropa formal.',
                    refs=['P01-S000003'], quote='formal clothes.', basis='explicit', event_ids=['E2'])],
                utterances=[], scenes=[dict(scene_id='SC2', refs=['P01-S000003'], description='Baile.',
                    setting_ids=['hall'], event_ids=['E2'])],
                chronology=[dict(event_id='E2', refs=['P01-S000003'], description='Baile.', participants=['ren'])], notes=[])
            # Same supporting text/bindings cannot erase distinct source IDs,
            # including records with different epistemic annotations.
            first['claims'].append({**first['claims'][0], 'claim_id': 'C3', 'modality': 'reported'})
            first['utterances'].append({**first['utterances'][0], 'utterance_id': 'U2', 'kind': 'uncertain'})
            first['utterances'][0]['attribution_evidence'] = dict(
                refs=['P01-S000001'], quote='Ren said: hello.', basis='explicit', evidence_ids=[])
            first['utterances'][0]['quote'] = 'hello'
            for data in (first, second):
                (extract / (data['window_id'] + '.json')).write_text(json.dumps(data))
            with mock.patch.object(render, 'PROJECT', project), mock.patch.object(render, 'ROOT', output), contextlib.redirect_stdout(io.StringIO()):
                render.main()
            ren = (output / 'personajes' / 'ren.md').read_text()
            self.assertIn('Rin', ren)
            self.assertIn('parents', ren)
            self.assertIn('C1', ren)
            self.assertIn('E2', (output / 'lugares' / 'hall.md').read_text())
            self.assertIn('formal clothes.', (output / 'evidencia-para-ilustracion.md').read_text())
            self.assertIn('Jean', (output / 'notas-y-dudas.md').read_text())
            evidence = json.loads((output / 'evidencias.json').read_text())
            self.assertTrue(all(e['spans'][0]['source_sha256'] for e in evidence))
            progress = json.loads((output / 'Progreso.json').read_text())
            self.assertEqual(progress['status'], 'extraction_complete_review_pending')
            self.assertFalse(progress['attribution_review_complete'])
            records = json.loads((output / 'datos.json').read_text())
            self.assertEqual({r['_id'] for r in records['claims']}, {'C1', 'C2', 'C3'})
            self.assertEqual({r['_id'] for r in records['utterances']}, {'U1', 'U2'})
            self.assertEqual(next(r for r in records['claims'] if r['_id'] == 'C3')['modality'], 'reported')
            self.assertIn('C3', ren)
            dialogue = (output / 'dialogos' / 'ren.md').read_text()
            self.assertIn('U1', dialogue)
            self.assertIn('U2', dialogue)
            speech = next(r for r in records['utterances'] if r['_id'] == 'U1')
            self.assertEqual(speech['attribution_evidence'], first['utterances'][0]['attribution_evidence'])
            self.assertEqual(speech['quote'], 'hello')
            self.assertTrue(speech['derived_attribution_evidence']['spans'][0]['source_sha256'])

            # Exercise the actual engine/renderer boundary, not a mocked map.
            second['entities'][0].update(local_id='ren-late', name='Rin')
            second['claims'][0]['subject'] = 'ren-late'
            second['scenes'][0]['participants'] = ['ren-late']
            second['chronology'][0]['participants'] = ['ren-late']
            second['utterances'] = [dict(utterance_id='U3', speaker='ren-late',
                refs=['P01-S000003'], text='danced', kind='uncertain',
                attribution_refs=['P01-S000003'])]
            (extract / 'P01-W0002.json').write_text(json.dumps(second))
            frozen_originals = {p: p.read_bytes() for p in extract.glob('*.json')}
            sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
            corpus = output / 'corpus' / 'parts' / 'P01.jsonl'
            evidence = [dict(refs=['P01-S000003'], quote='Rin danced in formal clothes.',
                spans=[dict(segment_id='P01-S000003', char_start=0, char_end=len('Rin danced in formal clothes.'),
                    quote='Rin danced in formal clothes.',
                    source_snapshot_path='atlas/corpus/parts/P01.jsonl', source_snapshot_sha256=sha(corpus),
                    source_path=str(source), source_sha256=sha(source), json_pointer='/segments/2/text')])]
            review = dict(decisions=[dict(decision_id='D-link', status='supported', operation='same_entity',
                source_entity_ids=['ren-late'], target_entity_id='ren', evidence=evidence, checkpoints=[]),
                dict(decision_id='D-pending', status='uncertain', operation='name_label',
                    source_entity_ids=['ren'], target_entity_id='ren', evidence=evidence, checkpoints=[])],
                scoped_reference_corrections=[], open_issues=[dict(description='Fixture identity still uncertain.')])
            review_path = project / 'editorial' / 'review.json'
            review_path.parent.mkdir()
            review_path.write_text(json.dumps(review))
            ledger = dict(schema_version=1, reviews=[dict(path='editorial/review.json', sha256=sha(review_path),
                accepted_decision_ids=['D-link'], accepted_proposal_ids=[])])
            ledger_path = project / 'editorial' / 'acceptance.json'
            ledger_path.write_text(json.dumps(ledger))
            active = project / 'editorial' / 'reconciliation' / 'active-render.json'
            active.parent.mkdir()
            active.write_text(json.dumps(dict(schema_version=1, acceptance_path='editorial/acceptance.json',
                acceptance_sha256=sha(ledger_path))))
            with mock.patch.object(render, 'PROJECT', project), mock.patch.object(render, 'ROOT', output), contextlib.redirect_stdout(io.StringIO()):
                render.main()
            for path, original in frozen_originals.items():
                self.assertEqual(path.read_bytes(), original)
            records = json.loads((output / 'datos.json').read_text())
            self.assertEqual({r['_id'] for r in records['claims']}, {'C1', 'C2', 'C3'})
            self.assertEqual({r['_id'] for r in records['utterances']}, {'U1', 'U2', 'U3'})
            self.assertEqual(next(r for r in records['claims'] if r['_id'] == 'C2')['subject'], 'ren')
            self.assertEqual(next(r for r in records['utterances'] if r['_id'] == 'U3')['speaker'], 'ren')
            self.assertEqual(next(r for r in records['utterances'] if r['_id'] == 'U1')['quote'], 'hello')
            self.assertIn('U3', (output / 'dialogos' / 'ren.md').read_text())
            self.assertIn('E2', (output / 'personajes' / 'ren.md').read_text())
            self.assertIn('ren.md', (output / 'personajes' / 'ren-late.md').read_text())
            projection = json.loads((output / 'reconciliacion.json').read_text())
            self.assertEqual(projection['canonical_map']['ren-late'], 'ren')
            self.assertEqual(len(projection['pending_decisions']), 1)
            self.assertIn('D-pending', (output / 'reconciliacion.json').read_text())
            self.assertTrue(json.loads((output / 'Progreso.json').read_text())['reconciliation_applied'])
            self.assertIn('reconciliacion.md', (output / 'Indice.md').read_text())
            original_output = (output / 'datos.json').read_bytes()
            ledger_path.write_text(json.dumps(dict(schema_version=1, reviews=[])))
            with mock.patch.object(render, 'PROJECT', project), mock.patch.object(render, 'ROOT', output):
                with self.assertRaisesRegex(ValueError, 'ledger hash changed'):
                    render.main()
            self.assertEqual((output / 'datos.json').read_bytes(), original_output)
            active.unlink()
            with mock.patch.object(render, 'PROJECT', project), mock.patch.object(render, 'ROOT', output):
                with self.assertRaisesRegex(ValueError, 'requires its active ledger'):
                    render.main()
            self.assertEqual((output / 'datos.json').read_bytes(), original_output)

    def test_physical_correction_annotation_keeps_named_mistake_visible(self):
        rows = {'P01-S000001': dict(text='She was Leora.', part=1, index=0, start=0, end=1)}
        record = dict(refs=['P01-S000001'], quote='She was Leora.', value='Physical patient corrected.',
            _reconciliation_annotations=[dict(expected_before='luna', proposed_after='leora',
                proposal_id='P-physical', preserve_epistemic_fact=dict(mistaken_label='Luna',
                    revealed_correction_refs=['P01-S000001']))])
        markdown = render.record_markdown(record, rows, 'C-physical')
        self.assertIn('Reconocimiento narrado conservado', markdown)
        self.assertIn('«Luna»', markdown)
        self.assertIn('`luna` → `leora`', markdown)
        self.assertIn('P-physical', markdown)
        self.assertIn('She was Leora.', markdown)


class ProjectionBoundaryTests(unittest.TestCase):
    """Real engine fixtures for publication-boundary failures found independently."""
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)
        (self.project / 'scripts').mkdir()
        shutil.copyfile(Path(atlas.__file__), self.project / 'scripts' / 'atlas.py')
        self.output = self.project / 'atlas'
        self.source = self.project / 'source.json'
        self.text = 'Luna. The captive was Leora.'
        self.source.write_text(json.dumps(dict(complete=True, segments=[dict(start=0, end=1, text=self.text)])))
        atlas.build(self.output, [(1, self.source)], owned_size=2, context_size=1)
        self.checkpoint = self.output / 'extractions' / 'P01-W0001.json'
        self.checkpoint.parent.mkdir(exist_ok=True)
        self.checkpoint.write_text(json.dumps(dict(window_id='P01-W0001',
            reviewed_segment_ids=['P01-S000001'],
            entities=[dict(local_id=eid, name=eid, kind=kind, aliases=[]) for eid, kind in
                [('luna', 'character'), ('leora', 'character'), ('Leora', 'character'), ('hall', 'place')]],
            claims=[dict(claim_id='shared', subject='luna', predicate='capture',
                value='Identificación física corregida.', refs=['P01-S000001'], quote=self.text, basis='explicit')],
            utterances=[dict(utterance_id='shared', speaker='luna', kind='speech', text='Luna.',
                refs=['P01-S000001'], attribution_refs=['P01-S000001'])],
            scenes=[], chronology=[], notes=[])))
        corpus = self.output / 'corpus' / 'parts' / 'P01.jsonl'
        evidence = [dict(refs=['P01-S000001'], quote=self.text, spans=[dict(segment_id='P01-S000001',
            char_start=0, char_end=len(self.text), quote=self.text,
            source_snapshot_path='atlas/corpus/parts/P01.jsonl', source_snapshot_sha256=self.sha(corpus),
            source_path=str(self.source), source_sha256=self.sha(self.source), json_pointer='/segments/0/text')])]
        self.review = dict(decisions=[dict(decision_id='D-link', operation='same_entity', status='supported',
            source_entity_ids=['Leora'], target_entity_id='leora', evidence=evidence, checkpoints=[])],
            scoped_reference_corrections=[dict(proposal_id='P-physical', decision_id='D-link', status='supported',
                checkpoint='atlas/extractions/P01-W0001.json', checkpoint_sha256=self.sha(self.checkpoint),
                record_kind='claims', record_id='shared', json_pointer='/claims/0/subject',
                expected_before='luna', proposed_after='leora', evidence=evidence,
                preserve_epistemic_fact=dict(mistaken_label='Luna', viewpoint_entities=['luna'],
                    revealed_correction_refs=['P01-S000001']))], open_issues=[])
        self.review_path = self.project / 'editorial' / 'review.json'
        self.review_path.parent.mkdir()
        self.ledger_path = self.project / 'editorial' / 'acceptance.json'
        self.active_path = self.project / 'editorial' / 'reconciliation' / 'active-render.json'
        self.active_path.parent.mkdir()
        self.freeze_review()

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def freeze_review(self, accepted_decisions=('D-link',)):
        self.review_path.write_text(json.dumps(self.review))
        self.ledger_path.write_text(json.dumps(dict(schema_version=1, reviews=[dict(
            path='editorial/review.json', sha256=self.sha(self.review_path),
            accepted_decision_ids=list(accepted_decisions), accepted_proposal_ids=['P-physical'])])))
        self.active_path.write_text(json.dumps(dict(schema_version=1,
            acceptance_path='editorial/acceptance.json', acceptance_sha256=self.sha(self.ledger_path))))

    def run_renderer(self):
        with mock.patch.object(render, 'PROJECT', self.project), mock.patch.object(render, 'ROOT', self.output), contextlib.redirect_stdout(io.StringIO()):
            render.main()

    def atlas_bytes(self):
        return {str(p.relative_to(self.output)): p.read_bytes() for p in self.output.rglob('*') if p.is_file()}

    def test_ledger_swap_between_active_freeze_and_consumption_rejects_before_publication(self):
        before = self.atlas_bytes()
        freeze = render.active_reconciliation_snapshot

        def swap(paths, manifest):
            frozen = freeze(paths, manifest)
            self.ledger_path.write_text(json.dumps(dict(schema_version=1, reviews=[])))
            return frozen

        with mock.patch.object(render, 'active_reconciliation_snapshot', side_effect=swap):
            with self.assertRaisesRegex(ValueError, 'ledger hash changed before projection'):
                self.run_renderer()
        self.assertEqual(self.atlas_bytes(), before)

    def test_same_record_id_in_different_domains_keeps_correction_on_claim_only(self):
        self.run_renderer()
        records = json.loads((self.output / 'datos.json').read_text())
        self.assertEqual(records['claims'][0]['subject'], 'leora')
        self.assertEqual(records['claims'][0]['_reconciliation_annotations'][0]['proposal_id'], 'P-physical')
        self.assertNotIn('_reconciliation_annotations', records['utterances'][0])
        self.assertNotIn('Reconocimiento narrado conservado', (self.output / 'dialogos' / 'luna.md').read_text())

    def test_case_colliding_alias_does_not_overwrite_its_own_canonical_ficha(self):
        self.run_renderer()
        profile = (self.output / 'personajes' / 'leora.md').read_text()
        self.assertIn('Identificación física corregida.', profile)
        self.assertIn('Referencias originales conservadas:', profile)
        self.assertFalse(profile.startswith('# Referencia de identidad conservada'))
        self.assertTrue((self.output / 'dialogos' / 'leora.md').read_text().startswith('# Diálogos y pensamientos atribuidos:'))

    def test_nullable_speaker_correction_keeps_notice_in_pending_dialogue(self):
        self.review['scoped_reference_corrections'][0].update(record_kind='utterances',
            json_pointer='/utterances/0/speaker', proposed_after=None)
        self.freeze_review()
        self.run_renderer()
        records = json.loads((self.output / 'datos.json').read_text())
        self.assertIsNone(records['utterances'][0]['speaker'])
        self.assertNotIn('_reconciliation_annotations', records['claims'][0])
        pending = (self.output / 'dialogos' / 'pendientes.md').read_text()
        self.assertIn('P-physical', pending)
        self.assertIn('Reconocimiento narrado conservado', pending)
        self.assertIn('«Luna»', pending)
        self.assertNotIn('## shared', (self.output / 'dialogos' / 'luna.md').read_text())

    def test_distinct_canonical_slug_collision_rejects_before_publication(self):
        self.freeze_review(accepted_decisions=())
        before = self.atlas_bytes()
        with self.assertRaisesRegex(ValueError, 'output path collision'):
            self.run_renderer()
        self.assertEqual(self.atlas_bytes(), before)

    def test_unknown_or_malformed_revelation_refs_do_not_partially_publish(self):
        for invalid in (['P01-S999999'], 'P01-S000001'):
            with self.subTest(refs=invalid):
                self.review['scoped_reference_corrections'][0]['preserve_epistemic_fact']['revealed_correction_refs'] = invalid
                self.freeze_review()
                before = self.atlas_bytes()
                with self.assertRaisesRegex(ValueError, 'revelation references'):
                    self.run_renderer()
                self.assertEqual(self.atlas_bytes(), before)


if __name__ == '__main__':
    unittest.main()

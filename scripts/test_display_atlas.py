"""Presentation boundary risks; no production rendering or semantic acceptance."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import display_atlas as display


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class DisplayPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        kinds = {
            'character': 'narrative_actors', 'creature_individual': 'organism_individuals',
            'species': 'taxa', 'beast_form': 'forms_states',
            'beast_population': 'biological_collectives', 'anatomy': 'biological_materials',
            'species_or_form': 'mixed_level_unresolved', 'calendar': 'texts_anchors',
            'time_period': 'texts_anchors', 'character_mentioned_in_forgery': 'reported_referents',
            'beast_group_legend': 'representations', 'object': 'objects',
        }
        rows = [dict(raw_kind=k, display_family=f, proposed_primary_directory='reference/',
                     secondary_indexes=[], display_badges=['Procedencia conservada'],
                     candidate_display_families=['taxa', 'forms_states'] if k == 'species_or_form' else [],
                     record_semantic_review_required=f == 'mixed_level_unresolved',
                     applied=False, identity_operation=None, status='proposed_display_only')
                for k, f in kinds.items()]
        common = dict(status='proposal_not_applied', applied=False, source_coverage_claim=False,
                      snapshot_path='snapshot.json', snapshot_sha256='1' * 64)
        self.kind = dict(common, routing_rules=rows, raw_kind_count=len(rows), routing_rule_count=len(rows))
        self.temporal = dict(common, routing_rules=[
            dict(raw_temporal_mode=k, display_label=label, presentation_family=f, applied=False)
            for k, label, f in [('present_scene', 'Escena en curso', 'scene'),
                                ('anticipation', 'Anticipación', 'anticipated'),
                                ('uncertain', 'Tiempo incierto', 'unknown'),
                                ('personal_memory', 'Recuerdo personal', 'subjective_memory')]],
            raw_temporal_mode_count=4)
        self.gaps = dict(common)
        self.contract = dict(status=display.CONTRACT_STATUS, applied=False,
                             identity_or_fact_acceptance=False, reviewer='/root',
                             choices=dict(display.EXPECTED_CHOICES), proposal_hashes={},
                             reviewed_rule_counts=dict(raw_kind_rules=len(rows), raw_temporal_modes=4))
        self.write_all()

    def write(self, path, data):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(data, ensure_ascii=False).encode()
        p.write_bytes(raw)
        return sha(raw)

    def write_all(self):
        self.contract['proposal_hashes'] = {p: self.write(p, d) for p, d in (
            (display.KIND_PATH, self.kind), (display.TEMPORAL_PATH, self.temporal),
            (display.GAPS_PATH, self.gaps))}
        self.pin = self.write(display.CONTRACT_PATH, self.contract)

    def load(self):
        return display.load_policy(self.root, expected_contract_sha256=self.pin)

    def line(self, **changes):
        value = dict(utterance_id='U1', speaker='fungus', text='I always could',
                     kind='thought', refs=['P05-S007604'], attribution_refs=['P05-S007604'])
        value.update(changes)
        return value

    def test_spanish_core_and_stage_directories(self):
        p = self.load()
        for k, directory in [('character', 'personajes/'), ('creature_individual', 'bestiario/individuos/'),
            ('species', 'bestiario/especies/'), ('beast_form', 'formas/'),
            ('beast_population', 'bestiario/colectivos/'), ('species_or_form', 'pendientes/tipos-mixtos/')]:
            self.assertEqual(p.kind_route(k)['directory'], directory)
        self.assertEqual(p.kind_route('anatomy')['family_label'], 'Anatomía, órganos y material biológico')

    def test_calendar_and_period_are_chronology_references(self):
        for k in ('calendar', 'time_period'):
            row = self.load().kind_route(k)
            self.assertEqual(row['directory'], 'cronologia/referencias/')
            self.assertEqual(row['raw_kind'], k)

    def test_mixed_levels_preserve_alternatives_without_normalization(self):
        p = self.load()
        result = p.entity_route(dict(local_id='form1', kind='species_or_form', modality='uncertain'))
        self.assertEqual(result['record']['kind'], 'species_or_form')
        self.assertEqual([r['raw_proposal_family'] for r in result['candidate_families']], ['taxa', 'forms_states'])
        self.assertTrue(result['classification_review_required'])
        self.assertEqual(result['secondary_navigation'], [])

    def test_represented_or_forged_referents_do_not_become_present_people(self):
        p = self.load()
        for kind in ('character_mentioned_in_forgery', 'beast_group_legend'):
            entity = dict(local_id='text-person', kind=kind, modality='reported', value='A forged marriage.')
            row = p.entity_route(entity)
            self.assertTrue(row['directory'].startswith('representaciones/'))
            self.assertEqual(row['record'], entity)
            self.assertNotIn('present', row)

    def test_organism_alone_never_gets_actor_or_dialogue_index(self):
        row = self.load().entity_route(dict(local_id='fungus', kind='creature_individual', name='Talker'))
        self.assertEqual(row['secondary_navigation'], [])

    def test_actual_attributed_thought_links_same_id_and_channel(self):
        entity = dict(local_id='fungus', kind='creature_individual')
        row = self.load().entity_route(entity, attributed_lines=[self.line()])
        self.assertEqual([x['directory'] for x in row['secondary_navigation']], ['personajes/', 'dialogos/'])
        self.assertTrue(all(x['entity_id'] == 'fungus' for x in row['secondary_navigation']))
        self.assertEqual(row['secondary_navigation'][0]['evidence'][0]['raw_kind'], 'thought')
        self.assertNotIn('audible', row)

    def test_attribution_hints_retain_hypothesis_uncertainty_and_full_original_line(self):
        line = self.line(modality='hypothetical', certainty='uncertain', basis='explicit',
                         story_onset=None, source_quality='lower', extra={'preserve': [1]})
        original = copy.deepcopy(line)
        row = self.load().entity_route(dict(local_id='fungus', kind='creature_individual'),
                                       attributed_lines=[line])
        proof = row['secondary_navigation'][0]['evidence'][0]
        self.assertEqual(proof['record'], original)
        self.assertEqual({f['field']: f['value'] for f in proof['context_fields']}['modality'], 'hypothetical')
        proof['record']['extra']['preserve'].append(2)
        self.assertEqual(line, original)

    def test_candidate_mentioned_or_different_speaker_is_not_attribution(self):
        rows = [self.line(speaker=None, candidates=['fungus']), self.line(speaker='other'),
                dict(text='fungus spoke', refs=['P05-S007604'], mentioned_entities=['fungus'])]
        result = self.load().entity_route(dict(local_id='fungus', kind='creature_individual'), attributed_lines=rows)
        self.assertEqual(result['secondary_navigation'], [])

    def test_matching_line_without_evidence_stays_pending(self):
        for changes in [dict(attribution_refs=[]), dict(refs=[]), dict(refs=['placeholder']),
                        dict(text=' '), dict(utterance_id=None)]:
            row = self.load().entity_route(dict(local_id='fungus', kind='creature_individual'),
                                           attributed_lines=[self.line(**changes)])
            self.assertEqual(row['secondary_navigation'], [])
            self.assertIn('matching_line_has_incomplete_attribution_evidence', row['issues'])

    def test_attribution_evidence_adapter_requires_refs(self):
        line = self.line()
        del line['attribution_refs']
        line['attribution_evidence'] = {'refs': ['P05-S007604'], 'quote': 'the fungus said'}
        row = self.load().entity_route(dict(local_id='fungus', kind='creature_individual'), attributed_lines=[line])
        self.assertEqual(row['secondary_navigation'][-1]['entity_id'], 'fungus')

    def test_conflicting_speaker_bindings_fail(self):
        with self.assertRaises(display.DisplayPolicyError):
            self.load().entity_route(dict(local_id='fungus', kind='creature_individual'),
                                     attributed_lines=[self.line(speaker_id='other')])

    def test_structured_speaker_shapes_keep_same_navigation_and_original_proof(self):
        entity = dict(local_id='fungus', kind='creature_individual')
        for wrapper in ({'id': 'fungus', 'confidence': 'explicit'}, {'local_id': 'fungus'}):
            with self.subTest(wrapper=wrapper):
                line = self.line(speaker=wrapper, uncertainty={'scope': ['thought']})
                original = copy.deepcopy(line)
                result = self.load().entity_route(entity, attributed_lines=[line])
                self.assertEqual([x['directory'] for x in result['secondary_navigation']], ['personajes/', 'dialogos/'])
                self.assertEqual(result['secondary_navigation'][0]['evidence'][0]['record'], original)
                self.assertEqual(line, original)

    def test_equivalent_structured_and_scalar_speaker_fields_are_consistent(self):
        for speaker, speaker_id in [({'id': 'fungus'}, 'fungus'),
                                    ('fungus', {'local_id': 'fungus'}),
                                    ({'local_id': 'fungus'}, {'id': 'fungus'})]:
            result = self.load().entity_route(dict(local_id='fungus', kind='creature_individual'),
                attributed_lines=[self.line(speaker=speaker, speaker_id=speaker_id)])
            self.assertEqual(len(result['secondary_navigation']), 2)
        result = self.load().entity_route(dict(local_id='fungus', kind='creature_individual'),
            attributed_lines=[self.line(speaker={'id': None})])
        self.assertEqual(result['secondary_navigation'], [])

    def test_malformed_ambiguous_or_conflicting_structured_speakers_reject(self):
        for wrapper in ({'id': 'fungus', 'local_id': 'fungus'}, {'confidence': 'explicit'},
                        {'id': {'id': 'fungus'}}, {'id': 1}, {'id': ''}, True):
            with self.subTest(wrapper=wrapper):
                with self.assertRaises(display.DisplayPolicyError):
                    self.load().entity_route(dict(local_id='fungus', kind='creature_individual'),
                        attributed_lines=[self.line(speaker=wrapper)])
        with self.assertRaises(display.DisplayPolicyError):
            self.load().entity_route(dict(local_id='fungus', kind='creature_individual'),
                attributed_lines=[self.line(speaker={'id': 'fungus'}, speaker_id={'local_id': 'other'})])

    def test_upstream_stable_id_is_explicit_not_inferred_or_written_back(self):
        raw = dict(local_id='old-id', kind='creature_individual', components=['species'])
        result = self.load().entity_route(raw, stable_entity_id='canonical-id',
                                         attributed_lines=[self.line(speaker='canonical-id')])
        self.assertEqual(result['entity_id'], 'canonical-id')
        self.assertEqual(result['record'], raw)
        self.assertEqual(result['secondary_navigation'][0]['entity_id'], 'canonical-id')
        self.assertEqual(raw['local_id'], 'old-id')

    def test_entity_record_quality_and_nested_unknown_fields_are_detached(self):
        raw = dict(local_id='fungus', kind='creature_individual', refs=['P05-S007604'],
                   form_id='form', story_onset=None, modality='reported',
                   unrecognized={'training': ['not inferred']})
        meta = dict(source_quality='lower_youtube_autotranscript', timing={'end': None})
        before = copy.deepcopy((raw, meta))
        result = self.load().entity_route(raw, source_metadata=meta)
        self.assertEqual((raw, meta), before)
        self.assertEqual(result['source_metadata'], meta)
        result['record']['unrecognized']['training'].append('changed')
        result['source_metadata']['timing']['end'] = 4
        self.assertEqual((raw, meta), before)
        self.assertNotIn('instructors', result)

    def test_unknown_kind_does_not_drop_any_record(self):
        for kind in ('future_kind', None, ['beast', 'human']):
            record = dict(local_id='x', kind=kind, refs=['P01-S000001'], value='keep')
            result = self.load().entity_route(record)
            self.assertEqual(result['status'], 'pending')
            self.assertEqual(result['record'], record)
            self.assertEqual(result['raw_kind'], kind)
            self.assertTrue(result['directory'].startswith('pendientes/'))

    def test_temporal_facets_preserve_onset_form_viewpoint_and_uncertainty(self):
        raw = dict(event_id='E1', temporal_mode='personal_memory', story_onset=None,
                   duration_literal='years', form_id='child-form', basis='explicit',
                   modality='reported', certainty='uncertain', reporter_id='x',
                   revealed_at_segment='P01-S000002', relative_constraints=[{'after': 'E0'}])
        row = self.load().temporal_route(raw, source_metadata={'source_quality': 'lower'})
        self.assertEqual(row['raw_temporal_mode'], 'personal_memory')
        self.assertEqual(row['record'], raw)
        self.assertEqual({x['field']: x['value'] for x in row['context_fields']}['story_onset'], None)
        self.assertEqual(row['source_metadata'], {'source_quality': 'lower'})
        self.assertNotIn('date', row)

    def test_anticipation_text_cannot_create_observed_change_or_subtype(self):
        p = self.load()
        for text in ('I predict a dark tunnel.', 'We plan to go.', 'The prophecy happened yesterday.'):
            raw = dict(temporal_mode='anticipation', description=text, modality='hypothetical')
            row = p.temporal_route(raw)
            self.assertEqual(row['family'], 'anticipacion')
            self.assertIsNone(row['future_content_subtype'])
            self.assertEqual(row['record'], raw)

    def test_unknown_temporal_modes_and_missing_are_explicit(self):
        for raw in ({}, {'temporal_mode': None}, {'temporal_mode': 'Present_Scene'},
                    {'temporal_mode': {'future': 'unknown'}}):
            row = self.load().temporal_route(raw)
            self.assertEqual(row['status'], 'pending')
            self.assertEqual(row['record'], raw)
            self.assertEqual(row['temporal_mode_field_present'], 'temporal_mode' in raw)

    def test_no_sorting_or_date_arithmetic(self):
        raw = dict(temporal_mode='present_scene', relative_constraints=[{'after': 'E9'}, {'before': 'E1'}],
                   story_time_literal='Day 4, year1515 WoodDragon', story_onset=None)
        self.assertEqual(self.load().temporal_route(raw)['record'], raw)

    def test_policy_and_outputs_cannot_mutate_later_results(self):
        p = self.load()
        with self.assertRaises(TypeError):
            p._kinds['species']['display_family'] = 'narrative_actors'
        x = p.kind_route('species_or_form')
        x['badges'].append('false')
        x['candidate_families'][0]['family'] = 'changed'
        self.assertNotIn('false', p.kind_route('species_or_form')['badges'])
        pins = p.input_hashes()
        pins['proposals'].clear()
        self.assertEqual(len(p.input_hashes()['proposals']), 3)

    def test_deterministic_repeated_projection_and_zero_input_writes(self):
        before = {str(p): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        p = self.load()
        raw = dict(local_id='fungus', kind='creature_individual', value='keep', quote='exact')
        self.assertEqual(p.entity_route(raw, attributed_lines=[self.line()]),
                         p.entity_route(raw, attributed_lines=[self.line()]))
        self.assertEqual(before, {str(p): p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_changed_parent_bytes_rejected_by_external_pin(self):
        self.contract['reviewer'] = 'changed'
        self.write(display.CONTRACT_PATH, self.contract)
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_each_stale_pinned_document_fails_closed(self):
        for path in (display.KIND_PATH, display.TEMPORAL_PATH, display.GAPS_PATH):
            self.write_all()
            p = self.root / path
            p.write_bytes(p.read_bytes() + b'\n')
            with self.assertRaises(display.DisplayPolicyError):
                self.load()

    def test_repinned_semantic_acceptance_or_changed_choices_rejected(self):
        original = copy.deepcopy(self.contract)
        for key, value in [('applied', True), ('identity_or_fact_acceptance', True), ('status', 'accepted')]:
            self.contract = copy.deepcopy(original)
            self.contract[key] = value
            self.write_all()
            with self.assertRaises(display.DisplayPolicyError):
                self.load()
        self.contract = copy.deepcopy(original)
        self.contract['choices']['mixed'] = 'Force everything to species'
        self.write_all()
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_missing_proposal_pin_rejected(self):
        del self.contract['proposal_hashes'][display.GAPS_PATH]
        self.pin = self.write(display.CONTRACT_PATH, self.contract)
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_duplicate_kind_rules_rejected_even_when_identical(self):
        self.kind['routing_rules'].append(copy.deepcopy(self.kind['routing_rules'][0]))
        n = len(self.kind['routing_rules'])
        self.kind.update(raw_kind_count=n, routing_rule_count=n)
        self.contract['reviewed_rule_counts']['raw_kind_rules'] = n
        self.write_all()
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_duplicate_temporal_rules_rejected(self):
        self.temporal['routing_rules'].append(copy.deepcopy(self.temporal['routing_rules'][0]))
        self.temporal['raw_temporal_mode_count'] = 5
        self.contract['reviewed_rule_counts']['raw_temporal_modes'] = 5
        self.write_all()
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_duplicate_json_keys_rejected(self):
        p = self.root / display.GAPS_PATH
        raw = b'{"status":"proposal_not_applied","status":"proposal_not_applied"}'
        p.write_bytes(raw)
        self.contract['proposal_hashes'][display.GAPS_PATH] = sha(raw)
        self.pin = self.write(display.CONTRACT_PATH, self.contract)
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_unsafe_primary_and_secondary_paths_rejected(self):
        for value in ('../outside/', '/absolute/', 'a//b/', 'a/./b/', 'a\\b/',
                      'https://host/', 'a/%2e%2e/', 'a?x', 'a\n'):
            for field in ('proposed_primary_directory', 'secondary_indexes'):
                self.kind['routing_rules'][0][field] = [value] if field == 'secondary_indexes' else value
                self.write_all()
                with self.assertRaises(display.DisplayPolicyError):
                    self.load()
                self.kind['routing_rules'][0][field] = [] if field == 'secondary_indexes' else 'reference/'

    def test_resolved_symlink_escape_rejected(self):
        with tempfile.TemporaryDirectory() as other:
            p = Path(other) / 'outside.json'
            p.write_text('{}')
            link = self.root / display.CONTRACT_PATH
            link.unlink()
            link.symlink_to(p)
            with self.assertRaises(display.DisplayPolicyError):
                self.load()

    def test_unsafe_declared_fallback_is_rejected_even_if_not_used(self):
        self.kind['fallback_for_unseen_kind'] = {'directory': '../escape/'}
        self.write_all()
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_review_requirement_cannot_be_a_truthy_string(self):
        self.kind['routing_rules'][0]['record_semantic_review_required'] = 'false'
        self.write_all()
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_count_and_cross_snapshot_mismatch_rejected(self):
        self.contract['reviewed_rule_counts']['raw_kind_rules'] = 1
        self.write_all()
        with self.assertRaises(display.DisplayPolicyError):
            self.load()
        self.contract['reviewed_rule_counts']['raw_kind_rules'] = len(self.kind['routing_rules'])
        self.temporal['snapshot_sha256'] = '2' * 64
        self.write_all()
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_author_semantic_operation_cannot_be_applied(self):
        self.kind['routing_rules'][0]['identity_operation'] = 'same_entity'
        self.write_all()
        with self.assertRaises(display.DisplayPolicyError):
            self.load()

    def test_unknown_config_family_rejected_but_unknown_runtime_kind_survives(self):
        self.kind['routing_rules'][0]['display_family'] = {'bad': 'shape'}
        self.write_all()
        with self.assertRaises(display.DisplayPolicyError):
            self.load()


if __name__ == '__main__':
    unittest.main()

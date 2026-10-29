"""End-to-end presentation adoption risks using the real engine and renderer."""
import copy
import json
from pathlib import Path
from unittest import mock

import display_atlas
import test_display_atlas as policy_fixtures
import test_render_atlas as renderer_fixtures
import render_atlas as render


class DisplayIntegrationTests(renderer_fixtures.ProjectionBoundaryTests):
    def setUp(self):
        super().setUp()
        fixture = policy_fixtures.DisplayPolicyTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.root = self.project
        fixture.write_all()
        self.policy_fixture = fixture
        active = self.active_path.parent / 'active-display.json'
        self.display_config = active
        active.write_text(json.dumps(dict(schema_version=1, identity_or_fact_acceptance=False,
            contract_path=display_atlas.CONTRACT_PATH, contract_sha256=fixture.pin)))

    def configure_bestiary(self):
        cp = json.loads(self.checkpoint.read_text())
        cp['entities'] += [dict(local_id=eid, name=eid, kind=kind, aliases=[]) for eid, kind in
            [('fungus', 'creature_individual'), ('quiet', 'creature_individual'), ('species', 'species'),
             ('form', 'beast_form'), ('mixed', 'species_or_form'), ('calendar', 'calendar'),
             ('anatomy', 'anatomy'), ('unseen', 'not_a_known_kind'), ('forged', 'character_mentioned_in_forgery')]]
        cp['claims'].append(dict(claim_id='visual', subject='fungus', predicate='morphology',
            value='Rasgo temporal observado.', quote='Luna.', refs=['P01-S000001'], basis='explicit',
            modality='reported', form_id='scene-wide: fungus cap / serpent scales', story_onset=None,
            event_ids=['E1'], instructor_candidates=['quiet'], inference_holder='quiet',
            qualifiers={'belief_status': 'uncertain inference, not omniscient fact'}))
        cp['utterances'] += [dict(utterance_id='thought', speaker={'local_id':'fungus','basis':'explicit'},
            text='Luna.', refs=['P01-S000001'], attribution_refs=['P01-S000001'], kind='thought'),
            dict(utterance_id='unknown', speaker=None, text='The captive', refs=['P01-S000001'],
                candidates=['quiet'], kind='uncertain')]
        cp['chronology'] = [dict(event_id='E1', description='Entrenamiento relatado.', refs=['P01-S000001'],
            quote='Luna.', participants=['fungus'], temporal_mode='personal_memory',
            story_onset=None, duration_literal='years', relative_constraints=[], modality='reported')]
        cp['scenes'] = [dict(scene_id='SC1', description='Espacio referido.', refs=['P01-S000001'],
            setting_ids=['hall'], mentioned_entities=['quiet'], participants=['fungus'],
            temporal_mode='anticipation', event_ids=['E1'])]
        self.checkpoint.write_text(json.dumps(cp))
        self.review['scoped_reference_corrections'][0]['checkpoint_sha256'] = self.sha(self.checkpoint)
        self.freeze_review()
        manifest = json.loads((self.output/'manifest.json').read_text())
        manifest['sources'][0]['metadata'].update(source_quality='lower_youtube_autotranscript',
            canonical_part_number_confirmed=False, part_order='provisional_user')
        (self.output/'manifest.json').write_text(json.dumps(manifest))
        return cp

    def test_routes_preserve_primary_legacy_urls_same_IDs_and_channel_gated_indexes(self):
        cp = self.configure_bestiary();before=self.checkpoint.read_bytes()
        self.run_renderer()
        self.assertEqual(self.checkpoint.read_bytes(),before)
        primary=self.output/'bestiario/individuos/fungus.md'
        self.assertIn('Rasgo temporal observado',primary.read_text())
        self.assertIn(str(primary),(self.output/'personajes/fungus.md').read_text())
        self.assertTrue((self.output/'bestiario/especies/species.md').exists())
        self.assertIn('bestiario/especies/species.md',(self.output/'bestiario/species.md').read_text())
        for path in ('formas/form.md','pendientes/tipos-mixtos/mixed.md','cronologia/referencias/calendar.md',
                     'pendientes/tipos-nuevos/unseen.md','representaciones/referentes-reportados/forged.md'):
            self.assertTrue((self.output/path).exists(),path)
        index=(self.output/'indices/actores-con-intervenciones.md').read_text()
        self.assertIn('fungus',index);self.assertNotIn('quiet',index)
        # Preserved old entry is explicitly a reference, never proof of speech.
        self.assertTrue((self.output/'personajes/quiet.md').exists())
        self.assertNotIn('quiet',(self.output/'indices/actores.md').read_text())
        lines=(self.output/'dialogos/fungus.md').read_text()
        self.assertIn('thought · thought',lines)
        data=json.loads((self.output/'datos.json').read_text())
        original={row['utterance_id']:row for row in cp['utterances']}
        for row in data['utterances']:
            for key,value in original[row['utterance_id']].items():self.assertEqual(row[key],value)
        self.assertIn('unseen',json.loads((self.output/'Progreso.json').read_text())['presentation_pending_kind_ids'])

    def test_time_form_quality_and_reciprocal_roles_are_visible_without_new_facts(self):
        cp=self.configure_bestiary();self.run_renderer()
        body=(self.output/'bestiario/individuos/fungus.md').read_text()
        for value in ('Recuerdo personal','story_onset','duration_literal','years','scene-wide: fungus cap / serpent scales',
                      'lower_youtube_autotranscript','provisional_user','E1','inference_holder',
                      'uncertain inference, not omniscient fact'):
            self.assertIn(value,body)
        quiet=(self.output/'bestiario/individuos/quiet.md').read_text()
        self.assertIn('instructor_candidates',quiet);self.assertIn('mentioned_entities',quiet)
        self.assertIn('no prueban presencia, parentesco ni instrucción',quiet)
        self.assertNotIn('## Relaciones y pertenencias que apuntan a esta ficha',quiet)
        scene=(self.output/'escenas/sc1.md').read_text()
        self.assertIn(str(self.output/'bestiario/individuos/quiet.md'),scene)
        self.assertIn('Anticipación',scene)
        data=json.loads((self.output/'datos.json').read_text())
        for collection in ('chronology','scenes'):
            for original,row in zip(cp[collection],data[collection]):
                for key,value in original.items():self.assertEqual(row[key],value)
        self.assertNotIn('future_content_subtype',data['chronology'][0])
        self.assertIsNone(data['chronology'][0]['story_onset'])

    def test_stale_external_pin_fails_before_any_publication(self):
        contract=self.project/display_atlas.CONTRACT_PATH
        contract.write_bytes(contract.read_bytes()+b' ')
        before=self.atlas_bytes()
        with self.assertRaises(ValueError):self.run_renderer()
        self.assertEqual(before,self.atlas_bytes())

    def test_active_config_cannot_silently_disappear_after_publication(self):
        self.run_renderer();self.display_config.unlink();before=self.atlas_bytes()
        with self.assertRaisesRegex(ValueError,'requires its active parent policy'):self.run_renderer()
        self.assertEqual(before,self.atlas_bytes())

    def test_reserved_pending_dialogue_ID_rejects_before_any_page(self):
        cp=json.loads(self.checkpoint.read_text())
        cp['entities'].append(dict(local_id='pendientes',name='Pending',kind='object',aliases=[]))
        self.checkpoint.write_text(json.dumps(cp))
        self.review['scoped_reference_corrections'][0]['checkpoint_sha256']=self.sha(self.checkpoint);self.freeze_review()
        before=self.atlas_bytes()
        with self.assertRaisesRegex(ValueError,'output path collision'):self.run_renderer()
        self.assertEqual(before,self.atlas_bytes())

    def test_existing_output_symlink_escape_rejects_prepublication(self):
        outside=self.project/'outside';outside.mkdir()
        (self.output/'personajes').symlink_to(outside,target_is_directory=True)
        before=self.atlas_bytes()
        with self.assertRaisesRegex(ValueError,'escapes root'):self.run_renderer()
        self.assertEqual(before,self.atlas_bytes());self.assertEqual(list(outside.iterdir()),[])

    def freeze_changed_checkpoint(self, cp):
        self.checkpoint.write_text(json.dumps(cp))
        self.review['scoped_reference_corrections'][0]['checkpoint_sha256']=self.sha(self.checkpoint)
        self.freeze_review()

    def test_internal_directory_symlink_cannot_replace_primary_with_own_alias(self):
        self.configure_bestiary()
        (self.output/'personajes').mkdir()
        (self.output/'bestiario').mkdir()
        (self.output/'bestiario/individuos').symlink_to(self.output/'personajes',target_is_directory=True)
        before=self.atlas_bytes()
        with self.assertRaisesRegex(ValueError,'contains symlink'):self.run_renderer()
        self.assertEqual(before,self.atlas_bytes())
        self.assertFalse((self.output/'personajes/fungus.md').exists())

    def test_existing_ancestor_files_and_leaf_directories_fail_before_publication(self):
        self.configure_bestiary()
        for name, directory in [('indices',False),('datos.json',True),('escenas',False)]:
            with self.subTest(path=name):
                path=self.output/name
                if directory:path.mkdir()
                else:path.write_text('sentinel')
                before=self.atlas_bytes()
                with self.assertRaisesRegex(ValueError,'not directory|not regular file'):self.run_renderer()
                self.assertEqual(before,self.atlas_bytes())
                if directory:path.rmdir()
                else:path.unlink()

    def test_distinct_stable_scene_IDs_cannot_share_casefolded_slug(self):
        cp=self.configure_bestiary()
        cp['scenes'].append({**cp['scenes'][0],'scene_id':'sc1','description':'Distinct scene.'})
        self.freeze_changed_checkpoint(cp);before=self.atlas_bytes()
        with self.assertRaisesRegex(ValueError,'output path collision'):self.run_renderer()
        self.assertEqual(before,self.atlas_bytes())

    def test_speaker_id_only_thought_uses_same_attributed_dialogue_and_actor_index(self):
        cp=self.configure_bestiary();line=next(u for u in cp['utterances'] if u['utterance_id']=='thought')
        line.pop('speaker');line['speaker_id']='fungus';self.freeze_changed_checkpoint(cp);self.run_renderer()
        self.assertIn('thought · thought',(self.output/'dialogos/fungus.md').read_text())
        self.assertNotIn('## thought',(self.output/'dialogos/pendientes.md').read_text())
        self.assertIn('fungus',(self.output/'indices/actores-con-intervenciones.md').read_text())
        emitted=next(u for u in json.loads((self.output/'datos.json').read_text())['utterances'] if u['utterance_id']=='thought')
        self.assertNotIn('speaker',emitted);self.assertEqual(emitted['speaker_id'],'fungus')

    def test_speaker_id_only_missing_attribution_and_null_conflicts_reject_prewrite(self):
        base=self.configure_bestiary()
        variants=[{'speaker':'luna','speaker_id':'fungus'},{'speaker':None,'speaker_id':'fungus'},
                  {'speaker_id':'fungus','remove_attribution':True}]
        for variant in variants:
            with self.subTest(variant=variant):
                cp=copy.deepcopy(base);line=next(u for u in cp['utterances'] if u['utterance_id']=='thought');line.pop('speaker')
                line.update({k:v for k,v in variant.items() if k!='remove_attribution'})
                if variant.get('remove_attribution'):line.pop('attribution_refs')
                self.freeze_changed_checkpoint(cp);before=self.atlas_bytes()
                with self.assertRaisesRegex(ValueError,'Conflicting speaker|lacks attribution'):self.run_renderer()
                self.assertEqual(before,self.atlas_bytes())

    def test_scene_importance_boolean_and_numeric_context_is_preserved(self):
        base=self.configure_bestiary()
        for value in (True,False,0,3.5):
            with self.subTest(value=value):
                cp=copy.deepcopy(base);cp['scenes'][0]['importance']=value;self.freeze_changed_checkpoint(cp);self.run_renderer()
                body=(self.output/'escenas/sc1.md').read_text()
                self.assertIn('## Importancia narrativa\n\n'+json.dumps(value)+'\n',body)
                self.assertEqual(json.loads((self.output/'datos.json').read_text())['scenes'][0]['importance'],value)

"""Synthetic risk regressions; no real semantic acceptance or production writes."""
import copy
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import reconcile_atlas as recon


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'atlas').mkdir()
        self.source = {'segments': [{'text':'😀 Luna. Harold said Luna. Leora waited.', 'start':0, 'end':1},
                                    {'text':'The captive was Leora. They left.', 'start':1, 'end':2}]}
        self.rows = [dict(id=f'P01-S{i+1:06d}', part=1, index=i, **r) for i,r in enumerate(self.source['segments'])]
        self.entities = [dict(local_id=e, name=e, kind=k, aliases=[]) for e,k in [
            ('luna','character'),('leora','character'),('captive','character'),('harold','character'),
            ('a','character'),('b','character'),('c','character'),('species','species'),
            ('beast','creature_individual'),('form-young','object'),('item','object'),('hall','place')]]
        self.cp = dict(window_id='P01-W0001', reviewed_segment_ids=[r['id'] for r in self.rows],
            entities=self.entities, claims=[
                dict(claim_id='C-physical', subject='harold', participants=['harold','luna'],
                     predicate='capture', value='Luna es el nombre creído por Harold.',
                     refs=['P01-S000001'], quote=self.rows[0]['text'], event_ids=['E1']),
                dict(claim_id='C-belief',subject='harold',object_entity='luna',predicate='intended_target',
                     value='Su objetivo es Luna.',refs=['P01-S000001'],quote='Luna.',event_ids=['E1']),
                dict(claim_id='C-relation',subject='a',object_entity='captive',predicate='relationship',
                     value='Relación reportada.',refs=['P01-S000002'],quote='The captive was Leora.',
                     temporal_mode='retrospective_report',modality='reported',event_ids=['E1'])],
            utterances=[dict(utterance_id='U1',speaker='harold',candidates=[],addressees=['luna'],
                     mentioned_entities=['luna'],kind='reported_speech',text='Luna.',quote='Luna.',
                     refs=['P01-S000001'],attribution_refs=['P01-S000001'],event_ids=['E1'])],
            scenes=[dict(scene_id='SC1',setting_ids=['hall'],participants=['captive','luna'],
                         description='Escena.',refs=['P01-S000001'],event_ids=['E1'])],
            chronology=[dict(event_id='E1',participants=['captive','luna'],refs=['P01-S000002'],
                             quote='They left.',description='Salida.',temporal_mode='flashback',
                             story_onset=None,story_time_literal='earlier')],notes=[],
            mentions=[dict(mention_id='M1',chosen_id='captive',candidate_entity_ids=['captive','luna'])],
            coverage=[dict(segment_id=r['id'],entity_ids=['captive'],review_status='reviewed') for r in self.rows])
        self.write('original.json',self.source)
        self.write_rows()
        self.span = dict(segment_id='P01-S000001',char_start=0,char_end=len(self.rows[0]['text']),
            quote=self.rows[0]['text'],source_snapshot_path='segments.jsonl',
            source_snapshot_sha256=self.hash('segments.jsonl'))
        self.ev = [dict(refs=['P01-S000001'],quote=self.rows[0]['text'],spans=[self.span])]
        self.review = dict(decisions=[self.decision('D-link','same_entity',['captive'],'leora'),
                                     self.decision('D-name','name_label',['leora'],'leora'),
                                     self.decision('D-separate','keep_separate',['luna','leora'],None)],
            scoped_reference_corrections=[dict(proposal_id='P-captive',decision_id='D-link',status='supported',
                checkpoint='atlas/cp.json',checkpoint_sha256='',record_kind='claims',record_id='C-physical',
                json_pointer='/claims/0/participants/1',expected_before='luna',proposed_after='leora',
                evidence=copy.deepcopy(self.ev),preserve_epistemic_fact={
                    'mistaken_label':'Luna','viewpoint_entities':['harold'],'revealed_correction_refs':['P01-S000002']})],
            open_issues=[{'description':'No aceptación semántica automática.'}])
        self.refresh()

    def write(self,path,value):
        (self.root/path).write_bytes(recon.json_bytes(value))

    def write_rows(self):
        (self.root/'segments.jsonl').write_bytes(b''.join(json.dumps(r,ensure_ascii=False).encode()+b'\n' for r in self.rows))

    def hash(self,path):return recon.sha256((self.root/path).read_bytes())

    def decision(self,did,op,src,target,status='supported'):
        return dict(decision_id=did,status=status,operation=op,source_entity_ids=src,target_entity_id=target,
                    evidence=copy.deepcopy(self.ev),checkpoints=[],rationale='Prueba sintética.',limits='Fixture.')

    def refresh(self):
        self.write('atlas/cp.json',self.cp)
        for p in self.review.get('scoped_reference_corrections',[]):p['checkpoint_sha256']=self.hash('atlas/cp.json')
        self.review['snapshot_hashes']={'sources':[{'path':'segments.jsonl','sha256':self.hash('segments.jsonl')}],
            'checkpoints':[{'path':'atlas/cp.json','sha256':self.hash('atlas/cp.json')}],
            'reports':[{'path':'mutable-retrieval.json','sha256':'0'*64}]}
        self.write('review.json',self.review)
        self.manifest=dict(schema_version=1,sources=[
            dict(path='segments.jsonl',sha256=self.hash('segments.jsonl'),format='segments_jsonl'),
            dict(path='original.json',sha256=self.hash('original.json'),format='json',part=1)],
            checkpoints=[dict(path='atlas/cp.json',sha256=self.hash('atlas/cp.json'))],
            reviews=[dict(path='review.json',sha256=self.hash('review.json'))])
        self.write('snapshot.json',self.manifest)
        return recon.load_snapshot(self.root,'snapshot.json')

    def ledger(self,decisions=(),proposals=(),labels=None):
        return dict(schema_version=1,reviews=[dict(path='review.json',sha256=self.hash('review.json'),
            accepted_decision_ids=list(decisions),accepted_proposal_ids=list(proposals),name_labels=labels or {})])

    def run_projection(self,decisions=(),proposals=(),labels=None):
        snap=self.refresh()
        return recon.project(snap,self.ledger(decisions,proposals,labels))

    def assert_rejected(self,decisions=(),proposals=(),regex=None):
        with self.assertRaisesRegex(recon.ReconciliationError,regex or '.'):
            self.run_projection(decisions,proposals)

    def test_empty_acceptance_is_unchanged_and_proposals_remain(self):
        result=recon.project(self.refresh())
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json'],self.cp)
        self.assertTrue(all(a==b for a,b in result['canonical_map'].items()))
        self.assertEqual(len(result['pending_decisions']),3)
        self.assertEqual(len(result['pending_proposals']),1)
        self.assertEqual(result['identity_lineage'],[])
        self.assertEqual(result['scoped_correction_lineage'],[])

    def test_empty_dictionary_acceptance_is_an_unchanged_projection(self):
        snapshot=self.refresh()
        self.assertEqual(recon.project(snapshot,{}),recon.project(snapshot,None))

    def test_captive_correction_does_not_retarget_beliefs_or_speech(self):
        result=self.run_projection(proposals=['P-captive'])
        cp=result['projected_checkpoints']['atlas/cp.json']
        self.assertEqual(cp['claims'][0]['participants'],['harold','leora'])
        self.assertEqual(cp['claims'][1],self.cp['claims'][1])
        self.assertEqual(cp['utterances'],self.cp['utterances'])
        self.assertEqual(result['canonical_map']['captive'],'captive')
        annotation=result['epistemic_annotations'][0]
        self.assertEqual(annotation['preserve_epistemic_fact']['mistaken_label'],'Luna')
        self.assertEqual(result['scoped_correction_lineage'][0]['evidence'],self.ev)
        self.assertEqual(result['scoped_correction_lineage'][0]['record_id'],'C-physical')
        line=next(x for x in result['record_lineage'] if x['record_id']=='C-physical')
        bind=next(x for x in line['bindings'] if x['json_pointer'].endswith('/participants/1'))
        self.assertEqual((bind['original'],bind['scoped'],bind['canonical']),('luna','leora','leora'))

    def test_links_route_relationships_scene_events_mentions_coverage_without_loss(self):
        result=self.run_projection(decisions=['D-link','D-separate'],proposals=['P-captive'])
        cp=result['projected_checkpoints']['atlas/cp.json']
        self.assertEqual(cp['claims'][2]['object_entity'],'leora')
        self.assertEqual(cp['scenes'][0]['participants'],['leora','luna'])
        self.assertEqual(cp['chronology'][0]['participants'],['leora','luna'])
        self.assertEqual(cp['mentions'][0]['chosen_id'],'leora')
        self.assertEqual(cp['coverage'][0]['entity_ids'],['leora'])
        self.assertEqual(cp['utterances'],self.cp['utterances'])
        self.assertEqual(cp['entities'],self.cp['entities'])
        for old,new in zip(self.cp['claims'],cp['claims']):
            for key in ['claim_id','quote','value','refs','event_ids']:self.assertEqual(old[key],new[key])
        self.assertEqual(cp['chronology'][0]['temporal_mode'],'flashback')
        group=next(g for g in result['canonical_groups'] if g['canonical_id']=='leora')
        self.assertEqual(group['member_ids'],['captive','leora'])
        self.assertEqual(len(group['observations']),2)
        self.assertEqual(next(b for r in result['record_lineage'] if r['record_id']=='C-relation'
                              for b in r['bindings'] if b['json_pointer'].endswith('/object_entity'))['decision_ids'],['D-link'])

    def test_deterministic_and_no_input_mutation(self):
        snap=self.refresh();ledger=self.ledger(['D-link'],['P-captive']);before=copy.deepcopy(ledger)
        byte_inputs={f.resolved_path:f.raw for f in snap.files}
        first=recon.project(snap,ledger);second=recon.project(snap,ledger)
        self.assertEqual(recon.json_bytes(first),recon.json_bytes(second))
        self.assertEqual(before,ledger)
        for path,raw in byte_inputs.items():self.assertEqual(path.read_bytes(),raw)
        first['projected_checkpoints']['atlas/cp.json']['claims'].clear()
        self.assertEqual(recon.project(snap,ledger)['projected_checkpoints']['atlas/cp.json']['claims'][0]['claim_id'],'C-physical')

    def test_source_checkpoint_and_review_changed_after_freeze_fail(self):
        for path in ['segments.jsonl','original.json','atlas/cp.json','review.json']:
            with self.subTest(path=path):
                snap=self.refresh();old=(self.root/path).read_bytes();(self.root/path).write_bytes(old+b' ')
                with self.assertRaisesRegex(recon.ReconciliationError,'stale'):recon.project(snap)
                (self.root/path).write_bytes(old)

    def test_stale_manifest_hash_fails_loading(self):
        self.manifest['sources'][0]['sha256']='0'*64;self.write('snapshot.json',self.manifest)
        with self.assertRaisesRegex(recon.ReconciliationError,'stale'):recon.load_snapshot(self.root,'snapshot.json')

    def test_stale_acceptance_review_hash_fails(self):
        snap=self.refresh();ledger=self.ledger(['D-link']);ledger['reviews'][0]['sha256']='0'*64
        with self.assertRaisesRegex(recon.ReconciliationError,'stale accepted review'):recon.project(snap,ledger)

    def test_review_cited_checkpoint_hash_is_live_authority(self):
        self.review['decisions'][0]['checkpoints']=[dict(path='atlas/cp.json',sha256='0'*64)]
        self.assert_rejected(regex='stale checkpoint')

    def test_retrieval_report_hash_is_historical_only(self):
        self.write('mutable-retrieval.json',{'new':'revision'})
        self.assertEqual(self.run_projection(['D-link'])['canonical_map']['captive'],'leora')

    def test_wrong_record_pointer_before_binding_and_unknown_target(self):
        for field,value in [('record_id','wrong'),('json_pointer','/claims/99/subject'),
                            ('expected_before','harold'),('proposed_after','missing'),('record_kind','scenes')]:
            old=copy.deepcopy(self.review['scoped_reference_corrections'][0]);self.review['scoped_reference_corrections'][0][field]=value
            with self.subTest(field=field):self.assert_rejected(proposals=['P-captive'])
            self.review['scoped_reference_corrections'][0]=old

    def test_pending_uncertain_rejected_acceptance_fails_closed(self):
        for status in ['pending','uncertain','rejected']:
            self.review['decisions'][0]['status']=status
            with self.subTest(status=status):self.assert_rejected(decisions=['D-link'])

    def test_uncertain_rejected_correction_cannot_be_accepted(self):
        for status in ['uncertain','rejected']:
            self.review['scoped_reference_corrections'][0]['status']=status
            with self.subTest(status=status):self.assert_rejected(proposals=['P-captive'])

    def test_correction_cannot_launder_uncertain_support(self):
        self.review['decisions'][0]['status']='uncertain'
        self.assert_rejected(proposals=['P-captive'],regex='supporting interpretation')

    def test_unknown_and_duplicate_acceptance_ids_fail(self):
        self.assert_rejected(decisions=['not-real'])
        self.assert_rejected(decisions=['D-link','D-link'])

    def test_combined_and_topic_duplicates_are_rejected_even_if_pending(self):
        snap=self.refresh();self.write('topic.json',self.review)
        self.manifest['reviews'].append(dict(path='topic.json',sha256=self.hash('topic.json')))
        self.write('snapshot.json',self.manifest)
        with self.assertRaisesRegex(recon.ReconciliationError,'duplicate/missing decision_id'):
            recon.project(recon.load_snapshot(self.root,'snapshot.json'))

    def test_duplicate_and_conflicting_identity_edges_fail(self):
        for target in ['leora','a']:
            self.review['decisions'].append(self.decision('D-other','same_entity',['captive'],target))
            with self.subTest(target=target):self.assert_rejected(decisions=['D-link','D-other'],regex='duplicate/conflicting')
            self.review['decisions'].pop()

    def test_duplicate_scoped_patches_reject_whole_projection(self):
        second=copy.deepcopy(self.review['scoped_reference_corrections'][0]);second['proposal_id']='P-other'
        self.review['scoped_reference_corrections'].append(second)
        self.assert_rejected(proposals=['P-captive','P-other'],regex='duplicate/conflicting scoped')

    def test_identity_cycles_and_self_cycles_fail(self):
        self.review['decisions'].append(self.decision('D-back','same_entity',['leora'],'captive'))
        self.assert_rejected(decisions=['D-link','D-back'],regex='cycle')
        self.review['decisions'][-1]=self.decision('D-self','same_entity',['a'],'a')
        self.assert_rejected(decisions=['D-self'],regex='self-link cycle')

    def test_transitive_separation_conflict(self):
        self.review['decisions'] += [self.decision('DA','same_entity',['a'],'b'),
            self.decision('DB','same_entity',['b'],'c'),self.decision('DS','keep_separate',['a','c'],None)]
        self.assert_rejected(decisions=['DA','DB','DS'],regex='transitive keep_separate')
        result=self.run_projection(decisions=['DA','DB'])
        self.assertEqual(result['canonical_map']['a'],'c')
        binding=next(b for r in result['record_lineage'] if r['record_id']=='C-relation' for b in r['bindings'] if b['json_pointer'].endswith('/subject'))
        self.assertEqual(binding['decision_ids'],['DA','DB'])

    def test_species_individual_form_coercions_are_rejected(self):
        for source,target in [('species','beast'),('beast','form-young'),('form-young','item'),('luna','species')]:
            self.review['decisions'].append(self.decision('D-type','same_entity',[source],target))
            with self.subTest(source=source,target=target):self.assert_rejected(decisions=['D-type'],regex='incompatible')
            self.review['decisions'].pop()
        self.review['scoped_reference_corrections'][0]['proposed_after']='species'
        self.assert_rejected(proposals=['P-captive'],regex='incompatible correction')

    def test_protected_fields_and_whole_arrays_are_not_patch_channels(self):
        for ptr,before in [('/claims/0/value',self.cp['claims'][0]['value']),
                ('/claims/0/quote',self.cp['claims'][0]['quote']),('/claims/0/refs',['P01-S000001']),
                ('/claims/0/claim_id','C-physical'),('/claims/0/participants',['harold','luna']),
                ('/claims/0/event_ids/0','E1')]:
            p=self.review['scoped_reference_corrections'][0];old=copy.deepcopy(p)
            p.update(json_pointer=ptr,expected_before=before)
            with self.subTest(pointer=ptr):self.assert_rejected(proposals=['P-captive'])
            self.review['scoped_reference_corrections'][0]=old

    def test_unsupported_reference_is_reported_pending_and_blocks_affected_link(self):
        self.cp['claims'][0]['custom_owner']='captive'
        result=self.run_projection()
        self.assertTrue(any(x['json_pointer']=='/claims/0/custom_owner' for x in result['routing_issues']))
        self.assert_rejected(decisions=['D-link'],regex='unsupported reference needs routing')
        p=self.review['scoped_reference_corrections'][0];p.update(json_pointer='/claims/0/custom_owner',expected_before='captive')
        self.assert_rejected(proposals=['P-captive'],regex='protected or unsupported')

    def test_nullable_speaker_only_not_null_arbitrary_fields(self):
        p=self.review['scoped_reference_corrections'][0]
        p.update(record_kind='utterances',record_id='U1',json_pointer='/utterances/0/speaker',expected_before='harold',proposed_after=None)
        result=self.run_projection(proposals=['P-captive'])
        self.assertIsNone(result['projected_checkpoints']['atlas/cp.json']['utterances'][0]['speaker'])
        p.update(record_kind='claims',record_id='C-physical',json_pointer='/claims/0/subject')
        self.assert_rejected(proposals=['P-captive'],regex='nonnullable')

    def test_name_label_requires_explicit_payload_or_parent_label(self):
        self.assert_rejected(decisions=['D-name'],regex='explicit name-label payload')
        result=self.run_projection(decisions=['D-name'],labels={'D-name':'Leora Ashenway'})
        self.assertEqual(next(g for g in result['canonical_groups'] if g['canonical_id']=='leora')['display_label'],'Leora Ashenway')
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['entities'],self.cp['entities'])
        self.review['decisions'][1]['label']='Author label'
        with self.assertRaisesRegex(recon.ReconciliationError,'conflicting explicit labels'):
            self.run_projection(decisions=['D-name'],labels={'D-name':'Parent label'})

    def test_corrupt_exact_evidence_offsets_and_quotes_fail(self):
        self.review['decisions'][0]['evidence'][0]['spans'][0]['char_start']=1
        self.assert_rejected(regex='inexact Unicode span')

    def test_wrong_original_source_text_fails_even_with_current_hash(self):
        self.cp['evidence']=[dict(evidence_id='EV1',spans=[dict(segment_id='P01-S000001',
            refs=['P01-S000001'],quote='Luna.',char_start=2,char_end=7,source_path='original.json',
            source_sha256=self.hash('original.json'),json_pointer='/segments/1/text')])]
        self.assert_rejected(regex='original source segment pointer mismatch')
        self.cp['evidence'][0]['spans'][0]['json_pointer']='/segments/0/text'
        result=self.run_projection()
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['evidence'],self.cp['evidence'])
        self.assertTrue(any(x['record_id']=='EV1' for x in result['record_lineage']))

    def test_original_utterance_text_cannot_be_paraphrased(self):
        self.cp['utterances'][0]['text']='Invented speech'
        self.assert_rejected(regex='inexact utterance text')

    def test_unknown_decision_entity_and_mixed_raw_kinds_fail(self):
        self.review['decisions'][0]['target_entity_id']='missing'
        self.assert_rejected(regex='target entity does not exist')
        self.review['decisions'][0]['target_entity_id']='leora'
        self.cp['entities'].append(dict(local_id='luna',name='Luna',kind='species'))
        self.assert_rejected(regex='incompatible raw entity types')

    def test_cli_preview_and_rejected_run_do_not_overwrite(self):
        self.refresh();self.write('acceptance.json',self.ledger(proposals=['P-captive']))
        out=self.root/'preview'
        with contextlib.redirect_stdout(io.StringIO()):
            code=recon.main(['--root',str(self.root),'--snapshot','snapshot.json','--acceptance',str(self.root/'acceptance.json'),'--out',str(out)])
        self.assertEqual(code,0);self.assertTrue((out/'projection.json').is_file())
        before=(out/'projection.json').read_bytes()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(recon.main(['--root',str(self.root),'--snapshot','snapshot.json','--out',str(out)]),2)
        self.assertEqual((out/'projection.json').read_bytes(),before)
        self.assertEqual(json.loads((self.root/'atlas/cp.json').read_text()),self.cp)

    def test_resolved_destinations_protect_inputs_and_global_outputs(self):
        snap=self.refresh();result=recon.project(snap)
        (self.root/'link').symlink_to(self.root/'atlas',target_is_directory=True)
        for out in [self.root/'atlas/new-preview',self.root/'link/new-preview',self.root,
                    self.root/'original.json',self.root/'scripts/new',self.root/'editorial/new']:
            with self.subTest(out=out),self.assertRaises(recon.ReconciliationError):
                recon.write_preview(snap,result,out)
        self.assertFalse((self.root/'atlas/new-preview').exists())


    def test_native_source_part_and_duplicate_text_pointer_must_match(self):
        self.source['segments'][1]['text']=self.source['segments'][0]['text']
        self.write('original.json',self.source)
        self.cp['evidence']=[dict(evidence_id='EV1',spans=[dict(segment_id='P01-S000001',
            refs=['P01-S000001'],quote='Luna.',char_start=2,char_end=7,source_path='original.json',
            source_sha256=self.hash('original.json'),json_pointer='/segments/1/text')])]
        self.assert_rejected(regex='segment pointer mismatch')
        self.cp['evidence'][0]['spans'][0]['json_pointer']='/segments/0/text'
        snap=self.refresh()
        self.manifest['sources'][1]['part']=2
        self.write('snapshot.json',self.manifest)
        with self.assertRaisesRegex(recon.ReconciliationError,'source part'):
            recon.project(recon.load_snapshot(self.root,'snapshot.json'))

    def test_explicit_form_status_blocks_object_coercion_without_prefix(self):
        self.cp['entities'].append(dict(local_id='young-stage',name='Young',kind='object',form_status='transformation'))
        self.review['decisions'].append(self.decision('D-form','same_entity',['young-stage'],'item'))
        self.assert_rejected(decisions=['D-form'],regex='incompatible')

    def test_malformed_refs_raise_domain_error_and_no_preview(self):
        self.review['decisions'][0]['evidence'][0]['refs']=[{}]
        self.assert_rejected(regex='invalid reconciliation input')
        self.assertFalse((self.root/'preview').exists())

    def test_explicit_supported_label_payload_and_canonical_label_conflict(self):
        self.review['decisions'][1]['name_label']={'label':'Leora Ashenway'}
        result=self.run_projection(decisions=['D-name'])
        self.assertEqual(next(g for g in result['canonical_groups'] if g['canonical_id']=='leora')['display_label'],'Leora Ashenway')
        extra=self.decision('D-label2','name_label',['captive'],'captive');extra['label']='Different'
        self.review['decisions'].append(extra)
        self.assert_rejected(decisions=['D-link','D-name','D-label2'],regex='conflicting canonical name')

    def test_speaker_object_binding_routes_without_rewriting_metadata(self):
        self.cp['utterances'][0]['speaker']={'id':'captive','confidence':'uncertain'}
        result=self.run_projection(decisions=['D-link'])
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['utterances'][0]['speaker'],
                         {'id':'leora','confidence':'uncertain'})

    def test_global_event_duplicates_and_owned_segment_overlap_rejected(self):
        snap=self.refresh();second=copy.deepcopy(self.cp);second['window_id']='P01-W0002'
        self.write('atlas/second.json',second)
        self.manifest['checkpoints'].append(dict(path='atlas/second.json',sha256=self.hash('atlas/second.json')))
        self.write('snapshot.json',self.manifest)
        with self.assertRaisesRegex(recon.ReconciliationError,'duplicate segment ownership'):
            recon.project(recon.load_snapshot(self.root,'snapshot.json'))

    def test_input_symlink_retarget_after_freeze_is_rejected_even_with_same_bytes(self):
        snapshot=self.refresh()
        original=self.root/'review.json'
        alternate=self.root/'alternate-review.json'
        alternate.write_bytes(original.read_bytes())
        original.unlink()
        original.symlink_to(alternate)
        with self.assertRaisesRegex(recon.ReconciliationError,'stale resolved input path'):
            recon.project(snapshot)

    def test_a001_malformed_span_shapes_reject_accepted_and_pending_decisions(self):
        original=copy.deepcopy(self.review['decisions'][0]['evidence'])
        for span in [{}, 'not-a-span', None, {'quote':'Luna.'}]:
            for accepted in [(), ('D-link',)]:
                with self.subTest(span=span,accepted=accepted):
                    self.review['decisions'][0]['evidence']=[{'spans':[span]}]
                    self.assert_rejected(decisions=accepted,regex='invalid evidence span schema')
        self.review['decisions'][0]['evidence']=original
        self.review['scoped_reference_corrections'][0]['evidence']=[{'spans':[{}]}]
        self.assert_rejected(regex='invalid evidence span schema')

    def test_a001_editorial_span_requires_complete_real_source_binding(self):
        original=copy.deepcopy(self.review['decisions'][0]['evidence'])
        for remove in ['segment_id','char_start','char_end','quote','source_snapshot_path','source_snapshot_sha256']:
            self.review['decisions'][0]['evidence']=copy.deepcopy(original)
            del self.review['decisions'][0]['evidence'][0]['spans'][0][remove]
            with self.subTest(remove=remove):self.assert_rejected()
        self.review['decisions'][0]['evidence']=copy.deepcopy(original)
        self.review['decisions'][0]['evidence'][0]['spans'][0]['source_snapshot_sha256']='0'*64
        self.assert_rejected(regex='source hash/path not frozen')

    def dual_span(self):
        span=self.review['decisions'][0]['evidence'][0]['spans'][0]
        span.update(source_path='original.json',source_sha256=self.hash('original.json'),
                    json_pointer='/segments/0/text',segment_start=0,segment_end=1)
        return span

    def test_dual_provenance_validates_and_preserves_both_authorities(self):
        self.dual_span()
        original=copy.deepcopy(self.review['decisions'][0]['evidence'])
        result=self.run_projection(decisions=['D-link'])
        self.assertEqual(result['identity_lineage'][0]['operation']['evidence'],original)
        self.assertEqual(self.review['decisions'][0]['evidence'],original)

    def test_dual_provenance_rejects_stale_hash_on_either_authority(self):
        original=copy.deepcopy(self.dual_span())
        for key in ['source_snapshot_sha256','source_sha256']:
            for accepted in [(),('D-link',)]:
                with self.subTest(key=key,accepted=accepted):
                    span=self.review['decisions'][0]['evidence'][0]['spans'][0]
                    span.clear();span.update(original);span[key]='0'*64
                    self.assert_rejected(decisions=accepted,regex='source hash/path not frozen')

    def test_dual_provenance_requires_each_pair_complete_even_with_other_valid(self):
        original=copy.deepcopy(self.dual_span())
        for key in ['source_snapshot_path','source_snapshot_sha256','source_path','source_sha256']:
            with self.subTest(key=key):
                span=self.review['decisions'][0]['evidence'][0]['spans'][0]
                span.clear();span.update(original);del span[key]
                self.assert_rejected(regex='invalid evidence span source schema')

    def test_dual_provenance_rejects_original_pointer_and_text_disagreement(self):
        span=self.dual_span();span['json_pointer']='/segments/1/text'
        self.assert_rejected(regex='original source segment pointer mismatch')
        span['json_pointer']='/segments/0/text'
        self.source['segments'][0]['text']='Different source text.'
        self.write('original.json',self.source);span['source_sha256']=self.hash('original.json')
        self.assert_rejected(regex='original source segment mismatch')

    def test_dual_provenance_rejects_wrong_snapshot_identity(self):
        span=self.dual_span();span['source_snapshot_path']='original.json'
        span['source_snapshot_sha256']=self.hash('original.json')
        self.assert_rejected(regex='source snapshot must be frozen segment JSONL')

    def test_dual_provenance_rejects_invalid_unicode_quote_or_bounds(self):
        original=copy.deepcopy(self.dual_span())
        for patch in [{'char_start':1},{'char_end':len(self.rows[0]['text'])+1},{'quote':'Invented.'}]:
            with self.subTest(patch=patch):
                span=self.review['decisions'][0]['evidence'][0]['spans'][0]
                span.clear();span.update(original);span.update(patch)
                self.assert_rejected()

    def test_dual_provenance_rejects_native_part_disagreement(self):
        self.dual_span();self.refresh();self.manifest['sources'][1]['part']=2
        self.write('snapshot.json',self.manifest)
        with self.assertRaisesRegex(recon.ReconciliationError,'source part'):
            recon.project(recon.load_snapshot(self.root,'snapshot.json'))

    def test_dual_provenance_checks_timing_against_both_authorities(self):
        span=self.dual_span();span['segment_start']=2
        self.assert_rejected(regex='span timing mismatch')
        span['segment_start']=0
        self.source['segments'][0]['start']=3
        self.write('original.json',self.source);span['source_sha256']=self.hash('original.json')
        self.assert_rejected(regex='original source span timing mismatch')
        del self.source['segments'][0]['start']
        self.write('original.json',self.source);span['source_sha256']=self.hash('original.json')
        self.assert_rejected(regex='original source span timing mismatch')

    def test_related_species_or_form_scalar_and_list_preserve_shape_and_route_ids(self):
        self.cp['entities'].append(dict(local_id='species2',name='Second',kind='species'))
        self.review['decisions'].append(self.decision('D-species','same_entity',['species'],'species2'))
        for field in ['related_species_or_form','related_species']:
            for before,after in [('species','species2'),(['species','species'],['species2','species2'])]:
                with self.subTest(field=field,before=before):
                    self.cp['claims'][0][field]=before
                    empty=self.run_projection()
                    self.assertEqual(empty['projected_checkpoints']['atlas/cp.json']['claims'][0][field],before)
                    result=self.run_projection(decisions=['D-species'])
                    self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['claims'][0][field],after)
                    self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['entities'],self.cp['entities'])

    def test_related_species_or_form_rejects_literals_wrappers_and_unknown_ids(self):
        for field in ['related_species_or_form','related_species']:
            self.cp['claims'][0].pop('related_species_or_form',None)
            for value in ['Unknown species',None,7,{'id':'species'},['missing'],['species',None],[['species']]]:
                with self.subTest(field=field,value=value):
                    self.cp['claims'][0][field]=value
                    self.assert_rejected(regex='unknown or invalid strict entity binding')

    def set_asr_annotation(self, text):
        self.cp['utterances'][0].update(source_artifact=text,speaker=None,kind='uncertain',
                                      candidates=[],attribution='uncertain',attribution_refs=[])

    def test_parent_classified_asr_annotations_preserve_literal_and_lineage(self):
        for text in sorted(recon.ASR_QUALITY_ANNOTATIONS):
            with self.subTest(text=text):
                self.set_asr_annotation(text)
                result=self.run_projection(decisions=['D-link'])
                utterance=result['projected_checkpoints']['atlas/cp.json']['utterances'][0]
                self.assertEqual(utterance,self.cp['utterances'][0])
                line=next(x for x in result['record_lineage'] if x['record_id']=='U1')
                self.assertEqual(line['literal_annotations'][0]['original'],text)
                self.assertEqual(line['literal_annotations'][0]['preserved'],text)
                self.assertFalse(any(x['json_pointer'].endswith('/source_artifact') for x in line['bindings']))

    def test_asr_annotation_adapter_rejects_unknown_strings_and_wrong_context(self):
        text=next(iter(recon.ASR_QUALITY_ANNOTATIONS));self.set_asr_annotation(text)
        for value in ['missing-entity','unapproved ASR note',{'literal':text},[text]]:
            with self.subTest(value=value):
                self.cp['utterances'][0]['source_artifact']=value
                self.assert_rejected(regex='unknown or invalid strict entity binding')
        self.set_asr_annotation(text);self.cp['utterances'][0]['speaker']='harold'
        self.assert_rejected(regex='unknown or invalid strict entity binding')

    def test_same_annotation_key_outside_utterance_root_gets_no_privilege(self):
        text=next(iter(recon.ASR_QUALITY_ANNOTATIONS))
        self.cp['claims'][0]['source_artifact']=text
        self.assert_rejected(regex='unknown or invalid strict entity binding')
        del self.cp['claims'][0]['source_artifact']
        self.cp['utterances'][0]['extension']={'source_artifact':'captive'}
        self.assert_rejected(decisions=['D-link'],regex='unsupported reference needs routing')

    def test_source_artifact_registered_id_still_routes(self):
        self.cp['utterances'][0]['source_artifact']='captive'
        result=self.run_projection(decisions=['D-link'])
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['utterances'][0]['source_artifact'],'leora')
        line=next(x for x in result['record_lineage'] if x['record_id']=='U1')
        self.assertNotIn('literal_annotations',line)

    def test_parent_classified_hand_metadata_preserves_value_and_lineage(self):
        self.cp['claims'][0].update(predicate='physical_hands',body_part='hand')
        result=self.run_projection(decisions=['D-link'])
        claim=result['projected_checkpoints']['atlas/cp.json']['claims'][0]
        self.assertEqual(claim,self.cp['claims'][0])
        line=next(x for x in result['record_lineage'] if x['record_id']=='C-physical')
        self.assertEqual(line['literal_annotations'][0]['original'],'hand')
        self.assertEqual(line['literal_annotations'][0]['preserved'],'hand')

    def test_hand_metadata_adapter_rejects_other_predicates_literals_and_wrappers(self):
        for predicate,value in [('other','hand'),('physical_hands','foot'),
                                ('physical_hands','missing-entity'),('physical_hands',{'literal':'hand'}),
                                ('physical_hands',['hand'])]:
            with self.subTest(predicate=predicate,value=value):
                self.cp['claims'][0].update(predicate=predicate,body_part=value)
                self.assert_rejected(regex='unknown or invalid strict entity binding')
        self.cp['claims'][0].pop('body_part')
        self.cp['utterances'][0].update(predicate='physical_hands',body_part='hand')
        self.assert_rejected(regex='unknown or invalid strict entity binding')

    def test_registered_hand_entity_takes_precedence_over_anatomical_literal(self):
        self.cp['entities'].append(dict(local_id='hand',name='Hand',kind='object'))
        self.cp['claims'][0].update(predicate='physical_hands',body_part='hand')
        self.review['decisions'].append(self.decision('D-hand','same_entity',['hand'],'item'))
        result=self.run_projection(decisions=['D-hand'])
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['claims'][0]['body_part'],'item')
        line=next(x for x in result['record_lineage'] if x['record_id']=='C-physical')
        self.assertNotIn('literal_annotations',line)

    def test_a002_unknown_nested_id_wrappers_are_visible_and_block_affected_links(self):
        for key in ['id','local_id','claim_id','event_id']:
            with self.subTest(key=key):
                self.cp['claims'][0]['object']={key:'captive'}
                result=self.run_projection()
                self.assertTrue(any(x['json_pointer']=='/claims/0/object/'+key for x in result['routing_issues']))
                self.assert_rejected(decisions=['D-link'],regex='unsupported reference needs routing')

    def test_a002_record_root_ids_and_literal_wrappers_stay_original(self):
        self.cp['claims'][0]['claim_id']='captive'
        self.review['scoped_reference_corrections'][0]['record_id']='captive'
        self.cp['claims'][0]['object']={'literal':'captive','text':'captive'}
        self.cp['claims'][0]['value']='captive'
        result=self.run_projection(decisions=['D-link'])
        record=result['projected_checkpoints']['atlas/cp.json']['claims'][0]
        self.assertEqual(record['claim_id'],'captive')
        self.assertEqual(record['value'],'captive')
        self.assertEqual(record['object'],self.cp['claims'][0]['object'])
        self.assertFalse(result['routing_issues'])
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['entities'],self.cp['entities'])

    def test_a003_unknown_top_level_mapping_and_list_cannot_hide_routes(self):
        for extension,pointer in [({'participant_ids':['captive']},'/extension/participant_ids/0'),
                ([{'participant_ids':['captive']}],'/extension/0/participant_ids/0'),
                ({'object':{'id':'captive'}},'/extension/object/id')]:
            with self.subTest(extension=extension):
                self.cp['extension']=extension
                result=self.run_projection()
                self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['extension'],extension)
                self.assertTrue(any(x['json_pointer']==pointer for x in result['routing_issues']))
                self.assert_rejected(decisions=['D-link'],regex='unsupported reference needs routing')

    def test_a003_nested_list_records_cannot_hide_entity_routes(self):
        for collection,value,pointer in [
                ('extension',[['captive']],'/extension/0/0'),
                ('extension',[[[{'id':'captive'}]]],'/extension/0/0/0/id'),
                ('notes',[[{'corrected_role_id':'captive'}]],'/notes/0/0/corrected_role_id')]:
            with self.subTest(collection=collection,value=value):
                self.cp.pop('extension',None)
                self.cp['notes']=[]
                self.cp[collection]=value
                result=self.run_projection()
                self.assertEqual(result['projected_checkpoints']['atlas/cp.json'][collection],value)
                self.assertTrue(any(x['json_pointer']==pointer for x in result['routing_issues']))
                self.assert_rejected(decisions=['D-link'],regex='unsupported reference needs routing')

    def test_a003_nested_list_records_preserve_protected_literals(self):
        self.cp['extension']=[[{'value':'captive','description':'captive'}]]
        result=self.run_projection(decisions=['D-link'])
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['extension'],self.cp['extension'])
        self.assertFalse(result['routing_issues'])

    def test_a003_unknown_container_preserves_explicit_literals(self):
        self.cp['extension']={'text':'captive','literal':{'id':'captive'}}
        result=self.run_projection(decisions=['D-link'])
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['extension'],self.cp['extension'])
        self.assertFalse(result['routing_issues'])

    def test_a004_strict_subject_participant_and_nested_speaker_targets_must_exist(self):
        for subject in ['missing-entity',{'id':'captive'},['captive']]:
            self.cp['claims'][0]['subject']=subject
            with self.subTest(subject=subject):self.assert_rejected(regex='strict entity binding')
        self.cp['claims'][0]['subject']='harold'
        for participants in [['harold','missing-participant'],'captive',[None]]:
            self.cp['claims'][0]['participants']=participants
            with self.subTest(participants=participants):self.assert_rejected(regex='strict entity')
        self.cp['claims'][0]['participants']=[]
        self.cp['utterances'][0]['speaker']={'id':'missing-speaker'}
        self.assert_rejected(regex='unknown resolved speaker')

    def test_a004_nullable_unknown_scalar_and_documented_flexible_literals_remain(self):
        self.cp['claims'][2]['subject']=None
        self.cp['claims'][2]['form_id']='unregistered-visible-stage-tag'
        self.cp['coverage'][0]['species']='reviewed'
        self.cp['claims'][2]['target']='literal target description'
        result=self.run_projection(decisions=['D-link'])
        record=result['projected_checkpoints']['atlas/cp.json']['claims'][2]
        self.assertIsNone(record['subject'])
        self.assertEqual(record['form_id'],'unregistered-visible-stage-tag')
        self.assertEqual(record['target'],'literal target description')
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['coverage'][0]['species'],'reviewed')

    def test_notes_typed_policy_changes_current_role_only_after_explicit_link(self):
        self.cp['notes']=[dict(prior_identification='luna',corrected_role_id='captive',
            description='Luna era la identificación equivocada.',identity_candidates=['luna','a'],
            refs=['P01-S000001'],quote='Luna.')]
        unchanged=self.run_projection()
        self.assertEqual(unchanged['projected_checkpoints']['atlas/cp.json'],self.cp)
        result=self.run_projection(decisions=['D-link'])
        note=result['projected_checkpoints']['atlas/cp.json']['notes'][0]
        self.assertEqual(note,{**self.cp['notes'][0],'corrected_role_id':'leora'})
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['utterances'],self.cp['utterances'])
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['claims'][1],self.cp['claims'][1])
        self.assertFalse(result['routing_issues'])
        line=next(r for r in result['record_lineage'] if r['json_pointer']=='/notes/0')
        current=next(b for b in line['bindings'] if b['json_pointer']=='/notes/0/corrected_role_id')
        self.assertEqual((current['original'],current['scoped'],current['canonical']),('captive','captive','leora'))
        self.assertEqual(current['decision_ids'],['D-link'])
        history=line['historical_bindings'][0]
        self.assertEqual((history['original'],history['scoped'],history['canonical']),('luna','luna','luna'))
        self.assertEqual(history['routing_policy'],'preserve_historical_mistaken_recognition')

    def test_note_history_remains_original_even_when_its_entity_has_a_canonical_link(self):
        self.cp['notes']=[dict(prior_identification='luna')]
        self.review['decisions'].append(self.decision('D-historical','same_entity',['luna'],'a'))
        result=self.run_projection(decisions=['D-historical'])
        self.assertEqual(result['canonical_map']['luna'],'a')
        self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['notes'][0]['prior_identification'],'luna')
        line=next(r for r in result['record_lineage'] if r['json_pointer']=='/notes/0')
        self.assertEqual(line['historical_bindings'][0]['canonical'],'luna')

    def test_note_policy_does_not_classify_same_keys_outside_note_roots(self):
        for field in ['prior_identification','corrected_role_id']:
            with self.subTest(field=field):
                self.cp['claims'][0][field]='captive'
                self.assert_rejected(decisions=['D-link'],regex='unsupported reference needs routing')
                del self.cp['claims'][0][field]
                self.cp['notes']=[dict(metadata={field:'captive'})]
                self.assert_rejected(decisions=['D-link'],regex='unsupported reference needs routing')
                self.cp['notes']=[]
        self.cp['notes']=[dict(prior_identification='missing-history')]
        self.assert_rejected(regex='unknown historical note entity binding')

    def test_observed_single_candidate_note_shape_is_strict_not_free_literal(self):
        for candidate in ['captive',['captive']]:
            self.cp['notes']=[dict(possible_identity_of_girl=candidate)]
            result=self.run_projection(decisions=['D-link'])
            expected='leora' if isinstance(candidate,str) else ['leora']
            self.assertEqual(result['projected_checkpoints']['atlas/cp.json']['notes'][0]['possible_identity_of_girl'],expected)
        self.cp['notes']=[dict(possible_identity_of_girl='missing-girl')]
        self.assert_rejected(regex='strict entity binding')

    def test_duplicate_resolved_input_and_duplicate_json_keys_fail(self):
        self.manifest['checkpoints'].append(dict(path='atlas/../atlas/cp.json',sha256=self.hash('atlas/cp.json')))
        self.write('snapshot.json',self.manifest)
        with self.assertRaisesRegex(recon.ReconciliationError,'duplicate input path'):recon.load_snapshot(self.root,'snapshot.json')
        with self.assertRaisesRegex(recon.ReconciliationError,'duplicate JSON key'):
            recon.parse_json(b'{"x":1,"x":2}','fixture')


    def core_adapter_fixture(self):
        self.cp['utterances'][0]['simultaneous_group']=['captive','luna','leora']
        self.cp['claims'][0].update(object_id='captive',inference_holder='captive',
            basis='inferred',modality='reported',story_onset=None,
            story_time='later, probably',value='Could be hidden; she assumed it, probably.')
        self.cp['coverage'][0].update(records_by_domain={
            'mentions':['captive','C-physical','U1','luna','captive'],
            'appearance':['C-physical'],'dialogue':['U1']},
            none_found=['training'],reviewed_no_separate_record=['motivation'])

    def core_adapter_patch(self,pointer,before,after,collection='coverage',record_id=None):
        p=self.review['scoped_reference_corrections'][0]
        p.update(json_pointer=pointer,expected_before=before,proposed_after=after,
                 record_kind=collection,record_id=record_id or self.rows[0]['id'])

    def core_adapter_remote_checkpoint(self,claim_id):
        # One local owner and one remote owner; context evidence remains legal.
        self.cp['reviewed_segment_ids']=[self.rows[0]['id']]
        self.cp['coverage']=self.cp['coverage'][:1]
        self.refresh()
        remote=dict(window_id='P01-W0002',reviewed_segment_ids=[self.rows[1]['id']],
                    entities=[],claims=[dict(claim_id=claim_id,subject='a',
                        refs=[self.rows[1]['id']],quote=self.rows[1]['text'])],
                    utterances=[],scenes=[],notes=[],chronology=[])
        self.write('atlas/remote.json',remote)
        self.manifest['checkpoints'].append(dict(path='atlas/remote.json',sha256=self.hash('atlas/remote.json')))
        self.write('snapshot.json',self.manifest)
        return recon.load_snapshot(self.root,'snapshot.json')

    def test_core_root_adapters_route_leaves_preserving_epistemic_time_and_source(self):
        self.core_adapter_fixture();self.cp['utterances'][0]['speaker']=None
        snap=self.refresh();raw={f.resolved_path:f.raw for f in snap.files}
        out=recon.project(snap,self.ledger(['D-link']))
        expected=copy.deepcopy(self.cp)
        expected['claims'][0].update(object_id='leora',inference_holder='leora')
        expected['claims'][2]['object_entity']='leora'
        expected['utterances'][0]['simultaneous_group'][0]='leora'
        expected['scenes'][0]['participants'][0]='leora'
        expected['chronology'][0]['participants'][0]='leora'
        expected['mentions'][0]['chosen_id']='leora'
        expected['mentions'][0]['candidate_entity_ids'][0]='leora'
        for c in expected['coverage']:c['entity_ids'][0]='leora'
        expected['coverage'][0]['records_by_domain']['mentions']=['leora','C-physical','U1','luna','leora']
        self.assertEqual(out['projected_checkpoints']['atlas/cp.json'],expected)
        for path,before in raw.items():self.assertEqual(path.read_bytes(),before)
        paths={b['json_pointer'] for line in out['record_lineage'] for b in line['bindings']}
        self.assertTrue({'/claims/0/object_id','/claims/0/inference_holder',
            '/utterances/0/simultaneous_group/0','/coverage/0/records_by_domain/mentions/0'}<=paths)
        self.assertNotIn('/coverage/0/records_by_domain/mentions/1',paths)

    def test_core_no_acceptance_preserves_every_new_shape_and_input_byte(self):
        self.core_adapter_fixture();snap=self.refresh();raw={f.resolved_path:f.raw for f in snap.files}
        out=recon.project(snap)
        self.assertEqual(out['projected_checkpoints']['atlas/cp.json'],self.cp)
        self.assertEqual(out['identity_lineage'],[])
        for path,before in raw.items():self.assertEqual(path.read_bytes(),before)

    def test_core_cospeaker_group_rejects_literal_tokens_wrappers_and_unknown_ids(self):
        for bad in ['group-1','captive',None,1,{'id':'captive'},[['captive']],
                    ['group-1'],['captive','missing'],[None]]:
            with self.subTest(value=bad):
                self.cp['utterances'][0]['simultaneous_group']=bad
                self.assert_rejected(regex='co-speaker|strict entity')

    def test_core_claim_scalars_reject_null_lists_wrappers_literals_and_unknowns(self):
        for field in ['object_id','inference_holder']:
            for bad in [None,[],['captive'],{'id':'captive'},'missing',3,False]:
                with self.subTest(field=field,value=bad):
                    self.cp['claims'][0][field]=bad
                    self.assert_rejected(regex='strict entity')
            self.cp['claims'][0].pop(field)

    def test_core_root_scope_does_not_privilege_another_collection(self):
        cases=[('claims','simultaneous_group',['captive']),
               ('utterances','object_id','captive'),('utterances','inference_holder','captive'),
               ('scenes','records_by_domain',{'mentions':['captive']})]
        for collection,key,value in cases:
            with self.subTest(collection=collection,key=key):
                self.cp[collection][0][key]=value
                self.assert_rejected(['D-link'],regex='unsupported reference needs routing')
                self.cp[collection][0].pop(key)

    def test_core_nested_and_unknown_top_level_shapes_gain_no_adapter(self):
        for wrapper in [dict(simultaneous_group=['captive']),dict(object_id='captive'),
                        dict(inference_holder='captive'),dict(records_by_domain={'mentions':['captive']})]:
            with self.subTest(wrapper=wrapper):
                self.cp['claims'][0]['context']=wrapper
                self.assert_rejected(['D-link'],regex='unsupported reference needs routing')
        self.cp['claims'][0].pop('context')
        self.cp['records_by_domain']={'mentions':['captive']}
        self.assert_rejected(['D-link'],regex='unsupported reference needs routing')

    def test_core_cospeaker_and_claim_scalar_scoped_patches_use_same_typing(self):
        self.core_adapter_fixture()
        cases=[('/utterances/0/simultaneous_group/0','utterances','U1'),
               ('/claims/0/object_id','claims','C-physical'),
               ('/claims/0/inference_holder','claims','C-physical')]
        for pointer,collection,rid in cases:
            with self.subTest(pointer=pointer):
                self.core_adapter_patch(pointer,'captive','a',collection,rid)
                out=self.run_projection(proposals=['P-captive'])
                self.assertEqual(recon.at_pointer(out['projected_checkpoints']['atlas/cp.json'],pointer),'a')
                line=next(b for r in out['record_lineage'] for b in r['bindings'] if b['json_pointer']==pointer)
                self.assertEqual((line['original'],line['scoped'],line['canonical']),('captive','a','a'))

    def test_core_new_nonnullable_scalar_patch_cannot_set_unknown_null(self):
        self.core_adapter_fixture()
        for field in ['object_id','inference_holder']:
            self.core_adapter_patch('/claims/0/'+field,'captive',None,'claims','C-physical')
            with self.subTest(field=field):self.assert_rejected(proposals=['P-captive'],regex='nonnullable')

    def test_core_coverage_both_collections_keep_local_record_refs_despite_entity_aliases(self):
        self.core_adapter_fixture();self.cp['entities'][2]['aliases']=['C-physical','U1']
        self.cp['segment_coverage']=copy.deepcopy(self.cp['coverage'])
        out=self.run_projection(['D-link'])['projected_checkpoints']['atlas/cp.json']
        for coll in ['coverage','segment_coverage']:
            row=out[coll][0]
            self.assertEqual(row['records_by_domain']['mentions'],['leora','C-physical','U1','luna','leora'])
            self.assertEqual(row['records_by_domain']['appearance'],['C-physical'])
            self.assertEqual(row['none_found'],['training'])
            self.assertEqual(row['reviewed_no_separate_record'],['motivation'])

    def test_core_coverage_rejects_malformed_container_and_mentions_array(self):
        for bad in [None,[],['captive'],'captive',3]:
            self.cp['coverage'][0]['records_by_domain']=bad
            with self.subTest(container=bad):self.assert_rejected(regex='coverage records_by_domain')
        for bad in [None,'captive',{},1,[{'id':'captive'}],[['captive']],[None],['missing']]:
            self.cp['coverage'][0]['records_by_domain']={'mentions':bad}
            with self.subTest(mentions=bad):self.assert_rejected(regex='coverage mention|coverage reference')

    def test_core_coverage_rejects_unapproved_stable_record_namespaces(self):
        for rid in ['M1','SC1','E1']:
            self.cp['coverage'][0]['records_by_domain']={'mentions':[rid]}
            with self.subTest(record_id=rid):self.assert_rejected(regex='unsupported or nonlocal coverage')

    def test_core_coverage_entity_record_namespace_collision_rejects_even_pending(self):
        self.cp['entities'].append(dict(local_id='C-physical',name='literal',kind='character',aliases=[]))
        self.cp['coverage'][0]['records_by_domain']={'mentions':['C-physical']}
        self.assert_rejected(regex='ambiguous coverage reference namespace')

    def test_core_coverage_multiple_record_namespace_collision_rejects(self):
        self.cp['utterances'][0]['utterance_id']='C-physical'
        self.cp['coverage'][0]['records_by_domain']={'mentions':['C-physical']}
        self.assert_rejected(regex='ambiguous coverage reference namespace')

    def test_core_coverage_nonlocal_stable_record_reference_rejects(self):
        self.cp['coverage'][0]['records_by_domain']={'mentions':['C-remote']}
        snap=self.core_adapter_remote_checkpoint('C-remote')
        with self.assertRaisesRegex(recon.ReconciliationError,'nonlocal coverage record'):
            recon.project(snap)

    def test_core_coverage_remote_record_entity_namespace_collision_rejects(self):
        self.cp['coverage'][0]['records_by_domain']={'mentions':['captive']}
        snap=self.core_adapter_remote_checkpoint('captive')
        with self.assertRaisesRegex(recon.ReconciliationError,'ambiguous coverage reference namespace'):
            recon.project(snap)

    def test_core_coverage_canonical_target_namespace_collision_rejects(self):
        self.cp['claims'][0]['claim_id']='leora'
        self.review['scoped_reference_corrections'][0]['record_id']='leora'
        self.cp['coverage'][0]['records_by_domain']={'mentions':['captive']}
        self.assertEqual(self.run_projection()['projected_checkpoints']['atlas/cp.json'],self.cp)
        self.assert_rejected(['D-link'],regex='ambiguous coverage reference namespace')

    def test_core_coverage_scoped_target_namespace_collision_rejects(self):
        self.cp['claims'][0]['claim_id']='leora'
        self.cp['coverage'][0]['records_by_domain']={'mentions':['captive']}
        self.core_adapter_patch('/coverage/0/records_by_domain/mentions/0','captive','leora')
        self.assert_rejected(proposals=['P-captive'],regex='ambiguous coverage reference namespace')

    def test_core_coverage_entity_leaf_scoped_patch_routes_and_keeps_record_siblings(self):
        self.core_adapter_fixture()
        self.core_adapter_patch('/coverage/0/records_by_domain/mentions/0','captive','a')
        out=self.run_projection(proposals=['P-captive'])['projected_checkpoints']['atlas/cp.json']
        self.assertEqual(out['coverage'][0]['records_by_domain']['mentions'],['a','C-physical','U1','luna','captive'])

    def test_core_new_adapters_cannot_patch_whole_arrays_maps_or_stable_record_ids(self):
        self.core_adapter_fixture()
        cases=[('/utterances/0/simultaneous_group',['captive','luna','leora'],['a'],'utterances','U1'),
               ('/coverage/0/records_by_domain',self.cp['coverage'][0]['records_by_domain'],{},'coverage',self.rows[0]['id']),
               ('/coverage/0/records_by_domain/mentions',self.cp['coverage'][0]['records_by_domain']['mentions'],[],'coverage',self.rows[0]['id']),
               ('/coverage/0/records_by_domain/mentions/1','C-physical','a','coverage',self.rows[0]['id'])]
        for pointer,before,after,collection,rid in cases:
            self.core_adapter_patch(pointer,before,after,collection,rid)
            with self.subTest(pointer=pointer):self.assert_rejected(proposals=['P-captive'],regex='unsupported entity-binding')

    def test_core_parent_token_preserved_with_explicit_literal_lineage(self):
        self.core_adapter_fixture();token=recon.SIMULTANEOUS_GROUP_LITERAL
        self.cp['utterances'][0]['simultaneous_group']=token
        for accepted in [[],['D-link']]:
            snap=self.refresh();raw={f.resolved_path:f.raw for f in snap.files}
            out=recon.project(snap,self.ledger(accepted))
            cp=out['projected_checkpoints']['atlas/cp.json']
            self.assertEqual(cp['utterances'][0]['simultaneous_group'],token)
            line=next(r for r in out['record_lineage']if r['record_id']=='U1')
            self.assertFalse(any(b['json_pointer'].endswith('/simultaneous_group')for b in line['bindings']))
            annotation=next(a for a in line['literal_annotations']if a['json_pointer'].endswith('/simultaneous_group'))
            self.assertEqual((annotation['original'],annotation['preserved']),(token,token))
            self.assertEqual(annotation['policy_sha256'],'eaeff30486b363411ee571af04272a88e2eb73b4878856a4b245b1affe22f850')
            if not accepted:self.assertEqual(cp,self.cp)
            for path,before in raw.items():self.assertEqual(path.read_bytes(),before)

    def test_core_parent_token_is_not_prefix_whitespace_or_arbitrary_literal_rule(self):
        token=recon.SIMULTANEOUS_GROUP_LITERAL
        for bad in [token+'-other',' '+token,token+' ',token.replace('2277','2278')]:
            self.cp['utterances'][0]['simultaneous_group']=bad
            with self.subTest(value=bad):self.assert_rejected(regex='co-speaker entity list')

    def test_core_parent_token_registered_entity_disables_scalar_literal_exemption(self):
        token=recon.SIMULTANEOUS_GROUP_LITERAL
        self.cp['entities'].append(dict(local_id=token,name='same spelling',kind='character',aliases=[]))
        self.cp['utterances'][0]['simultaneous_group']=token
        self.assert_rejected(regex='co-speaker entity list')

    def test_core_parent_token_registered_id_in_list_is_routed_as_entity(self):
        token=recon.SIMULTANEOUS_GROUP_LITERAL
        self.cp['entities'].append(dict(local_id=token,name='same spelling',kind='character',aliases=[]))
        self.review['decisions'].append(self.decision('D-token','same_entity',[token],'leora'))
        self.cp['utterances'][0]['simultaneous_group']=[token,'luna']
        out=self.run_projection(['D-token'])
        self.assertEqual(out['projected_checkpoints']['atlas/cp.json']['utterances'][0]['simultaneous_group'],['leora','luna'])
        line=next(r for r in out['record_lineage']if r['record_id']=='U1')
        self.assertNotIn('literal_annotations',line)
        self.assertTrue(any(b['original']==token and b['canonical']=='leora'for b in line['bindings']))

    def test_core_parent_literal_token_cannot_be_scoped_entity_patch(self):
        token=recon.SIMULTANEOUS_GROUP_LITERAL
        self.cp['utterances'][0]['simultaneous_group']=token
        self.core_adapter_patch('/utterances/0/simultaneous_group',token,'a','utterances','U1')
        self.assert_rejected(proposals=['P-captive'],regex='unsupported entity-binding')

    def test_core_parent_token_outside_root_has_no_literal_policy_privilege(self):
        token=recon.SIMULTANEOUS_GROUP_LITERAL
        self.cp['claims'][0]['simultaneous_group']=token
        self.cp['utterances'][0]['extension']={'simultaneous_group':token}
        out=self.run_projection()
        self.assertTrue(all('literal_annotations'not in r for r in out['record_lineage']))
        self.cp['entities'].append(dict(local_id=token,name='same spelling',kind='character',aliases=[]))
        self.review['decisions'].append(self.decision('D-token','same_entity',[token],'leora'))
        self.assert_rejected(['D-token'],regex='unsupported reference needs routing')
        self.cp['claims'][0].pop('simultaneous_group')
        self.assert_rejected(['D-token'],regex='unsupported reference needs routing')

    def test_core_parent_token_lineage_does_not_overwrite_other_literal_annotation(self):
        turn=self.cp['utterances'][0];turn.update(speaker=None,kind='uncertain',candidates=[],
            attribution='uncertain',attribution_refs=[],source_artifact=next(iter(recon.ASR_QUALITY_ANNOTATIONS)),
            simultaneous_group=recon.SIMULTANEOUS_GROUP_LITERAL)
        out=self.run_projection()
        line=next(r for r in out['record_lineage']if r['record_id']=='U1')
        self.assertEqual({a['json_pointer']for a in line['literal_annotations']},
                         {'/utterances/0/source_artifact','/utterances/0/simultaneous_group'})

    def test_core_coverage_other_domains_and_nested_mentions_remain_unsupported(self):
        for domains in [dict(appearance=['captive']),dict(dialogue=['captive']),
                        dict(extra={'mentions':['captive']})]:
            self.cp['coverage'][0]['records_by_domain']=domains
            with self.subTest(domains=domains):
                self.assert_rejected(['D-link'],regex='unsupported reference needs routing')

if __name__=='__main__':unittest.main()

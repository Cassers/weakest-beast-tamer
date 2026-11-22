"""Private read-only renderer child. Used by preflight_runner; no public full-run CLI."""
from __future__ import annotations
import stat, collections, hashlib, importlib.util, inspect, json, os, re, resource, sys, time, threading
from pathlib import Path
import preflight_guard as guard

class PreflightStop(BaseException): pass
class ForbiddenWrite(RuntimeError): pass

def require(ok, message):
    if not ok: raise ValueError(message)

def rss_bytes(value, platform=None):
    platform = sys.platform if platform is None else platform
    if platform == 'darwin': return int(value)
    if platform.startswith('linux'): return int(value) * 1024
    raise ValueError('Unsupported ru_maxrss units/platform')

def text_digest(value):
    digest=hashlib.sha256();size=0
    for pos in range(0,len(value),262144):
        raw=value[pos:pos+262144].encode('utf-8');digest.update(raw);size+=len(raw)
    return digest.hexdigest(),size

def file_identity(path, expected_sha=None):
    return guard.stream_identity(path, expected_sha)

def verify_identity(path, expected):
    require(file_identity(path,expected['sha256'])==expected,'Golden input identity mismatch: '+str(path))

def verify_golden(job):
    clone=Path(job['clone']);golden=job['golden_inputs']
    require(golden and all(Path(p).is_absolute() for p in golden),'Missing golden input manifest')
    private={str(p) for p in clone.rglob('*') if p.is_file() or p.is_symlink()}
    require(private=={p for p in golden if Path(p).is_relative_to(clone)},'Golden private input set differs')
    for p,entry in golden.items():verify_identity(p,entry)
    required=[clone/'.preflight-private-clone.json',clone/job['snapshot_path'],clone/job['acceptance_path'],clone/'editorial/reconciliation/active-render.json',clone/'editorial/reconciliation/active-review-context.json',*[clone/p for p in job['code_pins']]]
    require(all(str(p) in golden for p in required),'Missing required golden entry')
    for p,h in job['code_pins'].items():require(golden[str(clone/p)]['sha256']==h,'Golden code pins disagree')

def verify_envelope(envelope):
    verify_identity(envelope['job_path'],envelope['job_identity'])
    verify_identity(envelope['harness_path'],envelope['harness_identity'])

def install_guard(clone, golden=None):
    """Reject accidental mutation before C-backed operations; not an OS sandbox."""
    denied=[]; checked=set(); checking=threading.local()
    def verify_read(path):
        if golden is None or getattr(checking,"active",False):return
        if isinstance(path,int):return
        p=Path(os.fsdecode(path)).absolute();key=str(p)
        if p.is_relative_to(clone) and key not in golden:
            # Importlib probes absent pyc paths even with -B; allow only absence.
            if not p.exists() and not p.is_symlink():raise FileNotFoundError(str(p))
            raise ValueError('Unlisted private input read: '+key)
        if key in golden and key not in checked:
            checking.active=True
            try:verify_identity(p,golden[key]);checked.add(key)
            finally:checking.active=False
    def audit(event,args):
        reason=None
        if event=='open':
            path,mode,flags=args
            if (isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)):reason=event
            else:verify_read(path)
        elif event in {'os.remove','os.rename','os.rmdir','os.mkdir','os.link','os.symlink','os.chmod','os.chown','os.utime','os.truncate','os.ftruncate','os.system','os.fork','os.forkpty','os.exec','os.posix_spawn','subprocess.Popen'}:reason=event
        elif event.startswith(('socket.','ctypes.')):reason=event
        elif event=='sqlite3.connect':
            target=os.fsdecode(args[0])
            if target!='file:'+str(clone/'atlas/corpus.sqlite')+'?mode=ro':reason='sqlite writable/non-ro connection'
            else:verify_read(clone/'atlas/corpus.sqlite')
        if reason:
            denied.append({'event':reason,'argument':str(args[0])[:350] if args else None})
            raise ForbiddenWrite('Preflight denied '+reason)
    sys.addaudithook(audit)
    return denied

def collect_invariants(module, publication, state, expected):
    """Check the final buffered main state without altering engine/helper results."""
    require(state.get('publication') is publication,'Emitter is not renderer main publication')
    progress=state['progress'];projection=state['projection'];registry=state['registry'];files=publication.files
    require(projection is not None and state['policy'] is not None and state['context'] is not None,'Preflight requires real projection, presentation and editorial context')
    for field,value in expected.items():
        if field in progress:require(progress[field]==value,'Expected corpus count mismatch: '+field)
    require(len(projection['identity_lineage'])==expected['accepted_decisions'],'Accepted decision count mismatch')
    require(len(projection['scoped_correction_lineage'])==expected['scoped_corrections'],'Scoped correction count mismatch')
    for name,records in [('claims',state['facts']),('utterances',state['utterances']),('events',state['events']),('scenes',state['scenes'])]:require(progress[name]==len(records),'Progress count mismatch '+name)
    changed={(r['checkpoint'],b['json_pointer']):(b['original'],b['canonical']) for r in projection['record_lineage'] for b in r['bindings'] if b['original']!=b['canonical']}
    typed_changes=sum('/voice_channel' in ptr or '/reporting_chain/' in ptr for cp,ptr in changed)
    medium_count=sum(a.get('policy_sha256')=='769c79703273d032b4bb8841650ff360921cc33759aa44b605f705676dc5f98a' for r in projection['record_lineage'] for a in r.get('literal_annotations',[]))
    graph_metrics={'pending_decisions':len(projection['pending_decisions']),'record_lineage_count':len(projection['record_lineage']),'unsupported_references':len(projection['routing_issues']),'typed_binding_leaf_changes_only':len(changed),'typed_medium_literal_annotations':medium_count,'new_channel_relay_changed_leaves':typed_changes}
    for key,value in graph_metrics.items():
        if key in expected:require(value==expected[key],'Frozen graph preflight invariant differs: '+key)
    # Speaker ownership is independent of reporting/representation/voice-channel roles.
    byspeaker=collections.defaultdict(collections.Counter)
    for u in state['utterances']:byspeaker[module.speaker_id(u)][u['_id']]+=1
    actual_all=collections.Counter()
    for eid,path in state['dialogue_paths'].items():
        text=files[path];ids=collections.Counter(re.findall(r'^## ([^\n]+?) · [^\n]+$',text,re.M))
        require(ids==byspeaker[eid],'Speaker-only dialogue appendix mismatch '+eid);actual_all.update(ids)
    unresolved=collections.Counter(re.findall(r'^## ([^\n]+)$',files[module.ROOT/'dialogos/pendientes.md'],re.M))
    require(unresolved==byspeaker[None],'Unresolved appendix mismatch');actual_all.update(unresolved)
    require(actual_all==collections.Counter(u['_id'] for u in state['utterances']),'Dialogue loss/duplication')
    # Compare typed lineage against the renderer's profile role index, then planned text.
    expected_roles=collections.defaultdict(set)
    for row in projection['record_lineage']:
        if row['record_kind'] not in {'claims','utterances','chronology','scenes'}:continue
        for b in row['bindings']:
            eid=b['canonical']
            if isinstance(eid,str) and eid in registry:expected_roles[(eid,row['checkpoint'],row['record_kind'],row['record_id'])].add(b['json_pointer'])
    actual_roles={};role_count=0;channel_count=0;chain_count=0
    for eid,entries in state['reference_index'].items():
        expected_lines=collections.Counter()
        for collection,record,roles in entries:
            cp=str(Path(record['_source_artifact']).relative_to(module.PROJECT));key=(eid,cp,collection,record['_id'])
            require(key not in actual_roles,'Duplicate role index record');actual_roles[key]=set(roles);role_count+=len(roles)
            channel_count+=sum('/voice_channel' in r for r in roles);chain_count+=sum('/reporting_chain/' in r for r in roles)
            expected_lines[(collection,record['_id'],', '.join('`'+r+'`' for r in roles))]+=1
        text=files[state['profile_paths'][eid]]
        observed=collections.Counter((m[1],m[0],m[2]) for m in re.findall(r'^- \[([^\]]+)\]\([^\n]*?\) · `(claims|utterances|chronology|scenes)` · roles: ([^\n]*?)\. ',text,re.M))
        require(observed==expected_lines,'Planned reciprocal role links mismatch '+eid)
    require(actual_roles==dict(expected_roles),'Typed role lineage/index mismatch')
    # Every real recognition annotation must remain in its primary narrative output.
    preserved=0
    for collection,records in [('claims',state['facts']),('utterances',state['utterances']),('chronology',state['events']),('scenes',state['scenes'])]:
        for record in records:
            annotations=record.get('_reconciliation_annotations',[])
            if not annotations:continue
            if collection=='claims':path=state['profile_paths'].get(record.get('subject'))
            elif collection=='utterances':path=state['dialogue_paths'].get(module.speaker_id(record),module.ROOT/'dialogos/pendientes.md')
            elif collection=='chronology':path=module.ROOT/'cronologia.md'
            else:path=module.ROOT/'escenas'/(module.slug(record['_id'])+'.md')
            require(path in files,'Recognition primary output missing')
            require(module.reconciliation_notes(record,state['segments']) in files[path],'Recognition notice lost')
            preserved+=len(annotations)
    require(preserved==len(projection['epistemic_annotations']),'Unrendered recognition annotation')
    if 'recognition_annotations' in expected:require(preserved==expected['recognition_annotations'],'Frozen recognition count differs')
    if expected.get('editorial_facets_enabled'):require(state.get('facets') is not None,'Required facets missing')
    facet_result=check_facet_plan(module,publication,state)
    return {'editorial_facets':facet_result,'frozen_graph_metrics':graph_metrics,'progress':progress,'accepted_decisions':len(projection['identity_lineage']),'scoped_corrections':len(projection['scoped_correction_lineage']),'pending_decisions':len(projection['pending_decisions']),'unsupported_reference_inventory':len(projection['routing_issues']),'dialogue_ownership':'PASS_exact_speaker_or_unresolved_only','role_index':'PASS_exact_typed_lineage_and_planned_profile_links','role_leaves':role_count,'voice_channel_role_leaves':channel_count,'reporting_chain_role_leaves':chain_count,'recognition_annotations_preserved':preserved,'recognition':'PASS_primary_output_notices','assertion_projection':'Explicit pinned facet acceptance only; source extraction unchanged' if facet_result['enabled'] else 'disabled','source_coverage_added':0}

FACET_EXPECTED={'overlays':136,'cards':363,'mappings':401,'relations':18,'explicit_relations':12,'inferred_relations':6,'issues':63,'residuals':38,'links':370,'by_collection':{'claims':237,'chronology':20,'utterances':93,'scenes':20},'held':9,'inner_nulls':2}

def canonical_digest(obj):
    digest=hashlib.sha256()
    for piece in json.JSONEncoder(ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).iterencode(obj):digest.update(piece.encode('utf-8'))
    return digest.hexdigest()

def pointer(obj,path):
    for item in path.lstrip('/').split('/'):
        key=item.replace('~1','/').replace('~0','~');obj=obj[int(key)] if isinstance(obj,list) else obj[key]
    return obj

def check_facet_plan(module,publication,state,expected=None):
    """Pure final-plan checks. Optional expected is for explicit TEST_ONLY controls.

    execute() always uses the sealed full-corpus expectations, never job overrides.
    Reads no files and never calls a loader, projector, validator or renderer main.
    """
    import html
    full_scope=expected is None
    expected=FACET_EXPECTED if full_scope else expected
    files=publication.files;root=module.ROOT;facets=state.get('facets')
    outputs=['afirmaciones-editoriales.json','afirmaciones-editoriales.md','marcos-de-relato.json','marcos-de-relato.md']
    if facets is None:
        require(not any(root/name in files for name in outputs),'Disabled facet output planned')
        require(not any('_derived_record_context' in r for field in ['facts','utterances','events','scenes'] for r in state.get(field,[])),'Disabled record context leaked')
        return {'enabled':False,'disabled_outputs_absent':True}
    require(facets['assertions'] is not None and facets['record_context'] is not None,'Both exact approved facets required')
    a=facets['assertions'];c=facets['record_context'];links=c['record_context_links'];cards=a['component_cards'];overlays=a['overlays'];projection=state['projection']
    require(all(root/name in files for name in outputs),'Facet outputs missing')
    def verify_buffered_json(name,data):
        # Streaming comparison avoids parsing/duplicating the buffered JSON graph.
        digest=hashlib.sha256();size=0
        for piece in json.JSONEncoder(ensure_ascii=False,indent=2,allow_nan=False).iterencode(data):
            raw=piece.encode('utf-8');digest.update(raw);size+=len(raw)
        digest.update(b'\n');size+=1
        require(root/name in files and text_digest(files[root/name])==(digest.hexdigest(),size),'Structured output differs from original wrapper: '+name)
    for name,data in [('afirmaciones-editoriales.json',a),('marcos-de-relato.json',c)]:
        verify_buffered_json(name,data)
        require(data['derived_publication_provenance']==facets['presentation_provenance'],'Missing structured facet provenance')
    verify_buffered_json('datos.json',{'claims':state['facts'],'utterances':state['utterances'],'chronology':state['events'],'scenes':state['scenes']})
    verify_buffered_json('Progreso.json',state['progress'])
    # Compare the untouched pure module payloads to actual parent full522 pure
    # preflights. Strip only the documented outer derived presentation fields,
    # using shallow wrappers; no engine deepcopy or source/projection replay.
    abase={k:v for k,v in a.items() if k!='derived_publication_provenance'}
    abase['component_cards']={key:{**{k:v for k,v in card.items() if k not in {'derived_record_context','events'}},'events':[{k:v for k,v in event.items() if k!='derived_record_context'} for event in card['events']]} for key,card in cards.items()}
    cbase={k:v for k,v in c.items() if k!='derived_publication_provenance'}
    base_hashes={'assertions':canonical_digest(abase),'record_context':canonical_digest(cbase)}
    if full_scope:
        require(base_hashes=={'assertions':'8e50bddbd4b2b49f300667547fb7abb6c8d59655669df5c0582c10e0d22b047f','record_context':'a5771f614525cde690755d0e7e6812fe7c9d8509626f57546a177e5d3a4ffd97'},'Pure facet payload differs from exact parent preflight authority')
    del abase,cbase
    require(a['identity_canonical_map_sha256']==c['identity_canonical_map_sha256']==canonical_digest(projection['canonical_map']),'Facet canonical map differs')
    require(a['identity_scoped_correction_lineage']==c['scoped_correction_lineage']==projection['scoped_correction_lineage'],'Facet correction lineage differs')
    actual={'overlays':len(overlays),'cards':len(cards),'mappings':sum(len(o['component_card_keys']) for o in overlays),'relations':sum(o['relation_only'] for o in overlays),'explicit_relations':sum(o['relation_only'] and o['original_assertion']['basis']=='explicit' for o in overlays),'inferred_relations':sum(o['relation_only'] and o['original_assertion']['basis']=='inferred' for o in overlays),'issues':len(a['global_limits']['source_record']['original_review_open_issues']),'residuals':len(a['global_limits']['source_record']['overlay_or_limit_rows']),'links':len(links),'by_collection':dict(collections.Counter(l['collection'] for l in links.values())),'held':len(c['held_or_excluded']),'inner_nulls':sum(l['collection']=='utterances' and l['raw_record'].get('speaker') is None for l in links.values())}
    require(actual==expected,'Facet frozen counts differ: '+str(actual))
    require(a['counts']==dict(accepted_editorial_assertions=actual['overlays'],component_cards=actual['cards'],component_mappings=actual['mappings'],added_source_coverage=0,added_claims=0,added_events=0),'Assertion count wrapper differs')
    require(c['counts']==dict(contexts=len(c['contexts']),record_links=actual['links'],by_collection=actual['by_collection'],added_claims=0,added_events=0,added_dialogue=0,added_source_coverage=0),'Context count wrapper differs')
    require(c['propagation_by_entity_event_interval_or_family'] is False,'Context propagation forbidden')
    require(len(set(c['ordered_record_ids']))==len(links) and set(c['ordered_record_ids'])==set(links),'Ordered link scope differs')
    for overlay in overlays:
        require(overlay['identity_union'] is False and overlay['trait_transfer'] is False,'Overlay identity/trait coercion')
        require(overlay['original_assertion']==overlay['source_crosswalk_row']['original_assertion'],'Original assertion wrapper changed')
        if overlay['relation_only']:
            require(overlay['endpoints']['subject']['raw_kind']!=overlay['endpoints']['object']['raw_kind'],'Cross-kind relation types lost')
        require(all(key in cards for key in overlay['component_card_keys']),'Unknown component card')
    originals=projection['projected_checkpoints']
    for field,target,idfield in [('claims','facts','claim_id'),('utterances','utterances','utterance_id'),('chronology','events','event_id'),('scenes','scenes','scene_id')]:
        records=state[target];expected_count=sum(len(cp.get(field,[])) for cp in originals.values())
        require(len(records)==expected_count,'Facet changed source/projected record count '+field)
        lookup={(str(Path(r['_source_artifact']).relative_to(module.PROJECT)),r['_id']):r for r in records}
        for cp,artifact in originals.items():
            for raw in artifact.get(field,[]):
                rid=next(raw[k] for k in [idfield,'id'] if raw.get(k));record=lookup[(cp,rid)]
                require(all(k in record and record[k]==v for k,v in raw.items()),'Facet changed original projected field '+rid)
                meta=module.record_context_metadata(facets,rid)
                require(record.get('_derived_record_context')==meta and (meta is not None or '_derived_record_context' not in record),'Derived record provenance missing/leaked '+rid)
    require(state['linked_context_records']==set(links),'Renderer linked context set differs')
    for rid,link in links.items():
        require(link['record_id']==rid and pointer(originals[link['checkpoint']],link['json_pointer'])==link['projected_record'],'Link projected fields differ '+rid)
        require(canonical_digest(link['raw_record'])==link['original_record_sha256'] and link['raw_record']==link['source_row']['original_record'],'Original context wrapper differs '+rid)
        if link['collection']=='utterances' and link['raw_record'].get('speaker') is None:require(link['projected_record'].get('speaker') is None,'Inner null speaker lost')
    for context in c['contexts'].values():
        holder=context['holder_source_record'];binding=context['holder_binding'];rawid=binding['raw_id']
        require(holder['raw_record']['speaker']==rawid and holder['projected_record']['speaker']==binding['canonical_id']==projection['canonical_map'][rawid],'Outer holder/declaration disagreement')
        require(context['does_not_change_local_fields'] is True and context['does_not_assert_falsehood'] is True and context['does_not_deny_independent_evidence'] is True,'Context epistemic limits missing')
    for held in c['held_or_excluded']:require(held['source_row']['record_id'] not in links,'Held/excluded link propagated')
    # Exact expected occurrence multisets by view AND section. A note elsewhere in
    # the same profile cannot hide omission from outgoing/incoming/timeline roles.
    sections={};branches=collections.Counter({key:0 for key in ['outgoing','incoming','illustration','character_profile','place_profile','bestiary_profile','entity_timeline','master_timeline','scene_event','direct_scene','attributed_dialogue','unresolved_dialogue','addressee','role','assertion_card','global_context']});expected_files=collections.defaultdict(collections.Counter)
    def want(branch,path,heading,rid):
        if rid not in links:return
        branches[branch]+=1;sections.setdefault((path,heading),collections.Counter())[rid]+=1;expected_files[path][rid]+=1
    for eid,path in state['profile_paths'].items():
        kind=state['registry'][eid]['kind'];family='character' if kind=='character' else 'place' if kind=='place' else 'bestiary'
        for record in state['by_subject'][eid]:
            for label in module.categories(record):
                want('outgoing',path,'## '+label,record['_id'])
                if record['_id'] in links:branches[family+'_profile']+=1
            if any('Aspecto' in label or label in {'Descripción del lugar y sus cambios','Conducta, postura y modales','Edad y etapa vital'} for label in module.categories(record)):
                want('illustration',root/'evidencia-para-ilustracion.md','## '+str(state['registry'][eid].get('name',eid)),record['_id'])
        for record in state['incoming'][eid]:want('incoming',path,'## Relaciones y pertenencias que apuntan a esta ficha',record['_id'])
        linked={x for r in state['by_subject'][eid]+state['incoming'][eid] for x in r.get('event_ids',[])}
        for collection,record,roles in state['reference_index'][eid]:
            want('role',path,'## Referencias en registros y escenas',record['_id']);linked.update(record.get('event_ids',[]))
            if collection=='chronology':linked.add(record['_id'])
        for scene in state['scenes']:
            entities=set()
            for key in ['setting_ids','place_ids','participants','participant_ids']:
                value=scene.get(key,[]);entities.update([value] if isinstance(value,str) else value)
            if eid in entities:linked.update(scene.get('event_ids',[]))
        for event in state['events']:
            if event['_id'] in linked or any(eid in event.get(key,[]) for key in ['participants','participant_ids','entity_ids','place_ids','setting_ids']):want('entity_timeline',path,'## Cronología y cambios',event['_id'])
        for line in state['dialogue_by_addressee'][eid]:want('addressee',path,'## Intervenciones dirigidas a este personaje',line['_id'])
    for u in state['utterances']:
        speaker=module.speaker_id(u);path=state['dialogue_paths'].get(speaker,root/'dialogos/pendientes.md')
        want('attributed_dialogue' if speaker else 'unresolved_dialogue',path,'## '+u['_id']+(' · '+u.get('kind','uncertain') if speaker else ''),u['_id'])
    for event in state['events']:want('master_timeline',root/'cronologia.md',None,event['_id'])
    for scene in state['scenes']:
        path=root/'escenas'/(module.slug(scene['_id'])+'.md');want('direct_scene',path,'__preamble__',scene['_id'])
        for event in state['events']:
            if event['_id'] in scene.get('event_ids',[]):want('scene_event',path,'## Eventos',event['_id'])
    for key,card in cards.items():
        for component in [card,*card['events']]:
            rid=component['source_record']['record_id'];want('assertion_card',root/'afirmaciones-editoriales.md','### '+html.escape(key),rid)
            meta=module.record_context_metadata(facets,rid)
            require(component.get('derived_record_context')==meta and (meta is not None or 'derived_record_context' not in component),'Component provenance missing/leaked')
            require('derived_record_context' not in component['source_record']['original_record'],'Original component polluted')
        require(card['historical_stage_routing'] is True and card['inherit_assertion_body_time_or_epistemics'] is False,'Stage inheritance forbidden')
    for rid in c['ordered_record_ids']:want('global_context',root/'marcos-de-relato.md','### '+html.escape(rid),rid)
    def section(text,heading):
        if heading is None:return text
        if heading=='__preamble__':return text.split('\n## ',1)[0]+'\n'
        matches=list(re.finditer(r'^'+re.escape(heading)+r'\n',text,re.M));require(bool(matches),'Context view heading missing '+heading)
        chunks=[];level=len(heading)-len(heading.lstrip('#'))
        for match in matches:
            end=re.compile(r'^#{1,'+str(level)+r'} ',re.M).search(text,match.end());chunks.append(text[match.end():end.start() if end else len(text)])
        return '\n'.join(chunks)
    for (path,heading),counts in sections.items():
        require(path in files,'Context view output missing');text=section(files[path],heading)
        observed=collections.Counter(html.unescape(x) for x in re.findall(r'<div data-record-context="([^"]+)">',text))
        require(observed==counts,'Context view/section occurrence mismatch '+str(path)+' '+str(heading))
        for rid,count in counts.items():require(text.count(module.record_context_note(facets,rid,state['segments']))==count,'Context exact limits/evidence note lost '+rid)
    for path,text in files.items():
        if path.suffix=='.md':
            observed=collections.Counter(html.unescape(x) for x in re.findall(r'<div data-record-context="([^"]+)">',text))
            require(observed==expected_files.get(path,collections.Counter()),'Unexpected/missing contextual propagation '+str(path))
    for cid,aids in a['by_entity'].items():
        text=section(files[state['profile_paths'][cid]],'## Síntesis y relaciones editoriales seleccionadas')
        for aid in aids:require(text.count(module.markdown_link(aid,str(root/'afirmaciones-editoriales.md')+'#'+module.context_anchor(aid)))==1,'Assertion profile placement lost/duplicated')
    global_text=files[root/'afirmaciones-editoriales.md']
    require(module.context_literal(a['global_limits']) in global_text and module.context_literal(a['unbound']) in global_text,'Global unresolved limits lost')
    require(state['progress']['editorial_overlays']==actual['overlays'] and state['progress']['record_context_links']==actual['links'] and state['progress']['editorial_added_source_coverage']==0,'Facet progress inflation')
    return {'enabled':True,'pure_projection_sha256':base_hashes,'counts':actual,'view_occurrences':dict(sorted(branches.items())),'view_checks':'Exact per-record per-section and full Markdown occurrence multisets; only applicable branches counted','raw_and_projected_fields':'PASS_preserved','holder_declaration_agreement':True,'structured_provenance':'PASS_all_links_cards_events','source_coverage_added':0}

def execute(job, envelope):
    started=time.monotonic();reserve=bytearray(1024*1024);result={'status':'failure_before_boundary','publication_intercepted':False,'actual_publish':False};denied=[]
    try:
        verify_envelope(envelope);verify_golden(job)
        require(hashlib.sha256(guard.read_pinned(Path(__file__),job['child_sha256'])[0]).hexdigest()==job['child_sha256'],'Frozen child harness bytes mismatch')
        require(sys.platform=='darwin' or sys.platform.startswith('linux'),'Unsupported resource-limit platform')
        cap=job['memory_limit_bytes'];require(type(cap) is int and cap>=64*1024*1024,'Invalid memory cap')
        mode=job.get('memory_mode','kernel');require(mode in {'kernel','software-rss'},'Invalid memory mode')
        result.update(memory_mode=mode,kernel_memory_guarantee=False,requested_memory_cap_bytes=cap)
        if mode=='kernel':
            try:
                resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
                require(resource.getrlimit(resource.RLIMIT_AS)==(cap,cap),'Address-space cap not applied')
            except (ValueError,OSError) as exc:
                result.update(status='FAIL_kernel_memory_cap_unavailable',error=str(exc));raise PreflightStop()
            result.update(address_space_cap_bytes=cap,kernel_memory_guarantee=True)
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        # Only this child's own accounting: no sysctl, ps, proc or hardware probes.
        interval=job.get('watchdog_interval_seconds',0.05)
        require(isinstance(interval,(int,float)) and 0<interval<=0.1,'Watchdog interval must be <=100ms')
        stop_watchdog=threading.Event()
        def self_rss_watchdog():
            while not stop_watchdog.wait(interval):
                if rss_bytes(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)>cap:
                    os._exit(137)
        threading.Thread(target=self_rss_watchdog,daemon=True).start()
        clone=Path(job['clone']).resolve();require(clone.is_dir() and (clone/'.preflight-private-clone.json').is_file(),'Not a marked private clone')
        marker=guard.parse(guard.read_pinned(clone/'.preflight-private-clone.json',job['golden_inputs'][str(clone/'.preflight-private-clone.json')]['sha256'])[0]);require(marker['nonce']==job['nonce'] and marker['never_publish'] is True,'Private clone marker mismatch')
        for path,digest in job['code_pins'].items():require(hashlib.sha256(guard.read_pinned(clone/path,digest)[0]).hexdigest()==digest,'Child code pin mismatch '+path)
        sys.dont_write_bytecode=True;sys.path.insert(0,str(clone/'scripts'));os.chdir(clone)
        denied=install_guard(clone,job['golden_inputs'])
        spec=importlib.util.spec_from_file_location('preflight_exact_renderer',clone/'scripts/render_atlas.py');module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        require(module.PROJECT.resolve()==clone and module.ROOT.resolve()==clone/'atlas','Renderer root is not private clone')
        def final_emitter(path,value):
            frame=inspect.currentframe().f_back
            # Only the exact audited publish method may reach this substitute.
            require(frame.f_code is module.Publication.publish.__code__,'Unexpected early output-emitter call')
            publication=frame.f_locals.get('self');require(isinstance(publication,module.Publication),'Unexpected emitter owner')
            mainframe=frame.f_back;require(mainframe.f_code is module.main.__code__,'Publication outside renderer main')
            require(publication.files and next(iter(publication.files))==path and publication.files[path] is value,'Emitter not at first final write')
            # All original publish destination/consumed-input/UTF8 validation has run.
            plan=[];total=0
            for dest,text in publication.files.items():
                require(dest.resolve().is_relative_to(clone/'atlas'),'Planned output escapes private atlas')
                digest,size=text_digest(text);total+=size;plan.append({'path':str(dest.relative_to(clone)),'sha256':digest,'utf8_bytes':size})
            plan.sort(key=lambda x:x['path']);result.update(publication_intercepted=True,planned_files=plan,planned_file_count=len(plan),planned_utf8_bytes=total)
            result['invariants']=collect_invariants(module,publication,mainframe.f_locals,job['expected_counts'])
            result['consumed_inputs']=[{'path':str(p),'sha256':d['sha256']} for p,d in sorted(publication.inputs.files.items(),key=lambda item:str(item[0]))]
            for item in result['consumed_inputs']:
                require(item['path'] in job['golden_inputs'],'Consumed input outside golden manifest: '+item['path'])
                require(item['sha256']==job['golden_inputs'][item['path']]['sha256'],'Consumed input differs from golden manifest')
            verify_golden(job);verify_envelope(envelope)
            result['golden_provenance']='PASS_expected_bytes_paths_inodes_and_consumed_hashes'
            result['status']='PASS_preflight_no_publication';raise PreflightStop()
        module.atomic=final_emitter
        module.main(Path(job['snapshot_path']),Path(job['acceptance_path']))
        raise ValueError('Renderer returned without final publication sentinel')
    except PreflightStop: pass
    except MemoryError:
        del reserve;result.update(status='FAIL_memory_limit',error='MemoryError under explicit address-space cap')
    except BaseException as exc:
        del reserve;result.update(status='FAIL_child_validation_or_guard',error_type=type(exc).__name__,error=str(exc)[:1500])
    finally:
        if 'stop_watchdog' in locals():stop_watchdog.set()
        result['denied_mutations']=denied;result['elapsed_seconds']=round(time.monotonic()-started,6);result['peak_rss_bytes']=rss_bytes(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss);result['ru_maxrss_native_unit']='bytes' if sys.platform=='darwin' else 'KiB';result['platform']=sys.platform
    return result

if __name__=='__main__':
    raise SystemExit('Checked isolated preflight bootstrap only')

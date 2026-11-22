#!/usr/bin/env python3
"""Parent-run, explicitly gated full-corpus preflight. Default: help, no execution."""
from __future__ import annotations
import importlib.util, stat, argparse, hashlib, json, os, shutil, signal, subprocess, sys, tempfile, time, uuid
from pathlib import Path
from datetime import datetime, timezone
HERE=Path(__file__).resolve().parent
# Only checked bootstrap loads these finite prevalidated module identities.
require_bootstrap = 'preflight_guard' in sys.modules and 'preflight_revision_child' in sys.modules
if not require_bootstrap:raise RuntimeError('Use checked isolated bootstrap; no ambient sibling execution')
g=sys.modules['preflight_guard'];_child=sys.modules['preflight_revision_child']
rss_bytes,require=_child.rss_bytes,_child.require
file_identity,verify_identity,verify_golden=_child.file_identity,_child.verify_identity,_child.verify_golden
PROJECT=HERE.parents[1]
RENDERER='editorial/reconciliation/renderer-incremental-json-candidate/candidate/render_atlas.py'
HELPER='editorial/reconciliation/renderer-review-context/revision-2/candidate/review_context.py'
RENDERER_AUDIT='editorial/reconciliation/renderer-incremental-json-integration-independent/findings.json'
ENGINE='editorial/reconciliation/supporting-routing-engine/candidate/reconcile_atlas.py'
ACCEPTANCE='editorial/reconciliation/accepted-primary-v1/acceptance.json'
SNAPSHOT='editorial/reconciliation/accepted-primary-v1/snapshot-initial-522.json'
ENGINE_AUDIT='editorial/reconciliation/supporting-routing-engine-independent/findings.json'
GRAPH_PREFLIGHT='editorial/reconciliation/accepted-primary-v1/preflight-522.json'
CLEANUP_POLICY='editorial/reconciliation/full-corpus-preflight/parent-cleanup-policy.json'
PINS={RENDERER:'f837d5a6dbf4c4caa8528e9ba47946ac6162c8333f7e49fb1317e4c7ea4c66f2',HELPER:'cf37b0639fa6f877a617d4b731aa3ef9db46edd61de93ca8acc180c9ba57f5a8',RENDERER_AUDIT:'c5c76b93a40ba055e61a09c35533e2d7131eac68430e27357ab009c71087a12f',ENGINE:'c03b2c08b3deed08a6412994df4be5c7b5065bb27681abf886324ada8eb72253',ACCEPTANCE:'fce29adf87dd5f594fd7c3d396f3c9b8c4e074158b4c7e2324db2a7b4cffa2a6',SNAPSHOT:'2742da52979aa9f742921ac271c5953da9277facbcda00f1b95919dbe90398ac'}

PINS.update({CLEANUP_POLICY:'d886ff81981625cf5da4bdde5415e154e01fd05805571ce395af6eec34202ed1',ENGINE_AUDIT:'490b635b14223d8652dd57c2c86e12d5077bf28270641a76048bc76dfb27481e',GRAPH_PREFLIGHT:'d778d8f7ec75e6bcd1e4e485e7d2a192ba948aac4c53377d4cb6d05d07600e1b'})

# Current execution pins; archives are data authorities only.
FACET_PATHS={
 'assertions':{
  'module':'editorial/reconciliation/assertion-projection-candidate/assertion_projection.py',
  'independent_audit':'editorial/reconciliation/assertion-projection-independent/independent-assertion-projection-audit.json',
  'consumer':'editorial/reconciliation/assertion-projection-candidate/inactive-consumer-envelope.json',
  'historical_reference_policy':'editorial/reconciliation/assertion-projection-candidate/parent-historical-reference-policy.json'},
 'record_context':{
  'module':'editorial/reconciliation/record-context-candidate/revision-1/record_context.py',
  'original_audit':'editorial/reconciliation/record-context-independent/independent-record-context-audit.json',
  'closure_audit':'editorial/reconciliation/record-context-revision-independent/independent-rctxt001-revision-audit.json',
  'consumer':'editorial/reconciliation/renderer-editorial-facets/record-context-consumer.inactive.json',
  'parent_approval':'editorial/reconciliation/record-context-candidate/parent-consumer-approval.json'}}
FACET_HASHES={
 'assertions':{'module':'227c90833713428a196ffca1cc5a827f1c82b1127533105b08ecd057f65a84f8','independent_audit':'b5df4e479f0f290661aa24e0840aaf0862ba0ddc5634457537759287bfcf6ac9','consumer':'f404e02478875845110f5d202e700905c381f7718f87baa1984ecb62b6ae687d','historical_reference_policy':'42a8c5359a611ddb194435f5e8342842d158aa0d4730360f9a54c18ed63d39e3'},
 'record_context':{'module':'9047bd26fb71b678813e2b0228d5cfe0fd83b6b22dae4b25d668f41b55bd340e','original_audit':'70f44e228a07d36118675e09cf5cecbf99a68f49c70a4c5117a471acffdac461','closure_audit':'d3d6708ff096a218b6434aed7e4578f3abdc4aa0a2dc2473320286bd547de9e9','consumer':'7ae8574946303d774abf5a387bf0a23e78df469fa1bfbab5645e569bb18a48b8','parent_approval':'dd119851047468cc2a431ddf7ec24d760ece45d569aa3128d0b1e0d7f11720fa'}}
for _family,_roles in FACET_PATHS.items():
    for _role,_path in _roles.items():PINS[_path]=FACET_HASHES[_family][_role]
PINS.update({'editorial/reconciliation/assertion-projection-parent/preflight-136.json':'2d939e308b63bc76d85a0e5f124c26788b9b01054bc4c18ba7b4d630a23b891a','editorial/reconciliation/record-context-parent/preflight-370.json':'40416f8712764e3ec3e9c462bef6c1b5ffb3f65b5f45b7c695b407d9c6bf4ae2'})
FACET_CONFIG='editorial/reconciliation/active-editorial-facets.json'
PRIVATE_MODULES={HELPER:'scripts/review_context.py',FACET_PATHS['assertions']['module']:'scripts/assertion_projection.py',FACET_PATHS['record_context']['module']:'scripts/record_context.py'}

# Exact historical evidence declared by current PASS; original statuses retained.
PINS.update({'editorial/reconciliation/renderer-memory-independent/findings.json':'402ca861a5ca6a860aba79a7b1d2f30fbe0ab9770cbfe1c0cc45438835913193','editorial/reconciliation/renderer-editorial-facets-revision-independent/findings.json':'fc525567c763c613bc71e43b9fcf5a45c93c2ef14fd8a91b593a45e9f32bd554'})

PINS.update({'editorial/reconciliation/renderer-memory-revision-independent/findings.json':'367b0b4b53c34e832dbe934b9f12aab7d77c166c94a41a755c1730e8f408ad47','editorial/reconciliation/renderer-incremental-json-independent/findings.json':'b647a909a8a805a720defabe8319dbedcb580fbeb2d986edb6953fc40f18d382'})

def pinned_descriptor(path):return {'path':path,'sha256':PINS[path]}

def facet_inventory(project):
    """Expand only declared loader dependencies. Verify expected pins BEFORE parse.

    No execution of facet modules or archived tooling. Each descendant gets its
    expectation from a previously pinned immutable descriptor, never current bytes.
    """
    identities={};descriptors={};roles={}
    def consume(desc,role,parse=False):
        require(isinstance(desc,dict) and isinstance(desc.get('path'),str) and isinstance(desc.get('sha256'),str),'Malformed facet authority descriptor')
        name=desc['path'];pin=desc['sha256'];path=Path(name)
        if not path.is_absolute():path=project/relative(name)
        require(name not in descriptors or descriptors[name]==pin,'Conflicting facet authority pins')
        identity=file_identity(path,pin)
        if str(path) in identities:require(identity==identities[str(path)],'Facet input replaced during expansion')
        identities[str(path)]=identity;descriptors[name]=pin;roles.setdefault(name,[]).append(role)
        if parse:
            raw=g.read_pinned(path,pin,64*1024*1024)[0];require(hashlib.sha256(raw).hexdigest()==pin,'Facet changed before parse');verify_identity(path,identity)
            return json.loads(raw)
    for family,paths in FACET_PATHS.items():
        for role,path in paths.items():consume(pinned_descriptor(path),family+'/'+role)
    assertion=consume(pinned_descriptor(FACET_PATHS['assertions']['consumer']),'assertion envelope',True)
    apins=assertion['authority_pins'];adocs={key:consume(desc,'assertion authority/'+key,True) for key,desc in apins.items()}
    require(apins['historical_reference_policy']==pinned_descriptor(FACET_PATHS['assertions']['historical_reference_policy']),'Unapproved historical policy')
    policy=adocs['historical_reference_policy'];require(len(policy['mappings'])==1 and policy['active_engine_canonical_map_authority'] is False and policy['automatic_fallback'] is False and policy['native_source_or_checkpoint_or_review_rebinding'] is False,'Historical policy scope')
    mapping=policy['mappings'][0];require(mapping['may_execute_archived_code'] is False and mapping['allowed_role']=='historical_planning_code' and mapping['allowed_pin_container']==apins['supplemental']['path'],'Historical archive execution/rebinding forbidden')
    for group in ['inputs','sources','checkpoints']:
        for desc in adocs['snapshot'][group]:consume(desc,'assertion snapshot/'+group)
    for desc in adocs['supplemental']['inputs']:
        if desc=={'path':mapping['original_path'],'sha256':mapping['original_sha256']}:
            consume({'path':mapping['archive_path'],'sha256':mapping['archive_sha256']},'historical nonexecuted archive')
        else:consume(desc,'assertion supplemental')
    context=consume(pinned_descriptor(FACET_PATHS['record_context']['consumer']),'context envelope',True)
    cpins=context['authority_pins'];cdocs={key:consume(desc,'context authority/'+key,True) for key,desc in cpins.items()}
    parent=cdocs['parent_selection']
    require(cpins['parent_selection']=={'path':'editorial/reconciliation/record-context-candidate/parent-selection.json','sha256':'5679f6836e633fd2c9ed24457a0bd251ba667b9c75a0d0c22d7aeb2a4bb348fe'},'Parent selection pin differs')
    for role in ['independent_audit','sourceproof','supplement_parent_inventory']:require(parent[role]==cpins[role],'Context nested authority differs')
    for i,group in enumerate(parent['groups']):require(group['authority']==cpins['group_'+str(i)],'Context group authority differs')
    original=cdocs['independent_audit']['original_scope']
    require(cpins['independent_original_scope']=={'path':str(Path(cpins['independent_audit']['path']).parent/original['path']),'sha256':original['sha256']},'Original audit descriptor differs')
    for desc in cdocs['sourceproof']['source_authorities']:consume(desc,'context native/JSONL')
    rows=[row for group in parent['groups'] for row in group['selections']]
    rows+=cdocs['group_0']['boundary_events_held']+cdocs['group_0']['explicit_exclusions']+cdocs['group_2']['explicit_adjacent_scene_exclusions']
    for row in rows:consume({'path':row['checkpoint'],'sha256':row['checkpoint_sha256']},'context selected/held CP')
    for envelope in [assertion,context]:
        require(envelope['identity_pins']=={'snapshot':pinned_descriptor(SNAPSHOT),'acceptance':pinned_descriptor(ACCEPTANCE)},'Facet identity authority differs')
        for role,desc in envelope['identity_pins'].items():consume(desc,'current identity/'+role)
    for path,identity in identities.items():verify_identity(path,identity)
    return {'descriptors':descriptors,'identities':identities,'roles':{k:sorted(set(v)) for k,v in roles.items()},'archive_execution':False}

def facet_config(project,golden):
    """Private value from creation-fixed golden expectations, never current repins."""
    dependencies=[RENDERER_AUDIT,*[p for paths in FACET_PATHS.values() for p in paths.values()]]
    for path in dependencies:
        identity=golden[str(project/path)]
        require(identity['sha256']==PINS[path],'Facet golden dependency differs')
        verify_identity(project/path,identity)
    audit_raw=g.read_pinned(project/RENDERER_AUDIT,PINS[RENDERER_AUDIT],64*1024*1024)[0]
    require(hashlib.sha256(audit_raw).hexdigest()==PINS[RENDERER_AUDIT],'Facet audit changed before parse')
    verify_identity(project/RENDERER_AUDIT,golden[str(project/RENDERER_AUDIT)])
    audit=json.loads(audit_raw)
    require(audit.get('status')=='PASS' and audit.get('reviewed_renderer_sha256')==PINS[RENDERER] and audit.get('reviewed_engine_sha256')==PINS[ENGINE] and audit.get('reviewed_modules')=={k:FACET_HASHES[k]['module'] for k in FACET_HASHES},'Exact final integration approval mismatch')
    dynamic={}
    for label in ['active-render','active-display']:
        path=project/('editorial/reconciliation/'+label+'.json');identity=golden[str(path)]
        verify_identity(path,identity);dynamic[label]=identity['sha256']
    roles={family:{role:pinned_descriptor(path) for role,path in paths.items()} for family,paths in FACET_PATHS.items()}
    for family in roles:
        source=FACET_PATHS[family]['module'];dest=PRIVATE_MODULES[source]
        identity=golden[str(project/dest)];require(identity['sha256']==PINS[source],'Private facet module pin differs');verify_identity(project/dest,identity)
        roles[family]['module']={'path':dest,'sha256':PINS[source]}
    return {'schema_version':1,'identity_or_source_record_changes':False,'renderer_sha256':PINS[RENDERER],'engine_sha256':PINS[ENGINE],
        'active_render_sha256':dynamic['active-render'],'active_display_sha256':dynamic['active-display'],
        'snapshot':pinned_descriptor(SNAPSHOT),'identity_acceptance':pinned_descriptor(ACCEPTANCE),'independent_integration_audit':pinned_descriptor(RENDERER_AUDIT),**roles}

def sha(path):return g.sha(path)
LOADED_RUNNER_SHA256=sha(Path(__file__))
LOADED_CHILD_SHA256=sha(HERE/'preflight_child.py')
LOADED_GUARD_SHA256=sha(HERE/'preflight_guard.py')
LOADED_BOOTSTRAP_SHA256=sha(HERE/'preflight_bootstrap.py')

def read(path,pin=None,*,identity=None,unbound=False):return g.read_json(path,pin,expected_identity=identity,unbound=unbound)
def dump(path,obj):Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def now():return datetime.now(timezone.utc).isoformat()
def relative(path):
    require(isinstance(path,(str,Path)),'Project-relative path required')
    p=Path(path);require(not p.is_absolute() and '..' not in p.parts and str(p) not in {'.',''},'Unsafe project-relative path');return p

def engine_approval(project,path,pin,code_pointer='/candidate/sha256'):
    p=project/relative(path);require(p.is_file() and not p.is_symlink(),'Engine audit missing/not regular')
    require(sha(p)==pin,'Engine audit hash mismatch');a=read(p,pin)
    require(a.get('status') in {'PASS','PASS_bounded_exact_byte_code_audit'} and not a.get('blocking_findings',0),'Independent engine verdict is not PASS')
    require(code_pointer=='/candidate/sha256','Exact approved engine audit pointer required')
    v=a
    for part in code_pointer[1:].split('/'):
        key=part.replace('~1','/').replace('~0','~');v=v[int(key)] if isinstance(v,list) else v[key]
    require(v==PINS[ENGINE],'Independent engine audit does not pin exact candidate')
    return {'path':str(relative(path)),'sha256':pin,'code_pointer':code_pointer,'engine_sha256':v}

def software_cap_approval(args):
    """Check explicit code/resource expectations; native review occurs externally."""
    for name,loaded in [('runner',LOADED_RUNNER_SHA256),('child',LOADED_CHILD_SHA256),('guard',LOADED_GUARD_SHA256),('bootstrap',LOADED_BOOTSTRAP_SHA256)]:
        require(getattr(args,name+'_sha256')==loaded==sha(HERE/('preflight_'+name+'.py')),'Explicit loaded '+name+' pin mismatch')
    config_path=PROJECT/relative(args.software_cap_config);require(sha(config_path)==args.software_cap_config_sha256,'Software cap configuration hash mismatch');config=read(config_path,args.software_cap_config_sha256)
    require(set(config)=={'schema_version','memory_mode','memory_limit_bytes','watchdog_interval_seconds','timeout_seconds','acknowledge_no_kernel_guarantee','preflight_only','expected_runner_sha256','expected_child_sha256','expected_guard_sha256','expected_bootstrap_sha256'},'Software cap configuration fields')
    require(type(config['schema_version']) is int and config['schema_version']==1 and config['memory_mode']=='software-rss' and config['acknowledge_no_kernel_guarantee'] is True and config['preflight_only'] is True,'Explicit software-cap limitations not acknowledged')
    require(all(config['expected_'+name+'_sha256']==getattr(args,name+'_sha256') for name in ['runner','child','guard','bootstrap']),'Software config code pins mismatch')
    require(type(config['memory_limit_bytes']) is int and config['memory_limit_bytes']==args.memory_mib*1024*1024 and config['timeout_seconds']==args.timeout_seconds and type(config['timeout_seconds']) is int and config['timeout_seconds']>0,'Software config/CLI resource limits differ')
    require(type(config['watchdog_interval_seconds']) in {int,float} and config['watchdog_interval_seconds']==0.05,'Invalid software watchdog interval')
    return {'config_path':str(relative(args.software_cap_config)),'config_sha256':args.software_cap_config_sha256,'config':config}

def gate(args):
    require(args.run_full_corpus and args.root_authorized_run,'Both explicit parent run flags required')
    require(sys.flags.isolated==1 and sys.flags.no_site==1 and sys.flags.dont_write_bytecode==1 and sys.flags.optimize==0,'Checked isolated unoptimized parent required')
    require(sha(HERE/'preflight_runner.py')==LOADED_RUNNER_SHA256,'Runner changed after loading')
    require(args.memory_mode=='software-rss' and args.memory_mib==4096 and args.timeout_seconds==3600,'Exact prospective4GiB/50ms/3600 only; no fallback')
    require(args.runner_sha256==LOADED_RUNNER_SHA256 and args.child_sha256==LOADED_CHILD_SHA256,'Explicit loaded runner/child pins required')
    require(args.engine_audit_code_pointer=='/candidate/sha256','Exact approved engine audit pointer required')
    software_selection=software_cap_approval(args) # bind expected code/resources before domain metadata intake
    for field,path in [('renderer_sha256',RENDERER),('engine_sha256',ENGINE),('acceptance_sha256',ACCEPTANCE),('snapshot_sha256',SNAPSHOT)]:require(getattr(args,field)==PINS[path],'Explicit '+field+' must match reviewed pin')
    for p,h in PINS.items():require(sha(PROJECT/p)==h,'Candidate/authority changed: '+p)
    require(args.engine_audit==ENGINE_AUDIT and args.engine_audit_sha256==PINS[ENGINE_AUDIT],'Exact root-provided independent engine report required')
    graph=read(PROJECT/GRAPH_PREFLIGHT,PINS[GRAPH_PREFLIGHT])
    require(graph['status']=='PASS_parent_preflight_no_publication' and graph['candidate_engine_sha256']==PINS[ENGINE] and graph['acceptance_sha256']==PINS[ACCEPTANCE] and graph['snapshot_sha256']==PINS[SNAPSHOT] and graph['independent_engine_audit_sha256']==PINS[ENGINE_AUDIT],'Graph preflight authority mismatch')
    approval=engine_approval(PROJECT,args.engine_audit,args.engine_audit_sha256,args.engine_audit_code_pointer)
    a=read(PROJECT/RENDERER_AUDIT,PINS[RENDERER_AUDIT]);require(a.get('status')=='PASS' and a.get('reviewed_renderer_sha256')==PINS[RENDERER] and a.get('reviewed_module_sha256')==PINS[HELPER],'Renderer independent approval mismatch')
    approval['software_cap_selection']=software_selection
    authority={str(PROJECT/p):file_identity(PROJECT/p,h) for p,h in PINS.items()}
    for p,h in [(HERE/'preflight_runner.py',args.runner_sha256),(HERE/'preflight_child.py',args.child_sha256),(HERE/'preflight_guard.py',args.guard_sha256),(HERE/'preflight_bootstrap.py',args.bootstrap_sha256)]:authority[str(p)]=file_identity(p,h)
    if approval['software_cap_selection']:
        sw=approval['software_cap_selection']
        p=PROJECT/sw['config_path'];authority[str(p)]=file_identity(p,sw['config_sha256'])
    approval['frozen_authorities']=authority
    approval['runner_sha256']=args.runner_sha256;approval['child_sha256']=args.child_sha256
    return approval

def revalidate_authorities(approval):
    for p,identity in approval['frozen_authorities'].items():verify_identity(p,identity)

def inventory(project,approval):
    """Enumerate immutable intake inputs only; never copy generated atlas output."""
    files={};external={};original_identities={}
    def add(rel,pin=None):
        p=project/relative(rel);require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(project.resolve()),'Unsafe/missing copied input '+str(rel));digest=sha(p)
        if pin:require(digest==pin,'Input pin mismatch '+str(rel))
        key=str(relative(rel));require(key not in files or files[key]==digest,'Conflicting input pins');files[key]=digest;original_identities[str(p)]=file_identity(p,digest)
    for p,h in PINS.items():add(p,h)
    add(approval['path'],approval['sha256'])
    if approval.get('software_cap_selection'):
        sw=approval['software_cap_selection'];add(sw['config_path'],sw['config_sha256'])
    # Freeze tooling/display and live configs as authorities; live render config is
    # monitored but replaced only in the private clone by an explicit prospective config.
    for p in ['scripts/atlas.py','scripts/display_atlas.py','editorial/reconciliation/active-display.json','editorial/reconciliation/active-render.json']:add(p)
    config=read(project/'editorial/reconciliation/active-display.json',identity=original_identities[str(project/'editorial/reconciliation/active-display.json')]);add(config['contract_path'],config['contract_sha256'])
    contract=read(project/config['contract_path'],config['contract_sha256'],identity=original_identities[str(project/config['contract_path'])])
    for p,h in contract['proposal_hashes'].items():add(p,h)
    for key,hashkey in [('independent_review','independent_review_sha256')]:
        if config.get(key):add(config[key],config[hashkey])
    add('atlas/manifest.json');add('atlas/windows.json');manifest=read(project/'atlas/manifest.json',identity=original_identities[str(project/'atlas/manifest.json')])
    for p,h in manifest['output_hashes'].items():add('atlas/'+str(relative(p)),h)
    snapshot=read(project/SNAPSHOT,PINS[SNAPSHOT]);ledger=read(project/ACCEPTANCE,PINS[ACCEPTANCE])
    require(len(snapshot['checkpoints'])==522,'Expected frozen 522 checkpoints')
    require({x['path'] for x in snapshot['checkpoints']}=={str(p.relative_to(project)) for p in (project/'atlas/extractions').glob('P*-W*.json')},'Snapshot/actual checkpoint set mismatch')
    require([(r['path'],r['sha256']) for r in snapshot['reviews']]==[(r['path'],r['sha256']) for r in ledger['reviews']],'Snapshot/acceptance reviews mismatch')
    require(sum(len(r['accepted_decision_ids']) for r in ledger['reviews'])==1326 and sum(len(r.get('accepted_proposal_ids',[])) for r in ledger['reviews'])==10,'Prospective ledger count mismatch')
    for x in snapshot['checkpoints']+snapshot['reviews']:add(x['path'],x['sha256'])
    for x in snapshot['sources']:
        p=Path(x['path'])
        if p.is_absolute():require(p.is_file() and sha(p)==x['sha256'],'Native source hash mismatch');external[str(p)]=x['sha256']
        else:add(x['path'],x['sha256'])
    for s in manifest['sources']:
        p=Path(s['path']);require(p.is_absolute() and sha(p)==s['sha256'],'Native manifest source mismatch');external[str(p)]=s['sha256']
        for key in ['journal_path','raw_copy_path','chapters_path']:
            if s.get('metadata',{}).get(key):add('atlas/'+str(relative(s['metadata'][key])))
    facet_inputs=facet_inventory(project)
    for name,pin in facet_inputs['descriptors'].items():
        if Path(name).is_absolute():external[name]=pin
        else:add(name,pin)
    for path,identity in facet_inputs['identities'].items():
        require(path not in original_identities or original_identities[path]==identity,'Facet inventory identity drift')
        original_identities[path]=identity
    # Monitor production code/config without installing it in the private scripts.
    monitored={str(project/p):sha(project/p) for p in ['scripts/render_atlas.py','scripts/reconcile_atlas.py','editorial/reconciliation/active-render.json','editorial/reconciliation/active-display.json']}
    context=project/'editorial/reconciliation/active-review-context.json'
    if context.exists():monitored[str(context)]=sha(context)
    optional_facets=project/FACET_CONFIG
    if optional_facets.exists():monitored[str(optional_facets)]=sha(optional_facets)
    absent=[str(p) for p in [context,optional_facets] if not p.exists() and not p.is_symlink()]
    for p,h in {**external,**monitored}.items():original_identities[p]=file_identity(p,h)
    return {'facet_authorities':facet_inputs,'original_identities':original_identities,'copied':files,'external_read_only':external,'monitored_production':monitored,'monitored_absent_paths':absent,'copied_bytes':sum((project/p).stat().st_size for p in files),'generated_output_copied':False}

def private_configs(clone,acceptance_path,acceptance_sha,helper_path,helper_sha,audit_path,audit_sha,renderer_sha, golden=None, guard=None):
    """Only truthful prospective pins; immutable audit/report bytes never rewritten."""
    for rel,pin in [(acceptance_path,acceptance_sha),(helper_path,helper_sha),(audit_path,audit_sha),('scripts/render_atlas.py',renderer_sha)]:require(sha(clone/relative(rel))==pin,'Private config dependency mismatch '+rel)
    audit=read(clone/audit_path,audit_sha);require(audit.get('status')=='PASS' and audit.get('reviewed_renderer_sha256')==renderer_sha and audit.get('reviewed_module_sha256')==helper_sha,'Private config lacks exact real renderer approval')
    folder=clone/'editorial/reconciliation';plain_path(folder);require(folder.is_dir(),'Private config directory missing')
    emit=lambda path,obj:write_golden(path,obj,golden,guard) if golden is not None else dump(path,obj)
    emit(folder/'active-render.json',{'schema_version':1,'acceptance_path':acceptance_path,'acceptance_sha256':acceptance_sha})
    display=folder/'active-display.json';require(golden is not None and str(display) in golden,'Creation-fixed display identity required');verify_identity(display,golden[str(display)])
    emit(folder/'active-review-context.json',{'schema_version':1,'identity_or_fact_acceptance':False,'module_path':helper_path,'module_sha256':helper_sha,'renderer_sha256':renderer_sha,'independent_integration_audit_path':audit_path,'independent_integration_audit_sha256':audit_sha,'acceptance_path':acceptance_path,'acceptance_sha256':acceptance_sha,'active_display_sha256':golden[str(display)]['sha256']})

def identity_from_write_fd(path,fd,expected_sha):
    """Capture the written object while its FD is held; never adopt a path inode."""
    before=os.fstat(fd)
    require(stat.S_ISREG(before.st_mode) and before.st_nlink==1,'Written input is not a singly linked regular file')
    digest=hashlib.sha256();offset=0
    while True:
        raw=os.pread(fd,1024*1024,offset)
        if not raw:break
        digest.update(raw);offset+=len(raw)
    after=os.fstat(fd)
    require((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_nlink)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_nlink),'Written input changed during FD verification')
    require(digest.hexdigest()==expected_sha,'Written input differs from expected bytes')
    identity={'resolved_path':str(Path(path).absolute()),'device':before.st_dev,'inode':before.st_ino,'bytes':before.st_size,'sha256':expected_sha,'links':1}
    verify_written_destination(path,identity)
    return identity

def verify_written_destination(path,identity):
    # Used while the write FD is held AND after closing. Identity stays fixed.
    require(identity['links']==1,'Written input link policy')
    require(file_identity(path,identity['sha256'])==identity,'Written destination replaced/aliased')

def register_owned(guard,rel,fd,directory=False):
    ownership=getattr(guard,'ownership',None)
    if ownership is None:return
    st=os.fstat(fd);identity=[st.st_dev,st.st_ino]
    key='directories' if directory else 'files';table=ownership[key]
    require(str(rel) not in table or table[str(rel)]==identity,'Private owned object changed during construction')
    table[str(rel)]=identity

def copy_private(guard,rel,src,expected):
    """Directory-FD traversal prevents destination ancestor symlink redirection."""
    guard.check();parts=relative(rel).parts;fd=os.dup(guard.fd)
    try:
        walked=[]
        for name in parts[:-1]:
            walked.append(name)
            try:os.mkdir(name,0o700,dir_fd=fd)
            except FileExistsError:
                if hasattr(guard,'ownership'):require('/'.join(walked) in guard.ownership['directories'],'Unowned private directory')
            childfd=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            register_owned(guard,'/'.join(walked),childfd,True);os.close(fd);fd=childfd
        dstfd=os.open(parts[-1],os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        try:
            register_owned(guard,str(rel),dstfd)
            digest=hashlib.sha256()
            g.copy_source(src,dstfd,expected)
            identity=identity_from_write_fd(guard.path/rel,dstfd,expected)
        finally:os.close(dstfd)
        guard.check();verify_written_destination(guard.path/rel,identity)
        return identity
    finally:os.close(fd)

def prepare_clone(project,clone,inputs,approval,on_reserve=None):
    parent_guard=SafeRun(clone.parent);clone_guard=None
    try:
        require(clone.name=='private-project' or approval.get('fixture_only'),'Private clone leaf must be private-project')
        parent_guard.check();os.mkdir(clone.name,0o700,dir_fd=parent_guard.fd)
        clone_guard=SafeRun(clone)
        clone_guard.ownership={'directories':{'.':list(clone_guard.identity)},'files':{}}
        if on_reserve is not None:on_reserve(clone_guard.identity,clone_guard.fd,clone_guard.ownership)
        # Durable reservation is diagnostic only, never reread as cleanup authority.
        fd=parent_guard.new_fd('clone-reservation.json')
        with os.fdopen(fd,'w') as f:json.dump({'device':clone_guard.identity[0],'inode':clone_guard.identity[1]},f)
        golden={}
        for rel,digest in inputs['copied'].items():
            if rel in {'scripts/render_atlas.py','scripts/reconcile_atlas.py'}:continue
            src=project/rel;dst=clone/rel;created_identity=copy_private(clone_guard,rel,src,digest)
            require(sha(dst)==digest and (src.stat().st_dev,src.stat().st_ino)!=(dst.stat().st_dev,dst.stat().st_ino),'Copy integrity/hardlink failure')
            golden[str(dst)]=created_identity
        for src,dst in [(RENDERER,'scripts/render_atlas.py'),(ENGINE,'scripts/reconcile_atlas.py')]:
            golden[str(clone/dst)]=copy_private(clone_guard,dst,project/src,PINS[src])
        for src,dst in PRIVATE_MODULES.items():golden[str(clone/dst)]=copy_private(clone_guard,dst,project/src,PINS[src])
        private_configs(clone,ACCEPTANCE,PINS[ACCEPTANCE],PRIVATE_MODULES[HELPER],PINS[HELPER],RENDERER_AUDIT,PINS[RENDERER_AUDIT],PINS[RENDERER],golden,clone_guard)
        # Verify the complete creation-fixed baseline before consuming config dependencies.
        for path,identity in golden.items():verify_identity(path,identity)
        write_golden(clone/FACET_CONFIG,facet_config(clone,golden),golden,clone_guard)
        nonce=uuid.uuid4().hex;write_golden(clone/'.preflight-private-clone.json',{'nonce':nonce,'never_publish':True,'parent_project':str(project),'engine_approval':approval},golden,clone_guard)
        for p,digest in {**inputs.get('external_read_only',{}),**inputs.get('monitored_production',{})}.items():golden[p]=file_identity(p,digest)
        golden.update(inputs.get('original_identities',{}));golden.update(approval.get('frozen_authorities',{}))
        return {'nonce':nonce,'golden_inputs':golden,'ownership':clone_guard.ownership}
    finally:
        if clone_guard is not None:clone_guard.close()
        parent_guard.close()

def write_golden(path,obj,golden,guard):
    raw=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    expected=hashlib.sha256(raw).hexdigest();guard.check()
    parts=Path(path).relative_to(guard.path).parts;parentfd=os.dup(guard.fd)
    try:
        for name in parts[:-1]:
            childfd=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parentfd);os.close(parentfd);parentfd=childfd
        existing=golden.get(str(path));flags=os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK
        if existing is None:flags|=os.O_CREAT|os.O_EXCL
        fd=os.open(parts[-1],flags,0o600,dir_fd=parentfd)
        try:
            register_owned(guard,str(Path(path).relative_to(guard.path)),fd)
            st=os.fstat(fd);require(st.st_nlink==1,'Aliased generated input')
            if existing:require((st.st_dev,st.st_ino)==(existing['device'],existing['inode']),'Generated input replaced')
            os.ftruncate(fd,0)
            with os.fdopen(fd,'wb',closefd=False) as f:f.write(raw)
            identity=identity_from_write_fd(path,fd,expected)
        finally:os.close(fd)
    finally:os.close(parentfd)
    guard.check();verify_written_destination(path,identity);golden[str(path)]=identity

def plain_path(path):
    p=Path(path).absolute()
    require(p.resolve()==p,'Aliased destination path: '+str(p))
    for part in [p,*p.parents]:
        require(not part.is_symlink(),'Symlink destination ancestor: '+str(part))
        if part.parent.exists():
            require(not any(q.name.casefold()==part.name.casefold() and q.name!=part.name for q in part.parent.iterdir()),'Case alias destination')
    return p

class SafeRun:
    """Retained non-following directory descriptors; exclusive files, no alias writes."""
    def __init__(self,path,create=False):
        self.path=plain_path(path)
        if create:self.path.mkdir(exist_ok=False)
        self.fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        st=os.fstat(self.fd);self.identity=(st.st_dev,st.st_ino)
        self.files={};self.check()
    def check(self):
        plain_path(self.path);st=self.path.stat()
        require((st.st_dev,st.st_ino)==self.identity,'Run directory identity changed')
    def new_fd(self,name):
        require(Path(name).name==name and name not in {'.','..'},'Unsafe run report name');self.check()
        fd=os.open(name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=self.fd)
        st=os.fstat(fd);self.files[name]=(st.st_dev,st.st_ino);return fd
    def write(self,name,obj):
        self.check();raw=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
        if name not in self.files:fd=self.new_fd(name)
        else:
            fd=os.open(name,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=self.fd);st=os.fstat(fd)
            if (st.st_dev,st.st_ino)!=self.files[name] or st.st_nlink!=1:os.close(fd);raise ValueError('Report identity changed')
        try:
            os.ftruncate(fd,0)
            with os.fdopen(fd,'wb',closefd=False) as f:f.write(raw);f.flush()
            os.fsync(fd)
            identity=identity_from_write_fd(self.path/name,fd,hashlib.sha256(raw).hexdigest())
        finally:os.close(fd)
        verify_written_destination(self.path/name,identity);return identity
    def close(self):os.close(self.fd)

def reserve_run(project,protected=()):
    root=plain_path(HERE/'runs')
    for target in [project/'atlas',*protected]:
        target=Path(target).resolve()
        require(not root.is_relative_to(target) and not target.is_relative_to(root),'Run root overlaps protected inputs/output')
    if not root.exists():root.mkdir(exist_ok=False)
    parent=SafeRun(root)
    try:
        name='full-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex
        parent.check();os.mkdir(name,0o700,dir_fd=parent.fd)
        run=SafeRun(root/name);run.parent_guard=parent;return run
    except BaseException:parent.close();raise

def _same_directory(st,identity):
    return stat.S_ISDIR(st.st_mode) and (st.st_dev,st.st_ino)==identity

def _clean_owned_contents(fd,relative,ownership,check_ancestry):
    """Reclaim positively created files by verified FDs; never unlink any names."""
    check_ancestry()
    prefix='' if relative=='.' else relative+'/'
    expected={key[len(prefix):].split('/')[0] for table in [ownership['files'],ownership['directories']] for key in table if key!='.' and key.startswith(prefix)}
    with os.scandir(fd) as entries:names={entry.name for entry in entries}
    require(names==expected,'Cleanup owned entry set changed')
    for name in sorted(names):
        check_ancestry();key=prefix+name
        if key in ownership['directories']:
            identity=tuple(ownership['directories'][key])
            childfd=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            try:
                require(_same_directory(os.fstat(childfd),identity),'Cleanup child directory differs from creation record')
                def child_ancestry():
                    check_ancestry()
                    require(_same_directory(os.stat(name,dir_fd=fd,follow_symlinks=False),identity),'Cleanup child directory moved/replaced')
                _clean_owned_contents(childfd,key,ownership,child_ancestry);child_ancestry()
            finally:os.close(childfd)
        else:
            identity=tuple(ownership['files'][key])
            filefd=os.open(name,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
            try:
                def check_file():
                    check_ancestry();opened=os.fstat(filefd);named=os.stat(name,dir_fd=fd,follow_symlinks=False)
                    require(stat.S_ISREG(opened.st_mode) and opened.st_nlink==1 and (opened.st_dev,opened.st_ino)==identity,'Cleanup file differs from singly linked creation record')
                    require(stat.S_ISREG(named.st_mode) and (named.st_dev,named.st_ino)==identity,'Cleanup file name moved/replaced')
                check_file();os.ftruncate(filefd,0);check_file()
            finally:os.close(filefd)
        check_ancestry()

def guarded_cleanup(run,clone,identity,reserved_fd=None,ownership=None):
    run.check();run.parent_guard.check()
    require(clone.parent==run.path and clone.name=='private-project','Cleanup outside reserved clone')
    try:entry=os.stat(clone.name,dir_fd=run.fd,follow_symlinks=False)
    except FileNotFoundError:
        require(identity is None,'Reserved clone moved/missing; cleanup retained')
        return 'absent'
    require(_same_directory(entry,identity),'Clone identity changed; cleanup refused')
    require(ownership and tuple(ownership['directories']['.'])==identity,'Cleanup lacks positive creation ownership')
    fd=os.dup(reserved_fd) if reserved_fd is not None else os.open(clone.name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=run.fd)
    try:
        require(_same_directory(os.fstat(fd),identity),'Reserved cleanup FD identity differs')
        def check_current():
            run.check();run.parent_guard.check()
            require(_same_directory(os.fstat(fd),identity),'Cleanup FD no longer reserved object')
            require(_same_directory(os.stat(clone.name,dir_fd=run.fd,follow_symlinks=False),identity),'Reserved clone moved/replaced during cleanup')
        check_current();_clean_owned_contents(fd,'.',ownership,check_current);check_current()
        return 'cleaned_owned_contents_retained_shells'
    finally:os.close(fd)

def tree_state(root):
    out={}
    for p in sorted(root.rglob('*')):
        rel=str(p.relative_to(root))
        if p.is_symlink():out[rel]={'type':'symlink','target':str(p.readlink())}
        elif p.is_file():out[rel]={'type':'file','sha256':sha(p),'bytes':p.stat().st_size}
        else:out[rel]={'type':'directory'}
    return out

def _run_child(job,run_dir,timeout_seconds=3600):
    require(timeout_seconds==3600 and job['memory_limit_bytes']==g.CAP and job.get('memory_mode')=='software-rss' and job.get('watchdog_interval_seconds')==g.INTERVAL,'Exact root-selected resource contract required')
    safe=SafeRun(run_dir);clone=Path(job['clone']);process=None;result={'status':'FAIL_before_child','actual_publish':False};before=None;owner=None;outputs={}
    try:
        verify_golden(job);require(job['child_sha256']==LOADED_CHILD_SHA256,'Job child pin differs');verify_identity(HERE/'preflight_child.py',job['golden_inputs'][str(HERE/'preflight_child.py')])
        owner=[clone.stat().st_dev,clone.stat().st_ino];before=g.namespace_state(sys.modules[__name__],clone,owner);safe.write('clone-before.json',before)
        job_identity=safe.write('job.json',job);envelope={'job_path':str(run_dir/'job.json'),'job_identity':job_identity,'harness_path':str(HERE/'preflight_child.py'),'harness_identity':file_identity(HERE/'preflight_child.py',job['child_sha256'])};safe.write('launch-envelope.json',envelope)
        code={name:g.descriptor(HERE/filename) for name,filename in [('guard','preflight_guard.py'),('child','preflight_child.py'),('runner','preflight_runner.py')]}
        for name,desc in code.items():verify_identity(desc['resolved_path'],job['golden_inputs'][desc['resolved_path']])
        bootstrap=g.read(g.descriptor(HERE/'preflight_bootstrap.py',job['golden_inputs'][str(HERE/'preflight_bootstrap.py')]['sha256'])).decode()
        launch={'mode':'child','code':code,'job_path':envelope['job_path'],'envelope':envelope};verify_golden(job);_child.verify_envelope(envelope)
        process=g._spawn_owned([sys.executable,'-I','-S','-B','-c',bootstrap,json.dumps(launch,separators=(',',':'))]);code,outputs,failure=g.monitor(process)
        life=process._diagnostic_lifecycle;result.update(child_exit_code=code,lifecycle=life,parent_wait4_peak_rss_bytes=life['final_peak_rss_bytes'],requested_memory_cap_bytes=g.CAP,actual_publish=False)
        if failure:result['status']=failure
        elif code!=0:result['status']='FAIL_child_exit'
        else:
            require(not outputs['stderr'],'Unexpected child stderr');result.update(g.parse(outputs['stdout']));require(result.get('status')=='PASS_preflight_no_publication' and result.get('publication_intercepted') is True and result.get('actual_publish') is False,'Missing genuine final sentinel')
        # Metadata only: full report retained once, separate bounded raw failures.
        if not result['status'].startswith('PASS'):result['child_error_evidence']=g.child_error_evidence(outputs)
        verify_golden(job);_child.verify_envelope(envelope)
    except BaseException as exc:g.record_failure(result,'child_lifecycle',exc)
    finally:
        try:
            if process is not None and id(process) in g._OWNED:
                life=g._life(process)
                try:g._finish_owned(process,kill=True)
                finally:g._OWNED.pop(id(process),None)
                result['lifecycle']={'wait4_reaps':life['wait4_reaps'],'group_state':life['group_state'],'child_reaped':life['wait4_reaps']==1}
            if process is not None and hasattr(process,'_diagnostic_lifecycle'):result['lifecycle']=process._diagnostic_lifecycle
        except BaseException as exc:g.record_failure(result,'owned_teardown',exc)
        try:
            if owner is not None:
                after=g.namespace_state(sys.modules[__name__],clone,owner,before);safe.write('clone-after.json',after);result['clone_tree_unchanged']=before is not None and before==after;require(result['clone_tree_unchanged'],'Clone namespace differs')
        except BaseException as exc:g.record_failure(result,'clone_namespace',exc);result['clone_tree_unchanged']=False
        try:
            verify_golden(job);_child.verify_envelope(envelope) if 'envelope' in locals() else None
        except BaseException as exc:g.record_failure(result,'late_child_provenance',exc)
        try:safe.write('child-lifecycle.json',result.get('lifecycle',{'uncertain':True,'child_launched':process is not None}))
        except BaseException as exc:g.record_failure(result,'child_lifecycle_report',exc)
        finally:
            try:safe.close()
            except BaseException as exc:g.record_failure(result,'child_container_close',exc)
    return result

def run_child(job,run_dir,timeout_seconds=3600):
    return _run_child(job,run_dir,timeout_seconds)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-full-corpus',action='store_true');parser.add_argument('--root-authorized-run',action='store_true')
    for name in ['renderer-sha256','engine-sha256','acceptance-sha256','snapshot-sha256','engine-audit','engine-audit-sha256']:parser.add_argument('--'+name)
    parser.add_argument('--engine-audit-code-pointer',default='/candidate/sha256')
    parser.add_argument('--memory-mode',choices=['kernel','software-rss'],default='kernel')
    for name in ['runner-sha256','child-sha256','guard-sha256','bootstrap-sha256','software-cap-config','software-cap-config-sha256']:parser.add_argument('--'+name)
    parser.add_argument('--memory-mib',type=int,default=2048);parser.add_argument('--timeout-seconds',type=int,default=3600);parser.add_argument('--keep-clone',action='store_true')
    args=parser.parse_args(argv)
    if not args.run_full_corpus:parser.print_help();return 0
    approval=gate(args) # Gate before creating directories or copying actual corpus.
    # Light metadata only. No full corpus read/clone until safe reservation exists.
    native=[Path(x['path']).parent for x in read(PROJECT/SNAPSHOT,PINS[SNAPSHOT])['sources'] if Path(x['path']).is_absolute()]
    run=reserve_run(PROJECT,[*native,*approval['frozen_authorities']]);run_dir=run.path;clone=run_dir/'private-project'
    # Reserved emergency FD remains usable even if primary report writing fails.
    terminals=g.TerminalSet(run);started=now();phase='terminal_reservation';inputs=None;clone_identity=None;clone_fd=None;clone_ownership=None
    report={'status':'FAIL_parent_exception','actual_publish':False};cleanup='not_started'
    try:
        terminals.reserve();phase='inventory'
        run.write('checkpoint.json',{'status':phase,'started_utc':started,'actual_publish':False})
        revalidate_authorities(approval);inputs=inventory(PROJECT,approval);revalidate_authorities(approval);run.write('input-inventory.json',inputs)
        require(shutil.disk_usage(run_dir).free>inputs['copied_bytes']*2+128*1024*1024,'Insufficient free disk for normal-copy clone and reports')
        phase='clone';run.check()
        def remember_clone(identity,fd=None,ownership=None):
            nonlocal clone_identity,clone_fd,clone_ownership
            clone_identity=identity;clone_ownership=ownership
            if fd is not None:clone_fd=os.dup(fd)
        prepared=prepare_clone(PROJECT,clone,inputs,approval,on_reserve=remember_clone)
        revalidate_authorities(approval)
        code_pins={p:prepared['golden_inputs'][str(clone/p)]['sha256'] for p in ['scripts/render_atlas.py','scripts/reconcile_atlas.py','scripts/display_atlas.py','scripts/atlas.py']}
        job={'clone':str(clone),'nonce':prepared['nonce'],'child_sha256':approval['child_sha256'],'runner_sha256':approval['runner_sha256'],'golden_inputs':prepared['golden_inputs'],'code_pins':code_pins,'snapshot_path':SNAPSHOT,'acceptance_path':ACCEPTANCE,'memory_limit_bytes':args.memory_mib*1024*1024,'memory_mode':args.memory_mode,'watchdog_interval_seconds':approval['software_cap_selection']['config']['watchdog_interval_seconds'] if approval.get('software_cap_selection') else 0.05,'expected_counts':{'total_windows':522,'reviewed_extraction_windows':522,'total_segments':103270,'reviewed_owned_segments':103270,'accepted_decisions':1326,'scoped_corrections':10,'pending_decisions':110,'record_lineage_count':219979,'unsupported_references':78,'typed_binding_leaf_changes_only':22756,'typed_medium_literal_annotations':30,'new_channel_relay_changed_leaves':5,'recognition_annotations':10,'editorial_facets_enabled':True}}
        phase='child';verify_golden(job);run.write('golden-manifest.json',job['golden_inputs'])
        run.write('checkpoint.json',{'status':'child_ready','started_utc':started,'actual_publish':False})
        report=run_child(job,run_dir,args.timeout_seconds)
        phase='postcheck';revalidate_authorities(approval)
        for path,identity in inputs['original_identities'].items():verify_identity(path,identity)
        changed=[p for p in inputs.get('monitored_absent_paths',[]) if Path(p).exists() or Path(p).is_symlink()]
        for path,digest in {**{str(PROJECT/p):h for p,h in inputs['copied'].items()},**inputs['external_read_only'],**inputs['monitored_production']}.items():
            if sha(path)!=digest:changed.append(path)
        report.update(original_inputs_unchanged=not changed,changed_inputs=changed,engine_independent_approval=approval)
        if changed:report['status']='FAIL_original_input_changed'
    except BaseException as exc:
        report.update(status='FAIL_parent_exception',phase=phase,cause={'type':type(exc).__name__,'message':str(exc)[:2000]})
    finally:
        try:revalidate_authorities(approval)
        except BaseException as exc:
            report.update(status='FAIL_authority_changed',authority_error={'type':type(exc).__name__,'message':str(exc)})
        try:
            if clone_ownership is not None:run.write('clone-ownership.json',clone_ownership)
            cleanup='retained_explicitly' if args.keep_clone else guarded_cleanup(run,clone,clone_identity,reserved_fd=clone_fd,ownership=clone_ownership)
        except BaseException as exc:
            cleanup='failed_safe';report.update(status='FAIL_cleanup',cleanup_error={'type':type(exc).__name__,'message':str(exc)})
        report.update(cleanup_policy_sha256=PINS[CLEANUP_POLICY],cleanup_outcome=cleanup,private_clone_removed=cleanup=='absent',private_contents_reclaimed=cleanup=='cleaned_owned_contents_retained_shells',private_shells_retained=cleanup=='cleaned_owned_contents_retained_shells',retained_shell_kinds=['directories','zero_length_files'] if cleanup=='cleaned_owned_contents_retained_shells' else [],started_utc=started,completed_utc=now(),actual_publish=False,links_target='private clone absolute paths; hashes are not final-publication hashes')
        report_identity=None
        report['report_scope']='Complete private result before terminal/close finalization; terminal status is authoritative'
        try:
            phase='report';report_identity=run.write('report.json',report)
            run.write('checkpoint.json',{'status':report['status'],'completed_utc':report['completed_utc'],'actual_publish':False})
        except BaseException as exc:g.record_failure(report,'complete_report',exc)
        finally:
            try:
                if report_identity is not None:verify_written_destination(run.path/'report.json',report_identity)
            except BaseException as exc:g.record_failure(report,'complete_report_identity',exc);report_identity=None
            compact=g.terminal_summary(report,report_identity)
            try:terminals.publish(compact)
            except BaseException as exc:g.record_failure(compact,'terminal_publish',exc);compact['terminal_durability_uncertain']=True
            finally:
                try:
                    if clone_fd is not None:
                        try:os.close(clone_fd)
                        except BaseException as exc:g.record_failure(compact,'clone_fd_close',exc)
                    for container in (run,run.parent_guard):
                        try:container.close()
                        except BaseException as exc:g.record_failure(compact,'container_close',exc)
                finally:
                    try:
                        if report_identity is not None:verify_written_destination(run.path/'report.json',report_identity)
                    except BaseException as exc:
                        g.record_failure(compact,'complete_report_final_identity',exc)
                        compact['complete_report']=None;compact['complete_report_invalidated']=True
                        compact['terminal_finalized']=False;compact['terminal_durability_uncertain']=True
                    if compact['status']!=report['status'] and not terminals.emergency.attempted:
                        try:terminals.publish(compact)
                        except BaseException as exc:g.record_failure(compact,'emergency_finalization',exc);compact['terminal_durability_uncertain']=True
                    try:
                        if terminals.close(compact):compact['terminal_durability_uncertain']=True
                    except BaseException as exc:g.record_failure(compact,'terminal_close',exc);compact['terminal_durability_uncertain']=True
            try:
                if report_identity is not None and not compact.get('complete_report_invalidated'):verify_written_destination(run.path/'report.json',report_identity)
            except BaseException as exc:
                g.record_failure(compact,'complete_report_after_close',exc)
                compact['complete_report']=None;compact['complete_report_invalidated']=True
                compact['terminal_finalized']=False;compact['terminal_durability_uncertain']=True
            if not compact.get('terminal_finalized') or compact.get('terminal_durability_uncertain'):report['status']='FAIL_terminal_durability'
            elif not compact['status'].startswith('PASS'):report['status']=compact['status']
    print(json.dumps({'status':report['status'],'terminal_report':str(run_dir/('terminal-emergency.json' if compact.get('terminal_route')=='emergency' else 'terminal.json')),'actual_publish':False},indent=2))
    return 0 if report['status'].startswith('PASS') else 1

if __name__=='__main__':raise SystemExit(main())

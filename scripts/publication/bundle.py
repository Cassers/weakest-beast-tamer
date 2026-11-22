"""Prepare an inactive finite bundle; no live writes, engine or main execution."""
import hashlib,json,os
from pathlib import Path
import reuse
import guarded_io as storage
P=reuse.P
HERE=Path(__file__).resolve().parent
VERIFIER_DIR='scripts/publication'
VERIFIER_PINS={'verify_publication.py': 'be7d92c041df33f1f43b28f0d38aaf88081c0d8bba32f966bb0ddc955626bbda', 'primary_views.py': '7f48719f368187674597f5b2cf2e0081a0310ba07073f0cb27a651c02ae8adda', 'view_invariants.py': 'd55e872bfd7576908efc1dbc955174d94e6a54f0fdaade2039660e27ae1a2c60'}
POLICY='editorial/reconciliation/actual-publication-parent/emission-policy-v1.json'
def encoded(obj):return (json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for data in iter(lambda:f.read(1048576),b''):h.update(data)
 return h.hexdigest()
def create():
 r=reuse.runner_intake();c=reuse.child_module();approval={'path':r.ENGINE_AUDIT,'sha256':r.PINS[r.ENGINE_AUDIT],'software_cap_selection':None}
 inventory=r.inventory(P,approval) # original reviewed read-only intake; no project()
 policy=json.loads(reuse.bytes_checked(P/POLICY,'7391d33a321dac8f45323a3ff86f11fa11a8d0a88abee209a8eeeb405ca0aa59'))
 if policy['actual_execution_authorized'] is not False or policy['selected_mode']!='held_verified_owned_FD_existing_targets_and_O_EXCL_new_targets':raise ValueError('Unexpected parent emission policy')
 # Native review is an external boundary, never a caller-generated PASS object.
 scripts={'scripts/render_atlas.py':r.RENDERER,'scripts/reconcile_atlas.py':r.ENGINE,**{v:k for k,v in r.PRIVATE_MODULES.items()}}
 payload={};sources={}
 for target,source in scripts.items():
  raw=reuse.bytes_checked(P/source,r.PINS[source]);payload[target]=raw;sources[target]={'path':source,'sha256':r.PINS[source]}
 configs={}
 configs['editorial/reconciliation/active-render.json']={'schema_version':1,'acceptance_path':r.ACCEPTANCE,'acceptance_sha256':r.PINS[r.ACCEPTANCE]}
 display='editorial/reconciliation/active-display.json';display_hash=sha(P/display)
 configs['editorial/reconciliation/active-review-context.json']={'schema_version':1,'identity_or_fact_acceptance':False,'module_path':'scripts/review_context.py','module_sha256':r.PINS[r.HELPER],'renderer_sha256':r.PINS[r.RENDERER],'independent_integration_audit_path':r.RENDERER_AUDIT,'independent_integration_audit_sha256':r.PINS[r.RENDERER_AUDIT],'acceptance_path':r.ACCEPTANCE,'acceptance_sha256':r.PINS[r.ACCEPTANCE],'active_display_sha256':display_hash}
 roles={family:{role:{'path':path,'sha256':r.PINS[path]} for role,path in paths.items()} for family,paths in r.FACET_PATHS.items()}
 for family in roles:
  source=r.FACET_PATHS[family]['module'];roles[family]['module']={'path':r.PRIVATE_MODULES[source],'sha256':r.PINS[source]}
 configs[r.FACET_CONFIG]={'schema_version':1,'identity_or_source_record_changes':False,'renderer_sha256':r.PINS[r.RENDERER],'engine_sha256':r.PINS[r.ENGINE],'active_render_sha256':hashlib.sha256(encoded(configs['editorial/reconciliation/active-render.json'])).hexdigest(),'active_display_sha256':display_hash,'snapshot':{'path':r.SNAPSHOT,'sha256':r.PINS[r.SNAPSHOT]},'identity_acceptance':{'path':r.ACCEPTANCE,'sha256':r.PINS[r.ACCEPTANCE]},'independent_integration_audit':{'path':r.RENDERER_AUDIT,'sha256':r.PINS[r.RENDERER_AUDIT]},**roles}
 for target,obj in configs.items():payload[target]=encoded(obj)
 folder=HERE/'inactive-bundle';folder.mkdir(exist_ok=False);baseline={};targets=[]
 for target,raw in payload.items():
  path=P/target
  if path.exists() or path.is_symlink():baseline[target]=c.file_identity(path)
  else:baseline[target]=None
  staged=folder/target;staged.parent.mkdir(parents=True,exist_ok=True);staged.write_bytes(raw)
  targets.append({'target':target,'payload':str(staged.relative_to(P)),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'source':sources.get(target),'baseline':baseline[target]})
 frozen=dict(inventory['original_identities'])
 for name,pin in VERIFIER_PINS.items():path=P/VERIFIER_DIR/name;frozen[str(path)]=c.file_identity(path,pin)
 for source,pin in [(POLICY,'7391d33a321dac8f45323a3ff86f11fa11a8d0a88abee209a8eeeb405ca0aa59'),(reuse.RUNNER,reuse.RUNNER_SHA),(reuse.CHILD,reuse.CHILD_SHA),(reuse.GUARD,reuse.GUARD_SHA),(reuse.BOOTSTRAP,reuse.BOOTSTRAP_SHA)]:frozen[str(P/source)]=c.file_identity(P/source,pin)
 for target in targets:frozen[str(P/target['payload'])]=c.file_identity(P/target['payload'],target['sha256'])
 immutable={p:d for p,d in frozen.items() if Path(p).is_relative_to(P) if str(Path(p).relative_to(P)) not in payload}
 immutable.update({p:d for p,d in frozen.items() if not Path(p).is_relative_to(P)})
 document={'schema_version':1,'status':'INACTIVE_ROOT_PROMOTION_BUNDLE','root':str(P),'actual_execution_authorized':False,'targets':targets,'unchanged_dependencies':{name:c.file_identity(P/name) for name in ['scripts/atlas.py','scripts/display_atlas.py',display]},'frozen_inputs':immutable,'monitored_absent_paths':[p for p in inventory['monitored_absent_paths'] if str(Path(p).relative_to(P)) not in payload],'expected_counts':{'accepted_decisions':1326,'scoped_corrections':10,'recognition_annotations':10,'editorial_facets_enabled':True,'claims':19420,'utterances':29750,'events':3104,'scenes':1996,'reviewed_owned_segments':103270,'reviewed_extraction_windows':522,'editorial_overlays':136,'record_context_links':370},'snapshot':{'path':r.SNAPSHOT,'sha256':r.PINS[r.SNAPSHOT]},'acceptance':{'path':r.ACCEPTANCE,'sha256':r.PINS[r.ACCEPTANCE]},'verifier':{'folder':VERIFIER_DIR,'modules':VERIFIER_PINS},'emission_policy':{'path':POLICY,'sha256':sha(P/POLICY)},'baseline_output_inventory_and_backup':'ROOT prepare phase only; author did not back up or project production outputs','output_manifest_authority':'Derive actual-root intended UTF8 hashes at unchanged renderer final publication boundary, never private preflight URL hashes'}
 metrics_path='scripts/preflight/runs/full-20261031T131650Z-a264a01a990745d09b270afd59246289/report.json';metrics_pin='b06b30bf014cf42923bfc38166c15cbdf6f5c999bb8d1f5600c321e954c12b4c'
 metrics=r.g.read_json(P/metrics_path,metrics_pin)
 document['expected_counts'].update(metrics['invariants']['frozen_graph_metrics'])
 for key in ['entities','unattributed_utterances','original_entity_ids','total_segments','total_windows','editorial_added_source_coverage']:document['expected_counts'][key]=metrics['invariants']['progress'][key]
 document['frozen_inputs'][str(P/metrics_path)]=storage.identity(P/metrics_path,metrics_pin)
 document['prior_preflight_metrics_reference']={'path':metrics_path,'sha256':metrics_pin,'private_output_hashes_are_not_real_root_authority':True,'only_graph_and_coverage_counts_reused':True}
 for path,identity in frozen.items():c.verify_identity(path,identity)
 # Retain the complete reviewed descriptor, adding only current mtime after
 # checking every already-frozen key; emitter metadata uses this exact shape.
 for mapping in (document['frozen_inputs'],document['unchanged_dependencies']):
  for key,want in list(mapping.items()):
   actual=storage.identity(want['resolved_path'],want['sha256'])
   if any(actual[k]!=v for k,v in want.items()):raise ValueError('Original descriptor changed')
   mapping[key]=actual
 for row in document['targets']:
  if row['baseline'] is not None:
   want=row['baseline'];actual=storage.identity(want['resolved_path'],want['sha256'],single=True)
   if any(actual[k]!=v for k,v in want.items()):raise ValueError('Original baseline changed')
   row['baseline']=actual
 (HERE/'bundle.json').write_bytes(encoded(document));return document
if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--prepare-inactive-bundle',action='store_true');args=parser.parse_args()
 if args.prepare_inactive_bundle:print(json.dumps({'inactive_targets':len(create()['targets']),'production_writes':False}))
 else:parser.print_help()

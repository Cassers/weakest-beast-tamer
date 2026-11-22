"""Default-deny root-only tooling. No run without independently pinned approval.

No production action occurs on import or without explicit mode/selection/hash.
"""
import argparse,hashlib,importlib.util,json,os,signal,stat,subprocess,sys,time,types,uuid
from pathlib import Path
HERE=Path(__file__).resolve().parent
REAL_ROOT=Path('/Users/sergio/projects/weakest-beast-tamer')
PACKAGE_FILES={'publication_runner.py','publication_worker.py','guarded_io.py','reuse.py','bundle.py'}
PHASE_SUCCESS_STATUSES={'prepare':{'BACKUP_COMPLETE_NO_LIVE_MUTATION'},'publish':{'PUBLISHED_PARTIAL_REQUIRES_ACTUAL_VERIFICATION'},'verify':{'PASS_ACTUAL_PUBLICATION_MECHANICAL_PARTIAL_ONLY'},'rollback':{'ROLLBACK_COMPLETE_BYTES'}}
def phase_success(mode,result):
 return type(result) is dict and result.get('status') in PHASE_SUCCESS_STATUSES.get(mode,set()) and not result.get('failures')

def require(ok,message):
 if not ok:raise ValueError(message)
def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for raw in iter(lambda:f.read(1048576),b''):h.update(raw)
 return h.hexdigest()
def pairs(items):
 out={}
 for k,v in items:require(k not in out,'Duplicate JSON field');out[k]=v
 return out
def parse(raw):return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
def descriptor(root,value,frozen=None):
 require(type(value) is dict and set(value)=={'path','sha256'},'Exact descriptor required');name=value['path'];require(type(name) is str and name and not name.startswith('/') and all(p and p not in {'.','..'} for p in name.split('/')),'Noncanonical authority path');path=root/name;require(path.resolve()==path and path.is_relative_to(root),'Aliased authority')
 for parent in [path,*path.parents]:require(not parent.is_symlink(),'Symlink authority ancestor')
 before=path.lstat();require(stat.S_ISREG(before.st_mode) and before.st_nlink==1,'Authority not singly linked regular file')
 require(type(value['sha256']) is str and len(value['sha256'])==64 and sha(path)==value['sha256'],'Authority bytes mismatch');raw=path.read_bytes();after=path.lstat();require((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_nlink)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_nlink) and hashlib.sha256(raw).hexdigest()==value['sha256'],'Authority changed before parse')
 if frozen is not None:frozen[str(path)]={'device':before.st_dev,'inode':before.st_ino,'bytes':before.st_size,'mtime_ns':before.st_mtime_ns,'links':before.st_nlink,'sha256':value['sha256'],'resolved_path':str(path)}
 return path,raw

def checked(path,pin,name):
 raw=Path(path).read_bytes();require(hashlib.sha256(raw).hexdigest()==pin,'Package code changed before load');m=types.ModuleType(name);m.__file__=str(path);sys.modules[name]=m;exec(compile(raw,str(path),'exec'),m.__dict__);return m

def resource_selection(config,phase,code):
 require(type(config) is dict and set(config)=={'schema_version','root_selected','phase','memory_mode','memory_limit_bytes','watchdog_interval_seconds','timeout_seconds','acknowledge_no_kernel_guarantee','expected_code_hashes'},'Resource selection schema')
 require(config['schema_version']==1 and config['root_selected'] is True and config['phase']==phase and config['expected_code_hashes']==code,'Missing explicit phase-specific root resources')
 require(config['memory_mode']=='software-rss' and config['acknowledge_no_kernel_guarantee'] is True,'Kernel cap unavailable; software acknowledgment required')
 require(type(config['memory_limit_bytes']) is int and config['memory_limit_bytes']==4*1024**3 and config['watchdog_interval_seconds']==0.05,'Resource ceiling/interval not allowed')
 require(type(config['timeout_seconds']) is int and config['timeout_seconds']==3600,'Invalid timeout');return config

FIXED_SCRIPTS={
 'scripts/render_atlas.py':'f837d5a6dbf4c4caa8528e9ba47946ac6162c8333f7e49fb1317e4c7ea4c66f2',
 'scripts/reconcile_atlas.py':'c03b2c08b3deed08a6412994df4be5c7b5065bb27681abf886324ada8eb72253',
 'scripts/review_context.py':'cf37b0639fa6f877a617d4b731aa3ef9db46edd61de93ca8acc180c9ba57f5a8',
 'scripts/assertion_projection.py':'227c90833713428a196ffca1cc5a827f1c82b1127533105b08ecd057f65a84f8',
 'scripts/record_context.py':'9047bd26fb71b678813e2b0228d5cfe0fd83b6b22dae4b25d668f41b55bd340e'}
FIXED_CONFIGS={
 'editorial/reconciliation/active-render.json':'537e132283f06545c817eb439a8919688ffd4be9d983a72bdcef9967c4741cc3',
 'editorial/reconciliation/active-review-context.json':'6b68687fb9d9e1fe04c0defa9b0f4696486233143097b2e24f2c54bacd584a7b',
 'editorial/reconciliation/active-editorial-facets.json':'57bafd34ad4a6f9ec0fe80d37751832f730895905ce2663935d06db1836dbe51'}
VERIFIER_PINS={'verify_publication.py': 'be7d92c041df33f1f43b28f0d38aaf88081c0d8bba32f966bb0ddc955626bbda', 'primary_views.py': '7f48719f368187674597f5b2cf2e0081a0310ba07073f0cb27a651c02ae8adda', 'view_invariants.py': 'd55e872bfd7576908efc1dbc955174d94e6a54f0fdaade2039660e27ae1a2c60'}
def validate_bundle(bundle,root,io,check_baseline=False):
 require(type(bundle) is dict and bundle.get('root')==str(root) and bundle.get('status')=='INACTIVE_ROOT_PROMOTION_BUNDLE' and bundle.get('actual_execution_authorized') is False,'Wrong inactive bundle authority')
 require(bundle.get('verifier')=={'folder':'scripts/publication','modules':VERIFIER_PINS},'Exact current verifier code required');
 rows=bundle['targets'];require(type(rows) is list and len(rows)==8,'Exact eight promotion targets required');seen=set()
 for row in rows:
  name=io.rel(row['target']);require(name not in seen and name in FIXED_SCRIPTS.keys()|FIXED_CONFIGS.keys(),'Unexpected/duplicate activation target');seen.add(name)
  payload=io.rel(row['payload']);require(payload.startswith('scripts/publication/inactive-bundle/'),'Payload outside inactive bundle')
  io.plain(root/payload);require(sha(root/payload)==row['sha256'],'Inactive payload changed')
  if name in FIXED_SCRIPTS:require(row['sha256']==FIXED_SCRIPTS[name],'Unapproved script payload')
  else:
   require(row['sha256']==FIXED_CONFIGS[name],'Unexpected prospective configuration')
  baseline=row['baseline']
  if check_baseline:
   if baseline is None:require(not (root/name).exists() and not (root/name).is_symlink(),'Activation absence changed')
   else:io.verify(root/name,baseline)
 require(bundle['snapshot']=={'path':'editorial/reconciliation/accepted-primary-v1/snapshot-initial-522.json','sha256':'2742da52979aa9f742921ac271c5953da9277facbcda00f1b95919dbe90398ac'},'Wrong actual identity snapshot')
 require(bundle['acceptance']=={'path':'editorial/reconciliation/accepted-primary-v1/acceptance.json','sha256':'fce29adf87dd5f594fd7c3d396f3c9b8c4e074158b4c7e2324db2a7b4cffa2a6'},'Wrong actual identity ledger')
 require(bundle['expected_counts'].get('accepted_decisions')==1326 and bundle['expected_counts'].get('scoped_corrections')==10 and bundle['expected_counts'].get('editorial_facets_enabled') is True,'Wrong primary contract counts')
 return bundle

def gate(selection_pin,mode):
 require(mode in {'prepare','publish','verify','rollback'},'Explicit root-only mode required')
 require(sys.flags.isolated==1 and sys.flags.no_site==1 and sys.flags.dont_write_bytecode==1 and sys.flags.optimize==0,'Isolated unoptimized -I -S -B required');root=REAL_ROOT;require(root.resolve()==root,'Actual root alias');frozen={};path,raw=descriptor(root,selection_pin,frozen);selection=parse(raw)
 fields={'schema_version','root_authorized','root','bundle','expected_code_hashes','resource_selections','run_parent'}
 require(type(selection) is dict and set(selection)==fields and selection['schema_version']==1 and selection['root_authorized'] is True and selection['root']==str(root),'Explicit root selection required')
 code=selection['expected_code_hashes'];require(type(code) is dict and set(code)==PACKAGE_FILES,'Exact complete reviewed package pins required')
 for name,pin in code.items():require(sha(HERE/name)==pin,'Selected package code differs')
 bpath,braw=descriptor(root,selection['bundle'],frozen);bundle=parse(braw);require(bundle['root']==str(root) and bundle['status']=='INACTIVE_ROOT_PROMOTION_BUNDLE' and bundle['actual_execution_authorized'] is False,'Wrong inactive bundle authority')
 require(set(selection['resource_selections'])=={'publication','verification'},'Separate publication/verifier resources required');resources={}
 for phase,pin in selection['resource_selections'].items():resources[phase]=resource_selection(parse(descriptor(root,pin,frozen)[1]),phase,code)
 name=selection['run_parent'];require(name.startswith('scripts/publication/runs/') and '..' not in name.split('/') and not name.startswith('/'),'Owned run parent required');parent=root/name;require(parent.resolve()==parent and parent.is_dir() and not parent.is_symlink(),'Run parent missing/aliased')
 # Load only checked package bytes; code approval is not a caller validation flag.
 package={name:checked(HERE/(name+'.py'),code[name+'.py'],name) for name in ('reuse','guarded_io')}
 io=package['guarded_io'];io.source_check(bundle['frozen_inputs'])
 validate_bundle(bundle,root,io,check_baseline=mode=='prepare')
 io.source_check(frozen)
 return selection,bundle,package,resources,parent,frozen

def spawn_owned(job,launch_dir,package):
 """Checked captured worker bytes; reviewed owned-PG/wait4/output-bound lifecycle."""
 io=package['guarded_io'];reuse=package['reuse'];reuse.runner_intake();g=sys.modules['preflight_guard']
 launch_dir.mkdir(mode=0o700);guard=io.OwnedDir(launch_dir);process=None;result={'status':'FAIL_BEFORE_CHILD_LAUNCH','atlas_final':False};start=time.monotonic()
 try:
  job_pin=io.new_file(launch_dir/'job.json',io.encode(job),guard)
  raw=reuse.bytes_checked(HERE/'publication_worker.py',job['worker_sha256'])
  worker_code='__file__='+repr(str(HERE/'publication_worker.py'))+'\n'+raw.decode('utf-8')
  process=g._spawn_owned([sys.executable,'-I','-S','-B','-c',worker_code,str(launch_dir/'job.json'),job_pin['sha256']])
  code,outputs,failure=g.monitor(process);life=process._diagnostic_lifecycle
  io.verify(launch_dir/'job.json',job_pin);guard.check()
  stdout_pin=io.new_file(launch_dir/'stdout.json',outputs['stdout'],guard);stderr_pin=io.new_file(launch_dir/'stderr.txt',outputs['stderr'],guard)
  try:result=parse(outputs['stdout'])
  except (ValueError,UnicodeError):result={'status':'FAIL_CHILD_NO_VALID_REPORT','actual_publish':'unknown_check_durable_journal'}
  if failure or code!=0:result.update(child_report_status=result.get('status'),status=failure or 'FAIL_child_exit',actual_publish='unknown_check_durable_journal')
  result.update(stdout=stdout_pin,stderr=stderr_pin,peak_rss_bytes=life['final_peak_rss_bytes'],child_exit_code=code,lifecycle=life)
 except BaseException as exc:result={'status':'FAIL_OWNED_CHILD_LIFECYCLE','error':str(exc)[:2000],'error_type':type(exc).__name__,'actual_publish':'unknown_check_durable_journal'}
 finally:
  if process is not None and id(process) in g._OWNED:
   life=g._life(process)
   try:g._finish_owned(process,kill=True)
   except BaseException as exc:result.update(status='FAIL_OWNED_TEARDOWN',error=str(exc)[:2000])
   finally:g._OWNED.pop(id(process),None)
  result.update(launch_identity=guard.owner,launch_path=str(launch_dir),child_launched=process is not None,child_reaped=process is None or (getattr(process,'_diagnostic_lifecycle',{}).get('wait4_reaps')==1),elapsed_seconds=time.monotonic()-start,memory_mode='software-rss',kernel_memory_guarantee=False,software_polling_overshoot_possible=True,atlas_final=False)
  try:io.new_file(launch_dir/'terminal.json',io.encode(result),guard)
  except BaseException as exc:result.update(status='FAIL_TERMINAL_PERSISTENCE',terminal_error=str(exc)[:1000])
  try:guard.close()
  except BaseException as exc:result.update(status='FAIL_OWNED_CONTAINER_CLOSE',close_error=str(exc)[:1000])
 return result

def run(selection_pin,mode,*,run_path=None,prepared_sha256=None,journal_sha256=None):
 selection,bundle,package,resources,parent,gate_inputs=gate(selection_pin,mode);io=package['guarded_io'];root=REAL_ROOT
 if mode=='prepare':transaction=parent/('transaction-'+uuid.uuid4().hex)
 else:
  require(run_path is not None and prepared_sha256 and journal_sha256,'Frozen prepared run and journal pins required');transaction=root/run_path;require(transaction.resolve()==transaction and transaction.is_relative_to(parent),'Run outside selected owner parent')
 phase='verification' if mode=='verify' else 'publication';module_pins={n[:-3]:selection['expected_code_hashes'][n] for n in ['reuse.py','guarded_io.py']}
 code_identities={str(HERE/n):io.identity(HERE/n,pin,single=True) for n,pin in selection['expected_code_hashes'].items()};code_identities.update(gate_inputs);bpath,braw=descriptor(root,selection['bundle']);io.source_check(code_identities)
 job={'mode':mode,'run':str(transaction),'nonce':uuid.uuid4().hex,'bundle_path':str(bpath),'bundle_sha256':selection['bundle']['sha256'],'package':str(HERE),'module_pins':module_pins,'code_identities':code_identities,'run_parent':str(parent),'run_parent_identity':[parent.stat().st_dev,parent.stat().st_ino],'worker_sha256':selection['expected_code_hashes']['publication_worker.py'],'resources':resources[phase],'prepared_sha256':prepared_sha256,'journal_sha256':journal_sha256}
 result=spawn_owned(job,parent/('launch-'+mode+'-'+uuid.uuid4().hex),package)
 try:
  for p,identity in code_identities.items():io.verify(p,identity)
  io.source_check(bundle['frozen_inputs'])
 except (OSError,ValueError) as exc:result.update(status='FAIL_POSTRUN_INPUT_CHANGE',error=str(exc))
 result['phase_success']=phase_success(mode,result);result['transaction_path']=str(transaction)
 # The earlier child terminal never substitutes for parent post-run source checks.
 final_guard=io.OwnedDir(result['launch_path'],result['launch_identity'])
 try:io.new_file(Path(result['launch_path'])/'root-terminal.json',io.encode(result),final_guard)
 finally:final_guard.close()
 return result

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--mode',choices=['prepare','publish','verify','rollback']);parser.add_argument('--selection-path');parser.add_argument('--selection-sha256');parser.add_argument('--root-authorized',action='store_true');parser.add_argument('--run-path');parser.add_argument('--prepared-sha256');parser.add_argument('--journal-sha256');args=parser.parse_args(argv)
 if not args.mode:parser.print_help();return 0
 require(args.root_authorized and args.selection_path and args.selection_sha256,'Default denied: explicit root selection/pin required')
 result=run({'path':args.selection_path,'sha256':args.selection_sha256},args.mode,run_path=args.run_path,prepared_sha256=args.prepared_sha256,journal_sha256=args.journal_sha256);print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if phase_success(args.mode,result) else 1
if __name__=='__main__':raise SystemExit(main())

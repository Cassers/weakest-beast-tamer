"""Owned child only. No standalone production authority or implicit run mode."""
import contextlib,contextvars,hashlib,inspect,json,os,resource,sys,threading,time,types
from pathlib import Path

PHASE_SUCCESS_STATUSES={'prepare':{'BACKUP_COMPLETE_NO_LIVE_MUTATION'},'publish':{'PUBLISHED_PARTIAL_REQUIRES_ACTUAL_VERIFICATION'},'verify':{'PASS_ACTUAL_PUBLICATION_MECHANICAL_PARTIAL_ONLY'},'rollback':{'ROLLBACK_COMPLETE_BYTES'}}
def phase_success(mode,result):
 return type(result) is dict and result.get('status') in PHASE_SUCCESS_STATUSES.get(mode,set()) and not result.get('failures')

def checked(path,pin,name):
 raw=Path(path).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('Checked worker module bytes mismatch')
 m=types.ModuleType(name);m.__file__=str(path);sys.modules[name]=m;exec(compile(raw,str(path),'exec'),m.__dict__);return m

def install_guard(io,root,run,inputs):
 permit=contextvars.ContextVar('owned_emitter_permission',default=False);checking=threading.local();checked_inputs=set()
 @contextlib.contextmanager
 def allow():
  token=permit.set(True)
  try:yield
  finally:permit.reset(token)
 def audit(event,args):
  if event=='open':
   path,mode,flags=args;writing=(isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
   inside_run=not isinstance(path,int) and Path(os.fsdecode(path)).absolute().is_relative_to(run)
   if writing:io.need(permit.get() or inside_run,'Unapproved write outside guarded emitter')
   elif not isinstance(path,int) and not getattr(checking,'active',False):
    key=str(Path(os.fsdecode(path)).absolute())
    if key in inputs and key not in checked_inputs:
     checking.active=True
     try:io.verify(key,inputs[key]);checked_inputs.add(key)
     finally:checking.active=False
  elif event in {'os.remove','os.rmdir'}:raise ValueError('Deletion forbidden')
  elif event in {'os.rename','os.mkdir','os.link','os.symlink','os.truncate','os.ftruncate','os.chmod','os.chown','os.utime'}:io.need(permit.get() or (args and isinstance(args[0],(str,bytes)) and Path(os.fsdecode(args[0])).absolute().is_relative_to(run)),'Mutation outside guarded emitter')
  elif event in {'os.system','os.fork','os.forkpty','os.exec','os.posix_spawn','subprocess.Popen'} or event.startswith(('socket.','ctypes.')):raise ValueError('Unapproved subprocess/network/native operation')
  elif event=='sqlite3.connect':io.need(os.fsdecode(args[0])=='file:'+str(root/'atlas/corpus.sqlite')+'?mode=ro','Writable database operation denied')
 sys.addaudithook(audit);return allow

def render_with_session(r,session,bundle,inputs,allow,io,reviewed_child,prepared_sha256):
 """Private final-gate adapter; public authority remains root gate + owned job."""
 root=session.root
 original_publish=r.Publication.publish.__code__;expected=bundle['expected_counts'];counts={};first=True;count=0
 def emitter(path,value):
  nonlocal first,count
  frame=inspect.currentframe().f_back;io.need(frame.f_code is original_publish,'Emitter outside original reviewed Publication.publish');publication=frame.f_locals.get('self');mainframe=frame.f_back;io.need(mainframe.f_code is r.main.__code__ and isinstance(publication,r.Publication),'Wrong final emission owner')
  if first:
   io.need(next(iter(publication.files))==path and publication.files[path] is value,'First final lazy-map identity guard failed')
   plan=[]
   for dest,text in publication.files.items():
    digest,size=reviewed_child.text_digest(text);plan.append({'path':dest.relative_to(root).as_posix(),'sha256':digest,'utf8_bytes':size})
   counts.update(reviewed_child.collect_invariants(r,publication,mainframe.f_locals,expected))
   allowed_inputs={**inputs,**{str(root/x['target']):session.current[x['target']] for x in bundle['targets']}}
   for consumed,pin in publication.inputs.files.items():io.need(str(consumed) in allowed_inputs and pin['sha256']==allowed_inputs[str(consumed)]['sha256'],'Consumed input outside frozen or explicitly promoted authorities')
   io.source_check(inputs);publication.inputs.verify()
   with allow():session.set_plan(plan)
   first=False
  name=path.relative_to(root).as_posix();entry=session.plan[name]
  with allow():session.emit(name,(value[i:i+io.CHUNK].encode('utf-8') for i in range(0,len(value),io.CHUNK)),entry['sha256'],entry['utf8_bytes'],'output')
  count+=1
 r.atomic=emitter
 with contextlib.redirect_stdout(sys.stderr):r.main(root/bundle['snapshot']['path'],root/bundle['acceptance']['path'])
 io.need(not first and count==len(session.plan),'Incomplete publication output count');io.source_check(inputs)
 for name,row in session.plan.items():io.verify(root/name,session.current[name])
 result={'status':'PUBLISHED_PARTIAL_REQUIRES_ACTUAL_VERIFICATION','actual_publish':True,'planned_files':count,'planned_utf8_bytes':sum(x['utf8_bytes'] for x in session.plan.values()),'invariants':counts,'journal_sha256':session.evidence_digest(),'actual_plan_sha256':io.identity(session.run/'actual-plan.json')['sha256'],'prepared_sha256':prepared_sha256,'source_inputs_unchanged':True,'per_file_atomic_replacement':False,'atlas_final':False}
 io.new_file(session.run/'publication-result.json',io.encode(result));return result

def perform(job,package):
 io=package['guarded_io'];reuse=package['reuse'];bundle_raw=Path(job['bundle_path']).read_bytes();io.need(hashlib.sha256(bundle_raw).hexdigest()==job['bundle_sha256'],'Bundle changed before worker parse');bundle=json.loads(bundle_raw);del bundle_raw;root=Path(bundle['root']);run=Path(job['run'])
 inputs=dict(bundle['frozen_inputs'])
 for path,want in job['code_identities'].items():
  io.need(path not in inputs or inputs[path]==want,'Conflicting consumed authority');inputs[path]=want
 io.source_check(inputs);parent=io.OwnedDir(job['run_parent'],job['run_parent_identity']);parent.close();io.need(run.parent==Path(job['run_parent']),'Transaction outside selected run container');allow=install_guard(io,root,run,inputs)
 if job['mode']=='prepare':
  with allow():session=io.Session.prepare(root,run,{x['target']:x['baseline'] for x in bundle['targets']},inputs,job['nonce'])
  try:journal_sha=session.evidence_digest();prepared_pin=session.prepared_identity;journal_pin=io.identity(run/'writes.jsonl',journal_sha,single=True)
  finally:session.close()
  io.verify(run/'prepared.json',prepared_pin);io.verify(run/'writes.jsonl',journal_pin)
  return {'status':'BACKUP_COMPLETE_NO_LIVE_MUTATION','prepared_sha256':prepared_pin['sha256'],'journal_sha256':journal_sha,'source_inputs_unchanged':True}
 with allow():session=io.Session.open(run,job['prepared_sha256'],job['journal_sha256'])
 try:
  io.need(session.root==root and session.run==run,'Prepared root/run differs from selected actual authority')
  # Every phase retains preparation authorities, never a new baseline.
  io.need(all(path in session.data['inputs'] and session.data['inputs'][path]==want for path,want in inputs.items()),'Current phase differs from frozen prepared authorities')
  if job['mode']=='rollback':
   with allow():result=session.rollback()
   result['journal_sha256']=session.journal.verify_prefix();io.source_check(inputs);return result
  if job['mode']=='publish':
   session.boundary()
   for entry in bundle['targets']:
    raw=reuse.bytes_checked(root/entry['payload'],entry['sha256'])
    with allow():session.emit_bytes(entry['target'],raw,entry['sha256'],'activation')
   engine=checked(root/'scripts/reconcile_atlas.py','c03b2c08b3deed08a6412994df4be5c7b5065bb27681abf886324ada8eb72253','reconcile_atlas')
   checked(root/'scripts/display_atlas.py',bundle['unchanged_dependencies']['scripts/display_atlas.py']['sha256'],'display_atlas')
   r=checked(root/'scripts/render_atlas.py','f837d5a6dbf4c4caa8528e9ba47946ac6162c8333f7e49fb1317e4c7ea4c66f2','publication_exact_renderer')
   return render_with_session(r,session,bundle,inputs,allow,io,reuse.child_module(),job['prepared_sha256'])
  if job['mode']=='verify':
   session.boundary()
   pins=bundle['verifier']['modules'];folder=root/bundle['verifier']['folder']
   checked(folder/'view_invariants.py',pins['view_invariants.py'],'view_invariants');checked(folder/'primary_views.py',pins['primary_views.py'],'primary_views');v=checked(folder/'verify_publication.py',pins['verify_publication.py'],'verify_publication')
   authority={'code':{'engine':{'path':'scripts/reconcile_atlas.py','sha256':v.ENGINE},'renderer':{'path':'scripts/render_atlas.py','sha256':v.RENDERER},'display':{'path':'scripts/display_atlas.py','sha256':v.DISPLAY}},'configs':{},'snapshot':bundle['snapshot'],'ledger':bundle['acceptance']}
   for role,name in v.CONFIGS.items():
    relative='editorial/reconciliation/'+name
    if relative in session.current:
     owned=session.current[relative];io.verify(root/relative,owned);authority['configs'][role]={'path':relative,'sha256':owned['sha256']}
    else:
     owned=bundle['unchanged_dependencies'][relative];io.verify(root/relative,owned);authority['configs'][role]={'path':relative,'sha256':owned['sha256']}
   for role,name in [('manifest','manifest.json'),('windows','windows.json'),('database','corpus.sqlite')]:
    relative='atlas/'+name;owned=bundle['frozen_inputs'][str(root/relative)];io.verify(root/relative,owned);authority[role]={'path':relative,'sha256':owned['sha256']}
   report_path=run/'actual-verification-partial.json';report=v.verify(root,authority,report_path)
   io.need(report['status'] in {'PASS_actual_partial_primary_publication','PASS_WITH_STALE_GENERATED_ROUTES'} and report['atlas_final'] is False,'Actual verifier did not return verified partial success');io.source_check(inputs)
   return {'status':'PASS_ACTUAL_PUBLICATION_MECHANICAL_PARTIAL_ONLY','actual_verifier_returned_normally':True,'verification_report_sha256':io.identity(report_path)['sha256'],'verification_status':report['status'],'atlas_final':False,'source_inputs_unchanged':True,'journal_sha256':session.evidence_digest()}
  raise ValueError('Unknown worker mode')
 finally:session.close()

def owned_rss_bytes():
 if sys.platform not in {'darwin','linux'}:raise ValueError('Unsupported owned RSS platform')
 return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024)

def enforce_watchdog(stop,cap,interval):
 while not stop.wait(interval):
  if owned_rss_bytes()>cap:os._exit(137)

def main():
 started=time.monotonic();job=None;result={};stop=threading.Event()
 try:
  if not (sys.flags.isolated==1 and sys.flags.no_site==1 and sys.flags.dont_write_bytecode==1 and sys.flags.optimize==0):raise ValueError('Isolated unoptimized worker required')
  if len(sys.argv)!=3:raise ValueError('Owned child requires exact job path/hash')
  path=Path(sys.argv[1]);raw=path.read_bytes()
  if hashlib.sha256(raw).hexdigest()!=sys.argv[2]:raise ValueError('Owned child job hash mismatch')
  job=json.loads(raw);selfraw=Path(__file__).read_bytes()
  if hashlib.sha256(selfraw).hexdigest()!=job['worker_sha256']:raise ValueError('Owned worker pin mismatch')
  cap=job['resources']['memory_limit_bytes'];interval=job['resources']['watchdog_interval_seconds']
  if sys.platform not in {'darwin','linux'}:raise ValueError('Unsupported owned RSS platform')
  if job['resources']['memory_mode']!='software-rss' or type(cap) is not int or not 128*1024*1024<=cap<=4*1024**3 or interval!=0.05:raise ValueError('Unsupported/unselected resource mode')
  resource.setrlimit(resource.RLIMIT_CORE,(0,0))
  threading.Thread(target=enforce_watchdog,args=(stop,cap,interval),daemon=True).start()
  package={name:checked(Path(job['package'])/(name+'.py'),pin,name) for name,pin in job['module_pins'].items()}
  io=package['guarded_io'];io.need(hashlib.sha256(Path(job['bundle_path']).read_bytes()).hexdigest()==job['bundle_sha256'],'Child bundle changed')
  del raw,selfraw
  result=perform(job,package)
 except BaseException as exc:result={'status':'FAIL_CHILD_PARTIAL_STATE_RETAINED','error_type':type(exc).__name__,'error':str(exc)[:2000],'actual_publish':'unknown_check_durable_journal','atlas_final':False}
 finally:
  stop.set();rss=owned_rss_bytes();result.update(elapsed_seconds=time.monotonic()-started,peak_rss_bytes=rss,kernel_memory_guarantee=False,software_polling_overshoot_possible=True)
 result['phase_success']=phase_success(job.get('mode') if job else None,result)
 print(json.dumps(result,ensure_ascii=False),flush=True)
 return 0 if result['phase_success'] else 1
if __name__=='__main__':raise SystemExit(main())

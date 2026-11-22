"""Tiny component/code authority tests only. No actual inventory/clone/main522."""
import ast,contextlib,hashlib,io,json,os,shutil,stat,subprocess,sys,tempfile,time,types,unittest,uuid
from pathlib import Path
from unittest import mock
HERE=Path(__file__).resolve().parent;PROJECT=HERE.parents[1];R=PROJECT/'editorial/reconciliation';FIXTURES=Path(tempfile.mkdtemp(prefix="atlas-preflight-tests-",dir="/private/tmp"))
sys.dont_write_bytecode=True;sys.path.insert(0,str(PROJECT/'scripts'))
AUTHORITIES={}
def load(name,path,pin=None):
 st=path.lstat()
 if not stat.S_ISREG(st.st_mode):raise ValueError('Code not regular')
 raw=path.read_bytes();actual=hashlib.sha256(raw).hexdigest()
 if pin is not None and actual!=pin:raise ValueError('Code pin mismatch')
 AUTHORITIES[str(path)]={'sha256':actual,'device':st.st_dev,'inode':st.st_ino,'mtime_ns':st.st_mtime_ns}
 mod=types.ModuleType(name);mod.__file__=str(path);sys.modules[name]=mod;exec(compile(raw,str(path),'exec'),mod.__dict__);return mod
g=load('preflight_guard',HERE/'preflight_guard.py');child=load('preflight_revision_child',HERE/'preflight_child.py');runner=load('preflight_revision5',HERE/'preflight_runner.py')

def folder():return Path(tempfile.mkdtemp(dir=FIXTURES))
def boot_launch(argv=()):return {'mode':'parent','code':{key:g.descriptor(HERE/name) for key,name in [('guard','preflight_guard.py'),('child','preflight_child.py'),('runner','preflight_runner.py')]},'argv':list(argv)}
def bootstrap_command(launch,optimized=False):return [sys.executable,'-I','-S','-B',*(['-O'] if optimized else []),'-c',(HERE/'preflight_bootstrap.py').read_text(),json.dumps(launch,separators=(',',':'))]

class StaticLineageTests(unittest.TestCase):
 def functions(self,path):
  tree=ast.parse(path.read_bytes());return {n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,ast.FunctionDef)}
 def test_exact_final_emitter_invariants_and_full_facet_functions(self):
  base=R/'full-corpus-preflight/revision-4/preflight_child.py';a=self.functions(base);b=self.functions(HERE/'preflight_child.py')
  for name in a:
   if name not in {'file_identity','execute'}:self.assertEqual(a[name],b[name],name)
  def emitter(p):return next(ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(p.read_bytes())) if isinstance(n,ast.FunctionDef) and n.name=='final_emitter')
  self.assertEqual(emitter(base),emitter(HERE/'preflight_child.py'))
 def test_frozen_expected_counts_literal_is_exact(self):
  def expected(p):
   for n in ast.walk(ast.parse(p.read_bytes())):
    if isinstance(n,ast.Dict):
     for k,v in zip(n.keys,n.values):
      if isinstance(k,ast.Constant) and k.value=='expected_counts' and isinstance(v,ast.Dict):return ast.dump(v,include_attributes=False)
   raise AssertionError('Missing expected count literal')
  self.assertEqual(expected(R/'full-corpus-preflight/revision-4/preflight_runner.py'),expected(HERE/'preflight_runner.py'))
 def test_finite_helpers_AST_provenance(self):
  for row in json.loads((R/'full-corpus-preflight/revision-5/revision-1/inherited-definitions.json').read_text()):
   def selected(p):return next(ast.dump(n,include_attributes=False) for n in ast.parse(p.read_bytes()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==row['name'])
   source=Path(row['source'])
   old=Path('/Users/sergio/projects/metis/ME/PROJECTS/WEAKEST_BEAST_TAMER')
   if source.is_relative_to(old):source=PROJECT/source.relative_to(old)
   self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),row['source_sha256'])
   self.assertEqual(selected(source),selected(HERE/row['target']))
 def test_no_profiler_session_or_security_assert_dependency(self):
  for name in ['preflight_guard.py','preflight_bootstrap.py','preflight_runner.py']:
   tree=ast.parse((HERE/name).read_bytes());self.assertFalse(any(isinstance(n,ast.Assert) for n in ast.walk(tree)))
   for n in ast.walk(tree):
    if isinstance(n,ast.Import):self.assertFalse(any(a.name in {'session_diagnostic','phase_registry','phase_observer'} for a in n.names))
    if isinstance(n,ast.Attribute):self.assertNotIn(n.attr,{'setprofile','collect','disable'})

class AuthorityTests(unittest.TestCase):
 def test_exact_root_selected_integration_schema_and_historical_reports(self):
  path=R/'renderer-incremental-json-integration-independent/findings.json';raw=g.read_pinned(path,'c5c76b93a40ba055e61a09c35533e2d7131eac68430e27357ab009c71087a12f')[0];audit=g.parse(raw)
  self.assertEqual(runner.PINS[runner.RENDERER_AUDIT],hashlib.sha256(raw).hexdigest());self.assertEqual(audit['reviewed_renderer_sha256'],runner.PINS[runner.RENDERER]);self.assertEqual(audit['reviewed_module_sha256'],runner.PINS[runner.HELPER]);self.assertEqual(audit['reviewed_engine_sha256'],runner.PINS[runner.ENGINE]);self.assertEqual(audit['reviewed_modules'],{k:runner.FACET_HASHES[k]['module'] for k in runner.FACET_HASHES});self.assertFalse(audit['actual_enabled522_executed']);self.assertFalse(audit['execution_authorized'])
  original=g.parse(g.read_pinned(R/'renderer-incremental-json-independent/findings.json','b647a909a8a805a720defabe8319dbedcb580fbeb2d986edb6953fc40f18d382')[0]);self.assertNotIn('reviewed_module_sha256',original)
 def test_actual_pinned_engine_audit_default_pointer_and_wrong_pointer(self):
  p=PROJECT/runner.ENGINE_AUDIT;raw=g.read_pinned(p,runner.PINS[runner.ENGINE_AUDIT])[0];root=folder();target=root/runner.ENGINE_AUDIT;target.parent.mkdir(parents=True);target.write_bytes(raw)
  result=runner.engine_approval(root,runner.ENGINE_AUDIT,runner.PINS[runner.ENGINE_AUDIT]);self.assertEqual(result['code_pointer'],'/candidate/sha256');self.assertEqual(result['engine_sha256'],runner.PINS[runner.ENGINE])
  with self.assertRaises(ValueError):runner.engine_approval(root,runner.ENGINE_AUDIT,runner.PINS[runner.ENGINE_AUDIT],'/reviewed_engine_sha256')
  target.write_bytes(raw+b' ')
  with self.assertRaises(ValueError):runner.engine_approval(root,runner.ENGINE_AUDIT,runner.PINS[runner.ENGINE_AUDIT])
 def test_default_main_help_does_not_enter_gate_or_inventory(self):
  with mock.patch.object(runner,'gate',side_effect=AssertionError('gate')),mock.patch.object(runner,'inventory',side_effect=AssertionError('inventory')),contextlib.redirect_stdout(io.StringIO()):self.assertEqual(runner.main([]),0)
 def test_explicit_missing_root_flag_rejects_before_any_intake(self):
  with mock.patch.object(runner,'sha',side_effect=AssertionError('intake')),self.assertRaises(ValueError):runner.main(['--run-full-corpus'])
 def test_wrong_resource_job_fails_before_read(self):
  with mock.patch.object(runner,'verify_golden',side_effect=AssertionError('intake')),self.assertRaises(ValueError):runner.run_child({'memory_limit_bytes':1,'memory_mode':'software-rss','watchdog_interval_seconds':.05},folder(),3600)

class HeldInputTests(unittest.TestCase):
 def test_regular_correct_hash_and_identity_and_bad_hash(self):
  p=folder()/'x';p.write_bytes(b'{"x":false,"n":0,"v":null}');row=g.descriptor(p);self.assertEqual(g.read(row),p.read_bytes());self.assertEqual(g.read_json(p,unbound=True),{'x':False,'n':0,'v':None});self.assertEqual(child.file_identity(p)['sha256'],row['sha256'])
  with self.assertRaises(ValueError):g.descriptor(p,'0'*64)
 def test_symlink_directory_fifo_reject_before_open(self):
  root=folder();target=root/'regular';target.write_bytes(b'{}');link=root/'link';link.symlink_to(target);fifo=root/'fifo';os.mkfifo(fifo)
  for p in [link,root,fifo]:
   with self.subTest(path=p),mock.patch.object(g.os,'open',side_effect=AssertionError('special input opened')),self.assertRaises(ValueError):g.descriptor(p)
  self.assertTrue(stat.S_ISFIFO(fifo.lstat().st_mode))
 def test_open_flags_are_nonblocking_nofollow_and_replaced_type_rejects(self):
  p=folder()/'regular';p.write_bytes(b'{}');actual=g.os.open;calls=[]
  def opened(path,flags,*a,**kw):calls.append(flags);return actual(path,flags,*a,**kw)
  with mock.patch.object(g.os,'open',side_effect=opened):g.descriptor(p)
  self.assertTrue(calls[0]&os.O_NONBLOCK);self.assertTrue(calls[0]&os.O_NOFOLLOW)
  st=p.stat();bad=types.SimpleNamespace(st_mode=stat.S_IFIFO,st_nlink=1,st_dev=st.st_dev,st_ino=st.st_ino,st_size=st.st_size,st_mtime_ns=st.st_mtime_ns)
  with mock.patch.object(g.os,'fstat',return_value=bad),mock.patch.object(g.os,'read',side_effect=AssertionError('special FD read')),self.assertRaises(ValueError):g.descriptor(p)
 def test_same_bytes_inode_replacement_rejects_known_descriptor(self):
  root=folder();p=root/'x';p.write_bytes(b'{}');row=g.descriptor(p);p.rename(root/'retained-original');p.write_bytes(b'{}')
  with self.assertRaises(ValueError):g.read(row)
 def test_mutation_during_held_read_rejects(self):
  p=folder()/'x';p.write_bytes(b'old');real=g.os.read;once=[]
  def changed(fd,n):
   out=real(fd,n)
   if not once:once.append(True);p.write_bytes(b'newer')
   return out
  with mock.patch.object(g.os,'read',side_effect=changed),self.assertRaises(ValueError):g.descriptor(p)
 def test_copy_source_exact_and_wrong_expected_no_unknown_restore(self):
  root=folder();src=root/'src';dst=root/'dst';src.write_bytes('EXACT 🌙'.encode());fd=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  try:g.copy_source(src,fd,hashlib.sha256(src.read_bytes()).hexdigest())
  finally:os.close(fd)
  self.assertEqual(src.read_bytes(),dst.read_bytes())
  partial=root/'owned-partial';fd=os.open(partial,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  try:
   with self.assertRaises(ValueError):g.copy_source(src,fd,'0'*64)
  finally:os.close(fd)
  self.assertEqual(src.read_bytes(),dst.read_bytes())
  # Tiny source-copy component, not an actual corpus clone/inventory.
  dest=root/'private-copy';dest.mkdir();safe=runner.SafeRun(dest);safe.ownership={'directories':{'.':list(safe.identity)},'files':{}}
  try:
   identity=runner.copy_private(safe,'copied.txt',src,hashlib.sha256(src.read_bytes()).hexdigest());child.verify_identity(dest/'copied.txt',identity)
   (dest/'foreign.txt').write_bytes(b'FOREIGN')
   with self.assertRaises(FileExistsError):runner.copy_private(safe,'foreign.txt',src,hashlib.sha256(src.read_bytes()).hexdigest())
   self.assertEqual((dest/'foreign.txt').read_bytes(),b'FOREIGN')
   link=root/'hardlink';os.link(src,link)
   with mock.patch.object(g.os,'open',side_effect=AssertionError('hardlinked source opened')),self.assertRaises(ValueError):g.descriptor(src)
  finally:safe.close()

class BootstrapTests(unittest.TestCase):
 def process(self,command):
  process=g._spawn_owned(command);code,outputs,failure=g.monitor(process);self.assertTrue(process._diagnostic_lifecycle['child_reaped']);self.assertEqual(process._diagnostic_lifecycle['wait4_reaps'],1);return code,outputs,failure
 def test_checked_isolated_default_help(self):
  code,out,failure=self.process(bootstrap_command(boot_launch()));self.assertEqual(code,0);self.assertIsNone(failure);self.assertIn(b'--run-full-corpus',out['stdout'])
 def test_optimized_bootstrap_rejects_before_bad_module(self):
  launch=boot_launch();launch['code']['runner']['sha256']='0'*64;code,out,failure=self.process(bootstrap_command(launch,True));self.assertNotEqual(code,0);self.assertIn(b'Isolated unoptimized',out['stderr'])
 def test_stale_code_descriptor_rejects_before_exec(self):
  launch=boot_launch();launch['code']['runner']['sha256']='0'*64;code,out,failure=self.process(bootstrap_command(launch));self.assertNotEqual(code,0);self.assertNotIn(b'--run-full-corpus',out['stdout'])
 def test_inherited_pythonpath_site_loader_environment_not_used(self):
  root=folder();marker=root/'not-created';(root/'sitecustomize.py').write_text('from pathlib import Path\nPath('+repr(str(marker))+').write_text("BAD")\n')
  with mock.patch.dict(os.environ,{'PYTHONPATH':str(root),'PYTHONOPTIMIZE':'2','PYTHONSTARTUP':str(root/'sitecustomize.py'),'DYLD_INSERT_LIBRARIES':'TEST_ONLY'}):
   code,out,failure=self.process(bootstrap_command(boot_launch()))
  self.assertEqual(code,0);self.assertIsNone(failure);self.assertFalse(marker.exists());self.assertNotIn('PYTHONPATH',g.safe_environment());self.assertNotIn('DYLD_INSERT_LIBRARIES',g.safe_environment())

class OwnedSupervisionTests(unittest.TestCase):
 def test_normal_exactwait4_final_peak_and_group_gone(self):
  p=g._spawn_owned([sys.executable,'-I','-S','-B','-c','print("normal🌙")']);code,out,fail=g.monitor(p);self.assertEqual(code,0);self.assertIsNone(fail);self.assertEqual(out['stdout'],'normal🌙\n'.encode());self.assertEqual(p._diagnostic_lifecycle['wait4_reaps'],1);self.assertEqual(p._diagnostic_lifecycle['group_state'],'GROUP_GONE')
 def test_output_bound_kills_own_group(self):
  p=g._spawn_owned([sys.executable,'-I','-S','-B','-c','import sys,time;print("x"*1000,flush=True);time.sleep(2)'])
  with mock.patch.object(g,'MAX_OUTPUT',32):code,out,fail=g.monitor(p)
  self.assertEqual(fail,'FAIL_CHILD_OUTPUT_BOUND');self.assertTrue(p._diagnostic_lifecycle['child_reaped']);self.assertTrue(p._diagnostic_lifecycle['group_kill_attempted'])
 def test_exited_leader_descendant_timeout_is_not_success(self):
  script='import subprocess,sys;subprocess.Popen([sys.executable,"-I","-S","-B","-c","import time;time.sleep(3)"]);sys.exit(0)'
  p=g._spawn_owned([sys.executable,'-I','-S','-B','-c',script])
  with mock.patch.object(g.d,'TIMEOUT',.15):code,out,fail=g.monitor(p)
  self.assertEqual(fail,'FAIL_TIMEOUT');self.assertTrue(p._diagnostic_lifecycle['child_reaped']);self.assertTrue(p._diagnostic_lifecycle['group_kill_attempted']);self.assertEqual(p._diagnostic_lifecycle['wait4_reaps'],1)
 def test_genuine_wait4_accounting_over_cap_control(self):
  # TEST_ONLY accounting response control; no large allocation or resource run.
  p=g._spawn_owned([sys.executable,'-I','-S','-B','-c','print("tiny")']);real=os.wait4
  def accounted(pid,flags):
   got,status,usage=real(pid,flags)
   return (got,status,types.SimpleNamespace(ru_maxrss=g.CAP+1)) if got else (got,status,usage)
  with mock.patch.object(g.os,'wait4',side_effect=accounted):code,out,fail=g.monitor(p)
  self.assertEqual(fail,'FAIL_FINAL_RSS_CAP');self.assertEqual(p._diagnostic_lifecycle['wait4_reaps'],1);self.assertTrue(p._diagnostic_lifecycle['rss_cap_exceeded'])

class NamespaceTerminalTests(unittest.TestCase):
 def test_namespace_empty_directory_add_remove_and_unknown_file_reject(self):
  root=folder();(root/'keep').mkdir();(root/'source').write_bytes(b'exact');owner=[root.stat().st_dev,root.stat().st_ino];before=g.namespace_state(runner,root,owner)
  (root/'extra').mkdir();self.assertNotEqual(g.namespace_state(runner,root,owner,before),before);(root/'extra').rename(folder()/'retained-extra');(root/'keep').rename(folder()/'retained-keep');self.assertNotEqual(g.namespace_state(runner,root,owner,before),before)
  (root/'unknown').write_bytes(b'foreign')
  with self.assertRaises(ValueError):g.namespace_state(runner,root,owner,before)
 def terminals(self):
  root=folder();run=runner.SafeRun(root);self.addCleanup(run.close);term=g.TerminalSet(run);term.reserve();self.addCleanup(term.close);return root,run,term
 def test_normal_terminal_preserves_false_zero_null_and_full_report_link(self):
  root,run,term=self.terminals();result={'status':'FAIL_TEST_ONLY','actual_publish':False,'zero':0,'null':None};term.publish(result);self.assertTrue(result['terminal_finalized']);data=json.loads((root/'terminal.json').read_text());self.assertIs(data['actual_publish'],False);self.assertEqual(data['zero'],0);self.assertIsNone(data['null'])
  summary=g.terminal_summary({'status':'PASS_preflight_no_publication','planned_files':[{'body':'not copied'}],'planned_file_count':1},{'sha256':'exact','bytes':1});self.assertNotIn('planned_files',summary);self.assertEqual(summary['complete_report']['sha256'],'exact')
 def test_foreign_primary_replacement_retained_emergency_failure_durable(self):
  root,run,term=self.terminals();(root/'terminal.json').rename(root/'retained-original-terminal');(root/'terminal.json').write_bytes(b'FOREIGN');result={'status':'PASS_TEST_ONLY','actual_publish':False};term.publish(result)
  self.assertEqual((root/'terminal.json').read_bytes(),b'FOREIGN');self.assertEqual(result['terminal_route'],'emergency');self.assertTrue(result['status'].startswith('FAIL'));self.assertTrue(result['terminal_finalized']);self.assertTrue(json.loads((root/'terminal-emergency.json').read_text())['status'].startswith('FAIL'))
 def test_fsync_failure_never_finalizes_success(self):
  root,run,term=self.terminals();result={'status':'PASS_TEST_ONLY','actual_publish':False}
  with mock.patch.object(g.os,'fsync',side_effect=OSError('TEST_ONLY fsync')):term.publish(result)
  self.assertFalse(result['terminal_finalized']);self.assertTrue(result['terminal_durability_uncertain']);self.assertTrue(result['status'].startswith('FAIL'))
 def test_short_writes_and_shortwrite_failure(self):
  root,run,term=self.terminals();real=os.write
  def short(fd,data):return real(fd,data[:3])
  result={'status':'FAIL_TEST_ONLY','actual_publish':False}
  with mock.patch.object(g.os,'write',side_effect=short):term.publish(result)
  self.assertTrue(result['terminal_finalized'])
  root,run,term=self.terminals();result={'status':'PASS_TEST_ONLY','actual_publish':False}
  with mock.patch.object(g.os,'write',return_value=0):term.publish(result)
  self.assertFalse(result['terminal_finalized']);self.assertTrue(result['status'].startswith('FAIL'))
 def test_deep_optional_error_cannot_raise_or_certify_success(self):
  raw=b'{"x":'+b'['*2000+b'0'+b']'*2000+b'}';row=g.child_error_evidence({'stdout':raw})['stdout'];self.assertIn('parse_error',row);self.assertEqual(row['sha256'],hashlib.sha256(raw).hexdigest())

class ActualTinyMainTests(unittest.TestCase):
 def test_genuine_facet_disabled_oneCP_main(self):
  # Reuse only exact actual-main test class AST. No TEST_ONLY facet fixture,
  # enabled envelope, fake projection or accepted-module boolean is imported.
  from unittest import mock
  engine=load('reconcile_atlas',R/'supporting-routing-engine/candidate/reconcile_atlas.py','c03b2c08b3deed08a6412994df4be5c7b5065bb27681abf886324ada8eb72253')
  renderer=load('render_atlas',R/'renderer-incremental-json-candidate/candidate/render_atlas.py','f837d5a6dbf4c4caa8528e9ba47946ac6162c8333f7e49fb1317e4c7ea4c66f2')
  base=load('preflight5_tiny_baseline',R/'renderer-editorial-facets/revision-3/candidate/render_atlas.py','2dd58d1d87179c99b785cf903424872c4d14321122934e87d5c9c375902ae809')
  atlas=load('atlas',PROJECT/'scripts/atlas.py')
  source=R/'renderer-incremental-json-candidate/test_incremental_json.py';raw=source.read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),'c552af5b748ac168e4162edf3a474eea09c0a4461369eea66eba8619bce14e75')
  tree=ast.parse(raw);body=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='TinyActualMainFacetDisabledTests')
  import inspect
  env=dict(unittest=unittest,mock=mock,Path=Path,tempfile=tempfile,json=json,hashlib=hashlib,inspect=inspect,contextlib=contextlib,io=io,r=renderer,base=base,HERE=FIXTURES,FIXTURES=FIXTURES,engine=engine,atlas=atlas)
  exec(compile(ast.Module(body=[body],type_ignores=[]),str(source),'exec'),env)
  def retain_stage(path,ignore_errors=False,**kw):
   path=Path(path).absolute()
   if not path.is_relative_to(FIXTURES):raise AssertionError('Outside tiny owned fixture')
   try:path.lstat()
   except FileNotFoundError:
    if ignore_errors:return
    raise
   path.rename(folder()/('retained-stage-'+uuid.uuid4().hex))
  with mock.patch.object(shutil,'rmtree',side_effect=retain_stage):env['TinyActualMainFacetDisabledTests']().test_genuine_one_checkpoint_main_exact_bytes_and_input_immutability()

if __name__=='__main__':
 unittest.main(verbosity=2)

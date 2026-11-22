"""PUB-A001..004 exact bounded repro adaptations. No real root phase."""
import contextlib,hashlib,io,json,os,tempfile,types,unittest
from pathlib import Path
from unittest import mock
import guarded_io as g
import publication_runner as r
import publication_worker as w
RESULTS=[]
def pin(raw):return hashlib.sha256(raw).hexdigest()
class RepairTests(unittest.TestCase):
 def setup_case(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);(root/'atlas').mkdir();(root/'scripts').mkdir();source=root/'source.txt';source.write_bytes(b'IMMUTABLE');target=root/'scripts/target.py';target.write_bytes(b'ORIGINAL SCRIPT');output=root/'atlas/Indice.md';output.write_bytes(b'ORIGINAL INDEX')
  session=g.Session.prepare(root,root/'run',{'scripts/target.py':g.identity(target,single=True),'scripts/new.py':None},{str(source):g.identity(source)},'TEST_ONLY_PUB_REPAIR');self.addCleanup(session.close);return root,source,target,output,session
 def damage_backup(self,root,s,mode,name='scripts/target.py'):
  backup=Path(s.data['backups'][name]['resolved_path']);original=backup.read_bytes()
  if mode=='corrupt_contents':backup.write_bytes(b'FOREIGN BACKUP')
  elif mode=='missing':backup.rename(root/'held-backup')
  elif mode=='samebytes_new_inode':backup.rename(root/'held-backup');backup.write_bytes(original)
  elif mode=='added_hardlink':os.link(backup,root/'backup-alias')
  return backup
 def test_A001_four_damaged_backup_reopen_controls(self):
  for mode in ['corrupt_contents','missing','samebytes_new_inode','added_hardlink']:
   with self.subTest(mode=mode):
    root,source,target,output,s=self.setup_case();prepared=s.prepared_identity['sha256'];journal=s.journal.verify_prefix();s.close();self.damage_backup(root,s,mode)
    with self.assertRaises((OSError,ValueError)):g.Session.open(s.run,prepared,journal)
    self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT');self.assertEqual(source.read_bytes(),b'IMMUTABLE');RESULTS.append({'finding':'PUB-A001','case':mode,'result':'REJECTED_before_activation','target_original':True})
 def test_A001_all_originals_checked_at_phase_boundary(self):
  root,source,target,output,s=self.setup_case();self.damage_backup(root,s,'corrupt_contents','atlas/Indice.md')
  with self.assertRaises(ValueError):s.boundary()
  self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT');self.assertEqual(output.read_bytes(),b'ORIGINAL INDEX')
 def test_A001_relevant_backup_rechecked_after_valid_open(self):
  for mode in ['corrupt_contents','missing','samebytes_new_inode','added_hardlink']:
   with self.subTest(mode=mode):
    root,source,target,output,s=self.setup_case();self.damage_backup(root,s,mode)
    before=s.journal.path.read_bytes()
    with self.assertRaises((OSError,ValueError)):s.emit_bytes('scripts/target.py',b'NEW',pin(b'NEW'),'activation')
    self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT');self.assertEqual(s.journal.path.read_bytes(),before)
 def test_A001_final_boundary_detects_late_backup_damage(self):
  root,source,target,output,s=self.setup_case();s.emit_bytes('scripts/target.py',b'NEW',pin(b'NEW'),'activation');self.damage_backup(root,s,'corrupt_contents')
  with self.assertRaises(ValueError):s.evidence_digest()
  result=s.rollback();self.assertEqual(result['status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertTrue(result['failures']);self.assertEqual(target.read_bytes(),b'NEW')
 def mutate_journal(self,s,restore):
  path=s.journal.path;st=path.stat();raw=path.read_bytes();changed=raw.replace(b'"source_coverage_added":0',b'"source_coverage_added":1',1);self.assertNotEqual(raw,changed);self.assertEqual(len(raw),len(changed));path.write_bytes(changed)
  if restore:os.utime(path,ns=(st.st_atime_ns,st.st_mtime_ns))
  return changed
 def test_A002_same_inode_size_prefix_mutation_before_append_or_write(self):
  for restore in [False,True]:
   with self.subTest(restored_mtime=restore):
    root,source,target,output,s=self.setup_case();known=s.journal.hash.hexdigest();changed=self.mutate_journal(s,restore)
    with self.assertRaises(ValueError):s.journal.add('TEST_ONLY_forbidden_append')
    with self.assertRaises(ValueError):s.emit_bytes('scripts/target.py',b'NEW',pin(b'NEW'),'activation')
    with self.assertRaises(ValueError):s.evidence_digest()
    self.assertEqual(s.journal.path.read_bytes(),changed);self.assertEqual(s.journal.hash.hexdigest(),known);self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT');RESULTS.append({'finding':'PUB-A002','restored_mtime':restore,'result':'REJECTED_before_append_and_live_write','no_rebaseline':True})
 def test_A002_stream_hash_still_required_even_with_mocked_metadata(self):
  root,source,target,output,s=self.setup_case();expected=s.journal.fence;self.mutate_journal(s,True)
  with mock.patch.object(g,'journal_stamp',return_value=expected),self.assertRaises(ValueError):s.journal.verify_prefix()
 def test_A002_mutation_after_owner_intent_before_truncate_rejects(self):
  root,source,target,output,s=self.setup_case();add=s.journal.add
  def interfere(kind,**fields):
   row=add(kind,**fields)
   if kind=='write_intent':self.mutate_journal(s,True)
   return row
  with mock.patch.object(s.journal,'add',side_effect=interfere),self.assertRaises(ValueError):s.emit_bytes('scripts/target.py',b'NEW',pin(b'NEW'),'activation')
  self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT')
 def test_A002_good_journal_digest_chain_after_normal_and_partial_reopen(self):
  root,source,target,output,s=self.setup_case();new=b'NEW KNOWN PARTIAL CONTENT';write=g.write_all
  def fail(fd,raw):
   if raw==new:os.write(fd,raw[:5]);os.fsync(fd);raise OSError('TEST_ONLY partial')
   return write(fd,raw)
  with mock.patch.object(g,'write_all',side_effect=fail),self.assertRaises(OSError):s.emit_bytes('scripts/target.py',new,pin(new),'activation')
  digest=s.journal.verify_prefix();self.assertEqual(digest,pin(s.journal.path.read_bytes()));s.close();again=g.Session.open(s.run,s.prepared_identity['sha256'],digest);self.addCleanup(again.close);result=again.rollback();self.assertEqual(result['status'],'ROLLBACK_COMPLETE_BYTES');self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT');self.assertEqual(again.evidence_digest(),pin(again.journal.path.read_bytes()));RESULTS.append({'finding':'PUB-A002','case':'known_owned_partial_reopen','result':'PASS_exact_original_restore_and_truthful_digest'})
 def test_A003_pre_owner_intent_gap_retained_and_partial_after_reopen(self):
  root,source,target,output,s=self.setup_case();new=root/'scripts/new.py';add=s.journal.add
  def fail(kind,**fields):
   if kind=='write_intent':raise OSError('TEST_ONLY owner-intent failure')
   return add(kind,**fields)
  with mock.patch.object(s.journal,'add',side_effect=fail),self.assertRaises(OSError):s.emit_bytes('scripts/new.py',b'NEW',pin(b'NEW'),'activation')
  self.assertEqual(new.read_bytes(),b'');prepared=s.prepared_identity['sha256'];digest=s.journal.verify_prefix();s.close();again=g.Session.open(s.run,prepared,digest);self.addCleanup(again.close);result=again.rollback();self.assertEqual(result['status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertIn('scripts/new.py',[x['path'] for x in result['failures']]);self.assertEqual(new.read_bytes(),b'');self.assertEqual(result['quarantined'],[]);RESULTS.append({'finding':'PUB-A003','case':'O_EXCL_before_owner_intent','result':'PARTIAL_unknown_empty_inode_retained'})
 def test_A003_foreign_reserved_file_broken_symlink_or_directory_not_complete(self):
  for kind in ['file','broken_symlink','directory']:
   with self.subTest(kind=kind):
    root,source,target,output,s=self.setup_case();new=root/'scripts/new.py'
    if kind=='file':new.write_bytes(b'FOREIGN')
    elif kind=='directory':new.mkdir()
    else:new.symlink_to(root/'missing')
    result=s.rollback();self.assertEqual(result['status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertIn('scripts/new.py',[x['path'] for x in result['failures']]);self.assertTrue(new.exists() or new.is_symlink());self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT')
 def test_A003_new_generated_open_intent_remains_reserved_on_reopen(self):
  root,source,target,output,s=self.setup_case();name='atlas/personajes/new.md';new=root/name;s.set_plan([{'path':name,'sha256':pin(b'NEW'),'utf8_bytes':3}]);add=s.journal.add
  def fail(kind,**fields):
   if kind=='write_intent':raise OSError('TEST_ONLY generated owner-intent failure')
   return add(kind,**fields)
  with mock.patch.object(s.journal,'add',side_effect=fail),self.assertRaises(OSError):s.emit_bytes(name,b'NEW',pin(b'NEW'),'output')
  prepared=s.prepared_identity['sha256'];digest=s.journal.verify_prefix();s.close();again=g.Session.open(s.run,prepared,digest);self.addCleanup(again.close);self.assertIn(name,again.current);result=again.rollback();self.assertEqual(result['status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertIn(name,[x['path'] for x in result['failures']]);self.assertEqual(new.read_bytes(),b'')
 def test_A004_phase_allowlists_identical_partial_and_wrong_phase_fail(self):
  self.assertEqual(r.PHASE_SUCCESS_STATUSES,w.PHASE_SUCCESS_STATUSES)
  for mode,statuses in r.PHASE_SUCCESS_STATUSES.items():
   for status in statuses:self.assertTrue(r.phase_success(mode,{'status':status}));self.assertTrue(w.phase_success(mode,{'status':status}))
   for status in ['ROLLBACK_PARTIAL_UNCERTAIN_RETAINED','PASS','UNKNOWN','FAIL_CHILD_PARTIAL_STATE_RETAINED']:
    self.assertFalse(r.phase_success(mode,{'status':status}));self.assertFalse(w.phase_success(mode,{'status':status}))
  self.assertFalse(r.phase_success('publish',{'status':'ROLLBACK_COMPLETE_BYTES'}));self.assertFalse(r.phase_success('rollback',{'status':'ROLLBACK_COMPLETE_BYTES','failures':[{'path':'unknown'}]}))
 def test_A004_root_cli_nonzero_for_partial_and_wrong_phase(self):
  for status,code in [('ROLLBACK_PARTIAL_UNCERTAIN_RETAINED',1),('ROLLBACK_COMPLETE_BYTES',0),('PUBLISHED_PARTIAL_REQUIRES_ACTUAL_VERIFICATION',1)]:
   payload={'status':status,'failures':[{'path':'unknown'}] if status.startswith('ROLLBACK_PARTIAL') else []};out=io.StringIO()
   with mock.patch.object(r,'run',return_value=payload),contextlib.redirect_stdout(out):actual=r.main(['--mode','rollback','--root-authorized','--selection-path','TEST_ONLY','--selection-sha256','0'*64])
   self.assertEqual(actual,code);self.assertEqual(json.loads(out.getvalue())['status'],status)
  RESULTS.append({'finding':'PUB-A004','case':'root_cli_partial','exit_code':1,'actual_gate_or_phase_executed':False})
 def test_A004_worker_main_nonzero_partial_preserves_detailed_report(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);bundle=root/'bundle.json';bundle.write_bytes(b'{}')
  for status,expected in [('ROLLBACK_PARTIAL_UNCERTAIN_RETAINED',1),('ROLLBACK_COMPLETE_BYTES',0)]:
   job={'mode':'rollback','worker_sha256':pin(Path(w.__file__).read_bytes()),'resources':{'memory_mode':'software-rss','memory_limit_bytes':128*1024**2,'watchdog_interval_seconds':0.05},'package':str(root),'module_pins':{'guarded_io':'TEST_ONLY'},'bundle_path':str(bundle),'bundle_sha256':pin(bundle.read_bytes())};path=root/'job.json';path.write_bytes(g.encode(job));payload={'status':status,'failures':[{'path':'unknown'}] if expected else []};out=io.StringIO()
   with mock.patch.object(w.sys,'argv',[str(w.__file__),str(path),pin(path.read_bytes())]),mock.patch.object(w,'checked',return_value=g),mock.patch.object(w,'perform',return_value=payload),mock.patch.object(w.resource,'setrlimit'),mock.patch.object(w.threading,'Thread'),contextlib.redirect_stdout(out):code=w.main()
   data=json.loads(out.getvalue());self.assertEqual(code,expected);self.assertEqual(data['status'],status);self.assertEqual(data['phase_success'],expected==0);self.assertEqual(data['failures'],payload['failures'])
 def test_A004_nonzero_owned_child_terminal_preserves_partial_status(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);folder=root/'package';folder.mkdir();worker=folder/'publication_worker.py';worker.write_text('import json\nprint(json.dumps({"status":"ROLLBACK_PARTIAL_UNCERTAIN_RETAINED","failures":[{"path":"unknown"}]}))\nraise SystemExit(1)\n');launch=root/'launch';job={'worker_sha256':pin(worker.read_bytes()),'resources':{'memory_limit_bytes':128*1024**2,'timeout_seconds':2}}
  with mock.patch.object(r,'HERE',folder):result=r.spawn_owned(job,launch,{'guarded_io':g,'reuse':__import__('reuse')})
  terminal=json.loads((launch/'terminal.json').read_bytes());self.assertEqual(result['child_exit_code'],1);self.assertEqual(terminal['child_report_status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertEqual(terminal['status'],'FAIL_child_exit');self.assertTrue(terminal['child_reaped']);self.assertEqual(terminal['failures'],[{'path':'unknown'}]);self.assertFalse(r.phase_success('rollback',result))
 def test_A004_private_worker_retains_real_uncertain_rollback(self):
  root,source,target,output,s=self.setup_case();prepared=s.prepared_identity['sha256'];digest=s.journal.verify_prefix();s.close();unknown=root/'scripts/new.py';unknown.write_bytes(b'FOREIGN');bundle=root/'tiny-bundle.json';bundle.write_bytes(g.encode({'root':str(root),'frozen_inputs':{}}));job={'mode':'rollback','bundle_path':str(bundle),'bundle_sha256':pin(bundle.read_bytes()),'run':str(s.run),'code_identities':{},'run_parent':str(root),'run_parent_identity':[root.stat().st_dev,root.stat().st_ino],'prepared_sha256':prepared,'journal_sha256':digest}
  with mock.patch.object(w,'install_guard',return_value=contextlib.nullcontext):result=w.perform(job,{'guarded_io':g,'reuse':types.SimpleNamespace()})
  self.assertEqual(result['status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertTrue(result['failures']);self.assertEqual(result['journal_sha256'],pin((s.run/'writes.jsonl').read_bytes()));self.assertFalse(w.phase_success('rollback',result));self.assertEqual(unknown.read_bytes(),b'FOREIGN')
 def test_A003_durable_owner_known_new_partial_still_quarantines_safely(self):
  root,source,target,output,s=self.setup_case();new=b'KNOWN NEW PARTIAL';write=g.write_all
  def fail(fd,raw):
   if raw==new:os.write(fd,raw[:5]);os.fsync(fd);raise OSError('TEST_ONLY new owned partial')
   return write(fd,raw)
  with mock.patch.object(g,'write_all',side_effect=fail),self.assertRaises(OSError):s.emit_bytes('scripts/new.py',new,pin(new),'activation')
  prepared=s.prepared_identity['sha256'];digest=s.journal.verify_prefix();s.close();again=g.Session.open(s.run,prepared,digest);self.addCleanup(again.close);result=again.rollback();self.assertEqual(result['status'],'ROLLBACK_COMPLETE_BYTES');self.assertEqual(result['quarantined'],['scripts/new.py']);self.assertFalse((root/'scripts/new.py').exists());self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT');self.assertEqual(again.evidence_digest(),pin(again.journal.path.read_bytes()))

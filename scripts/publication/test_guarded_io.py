import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest import mock
import guarded_io as g
class IOTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);(self.root/'atlas').mkdir();(self.root/'scripts').mkdir();self.run=self.root/'run';self.source=self.root/'source.txt';self.source.write_bytes(b'immutable source');self.output=self.root/'atlas/Indice.md';self.output.write_bytes(b'old output');self.script=self.root/'scripts/target.py';self.script.write_bytes(b'old script');self.inputs={str(self.source):g.identity(self.source)}
 def prepare(self,extra=None):
  targets={'scripts/target.py':g.identity(self.script,single=True)};targets.update(extra or {});s=g.Session.prepare(self.root,self.run,targets,self.inputs,'TEST_ONLY_NONCE');self.addCleanup(lambda:s.close());return s
 def test_streamed_backup_activation_output_and_rollback(self):
  s=self.prepare({'scripts/new.py':None});before=self.source.read_bytes();s.boundary();script=b'new script';s.emit_bytes('scripts/target.py',script,hashlib.sha256(script).hexdigest(),'activation');s.emit_bytes('scripts/new.py',b'new',hashlib.sha256(b'new').hexdigest(),'activation')
  raw='Exact 🌙 output'.encode();new=b'new owned output';s.set_plan([{'path':'atlas/Indice.md','sha256':hashlib.sha256(raw).hexdigest(),'utf8_bytes':len(raw)},{'path':'atlas/personajes/new.md','sha256':hashlib.sha256(new).hexdigest(),'utf8_bytes':len(new)}]);s.emit_bytes('atlas/Indice.md',raw,hashlib.sha256(raw).hexdigest(),'output');s.emit_bytes('atlas/personajes/new.md',new,hashlib.sha256(new).hexdigest(),'output')
  self.assertEqual(self.output.read_bytes(),raw);self.assertEqual(self.source.read_bytes(),before);result=s.rollback();self.assertEqual(result['status'],'ROLLBACK_COMPLETE_BYTES');self.assertEqual(self.output.read_bytes(),b'old output');self.assertEqual(self.script.read_bytes(),b'old script');self.assertFalse((self.root/'scripts/new.py').exists());self.assertTrue((self.root/'atlas/personajes').is_dir());self.assertTrue(list((self.run/'quarantine').iterdir()))
 def test_stale_source_baseline_absence_and_backup_failure_no_live_mutation(self):
  original=self.output.read_bytes();self.source.write_bytes(b'changed')
  with self.assertRaises(ValueError):self.prepare()
  self.assertEqual(self.output.read_bytes(),original);self.assertFalse(self.run.exists())
 def test_absent_activation_path_appears_rejects(self):
  s=self.prepare({'scripts/new.py':None});foreign=self.root/'scripts/new.py';foreign.write_bytes(b'foreign')
  with self.assertRaises(ValueError):s.emit_bytes('scripts/new.py',b'new','x', 'activation')
  self.assertEqual(foreign.read_bytes(),b'foreign')
 def test_foreign_baseline_inode_samebytes_and_hardlink_reject(self):
  s=self.prepare();saved=self.script.with_name('held.py');self.script.rename(saved);self.script.write_bytes(b'old script')
  with self.assertRaises(ValueError):s.emit_bytes('scripts/target.py',b'new',hashlib.sha256(b'new').hexdigest(),'activation')
  self.assertEqual(self.script.read_bytes(),b'old script')
 def test_hardlink_baseline_and_symlink_before_backup_reject(self):
  os.link(self.output,self.root/'alias')
  with self.assertRaises(ValueError):self.prepare()
  self.assertFalse(self.run.exists())
 def test_traversal_casefold_protected_and_symlink_plan_reject(self):
  s=self.prepare()
  for name in ['atlas/../source.txt','atlas/./Indice.md','atlas//bad.md','atlas/extractions/evil.json','atlas/manifest.json','atlas/indice.md']:
   with self.subTest(name=name),self.assertRaises(ValueError):s.set_plan([{'path':name,'sha256':'x','utf8_bytes':1}])
  (self.root/'atlas/link').symlink_to(self.root/'scripts',target_is_directory=True)
  with self.assertRaises(ValueError):s.set_plan([{'path':'atlas/link/new.md','sha256':'x','utf8_bytes':1}])
 def test_parent_directory_foreign_replacement_rejects_before_write(self):
  s=self.prepare();old=self.root/'scripts';old.rename(self.root/'held-scripts');old.mkdir();(old/'target.py').write_bytes(b'old script')
  with self.assertRaises(ValueError):s.emit_bytes('scripts/target.py',b'new',hashlib.sha256(b'new').hexdigest(),'activation')
  self.assertEqual((old/'target.py').read_bytes(),b'old script')
 def test_interrupted_own_partial_chunk_recovers_original_bytes(self):
  s=self.prepare();raw=b'new contents much longer';pin=hashlib.sha256(raw).hexdigest();original=g.write_all
  def interrupted(fd,data):
   if data==raw:os.write(fd,data[:5]);os.fsync(fd);raise OSError('TEST_ONLY interrupted write')
   return original(fd,data)
  with mock.patch.object(g,'write_all',side_effect=interrupted),self.assertRaises(OSError):s.emit_bytes('scripts/target.py',raw,pin,'activation')
  self.assertEqual(self.script.read_bytes(),raw[:5]);result=s.rollback();self.assertEqual(result['status'],'ROLLBACK_COMPLETE_BYTES');self.assertEqual(self.script.read_bytes(),b'old script')
 def test_foreign_replacement_after_write_preserved_and_recovery_rejects(self):
  s=self.prepare();raw=b'new';original=g.write_all
  def replaced(fd,data):
   result=original(fd,data)
   if data==raw:
    self.script.rename(self.root/'held-script');self.script.write_bytes(b'FOREIGN')
   return result
  with mock.patch.object(g,'write_all',side_effect=replaced),self.assertRaises(ValueError):s.emit_bytes('scripts/target.py',raw,hashlib.sha256(raw).hexdigest(),'activation')
  with self.assertRaises(ValueError):s.rollback()
  self.assertEqual(self.script.read_bytes(),b'FOREIGN')
 def test_journal_failure_before_truncate_keeps_original(self):
  s=self.prepare();original=s.journal.add
  def fail(kind,**fields):
   if kind=='write_intent':raise OSError('TEST_ONLY journal failure')
   return original(kind,**fields)
  with mock.patch.object(s.journal,'add',side_effect=fail),self.assertRaises(OSError):s.emit_bytes('scripts/target.py',b'new',hashlib.sha256(b'new').hexdigest(),'activation')
  self.assertEqual(self.script.read_bytes(),b'old script')
 def test_backup_failure_prevents_activation(self):
  with mock.patch.object(g,'stream_backup',side_effect=OSError('TEST_ONLY backup failure')),self.assertRaises(OSError):self.prepare()
  self.assertEqual(self.script.read_bytes(),b'old script');self.assertEqual(self.output.read_bytes(),b'old output')
 def test_reopen_from_explicit_journal_pin_and_restore(self):
  s=self.prepare();s.emit_bytes('scripts/target.py',b'new',hashlib.sha256(b'new').hexdigest(),'activation');jp=s.journal.hash.hexdigest();sp=g.identity(self.run/'prepared.json')['sha256'];s.close();self._cleanups.pop();again=g.Session.open(self.run,sp,jp);self.addCleanup(again.close);self.assertEqual(again.rollback()['status'],'ROLLBACK_COMPLETE_BYTES');self.assertEqual(self.script.read_bytes(),b'old script')
 def test_output_fsync_failure_recovery_original_and_unchanged_source(self):
  s=self.prepare();original=g.os.fsync;hit=[]
  def fail(fd):
   if not hit and os.fstat(fd).st_ino==self.script.stat().st_ino:hit.append(True);raise OSError('TEST_ONLY target fsync failure')
   return original(fd)
  with mock.patch.object(g.os,'fsync',side_effect=fail),self.assertRaises(OSError):s.emit_bytes('scripts/target.py',b'new',hashlib.sha256(b'new').hexdigest(),'activation')
  self.assertEqual(self.script.read_bytes(),b'');self.assertEqual(s.rollback()['status'],'ROLLBACK_COMPLETE_BYTES');self.assertEqual(self.script.read_bytes(),b'old script');g.source_check(self.inputs)
 def test_close_error_does_not_claim_write_verified_and_recover(self):
  s=self.prepare();original=g.os.close;hit=[];owner=self.script.stat().st_ino
  def fail(fd):
   st=os.fstat(fd);original(fd)
   if st.st_ino==owner and not hit:hit.append(True);raise OSError('TEST_ONLY close failure after genuine close')
  with mock.patch.object(g.os,'close',side_effect=fail),self.assertRaises(OSError):s.emit_bytes('scripts/target.py',b'new',hashlib.sha256(b'new').hexdigest(),'activation')
  self.assertEqual(s.current['scripts/target.py']['sha256'],hashlib.sha256(b'old script').hexdigest());self.assertEqual(s.rollback()['status'],'ROLLBACK_COMPLETE_BYTES')
 def test_backup_changed_after_prepare_blocks_rollback_without_foreign_overwrite(self):
  s=self.prepare();s.emit_bytes('scripts/target.py',b'new',hashlib.sha256(b'new').hexdigest(),'activation');backup=Path(s.data['backups']['scripts/target.py']['resolved_path']);backup.write_bytes(b'foreign backup');result=s.rollback();self.assertEqual(result['status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertEqual(self.script.read_bytes(),b'new');self.assertEqual(backup.read_bytes(),b'foreign backup')
 def test_journal_foreign_inode_same_content_fails_closed(self):
  s=self.prepare();journal=self.run/'writes.jsonl';raw=journal.read_bytes();journal.rename(self.run/'held-journal');journal.write_bytes(raw)
  with self.assertRaises(ValueError):s.emit_bytes('scripts/target.py',b'new',hashlib.sha256(b'new').hexdigest(),'activation')
  self.assertEqual(self.script.read_bytes(),b'old script')
 def test_partial_foreign_bytes_same_inode_not_adopted(self):
  s=self.prepare();raw=b'new contents';real=g.write_all
  def fail(fd,data):
   if data==raw:os.write(fd,b'FOREIGN');raise OSError('TEST_ONLY interruption with unproven bytes')
   return real(fd,data)
  with mock.patch.object(g,'write_all',side_effect=fail),self.assertRaises(OSError):s.emit_bytes('scripts/target.py',raw,hashlib.sha256(raw).hexdigest(),'activation')
  with self.assertRaises(ValueError):s.rollback()
  self.assertEqual(self.script.read_bytes(),b'FOREIGN')
 def test_casefold_late_output_and_input_changes_block_before_emit(self):
  s=self.prepare();late=self.root/'atlas/EXTRA.MD';late.write_bytes(b'foreign')
  with self.assertRaises(ValueError):s.set_plan([{'path':'atlas/Indice.md','sha256':'a'*64,'utf8_bytes':1}])
  self.assertEqual(self.output.read_bytes(),b'old output')
 def test_invalid_intended_stream_recovers_owned_partial_without_false_success(self):
  s=self.prepare()
  with self.assertRaises(ValueError):s.emit_bytes('scripts/target.py',b'new','a'*64,'activation')
  self.assertIsNotNone(s.active);self.assertEqual(s.rollback()['status'],'ROLLBACK_COMPLETE_BYTES');self.assertEqual(self.script.read_bytes(),b'old script')
 def test_large_exact_unicode_empty_stream_and_bounded_journal(self):
  s=self.prepare({'scripts/empty.py':None});raw=('🌙á\x00漢字'*30000).encode();self.assertGreater(len(raw),g.CHUNK)
  s.emit('scripts/target.py',[raw],hashlib.sha256(raw).hexdigest(),len(raw),'activation');self.assertEqual(self.script.read_bytes(),raw)
  s.emit_bytes('scripts/empty.py',b'',hashlib.sha256(b'').hexdigest(),'activation');self.assertEqual((self.root/'scripts/empty.py').read_bytes(),b'')
  with (self.run/'writes.jsonl').open('rb') as f:self.assertTrue(all(len(line)<=1048576 for line in f))
  self.assertEqual(s.rollback()['status'],'ROLLBACK_COMPLETE_BYTES')
 def test_input_output_collision_and_whole_plan_validation_before_emit(self):
  source=self.root/'atlas/immutable.json';source.write_bytes(b'{"source":true}');self.inputs[str(source)]=g.identity(source);s=self.prepare();before=self.output.read_bytes()
  for rows in [[{'path':'atlas/immutable.json','sha256':hashlib.sha256(b'new').hexdigest(),'utf8_bytes':3}], [{'path':'atlas/Indice.md','sha256':'x','utf8_bytes':True}]]:
   with self.assertRaises(ValueError):s.set_plan(rows)
  self.assertEqual(self.output.read_bytes(),before);self.assertEqual(source.read_bytes(),b'{"source":true}');self.assertFalse((self.run/'actual-plan.json').exists())
 def test_backup_fsync_failure_retains_shells_and_closes_owned_handles(self):
  original=g.os.fsync;calls=[];closed=[];realclose=g.OwnedDir.close
  def fail(fd):
   calls.append(fd);raise OSError('TEST_ONLY backup durable-flush failure')
  def close(handle):closed.append(str(handle.path));return realclose(handle)
  with mock.patch.object(g.os,'fsync',side_effect=fail),mock.patch.object(g.OwnedDir,'close',close),self.assertRaises(OSError):self.prepare()
  self.assertEqual(self.script.read_bytes(),b'old script');self.assertEqual(self.output.read_bytes(),b'old output');self.assertTrue(self.run.is_dir());self.assertGreaterEqual(len(closed),3);self.assertFalse((self.run/'prepared.json').exists())
 def test_late_quarantine_destination_foreign_preserved(self):
  s=self.prepare({'scripts/new.py':None});raw=b'new';s.emit_bytes('scripts/new.py',raw,hashlib.sha256(raw).hexdigest(),'activation');real=s.journal.add;foreign=[]
  def interfere(kind,**fields):
   result=real(kind,**fields)
   if kind=='quarantine_intent':p=Path(fields['destination']);p.write_bytes(b'FOREIGN QUARANTINE');foreign.append(p)
   return result
  with mock.patch.object(s.journal,'add',side_effect=interfere):result=s.rollback()
  self.assertEqual(result['status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertEqual((self.root/'scripts/new.py').read_bytes(),raw);self.assertEqual(foreign[0].read_bytes(),b'FOREIGN QUARANTINE')
 def test_late_quarantine_source_foreign_preserved(self):
  s=self.prepare({'scripts/new.py':None});raw=b'new';s.emit_bytes('scripts/new.py',raw,hashlib.sha256(raw).hexdigest(),'activation');real=s.journal.add;path=self.root/'scripts/new.py'
  def interfere(kind,**fields):
   result=real(kind,**fields)
   if kind=='quarantine_intent':path.rename(self.root/'saved-own-new');path.write_bytes(b'FOREIGN SOURCE')
   return result
  with mock.patch.object(s.journal,'add',side_effect=interfere):result=s.rollback()
  self.assertEqual(result['status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertEqual(path.read_bytes(),b'FOREIGN SOURCE')

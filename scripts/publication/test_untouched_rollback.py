"""Exact PUB-R1-001 repros and final expected-target controls; tiny only."""
import hashlib,os,tempfile,unittest
from pathlib import Path
from unittest import mock
import guarded_io as g
import publication_runner as r
import publication_worker as w
RESULTS=[]
def pin(raw):return hashlib.sha256(raw).hexdigest()
class UntouchedRollbackTests(unittest.TestCase):
 def case(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);(root/'atlas').mkdir();(root/'scripts').mkdir();source=root/'source';source.write_bytes(b'IMMUTABLE');target=root/'scripts/target.py';target.write_bytes(b'ORIGINAL SCRIPT');output=root/'atlas/Indice.md';output.write_bytes(b'ORIGINAL INDEX');session=g.Session.prepare(root,root/'run',{'scripts/target.py':g.identity(target,single=True),'scripts/new.py':None},{str(source):g.identity(source)},'TEST_ONLY_PUB_R1_001');self.addCleanup(session.close);return root,source,target,output,session
 def uncertain(self,result,target_name='scripts/target.py'):
  self.assertEqual(result['status'],'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED');self.assertIn(target_name,[f['path'] for f in result['failures']]);self.assertFalse(r.phase_success('rollback',result));self.assertFalse(w.phase_success('rollback',result))
 def test_three_exact_audit_variants_retain_without_restoration(self):
  for mode in ['same_inode_modified','foreign_new_inode','missing']:
   with self.subTest(mode=mode):
    root,source,target,output,s=self.case()
    if mode=='same_inode_modified':target.write_bytes(b'FOREIGN CHANGED BYTES')
    elif mode=='foreign_new_inode':target.rename(root/'held-original');target.write_bytes(b'FOREIGN')
    else:target.rename(root/'held-original')
    existing=target.read_bytes() if target.exists() else None;result=s.rollback();self.uncertain(result);self.assertEqual(result['restored'],[]);self.assertEqual(target.read_bytes() if target.exists() else None,existing);self.assertEqual(source.read_bytes(),b'IMMUTABLE');self.assertEqual(output.read_bytes(),b'ORIGINAL INDEX');RESULTS.append({'case':mode,'status':'PASS_uncertain_nonzero','foreign_or_missing_preserved':True,'automatic_restoration':False})
 def test_same_bytes_new_inode_still_uncertain(self):
  root,source,target,output,s=self.case();target.rename(root/'held-original');target.write_bytes(b'ORIGINAL SCRIPT');result=s.rollback();self.uncertain(result);self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT');self.assertEqual(result['restored'],[])
 def test_symlink_broken_symlink_and_added_hardlink_retained(self):
  for mode in ['symlink','broken_symlink','hardlink']:
   with self.subTest(mode=mode):
    root,source,target,output,s=self.case()
    if mode=='hardlink':os.link(target,root/'foreign-link')
    else:
     target.rename(root/'held-original');target.symlink_to(root/('source' if mode=='symlink' else 'missing'))
    before=os.readlink(target) if target.is_symlink() else target.read_bytes();result=s.rollback();self.uncertain(result);self.assertEqual(os.readlink(target) if target.is_symlink() else target.read_bytes(),before);self.assertEqual(source.read_bytes(),b'IMMUTABLE');self.assertEqual(result['restored'],[])
 def test_legitimate_untouched_originals_complete_without_mutation(self):
  root,source,target,output,s=self.case();before=g.identity(target);result=s.rollback();self.assertEqual(result['status'],'ROLLBACK_COMPLETE_BYTES');self.assertEqual(result['restored'],[]);self.assertEqual(g.identity(target),before);self.assertTrue(r.phase_success('rollback',result));self.assertEqual(s.evidence_digest(),pin(s.journal.path.read_bytes()))
 def test_known_owned_restored_identity_not_mistaken_for_frozen_mtime(self):
  root,source,target,output,s=self.case();original=s.current['scripts/target.py'];s.emit_bytes('scripts/target.py',b'OWN NEW BYTES',pin(b'OWN NEW BYTES'),'activation');result=s.rollback();self.assertEqual(result['status'],'ROLLBACK_COMPLETE_BYTES');self.assertIn('scripts/target.py',result['restored']);known=s.current['scripts/target.py'];self.assertEqual(known['sha256'],original['sha256']);self.assertEqual(known['inode'],original['inode']);g.verify(target,known);self.assertEqual(target.read_bytes(),b'ORIGINAL SCRIPT');self.assertTrue(w.phase_success('rollback',result))
 def test_final_recheck_catches_untouched_change_after_earlier_verification(self):
  root,source,target,output,s=self.case();raw=b'OWN NEW INDEX';s.set_plan([{'path':'atlas/Indice.md','sha256':pin(raw),'utf8_bytes':len(raw)}]);s.emit_bytes('atlas/Indice.md',raw,pin(raw),'output');emit=s.emit;fired=[]
  def interfere(name,chunks,digest,size,role):
   result=emit(name,chunks,digest,size,role)
   if role=='rollback' and name=='atlas/Indice.md':target.write_bytes(b'LATE FOREIGN');fired.append(True)
   return result
  with mock.patch.object(s,'emit',side_effect=interfere):result=s.rollback()
  self.assertTrue(fired);self.uncertain(result);self.assertEqual(target.read_bytes(),b'LATE FOREIGN');self.assertEqual(output.read_bytes(),b'ORIGINAL INDEX')
 def test_final_recheck_catches_changed_known_restored_target(self):
  root,source,target,output,s=self.case();s.emit_bytes('scripts/target.py',b'OWN NEW',pin(b'OWN NEW'),'activation');emit=s.emit
  def interfere(name,chunks,digest,size,role):
   result=emit(name,chunks,digest,size,role)
   if role=='rollback' and name=='scripts/target.py':target.write_bytes(b'LATE FOREIGN AFTER RESTORE')
   return result
  with mock.patch.object(s,'emit',side_effect=interfere):result=s.rollback()
  self.uncertain(result);self.assertEqual(target.read_bytes(),b'LATE FOREIGN AFTER RESTORE')
 def test_final_recheck_runs_after_backup_boundary(self):
  root,source,target,output,s=self.case();verify=s.verify_backups;calls=[]
  def interfere():
   verify();calls.append(True)
   if len(calls)==2:target.rename(root/'late-held-original')
  with mock.patch.object(s,'verify_backups',side_effect=interfere):result=s.rollback()
  self.uncertain(result);self.assertFalse(target.exists());self.assertEqual((root/'late-held-original').read_bytes(),b'ORIGINAL SCRIPT')

"""APV004 successful-link attacks; owned tiny fixtures, never real publication."""
import hashlib,json,os,stat,tempfile,unittest
from pathlib import Path
from unittest import mock
import verify_publication as v
PROMOTION_RESULTS=[]

class ReportPromotionTests(unittest.TestCase):
 def setUp(self):
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name);self.atlas=self.root/'atlas';self.atlas.mkdir();self.target=self.root/'report.json';self.report={'status':'TEST_ONLY_PARTIAL','atlas_final':False,'details':[False,0,None,'🌙']};self.expected=(json.dumps(self.report,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode();self.real_link=os.link
 def emit(self):return v._write_report(self.report,self.target,v.Pins(),self.atlas)
 def test_normal_retained_fd_exact_bytes_closed_and_single_output(self):
  held=[];real_dup=os.dup
  def duplicate(fd):
   new=real_dup(fd);held.append(new);return new
  def link(src,dest,**kw):
   self.assertEqual(len(held),1);self.assertTrue(stat.S_ISREG(os.fstat(held[0]).st_mode));self.assertEqual(os.pread(held[0],len(self.expected)+1,0),self.expected);return self.real_link(src,dest,**kw)
  before=set(self.root.iterdir())
  with mock.patch.object(v.os,'dup',side_effect=duplicate),mock.patch.object(v.os,'link',side_effect=link):self.assertIs(self.emit(),self.report)
  self.assertEqual(self.target.read_bytes(),self.expected);self.assertFalse(self.target.is_symlink());self.assertEqual(self.target.stat().st_nlink,1);self.assertEqual(set(self.root.iterdir()),before|{self.target})
  with self.assertRaises(OSError):os.fstat(held[0])
 def test_three_successful_link_source_attacks_reject_preserve_foreign(self):
  for mode in ['foreign_regular','same_inode_contents','foreign_symlink']:
   with self.subTest(mode=mode):
    self.target=self.root/('report-'+mode+'.json');paths={};calls=[];foreign=b'FOREIGN REPORT CONTENT '+mode.encode();unrelated=self.root/('unrelated-'+mode);unrelated.write_bytes(b'UNRELATED ORIGINAL')
    def attack(src,dest,**kw):
     src=Path(src);paths['source']=src
     if mode=='same_inode_contents':src.write_bytes(foreign)
     else:
      held=src.with_name(src.name+'.owned-held');src.rename(held);paths['held']=held
      if mode=='foreign_regular':src.write_bytes(foreign)
      else:src.symlink_to(unrelated)
     result=self.real_link(src,dest,**kw);calls.append('genuine_link_succeeded');return result
    with mock.patch.object(v.os,'link',side_effect=attack),self.assertRaises(ValueError):self.emit()
    self.assertEqual(calls,['genuine_link_succeeded']);self.assertTrue(self.target.exists());self.assertEqual(unrelated.read_bytes(),b'UNRELATED ORIGINAL')
    if mode=='foreign_symlink':self.assertTrue(paths['source'].is_symlink());self.assertTrue(self.target.is_symlink());self.assertEqual(os.readlink(paths['source']),str(unrelated));self.assertEqual(os.readlink(self.target),str(unrelated))
    else:self.assertFalse(self.target.is_symlink());self.assertEqual(self.target.read_bytes(),foreign);self.assertEqual(paths['source'].read_bytes(),foreign)
    if 'held' in paths:self.assertEqual(paths['held'].read_bytes(),self.expected)
    PROMOTION_RESULTS.append({'mode':mode,'genuine_os_link_succeeded':True,'result':'REJECTED_NO_SUCCESS_RETURN','foreign_source_and_destination_preserved':True,'unrelated_target_unchanged':True,'expected_digest':hashlib.sha256(self.expected).hexdigest(),'actual_verify_or_corpus_execution':False})
 def test_same_inode_same_length_restored_mtime_still_rejects_original_digest(self):
  paths={};calls=[]
  def attack(src,dest,**kw):
   src=Path(src);info=src.stat();paths['source']=src;wrong=b'X'*len(self.expected);src.write_bytes(wrong);os.utime(src,ns=(info.st_atime_ns,info.st_mtime_ns));result=self.real_link(src,dest,**kw);calls.append(True);return result
  with mock.patch.object(v.os,'link',side_effect=attack),self.assertRaisesRegex(ValueError,'original encoded bytes'):self.emit()
  self.assertEqual(calls,[True]);self.assertEqual(self.target.read_bytes(),b'X'*len(self.expected));self.assertEqual(paths['source'].read_bytes(),b'X'*len(self.expected))
 def test_closed_stream_source_replacement_rejects_before_link(self):
  for mode in ['foreign_regular','same_inode_contents','foreign_symlink']:
   with self.subTest(mode=mode):
    self.target=self.root/('precheck-'+mode+'.json');real_temp=v.tempfile.NamedTemporaryFile;paths={};foreign=b'FOREIGN PRELINK';unrelated=self.root/('precheck-unrelated-'+mode);unrelated.write_bytes(b'UNRELATED')
    class ReplacedOnClose:
     def __init__(inner,*a,**kw):inner.stream=real_temp(*a,**kw)
     def __enter__(inner):return inner.stream.__enter__()
     def __exit__(inner,*a):
      inner.stream.__exit__(*a);src=Path(inner.stream.name);paths['source']=src
      if mode=='same_inode_contents':src.write_bytes(foreign)
      else:
       src.rename(src.with_name(src.name+'.owned-held'))
       if mode=='foreign_regular':src.write_bytes(foreign)
       else:src.symlink_to(unrelated)
    with mock.patch.object(v.tempfile,'NamedTemporaryFile',ReplacedOnClose),mock.patch.object(v.os,'link',side_effect=AssertionError('must reject before promotion')),self.assertRaises(ValueError):self.emit()
    self.assertFalse(self.target.exists());self.assertEqual(unrelated.read_bytes(),b'UNRELATED')
    if mode=='foreign_symlink':self.assertTrue(paths['source'].is_symlink())
    else:self.assertEqual(paths['source'].read_bytes(),foreign)
 def test_successful_link_then_destination_replacement_rejects_without_cleanup_foreign(self):
  paths={};foreign=b'FOREIGN DESTINATION REPLACEMENT'
  def attack(src,dest,**kw):
   result=self.real_link(src,dest,**kw);Path(dest).rename(Path(dest).with_name('held-owned-report'));Path(dest).write_bytes(foreign);paths['source']=Path(src);return result
  with mock.patch.object(v.os,'link',side_effect=attack),self.assertRaises(ValueError):self.emit()
  self.assertEqual(self.target.read_bytes(),foreign);self.assertFalse(paths['source'].exists());self.assertEqual((self.root/'held-owned-report').read_bytes(),self.expected)
 def test_destination_mutation_during_owned_temp_cleanup_rejects_at_final_guard(self):
  original_unlink=Path.unlink;paths={};foreign=b'FOREIGN DURING CLEANUP'
  def link(src,dest,**kw):paths['source']=Path(src);return self.real_link(src,dest,**kw)
  def unlink(path,*a,**kw):
   result=original_unlink(path,*a,**kw)
   if path==paths.get('source'):self.target.write_bytes(foreign)
   return result
  with mock.patch.object(v.os,'link',side_effect=link),mock.patch.object(Path,'unlink',unlink),self.assertRaises(ValueError):self.emit()
  self.assertEqual(self.target.read_bytes(),foreign);self.assertFalse(paths['source'].exists())
 def test_foreign_destination_EEXIST_and_symlink_survive(self):
  for mode in ['regular','symlink']:
   with self.subTest(mode=mode):
    self.target=self.root/('collision-'+mode);original=self.root/('foreign-'+mode);original.write_bytes(b'FOREIGN COLLISION');before=set(self.root.iterdir())
    def race(src,dest,**kw):
     if mode=='regular':Path(dest).write_bytes(b'FOREIGN COLLISION')
     else:Path(dest).symlink_to(original)
     return self.real_link(src,dest,**kw)
    with mock.patch.object(v.os,'link',side_effect=race),self.assertRaises(FileExistsError):self.emit()
    self.assertEqual(self.target.read_bytes(),b'FOREIGN COLLISION');self.assertEqual(original.read_bytes(),b'FOREIGN COLLISION');self.assertEqual(set(self.root.iterdir()),before|{self.target})
 def test_partial_write_error_removes_positively_owned_prefix(self):
  real_temp=v.tempfile.NamedTemporaryFile;before=set(self.root.iterdir())
  class WriteFailure:
   def __init__(inner,*a,**kw):inner.stream=real_temp(*a,**kw)
   def __enter__(inner):
    stream=inner.stream.__enter__();write=stream.write
    def fail(raw):write(raw[:7]);raise OSError('TEST_ONLY write failure')
    stream.write=fail;return stream
   def __exit__(inner,*a):return inner.stream.__exit__(*a)
  with mock.patch.object(v.tempfile,'NamedTemporaryFile',WriteFailure),self.assertRaises(OSError):self.emit()
  self.assertFalse(self.target.exists());self.assertEqual(set(self.root.iterdir()),before)
 def test_dup_failure_before_write_cleans_owned_empty_temp(self):
  before=set(self.root.iterdir())
  with mock.patch.object(v.os,'dup',side_effect=OSError('TEST_ONLY dup failed')),self.assertRaises(OSError):self.emit()
  self.assertFalse(self.target.exists());self.assertEqual(set(self.root.iterdir()),before)
 def test_short_write_return_rejects_and_cleans_owned_prefix(self):
  real_temp=v.tempfile.NamedTemporaryFile;before=set(self.root.iterdir())
  class ShortWrite:
   def __init__(inner,*a,**kw):inner.stream=real_temp(*a,**kw)
   def __enter__(inner):
    stream=inner.stream.__enter__();write=stream.write;stream.write=lambda raw:write(raw[:7]);return stream
   def __exit__(inner,*a):return inner.stream.__exit__(*a)
  with mock.patch.object(v.tempfile,'NamedTemporaryFile',ShortWrite),self.assertRaisesRegex(ValueError,'Incomplete encoded report write'):self.emit()
  self.assertFalse(self.target.exists());self.assertEqual(set(self.root.iterdir()),before)
 def test_flush_and_fsync_failure_no_report_or_owned_temp(self):
  for mode in ['flush','fsync']:
   with self.subTest(mode=mode):
    before=set(self.root.iterdir());real_temp=v.tempfile.NamedTemporaryFile
    class FlushFailure:
     def __init__(inner,*a,**kw):inner.stream=real_temp(*a,**kw)
     def __enter__(inner):
      stream=inner.stream.__enter__();stream.flush=lambda:(_ for _ in ()).throw(OSError('TEST_ONLY flush'));return stream
     def __exit__(inner,*a):return inner.stream.__exit__(*a)
    patch=mock.patch.object(v.os,'fsync',side_effect=OSError('TEST_ONLY fsync')) if mode=='fsync' else mock.patch.object(v.tempfile,'NamedTemporaryFile',FlushFailure)
    with patch,self.assertRaises(OSError):self.emit()
    self.assertFalse(self.target.exists());self.assertEqual(set(self.root.iterdir()),before)

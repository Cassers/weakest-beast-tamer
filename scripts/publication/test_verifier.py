import collections,copy,hashlib,inspect,json,sys,tempfile,unittest
from pathlib import Path
from unittest import mock
import verify_publication as v

class CoreTests(unittest.TestCase):
 def setUp(self):
  temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name);self.atlas=self.root/'atlas';self.atlas.mkdir();self.pins=v.Pins()
 def write(self,name,value):
  path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode());return path
 def test_streamed_json_nested_items_and_chunk_boundaries(self):
  value={'claims':[{'id':1,'x':'🌙\n"\\'},False,0,None,123456789],'routes':{'a':{'a':[1,2]},'b':{}},'empty':[],'scalar':True,'scientific':1.234567e-100,'decimal':1.234567};p=self.write('data.json',value)
  for chunk in [1,2,3,7,64,65536]:
   rows=list(v.JSONItems(p,chunk=chunk));self.assertEqual([r[3] for r in rows if r[0]=='claims' and r[1]=='array'],value['claims']);v.compare_top(p,value,v.Pins())
 def test_root_array_stream_and_missing_extra_duplicate_invalid_values(self):
  p=self.write('array.json',[{'false':False,'zero':0,'null':None,'str':'🌙'},3]);self.assertEqual(v.compare_array(p,[{'false':False,'zero':0,'null':None,'str':'🌙'},3],self.pins),2)
  for text in [b'{"a":[],"a":[]}',b'{"a":{"x":0,"x":1}}',b'{"a":[NaN]}',b'{"a":[]}trailing',b'{"a":']:
   q=self.write('bad.json',text)
   with self.subTest(text=text),self.assertRaises(ValueError):list(v.JSONItems(q,chunk=1))
  with self.assertRaises(ValueError):v.compare_array(p,[{'false':0}],v.Pins())
 def test_source_record_fields_types_speaker_order_and_ownership(self):
  records={key:[] for key in v.COLLECTIONS};record={'_id':'U','_window_id':'W','_source_artifact':'frozen','speaker':None,'text':'exact 🌙','basis':'explicit','modality':'reported','body':{'x':False},'reporting_chain':['a','b','a'],'voice_channel':'b'};records['utterances']=[record];lookup={('utterances','U'):record};p=self.write('records.json',records);v.compare_records(p,records,lookup,self.pins)
  for key,value in [('speaker','a'),('text','altered'),('basis','inferred'),('modality','depicted'),('body',{'x':0}),('reporting_chain',['b','a','a']),('voice_channel','a'),('_window_id','OTHER')]:
   bad=copy.deepcopy(records);bad['utterances'][0][key]=value;q=self.write('badrecords.json',bad)
   with self.subTest(key=key),self.assertRaises(ValueError):v.compare_records(q,records,lookup,v.Pins())
  for rows in [[],[record,record],[{k:x for k,x in record.items() if k!='text'}]]:
   q=self.write('badrecords.json',{**records,'utterances':rows})
   with self.assertRaises(ValueError):v.compare_records(q,records,lookup,v.Pins())
 def test_pins_reject_before_parse_and_after_validation_changes(self):
  p=self.write('authority.json',b'not JSON');raw=p.read_bytes();digest=hashlib.sha256(raw).hexdigest()
  with mock.patch.object(v,'parse',side_effect=AssertionError('unvalidated parse')),self.assertRaisesRegex(ValueError,'hash mismatch'):self.pins.json(p,'0'*64)
  self.pins.capture(p,digest);p.write_bytes(raw+b' ')
  with self.assertRaises(ValueError):self.pins.verify()
 def test_symlink_samebytes_inode_and_report_collisions(self):
  p=self.write('authority.json',{});self.pins.capture(p);alias=self.root/'alias.json';alias.symlink_to(p)
  with self.assertRaises(ValueError):v.Pins().capture(alias)
  p.unlink();p.write_bytes(b'{}')
  with self.assertRaises(ValueError):self.pins.verify()
  for target in [self.atlas/'report.json',self.root/'Verificacion del atlas.json',p]:
   with self.subTest(target=target),self.assertRaises(ValueError):self.pins.report_destination(target,self.atlas)
 def test_real_root_manifest_rejects_private_paths_hashes_unknown_roles(self):
  output=self.write('atlas/out.md',b'actual');desc={'path':'publication.json','sha256':''}
  good={'schema_version':1,'kind':'actual_publication','root':str(self.root),'files':[{'path':'atlas/out.md','sha256':v.sha_file(output)}]}
  for mutation in ['valid','private','absolute','fakehash','missing','unknown']:
   data=copy.deepcopy(good)
   if mutation=='private':data['root']='/private/tmp/clone'
   elif mutation=='absolute':data['files'][0]['path']='/private/tmp/clone/atlas/out.md'
   elif mutation=='fakehash':data['files'][0]['sha256']='0'*64
   elif mutation=='missing':data['files']=[]
   elif mutation=='unknown':data['private_preflight_hashes']=True
   p=self.write('publication.json',data);desc['sha256']=v.sha_file(p)
   if mutation=='valid':self.assertEqual(v.manifest_check(self.root,desc,v.Pins(),{output}),1)
   else:
    with self.subTest(mutation=mutation),self.assertRaises(ValueError):v.manifest_check(self.root,desc,v.Pins(),{output})
 def test_disk_mapping_lazy_one_cache_missing_changed_file(self):
  a=self.write('atlas/a.md',b'a');b=self.write('atlas/b.md',b'b');files=v.DiskFiles(self.atlas,{a,b},self.pins);view=files.items();self.assertIsNone(files.cache);self.assertEqual(next(iter(view)),(a,'a'));self.assertEqual(files.cache,(a,'a'));self.assertEqual(files[b],'b');a.write_text('changed')
  with self.assertRaises(ValueError):files[a]
  b.unlink()
  with self.assertRaises(FileNotFoundError):files[b]
 def test_read_only_guard_blocks_atlas_source_and_report_writes(self):
  p=self.write('source.txt',b'original');before=p.read_bytes()
  for target in [p,self.atlas/'out.md',self.root/'report.json']:
   with v.read_only(),self.assertRaises(ValueError):target.write_text('forbidden')
  with v.read_only(),self.assertRaises(ValueError):__import__('os').truncate(p,0)
  self.assertEqual(p.read_bytes(),before);self.assertFalse((self.atlas/'out.md').exists())
 def test_public_api_has_no_projection_or_validated_flag_and_unknown_authority_fails(self):
  self.assertNotIn('projection',inspect.signature(v.verify).parameters);self.assertNotIn('validated',inspect.signature(v.verify).parameters)
  before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
  with mock.patch.object(v,'REAL_ROOT',self.root),mock.patch.object(v,'checked_module',side_effect=AssertionError('unapproved module execution')),self.assertRaises(ValueError):v.verify(self.root,{'validated':True},self.root/'report.json')
  self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

 def test_only_partial_report_destination_written_and_failed_report_rolls_back(self):
  source=self.write('source.json',{'source':True});self.pins.capture(source);before=source.read_bytes();target=self.root/'mechanical-partial.json';report={'status':'PASS_actual_partial_primary_publication','atlas_final':False,'source_coverage_added':0}
  self.assertEqual(v._write_report(report,target,self.pins,self.atlas),report);self.assertEqual(json.loads(target.read_text()),report);self.assertEqual(source.read_bytes(),before);self.assertEqual(list(self.atlas.iterdir()),[])
  target2=self.root/'bad-report.json';tree=set(self.root.iterdir())
  with self.assertRaises(UnicodeError):v._write_report({'bad':'\ud800'},target2,self.pins,self.atlas)
  self.assertEqual(set(self.root.iterdir()),tree)

if __name__=='__main__':unittest.main()

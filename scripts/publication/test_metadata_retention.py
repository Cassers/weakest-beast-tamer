import reuse
"""Bounded object-retention evidence; no real corpus/RSS/resource trial."""
import hashlib,json,sys,unittest
import guarded_io as g
RESULTS=[]
def retained(value):
 seen=set()
 def visit(item):
  key=id(item)
  if key in seen:return 0
  seen.add(key);n=sys.getsizeof(item)
  if isinstance(item,dict):n+=sum(visit(k)+visit(v) for k,v in item.items())
  elif isinstance(item,(list,tuple)):n+=sum(map(visit,item))
  return n
 return visit(value)
def fixture(count):
 root='/TEST_ONLY/long/project/editorial/reconciliation/actual-publication-runner-candidate/revision-3';baseline={};outputs={};backups={}
 for index in range(count):
  name=f'atlas/personajes/fixture-entity-{index:06}.md';row={'device':16777230,'inode':10000000+index,'bytes':6000+index,'mtime_ns':1793200000000000000+index,'links':1,'sha256':hashlib.sha256(name.encode()).hexdigest(),'resolved_path':root+'/'+name};baseline[name]=dict(row);outputs[name]=dict(row);backups[name]={**row,'inode':20000000+index,'resolved_path':root+'/runs/transaction-TEST_ONLY/backup/'+f'{index:06}.bin'}
 return json.loads(g.encode({'baseline':baseline,'baseline_outputs':outputs,'backups':backups,'inputs':{},'directories':{'atlas':[16777230,20000001]},'unknown_details':{'zero':0,'false':False,'null':None,'fraction':1.5,'empty':{},'array':[],'text':'🌙á\x00'}}))
class MetadataTests(unittest.TestCase):
 def test_lossless_scaling_and_duplicate_identity_sharing(self):
  for count in [128,512,2048]:
   with self.subTest(count=count):
    before=fixture(count);wire=g.encode(before);size_before=retained(before);after=g.compact_prepared_metadata(before);size_after=retained(after);self.assertEqual(g.encode(after),wire);self.assertEqual(after,before);self.assertEqual(g.encode(g.compact_prepared_metadata(after)),wire);self.assertLess(size_after,size_before*0.8)
    for name,row in after['baseline_outputs'].items():self.assertIs(row,after['baseline'][name]);self.assertIsInstance(row,g.FrozenIdentity)
    self.assertEqual(type(after['unknown_details']['zero']),int);self.assertIs(after['unknown_details']['false'],False);self.assertIsNone(after['unknown_details']['null']);self.assertEqual(after['unknown_details']['array'],[]);self.assertEqual(after['unknown_details']['empty'],{})
    RESULTS.append({'fixture_file_rows':count,'source_wire_bytes':len(wire),'retained_unique_object_bytes_before':size_before,'retained_unique_object_bytes_after':size_after,'retained_bytes_saved':size_before-size_after,'retained_reduction_percent':round(100*(size_before-size_after)/size_before,3),'JSON_bytes_exact':True,'method':'recursive sys.getsizeof once per unique object; not RSS or real fit','actual_corpus_read_or_run':False})
 def test_shared_identity_mutators_reject_and_original_values_preserved(self):
  value=g.compact_prepared_metadata(fixture(1));name=next(iter(value['baseline']));row=value['baseline'][name];before=dict(row)
  operations=[lambda:row.__setitem__('sha256','wrong'),lambda:row.__delitem__('inode'),lambda:row.update({'inode':0}),lambda:row.clear(),lambda:row.pop('inode'),lambda:row.popitem(),lambda:row.setdefault('x',1),lambda:row.__ior__({'inode':0})]
  for mutation in operations:
   with self.assertRaises(TypeError):mutation()
   self.assertEqual(row,before);self.assertEqual(value['baseline_outputs'][name],before)
  self.assertEqual(json.loads(json.dumps(row)),before);self.assertEqual(row.copy(),before)
 def test_only_exact_flat_identity_shape_is_pooled_mutable_details_stay_distinct(self):
  row=next(iter(fixture(1)['baseline'].values()));extra={**row,'details':['same']};data={'a':dict(extra),'b':dict(extra),'unknown_a':{'label':'same'},'unknown_b':{'label':'same'}};result=g.compact_prepared_metadata(json.loads(g.encode(data)));self.assertEqual(result,data);self.assertIsNot(result['a'],result['b']);self.assertIsNot(result['a']['details'],result['b']['details']);self.assertIsNot(result['unknown_a'],result['unknown_b']);result['a']['details'].append('new');self.assertEqual(result['b']['details'],['same'])
 def test_bool_int_type_and_object_order_not_coerced(self):
  row=next(iter(fixture(1)['baseline'].values()));a=dict(row,bytes=False);b=dict(row,bytes=0);data={'a':a,'b':b,'reordered':dict(reversed(list(row.items())))};wire=g.encode(data);result=g.compact_prepared_metadata(json.loads(wire));self.assertIsNot(result['a'],result['b']);self.assertIs(result['a']['bytes'],False);self.assertEqual(type(result['b']['bytes']),int);self.assertEqual(g.encode(result),wire);self.assertEqual(list(result['reordered']),list(data['reordered']))
 def test_real_tiny_prepared_bytes_and_guards_unchanged_after_sharing(self):
  import tempfile
  from pathlib import Path
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name);(root/'atlas').mkdir();(root/'scripts').mkdir();source=root/'source';source.write_bytes(b'IMMUTABLE');target=root/'scripts/target.py';target.write_bytes(b'OLD CODE');(root/'atlas/Indice.md').write_bytes(b'OLD INDEX');s=g.Session.prepare(root,root/'run',{'scripts/target.py':g.identity(target,single=True)},{str(source):g.identity(source)},'TEST_ONLY_COMPACT_METADATA');self.addCleanup(s.close)
  self.assertEqual(g.encode(s.data),(s.run/'prepared.json').read_bytes());name='atlas/Indice.md';self.assertIs(s.data['baseline'][name],s.data['baseline_outputs'][name]);self.assertIs(s.current[name],s.data['baseline'][name]);self.assertIsInstance(s.current[name],g.FrozenIdentity)
  with self.assertRaises(TypeError):s.data['baseline_outputs'][name]['sha256']='bad'
  s.boundary();backup=Path(s.data['backups']['scripts/target.py']['resolved_path']);backup.write_bytes(b'FOREIGN BACKUP')
  with self.assertRaises(ValueError):s.emit_bytes('scripts/target.py',b'NEW',hashlib.sha256(b'NEW').hexdigest(),'activation')
  self.assertEqual(target.read_bytes(),b'OLD CODE')
 def test_raw_lifetimes_and_no_validator_or_cap_deletions(self):
  import ast
  from pathlib import Path
  here=Path(__file__).parent;base=reuse.P/'editorial/reconciliation/actual-publication-runner-candidate/revision-2';before=ast.parse((base/'publication_worker.py').read_bytes());after=ast.parse((here/'publication_worker.py').read_bytes())
  def functions(tree):return {n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,ast.FunctionDef)}
  for name in ['checked','install_guard','owned_rss_bytes','enforce_watchdog','phase_success','render_with_session']:self.assertEqual(functions(before)[name],functions(after)[name],name)
  deleted={n.id for node in ast.walk(after) if isinstance(node,ast.Delete) for n in node.targets if isinstance(n,ast.Name)};self.assertTrue({'bundle_raw','raw','selfraw'}<=deleted)
  old=ast.parse((base/'guarded_io.py').read_bytes());new=ast.parse((here/'guarded_io.py').read_bytes())
  def methods(tree):return {c.name+'::'+n.name:ast.dump(n,include_attributes=False) for c in tree.body if isinstance(c,ast.ClassDef) for n in c.body if isinstance(n,ast.FunctionDef)}
  a,b=methods(old),methods(new)
  for name,body in a.items():
   if name!='Session::open':self.assertEqual(body,b[name],name)

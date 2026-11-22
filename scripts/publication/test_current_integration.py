import ast,hashlib,unittest,tempfile,json
from unittest import mock
import guarded_io
from pathlib import Path
import publication_runner as runner
import reuse
import verify_publication as verifier
ROOT=Path(__file__).resolve().parents[2]
class CurrentIntegration(unittest.TestCase):
 def test_actual_root_is_current_and_private_root_rejected(self):
  self.assertEqual(runner.REAL_ROOT,ROOT)
  self.assertEqual(verifier.REAL_ROOT,ROOT)
  with self.assertRaisesRegex(ValueError,"Real root required"):
   verifier.verify(ROOT/"private",{},ROOT/"never-created.json")
 def test_exact_incremental_renderer_required(self):
  pin="f837d5a6dbf4c4caa8528e9ba47946ac6162c8333f7e49fb1317e4c7ea4c66f2"
  self.assertEqual(verifier.RENDERER,pin)
  self.assertEqual(runner.FIXED_SCRIPTS["scripts/render_atlas.py"],pin)
 def test_checked_reuse_uses_current_preflight(self):
  self.assertEqual(reuse.P,ROOT)
  self.assertEqual(reuse.RUNNER,"scripts/preflight/preflight_runner.py")
  self.assertEqual(reuse.runner_intake().PINS[reuse.runner_intake().RENDERER],verifier.RENDERER)
 def test_verifier_logic_remains_exact(self):
  old=ROOT/"editorial/reconciliation/actual-publication-verifier-candidate/revision-2/verify_publication.py"
  def defs(p):return [ast.dump(n,include_attributes=False) for n in ast.parse(p.read_bytes()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))]
  self.assertEqual(defs(old),defs(Path(verifier.__file__)))
class RuntimeBoundary(unittest.TestCase):
 def test_exact_resource_selection_without_manual_review(self):
  code={name:runner.sha(runner.HERE/name) for name in runner.PACKAGE_FILES}
  config=dict(schema_version=1,root_selected=True,phase='publication',memory_mode='software-rss',memory_limit_bytes=4294967296,watchdog_interval_seconds=0.05,timeout_seconds=3600,acknowledge_no_kernel_guarantee=True,expected_code_hashes=code)
  self.assertEqual(runner.resource_selection(config,'publication',code),config)
  for key,value in [('memory_limit_bytes',4294967297),('timeout_seconds',3601),('expected_code_hashes',{}),('phase','verification'),('acknowledge_no_kernel_guarantee',False)]:
   with self.subTest(key=key),self.assertRaises(ValueError):runner.resource_selection(dict(config,**{key:value}),'publication',code)
  with self.assertRaises(ValueError):runner.resource_selection(dict(config,independent_review={'status':'PASS'}),'publication',code)
 def test_unselected_or_changed_verifier_rejected_before_payload(self):
  b=dict(root=str(ROOT),status='INACTIVE_ROOT_PROMOTION_BUNDLE',actual_execution_authorized=False,verifier={'folder':'scripts/publication','modules':dict(runner.VERIFIER_PINS,**{'verify_publication.py':'0'*64})})
  with self.assertRaisesRegex(ValueError,'Exact current verifier'):runner.validate_bundle(b,ROOT,guarded_io)
 def test_ordinary_owned_child_uses_exact_wait4_and_finishes_group(self):
  with tempfile.TemporaryDirectory(dir='/private/tmp') as tmp:
   root=Path(tmp);folder=root/'package';folder.mkdir();worker=folder/'publication_worker.py';worker.write_text('import json;print(json.dumps({"status":"TEST_ONLY_PASS"}))')
   job={'worker_sha256':runner.sha(worker),'resources':{'memory_limit_bytes':4294967296,'timeout_seconds':3600}}
   with mock.patch.object(runner,'HERE',folder):result=runner.spawn_owned(job,root/'launch',{'guarded_io':guarded_io,'reuse':reuse})
   self.assertEqual(result['status'],'TEST_ONLY_PASS');self.assertTrue(result['child_reaped']);self.assertEqual(result['lifecycle']['wait4_reaps'],1);self.assertEqual(result['lifecycle']['group_state'],'GROUP_GONE');self.assertEqual(json.loads((root/'launch/terminal.json').read_bytes())['child_exit_code'],0)
if __name__=="__main__":unittest.main(verbosity=2)

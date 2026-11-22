"""PREF5-A001/A002 tiny components; never gate/main/source graph execution."""
import ast,copy,hashlib,json,os,stat,sys,types,unittest
from pathlib import Path
from unittest import mock
import test_preflight as prior
HERE=prior.HERE;PROJECT=prior.PROJECT;g=prior.g;runner=prior.runner;child=prior.child;folder=prior.folder
OBSERVED=[]


def exact_report_tail():
    tree=ast.parse((HERE/'preflight_runner.py').read_bytes());main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main');outer=next(n for n in main.body if isinstance(n,ast.Try));tail=outer.finalbody
    start=next(i for i,n in enumerate(tail) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='report_identity' for t in n.targets))
    final_return=next(n for n in reversed(main.body) if isinstance(n,ast.Return))
    args=ast.arguments(posonlyargs=[],args=[ast.arg(arg=x) for x in ['run','report','terminals','clone_fd']],kwonlyargs=[],kw_defaults=[],defaults=[])
    final=ast.Return(value=ast.Tuple(elts=[ast.Name(id='report',ctx=ast.Load()),ast.Name(id='compact',ctx=ast.Load()),copy.deepcopy(final_return.value)],ctx=ast.Load()))
    function=ast.FunctionDef(name='TEST_ONLY_exact_finalization',args=args,body=copy.deepcopy(tail[start:])+[final],decorator_list=[])
    env={'g':g,'os':os,'verify_written_destination':runner.verify_written_destination};exec(compile(ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[])),str(HERE/'preflight_runner.py'),'exec'),env)
    return env['TEST_ONLY_exact_finalization']


class FinalReportRepairTests(unittest.TestCase):
    def component(self,action='normal',boundary='publish',emergency_foreign=False):
        root=folder();parent=runner.SafeRun(root);(root/'run').mkdir();run=runner.SafeRun(root/'run');run.parent_guard=parent;term=g.TerminalSet(run);term.reserve();changed=[];held={}
        def mutation():
            if changed:return
            changed.append(True);path=run.path/'report.json';held['original']=path.read_bytes()
            if action=='missing':path.rename(run.path/'retained-owned-report.json')
            elif action=='replacement':path.rename(run.path/'retained-owned-report.json');path.write_bytes(b'{"FOREIGN":true}')
            elif action=='same-inode':path.write_bytes(b'{"FOREIGN":true}')
            elif action=='same-size-restored-mtime':
                s=path.stat();path.write_bytes(b'!'*len(held['original']));os.utime(path,ns=(s.st_atime_ns,s.st_mtime_ns))
            if emergency_foreign:
                e=run.path/'terminal-emergency.json';e.rename(run.path/'retained-emergency.json');e.write_bytes(b'FOREIGN EMERGENCY')
        if action!='normal':
            if boundary=='publish':
                original=term.publish
                def published(value):original(value);mutation()
                term.publish=published
            elif boundary=='container-close':
                original=run.close
                def closed():original();mutation()
                run.close=closed
            elif boundary=='terminal-close':
                original=term.close
                def closed(result=None):value=original(result);mutation();return value
                term.close=closed
        report={'status':'PASS_TEST_ONLY_REPORT_TAIL_NOT_PREFLIGHT','actual_publish':False,'completed_utc':'TEST_ONLY','planned_utf8_bytes':0,'cause':None,'metadata':[False,0,None]}
        result,compact,exit_code=exact_report_tail()(run,report,term,None)
        row={'action':action,'boundary':boundary,'returned_status':result['status'],'compact_status':compact['status'],'exit_code':exit_code,'terminal_finalized':compact.get('terminal_finalized'),'terminal_route':compact.get('terminal_route'),'complete_report':compact.get('complete_report'),'durability_uncertain':compact.get('terminal_durability_uncertain',False),'root':str(root)}
        if action=='normal':
            self.assertEqual(exit_code,0);self.assertTrue(compact['terminal_finalized']);runner.verify_written_destination(run.path/'report.json',compact['complete_report'])
            self.assertEqual(g.read_json(run.path/'report.json',expected_identity=compact['complete_report'])['metadata'],[False,0,None])
        else:
            self.assertEqual(exit_code,1);self.assertTrue(result['status'].startswith('FAIL'));self.assertTrue(compact['status'].startswith('FAIL'));self.assertIsNone(compact['complete_report']);self.assertTrue(compact['complete_report_invalidated'])
            if action in {'missing','replacement'}:self.assertEqual((run.path/'retained-owned-report.json').read_bytes(),held['original'])
            if action=='replacement':self.assertEqual((run.path/'report.json').read_bytes(),b'{"FOREIGN":true}')
            if emergency_foreign:
                self.assertEqual((run.path/'terminal-emergency.json').read_bytes(),b'FOREIGN EMERGENCY');self.assertFalse(compact['terminal_finalized']);self.assertTrue(compact['terminal_durability_uncertain'])
            elif boundary!='terminal-close':
                data=json.loads((run.path/'terminal-emergency.json').read_text());self.assertTrue(data['status'].startswith('FAIL'));self.assertIsNone(data['complete_report']);self.assertTrue(compact['terminal_finalized'])
            else:self.assertFalse(compact['terminal_finalized']);self.assertTrue(compact['terminal_durability_uncertain'])
        OBSERVED.append(row)
        return row
    def test_normal_exact_report_link(self):self.component()
    def test_missing_during_publish(self):self.component('missing')
    def test_foreign_replacement_during_publish(self):self.component('replacement')
    def test_same_inode_mutation_during_publish(self):self.component('same-inode')
    def test_same_size_restored_mtime_mutation_during_publish(self):self.component('same-size-restored-mtime')
    def test_late_container_close_mutation_emergency_still_available(self):self.component('replacement','container-close')
    def test_terminal_close_mutation_truthfully_fails_when_durability_impossible(self):self.component('same-inode','terminal-close')
    def test_foreign_emergency_retained_uncertain_nonzero(self):self.component('replacement',emergency_foreign=True)


class ExpectedPinRepairTests(unittest.TestCase):
    def test_real490b_mutation_after_sha_before_read_rejects_before_parse(self):
        expected=runner.PINS[runner.ENGINE_AUDIT];raw=g.read_pinned(PROJECT/runner.ENGINE_AUDIT,expected)[0];root=folder();target=root/runner.ENGINE_AUDIT;target.parent.mkdir(parents=True);target.write_bytes(raw)
        original=runner.sha;seen=[]
        def changed(path):
            value=original(path)
            if Path(path)==target and not seen:seen.append(value);target.write_bytes(raw+b'\n ')
            return value
        with mock.patch.object(runner,'sha',side_effect=changed),mock.patch.object(g,'parse',side_effect=AssertionError('unpinned bytes parsed')),self.assertRaises(ValueError):runner.engine_approval(root,runner.ENGINE_AUDIT,expected)
        self.assertEqual(seen,[expected]);self.assertNotEqual(hashlib.sha256(target.read_bytes()).hexdigest(),expected)
        OBSERVED.append({'case':'real490b_changed_after_sha_before_parse','expected_sha256':expected,'mutated_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'consumed_changed_bytes':False,'result':'rejected_before_parse'})
    def test_pinned_read_and_both_legacy_full_identity_controls(self):
        p=folder()/'metadata';raw=b'{"false":false,"zero":0,"null":null}';p.write_bytes(raw);pin=hashlib.sha256(raw).hexdigest();legacy=child.file_identity(p,pin);full=g.descriptor(p,pin)
        for kw in [{'expected_sha':pin},{'expected_identity':legacy},{'expected_identity':full},{'expected_sha':pin,'expected_identity':full}]:self.assertEqual(g.read_json(p,**kw),{'false':False,'zero':0,'null':None})
        self.assertEqual(runner.read(p,pin),{'false':False,'zero':0,'null':None})
    def test_stale_bytes_known_hash_or_identity_no_parse(self):
        for mode in ['hash','legacy','full']:
            p=folder()/'metadata';p.write_bytes(b'{}');pin=hashlib.sha256(b'{}').hexdigest();identity=child.file_identity(p,pin) if mode=='legacy' else g.descriptor(p,pin);p.write_bytes(b'{} ')
            kwargs={'expected_sha':pin} if mode=='hash' else {'expected_identity':identity}
            with self.subTest(mode=mode),mock.patch.object(g,'parse',side_effect=AssertionError('parse reached')),self.assertRaises(ValueError):g.read_json(p,**kwargs)
    def test_expected_identity_same_bytes_new_inode_is_rejected(self):
        p=folder()/'metadata';p.write_bytes(b'{}');row=child.file_identity(p);p.rename(p.with_name('retained-original'));p.write_bytes(b'{}')
        with mock.patch.object(g,'parse',side_effect=AssertionError('parse reached')),self.assertRaises(ValueError):g.read_json(p,expected_identity=row)
    def test_oversized_expected_read_rejects_before_read_or_parse(self):
        p=folder()/'metadata';p.write_bytes(b'{"value":0}');row=child.file_identity(p);pin=row['sha256']
        for kw in [{'expected_sha':pin},{'expected_identity':row}]:
            with mock.patch.object(g.os,'read',side_effect=AssertionError('body read')),mock.patch.object(g,'parse',side_effect=AssertionError('parse reached')),self.assertRaises(ValueError):g.read_json(p,limit=1,**kw)
    def test_missing_fifo_directory_symlink_expected_read_never_parses(self):
        root=folder();file=root/'regular';file.write_bytes(b'{}');link=root/'symlink';link.symlink_to(file);fifo=root/'fifo';os.mkfifo(fifo)
        for p in [link,fifo,root,root/'missing']:
            with mock.patch.object(g.os,'open',side_effect=AssertionError('special opened')),mock.patch.object(g,'parse',side_effect=AssertionError('parse reached')),self.assertRaises((ValueError,OSError)):g.read_json(p,hashlib.sha256(b'{}').hexdigest())
        self.assertTrue(stat.S_ISFIFO(fifo.lstat().st_mode))
    def test_unbound_local_acknowledgement_and_malformed_descriptors(self):
        p=folder()/'metadata';p.write_bytes(b'{}');row=child.file_identity(p)
        with self.assertRaises(ValueError):g.read_json(p)
        self.assertEqual(g.read_json(p,unbound=True),{})
        cases=[{'expected_sha':row['sha256'],'unbound':True},{'expected_identity':{**row,'bytes':True}},{'expected_identity':{**row,'extra':0}},{'expected_sha':'0'*64,'expected_identity':row}]
        for kw in cases:
            with self.subTest(keys=list(kw)),mock.patch.object(g,'parse',side_effect=AssertionError('parse reached')),self.assertRaises(ValueError):g.read_json(p,**kw)
    def test_every_runtime_runner_read_is_explicitly_bound(self):
        tree=ast.parse((HERE/'preflight_runner.py').read_bytes());calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='read'];self.assertGreaterEqual(len(calls),11)
        for call in calls:
            self.assertTrue(len(call.args)>=2 or any(k.arg=='identity' for k in call.keywords),'Unbound read at'+str(call.lineno))
            self.assertFalse(any(k.arg=='unbound' for k in call.keywords))
        boot=ast.parse((HERE/'preflight_bootstrap.py').read_bytes());calls=[n for n in ast.walk(boot) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='read_json'];self.assertEqual(len(calls),1);self.assertTrue(any(k.arg=='expected_identity' for k in calls[0].keywords))


class ResourceSelectionTests(unittest.TestCase):
    def selection(self):
        root=folder();config_path=root/'resources.json'
        pins={name:hashlib.sha256((HERE/('preflight_'+name+'.py')).read_bytes()).hexdigest() for name in ['runner','child','guard','bootstrap']}
        args=types.SimpleNamespace(**{name+'_sha256':value for name,value in pins.items()},software_cap_config='resources.json',software_cap_config_sha256=None,memory_mode='software-rss',memory_mib=4096,timeout_seconds=3600)
        config=dict(schema_version=1,memory_mode='software-rss',memory_limit_bytes=4294967296,watchdog_interval_seconds=.05,timeout_seconds=3600,acknowledge_no_kernel_guarantee=True,preflight_only=True,**{'expected_'+name+'_sha256':value for name,value in pins.items()})
        def save():
            raw=json.dumps(config).encode();config_path.write_bytes(raw);args.software_cap_config_sha256=hashlib.sha256(raw).hexdigest()
        save();return root,config_path,args,config,save

    def test_exact_resource_selection_without_manual_audit_or_review_boolean(self):
        root,path,args,config,_=self.selection();real=runner.read;seen=[]
        def consume(p,*a,**kw):seen.append((p,a,kw));return real(p,*a,**kw)
        with mock.patch.object(runner,'PROJECT',root),mock.patch.object(runner,'read',side_effect=consume):result=runner.software_cap_approval(args)
        self.assertEqual(result,dict(config_path='resources.json',config_sha256=args.software_cap_config_sha256,config=config))
        self.assertEqual(seen,[(path,(args.software_cap_config_sha256,),{})])
        self.assertFalse(hasattr(args,'runner_audit'))

    def test_each_wrong_code_pin_rejects_before_metadata_read(self):
        for name in ['runner','child','guard','bootstrap']:
            root,_,args,_,_=self.selection();setattr(args,name+'_sha256','0'*64)
            with self.subTest(name=name),mock.patch.object(runner,'PROJECT',root),mock.patch.object(runner,'read',side_effect=AssertionError('metadata read')),self.assertRaises(ValueError):runner.software_cap_approval(args)

    def test_resource_schema_values_and_code_pins_remain_strict(self):
        cases=[('memory_limit_bytes',4294967297),('watchdog_interval_seconds',.1),('timeout_seconds',3601),('acknowledge_no_kernel_guarantee',False),('preflight_only',False),('schema_version',True),('expected_guard_sha256','0'*64),('native_review_approved',True)]
        for field,value in cases:
            root,_,args,config,save=self.selection();config[field]=value;save()
            with self.subTest(field=field),mock.patch.object(runner,'PROJECT',root),self.assertRaises(ValueError):runner.software_cap_approval(args)
        root,_,args,config,save=self.selection();config['reviewed_runner_sha256']=config.pop('expected_runner_sha256');save()
        with mock.patch.object(runner,'PROJECT',root),self.assertRaises(ValueError):runner.software_cap_approval(args)

    def test_changed_config_hash_and_hash_to_parse_mutation_reject(self):
        root,path,args,_,_=self.selection();path.write_bytes(path.read_bytes()+b' ')
        with mock.patch.object(runner,'PROJECT',root),mock.patch.object(runner,'read',side_effect=AssertionError('stale metadata read')),self.assertRaises(ValueError):runner.software_cap_approval(args)
        root,path,args,_,_=self.selection();real=runner.sha
        def changed(p):
            result=real(p)
            if Path(p)==path:path.write_bytes(path.read_bytes()+b' ')
            return result
        with mock.patch.object(runner,'PROJECT',root),mock.patch.object(runner,'sha',side_effect=changed),mock.patch.object(g,'parse',side_effect=AssertionError('changed bytes parsed')),self.assertRaises(ValueError):runner.software_cap_approval(args)


if __name__=='__main__':
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromModule(prior),unittest.defaultTestLoader.loadTestsFromTestCase(FinalReportRepairTests),unittest.defaultTestLoader.loadTestsFromTestCase(ExpectedPinRepairTests),unittest.defaultTestLoader.loadTestsFromTestCase(ResourceSelectionTests)])
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    for name,row in prior.AUTHORITIES.items():
        p=Path(name);st=p.lstat()
        if not stat.S_ISREG(st.st_mode) or hashlib.sha256(p.read_bytes()).hexdigest()!=row['sha256'] or (st.st_dev,st.st_ino,st.st_mtime_ns)!=(row['device'],row['inode'],row['mtime_ns']):raise RuntimeError('Test code authority changed')
    print('Retained tiny fixtures:',prior.FIXTURES)
    raise SystemExit(not result.wasSuccessful())

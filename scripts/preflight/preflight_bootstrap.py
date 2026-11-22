"""Captured -c bootstrap; exact checked finite modules, no ambient imports."""
import hashlib,json,os,stat,sys,types
from pathlib import Path
class BootstrapError(ValueError):pass

def require(ok,why):
 if not ok:raise BootstrapError(why)

def checked(name,path,pin):
 require(type(path) is str and type(pin) is dict,'Invalid checked module descriptor');p=Path(path)
 require(p.is_absolute() and str(p)==path and p.resolve()==p,'Module path alias')
 require(all(not q.is_symlink() for q in (p,*p.parents)),'Module symlink/ancestor')
 fields=lambda s:{'device':s.st_dev,'inode':s.st_ino,'bytes':s.st_size,'mtime_ns':s.st_mtime_ns,'links':s.st_nlink}
 require(set(pin)=={'device','inode','bytes','mtime_ns','links','sha256','resolved_path'} and pin['resolved_path']==path,'Module identity shape')
 require(all(type(pin[k]) is int and pin[k]>=0 for k in ['device','inode','bytes','mtime_ns','links']),'Module identity types')
 before_path=p.lstat();require(stat.S_ISREG(before_path.st_mode) and before_path.st_nlink==1,'Module path is not regular');require(fields(before_path)=={k:pin[k] for k in fields(before_path)},'Module path identity changed')
 fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  before=os.fstat(fd)
  require(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and fields(before)==fields(before_path)=={k:pin[k] for k in fields(before)} and before.st_size<=1048576,'Module identity mismatch')
  parts=[];total=0
  while True:
   part=os.read(fd,65536)
   if not part:break
   parts.append(part);total+=len(part);require(total<=1048576,'Module exceeds bound')
  raw=b''.join(parts);require(hashlib.sha256(raw).hexdigest()==pin['sha256'] and fields(before)==fields(os.fstat(fd))==fields(p.lstat()),'Module bytes changed')
 finally:os.close(fd)
 module=types.ModuleType(name);module.__file__=path;sys.modules[name]=module;exec(compile(raw,path,'exec'),module.__dict__);return module

FINITE_SHA256={'guard': '3a7356c137b3184f234962199ec05cd63ab7eac3eb120e63803932fb30e41338', 'child': '50627227796f7dd3a462b187511d6dca214041f2ac400c7a02ad00127ed3d69f', 'runner': '7e7a1410c03c99b50b7df77896e2dbfb23e4a30a962a0d535595514b529588a7'}

if __name__=='__main__':
 require(sys.flags.isolated==1 and sys.flags.no_site==1 and sys.flags.dont_write_bytecode==1 and sys.flags.optimize==0,'Isolated unoptimized -I -S -B required')
 require(len(sys.argv)==2,'One pinned launch envelope required');launch=json.loads(sys.argv[1]);mode=launch.get('mode')
 require(mode in {'parent','child'},'Unknown finite launch mode')
 code=launch['code'];require(type(code) is dict and set(code)=={'guard','child','runner'},'Finite bootstrap code set')
 for name,pin in FINITE_SHA256.items():require(type(code[name]) is dict and code[name].get('sha256')==pin,'Unreviewed finite bootstrap body')
 parent=Path(code['runner']['resolved_path']).parent
 for name,filename in [('guard','preflight_guard.py'),('child','preflight_child.py'),('runner','preflight_runner.py')]:require(code[name]['resolved_path']==str(parent/filename),'Finite sibling module path required')
 checked('preflight_guard',code['guard']['resolved_path'],code['guard'])
 child=checked('preflight_revision_child',code['child']['resolved_path'],code['child'])
 if mode=='parent':
  require(set(launch)=={'mode','code','argv'},'Parent launch fields')
  runner=checked('preflight_exact_runner',code['runner']['resolved_path'],code['runner'])
  raise SystemExit(runner.main(launch['argv']))
 require(set(launch)=={'mode','code','job_path','envelope'},'Child launch fields')
 envelope=launch['envelope'];require(launch['job_path']==envelope['job_path'],'Job path mismatch')
 child.verify_envelope(envelope);job=child.guard.read_json(launch['job_path'],expected_identity=envelope['job_identity']);report=child.execute(job,envelope)
 json.dump(report,sys.stdout,ensure_ascii=False,allow_nan=False);sys.stdout.write('\n');sys.stdout.flush()
 raise SystemExit(0 if report['status']=='PASS_preflight_no_publication' else 1)

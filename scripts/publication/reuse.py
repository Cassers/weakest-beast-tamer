"""Finite checked reuse of the current natively reviewed preflight modules."""
import hashlib,os,stat,sys,types
from pathlib import Path
P=Path("/Users/sergio/projects/weakest-beast-tamer")
RUNNER="scripts/preflight/preflight_runner.py"
CHILD="scripts/preflight/preflight_child.py"
RUNNER_SHA="7e7a1410c03c99b50b7df77896e2dbfb23e4a30a962a0d535595514b529588a7"
CHILD_SHA="50627227796f7dd3a462b187511d6dca214041f2ac400c7a02ad00127ed3d69f"
GUARD="scripts/preflight/preflight_guard.py"
GUARD_SHA="3a7356c137b3184f234962199ec05cd63ab7eac3eb120e63803932fb30e41338"
BOOTSTRAP="scripts/preflight/preflight_bootstrap.py"
BOOTSTRAP_SHA="543d5583e0effb9dd6b84c9444e52853802feb5ed2007ca8cbb3a7ab9d6971fc"
def bytes_checked(path,pin):
 p=Path(path);before=p.lstat()
 if p.resolve()!=p or any(q.is_symlink() for q in (p,*p.parents)):raise ValueError("Code alias")
 fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  opened=os.fstat(fd)
  fields=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_nlink)
  if not stat.S_ISREG(opened.st_mode) or opened.st_nlink!=1 or opened.st_size>1048576 or fields(opened)!=fields(before):raise ValueError("Code identity/type/size")
  chunks=[];size=0
  while True:
   chunk=os.read(fd,65536)
   if not chunk:break
   size+=len(chunk)
   if size>1048576:raise ValueError("Code grew")
   chunks.append(chunk)
  raw=b"".join(chunks)
  if fields(opened)!=fields(os.fstat(fd)) or fields(opened)!=fields(p.lstat()) or hashlib.sha256(raw).hexdigest()!=pin:raise ValueError("Checked code changed")
  return raw
 finally:os.close(fd)
def checked(name,path,pin):
 raw=bytes_checked(path,pin);m=types.ModuleType(name);m.__file__=str(path);sys.modules[name]=m;exec(compile(raw,str(path),"exec"),m.__dict__);return m
def runner_intake(project=P):
 bytes_checked(project/BOOTSTRAP,BOOTSTRAP_SHA)
 checked("preflight_guard",project/GUARD,GUARD_SHA)
 checked("preflight_revision_child",project/CHILD,CHILD_SHA)
 return checked("publication_preflight_reuse",project/RUNNER,RUNNER_SHA)
def child_module(project=P):
 runner_intake(project)
 return sys.modules["preflight_revision_child"]

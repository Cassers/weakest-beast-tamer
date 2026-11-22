"""Finite reviewed guard helpers only. No profiler, Session or diagnostic action."""
import hashlib,json,math,os,resource,selectors,signal,stat,subprocess,sys,threading,time,types
from pathlib import Path
CAP=4294967296;INTERVAL=0.05;TIMEOUT=3600
MAX_OUTPUT=32*1024*1024 # full private plan JSON metadata, never output text
MAX_TERMINAL=512*1024;MAX_TREE_ENTRIES=20000
FIELDS={'device','inode','bytes','mtime_ns','links','sha256','resolved_path'}
_OWNED={}
class PhaseError(ValueError):pass

def require(ok,why):
 if not ok:raise PhaseError(why)

def unique(items):
 out={}
 for key,value in items:require(key not in out,'Duplicate JSON key');out[key]=value
 return out

def parse(raw):return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda x:(_ for _ in ()).throw(PhaseError('Nonfinite JSON')))

def plain(path):
 p=Path(path).absolute();require(p.resolve()==p and all(not x.is_symlink() for x in (p,*p.parents)),'Path alias/symlink');return p

def digest(raw):return hashlib.sha256(raw).hexdigest()

def fields(st):return {'device':st.st_dev,'inode':st.st_ino,'bytes':st.st_size,'mtime_ns':st.st_mtime_ns,'links':st.st_nlink}

def _regular_fd(path,expected=None):
 p=plain(path);before=p.lstat();require(stat.S_ISREG(before.st_mode) and before.st_nlink==1,'Input is not singly linked regular')
 if expected is not None:require(fields(before)=={key:expected[key] for key in fields(before)},'Input identity changed before open')
 fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 try:
  opened=os.fstat(fd);require(stat.S_ISREG(opened.st_mode) and fields(opened)==fields(before),'Opened input replaced or special')
 except BaseException:os.close(fd);raise
 return p,fd,opened

def _after_fd(p,fd,before):
 after=os.fstat(fd);named=p.lstat();require(stat.S_ISREG(after.st_mode) and stat.S_ISREG(named.st_mode) and fields(before)==fields(after)==fields(named),'Input FD/path changed during read')

def _descriptor(desc):
 require(type(desc) is dict and set(desc)==FIELDS,'Identity shape');require(all(type(desc[k]) is int and desc[k]>=0 for k in FIELDS-{'sha256','resolved_path'}),'Identity types');require(desc['links']==1 and type(desc['sha256']) is str and len(desc['sha256'])==64 and all(x in '0123456789abcdef' for x in desc['sha256']),'Identity hash/links');p=plain(desc['resolved_path']);require(str(p)==desc['resolved_path'],'Identity spelling');return p

def _read_fd(p,fd,before,pin,limit):
 require(before.st_size<=limit,'Checked input bound');chunks=[];size=0
 while True:
  raw=os.read(fd,min(65536,limit+1-size))
  if not raw:break
  chunks.append(raw);size+=len(raw);require(size<=limit,'Checked input grew beyond bound')
 raw=b''.join(chunks);_after_fd(p,fd,before);require(size==before.st_size and digest(raw)==pin,'Checked input digest/size changed');return raw

def read(desc,limit=1048576):
 _descriptor(desc);p,fd,before=_regular_fd(desc['resolved_path'],desc)
 try:return _read_fd(p,fd,before,desc['sha256'],limit)
 finally:os.close(fd)

def read_pinned(path,pin,limit=1048576):
 require(type(pin) is str and len(pin)==64 and all(x in '0123456789abcdef' for x in pin),'Expected digest missing');p,fd,before=_regular_fd(path)
 try:
  raw=_read_fd(p,fd,before,pin,limit);return raw,{**fields(before),'resolved_path':str(p),'sha256':pin}
 finally:os.close(fd)

# Exact helper namespaces point only to these finite definitions/constants.
t=types.SimpleNamespace(require=require,digest=digest,parse=parse,CAP=CAP)
d=types.SimpleNamespace(need=require,CAP=CAP,INTERVAL=INTERVAL,TIMEOUT=TIMEOUT)
def safe_environment():
 # No inherited PYTHON*, startup hooks, loader injection, home or path providers.
 return {'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C','PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1'}

def _spawn_owned(command,*,pass_fds=()):
 process=subprocess.Popen(command,pass_fds=pass_fds,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=safe_environment(),start_new_session=True)
 _OWNED[id(process)]={'object':process,'pid':process.pid,'pgid':process.pid,'fresh_start_new_session':True,'wait4_reaps':0,'usage':None,'group_kill_sent':False,'group_kill_attempted':False,'group_state':'OWNED_FRESH_GROUP'}
 return process

def _life(process):
 value=_OWNED.get(id(process));d.need(value is not None and value['object'] is process and value['pid']==process.pid and value['fresh_start_new_session'],'Not this runner owned fresh process group');return value

def _group_exists(life):
 try:os.killpg(life['pgid'],0);return True
 except ProcessLookupError:return False

def _reap(process,flags):
 life=_life(process)
 if life['wait4_reaps']:return True
 d.need(process.returncode is None,'External poll/wait consumed leader usage')
 pid,status,usage=os.wait4(process.pid,flags)
 if not pid:return False
 d.need(pid==process.pid,'Wrong owned wait4 child');life['wait4_reaps']=1;life['usage']=usage;process.returncode=os.waitstatus_to_exitcode(status);return True

def _kill_group(process):
 life=_life(process);life['group_kill_attempted']=True
 try:os.killpg(life['pgid'],signal.SIGKILL);life['group_kill_sent']=True
 except ProcessLookupError:pass

def _finish_owned(process,*,kill):
 life=_life(process)
 if kill:
  try:_kill_group(process)
  except OSError as exc:
   life['kill_error']=type(exc).__name__+': '+str(exc)[:500]
   # Only this still-waitable owned leader; never a reaped/reusable PID.
   if not life['wait4_reaps'] and not _reap(process,os.WNOHANG):os.kill(process.pid,signal.SIGKILL)
 if not life['wait4_reaps']:_reap(process,0)
 # Descendants may briefly remain as adopted zombies: report uncertainty honestly.
 for _ in range(10):
  if not _group_exists(life):break
  if not life['group_kill_attempted']:_kill_group(process)
  time.sleep(d.INTERVAL)
 life['group_state']='GROUP_STILL_PRESENT_UNCERTAIN' if _group_exists(life) else 'GROUP_GONE'
 return life

def monitor(process):
 """Own group cleanup and exactly one successful wait4; never poll/wait."""
 life=_life(process);selector=selectors.DefaultSelector();output={};started=time.monotonic();failure=None;error=None
 try:
  for name,pipe in [('stdout',process.stdout),('stderr',process.stderr)]:
   os.set_blocking(pipe.fileno(),False);selector.register(pipe,selectors.EVENT_READ,name);output[name]=bytearray()
  while True:
   if time.monotonic()-started>d.TIMEOUT:failure='FAIL_TIMEOUT';break
   # Preserve leader waitability while inherited pipes remain open. Failure
   # kills the owned group BEFORE wait4, including an exited unreaped leader.
   if not selector.get_map() and _reap(process,os.WNOHANG):break
   for key,_ in selector.select(d.INTERVAL):
    raw=os.read(key.fileobj.fileno(),4096)
    if not raw:selector.unregister(key.fileobj);continue
    output[key.data].extend(raw)
    if len(output[key.data])>MAX_OUTPUT:failure='FAIL_CHILD_OUTPUT_BOUND';break
   if failure:break
 except BaseException as exc:
  failure='FAIL_OWNED_MONITOR';error=type(exc).__name__+': '+str(exc)[:500]
 finally:
  try:_finish_owned(process,kill=bool(failure) or not life['wait4_reaps'])
  except BaseException as exc:failure=failure or 'FAIL_OWNED_TEARDOWN_UNCERTAIN';error=type(exc).__name__+': '+str(exc)[:500];life['group_state']='UNCERTAIN'
  try:selector.close()
  except BaseException as exc:failure='FAIL_PIPE_CLOSE';error=type(exc).__name__+': '+str(exc)[:500]
  for pipe in (process.stdout,process.stderr):
   try:pipe.close()
   except BaseException as exc:failure='FAIL_PIPE_CLOSE';error=type(exc).__name__+': '+str(exc)[:500]
  usage=life['usage'];peak=int(usage.ru_maxrss)*(1 if sys.platform=='darwin' else 1024) if usage is not None else None
  if peak is None:failure=failure or 'FAIL_WAIT4_USAGE_UNAVAILABLE'
  if peak is not None and peak>d.CAP:failure=failure or 'FAIL_FINAL_RSS_CAP'
  if life['group_state']!='GROUP_GONE':failure=failure or 'FAIL_OWNED_GROUP_UNCERTAIN'
  process._diagnostic_lifecycle={'wait4_reaps':life['wait4_reaps'],'final_peak_rss_bytes':peak,'rss_cap_bytes':d.CAP,'rss_cap_exceeded':peak is not None and peak>d.CAP,'software_polling_overshoot_possible':True,'group_kill_attempted':life['group_kill_attempted'],'group_kill_sent':life['group_kill_sent'],'group_state':life['group_state'],'kill_error':life.get('kill_error'),'child_reaped':life['wait4_reaps']==1,'error':error}
  _OWNED.pop(id(process),None)
 return process.returncode if process.returncode is not None else -1,{key:bytes(value) for key,value in output.items()},failure
def record_failure(result,phase,exc):
 previous=result.get('status','unknown');result.setdefault('failure_causes',[])
 if len(result['failure_causes'])<16:result['failure_causes'].append({'phase':phase,'error_type':type(exc).__name__,'error':str(exc)[:1500]})
 if previous.startswith('PASS'):result['candidate_status_before_failure']=previous
 result['status']='FAIL_'+phase;result['actual_publish']=False;result['phase_coverage_accepted']=False

def namespace_state(runner,clone,owner,known_files=None):
 path=runner.plain_path(clone);st=path.lstat();t.require(stat.S_ISDIR(st.st_mode) and [st.st_dev,st.st_ino]==list(owner),'Private clone ownership changed')
 count=0
 for folder,names,files in os.walk(path,followlinks=False):
  for name in [*names,*files]:
   child=Path(folder)/name;mode=child.lstat().st_mode;count+=1;t.require(count<=MAX_TREE_ENTRIES and len(str(child.relative_to(path)))<=4096,'Clone namespace bound');t.require(stat.S_ISDIR(mode) or stat.S_ISREG(mode) or stat.S_ISLNK(mode),'Unknown special clone entry retained without opening: '+str(child.relative_to(path)))
   if known_files is not None and not stat.S_ISDIR(mode):
    name=str(child.relative_to(path));t.require(name in known_files,'Unknown clone file retained without opening: '+name)
    if type(known_files) is dict and known_files[name].get('type')=='file':t.require(stat.S_ISREG(mode) and child.lstat().st_size==known_files[name]['bytes'],'Known clone file type/size changed before hashing: '+name)
 # Exact original whole namespace/file/hash guard, bounded before constructing it.
 tree=runner.tree_state(path);t.require(len(tree)<=MAX_TREE_ENTRIES,'Tree state bound');return tree

def sync_own_directories(run):
 for guard in [run]+([run.parent_guard] if hasattr(run,'parent_guard') else []):
  guard.check();fd=os.open(guard.path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_NONBLOCK)
  try:
   st=os.fstat(fd);t.require(stat.S_ISDIR(st.st_mode) and (st.st_dev,st.st_ino)==tuple(guard.identity),'Terminal directory ownership changed');os.fsync(fd);guard.check()
  finally:os.close(fd)

class OwnedTerminal:
 def __init__(self,run,name):
  self.run=run;self.name=name;self.fd=None;self.owner=None;self.fence=None;self.attempted=False
 def reserve(self):
  self.fd=self.run.new_fd(self.name);st=os.fstat(self.fd);t.require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size==0,'New terminal not empty regular');self.owner=(st.st_dev,st.st_ino);self.fence=self.stamp(st);return self
 @staticmethod
 def stamp(st):return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_nlink)
 def check(self,offset,fence=None):
  self.run.check()
  if hasattr(self.run,'parent_guard'):self.run.parent_guard.check()
  a=os.fstat(self.fd);b=(self.run.path/self.name).lstat();t.require(stat.S_ISREG(a.st_mode) and stat.S_ISREG(b.st_mode) and a.st_nlink==b.st_nlink==1 and (a.st_dev,a.st_ino)==self.owner and self.stamp(a)==self.stamp(b) and a.st_size==offset and os.lseek(self.fd,0,os.SEEK_CUR)==offset,'Owned terminal FD/path changed')
  if fence is not None:t.require(self.stamp(a)==fence,'Owned terminal prefix metadata changed')
 def write(self,value):
  t.require(not self.attempted and self.fd is not None,'Repeated/unreserved terminal attempt');self.attempted=True;raw=(json.dumps(value,ensure_ascii=True,indent=2,allow_nan=False)+'\n').encode();t.require(len(raw)<=MAX_TERMINAL,'Terminal record exceeds bound');self.check(0,self.fence);offset=0
  while offset<len(raw):
   self.check(offset,self.fence);count=os.write(self.fd,memoryview(raw)[offset:offset+65536]);t.require(type(count) is int and count>0,'Zero terminal write');offset+=count;self.check(offset);self.fence=self.stamp(os.fstat(self.fd))
  os.fsync(self.fd);self.check(offset,self.fence);h=__import__('hashlib').sha256();at=0
  while at<offset:
   part=os.pread(self.fd,min(65536,offset-at),at);t.require(bool(part),'Terminal prefix truncated');h.update(part);at+=len(part)
  t.require(h.hexdigest()==t.digest(raw),'Terminal retained body differs');self.check(offset,self.fence)
  sync_own_directories(self.run);self.check(offset,self.fence)
  return {'path':str(self.run.path/self.name),'bytes':offset,'sha256':h.hexdigest(),'device':self.owner[0],'inode':self.owner[1]}
 def close(self):
  if self.fd is not None:fd,self.fd=self.fd,None;os.close(fd)

class TerminalSet:
 def __init__(self,run):self.primary=OwnedTerminal(run,'terminal.json');self.emergency=OwnedTerminal(run,'terminal-emergency.json')
 def reserve(self):
  errors=[]
  for obj in (self.primary,self.emergency):
   try:obj.reserve()
   except BaseException as exc:errors.append(type(exc).__name__+': '+str(exc)[:500])
  if not errors:sync_own_directories(self.primary.run)
  t.require(not errors,'Terminal reservation failed: '+'; '.join(errors))
 def publish(self,result):
  # A previous route proof never certifies this new/emergency attempt.
  result.pop('terminal_proof',None);result.pop('terminal_finalized',None);result.pop('terminal_durability_uncertain',None)
  result['record_requires_successful_owned_fd_finalization']=True
  for role,terminal in [('primary',self.primary),('emergency',self.emergency)]:
   try:
    result['terminal_route']=role;proof=terminal.write(result);result['terminal_proof']=proof;result['terminal_finalized']=True;return
   except BaseException as exc:record_failure(result,'terminal_'+role,exc)
  result['terminal_finalized']=False;result['terminal_durability_uncertain']=True
 def close(self,result=None):
  errors=[]
  for obj in (self.primary,self.emergency):
   try:obj.close()
   except BaseException as exc:
    errors.append(str(exc)[:500])
    if result is not None:
     record_failure(result,'terminal_close',exc)
     if self.emergency.fd is not None and not self.emergency.attempted:self.publish(result)
  return errors

def raw_error_evidence(outputs,parse_error=None):
 out={}
 for name,raw in outputs.items():
  t.require(type(name) is str and type(raw) is bytes,'Child evidence must be bounded bytes');prefix=raw[:69632]
  out[name]={'bytes':len(raw),'hashed_bytes':len(prefix),'sha256':t.digest(prefix),'hash_truncated':len(raw)>len(prefix),'excerpt':prefix[:8192].decode('utf-8','replace'),'excerpt_truncated':len(raw)>8192}
  if parse_error is not None:out[name]['parse_error']=parse_error[:1000]
 return out

def bounded_error_json(raw):
 t.require(len(raw)<=65536,'Optional child JSON byte bound');depth=0;string=False;escape=False;containers=0
 # Check structural depth before the recursive stdlib decoder. Ignore brackets
 # inside strings/escapes; malformed syntax still goes through strict parsing.
 for value in raw:
  if string:
   if escape:escape=False
   elif value==92:escape=True
   elif value==34:string=False
  elif value==34:string=True
  elif value in (91,123):depth+=1;containers+=1;t.require(depth<=32 and containers<=4096,'Optional child JSON depth/container bound')
  elif value in (93,125):depth-=1;t.require(depth>=0,'Optional child JSON unmatched close')
 parsed=t.parse(raw);pending=[(parsed,0)];nodes=0
 while pending:
  value,level=pending.pop();nodes+=1;t.require(nodes<=4096 and level<=32,'Optional child JSON shape bound')
  if type(value) is dict:
   t.require(all(type(key) is str for key in value),'Optional child JSON key type');pending.extend((item,level+1) for item in value.values())
  elif type(value) is list:pending.extend((item,level+1) for item in value)
  elif type(value) is float:t.require(math.isfinite(value),'Optional child JSON nonfinite number')
  else:t.require(type(value) in (str,int,bool,type(None)),'Optional child JSON scalar type')
 return parsed

def child_error_evidence(outputs):
 out=raw_error_evidence(outputs)
 if 'stdout' in outputs:
  try:
   parsed=bounded_error_json(outputs['stdout'])
   if type(parsed) is dict:out['stdout']['parsed_bounded_error']=parsed
  except BaseException as exc:out['stdout']['parse_error']=(type(exc).__name__+': '+str(exc))[:1000]
 return out

def descriptor(path,expected_sha=None):
 p,fd,before=_regular_fd(path)
 try:
  h=hashlib.sha256();size=0
  while True:
   block=os.read(fd,1048576)
   if not block:break
   h.update(block);size+=len(block)
  _after_fd(p,fd,before);value=h.hexdigest()
  require(size==before.st_size,'Input size changed')
  if expected_sha is not None:require(value==expected_sha,'Golden input hash mismatch: '+str(p))
  return dict(fields(before),resolved_path=str(p),sha256=value)
 finally:os.close(fd)

def stream_identity(path,expected_sha=None):
 row=descriptor(path,expected_sha)
 return {key:row[key] for key in ('resolved_path','device','inode','bytes','sha256','links')}

def sha(path):return descriptor(path)['sha256']
def read_json(path,expected_sha=None,*,expected_identity=None,unbound=False,limit=64*1024*1024):
 require(type(unbound) is bool,'Unbound-read acknowledgement type')
 require(not unbound or (expected_sha is None and expected_identity is None),'Ambiguous unbound/expected read')
 if expected_identity is not None:
  legacy=FIELDS-{'mtime_ns'}
  require(type(expected_identity) is dict and set(expected_identity) in (legacy,FIELDS),'Expected JSON identity shape')
  require(all(type(expected_identity[k]) is int and expected_identity[k]>=0 for k in set(expected_identity)-{'resolved_path','sha256'}),'Expected JSON identity types')
  pin=expected_identity['sha256'];require(type(pin) is str and len(pin)==64 and all(x in '0123456789abcdef' for x in pin),'Expected JSON identity hash')
  require(expected_identity['links']==1 and type(expected_identity['resolved_path']) is str,'Expected JSON identity path/links')
  require(expected_sha is None or expected_sha==pin,'Conflicting expected JSON hashes')
  p,fd,before=_regular_fd(path)
  try:
   actual=dict(fields(before),resolved_path=str(p))
   require(all(actual[key]==value for key,value in expected_identity.items() if key!='sha256'),'Expected JSON identity changed')
   raw=_read_fd(p,fd,before,pin,limit)
  finally:os.close(fd)
 elif expected_sha is not None:
  raw=read_pinned(path,expected_sha,limit)[0]
 else:
  require(unbound,'Explicit expected JSON pin/identity required')
  raw=read(descriptor(path),limit)
 return parse(raw)


def copy_source(path,output_fd,expected):
 p,fd,before=_regular_fd(path)
 try:
  h=hashlib.sha256()
  while True:
   raw=os.read(fd,1048576)
   if not raw:break
   h.update(raw);offset=0
   while offset<len(raw):
    count=os.write(output_fd,memoryview(raw)[offset:]);require(type(count) is int and count>0,'Zero/invalid private copy write');offset+=count
  _after_fd(p,fd,before);require(h.hexdigest()==expected,'Copy source differs from approved pin')
 finally:os.close(fd)

def terminal_summary(report,report_identity=None):
 # Full metadata is retained in owned report.json. Terminal does not duplicate
 # its24k-entry plan, authority inventories or facet/source payloads.
 keep={'status','actual_publish','publication_intercepted','child_exit_code','parent_elapsed_seconds','parent_wait4_peak_rss_bytes','requested_memory_cap_bytes','watchdog_termination','clone_tree_unchanged','original_inputs_unchanged','changed_inputs','phase','cause','failure_causes','cleanup_outcome','private_clone_removed','private_contents_reclaimed','private_shells_retained','started_utc','completed_utc','lifecycle','child_lifecycle','planned_file_count','planned_utf8_bytes'}
 result={key:value for key,value in report.items() if key in keep}
 result['complete_report']=report_identity
 if report_identity is None and str(result.get('status','')).startswith('PASS'):result['status']='FAIL_complete_report_unavailable'
 return result

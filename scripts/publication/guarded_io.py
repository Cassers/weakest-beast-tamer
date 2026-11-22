"""Streamed backup, held-inode emission, durable bounded journal; no deletion."""
import base64,hashlib,json,os,stat,zlib
from pathlib import Path
CHUNK=262144
RAW_DIRS={'corpus','windows','extractions','batches','worker-progress','supplementary'}
PROTECTED={'manifest.json','windows.json','corpus.sqlite'}
class GuardError(ValueError):pass
def need(ok,why):
 if not ok:raise GuardError(why)
def encode(value):return (json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
def rel(value):
 need(type(value) is str and value and not value.startswith('/') and all(x and x not in {'.','..'} for x in value.split('/')),'Noncanonical relative path')
 need(Path(value).as_posix()==value,'Noncanonical spelling');value.encode('utf-8');return value
def plain(path):
 path=Path(path).absolute();need(path.resolve()==path,'Resolved path alias')
 for p in [path,*path.parents]:need(not p.is_symlink(),'Symlink path or ancestor')
 return path

def journal_stamp(st):return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_nlink)
def meta(st):return {'device':st.st_dev,'inode':st.st_ino,'bytes':st.st_size,'mtime_ns':st.st_mtime_ns,'links':st.st_nlink}
def fd_digest(fd,limit=None):
 h=hashlib.sha256();off=0
 while limit is None or off<limit:
  raw=os.pread(fd,1048576 if limit is None else min(1048576,limit-off),off)
  if not raw:break
  h.update(raw);off+=len(raw)
 return h.hexdigest(),off

def identity(path,expected=None,single=False):
 path=plain(path);before=path.lstat();need(stat.S_ISREG(before.st_mode),'Not regular')
 if single:need(before.st_nlink==1,'Hardlinked mutation target')
 fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
 try:
  a=os.fstat(fd);need(meta(a)==meta(before),'File changed before open');digest,size=fd_digest(fd);after=os.fstat(fd)
  need(meta(a)==meta(after)==meta(path.lstat()),'File changed while hashing')
  need(expected is None or digest==expected,'Expected file hash mismatch')
  return {**meta(a),'sha256':digest,'resolved_path':str(path)}
 finally:os.close(fd)
def verify(path,want):need(identity(path,want['sha256'],single=want.get('links')==1)==want,'Frozen file identity changed')
def capture_fd(fd,path,pin):
 a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and a.st_nlink==1,'Held file not singly linked regular');digest,size=fd_digest(fd)
 need(digest==pin and size==a.st_size and meta(a)==meta(os.fstat(fd))==meta(Path(path).lstat()),'Held bytes/path changed')
 return {**meta(a),'sha256':pin,'resolved_path':str(Path(path).absolute())}
def write_all(fd,raw):
 view=memoryview(raw)
 while view:
  n=os.write(fd,view);need(n>0,'Short zero-byte write');view=view[n:]
def bounded_chunks(blocks):
 for block in blocks:
  need(type(block) is bytes and len(block)<=1048576,'Write block not bounded immutable bytes')
  if not block:yield b''
  for index in range(0,len(block),CHUNK):yield block[index:index+CHUNK]

class OwnedDir:
 def __init__(self,path,expected=None):
  self.path=plain(path);self.fd=os.open(self.path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
  try:
   st=os.fstat(self.fd);self.owner=[st.st_dev,st.st_ino];need(expected is None or self.owner==expected,'Owned container identity mismatch');self.check()
  except BaseException:self.close();raise
 def check(self):
  st=plain(self.path).stat();need(stat.S_ISDIR(st.st_mode) and [st.st_dev,st.st_ino]==self.owner,'Owned container changed')
 def new_fd(self,name):
  need(Path(name).name==name and name not in {'.','..'},'Unsafe owned leaf');self.check();return os.open(name,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=self.fd)
 def close(self):
  if self.fd is not None:
   fd,self.fd=self.fd,None;os.close(fd)

def new_file(path,raw,parent=None):
 path=plain(path);need(not path.exists(),'New owned path already exists');fd=parent.new_fd(path.name) if parent is not None else os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:write_all(fd,raw);os.fsync(fd);bound=capture_fd(fd,path,hashlib.sha256(raw).hexdigest())
 finally:os.close(fd)
 if parent is not None:parent.check();os.fsync(parent.fd)
 verify(path,bound);return bound

def generated(root):
 atlas=plain(Path(root)/'atlas');out={};dirs={};folded={}
 if not atlas.exists():return out,dirs
 for folder,names,files in os.walk(atlas,followlinks=False):
  folder=plain(folder);relative=folder.relative_to(root).as_posix();dirs[relative]=[folder.stat().st_dev,folder.stat().st_ino]
  for name in list(names):
   p=folder/name;need(not p.is_symlink(),'Symlink generated directory')
   if folder==atlas and name in RAW_DIRS:names.remove(name)
  for name in files:
   p=folder/name;relative=p.relative_to(root).as_posix()
   if folder==atlas and name in PROTECTED:continue
   need(not p.is_symlink(),'Symlink generated entry')
   if p.suffix.casefold() in {'.md','.json'}:
    key=relative.casefold();need(key not in folded,'Casefold baseline output collision');folded[key]=relative;out[relative]=identity(p,single=True)
 return out,dirs

def source_check(inputs):
 for path,want in inputs.items():verify(path,want)

def stream_backup(source,target,want,parent=None):
 verify(source,want);target=plain(target);fd=parent.new_fd(target.name) if parent is not None else os.open(target,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);h=hashlib.sha256()
 try:
  src=os.open(source,os.O_RDONLY|os.O_NOFOLLOW)
  try:
   need(meta(os.fstat(src))=={k:want[k] for k in meta(os.fstat(src))},'Backup source identity changed')
   while True:
    raw=os.read(src,1048576)
    if not raw:break
    h.update(raw);write_all(fd,raw)
  finally:os.close(src)
  need(h.hexdigest()==want['sha256'],'Backup differs from frozen baseline');os.fsync(fd);bound=capture_fd(fd,target,want['sha256'])
 finally:os.close(fd)
 verify(source,want);verify(target,bound);return bound

class Journal:
 def __init__(self,path,nonce,initial=None,parent=None):
  self.path=plain(path);self.nonce=nonce;self.chain='0'*64;self.sequence=0;self.hash=hashlib.sha256()
  if initial is None:self.fd=parent.new_fd(self.path.name) if parent is not None else os.open(self.path,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
  else:
   verify(self.path,initial);self.fd=os.open(self.path,os.O_RDWR|os.O_APPEND|os.O_NOFOLLOW)
   try:
    for row in self.rows(self.path,nonce):self.chain=row['row_sha256'];self.sequence+=1
    with self.path.open('rb') as f:
     for raw in iter(lambda:f.read(1048576),b''):self.hash.update(raw)
    verify(self.path,initial)
   except BaseException:self.close();raise
  self.inode=[os.fstat(self.fd).st_dev,os.fstat(self.fd).st_ino];self.offset=os.fstat(self.fd).st_size;self.fence=journal_stamp(os.fstat(self.fd));self.check()
 def check(self):
  a=os.fstat(self.fd);b=self.path.lstat();need(stat.S_ISREG(b.st_mode) and b.st_nlink==1 and [b.st_dev,b.st_ino]==self.inode and meta(a)==meta(b) and a.st_size==self.offset and journal_stamp(a)==self.fence,'Journal path/FD/size/retained metadata changed')
 def add(self,kind,**fields):
  self.check();body={'sequence':self.sequence,'nonce':self.nonce,'previous':self.chain,'kind':kind,**fields};body_raw=json.dumps(body,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode();row={**body,'row_sha256':hashlib.sha256(body_raw).hexdigest()};raw=(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n').encode();need(len(raw)<=1048576,'Journal item exceeds bound')
  write_all(self.fd,raw);os.fsync(self.fd);need(os.pread(self.fd,len(raw),self.offset)==raw,'Journal appended bytes differ');self.offset+=len(raw);self.hash.update(raw);self.chain=row['row_sha256'];self.sequence+=1;self.fence=journal_stamp(os.fstat(self.fd));self.check();return row
 def verify_prefix(self):
  """Compare retained expected bytes/chain; never adopt current disk content."""
  self.check();digest,size=fd_digest(self.fd);need(size==self.offset and digest==self.hash.hexdigest(),'Retained journal prefix hash differs')
  count=0;chain='0'*64
  for row in self.rows(self.path,self.nonce):count+=1;chain=row['row_sha256']
  need(count==self.sequence and chain==self.chain,'Retained journal chain differs');self.check();return digest
 def close(self):
  if self.fd is not None:
   fd,self.fd=self.fd,None;os.close(fd)
 @staticmethod
 def rows(path,nonce):
  chain='0'*64
  with Path(path).open('rb') as f:
   for index,line in enumerate(f):
    need(len(line)<=1048576 and line.endswith(b'\n'),'Uncertain journal tail');row=json.loads(line);pin=row.pop('row_sha256');raw=json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode();need(row['sequence']==index and row['nonce']==nonce and row['previous']==chain and hashlib.sha256(raw).hexdigest()==pin,'Journal chain/nonce mismatch');row['row_sha256']=pin;chain=pin;yield row

IDENTITY_FIELDS=frozenset({'device','inode','bytes','mtime_ns','links','sha256','resolved_path'})
class FrozenIdentity(dict):
 """JSON-compatible read-only identity value; shared only after exact equality.

 Reviewed code uses Mapping reads/equality. Explicit base-class mutation or
 arbitrary native/object introspection is outside this cooperative code boundary.
 """
 __slots__=()
 def __new__(cls,items=()):
  value=dict.__new__(cls);dict.update(value,items);return value
 def __init__(self,items=()):pass
 def _readonly(self,*args,**kwargs):raise TypeError('Frozen file identity')
 __setitem__=__delitem__=clear=pop=popitem=setdefault=update=__ior__=_readonly

def compact_prepared_metadata(data):
 """Lossless in-memory sharing only; no source/durable bytes or keys removed.

 Only immutable strings/integers and complete flat file identities are shared.
 All other mutable containers stay distinct. Pools die before returning.
 """
 strings={};integers={};identities={}
 def share(value):
  kind=type(value)
  if kind is str:return strings.setdefault(value,value)
  if kind is int:return integers.setdefault(value,value)
  if kind is list:return [share(item) for item in value]
  if kind is dict:
   items=[(share(key),share(item)) for key,item in value.items()]
   if set(value)==IDENTITY_FIELDS and all(type(item) in (str,int,bool,type(None)) for key,item in items):
    key=tuple((name,type(item),item) for name,item in items)
    if key not in identities:identities[key]=FrozenIdentity(items)
    return identities[key]
   return dict(items)
  return value
 try:return share(data)
 finally:
  # Recursive closure cells must not keep the temporary canonical pools alive.
  strings.clear();integers.clear();identities.clear()

class Session:
 """Private transaction primitive. Public root gate lives in publication_runner."""
 @classmethod
 def prepare(cls,root,run,targets,inputs,nonce):
  root=plain(root);run=plain(run);need(not run.exists(),'Run must be newly owned');source_check(inputs)
  output,dirs=generated(root);baseline=dict(output)
  for target,want in targets.items():
   path=root/rel(target)
   if want is None:need(not path.exists() and not path.is_symlink(),'Absent activation path appeared')
   else:verify(path,want)
   baseline[target]=want
  run.mkdir(mode=0o700);run_guard=backup_guard=quarantine_guard=journal=None
  try:
   run_guard=OwnedDir(run);os.mkdir('backup',0o700,dir_fd=run_guard.fd);os.mkdir('quarantine',0o700,dir_fd=run_guard.fd);backup_guard=OwnedDir(run/'backup');quarantine_guard=OwnedDir(run/'quarantine')
   backups={}
   for index,(name,want) in enumerate(sorted(baseline.items())):
    if want is not None:
     path=run/'backup'/f'{index:06}.bin';backups[name]=stream_backup(root/name,path,want,backup_guard)
   source_check(inputs);again,_=generated(root);need(again==output,'Baseline outputs changed during streamed backup')
   for name,want in baseline.items():
    if want is None:need(not(root/name).exists() and not(root/name).is_symlink(),'Absent path changed during backup')
    else:verify(root/name,want)
    for parent in (root/name).parents:
     if parent==root.parent:break
     if parent.exists():dirs[parent.relative_to(root).as_posix() if parent!=root else '.']=[parent.stat().st_dev,parent.stat().st_ino]
   document={'schema_version':1,'root':str(root),'run':str(run),'nonce':nonce,'run_identity':run_guard.owner,'backup_identity':backup_guard.owner,'quarantine_identity':quarantine_guard.owner,'baseline':baseline,'baseline_outputs':output,'directories':dirs,'backups':backups,'inputs':inputs}
   state_pin=new_file(run/'baseline.json',encode(document),run_guard);journal=Journal(run/'writes.jsonl',nonce,parent=run_guard);journal.add('backup_complete',baseline_sha256=state_pin['sha256'],backups=len(backups),source_coverage_added=0);journal_pin=identity(journal.path,single=True)
   document['state_pin']=state_pin;document['journal_pin']=journal_pin;new_file(run/'prepared.json',encode(document),run_guard);os.fsync(backup_guard.fd);os.fsync(quarantine_guard.fd);os.fsync(run_guard.fd);prepared_pin=identity(run/'prepared.json')['sha256']
  finally:
   close_error=None
   for handle in (journal,quarantine_guard,backup_guard,run_guard):
    if handle is not None:
     try:handle.close()
     except BaseException as exc:
      if close_error is None:close_error=exc
   if close_error is not None:raise close_error
  return cls.open(run,prepared_pin)
 @classmethod
 def open(cls,run,pin,journal_sha256=None):
  run=plain(run);bound=identity(run/'prepared.json',pin,single=True);raw=(run/'prepared.json').read_bytes();need(hashlib.sha256(raw).hexdigest()==pin,'Prepared state changed before parse');verify(run/'prepared.json',bound);data=json.loads(raw);del raw;verify(run/'baseline.json',data['state_pin']);data=compact_prepared_metadata(data)
  self=cls();self.run_guard=self.backup_guard=self.quarantine_guard=self.journal=None
  try:
   self.root=Path(data['root']);self.run=run;self.data=data;self.prepared_identity=bound;self.run_guard=OwnedDir(run,data['run_identity']);self.backup_guard=OwnedDir(run/'backup',data['backup_identity']);self.quarantine_guard=OwnedDir(run/'quarantine',data['quarantine_identity']);self.current=dict(data['baseline']);self.plan=None;journal_pin=data['journal_pin']
   if journal_sha256 is not None:
    fresh=identity(run/'writes.jsonl',journal_sha256,single=True);need([fresh['device'],fresh['inode']]==[journal_pin['device'],journal_pin['inode']],'Recovery journal inode changed');journal_pin=fresh
   self.journal=Journal(run/'writes.jsonl',data['nonce'],journal_pin);self.dirs=dict(data['directories']);self.active=None
   for row in Journal.rows(self.journal.path,data['nonce']):
    if row['kind']=='open_intent' and row.get('baseline') is None:self.current.setdefault(rel(row['path']),None)
    elif row['kind']=='mkdir_owned':self.dirs[row['path']]=row['inode']
    elif row['kind']=='write_intent':self.active={'intent':row,'chunk':None}
    elif row['kind']=='chunk_intent':self.active['chunk']=row
    elif row['kind'] in {'write_verified','partial_owned_proved'}:self.current[row['path']]=row['identity'];self.active=None
    elif row['kind']=='quarantine_verified':self.current[row['path']]=None
   self.verify_backups();self.journal.verify_prefix();return self
  except BaseException:
   self.close();raise
 def verify_original_backup(self,name):
  original=self.data['baseline'].get(name)
  if original is None:return
  need(name in self.data['backups'],'Original target backup missing from frozen state');backup=self.data['backups'][name];path=Path(backup['resolved_path'])
  need(path.parent==self.run/'backup' and backup['sha256']==original['sha256'] and backup['bytes']==original['bytes'] and backup['links']==1,'Invalid original backup authority')
  self.backup_guard.check();verify(path,backup)
 def verify_backups(self):
  self.run_guard.check();self.backup_guard.check();self.quarantine_guard.check()
  need(set(self.data['backups'])=={n for n,b in self.data['baseline'].items() if b is not None},'Frozen original backup coverage differs')
  for name in self.data['backups']:self.verify_original_backup(name)
 def evidence_digest(self):
  self.verify_backups();source_check(self.data['inputs']);return self.journal.verify_prefix()
 def boundary(self):
  self.evidence_digest()
  for name,want in self.current.items():
   path=self.root/name
   if want is None:need(not path.exists() and not path.is_symlink(),'Absent destination appeared')
   else:verify(path,want)
 def parent_fd(self,name):
  parts=rel(name).split('/');fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);walk=[]
  try:
   need([os.fstat(fd).st_dev,os.fstat(fd).st_ino]==self.dirs['.'],'Root directory changed')
   for component in parts[:-1]:
    walk.append(component);key='/'.join(walk);path=self.root/key
    if key not in self.dirs:
     need(not any(k.casefold()==key.casefold() for k in self.dirs),'Casefold destination ancestor alias')
     need(not path.exists() and not path.is_symlink(),'Unknown destination parent');self.journal.add('mkdir_intent',path=key);self.journal.check();os.mkdir(component,0o700,dir_fd=fd)
     st=path.stat();self.dirs[key]=[st.st_dev,st.st_ino];self.journal.add('mkdir_owned',path=key,inode=self.dirs[key])
    child=os.open(component,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd);st=os.fstat(child);need([st.st_dev,st.st_ino]==self.dirs[key] and not path.is_symlink() and [path.stat().st_dev,path.stat().st_ino]==self.dirs[key],'Destination ancestor changed');os.close(fd);fd=child
   return fd,parts[-1]
  except BaseException:os.close(fd);raise
 def set_plan(self,plan):
  need(self.plan is None and type(plan) is list and plan,'Empty or repeated actual publication plan');folded=set();byname={}
  input_names={str(plain(p)).casefold() for p in self.data['inputs']};input_ancestors={str(a).casefold() for p in self.data['inputs'] for a in Path(p).parents};input_inodes={(d['device'],d['inode']) for d in self.data['inputs'].values()}
  for row in plan:
   need(type(row) is dict and set(row)=={'path','sha256','utf8_bytes'},'Unexpected actual-plan row schema');name=rel(row['path']);parts=Path(name).parts
   need(parts[0]=='atlas' and len(parts)>1 and parts[1] not in RAW_DIRS|PROTECTED and Path(name).suffix in {'.md','.json'},'Wrong publication destination role')
   need(type(row['sha256']) is str and len(row['sha256'])==64 and all(c in '0123456789abcdef' for c in row['sha256']) and type(row['utf8_bytes']) is int and row['utf8_bytes']>=0,'Bad intended output hash/size')
   dest=self.root/name;need(str(dest).casefold() not in input_names|input_ancestors and not any(str(a).casefold() in input_names for a in dest.parents),'Output/input path or ancestor collision')
   if dest.exists():need((dest.stat().st_dev,dest.stat().st_ino) not in input_inodes,'Output/input same-file collision')
   need(name.casefold() not in folded and not any(k.casefold()==name.casefold() and k!=name for k in self.current),'Casefold plan collision');folded.add(name.casefold());need(name not in byname,'Duplicate plan path');byname[name]=row
   if name not in self.current:need(not(self.root/name).exists() and not(self.root/name).is_symlink(),'New plan target not initially absent');self.current[name]=None
  # Existing namespace has not acquired unplanned generated files.
  actual,_=generated(self.root);need(set(actual)==set(self.data['baseline_outputs']),'Baseline output namespace changed before first emit')
  self.boundary();self.plan=byname;self.journal.add('actual_plan',files=len(plan),sha256=hashlib.sha256(encode(plan)).hexdigest());new_file(self.run/'actual-plan.json',encode(plan),self.run_guard)
 def emit(self,name,chunks,pin,size,role):
  name=rel(name);need(name in self.current,'Unreserved mutation target')
  if role=='output':need(self.plan is not None and self.plan[name]['sha256']==pin and self.plan[name]['utf8_bytes']==size,'Output not in actual intended plan')
  self.verify_original_backup(name);self.journal.check()
  wanted=self.current[name];path=self.root/name
  if wanted is None:need(not path.exists() and not path.is_symlink(),'Absent target appeared')
  else:verify(path,wanted)
  parent,leaf=self.parent_fd(name);fd=None;intent=None;prefix=hashlib.sha256();offset=0
  try:
   self.journal.add('open_intent',path=name,role=role,baseline=wanted,intended_sha256=pin,intended_bytes=size)
   fd=os.open(leaf,os.O_RDWR|os.O_NOFOLLOW|(os.O_CREAT|os.O_EXCL if wanted is None else 0),0o600,dir_fd=parent);a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and a.st_nlink==1,'Mutation FD type/hardlink')
   if wanted is not None:need(capture_fd(fd,path,wanted['sha256'])==wanted,'Opened baseline FD changed')
   owner=[a.st_dev,a.st_ino];intent=self.journal.add('write_intent',path=name,role=role,owner=owner,intended_sha256=pin,intended_bytes=size);self.active={'intent':intent,'chunk':None}
   self.journal.check();os.ftruncate(fd,0);os.fsync(fd)
   for raw in bounded_chunks(chunks):
    need(type(raw) is bytes and len(raw)<=1048576,'Write chunk not bounded bytes');compressed=base64.b64encode(zlib.compress(raw)).decode();chunk_row=self.journal.add('chunk_intent',path=name,owner=owner,offset=offset,prefix_sha256=prefix.hexdigest(),chunk_bytes=len(raw),chunk_sha256=hashlib.sha256(raw).hexdigest(),chunk_zlib_b64=compressed);self.active['chunk']=chunk_row
    st=path.lstat();need(stat.S_ISREG(st.st_mode) and [st.st_dev,st.st_ino]==owner and st.st_nlink==1,'Foreign replacement before write')
    self.journal.check();write_all(fd,raw);os.fsync(fd);need(os.pread(fd,len(raw),offset)==raw,'Written chunk differs');prefix.update(raw);offset+=len(raw)
    st=path.lstat();need(stat.S_ISREG(st.st_mode) and [st.st_dev,st.st_ino]==owner and st.st_nlink==1,'Foreign replacement after write');self.journal.add('chunk_verified',path=name,owner=owner,bytes=offset,sha256=prefix.hexdigest())
   need(offset==size and prefix.hexdigest()==pin,'Intended stream digest/size differs');bound=capture_fd(fd,path,pin)
  finally:
   close_error=None
   for held in (fd,parent):
    if held is not None:
     try:os.close(held)
     except BaseException as exc:
      if close_error is None:close_error=exc
   if close_error is not None:raise close_error
  verify(path,bound);self.journal.add('write_verified',path=name,role=role,identity=bound);self.current[name]=bound;self.active=None;return bound
 def emit_bytes(self,name,raw,pin,role):return self.emit(name,(raw[i:i+CHUNK] for i in range(0,len(raw),CHUNK)),pin,len(raw),role)
 def recover_partial(self):
  if self.active is None:return
  row=self.active['intent'];name=rel(row['path']);path=self.root/name;owner=row['owner'];fd=os.open(plain(path),os.O_RDONLY|os.O_NOFOLLOW)
  try:
   a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and a.st_nlink==1 and [a.st_dev,a.st_ino]==owner,'Partial destination foreign inode')
   baseline=self.data['baseline'].get(name)
   if baseline is not None and a.st_size==baseline['bytes'] and fd_digest(fd)[0]==baseline['sha256']:pass
   elif self.active['chunk'] is None:need(a.st_size==0,'Unproven partial before first chunk')
   else:
    chunk=self.active['chunk'];need(chunk['owner']==owner and chunk['path']==name and type(chunk['chunk_bytes']) is int and 0<=chunk['chunk_bytes']<=1048576,'Bad partial chunk authority')
    compressed=base64.b64decode(chunk['chunk_zlib_b64'],validate=True);dec=zlib.decompressobj();raw=dec.decompress(compressed,chunk['chunk_bytes']+1)
    need(dec.eof and not dec.unused_data and not dec.unconsumed_tail and len(raw)==chunk['chunk_bytes'] and hashlib.sha256(raw).hexdigest()==chunk['chunk_sha256'],'Corrupt intended chunk authority')
    offset=chunk['offset'];need(type(offset) is int and 0<=offset<=a.st_size<=offset+len(raw),'Partial size outside journaled intent')
    need(fd_digest(fd,offset)==(chunk['prefix_sha256'],offset) and os.pread(fd,a.st_size-offset,offset)==raw[:a.st_size-offset],'Partial bytes differ from original intended prefix')
   digest=fd_digest(fd)[0];bound=capture_fd(fd,path,digest)
  finally:os.close(fd)
  self.current[name]=bound;self.journal.add('partial_owned_proved',path=name,identity=bound);self.active=None
 def rollback(self):
  # No current path/hash is adopted without source-bound journal ownership proof.
  self.journal.verify_prefix();restored=[];quarantined=[];failures=[]
  try:self.verify_backups()
  except (OSError,ValueError,KeyError) as exc:
   failures.append({'path':'<original-backups>','error':str(exc)});self.journal.add('rollback_terminal',restored=restored,quarantined=quarantined,failures=failures,shells_retained=True)
   return {'status':'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED','restored':restored,'quarantined':quarantined,'failures':failures,'shells_retained':True,'no_deletion':True}
  self.recover_partial()
  for name,current in reversed(list(self.current.items())):
   original=self.data['baseline'].get(name)
   if current is None:
    path=self.root/name
    if path.exists() or path.is_symlink():failures.append({'path':name,'error':'Reserved absent destination is present without durable ownership proof; retained'})
    continue
   try:
    path=self.root/name;verify(path,current)
    if current==original:continue
    if original is not None:
     backup=self.data['backups'][name];backup_path=Path(backup['resolved_path']);verify(backup_path,backup)
     def chunks():
      with backup_path.open('rb') as f:
       for raw in iter(lambda:f.read(CHUNK),b''):yield raw
     self.emit(name,chunks(),original['sha256'],original['bytes'],'rollback');verify(backup_path,backup);restored.append(name)
    else:
     fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW);quarantine=self.run/'quarantine'/('owned-'+str(self.journal.sequence))
     try:
      capture_fd(fd,path,current['sha256']);need(not quarantine.exists() and not quarantine.is_symlink(),'Quarantine collision');self.quarantine_guard.check();self.journal.add('quarantine_intent',path=name,destination=str(quarantine),identity=current);self.journal.check();capture_fd(fd,path,current['sha256']);self.quarantine_guard.check();need(not quarantine.exists() and not quarantine.is_symlink(),'Late quarantine destination collision');os.rename(path,quarantine.name,dst_dir_fd=self.quarantine_guard.fd);bound=capture_fd(fd,quarantine,current['sha256']);need(not path.exists() and not path.is_symlink(),'Foreign object appeared at quarantined path');self.journal.add('quarantine_verified',path=name,identity=bound);quarantined.append(name);self.current[name]=None
     finally:os.close(fd)
   except (OSError,ValueError,KeyError) as exc:failures.append({'path':name,'error':str(exc)})
  self.verify_backups();self.journal.verify_prefix()
  # Remembered dictionaries alone never establish the final live target state.
  for name,current in self.current.items():
   path=self.root/name;original=self.data['baseline'].get(name)
   try:
    if current is None:need(not path.exists() and not path.is_symlink(),'Present unproven reserved destination; retained')
    else:
     verify(path,current)
     need(original is not None and current['sha256']==original['sha256'] and current['bytes']==original['bytes'],'Known target has not returned to original bytes/absence; retained')
   except (OSError,ValueError,KeyError) as exc:
    if not any(f['path']==name for f in failures):failures.append({'path':name,'error':str(exc)})
  self.journal.add('rollback_terminal',restored=restored,quarantined=quarantined,failures=failures,shells_retained=True);self.evidence_digest()
  return {'status':'ROLLBACK_COMPLETE_BYTES' if not failures else 'ROLLBACK_PARTIAL_UNCERTAIN_RETAINED','restored':restored,'quarantined':quarantined,'failures':failures,'shells_retained':True,'no_deletion':True}
 def close(self):
  close_error=None
  for handle in (self.journal,self.quarantine_guard,self.backup_guard,self.run_guard):
   if handle is not None:
    try:handle.close()
    except BaseException as exc:
     if close_error is None:close_error=exc
  if close_error is not None:raise close_error

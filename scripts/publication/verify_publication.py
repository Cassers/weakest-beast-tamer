"""Read-only actual-root partial-publication verifier. No renderer.main call.

Only verify() establishes the genuine-engine trust boundary. Internal functions
support bounded fixtures; a supplied map/validated flag is never public authority.
"""
from __future__ import annotations
from collections.abc import Mapping
import collections, contextlib, contextvars, hashlib, html, json, os, re, stat, sys, tempfile, types
from pathlib import Path
import view_invariants as checks
import primary_views

ENGINE='c03b2c08b3deed08a6412994df4be5c7b5065bb27681abf886324ada8eb72253'
RENDERER='f837d5a6dbf4c4caa8528e9ba47946ac6162c8333f7e49fb1317e4c7ea4c66f2'
DISPLAY='3ea0ebc438d0ee633844d4edd9013189b074882a40b06c173dc968fef4f91ba4'
LEDGER='fce29adf87dd5f594fd7c3d396f3c9b8c4e074158b4c7e2324db2a7b4cffa2a6'
SNAPSHOT='2742da52979aa9f742921ac271c5953da9277facbcda00f1b95919dbe90398ac'
CODE={'engine':ENGINE,'renderer':RENDERER,'display':DISPLAY}
CONFIGS={'render':'active-render.json','display':'active-display.json','review_context':'active-review-context.json','facets':'active-editorial-facets.json'}
REAL_ROOT=Path('/Users/sergio/projects/weakest-beast-tamer')
COLLECTIONS=('claims','utterances','chronology','scenes')
DIRECTORIES={'character':'personajes','creature_individual':'personajes','species':'bestiario','place':'lugares','group':'grupos','object':'objetos'}
EXPECTED={'accepted_decisions':1326,'scoped_corrections':10,'recognition_annotations':10,'editorial_facets_enabled':True,'claims':19420,'utterances':29750,'events':3104,'scenes':1996,'reviewed_owned_segments':103270,'reviewed_extraction_windows':522,'editorial_overlays':136,'record_context_links':370}

class VerificationError(ValueError):pass

def require(ok,message):
    if not ok:raise VerificationError(message)

def unique(pairs):
    result={}
    for key,value in pairs:
        require(key not in result,'Duplicate JSON key: '+str(key));result[key]=value
    return result

DECODER=json.JSONDecoder(object_pairs_hook=unique,parse_constant=lambda x: (_ for _ in ()).throw(VerificationError('Nonfinite JSON')))

def parse(raw):
    value=DECODER.decode(raw.decode('utf-8') if isinstance(raw,bytes) else raw)
    checks.canonical_digest(value) # strict actual Unicode, including keys
    return value

def sha_file(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1048576),b''):digest.update(chunk)
    return digest.hexdigest()

class Pins:
    """Stable file identity/hash inventory; expected hashes never self-refresh."""
    def __init__(self):self.files={}
    def capture(self,path,expected=None):
        path=Path(os.path.abspath(path));require(path.resolve()==path,'Aliased file path: '+str(path))
        for parent in [path,*path.parents]:require(not parent.is_symlink(),'Symlink input: '+str(path))
        before=path.stat();require(stat.S_ISREG(before.st_mode),'Not regular file: '+str(path));digest=sha_file(path);after=path.stat()
        identity=(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,digest)
        require(identity[:4]==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns),'Changed during read: '+str(path))
        if expected is not None:require(type(expected) is str and re.fullmatch('[0-9a-f]{64}',expected) and digest==expected,'Authority hash mismatch: '+str(path))
        require(path not in self.files or self.files[path]==identity,'Previously consumed file changed: '+str(path));self.files[path]=identity;return path
    def bytes(self,path,expected):
        path=self.capture(path,expected);raw=path.read_bytes();require(hashlib.sha256(raw).hexdigest()==expected,'Changed before parse: '+str(path));return raw
    def json(self,path,expected):return parse(self.bytes(path,expected))
    def verify(self):
        for path,identity in list(self.files.items()):self.capture(path,identity[-1])
    def report_destination(self,path,atlas):
        path=Path(os.path.abspath(path));require(not path.exists() and not path.is_symlink(),'Report must be a new file')
        require(path.parent.is_dir() and path.parent.resolve()==path.parent,'Report parent missing/aliased')
        require(not path.is_relative_to(atlas),'Report cannot be in atlas')
        require(path.name.casefold() not in {'verificacion del atlas.json','verificación del atlas.json'},'Forbidden final-atlas report')
        for parent in path.parents:require(not parent.is_symlink(),'Report symlink ancestor')
        for source in self.files:
            a,b=str(path).casefold(),str(source).casefold()
            require(a!=b and not a.startswith(b+os.sep) and not b.startswith(a+os.sep),'Report/input collision')
        return path

class JSONItems:
    """Incremental top-level object children: array items/map entries/scalars.

    One nested record/route/metadata value is decoded at a time. No whole
    datos/presentacion/reconciliation JSON tree is retained. Bound is per item.
    """
    def __init__(self,path,chunk=65536,max_item=33554432,root_array=False):self.path=Path(path);self.chunk=chunk;self.max_item=max_item;self.root_array=root_array
    def __iter__(self):
        with self.path.open(encoding='utf-8') as original:
            stream=ArrayObjectStream(original) if self.root_array else original
            buffer='';pos=0;eof=False
            def fill():
                nonlocal buffer,pos,eof
                buffer=buffer[pos:];pos=0;more=stream.read(self.chunk);buffer+=more;eof=not more
            def whitespace():
                nonlocal pos
                while True:
                    while pos<len(buffer) and buffer[pos] in ' \t\r\n':pos+=1
                    if pos<len(buffer) or eof:return
                    fill()
            def token(value):
                nonlocal pos
                whitespace();require(buffer[pos:pos+1]==value,'Malformed JSON delimiter in '+str(self.path));pos+=1
            def decode():
                nonlocal pos
                whitespace()
                while True:
                    try:
                        value,end=DECODER.raw_decode(buffer,pos)
                        if end==len(buffer) and not eof:fill();continue
                        if end<len(buffer) and buffer[end] not in ',]}: \t\r\n':
                            require(not eof and len(buffer)-pos<=self.max_item,'Invalid JSON token');fill();continue
                        require(end-pos<=self.max_item,'Oversized JSON item')
                        pos=end;checks.canonical_digest(value);return value
                    except json.JSONDecodeError:
                        require(not eof and len(buffer)-pos<=self.max_item,'Invalid/oversized JSON item in '+str(self.path));fill()
            fill();token('{');seen=set();whitespace()
            if buffer[pos:pos+1]=='}':pos+=1
            else:
                while True:
                    key=decode();require(type(key) is str and key not in seen,'Duplicate/invalid top key');seen.add(key);token(':');whitespace();kind=buffer[pos:pos+1]
                    if kind in '[{':
                        token(kind);closing=']' if kind=='[' else '}';index=0;subseen=set();whitespace()
                        if buffer[pos:pos+1]!=closing:
                            while True:
                                itemkey=index if kind=='[' else decode()
                                if kind=='{':require(type(itemkey) is str and itemkey not in subseen,'Duplicate map entry');subseen.add(itemkey);token(':')
                                yield key,'array' if kind=='[' else 'map',itemkey,decode();index+=1;whitespace()
                                if buffer[pos:pos+1]==closing:break
                                token(',')
                        token(closing);yield key,'end',None,kind
                    else:yield key,'scalar',None,decode()
                    whitespace()
                    if buffer[pos:pos+1]=='}':pos+=1;break
                    token(',')
            whitespace();require(pos==len(buffer) and eof,'Trailing or truncated JSON')

class ArrayObjectStream:
    """Virtual object envelope for a disk root-array; no copying/spooling."""
    def __init__(self,stream):self.stream=stream;self.prefix='{"items":';self.done=False
    def read(self,n):
        value=self.prefix[:n];self.prefix=self.prefix[n:]
        if len(value)<n and not self.done:
            more=self.stream.read(n-len(value));value+=more
            if not more:self.done=True;value+='}'
        return value

class DiskFiles(Mapping):
    """Read one actual file per lookup; at most one text cache, lazy items."""
    def __init__(self,root,paths,pins):self.root=Path(root);self.paths=dict.fromkeys(sorted(paths));self.pins=pins;self.cache=None
    def __len__(self):return len(self.paths)
    def __iter__(self):return iter(self.paths)
    def __contains__(self,path):return path in self.paths
    def __getitem__(self,path):
        require(path in self.paths,'Missing generated file: '+str(path));self.pins.capture(path)
        if self.cache is not None and self.cache[0]==path:return self.cache[1]
        self.cache=None;value=path.read_text(encoding='utf-8');value.encode('utf-8');self.cache=(path,value);return value

_READ_ONLY=contextvars.ContextVar('actual_verifier_read_only',default=False)
def _audit(event,args):
    if not _READ_ONLY.get():return
    write=event=='open' and ((isinstance(args[1],str) and any(c in args[1] for c in 'wax+')) or (isinstance(args[2],int) and args[2]&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND)))
    require(not write and event not in {'os.remove','os.rename','os.rmdir','os.mkdir','os.link','os.symlink','os.chmod','os.chown','os.utime','os.truncate','os.ftruncate','os.system','os.fork','os.forkpty','os.exec','os.posix_spawn','subprocess.Popen','sqlite3.connect'} and not event.startswith(('socket.','ctypes.')),'Read-only verifier denied '+event)
sys.addaudithook(_audit)

@contextlib.contextmanager
def read_only():
    token=_READ_ONLY.set(True);old=sys.dont_write_bytecode;sys.dont_write_bytecode=True
    try:yield
    finally:sys.dont_write_bytecode=old;_READ_ONLY.reset(token)

def descriptor(root,value):
    require(type(value) is dict and set(value)=={'path','sha256'},'Unknown authority descriptor')
    require(type(value['path']) is str and value['path'] and not Path(value['path']).is_absolute(),'Authority must be project-relative')
    parts=value['path'].split('/')
    require(all(part and part not in {'.','..'} for part in parts),'Noncanonical authority path')
    relative=Path(*parts);require(relative.as_posix()==value['path'],'Noncanonical authority path')
    path=root/relative;require(path.resolve()==path and path.resolve().is_relative_to(root),'Authority escapes/aliases real root');return path,value['sha256']

def checked_module(path,digest,pins,name):
    raw=pins.bytes(path,digest);module=types.ModuleType(name);module.__file__=str(path);sys.modules[name]=module
    try:exec(compile(raw,str(path),'exec'),module.__dict__)
    except BaseException:sys.modules.pop(name,None);raise
    return module

def _same(actual,expected,label):require(checks.canonical_digest(actual)==checks.canonical_digest(expected),label)

def compare_top(path,expected,pins):
    pins.capture(path);seen=collections.defaultdict(set);scalars=set();ended=set()
    for key,kind,index,value in JSONItems(path):
        require(key in expected,'Unexpected published metadata field '+key)
        if kind=='end':
            require(type(expected[key]) in (list,dict) and value==('[' if type(expected[key]) is list else '{'),'Published metadata container type '+key)
            ended.add(key);continue
        if kind=='scalar':
            require(type(expected[key]) not in (list,dict),'Published metadata scalar/container type '+key)
            _same(value,expected[key],'Published metadata scalar '+key);scalars.add(key)
        else:
            require(type(expected[key]) is (list if kind=='array' else dict),'Published metadata child container type '+key)
            require(index not in seen[key],'Duplicate publication item');seen[key].add(index)
            try:wanted=expected[key][index]
            except (KeyError,IndexError,TypeError):raise VerificationError('Unexpected publication item '+key)
            _same(value,wanted,'Published metadata/lineage item '+key)
    require(scalars|ended==set(expected),'Missing publication field')
    for key in ended:
        want=set(range(len(expected[key]))) if isinstance(expected[key],list) else set(expected[key]);require(seen[key]==want,'Lost publication items '+key)

def _records(module,projection,facets,segments,sources,journal):
    result={key:[] for key in COLLECTIONS};lookup={};annotations=module.annotation_index(projection,segments);lineage={(r['checkpoint'],r['record_kind'],r['record_id']):r for r in projection['record_lineage'] if r['record_id']}
    for cp,artifact in sorted(projection['projected_checkpoints'].items()):
        for collection in COLLECTIONS:
            for index,raw in enumerate(artifact.get(collection,[])):
                rid=next((raw[k] for k in ('event_id','claim_id','utterance_id','scene_id','id') if raw.get(k)),f'{artifact["window_id"]}-{collection}-{index+1:04}')
                require((collection,rid) not in lookup,'Duplicate expected record ID');record=dict(raw)
                if collection=='utterances':
                    record.setdefault('quote',record['text'])
                    if record.get('attribution_refs'):record['derived_attribution_evidence']=module.exact_spans(' '.join(segments[s]['text'] for s in record['attribution_refs']),record['attribution_refs'],segments,sources,journal)
                record.update(_id=rid,_window_id=artifact['window_id'],_source_artifact=str(module.PROJECT/cp))
                row=lineage.get((cp,collection,rid));changed=[b for b in row['bindings'] if b['original']!=b['canonical'] or b.get('scoped_proposal')] if row else []
                if changed:record['_reconciliation_bindings']=changed
                if annotations[(cp,collection,rid)]:record['_reconciliation_annotations']=annotations[(cp,collection,rid)]
                meta=module.record_context_metadata(facets,rid)
                if meta:record['_derived_record_context']=meta
                result[collection].append(record);lookup[collection,rid]=record
    return result,lookup

def compare_records(path,records,lookup,pins):
    pins.capture(path);seen=set();ended=set()
    for collection,kind,index,value in JSONItems(path):
        require(collection in COLLECTIONS and kind in {'array','end'},'Unknown record collection/shape')
        if kind=='end':
            require(value=='[','Record collection must be array')
            ended.add(collection);continue
        require(type(value) is dict,'Record item must be object')
        key=collection,value.get('_id');require(index<len(records[collection]) and value.get('_id')==records[collection][index]['_id'],'Source record order changed');require(key in lookup and key not in seen,'Lost/duplicate/unknown record ID');seen.add(key)
        _same(value,lookup[key],'Altered original/derived fields, owner, quote, role or context: '+str(key))
    require(ended==set(COLLECTIONS) and seen==set(lookup),'Missing record collection or IDs')

def _state(module,projection,facets,segments,sources,journal,policy,progress):
    records,lookup=_records(module,projection,facets,segments,sources,journal);original={};parts=collections.defaultdict(list);observations=collections.defaultdict(list);collisions=[]
    for cp,artifact in sorted(projection['projected_checkpoints'].items()):
        for entity in artifact.get('entities',[]):
            eid=module.entity_id(entity)
            if eid in original and original[eid].get('name')!=entity.get('name'):collisions.append(dict(entity=eid,labels=[original[eid].get('name'),entity.get('name')],status='label_variation_requires_review',window=artifact['window_id']))
            original.setdefault(eid,entity);parts[eid].append(int(artifact['window_id'][1:3]));observations[eid].append(dict(window_id=artifact['window_id'],artifact=str(module.PROJECT/cp),record=entity))
    registry={};groups=projection['canonical_groups']
    for group in groups:
        eid=group['canonical_id'];registry[eid]={**original[eid],'name':group['display_label'],'original_member_ids':group['member_ids']}
    by_subject=collections.defaultdict(list);incoming=collections.defaultdict(list);addressees=collections.defaultdict(list);speakers=collections.defaultdict(list)
    for record in records['claims']:
        by_subject[record.get('subject')].append(record);target=record.get('object_entity') or record.get('object_id')
        if isinstance(record.get('object'),dict):target=target or record['object'].get('entity_id') or record['object'].get('id')
        if target in registry:incoming[target].append(record)
    for record in records['utterances']:
        speakers[module.speaker_id(record)].append(record)
        for eid in record.get('addressees',[]):
            if isinstance(eid,str) and eid in registry:addressees[eid].append(record)
    routes={}
    for group in groups:
        eid=group['canonical_id'];routes[eid]=policy.entity_route(registry[eid],stable_entity_id=eid,attributed_lines=speakers[eid],source_metadata=module.source_metadata([p for member in group['member_ids'] for p in parts[member]],sources))
    reserved=module.presentation_reserved_outputs(routes,records['scenes'],review_context=True,editorial_facets=facets)
    profiles,dialogues,aliases=module.presentation_destinations(registry,original,projection,DIRECTORIES,routes,policy,reserved)
    lineage={(r['checkpoint'],r['record_kind'],r['record_id']):r for r in projection['record_lineage'] if r['record_id']};reference=collections.defaultdict(list)
    for collection,rows in records.items():
        for record in rows:
            cp=str(Path(record['_source_artifact']).relative_to(module.PROJECT));row=lineage.get((cp,collection,record['_id']))
            for eid,roles in module.bound_record_references(record,collection,registry,row).items():reference[eid].append((collection,record,sorted(roles)))
    paths={p for p,owner in reserved}|set(profiles.values())|set(dialogues.values())|{module.ROOT/'dialogos/pendientes.md'}
    for original_id,canonical,profile,dialogue in aliases:
        if profile is not None:paths.add(profile)
        if dialogue is not None:paths.add(dialogue)
    state=dict(projection=projection,registry=registry,policy=policy,context=True,facets=facets,segments=segments,source_info=sources,progress=progress,facts=records['claims'],utterances=records['utterances'],events=records['chronology'],scenes=records['scenes'],by_subject=by_subject,incoming=incoming,dialogue_by_addressee=addressees,reference_index=reference,profile_paths=profiles,dialogue_paths=dialogues,linked_context_records={r['_id'] for rows in records.values() for r in rows if '_derived_record_context'in r})
    state['original_registry']=original;state['original_observations']=dict(observations);state['collisions']=collisions
    state['identity_observations']={group['canonical_id']:[dict(row,original_entity_id=member,canonical_entity_id=group['canonical_id']) for member in group['member_ids'] for row in observations[member]] for group in groups}
    return state,records,lookup,routes,paths,aliases

def compare_array(path,expected,pins):
    pins.capture(path);iterator=iter(expected);count=0;ended=False
    for key,kind,index,value in JSONItems(path,root_array=True):
        if kind=='end':
            require(key=='items' and value=='[' and not ended,'Root must be array');ended=True;continue
        require(key=='items' and kind=='array' and index==count,'Invalid root array')
        try:wanted=next(iterator)
        except StopIteration:raise VerificationError('Extra source evidence/coverage/note row')
        _same(value,wanted,'Source evidence/coverage/note row differs');count+=1
    require(ended,'Missing root array end')
    try:next(iterator)
    except StopIteration:return count
    raise VerificationError('Lost source evidence/coverage/note row')

def expected_progress(state,segments,windows):
    projection=state['projection'];cps=projection['projected_checkpoints'];seen={cp['window_id'] for cp in cps.values()};owned={s for cp in cps.values() for s in cp['reviewed_segment_ids']};complete=len(cps)==len(windows)
    return dict(status='extraction_complete_review_pending' if complete else 'in_progress',corpus_indexed=True,semantic_extraction_complete=complete,reviewed_owned_segments=len(owned),total_segments=len(segments),reviewed_extraction_windows=len(cps),total_windows=len(windows),semantic_coverage_percent=round(100*len(owned)/len(segments),4),attribution_review_complete=False,entities=len(state['registry']),claims=len(state['facts']),utterances=len(state['utterances']),unattributed_utterances=sum(not state['renderer'].speaker_id(u) for u in state['utterances']),events=len(state['events']),scenes=len(state['scenes']),basis_counts=dict(collections.Counter(f.get('basis','unknown') for f in state['facts'])),pending_windows=sorted({w['id'] for w in windows}-seen),reconciliation_applied=True,original_entity_ids=len(state['original_registry']),notes='La cobertura de lectura no garantiza corrección semántica ni integridad del audio original.',editorial_overlays=len(state['facets']['assertions']['overlays']),record_context_links=len(state['linked_context_records']),editorial_added_source_coverage=0,presentation_applied=True,presentation_pending_kind_ids=[eid for eid,route in state['routes'].items() if route['status']=='pending'])

def expected_evidence(module,projection,lookup,segments,sources,journal):
    for cp,artifact in sorted(projection['projected_checkpoints'].items()):
        for field in COLLECTIONS:
            for index,raw in enumerate(artifact.get(field,[])):
                rid=next((raw[k] for k in ('event_id','claim_id','utterance_id','scene_id','id') if raw.get(k)),f'{artifact["window_id"]}-{field}-{index+1:04}');record=lookup[field,rid]
                quote=record['text'] if field=='utterances' else record.get('quote');refs=module.refs_of(record)
                if quote:yield dict(record_id=rid,refs=refs,quote=quote,owner_window_id=artifact['window_id'],artifact=str(module.PROJECT/cp),original_evidence_ids=record.get('evidence_ids',[]),**module.exact_spans(quote,refs,segments,sources,journal))

def generated_paths(atlas):
    raw_directories={'corpus','windows','extractions','batches','worker-progress'};paths=set()
    for path in atlas.rglob('*'):
        rel=path.relative_to(atlas)
        if path.suffix in {'.md','.json'} and rel.parts[0] not in raw_directories and path.name not in {'manifest.json','windows.json'}:paths.add(path)
    return paths

class _FacetCompare:
    def __init__(self,files):self.files=files
    def atomic(self,path,text):
        self.files.pins.capture(path);_same(hashlib.sha256(text.encode()).hexdigest(),sha_file(path),'Actual root facet Markdown differs')
    def dump(self,path,value):
        self.files.pins.capture(path);digest=hashlib.sha256()
        for piece in json.JSONEncoder(ensure_ascii=False,indent=2,allow_nan=False).iterencode(value):digest.update(piece.encode())
        digest.update(b'\n');require(sha_file(path)==digest.hexdigest(),'Actual root facet wrapper bytes differ')

def manifest_check(root,pin,pins,required):
    path,digest=descriptor(root,pin);data=pins.json(path,digest)
    require(type(data) is dict and set(data)=={'schema_version','kind','root','files'} and type(data['schema_version']) is int and data['schema_version']==1 and data['kind']=='actual_publication' and data['root']==str(root),'Not a real-root publication manifest')
    seen=set();folded=set()
    require(type(data['files']) is list,'Manifest files must be array')
    for row in data['files']:
        path,expected=descriptor(root,row);require(path.resolve().is_relative_to((root/'atlas').resolve()) and path not in seen and str(path).casefold() not in folded,'Manifest path private/outside/duplicate');seen.add(path);folded.add(str(path).casefold());pins.capture(path,expected)
    require(required<=seen,'Manifest misses required actual publication paths');return len(seen)

def verify(root,authority,report_path,*,publication_manifest=None):
    """Validate actual primary1326/10 publication and write one partial report.

    No projection argument or caller validation boolean exists. Authority is a
    strict map of hash-pinned code/config/snapshot/ledger/corpus descriptors.
    """
    root=Path(os.path.abspath(root));require(root==REAL_ROOT and root.resolve()==root and not(root/'.preflight-private-clone.json').exists(),'Real root required; private clones cannot certify actual publication')
    require(type(authority) is dict and set(authority)=={'code','configs','snapshot','ledger','manifest','windows','database'},'Unknown authority fields')
    require(type(authority['code']) is dict and type(authority['configs']) is dict and set(authority['code'])==set(CODE) and set(authority['configs'])==set(CONFIGS),'Missing/unknown code/config roles')
    pins=Pins();report_path=pins.report_destination(report_path,root/'atlas');saved={};modules=[]
    with read_only():
        descriptors={}
        for role,desc in authority['code'].items():
            path,digest=descriptor(root,desc);require(digest==CODE[role] and path==root/'scripts'/({'engine':'reconcile_atlas.py','renderer':'render_atlas.py','display':'display_atlas.py'}[role]),'Unknown reviewed code authority');pins.capture(path,digest);descriptors[role]=(path,digest)
        for role,desc in authority['configs'].items():
            path,digest=descriptor(root,desc);require(path==root/'editorial/reconciliation'/CONFIGS[role],'Wrong config role path');pins.capture(path,digest)
        for role,expected in [('snapshot',SNAPSHOT),('ledger',LEDGER)]:
            path,digest=descriptor(root,authority[role]);require(digest==expected,'Unknown actual identity authority');pins.capture(path,digest)
        for role,name in [('manifest','manifest.json'),('windows','windows.json'),('database','corpus.sqlite')]:
            path,digest=descriptor(root,authority[role]);require(path==root/'atlas'/name,'Wrong corpus authority role');pins.capture(path,digest)
        try:
            for role,name in [('engine','reconcile_atlas'),('display','display_atlas')]:
                saved[name]=sys.modules.get(name);module=checked_module(*descriptors[role],pins,name);modules.append(module)
            r=checked_module(*descriptors['renderer'],pins,'actual_publication_checked_renderer');modules.append(r);r.PROJECT=root;r.ROOT=root/'atlas'
            inputs=r.ConsumedInputs()
            for path,identity in list(pins.files.items()):inputs.add(path,expected_sha256=identity[-1])
            policy=r.active_presentation_policy();require(policy is not None,'Active presentation required')
            context_config=r.active_review_context_config(policy);require(context_config is not None,'Active review context required')
            selected=r.active_editorial_facets(policy,inputs);require(selected is not None,'Both active facets required')
            require(selected['config']['snapshot']==authority['snapshot'] and selected['config']['identity_acceptance']==authority['ledger'],'Config/actual identity pins differ')
            manifest=pins.json(*descriptor(root,authority['manifest']));sources={s['part']:s for s in manifest['sources']};segments={};journal={}
            for source in sources.values():
                corpus=root/'atlas/corpus/parts'/f'P{source["part"]:02}.jsonl'
                pins.capture(corpus,manifest['output_hashes'][str(corpus.relative_to(root/'atlas'))])
                with corpus.open() as stream:
                    for line in stream:row=parse(line);require(row['id'] not in segments,'Duplicate segment');segments[row['id']]=row
                relative=source.get('metadata',{}).get('journal_path')
                if relative:
                    pins.capture(root/'atlas'/relative,manifest['output_hashes'][relative])
                    with (root/'atlas'/relative).open() as stream:
                        for line in stream:
                            entry=parse(line)
                            if entry.get('kind')=='segment':journal[entry['segment_id']]=entry
            paths=sorted((root/'atlas/extractions').glob('P*-W*.json'));inputs=r.consumed_renderer_inputs(manifest,paths,policy,context_config,inputs=inputs)
            artifacts,projection=r.load_reconciliation(paths,descriptor(root,authority['snapshot'])[0],descriptor(root,authority['ledger'])[0],LEDGER)
            del artifacts # aliases only; direct projected checkpoints remain
            # load_reconciliation releases raw Snapshot immediately after genuine
            # c03.project. Keep only its frozen descriptors and direct result.
            for item in projection['input_snapshot']['files']:
                pins.capture(item['resolved_path'],item['sha256']);inputs.add(Path(item['resolved_path']),format=item['format'],expected_sha256=item['sha256'])
            facets=r.prepare_editorial_facets(selected,projection)
            for path,info in inputs.files.items():pins.capture(path,info['sha256'])
            pins.capture(root/'atlas/Progreso.json');progress=parse((root/'atlas/Progreso.json').read_bytes());state,records,lookup,routes,required,aliases=_state(r,projection,facets,segments,sources,journal,policy,progress)
            state.update(renderer=r,routes=routes);windows=pins.json(*descriptor(root,authority['windows']));_same(progress,expected_progress(state,segments,windows),'Progress source counts/status/epistemics differ')
            actual=generated_paths(root/'atlas');require(required<=actual,'Missing actual generated files');files=DiskFiles(root/'atlas',actual,pins)
            compare_records(root/'atlas/datos.json',records,lookup,pins)
            compare_array(root/'atlas/evidencias.json',expected_evidence(r,projection,lookup,segments,sources,journal),pins)
            cps=sorted(projection['projected_checkpoints'].items())
            compare_array(root/'atlas/evidencias-originales.json',(entry for cp,artifact in cps for entry in artifact.get('evidence',[])),pins)
            compare_array(root/'atlas/cobertura-semantica.json',(row for cp,artifact in cps for row in artifact.get('coverage',artifact.get('segment_coverage',[])) or [dict(segment_id=sid,owner_window_id=artifact['window_id'],review_status='domain_ledger_missing') for sid in artifact['reviewed_segment_ids']]),pins)
            compare_array(root/'atlas/notas-y-dudas.json',(dict(window_id=artifact['window_id'],note=note,artifact=str(root/cp)) for cp,artifact in cps for note in artifact.get('notes',[])),pins)
            compare_top(root/'atlas/entidades.json',{'entities':list(state['registry'].values())},pins)
            compare_top(root/'atlas/entidades-originales.json',{'entities':list(state['original_registry'].values())},pins)
            compare_top(root/'atlas/observaciones-identidad.json',state['identity_observations'],pins)
            compare_top(root/'atlas/observaciones-identidad-originales.json',state['original_observations'],pins)
            compare_array(root/'atlas/pendientes-identidad.json',state['collisions'],pins)
            compare_top(root/'atlas/presentacion.json',{'schema_version':1,'status':'partial_presentation_not_final_atlas','policy_inputs':policy.input_hashes(),'module_sha256':DISPLAY,'renderer_sha256':RENDERER,'identity_or_fact_acceptance':False,'entity_routes':routes,'limits':['Secondary navigation shares stable IDs; no additional identity or species membership.','Temporal labels retain revelation order; unresolved constraints stay unresolved.']},pins)
            # Approved pure output formatters act only on expected facet-owned
            # wrappers and a comparing sink; never invoke renderer.main/writers.
            r.publish_editorial_facets(_FacetCompare(files),facets,segments)
            metadata={k:v for k,v in projection.items() if k!='projected_checkpoints'};metadata['publication_status']='partial_editorial_projection_not_final_atlas';metadata['editorial_facets']={'configuration':facets['presentation_provenance'],'assertion_counts':facets['assertions']['counts'],'record_context_counts':facets['record_context']['counts'],'consumed_inputs':[{'path':str(p),'sha256':i['sha256'],'resolved_path':str(i['resolved']),'inode':list(i['inode'])} for p,i in sorted(inputs.files.items(),key=lambda x:str(x[0]))],'added_source_coverage':0}
            compare_top(root/'atlas/reconciliacion.json',metadata,pins);del metadata
            context=r.prepare_review_context(context_config,projection,segments)
            require(files[root/'atlas/contexto-editorial.json']==context['json'] and files[root/'atlas/criterios-editoriales.md']==context['markdown'],'Editorial identity context lost')
            for eid,note in context['profiles'].items():require(note in files[state['profile_paths'][eid]],'Profile editorial qualification lost')
            state.update(aliases=aliases,required_paths=required)
            primary_invariants=primary_views.compare_primary(r,state,windows,context,files,RENDERER)
            del context
            publication=types.SimpleNamespace(files=files);state['publication']=publication
            invariants=checks.collect_invariants(r,publication,state,EXPECTED)
            owned={sid for cp in projection['projected_checkpoints'].values() for sid in cp['reviewed_segment_ids']};require(len(owned)==progress['reviewed_owned_segments'] and len(projection['projected_checkpoints'])==progress['reviewed_extraction_windows'],'Coverage counts differ')
            for eid,path in state['profile_paths'].items():require(f'ID: `{eid}`.' in files[path],'Wrong/missing primary profile ID')
            for original,canonical,profile,dialogue in aliases:
                warning=f'> Atlas en construcción: {len(projection["projected_checkpoints"])}/{len(windows)} ventanas, {len(owned)}/{len(segments)} segmentos revisados ({progress["semantic_coverage_percent"]}%). Las fichas solo cubren esa lectura.\n\n'
                alias='# Referencia de identidad conservada\n\n'+warning+f'ID original: `{original}`. Referencia canónica: `{canonical}`.\n\n'+r.markdown_link(str(state['registry'][canonical]['name']),state['profile_paths'][canonical])+'\n\nLa observación original y las decisiones se conservan en el registro de reconciliación.\n'
                if profile is not None:require(files[profile]==alias,'Lost/altered legacy alias')
                if dialogue is not None:require(files[dialogue]==alias+'\n'+r.markdown_link('Diálogos de la referencia canónica',state['dialogue_paths'][canonical])+'\n','Legacy alias has stale/duplicate dialogue')
            manifest_count=manifest_check(root,publication_manifest,pins,required) if publication_manifest else None
            stale=sorted(str(p.relative_to(root)) for p in actual-required);require(generated_paths(root/'atlas')==actual,'Output inventory changed during verification')
            inputs.verify();pins.verify();pins.report_destination(report_path,root/'atlas')
            report={'status':'PASS_actual_partial_primary_publication' if not stale else 'PASS_WITH_STALE_GENERATED_ROUTES','atlas_final':False,'semantic_perfection':False,'actual_root':str(root),'identity_snapshot_sha256':SNAPSHOT,'identity_acceptance_sha256':LEDGER,'code':authority['code'],'record_counts':{k:len(v) for k,v in records.items()},'invariants':invariants,'readable_primary_invariants':primary_invariants,'stale_extra_generated_routes':stale,'required_generated_files':len(required),'actual_generated_files':len(actual),'actual_root_manifest_files':manifest_count,'file_hashes':{str(p):identity[-1] for p,identity in pins.files.items()},'input_and_output_bytes_unchanged_during_verification':True,'source_coverage_added':0,'limits':['Mechanical exact-source/projection/role/context checks, not narrative correctness or audio completeness.','No private preflight path/hash is an expected actual-root publication hash.','Stale extra routes are reported, never deleted.']}
        finally:
            for name,old in saved.items():
                if old is None:sys.modules.pop(name,None)
                else:sys.modules[name]=old
            for module in modules:
                if module.__name__ not in saved:sys.modules.pop(module.__name__,None)
    return _write_report(report,report_path,pins,root/'atlas')

def _write_report(report,report_path,pins,atlas):
    """Sole designated report write; retained FD + immutable encoded authority.

    Cooperative lifecycle validation, not an OS race sandbox or CAS primitive.
    A failed promotion never removes an unverified destination/replacement.
    """
    report_path=pins.report_destination(report_path,atlas);checks.canonical_digest(report)
    encoded=(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode('utf-8')
    expected_size=len(encoded);expected_digest=hashlib.sha256(encoded).hexdigest()
    temp=None;owned=None;held_fd=None;sealed=None;complete=False;verified=False
    def identity(info):return info.st_dev,info.st_ino
    def metadata(info):return info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns
    def verify_owned_path(path,*,partial=False):
        # Hash the retained readable descriptor, never adopt a new path hash.
        before=os.fstat(held_fd);entry=path.lstat()
        require(stat.S_ISREG(before.st_mode) and stat.S_ISREG(entry.st_mode)
                and identity(before)==identity(entry)==owned,'Report source/destination type or ownership changed')
        if not partial:require(metadata(before)==metadata(entry)==sealed,'Report source/destination metadata changed')
        digest=hashlib.sha256();offset=0
        while True:
            chunk=os.pread(held_fd,min(1048576,expected_size+1-offset),offset)
            if not chunk:break
            require(offset+len(chunk)<=expected_size,'Report contents grew beyond encoded authority')
            if partial:require(chunk==encoded[offset:offset+len(chunk)],'Owned partial report contains foreign bytes')
            digest.update(chunk);offset+=len(chunk)
        if not partial:require(offset==expected_size and digest.hexdigest()==expected_digest,'Report differs from original encoded bytes')
        after=os.fstat(held_fd);last=path.lstat()
        require(stat.S_ISREG(last.st_mode) and identity(last)==owned
                and metadata(before)==metadata(after)==metadata(last),'Report changed during integrity check')
    try:
        # Retain a separate readable descriptor through stream close, promotion,
        # destination verification and positively owned temporary cleanup.
        with tempfile.NamedTemporaryFile('w+b',dir=report_path.parent,delete=False) as stream:
            temp=Path(stream.name);info=os.fstat(stream.fileno());owned=identity(info)
            require(stat.S_ISREG(info.st_mode),'Report temporary is not regular')
            held_fd=os.dup(stream.fileno())
            require(stream.write(encoded)==expected_size,'Incomplete encoded report write')
            stream.flush();os.fsync(stream.fileno())
            sealed=metadata(os.fstat(held_fd));complete=True
        verify_owned_path(temp)
        # Atomic new-only link; a normal concurrent destination is never clobbered.
        os.link(temp,report_path,follow_symlinks=False)
        verify_owned_path(report_path)
        verify_owned_path(temp)
        verified=True
    finally:
        try:
            if temp is not None:
                if held_fd is None:
                    # Duplication failed before the first write. Only the
                    # positively owned empty regular temporary can be removed.
                    try:entry=temp.lstat()
                    except FileNotFoundError:pass
                    else:
                        if stat.S_ISREG(entry.st_mode) and identity(entry)==owned and entry.st_size==0:temp.unlink()
                else:
                    try:verify_owned_path(temp,partial=not complete)
                    except (OSError,ValueError):pass # preserve foreign/uncertain contents
                    else:temp.unlink()
            if verified:verify_owned_path(report_path)
        finally:
            if held_fd is not None:os.close(held_fd)
    return report

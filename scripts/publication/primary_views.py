"""Exact checked-renderer readable emission replay, comparing sink only.

Select original main's presentation statements by stable AST landmarks; never
run intake/main/project/Publication.publish. No output text tree is retained.
"""
import ast, collections, hashlib
from pathlib import Path

class PrimaryViewError(ValueError):pass

def require(ok,message):
    if not ok:raise PrimaryViewError(message)

def assignment(node,name):
    return isinstance(node,ast.Assign) and any(isinstance(n,ast.Name) and n.id==name for target in node.targets for n in ast.walk(target))

def atomic_name(node,name):
    return (isinstance(node,ast.Expr) and isinstance(node.value,ast.Call)
        and isinstance(node.value.func,ast.Attribute) and isinstance(node.value.func.value,ast.Name)
        and node.value.func.value.id=='publication' and node.value.func.attr=='atomic'
        and any(isinstance(n,ast.Constant) and n.value==name for n in ast.walk(node.value.args[0])))

def selected_statements(raw):
    tree=ast.parse(raw);main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main');body=main.body
    def index(predicate):
        matches=[i for i,n in enumerate(body) if predicate(n)]
        require(len(matches)==1,'Reviewed renderer AST landmark changed');return matches[0]
    warning=index(lambda n:assignment(n,'warning'))
    record=index(lambda n:isinstance(n,ast.FunctionDef) and n.name=='render_record')
    start=index(lambda n:isinstance(n,ast.If) and atomic_name(n.body[0],'contexto-editorial.json'))
    end=index(lambda n:atomic_name(n,'pendientes.md'))
    # Summary retains exact accepted/pending counts, words and provenance link;
    # the preceding structured projection is independently streamed/compared.
    summaries=[n.body for n in body if isinstance(n,ast.If) and any(assignment(s,'summary') for s in n.body)]
    require(len(summaries)==1,'Reviewed summary AST changed')
    summary=summaries[0];si=next(i for i,n in enumerate(summary) if assignment(n,'summary'))
    notes=index(lambda n:assignment(n,'notes_text'))
    tail=index(lambda n:atomic_name(n,'Indice.md') and any(isinstance(x,ast.Constant) and isinstance(x.value,str) and x.value.startswith('# Atlas narrativo') for x in ast.walk(n)))
    # Include notes, type/actor indexes and root index; stop BEFORE publish.
    chosen=[body[warning],body[record],*body[start:end+1],*summary[si:],*body[notes:tail+1]]
    require(not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in {'publish','project','main'} for s in chosen for n in ast.walk(s)),'Unexpected execution in checked formatting slice')
    return chosen

def compare_primary(renderer,state,windows,context,files,expected_renderer_sha256):
    """Replay exact primary/readable formatting against actual disk bytes.

    Caller supplies internally derived direct-engine state and retained Pins.
    This internal helper does not establish an authority/acceptance boundary.
    """
    path=Path(renderer.__file__)
    raw=files.pins.bytes(path,expected_renderer_sha256)
    statements=selected_statements(raw)
    seen=set();total=0
    class Sink:
        def atomic(self,path,text):
            nonlocal total
            require(path in files,'Unexpected readable destination')
            require(path not in seen,'Duplicate compared destination')
            seen.add(path);files.pins.capture(path)
            encoded=text.encode('utf-8');total+=len(encoded)
            # One expected file, one streaming disk hash, no disk text copy.
            require(hashlib.sha256(encoded).hexdigest()==_sha(path),'Readable body/quote/metadata/href/index differs: '+str(path))
        def dump(self,path,value):
            # Structured JSON is checked separately; tail's two dumps do not
            # control or replace any readable-body comparison.
            require(path in files,'Unexpected structured destination')
    scope=dict(renderer.__dict__)
    cps=state['projection']['projected_checkpoints']
    owned={sid for cp in cps.values() for sid in cp['reviewed_segment_ids']}
    speakers=collections.defaultdict(list)
    for line in state['utterances']:speakers[renderer.speaker_id(line)].append(line)
    scope.update(registry=state['registry'],original_registry=state['original_registry'],projection=state['projection'],
        identity_observations=state['identity_observations'],profile_paths=state['profile_paths'],dialogue_paths=state['dialogue_paths'],
        routes=state['routes'],policy=state['policy'],facets=state['facets'],context=context,segments=state['segments'],
        source_info=state['source_info'],progress=dict(state['progress']),seen_windows={cp['window_id'] for cp in cps.values()},
        reviewed=owned,windows=windows,by_subject=state['by_subject'],incoming=state['incoming'],facts=state['facts'],
        utterances=state['utterances'],events=state['events'],scenes=state['scenes'],reference_index=state['reference_index'],
        dialogue_by_speaker=speakers,dialogue_by_addressee=state['dialogue_by_addressee'],unresolved=speakers[None],
        directories={'character':'personajes','creature_individual':'personajes','species':'bestiario','place':'lugares','group':'grupos','object':'objetos'},
        aliases=state['aliases'],publication=Sink(),extraction_notes=[dict(window_id=cp['window_id'],note=note,artifact=str(renderer.PROJECT/path)) for path,cp in sorted(cps.items()) for note in cp.get('notes',[])])
    function=ast.FunctionDef(name='_compare_checked_primary',args=ast.arguments(posonlyargs=[],args=[],kwonlyargs=[],kw_defaults=[],defaults=[]),body=statements,decorator_list=[])
    program=ast.fix_missing_locations(ast.Module(body=[function],type_ignores=[]))
    exec(compile(program,str(path)+'::read_only_primary_comparison','exec'),scope)
    scope['_compare_checked_primary']()
    required={p for p in state['required_paths'] if p.suffix=='.md'}
    require(required<=seen,'Readable output omitted from checked formatter: '+str(sorted(required-seen)))
    return {'readable_files_compared':sum(p.suffix=='.md' for p in seen),'expected_utf8_bytes_compared':total,'checked_renderer_sha256':expected_renderer_sha256,'comparison':'exact_UTF8_disk_hash_from_checked_formatter','optional_manifest_required':False}

def _sha(path):
    result=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1048576),b''):result.update(chunk)
    return result.hexdigest()

"""Hash-pinned, pure presentation policy. No identity resolution or atlas writes.

Use load_policy(project_root, expected_contract_sha256=...) and then kind_route,
entity_route or temporal_route. Caller remains responsible for exact source-span
validation and rendering every preserved raw/context field. See adapter/Informe.md.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from types import MappingProxyType
from collections.abc import Mapping


class DisplayPolicyError(ValueError):
    """Stale, ambiguous, unsupported or unsafe presentation configuration."""


BASE = 'editorial/reconciliation/display-routing/'
KIND_PATH = BASE + 'proposed-kind-routing.json'
TEMPORAL_PATH = BASE + 'proposed-temporal-routing.json'
GAPS_PATH = BASE + 'display-gaps-and-briefs.json'
CONTRACT_PATH = BASE + 'parent-display-contract.json'
CONTRACT_STATUS = 'parent_display_contract_selected_pending_module_and_independent_review'
# Exact parent selections supported by this adapter, never prose interpreted at runtime.
EXPECTED_CHOICES = MappingProxyType({
    'language': 'Spanish navigation labels; raw kind/mode spellings always retained',
    'forms': 'Dedicated formas/ reference pages with secondary source-bound cross-links; never inferred species/individual equivalence',
    'mixed': 'Dedicated pendientes/tipos-mixtos/ multifacet pages retaining raw candidate kinds and uncertainty; no forced ontology',
    'representations': 'Dedicated representaciones/ with narrated claim/forgery/legend/vision status explicit; referring entity does not certify reality or identity',
    'organism_individuals': 'bestiario/individuos/ primary page; character and mental/dialogue secondary indexes use same stable canonicalID, no duplicate identity',
    'unknown_kind': 'Visible pending routing fallback and inventory issue; preserve all records',
    'aliases': 'Preserve existing old entry URLs as reference links when primary navigation changes',
    'temporal': 'Labels retain raw mode and separate source order, story constraints, onset/end/duration, epistemic stance; no automatic future-content subtype based on text keywords',
    'links': 'Only recognized evidence-backed binding roles; target/mentioned_entities/components do not manufacture instructors, presence, kinship or aliases',
    'physical': 'Each visual record retains form/time/viewpoint/certainty; no pooled permanent portrait from all stages',
    'biological_materials': 'Use inclusive navigation label Anatomía, órganos y material biológico; placement is not a material/substance ontology assertion',
    'time_anchors': 'calendar/time_period should have a chronology-anchor or reference index rather than implying they are document objects',
})
# Spanish family slug, directory and inclusive navigation label. These are indexes,
# not canonical kind conversions. All original kinds remain in returned records.
FAMILIES = MappingProxyType({
    'narrative_actors': ('actores', 'personajes/', 'Personajes'),
    'organism_individuals': ('individuos-biologicos', 'bestiario/individuos/', 'Individuos biológicos'),
    'taxa': ('especies', 'bestiario/especies/', 'Especies y taxones'),
    'forms_states': ('formas-estados', 'formas/', 'Formas y estados'),
    'manifestations_effects': ('manifestaciones', 'formas/manifestaciones/', 'Manifestaciones y efectos'),
    'development': ('fases', 'bestiario/fases/', 'Fases de desarrollo'),
    'biological_collectives': ('colectivos-biologicos', 'bestiario/colectivos/', 'Poblaciones y colectivos'),
    'biological_unspecified': ('organismos-sin-clasificar', 'bestiario/organismos-sin-clasificar/', 'Organismos sin clasificar'),
    'biological_materials': ('anatomia-material-biologico', 'bestiario/anatomia-material-biologico/', 'Anatomía, órganos y material biológico'),
    'traits': ('rasgos', 'rasgos/', 'Rasgos y características'),
    'social_collectives': ('grupos', 'grupos/', 'Grupos, familias e instituciones'),
    'places': ('lugares', 'lugares/', 'Lugares'),
    'spatial_structures': ('estructuras', 'lugares/estructuras/', 'Estructuras y entorno'),
    'mental_settings': ('escenarios-mentales', 'representaciones/espacios-mentales/', 'Escenarios mentales'),
    'objects': ('objetos', 'objetos/', 'Objetos'),
    'object_collectives': ('conjuntos-objetos', 'objetos/conjuntos/', 'Conjuntos de objetos'),
    'object_types': ('tipos-objetos', 'objetos/tipos/', 'Tipos de objetos'),
    'biological_eggs': ('huevos', 'bestiario/huevos/', 'Huevos y etapas reproductivas'),
    'resources_materials': ('recursos-materiales', 'objetos/materiales/', 'Recursos, materiales y energía'),
    'food': ('alimentos', 'objetos/alimentos/', 'Alimentos'),
    'texts_anchors': ('textos', 'documentos/', 'Textos y documentos'),
    'practices_training': ('metodos-formacion', 'conocimiento/metodos-formacion/', 'Métodos y formación'),
    'powers_systems': ('poderes-sistemas', 'conocimiento/poderes-sistemas/', 'Poderes y sistemas'),
    'concepts_processes': ('conceptos-procesos', 'conocimiento/conceptos-procesos/', 'Conceptos y procesos'),
    'events_projects': ('referentes-cronologicos', 'cronologia/referencias/', 'Sucesos y proyectos referidos'),
    'reported_referents': ('referentes-reportados', 'representaciones/referentes-reportados/', 'Referentes de pretextos y falsificaciones'),
    'representations': ('representaciones', 'representaciones/', 'Representaciones, leyendas y visiones'),
    'proposals': ('propuestas', 'pendientes/propuestas/', 'Planes y propuestas'),
    'person_candidates': ('actores-inciertos', 'personajes/pendientes/', 'Personajes e interlocutores inciertos'),
    'biological_candidates': ('referentes-biologicos-inciertos', 'bestiario/pendientes/', 'Referentes biológicos inciertos'),
    'unresolved': ('referentes-inciertos', 'pendientes/entidades/', 'Referentes sin resolver'),
    'mixed_level_unresolved': ('tipos-mixtos', 'pendientes/tipos-mixtos/', 'Tipos mixtos sin resolver'),
})
TEMPORAL_FAMILIES = MappingProxyType(dict(
    scene='escena', reported_past='pasado-relatado', anticipated='anticipacion',
    jump='salto', past_scene='escena-pasada', subjective_memory='recuerdo',
    parallel_or_reframed='paralelo-no-sincronizado', reframe='reencuadre',
    reframe_past='reencuadre-retrospectivo', cut='corte', unknown='tiempo-incierto',
    rewind='retroceso', exposition='exposicion', hypothetical='hipotetico'))
CONTEXT_LABELS = {
    'kind': 'Tipo original', 'temporal_mode': 'Modo temporal original',
    'basis': 'Base', 'modality': 'Modalidad', 'certainty': 'Certeza',
    'identity_status': 'Estado de identidad', 'identity_uncertain': 'Identidad incierta',
    'identity_uncertainty': 'Incertidumbre de identidad', 'identity_candidates': 'Identidades candidatas',
    'status_uncertain': 'Estado incierto', 'identity_scope': 'Alcance de identidad',
    'form_id': 'Forma', 'form': 'Forma original', 'story_time': 'Tiempo de historia',
    'form_status': 'Estado de forma', 'stage': 'Etapa', 'age': 'Edad', 'age_literal': 'Edad literal',
    'story_time_literal': 'Ancla literal de historia', 'story_onset': 'Inicio apoyado',
    'story_end': 'Fin apoyado', 'duration': 'Duración original',
    'duration_literal': 'Duración literal', 'temporal_basis': 'Base temporal',
    'revealed_at_segment': 'Revelado en', 'revealed_at_refs': 'Referencias de revelación',
    'revealed_at': 'Revelación original', 'narrative_ordinal': 'Orden narrativo',
    'relative_constraints': 'Restricciones temporales', 'event_ids': 'Eventos compartidos',
    'reporter_id': 'Informante', 'reporter': 'Informante original',
    'observer': 'Observador', 'perspective_entity': 'Punto de vista',
    'source_quality': 'Calidad de fuente', 'source_metadata': 'Metadatos de fuente',
}


def _error(message):
    raise DisplayPolicyError(message)


def _sha(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value):
        _error('Expected an explicit lowercase SHA256 pin')
    return value


def _directory(value):
    # No URL decoding or path normalization: reject unsafe spelling outright.
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*/?', value):
        _error(f'Unsafe relative presentation directory: {value!r}')
    return value


def _within(root, relative):
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute() or '\\' in relative:
        _error('Policy input must be a project-relative path')
    path = (root / relative).resolve()
    if root not in path.parents:
        _error('Policy input escapes the project root')
    return path


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _error(f'Duplicate JSON key: {key}')
        result[key] = value
    return result


def _read(path, expected):
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise DisplayPolicyError(f'Cannot read policy input: {path}') from exc
    if hashlib.sha256(raw).hexdigest() != _sha(expected):
        _error(f'Policy SHA256 mismatch: {path}')
    try:
        result = json.loads(raw, object_pairs_hook=_pairs,
                            parse_constant=lambda x: _error(f'Nonfinite JSON value: {x}'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DisplayPolicyError(f'Invalid policy JSON: {path}') from exc
    if not isinstance(result, dict):
        _error('Policy input must be a JSON object')
    return result


def _freeze(x):
    if isinstance(x, dict):
        return MappingProxyType({k: _freeze(v) for k, v in x.items()})
    if isinstance(x, list):
        return tuple(_freeze(v) for v in x)
    return x


def _thaw(x):
    if isinstance(x, Mapping):
        return {k: _thaw(v) for k, v in x.items()}
    if isinstance(x, tuple):
        return [_thaw(v) for v in x]
    return copy.deepcopy(x)


def _context(record):
    return [dict(field=k, label=label, value=copy.deepcopy(record[k]))
            for k, label in CONTEXT_LABELS.items() if k in record]


def _refs(value):
    return (isinstance(value, list) and bool(value)
            and all(isinstance(x, str) and re.fullmatch(r'P\d{2}-S\d{6}', x) for x in value))


def _speaker_binding(value):
    """Read only the scalar or id/local_id shapes validated upstream."""
    if isinstance(value, Mapping):
        keys = [key for key in ('id', 'local_id') if key in value]
        if len(keys) != 1:
            _error('Ambiguous or missing structured speaker binding')
        value = value[keys[0]]
    if value is not None and (not isinstance(value, str) or not value):
        _error('Invalid speaker binding in supplied line')
    return value


def _line_evidence(line, stable_id):
    """Structural evidence gate only; renderer validates exact quotes upstream."""
    if not isinstance(line, Mapping):
        _error('Attributed line must be a mapping')
    speakers = [_speaker_binding(line[k]) for k in ('speaker', 'speaker_id') if k in line]
    if len(speakers) == 2 and speakers[0] != speakers[1]:
        _error('Conflicting speaker bindings in supplied line')
    if not speakers or speakers[0] != stable_id:
        return None
    attr = line.get('attribution_refs')
    if attr is None and isinstance(line.get('attribution_evidence'), Mapping):
        attr = line['attribution_evidence'].get('refs')
    uid = line.get('utterance_id', line.get('_id', line.get('id')))
    if not (isinstance(uid, str) and uid and isinstance(line.get('text'), str)
            and line['text'].strip() and _refs(line.get('refs')) and _refs(attr)):
        return False
    return dict(utterance_id=uid, raw_kind=copy.deepcopy(line.get('kind')),
                refs=copy.deepcopy(line['refs']), attribution_refs=copy.deepcopy(attr),
                record=copy.deepcopy(dict(line)), context_fields=_context(line))


@dataclass(frozen=True)
class PresentationPolicy:
    """Immutable policy returned by load_policy; route results are fresh copies."""
    _kinds: Mapping
    _temporal: Mapping
    _pins: Mapping

    def input_hashes(self):
        return _thaw(self._pins)

    def kind_route(self, raw_kind):
        rule = self._kinds.get(raw_kind) if isinstance(raw_kind, str) else None
        if rule is None:
            return dict(raw_kind=copy.deepcopy(raw_kind), family='tipo-pendiente',
                        family_label='Tipo nuevo o no determinado', directory='pendientes/tipos-nuevos/',
                        badges=['Enrutamiento pendiente; conservar registro'], status='pending',
                        issues=['unseen_or_missing_raw_kind'], candidate_families=[],
                        preserve_legacy_urls=True)
        family = rule['display_family']
        slug, directory, label = FAMILIES[family]
        if raw_kind in ('calendar', 'time_period'):
            slug, directory, label = 'anclas-temporales', 'cronologia/referencias/', 'Anclas y periodos temporales'
        return dict(raw_kind=raw_kind, proposal_family=family, family=slug,
                    family_label=label, directory=directory,
                    badges=_thaw(rule['display_badges']),
                    classification_review_required=rule.get('record_semantic_review_required', True),
                    candidate_families=[dict(raw_proposal_family=f, family=FAMILIES[f][0],
                                            family_label=FAMILIES[f][2])
                                        for f in rule.get('candidate_display_families', ())],
                    status='proposed_presentation', issues=[], preserve_legacy_urls=True)

    def entity_route(self, entity, *, stable_entity_id=None, attributed_lines=(), source_metadata=None):
        if not isinstance(entity, Mapping):
            _error('Entity must be a mapping')
        if stable_entity_id is None:
            ids = [entity[k] for k in ('local_id', 'entity_id', 'id') if k in entity]
            if not ids or any(i != ids[0] for i in ids):
                _error('Supply one unambiguous stable entity ID')
            stable_entity_id = ids[0]
        if not isinstance(stable_entity_id, str) or not stable_entity_id:
            _error('Stable entity ID must be a nonempty string')
        route = self.kind_route(entity.get('kind'))
        route.update(entity_id=stable_entity_id, record=copy.deepcopy(dict(entity)),
                     context_fields=_context(entity), source_metadata=copy.deepcopy(source_metadata),
                     secondary_navigation=[])
        proofs = []
        for line in attributed_lines:
            evidence = _line_evidence(line, stable_entity_id)
            if evidence is False:
                route['issues'].append('matching_line_has_incomplete_attribution_evidence')
            elif evidence is not None:
                proofs.append(evidence)
        # These are index hints to THIS entity, never links to inferred owners or species.
        if proofs:
            if route['directory'] != 'personajes/':
                route['secondary_navigation'].append(dict(directory='personajes/',
                    entity_id=stable_entity_id, label='Interlocutor con intervenciones atribuidas',
                    evidence=copy.deepcopy(proofs)))
            route['secondary_navigation'].append(dict(directory='dialogos/',
                entity_id=stable_entity_id, label='Intervenciones atribuidas; canal original conservado',
                evidence=copy.deepcopy(proofs)))
        return route

    def temporal_route(self, record, *, source_metadata=None):
        if not isinstance(record, Mapping):
            _error('Temporal record must be a mapping')
        raw = record.get('temporal_mode')
        rule = self._temporal.get(raw) if isinstance(raw, str) else None
        result = dict(raw_temporal_mode=copy.deepcopy(raw),
                      temporal_mode_field_present='temporal_mode' in record,
                      record=copy.deepcopy(dict(record)), context_fields=_context(record),
                      source_metadata=copy.deepcopy(source_metadata),
                      directory='cronologia/', future_content_subtype=None)
        if rule is None:
            result.update(label='Tiempo no determinado / modo nuevo pendiente',
                          family='tiempo-pendiente', status='pending',
                          badges=['Marco temporal pendiente; orden no inferido'],
                          issues=['unseen_or_missing_temporal_mode'])
        else:
            result.update(label=rule['display_label'],
                          family=TEMPORAL_FAMILIES[rule['presentation_family']],
                          status='proposed_presentation', issues=[],
                          badges=['Modo original conservado; revelación e inicio separados'])
        return result


def load_policy(project_root, *, expected_contract_sha256,
                contract_path=CONTRACT_PATH):
    """Validate pinned parent contract and all three documents; never read atlas outputs.

    The caller pins the parent contract bytes separately. This module supports the
    explicit choices above; it never turns author-supported proposals into identity,
    ontology, truth or temporal decisions. Missing/stale/conflicting input is fatal.
    """
    root = Path(project_root).resolve()
    contract = _read(_within(root, contract_path), expected_contract_sha256)
    if (contract.get('status') != CONTRACT_STATUS or contract.get('applied') is not False
            or contract.get('identity_or_fact_acceptance') is not False
            or contract.get('choices') != EXPECTED_CHOICES):
        _error('Parent presentation selections/acceptance metadata are unsupported')
    pins = contract.get('proposal_hashes')
    if not isinstance(pins, dict) or set(pins) != {KIND_PATH, TEMPORAL_PATH, GAPS_PATH}:
        _error('Parent must pin exactly the three presentation proposal documents')
    paths = [_within(root, p) for p in pins]
    if len(set(paths)) != 3:
        _error('Duplicate resolved proposal input paths')
    docs = {p: _read(_within(root, p), h) for p, h in pins.items()}
    for doc in docs.values():
        if (doc.get('status') != 'proposal_not_applied' or doc.get('applied') is not False
                or doc.get('source_coverage_claim') is not False):
            _error('Presentation document claims applied acceptance or source coverage')
    fallback = docs[KIND_PATH].get('fallback_for_unseen_kind')
    if fallback is not None:
        if not isinstance(fallback, dict):
            _error('Invalid pending fallback rule')
        _directory(fallback.get('directory'))
    kr, tr = docs[KIND_PATH].get('routing_rules'), docs[TEMPORAL_PATH].get('routing_rules')
    if not isinstance(kr, list) or not isinstance(tr, list):
        _error('Expected explicit rule arrays')
    for key in ('snapshot_path', 'snapshot_sha256'):
        if docs[KIND_PATH].get(key) != docs[TEMPORAL_PATH].get(key):
            _error('Kind/temporal proposal snapshot provenance disagrees')
    _sha(docs[KIND_PATH].get('snapshot_sha256'))
    counts = contract.get('reviewed_rule_counts')
    if (not isinstance(counts, dict) or any(type(x) is not int for x in counts.values())
            or counts != dict(raw_kind_rules=len(kr), raw_temporal_modes=len(tr))
            or any(type(v) is not int for v in (docs[KIND_PATH].get('raw_kind_count'),
                docs[KIND_PATH].get('routing_rule_count'), docs[TEMPORAL_PATH].get('raw_temporal_mode_count')))
            or docs[KIND_PATH].get('raw_kind_count') != len(kr)
            or docs[KIND_PATH].get('routing_rule_count') != len(kr)
            or docs[TEMPORAL_PATH].get('raw_temporal_mode_count') != len(tr)):
        _error('Parent/proposal reviewed rule counts disagree')
    kinds, temporal = {}, {}
    for rule in kr:
        if not isinstance(rule, dict):
            _error('Invalid kind rule')
        key = rule.get('raw_kind')
        if not isinstance(key, str) or not key or key in kinds:
            _error('Missing or duplicate raw kind rule')
        if (rule.get('applied') is not False or rule.get('identity_operation') is not None
                or rule.get('status') != 'proposed_display_only'
                or not isinstance(rule.get('display_family'), str)
                or rule['display_family'] not in FAMILIES):
            _error('Unsupported kind rule or semantic operation')
        if type(rule.get('record_semantic_review_required')) is not bool:
            _error('Kind review requirement must be an explicit boolean')
        _directory(rule.get('proposed_primary_directory'))
        secondary = rule.get('secondary_indexes', [])
        badges = rule.get('display_badges')
        if not isinstance(secondary, list) or not isinstance(badges, list) or not all(isinstance(b, str) for b in badges):
            _error('Invalid navigation or badge arrays')
        for path in secondary:
            _directory(path)
        candidates = rule.get('candidate_display_families', [])
        if (not isinstance(candidates, list)
                or any(not isinstance(f, str) or f not in FAMILIES for f in candidates)):
            _error('Unknown candidate display family')
        kinds[key] = rule
    for rule in tr:
        if not isinstance(rule, dict):
            _error('Invalid temporal rule')
        key = rule.get('raw_temporal_mode')
        if not isinstance(key, str) or not key or key in temporal:
            _error('Missing or duplicate temporal mode rule')
        if (rule.get('applied') is not False or not isinstance(rule.get('presentation_family'), str)
                or rule['presentation_family'] not in TEMPORAL_FAMILIES
                or not isinstance(rule.get('display_label'), str) or not rule['display_label']):
            _error('Unsupported temporal rule')
        temporal[key] = rule
    for _, directory, _ in FAMILIES.values():
        _directory(directory)
    return PresentationPolicy(_freeze(kinds), _freeze(temporal), _freeze({
        'contract': {'path': contract_path, 'sha256': expected_contract_sha256},
        'proposals': pins}))

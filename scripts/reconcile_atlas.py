#!/usr/bin/env python3
"""Reversible, explicitly accepted atlas projection. Standard library only.

See editorial/reconciliation/engine/Informe.md for the versioned input/acceptance
contracts. This module neither approves narrative interpretations nor renders an
atlas. All failures are transactional: no projection/output is returned/written.
"""
from __future__ import annotations

import argparse
import copy
from dataclasses import dataclass
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any


class ReconciliationError(ValueError):
    """A stale, malformed, conflicting or unsupported integration was rejected."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ReconciliationError(message)


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + '\n').encode('utf-8')


def parse_json(raw: bytes, label: str) -> Any:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f'duplicate JSON key {key!r}: {label}')
            result[key] = value
        return result
    try:
        return json.loads(raw, object_pairs_hook=unique,
                          parse_constant=lambda v: (_ for _ in ()).throw(
                              ReconciliationError(f'non-finite JSON number: {label}')))
    except (ValueError, UnicodeError) as exc:
        raise ReconciliationError(f'invalid JSON {label}: {exc}') from exc


def pointer_tokens(pointer: str) -> list[str]:
    require(isinstance(pointer, str) and pointer.startswith('/'), 'JSON pointer must start with /')
    result = []
    for token in pointer[1:].split('/'):
        require('~' not in token.replace('~0', '').replace('~1', ''), 'invalid JSON pointer escape')
        result.append(token.replace('~1', '/').replace('~0', '~'))
    return result


def at_pointer(value: Any, pointer: str) -> Any:
    try:
        for token in pointer_tokens(pointer):
            if isinstance(value, list):
                require(token.isdigit() and str(int(token)) == token, 'noncanonical array index')
                value = value[int(token)]
            else:
                require(isinstance(value, dict), 'pointer crosses scalar')
                value = value[token]
        return value
    except (KeyError, IndexError, TypeError) as exc:
        raise ReconciliationError(f'JSON pointer does not exist: {pointer}') from exc


def escaped(token: Any) -> str:
    return str(token).replace('~', '~0').replace('/', '~1')


def child(pointer: str, token: Any) -> str:
    return pointer + '/' + escaped(token)


@dataclass(frozen=True)
class FrozenFile:
    path: str
    resolved_path: Path
    role: str
    format: str
    sha256: str
    raw: bytes
    part: int | None = None


@dataclass(frozen=True)
class Snapshot:
    root: Path
    manifest_path: Path
    manifest_sha256: str
    manifest_raw: bytes
    files: tuple[FrozenFile, ...]


def load_snapshot(root: str | Path, manifest_path: str | Path) -> Snapshot:
    """Freeze a hash-enumerated input manifest. No directories are scanned.

    Source formats: segments_jsonl (immutable rows), json (original source JSON),
    text (original supplementary text). Checkpoints and reviews are JSON objects.
    """
    root = Path(root).resolve()
    path = Path(manifest_path)
    path = (root / path).resolve() if not path.is_absolute() else path.resolve()
    raw = path.read_bytes()
    manifest = parse_json(raw, str(path))
    require(isinstance(manifest, dict) and manifest.get('schema_version') == 1,
            'snapshot schema_version must be 1')
    require(set(manifest) <= {'schema_version', 'sources', 'checkpoints', 'reviews'},
            'unsupported snapshot manifest field')
    frozen = []
    resolved_seen = set()
    for collection, role in [('sources', 'source'), ('checkpoints', 'checkpoint'), ('reviews', 'review')]:
        entries = manifest.get(collection, [])
        require(isinstance(entries, list), f'{collection} must be a list')
        for entry in entries:
            require(isinstance(entry, dict) and set(entry) <= {'path', 'sha256', 'format', 'part'},
                    f'invalid {role} descriptor')
            supplied = entry.get('path')
            require(isinstance(supplied, str) and supplied, f'missing {role} path')
            resolved = (root / supplied).resolve()
            if role != 'source':
                require(resolved.is_relative_to(root), f'{role} must resolve inside project root')
            require(resolved not in resolved_seen, f'duplicate input path: {resolved}')
            resolved_seen.add(resolved)
            require(resolved != path, 'manifest cannot also be an input')
            expected = entry.get('sha256')
            require(isinstance(expected, str) and len(expected) == 64
                    and all(c in '0123456789abcdef' for c in expected), 'invalid expected SHA256')
            data = resolved.read_bytes()
            require(sha256(data) == expected, f'stale {role} hash: {supplied}')
            fmt = entry.get('format', 'json')
            require(fmt in ({'segments_jsonl', 'json', 'text'} if role == 'source' else {'json'}),
                    f'unsupported {role} format: {fmt}')
            part = entry.get('part')
            require(part is None or (role == 'source' and type(part) is int and part > 0), 'invalid source part')
            frozen.append(FrozenFile(supplied, resolved, role, fmt, expected, data, part))
    require(any(f.role == 'checkpoint' for f in frozen), 'snapshot has no checkpoints')
    require(any(f.format == 'segments_jsonl' for f in frozen), 'snapshot has no frozen segment JSONL')
    return Snapshot(root, path, sha256(raw), raw, tuple(sorted(frozen, key=lambda f: (f.role, f.path))))


# These are bindings, not spelling substitutions. A list is routed element by
# element and never patched wholesale. "flex" accommodates observed scalar/list
# variants, but still accepts only IDs/null (or {id/local_id} for speaker).
SCALAR_FIELDS = set('''subject subject_id subject_entity_id object_entity object_entity_id
speaker speaker_id reporter reporter_id observer observer_id learner_id tamer tamer_id
species_id origin_entity source_individual source_species protected_entity individual
reported_speaker reader_entity represented_entity portrayed_character source_artifact
voice_source source_object reported_author recalled_by recaller_id imaginer_id quoted_speaker
quoted_original_speaker author sender sender_id chosen_id chosen_entity_id entity_id
canonical_entity_id target target_id commander creator recipient paired_entity related_entity
container_object source_entity destination teacher food_source related_population habitat
appendage body_part individual_or_population method speaker_group form_id form origin
read_from reported_by original_reporter assisted_by addressee'''.split())
LIST_FIELDS = set('''participants participant_ids mentioned_entities setting_ids mentioned_setting_ids
contained_setting_ids reported_setting_ids destination_setting_ids remote_setting_ids
remote_participants recalled_participants background_participant_ids candidates speaker_candidates
addressees addressee_ids addressee_candidates instructor_ids instructor_candidates learner_ids
candidate_entity_ids entity_ids identity_candidates candidate_object_entities
co_sender_entities collective_with co_thinkers co_speakers represented_entities components
tamers related_entities paired_entities related_families
travel_companions passenger_ids governance_ids co_subject_ids objects possible_same_entities
third_bundle_candidates possible_identity_of_girl'''.split())
FLEX_FIELDS = {'species', 'secondary', 'synchronized_with', 'co_sender_entities', 'represented_entities',
               'reported_by', 'assisted_by', 'addressee', 'target', 'components', 'origin', 'form_id'}
# These observed bindings use a single ID or an explicit ID list.
# Unlike FLEX_FIELDS, every value here must still name an existing entity.
SCALAR_OR_LIST_FIELDS = {'possible_identity_of_girl', 'related_species_or_form', 'related_species'}
BINDING_FIELDS = SCALAR_FIELDS | LIST_FIELDS | FLEX_FIELDS | SCALAR_OR_LIST_FIELDS
# These fields are literal source/history, never entity-routing channels.
PROTECTED_FIELDS = set('''literal text quote value description rationale attribution attribution_basis
attribution_rationale attribution_note attribution_surface name aliases raw_name_forms
mention_variants kind temporal_mode temporal_basis story_time story_time_literal story_onset
story_end duration_literal date revealed_at_segment revealed_at_refs refs context_refs
attribution_refs evidence evidence_ids attribution_evidence spans source_note identity_note
identity_basis identity_uncertainty identity_scope taxonomy_note form_id_note
relative_constraints event_ids previous_event_ids related_event_ids revelation_event_ids
scene_ids utterance_ids claim_ids external_utterance_ids replays_utterance_ids
continues_event_ids parallel_event_ids reviewed_segment_ids reviewed_domains segment_range
identity_resolutions checkpoint_revisions dialogue_appendices'''.split())
RECORD_ID_FIELDS = {'entities': 'local_id', 'claims': 'claim_id', 'utterances': 'utterance_id',
                    'scenes': 'scene_id', 'chronology': 'event_id', 'evidence': 'evidence_id',
                    'mentions': 'mention_id', 'nonverbal_messages': 'message_id',
                    'coverage': 'segment_id', 'segment_coverage': 'segment_id'}
SUPPORTED_RECORD_COLLECTIONS = set(RECORD_ID_FIELDS) | {'notes', 'written_texts', 'speech_candidate_annotations'}
ROOT_HISTORY_FIELDS = {'reviewed_segment_ids', 'identity_resolutions', 'checkpoint_revisions',
                       'dialogue_appendices', 'reviewed_domains', 'window_id', 'schema_version'}
PATCH_COLLECTIONS = {'claims', 'utterances', 'scenes', 'chronology', 'mentions',
                     'coverage', 'segment_coverage', 'nonverbal_messages', 'written_texts'}
NULLABLE_BINDINGS = {'speaker', 'speaker_id'}
# Parent-classified ASR annotations, not a general literal-or-ID channel.
# See editorial/reconciliation/global-adapter/source-artifact-classification.json.
ASR_QUALITY_ANNOTATIONS = {
    'repeated damaged sentence; 12 occurrences, no reliable attribution',
    '33 repetitions across32segments; no reliable speaker or recovered original content',
}
SIMULTANEOUS_GROUP_LITERAL = 'simultaneous-P09-W0012-2277'


def _simultaneous_group_annotation(record, collection, entity_ids):
    # One independently source-checked turn-group token, not a prefix grammar.
    # If its spelling is an entity ID, the scalar gets no literal exemption.
    return (collection == 'utterances' and isinstance(record, dict)
            and record.get('simultaneous_group') == SIMULTANEOUS_GROUP_LITERAL
            and SIMULTANEOUS_GROUP_LITERAL not in entity_ids)


def _asr_quality_annotation(record, collection, entity_ids):
    return (collection == 'utterances' and isinstance(record, dict)
            and isinstance(record.get('source_artifact'), str)
            and record['source_artifact'] not in entity_ids
            and record['source_artifact'] in ASR_QUALITY_ANNOTATIONS
            and record.get('speaker') is None and record.get('kind') == 'uncertain'
            and record.get('candidates') == [] and record.get('attribution') == 'uncertain'
            and record.get('attribution_refs') == [])


def _anatomy_annotation(record, collection, entity_ids):
    # One parent-classified morphology value, never a general body-part label.
    return (collection == 'claims' and isinstance(record, dict)
            and record.get('body_part') == 'hand' and 'hand' not in entity_ids
            and record.get('predicate') == 'physical_hands')


def _prepare(snapshot: Snapshot):
    # Recheck live bytes once, then use only frozen bytes for this projection.
    require(snapshot.manifest_path.read_bytes() == snapshot.manifest_raw, 'stale snapshot manifest')
    files = {f.path: f for f in snapshot.files}
    by_resolved = {f.resolved_path: f for f in snapshot.files}
    docs, sources, segments, segment_sources = {}, {}, {}, {}
    for f in snapshot.files:
        require((snapshot.root / f.path).resolve() == f.resolved_path,
                f'stale resolved input path: {f.path}')
        require(sha256(f.raw) == f.sha256 and sha256(f.resolved_path.read_bytes()) == f.sha256,
                f'stale {f.role} hash: {f.path}')
        if f.role == 'source':
            sources[f.path] = f
            if f.format == 'segments_jsonl':
                for line in f.raw.splitlines():
                    row = parse_json(line, f.path)
                    require(isinstance(row, dict) and isinstance(row.get('id'), str)
                            and isinstance(row.get('text'), str), f'invalid frozen segment in {f.path}')
                    require(row['id'] not in segments, f'duplicate frozen segment: {row["id"]}')
                    match = re.fullmatch(r'P(\d+)-S(\d+)', row['id'])
                    require(match is not None and type(row.get('part')) is int and type(row.get('index')) is int
                            and int(match[1]) == row['part'] and int(match[2])-1 == row['index'],
                            f'inconsistent frozen segment identity: {row["id"]}')
                    require(f.part is None or f.part == row['part'], 'source descriptor part mismatch')
                    segments[row['id']] = row
                    segment_sources[row['id']] = f.resolved_path
        else:
            docs[f.path] = parse_json(f.raw, f.path)
            require(isinstance(docs[f.path], dict), f'{f.role} must be an object: {f.path}')
    require(segments, 'empty frozen corpus')
    source_json = {}
    def resolve_source(path, digest):
        require(isinstance(path, str), 'evidence has no source path')
        resolved = (snapshot.root / path).resolve()
        f = by_resolved.get(resolved)
        require(f is not None and f.role == 'source' and f.sha256 == digest,
                f'evidence source hash/path not frozen: {path}')
        return f
    def evidence_walk(value, location=''):
        if isinstance(value, list):
            for i, v in enumerate(value): evidence_walk(v, child(location, i))
            return
        if not isinstance(value, dict): return
        # A spans array is an evidence schema, not a truthiness marker. Validate
        # every element before descending, including evidence on pending items.
        if 'spans' in value:
            spans = value['spans']
            require(isinstance(spans, list) and spans, f'empty spans: {location}')
            for i, span in enumerate(spans):
                span_location = child(child(location, 'spans'), i)
                require(isinstance(span, dict) and {'segment_id', 'char_start', 'char_end', 'quote'} <= set(span),
                        f'invalid evidence span schema: {span_location}')
                require(isinstance(span['segment_id'], str) and span['segment_id'] in segments
                        and type(span['char_start']) is int and type(span['char_end']) is int
                        and isinstance(span['quote'], str) and bool(span['quote']),
                        f'invalid evidence span schema: {span_location}')
                snapshot_source = 'source_snapshot_path' in span or 'source_snapshot_sha256' in span
                native_source = 'source_path' in span or 'source_sha256' in span
                require(snapshot_source or native_source, f'missing evidence span source: {span_location}')
                for pair in [('source_snapshot_path', 'source_snapshot_sha256'), ('source_path', 'source_sha256')]:
                    if any(k in span for k in pair):
                        require(all(isinstance(span.get(k), str) and span[k] for k in pair),
                                f'invalid evidence span source schema: {span_location}')
        rr = value.get('refs')
        if rr is not None:
            require(isinstance(rr, list) and rr and len(set(rr)) == len(rr)
                    and all(isinstance(r, str) and r in segments for r in rr),
                    f'invalid evidence refs: {location}')
        if 'quote' in value:
            quote = value['quote']
            require(isinstance(quote, str) and quote, f'invalid quote: {location}')
            if 'segment_id' in value and 'char_start' in value:
                sid = value['segment_id']
                require(sid in segments, f'unknown span segment: {location}')
                a, b = value.get('char_start'), value.get('char_end')
                require(type(a) is int and type(b) is int and 0 <= a < b <= len(segments[sid]['text'])
                        and segments[sid]['text'][a:b] == quote, f'inexact Unicode span: {location}')
                authorities = [('source_snapshot_path', 'source_snapshot_sha256'), ('source_path', 'source_sha256')]
                require(any(any(k in value for k in pair) for pair in authorities),
                        f'span lacks hash-bound source identity: {location}')
                for pair in authorities:
                    if any(k in value for k in pair):
                        require(all(isinstance(value.get(k), str) and value[k] for k in pair),
                                f'invalid evidence span source schema: {location}')
                if 'source_snapshot_path' in value:
                    f = resolve_source(value['source_snapshot_path'], value.get('source_snapshot_sha256'))
                    require(f.format == 'segments_jsonl', 'review source snapshot must be frozen segment JSONL')
                    # Bind this segment to the cited file, not merely some frozen part.
                    require(segment_sources[sid] == f.resolved_path,
                            f'segment not in cited source snapshot: {location}')
                # Both authorities are independent constraints when supplied;
                # the corpus snapshot must never shadow the original source.
                if 'source_path' in value:
                    f = resolve_source(value['source_path'], value.get('source_sha256'))
                    require(f.part == segments[sid]['part'], f'original source part not explicitly bound: {location}')
                    if f.format == 'json':
                        require(value.get('json_pointer') == f'/segments/{segments[sid]["index"]}/text',
                                f'original source segment pointer mismatch: {location}')
                        if f.path not in source_json: source_json[f.path] = parse_json(f.raw, f.path)
                        require(at_pointer(source_json[f.path], value.get('json_pointer')) == segments[sid]['text'],
                                f'original source segment mismatch: {location}')
                        original_segment = at_pointer(source_json[f.path], f'/segments/{segments[sid]["index"]}')
                        for key, raw_key in [('segment_start', 'start'), ('segment_end', 'end')]:
                            if key in value:
                                require(raw_key in original_segment and value[key] == original_segment[raw_key],
                                        f'original source span timing mismatch: {location}')
                    elif f.format == 'text':
                        lines = f.raw.decode('utf-8').splitlines(keepends=True)
                        number = value.get('raw_line_number')
                        x, y = value.get('source_char_start'), value.get('source_char_end')
                        require(type(number) is int and 1 <= number <= len(lines)
                                and type(x) is int and type(y) is int and 0 <= x < y <= len(lines[number-1])
                                and lines[number-1][x:y] == quote, f'inexact supplementary source span: {location}')
                    else:
                        raise ReconciliationError('native source_path span requires original JSON/text source')
                for key, raw_key in [('segment_start', 'start'), ('segment_end', 'end')]:
                    if key in value: require(value[key] == segments[sid].get(raw_key), f'span timing mismatch: {location}')
            else:
                require(rr and any(quote in sep.join(segments[r]['text'] for r in rr)
                                   for sep in (' ', '', '\n')), f'quote is not exact in cited refs: {location}')
                if 'spans' in value:
                    spans = value['spans']
                    require(isinstance(spans, list) and spans and all(isinstance(s, dict) for s in spans), 'empty evidence spans')
                    require([s.get('segment_id') for s in spans] == rr
                            and any(quote == sep.join(s.get('quote', '') for s in spans)
                                    for sep in (' ', '', '\n')), f'evidence/spans mismatch: {location}')
        if 'spans' in value:
            require(isinstance(value['spans'], list) and value['spans'], f'empty spans: {location}')
        for key, v in value.items(): evidence_walk(v, child(location, key))
    # Corpus filenames/hashes cited by reviews bind live immutable authorities;
    # historical retrieval-index report hashes deliberately do not.
    for path, doc in docs.items():
        f = files[path]
        if f.role == 'review':
            snap = doc.get('snapshot_hashes', {})
            for collection, role in [('sources', 'source'), ('checkpoints', 'checkpoint')]:
                for cited in snap.get(collection, []):
                    actual = by_resolved.get((snapshot.root / cited['path']).resolve())
                    require(actual is not None and actual.role == role and actual.sha256 == cited['sha256'],
                            f'review snapshot authority not frozen or stale: {cited["path"]}')
        evidence_walk(doc, path)
    return files, docs, segments, evidence_walk


def _unsupported_entity_leaves(value, base, entity_ids):
    """Find exact IDs in untyped containers without granting routing semantics.

    Explicit literal/history fields remain literal. Generic id/local_id and
    nested record-ID-looking keys are not exemptions inside unknown containers.
    """
    found = []
    if isinstance(value, str):
        if value in entity_ids: found.append((base, value))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            found.extend(_unsupported_entity_leaves(item, child(base, i), entity_ids))
    elif isinstance(value, dict):
        for key, item in value.items():
            if key not in PROTECTED_FIELDS:
                found.extend(_unsupported_entity_leaves(item, child(base, key), entity_ids))
    return found


def _binding_leaves(record, base, entity_ids, local_record_namespaces=None,
                    record_namespaces=None):
    """Validate schema-root bindings and return supported/unsupported ID leaves.

    Speaker wrappers and coverage records_by_domain.mentions are explicit
    nested contracts. Other containers retain unsupported-reference inspection.
    Record namespaces are global for ambiguity checks, local for record targets.
    """
    known, unsupported = [], []
    tokens = pointer_tokens(base) if base else []
    root_id_field = RECORD_ID_FIELDS.get(tokens[0]) if len(tokens) == 2 else None
    collection = tokens[0] if len(tokens) == 2 else None
    local_record_namespaces = local_record_namespaces or {}
    record_namespaces = record_namespaces or local_record_namespaces

    def unknown(value, pointer):
        unsupported.extend(_unsupported_entity_leaves(value, pointer, entity_ids))

    def strict_id(value, pointer, nullable=False):
        require(isinstance(value, str) and value in entity_ids,
                f'unknown or invalid strict entity binding: {pointer}')
        known.append((pointer, value, nullable))

    def coverage_mentions(value, pointer):
        # This one coverage domain mixes entities and stable local claim/turn
        # references. A record ID is not an entity alias, nor an editable leaf.
        require(isinstance(value, list), f'invalid coverage mentions list: {pointer}')
        for i, item in enumerate(value):
            leaf = child(pointer, i)
            require(isinstance(item, str), f'invalid coverage mention reference: {leaf}')
            namespaces = set(record_namespaces.get(item, ()))
            if item in entity_ids: namespaces.add('entities')
            require(len(namespaces) == 1, f'unknown or ambiguous coverage reference namespace: {leaf}')
            namespace = next(iter(namespaces))
            if namespace == 'entities':
                strict_id(item, leaf)
            else:
                require(namespace in {'claims', 'utterances'}
                        and local_record_namespaces.get(item) == {namespace},
                        f'unsupported or nonlocal coverage record reference: {leaf}')

    def coverage_domains(value, pointer):
        require(isinstance(value, dict), f'invalid coverage records_by_domain: {pointer}')
        for domain, entries in value.items():
            if domain == 'mentions': coverage_mentions(entries, child(pointer, domain))
            else: unknown(entries, child(pointer, domain))

    def binding(value, pointer, field):
        if field in FLEX_FIELDS:
            # Documented literal-or-ID channels: preserve literals, route only
            # registered IDs; inspect structured unknown payloads conservatively.
            if isinstance(value, str):
                if value in entity_ids: known.append((pointer, value, False))
            elif isinstance(value, list):
                for i, item in enumerate(value):
                    if isinstance(item, str) and item in entity_ids:
                        known.append((child(pointer, i), item, False))
                    elif isinstance(item, (dict, list)): unknown(item, child(pointer, i))
            elif isinstance(value, dict): unknown(value, pointer)
            return
        if field in SCALAR_OR_LIST_FIELDS:
            if isinstance(value, list):
                for i, item in enumerate(value): strict_id(item, child(pointer, i))
            else: strict_id(value, pointer)
            return
        if field in LIST_FIELDS:
            require(isinstance(value, list), f'invalid strict entity list: {pointer}')
            for i, item in enumerate(value): strict_id(item, child(pointer, i))
            return
        if value is None:
            # Preserve existing scalar unknowns; only speaker nulls are editable
            # unknown leaves. Other null assignments remain prohibited by patches.
            if field in NULLABLE_BINDINGS: known.append((pointer, None, True))
            return
        if isinstance(value, dict) and field in {'speaker', 'speaker_id'}:
            keys = [key for key in ('id', 'local_id') if key in value]
            require(len(keys) == 1, f'ambiguous speaker object at {pointer}')
            binding(value[keys[0]], child(pointer, keys[0]), field)
            for key, item in value.items():
                if key not in keys: unknown(item, child(pointer, key))
            return
        strict_id(value, pointer, field in NULLABLE_BINDINGS)

    if isinstance(record, dict):
        for key, value in record.items():
            # Stable IDs are protected only at their schema-defined record root.
            if key == root_id_field or key in PROTECTED_FIELDS: continue
            # Source-demonstrated adapters are record-root contracts, never
            # generic field-name privileges in another collection or nesting.
            if collection == 'utterances' and key == 'simultaneous_group':
                if _simultaneous_group_annotation(record, collection, entity_ids): continue
                require(isinstance(value, list), f'invalid co-speaker entity list: {child(base, key)}')
                for i, item in enumerate(value): strict_id(item, child(child(base, key), i))
                continue
            if collection == 'claims' and key in {'object_id', 'inference_holder'}:
                strict_id(value, child(base, key))
                continue
            if collection in {'coverage', 'segment_coverage'} and key == 'records_by_domain':
                coverage_domains(value, child(base, key))
                continue
            if key == 'source_artifact' and len(tokens) == 2 and _asr_quality_annotation(record, tokens[0], entity_ids):
                # Preserve only the explicitly classified root annotations.
                continue
            if key == 'body_part' and len(tokens) == 2 and _anatomy_annotation(record, tokens[0], entity_ids):
                continue
            if len(tokens) == 2 and tokens[0] == 'notes' and key == 'prior_identification':
                require(isinstance(value, str) and value in entity_ids,
                        f'unknown historical note entity binding: {child(base, key)}')
                # Historical mistaken recognition is never a current binding.
                # It is preserved and exposed separately in record lineage.
                continue
            if len(tokens) == 2 and tokens[0] == 'notes' and key == 'corrected_role_id':
                strict_id(value, child(base, key))
            elif key in BINDING_FIELDS: binding(value, child(base, key), key)
            else: unknown(value, child(base, key))
    else:
        # Untyped record shapes still require complete reference inspection;
        # lists nested inside list-valued domains must not bypass routing gates.
        unknown(record, base)
    return known, unsupported


def _validate_checkpoint(doc, path, segments, entity_ids):
    for field in ('entities', 'claims', 'utterances', 'scenes', 'notes', 'chronology', 'reviewed_segment_ids'):
        require(isinstance(doc.get(field), list), f'{path}: {field} must be an array')
    require(isinstance(doc.get('window_id'), str), f'{path}: window_id missing')
    rr = doc['reviewed_segment_ids']
    require(len(set(rr)) == len(rr) and all(r in segments for r in rr), f'{path}: invalid owned segment review IDs')
    for collection in ('entities', 'claims', 'utterances', 'scenes', 'chronology', 'evidence'):
        ids = []
        for record in doc.get(collection, []):
            require(isinstance(record, dict), f'{path}: invalid {collection} record')
            rid = record.get(RECORD_ID_FIELDS[collection])
            require(isinstance(rid, str) and rid, f'{path}: missing {collection} record ID')
            ids.append(rid)
            if collection in {'claims', 'utterances', 'scenes', 'chronology'}:
                require(record.get('refs'), f'{path}: {collection} record missing evidence refs')
            if collection == 'utterances':
                text = record.get('text'); refs = record.get('refs', [])
                require(isinstance(text, str) and text and any(text in sep.join(segments[r]['text'] for r in refs)
                        for sep in (' ', '', '\n')), f'{path}: inexact utterance text')
                speaker = record.get('speaker')
                if isinstance(speaker, dict): speaker = speaker.get('id', speaker.get('local_id'))
                require(speaker is None or speaker in entity_ids, f'{path}: unknown resolved speaker')
        require(len(set(ids)) == len(ids), f'{path}: duplicate {collection} record ID')
    for collection in ('coverage', 'segment_coverage'):
        if collection in doc:
            covered = [c.get('segment_id') for c in doc[collection]]
            require(len(set(covered)) == len(covered) and set(covered) == set(rr), f'{path}: invalid coverage ledger')


def _acceptance(acceptance, review_files, decisions, proposals):
    if acceptance is None or acceptance == {}: acceptance = {'schema_version': 1, 'reviews': []}
    require(isinstance(acceptance, dict) and acceptance.get('schema_version') == 1
            and set(acceptance) <= {'schema_version', 'reviews'}, 'invalid acceptance ledger schema')
    entries = acceptance.get('reviews')
    require(isinstance(entries, list), 'acceptance reviews must be a list')
    accepted_d, accepted_p, labels, seen = set(), set(), {}, set()
    for entry in entries:
        require(isinstance(entry, dict) and set(entry) <= {'path', 'sha256', 'accepted_decision_ids',
                'accepted_proposal_ids', 'name_labels'}, 'unsupported acceptance entry')
        path = entry.get('path')
        require(path in review_files and path not in seen, 'unknown or duplicate accepted review')
        seen.add(path)
        require(entry.get('sha256') == review_files[path].sha256, f'stale accepted review hash: {path}')
        for key, lookup, dest in [('accepted_decision_ids', decisions, accepted_d),
                                   ('accepted_proposal_ids', proposals, accepted_p)]:
            selected = entry.get(key, [])
            require(isinstance(selected, list) and all(isinstance(v, str) for v in selected)
                    and len(set(selected)) == len(selected), f'duplicate/invalid {key}')
            for did in selected:
                require(did in lookup and lookup[did][0] == path and did not in dest, f'unknown/duplicate accepted ID: {did}')
                require(lookup[did][1].get('status') == 'supported', f'accepted ID is not supported: {did}')
                dest.add(did)
        explicit = entry.get('name_labels', {})
        require(isinstance(explicit, dict), 'name_labels must be an ID-to-label object')
        for did, label in explicit.items():
            require(did in accepted_d and decisions[did][0] == path
                    and decisions[did][1].get('operation') == 'name_label', 'label override is not an accepted name_label')
            require(isinstance(label, str) and bool(label.strip()), 'explicit name label must be nonempty')
            labels[did] = label
    return accepted_d, accepted_p, labels, copy.deepcopy(acceptance)


def _project(snapshot: Snapshot, acceptance: dict | None = None) -> dict:
    """Validate everything, then return an in-memory preview; never mutate inputs.

    Corrections and identity operations need independent, explicit acceptance.
    Accepted corrections do not implicitly accept their supporting identity link.
    """
    files, docs, segments, evidence_walk = _prepare(snapshot)
    checkpoints = {p: d for p, d in docs.items() if files[p].role == 'checkpoint'}
    reviews = {p: d for p, d in docs.items() if files[p].role == 'review'}
    registry, observations = {}, {}
    windows = set()
    for path, cp in checkpoints.items():
        require(isinstance(cp.get('entities'), list), f'{path}: entities missing')
        require(cp.get('window_id') not in windows, 'duplicate checkpoint window')
        windows.add(cp.get('window_id'))
        for i, ent in enumerate(cp['entities']):
            require(isinstance(ent, dict) and isinstance(ent.get('local_id'), str)
                    and isinstance(ent.get('kind'), str), f'{path}: invalid entity')
            eid = ent['local_id']
            typ = (ent['kind'], eid.startswith('form-') or ent['kind'] in {'form', 'beast_form', 'creature_form'}
                   or 'form_status' in ent or ent.get('form_id') == eid)
            if eid in registry: require(registry[eid] == typ, f'incompatible raw entity types: {eid}')
            registry[eid] = typ
            observations.setdefault(eid, []).append({'checkpoint': path, 'checkpoint_sha256': files[path].sha256,
                'json_pointer': f'/entities/{i}', 'original_entity_id': eid, 'name': ent.get('name'),
                'aliases': copy.deepcopy(ent.get('aliases', [])), 'original_kind': ent['kind']})
    global_records, owned = set(), set()
    record_namespaces, local_record_namespaces = {}, {}
    for path, cp in checkpoints.items():
        local_record_namespaces[path] = {}
        _validate_checkpoint(cp, path, segments, registry)
        for sid in cp['reviewed_segment_ids']:
            require(sid not in owned, f'duplicate segment ownership: {sid}')
            owned.add(sid)
        for collection, id_key in RECORD_ID_FIELDS.items():
            if collection in {'entities', 'coverage', 'segment_coverage'}: continue
            for record in cp.get(collection, []):
                rid = record.get(id_key) if isinstance(record, dict) else None
                if rid is None: continue
                require((collection, rid) not in global_records, f'duplicate global record ID: {rid}')
                global_records.add((collection, rid))
                record_namespaces.setdefault(rid, set()).add(collection)
                local_record_namespaces[path].setdefault(rid, set()).add(collection)
    decisions, proposals = {}, {}
    for path, review in reviews.items():
        for field, lookup, id_key in [('decisions', decisions, 'decision_id'),
                                      ('scoped_reference_corrections', proposals, 'proposal_id')]:
            require(isinstance(review.get(field, []), list), f'{path}: {field} must be array')
            for record in review.get(field, []):
                require(isinstance(record, dict), f'invalid {field} record')
                rid = record.get(id_key)
                require(isinstance(rid, str) and rid and rid not in lookup, f'duplicate/missing {id_key}: {rid}')
                require(record.get('status') in {'supported', 'uncertain', 'rejected'}, f'invalid proposal status: {rid}')
                ev = record.get('evidence')
                require(isinstance(ev, list) and len(ev) > 0
                        and all(isinstance(e, dict) and isinstance(e.get('spans'), list)
                                and len(e['spans']) > 0 for e in ev),
                        f'{rid}: exact source evidence spans required')
                lookup[rid] = (path, record)
    for did, (path, d) in decisions.items():
        require(d.get('operation') in {'same_entity', 'name_label', 'keep_separate'}, f'unknown operation: {did}')
        sources = d.get('source_entity_ids')
        require(isinstance(sources, list) and sources and len(set(sources)) == len(sources)
                and all(s in registry for s in sources), f'{did}: unknown/duplicate source entity')
        target = d.get('target_entity_id')
        require(target is None or target in registry, f'{did}: target entity does not exist')
        for descriptor in d.get('checkpoints', []):
            cp = descriptor.get('path')
            require(cp in checkpoints and descriptor.get('sha256') == files[cp].sha256, f'{did}: stale checkpoint authority')
    # Verify every proposed patch, even if pending; missing label payload alone is
    # allowed pending, since the parent may explicitly supply it on acceptance.
    patch_meta = {}
    for pid, (path, p) in proposals.items():
        cp_path = p.get('checkpoint', p.get('path'))
        require(cp_path in checkpoints and p.get('checkpoint_sha256', p.get('sha256')) == files[cp_path].sha256,
                f'{pid}: stale correction checkpoint')
        require(p.get('decision_id') in decisions and decisions[p['decision_id']][0] == path,
                f'{pid}: unknown/cross-review supporting decision')
        tokens = pointer_tokens(p.get('json_pointer'))
        require(len(tokens) >= 3 and tokens[0] in PATCH_COLLECTIONS
                and p.get('record_kind') == tokens[0], f'{pid}: protected/unsupported patch collection')
        base = '/' + '/'.join(escaped(t) for t in tokens[:2])
        record = at_pointer(checkpoints[cp_path], base)
        require(isinstance(record, dict), f'{pid}: patch record is not an object')
        id_field = RECORD_ID_FIELDS.get(tokens[0])
        require(id_field and p.get('record_id') == record.get(id_field), f'{pid}: wrong original record ID')
        known, _ = _binding_leaves(record, base, registry,
                                   local_record_namespaces[cp_path], record_namespaces)
        leaves = {ptr: (val, nullable) for ptr, val, nullable in known}
        require(p['json_pointer'] in leaves, f'{pid}: protected or unsupported entity-binding field')
        before, nullable = leaves[p['json_pointer']]
        require(before == p.get('expected_before') and 'expected_before' in p,
                f'{pid}: original binding precondition failed')
        require('proposed_after' in p, f'{pid}: missing proposed_after')
        after = p['proposed_after']
        require((after is None and nullable) or (isinstance(after, str) and after in registry),
                f'{pid}: unknown target or nonnullable binding')
        if after is not None and before is not None:
            require(registry[after] == registry[before], f'{pid}: incompatible correction entity types')
        patch_meta[pid] = (cp_path, base, before, after)
    review_files = {p: files[p] for p in reviews}
    accepted_d, accepted_p, label_overrides, accepted_ledger = _acceptance(acceptance, review_files, decisions, proposals)
    # A correction cannot launder an uncertain/rejected supporting interpretation.
    for pid in accepted_p:
        require(decisions[proposals[pid][1]['decision_id']][1]['status'] == 'supported',
                f'{pid}: supporting interpretation is not supported')
    links, edge_decisions, constraints = {}, {}, []
    for did in sorted(accepted_d):
        d = decisions[did][1];op = d['operation'];src = d['source_entity_ids'];target = d.get('target_entity_id')
        if op == 'same_entity':
            require(target is not None, f'{did}: same_entity requires target')
            for old in src:
                require(old != target, f'{did}: self-link cycle')
                require(old not in links, f'{did}: duplicate/conflicting identity source: {old}')
                require(registry[old] == registry[target], f'{did}: incompatible species/individual/form/entity types')
                links[old] = target;edge_decisions[old] = did
        elif op == 'keep_separate':
            members = sorted(set(src + ([target] if target else [])))
            require(len(members) >= 2, f'{did}: separation needs distinct entities')
            constraints.append({'decision_id': did, 'entity_ids': members})
    canonical, chains = {}, {}
    for eid in sorted(registry):
        current, visited, chain = eid, set(), []
        while current in links:
            require(current not in visited, f'identity cycle involving {current}')
            visited.add(current);chain.append(edge_decisions[current]);current = links[current]
        canonical[eid] = current;chains[eid] = chain
    for constraint in constraints:
        members = constraint['entity_ids']
        require(len({canonical[e] for e in members}) == len(members),
                f'transitive keep_separate conflict: {constraint["decision_id"]}')
    labels, label_lineage = {}, {}
    for did in sorted(accepted_d):
        d = decisions[did][1]
        if d['operation'] != 'name_label': continue
        target = d.get('target_entity_id')
        require(target is not None, f'{did}: name_label requires explicit target')
        payload = d.get('label')
        if 'name_label' in d:
            require(isinstance(d['name_label'], dict), f'{did}: invalid name_label payload')
            payload = d['name_label'].get('label')
        override = label_overrides.get(did)
        require(payload is None or isinstance(payload, str), f'{did}: invalid label payload')
        require(not (payload is not None and override is not None and payload != override), f'{did}: conflicting explicit labels')
        label = override if override is not None else payload
        require(isinstance(label, str) and label.strip(), f'{did}: explicit name-label payload required')
        eid = canonical[target]
        require(eid not in labels or labels[eid] == label, f'{did}: conflicting canonical name labels')
        labels[eid] = label;label_lineage.setdefault(eid, []).append(did)
    projected = copy.deepcopy(checkpoints)
    scoped = {};annotations=[];seen_pointers=set()
    for pid in sorted(accepted_p):
        path, p = proposals[pid];cp_path, base, before, after = patch_meta[pid]
        key = (cp_path, p['json_pointer'])
        require(key not in seen_pointers, f'duplicate/conflicting scoped correction: {key}')
        seen_pointers.add(key)
        tokens = pointer_tokens(p['json_pointer']);parent_ptr='/'+'/'.join(escaped(t) for t in tokens[:-1])
        container = at_pointer(projected[cp_path], parent_ptr)
        if isinstance(container, list): container[int(tokens[-1])] = after
        else: container[tokens[-1]] = after
        scoped[key] = {'proposal_id': pid, 'decision_id': p['decision_id'], 'review': path,
                       'review_sha256': files[path].sha256, 'record_kind': p['record_kind'],
                       'record_id': p['record_id'], 'evidence': copy.deepcopy(p['evidence']),
                       'expected_before': before, 'proposed_after': after}
        if p.get('preserve_epistemic_fact') is not None:
            annotations.append({'checkpoint': cp_path, 'record_id': p['record_id'],
                'json_pointer': p['json_pointer'], **scoped[key],
                'preserve_epistemic_fact': copy.deepcopy(p['preserve_epistemic_fact'])})
    routing_issues, lineage = [], []
    for cp_path, cp in checkpoints.items():
        for collection, records in cp.items():
            if collection in ROOT_HISTORY_FIELDS: continue
            if not isinstance(records, list):
                # Unknown top-level mappings/scalars cannot hide entity references.
                for ptr, value in _unsupported_entity_leaves(records, child('', collection), registry):
                    issue = {'checkpoint': cp_path, 'json_pointer': ptr, 'original_entity_id': value,
                             'would_route_to': canonical[value], 'status': 'unsupported_binding_route'}
                    require(canonical[value] == value, f'unsupported reference needs routing: {cp_path}{ptr}')
                    routing_issues.append(issue)
                continue
            for i, record in enumerate(records):
                base = f'/{escaped(collection)}/{i}'
                original_leaves, unsupported = (_binding_leaves(record, base, registry,
                    local_record_namespaces[cp_path], record_namespaces)
                    if collection in SUPPORTED_RECORD_COLLECTIONS else ([], _unsupported_entity_leaves(record, base, registry)))
                original_by_ptr = {ptr: val for ptr, val, nullable in original_leaves}
                current = at_pointer(projected[cp_path], base)
                current_leaves, current_unsupported = (_binding_leaves(current, base, registry,
                    local_record_namespaces[cp_path], record_namespaces)
                    if collection in SUPPORTED_RECORD_COLLECTIONS else ([], _unsupported_entity_leaves(current, base, registry)))
                bindings = []
                for ptr, value, nullable in current_leaves:
                    new = canonical.get(value, value)
                    change = scoped.get((cp_path, ptr))
                    binding = {'json_pointer': ptr, 'original': original_by_ptr.get(ptr),
                        'scoped': value, 'canonical': new, 'decision_ids': chains.get(value, []),
                        'scoped_proposal': copy.deepcopy(change)}
                    bindings.append(binding)
                    tokens = pointer_tokens(ptr);container = at_pointer(projected[cp_path], '/'+'/'.join(escaped(t) for t in tokens[:-1]))
                    if isinstance(container, list):container[int(tokens[-1])] = new
                    else:container[tokens[-1]] = new
                if collection in SUPPORTED_RECORD_COLLECTIONS:
                    # Canonical/scoped targets may introduce a record/entity
                    # namespace collision even when the original leaf was valid.
                    _binding_leaves(current, base, registry,
                                    local_record_namespaces[cp_path], record_namespaces)
                for ptr, value in current_unsupported:
                    issue = {'checkpoint': cp_path, 'json_pointer': ptr, 'original_entity_id': value,
                             'would_route_to': canonical[value], 'status': 'unsupported_binding_route'}
                    require(canonical[value] == value, f'unsupported reference needs routing: {cp_path}{ptr}')
                    routing_issues.append(issue)
                rid = record.get(RECORD_ID_FIELDS.get(collection, ''), None) if isinstance(record, dict) else None
                historical_bindings = []
                if collection == 'notes' and isinstance(record, dict) and 'prior_identification' in record:
                    old = record['prior_identification']
                    historical_bindings.append({'json_pointer': child(base, 'prior_identification'),
                        'original': old, 'scoped': old, 'canonical': old, 'decision_ids': [],
                        'routing_policy': 'preserve_historical_mistaken_recognition',
                        'policy_reference': 'editorial/clasificacion-campos-historicos-P03-W0001.json'})
                lineage.append({'checkpoint': cp_path, 'checkpoint_sha256': files[cp_path].sha256,
                    'record_kind': collection, 'record_id': rid, 'json_pointer': base,
                    'bindings': bindings, 'historical_bindings': historical_bindings})
                if _asr_quality_annotation(record, collection, registry):
                    lineage[-1]['literal_annotations'] = [{
                        'json_pointer': child(base, 'source_artifact'),
                        'original': record['source_artifact'], 'preserved': current['source_artifact'],
                        'routing_policy': 'preserve_parent_classified_asr_quality_annotation',
                        'policy_reference': 'editorial/reconciliation/global-adapter/source-artifact-classification.json'}]
                if _anatomy_annotation(record, collection, registry):
                    lineage[-1]['literal_annotations'] = [{
                        'json_pointer': child(base, 'body_part'),
                        'original': record['body_part'], 'preserved': current['body_part'],
                        'routing_policy': 'preserve_parent_classified_anatomical_metadata',
                        'policy_reference': 'editorial/reconciliation/global-adapter/body-part-classification.json'}]
                if _simultaneous_group_annotation(record, collection, registry):
                    lineage[-1].setdefault('literal_annotations', []).append({
                        'json_pointer': child(base, 'simultaneous_group'),
                        'original': record['simultaneous_group'], 'preserved': current['simultaneous_group'],
                        'routing_policy': 'preserve_parent_classified_simultaneous_turn_group_token',
                        'policy_reference': 'editorial/reconciliation/core-adapter/simultaneous-literal-policy.json',
                        'policy_sha256': 'eaeff30486b363411ee571af04272a88e2eb73b4878856a4b245b1affe22f850'})
    grouped = {}
    for eid in sorted(registry):grouped.setdefault(canonical[eid], []).append(eid)
    groups=[]
    for eid, members in sorted(grouped.items()):
        obs = [dict(copy.deepcopy(o), canonical_entity_id=eid, decision_ids=chains[member])
               for member in members for o in observations[member]]
        groups.append({'canonical_id': eid, 'kind': registry[eid][0], 'is_form_reference': registry[eid][1],
            'member_ids': members, 'display_label': labels.get(eid, observations[eid][0]['name']),
            'label_decision_ids': label_lineage.get(eid, []), 'observations': obs})
    provenance = [{'path': f.path, 'resolved_path': str(f.resolved_path), 'role': f.role,
                   'format': f.format, 'part': f.part, 'sha256': f.sha256} for f in snapshot.files]
    identity_operations = [{'decision_id': did, 'review': decisions[did][0],
        'review_sha256': files[decisions[did][0]].sha256, 'operation': copy.deepcopy(decisions[did][1])}
        for did in sorted(accepted_d)]
    return {'schema_version': 1, 'status': 'preview_only', 'semantic_approval': 'external_acceptance_only',
        'input_snapshot': {'manifest_path': str(snapshot.manifest_path), 'manifest_sha256': snapshot.manifest_sha256,
            'files': provenance, 'acceptance_sha256': sha256(json_bytes(accepted_ledger)),
            'snapshot_sha256': sha256(json_bytes({'files': provenance, 'acceptance': accepted_ledger}))},
        'acceptance': accepted_ledger, 'canonical_map': canonical, 'canonical_groups': groups,
        'projected_checkpoints': projected, 'record_lineage': lineage, 'identity_lineage': identity_operations,
        'scoped_correction_lineage': [dict(checkpoint=cp, json_pointer=ptr, **v) for (cp,ptr),v in sorted(scoped.items())],
        'epistemic_annotations': annotations, 'keep_separate_constraints': constraints,
        'pending_decisions': [{'review': p, 'review_sha256': files[p].sha256, 'decision': copy.deepcopy(d)}
                              for did,(p,d) in sorted(decisions.items()) if did not in accepted_d],
        'pending_proposals': [{'review': p, 'review_sha256': files[p].sha256, 'proposal': copy.deepcopy(d)}
                              for pid,(p,d) in sorted(proposals.items()) if pid not in accepted_p],
        'open_issues': [{'review': p, 'review_sha256': files[p].sha256, 'issue': copy.deepcopy(issue)}
                        for p,d in reviews.items() for issue in d.get('open_issues', [])],
        'routing_issues': routing_issues,
        'limits': ['No independent semantic audit.', 'No raw observation, text, evidence or temporal kind rewritten.',
                   'No global renderer invoked; preview only.', 'Historical retrieval-index hashes are not live authorities.']}


def project(snapshot: Snapshot, acceptance: dict | None = None) -> dict:
    """Validate a frozen snapshot and explicit acceptance, returning a derived copy.

    No acceptance means no changes. All corrupt/conflicting/unsupported inputs
    raise ReconciliationError; no partial result is returned.
    """
    try:
        return _project(snapshot, acceptance)
    except ReconciliationError:
        raise
    except (KeyError, IndexError, TypeError, OSError, UnicodeError) as exc:
        raise ReconciliationError(f'invalid reconciliation input: {exc}') from exc


def write_preview(snapshot: Snapshot, result: dict, destination: str | Path,
                  extra_protected_paths=()) -> Path:
    """Atomically create one NEW dedicated directory. Never replace existing output."""
    dest = Path(destination).resolve()
    forbidden = [snapshot.root / 'atlas', snapshot.root / 'scripts', snapshot.root / 'editorial']
    files = [f.resolved_path for f in snapshot.files] + [snapshot.manifest_path]
    files += [Path(p).resolve() for p in extra_protected_paths]
    for protected in forbidden:
        protected = protected.resolve()
        require(not dest.is_relative_to(protected) and not protected.is_relative_to(dest),
                f'preview destination overlaps protected project outputs: {dest}')
    for protected in files:
        require(dest != protected and not protected.is_relative_to(dest),
                f'preview destination overlaps input: {dest}')
        # Source parent directories are not output destinations either.
        require(dest != protected.parent, f'preview destination is an input directory: {dest}')
    require(not dest.exists(), f'preview destination already exists: {dest}')
    require(dest.parent.is_dir(), 'preview parent must already exist')
    require(result.get('status') == 'preview_only' and result.get('input_snapshot', {}).get('manifest_sha256')
            == snapshot.manifest_sha256, 'preview result does not bind this snapshot')
    stage = Path(tempfile.mkdtemp(prefix='.reconciliation-preview-', dir=dest.parent))
    try:
        (stage/'projection.json').write_bytes(json_bytes(result))
        (stage/'README.txt').write_text('Reversible reconciliation preview only. No source or extraction changed.\n'
            'Acceptance comes from the separate parent ledger; this is not final verification.\n')
        # Reserve a new directory exclusively, then atomically replace our own
        # empty reservation with the complete staged directory.
        dest.mkdir()
        try:
            os.replace(stage, dest)
        except BaseException:
            dest.rmdir()
            raise
    finally: shutil.rmtree(stage, ignore_errors=True)
    return dest


def main(argv=None) -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--acceptance', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args=parser.parse_args(argv)
    try:
        snapshot=load_snapshot(args.root,args.snapshot)
        ledger=None;raw_acceptance=None
        if args.acceptance:
            raw_acceptance=args.acceptance.read_bytes();ledger=parse_json(raw_acceptance,str(args.acceptance))
        result=project(snapshot,ledger)
        if raw_acceptance is not None:
            result['input_snapshot']['acceptance_file_sha256']=sha256(raw_acceptance)
        write_preview(snapshot,result,args.out,[args.acceptance] if args.acceptance else [])
        print(json.dumps({'status':'preview_only','destination':str(args.out.resolve()),
            'accepted_decisions':len(result['identity_lineage']),
            'accepted_scoped_proposals':len(result['scoped_correction_lineage']),
            'pending_decisions':len(result['pending_decisions']),
            'snapshot_sha256':result['input_snapshot']['snapshot_sha256']},sort_keys=True))
        return 0
    except (ReconciliationError,OSError,KeyError,TypeError) as exc:
        print(f'Reconciliation rejected: {exc}',file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())

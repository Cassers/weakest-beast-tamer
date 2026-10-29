#!/usr/bin/env python3
"""Build parent-owned review reports; never modify extraction checkpoints or apply identities."""
import collections
import datetime
import hashlib
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent


def read(path):
    return json.loads((PROJECT / path).read_text())


def write(path, data):
    target = PROJECT / path
    temporary = target.with_name(target.name + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(target)


def entity_id(entity):
    return entity.get('entity_id') or entity.get('local_id') or entity.get('id')


def main():
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    plan, windows = read('editorial/plan-extraccion.json'), read('atlas/windows.json')
    window_map = {w['id']: w for w in windows}
    artifacts, kinds = [], collections.defaultdict(set)
    snapshot_errors, snapshot_windows = [], set()
    labels = collections.defaultdict(lambda: collections.defaultdict(list))
    enum_errors = []
    for path in sorted((PROJECT / 'atlas/extractions').glob('P*.json')):
        raw = path.read_bytes()
        artifact = json.loads(raw)
        relative = str(path.relative_to(PROJECT))
        digest = hashlib.sha256(raw).hexdigest()
        wid = artifact.get('window_id')
        if wid != path.stem or wid not in window_map:
            snapshot_errors.append('filename or known-window mismatch ' + relative)
        if wid in snapshot_windows:
            snapshot_errors.append('duplicate window ' + str(wid))
        snapshot_windows.add(wid)
        artifacts.append((relative, artifact, digest))
        for entity in artifact.get('entities', []):
            eid, kind = entity_id(entity), entity.get('kind')
            kinds[eid].add(kind)
            surfaces = [entity.get('name')] + list(entity.get('aliases') or [])
            for surface in set(s for s in surfaces if isinstance(s, str) and s.strip()):
                labels[kind, surface.strip().casefold()][eid].append({
                    'window_id': artifact['window_id'], 'checkpoint': relative,
                    'checkpoint_sha256': digest, 'surface': surface, 'refs': entity.get('refs', [])})
        for claim in artifact.get('claims', []):
            for field, allowed in [('basis', {'explicit', 'inferred'}),
                                   ('modality', {'depicted', 'reported', 'hypothetical', 'uncertain'})]:
                if claim.get(field) not in allowed:
                    enum_errors.append({'window': artifact['window_id'], 'claim_id': claim.get('claim_id'),
                                        'field': field, 'value': claim.get(field)})

    by_window = {a['window_id']: a for _, a, _ in artifacts}
    results = []
    for owner, config in plan['owners'].items():
        excluded = config.get('pilot_done', []) + config.get('exclude', [])
        assigned = [w['id'] for w in windows if w['part'] in config['parts'] and w['id'] not in excluded]
        journal = read(config['progress'])
        saved = journal.get('completed_window_ids', journal.get('completed_ids', []))
        errors = []
        if saved != assigned[:len(saved)]:
            errors.append('journal is not assigned contiguous prefix')
        if len(saved) != len(set(saved)) or any(not wid for wid in saved):
            errors.append('duplicate or null journal IDs')
        if saved and journal.get('last_window') != saved[-1]:
            errors.append('last_window mismatch')
        for wid in saved:
            if wid not in by_window:
                # A reader may publish its next checkpoint after our snapshot; check it directly.
                path = PROJECT / 'atlas/extractions' / (wid + '.json')
                if not path.exists() or json.loads(path.read_bytes()).get('window_id') != wid:
                    errors.append('missing or mismatched checkpoint ' + wid)
        results.append({'owner': owner, 'saved_owned_windows': len(saved),
                        'last_window': journal.get('last_window'), 'assigned_windows': len(assigned),
                        'status': 'FAIL' if errors else 'PASS', 'errors': errors})
    collisions = {eid: sorted(values, key=str) for eid, values in kinds.items() if len(values) > 1}
    passed = not snapshot_errors and not collisions and not enum_errors and all(r['status'] == 'PASS' for r in results)
    audit = {'checked_at_utc': now, 'review_type': 'structural_checkpoint_journal_continuity',
             'status': 'PASS' if passed else 'FAIL', 'checkpoint_files_scanned': len(artifacts),
             'results': results, 'snapshot_window_errors': snapshot_errors, 'cross_window_kind_collisions': collisions,
             'claim_provenance_enum_errors': enum_errors,
             'resolved_modality_review': 'editorial/revision-modalidad-18claims.json',
             'scope_limit': 'Structural ownership continuity, identity/kind consistency and claim basis/modality values only; not semantic correctness, new reading, or audio completeness.'}
    write('editorial/auditoria-continuidad-checkpoints.json', audit)

    proposals, retractions = [], []
    for path, artifact, digest in artifacts:
        wid = artifact['window_id']
        local_entities = {entity_id(e): e for e in artifact.get('entities', [])}

        def checks(record, roles):
            errors = ['missing ' + role if not eid else 'unknown entity ' + str(eid)
                      for role, eid in roles.items() if not eid or eid not in kinds]
            refs = record.get('refs', [])
            if not refs:
                errors.append('missing refs')
            elif not window_map[wid]['owned_first_id'] <= refs[0] <= window_map[wid]['owned_last_id']:
                errors.append('first ref not owned')
            return errors

        for index, record in enumerate(artifact.get('identity_resolutions', []), 1):
            canonical_key = next((key for key in ['canonical_entity', 'canonical_id'] if key in record), None)
            prior_key = next((key for key in ['prior_entity_id', 'prior_role_id'] if key in record), None)
            canonical = record.get(canonical_key)
            single = canonical_key is not None and prior_key is None and canonical in local_entities
            roles = {'canonical_entity': canonical}
            keys = {'canonical_entity': canonical_key}
            if not single:
                roles['prior_entity_id'] = record.get(prior_key)
                keys['prior_entity_id'] = prior_key
            errors = checks(record, roles)
            if not canonical_key or (not single and not prior_key):
                errors.append('UNRECOGNIZED_ROLE_SCHEMA')
            proposal = {'proposal_id': f'{wid}-identity-{index:03}', 'window_id': wid,
                        'checkpoint': path, 'checkpoint_sha256': digest, 'original_record': record,
                        'proposal_kind': 'single_entity_label_update_candidate' if single else 'identity_link_candidate',
                        'normalized_entity_roles': roles, 'original_role_keys': keys,
                        'review_status': 'pending_global_reconciliation',
                        'structural_checks': 'PASS' if not errors else 'NEEDS_REVIEW',
                        'structural_errors': errors, 'applied': False}
            if single:
                proposal['current_entity_observation'] = local_entities[canonical]
                proposal['classification_note'] = 'One existing entity ID supplied; no second ID or merge claimed. Same-checkpoint label observation retained. This classification is not semantic approval of the name/role continuity.'
            proposals.append(proposal)
        for index, record in enumerate(artifact.get('notes', []), 1):
            if isinstance(record, dict) and ('prior_identification' in record or 'corrected_role_id' in record):
                roles = {key: record[key] for key in ['prior_identification', 'corrected_role_id'] if key in record}
                errors = checks(record, roles)
                retractions.append({'note_id': f'{wid}-negative-identity-note-{index:03}', 'window_id': wid,
                                    'checkpoint': path, 'checkpoint_sha256': digest, 'original_record': record,
                                    'review_status': 'priority_pending_global_reconciliation',
                                    'structural_checks': 'PASS' if not errors else 'NEEDS_REVIEW',
                                    'structural_errors': errors, 'applied': False,
                                    'required_final_review': 'Review prior captive-based utterance, appearance, relationship and scene attribution against the full evidence chain, including later explicit identities. Preserve earlier mistaken recognition separately; candidates are not confirmed names.'})
    write('editorial/propuestas-identidad-checkpoints.json', {
        'generated_at_utc': now, 'checkpoint_files_scanned': len(artifacts),
        'proposals': proposals, 'negative_identity_notes': retractions,
        'scope_limit': 'Lossless reader proposal/retraction index; no approved or applied merges. Source hashes bind records to the exact bytes parsed. Single-entity label updates require no invented prior ID. Re-scan all artifacts/notes at final reconciliation; structural checks do not prove identity or semantic correctness.'})
    buckets = [{'kind': kind, 'retrieval_label': label, 'entity_ids': sorted(records),
                'observations_by_entity': dict(records), 'status': 'retrieval_only_identity_unreviewed', 'applied': False}
               for (kind, label), records in sorted(labels.items(), key=lambda item: (str(item[0][0]), item[0][1]))
               if len(records) > 1]
    write('editorial/candidatos-reconciliacion-por-etiqueta.json', {
        'generated_at_utc': now, 'checkpoint_files_scanned': len(artifacts),
        'candidate_bucket_count': len(buckets), 'candidate_buckets': buckets,
        'scope_limit': 'Manual reconciliation preparation only. Outer whitespace stripping/case-folding aids retrieval, never proves identity. Raw labels, refs and checkpoint hashes retained. Names/titles/species labels can refer to distinct entities. No merges, semantic reading or coverage added; unnamed-role continuity still needs original claims/notes. Regenerate at final freeze.'})
    kind_inventory, mode_inventory = collections.defaultdict(list), collections.defaultdict(list)
    missing_links = []
    for path, artifact, digest in artifacts:
        for entity in artifact.get('entities', []):
            kind_inventory[str(entity.get('kind'))].append({
                'window_id': artifact['window_id'], 'entity_id': entity_id(entity),
                'checkpoint': path, 'checkpoint_sha256': digest})
        for event in artifact.get('chronology', []):
            mode_inventory[str(event.get('temporal_mode'))].append({
                'window_id': artifact['window_id'], 'event_id': event.get('event_id'),
                'refs': event.get('refs', []), 'checkpoint': path, 'checkpoint_sha256': digest})
        for field, key in [('claims', 'claim_id'), ('utterances', 'utterance_id'), ('scenes', 'scene_id')]:
            for record in artifact.get(field, []):
                if not record.get('event_ids') and not record.get('event_id'):
                    missing_links.append({'window_id': artifact['window_id'], 'field': field,
                                          'record_id': record.get(key), 'checkpoint': path})
    write('editorial/preauditoria-esquemas-reconciliacion.json', {
        'generated_at_utc': now, 'checkpoint_files_scanned': len(artifacts),
        'status': 'preparatory_inventory_not_final_audit',
        'entity_observation_kind_counts': {key: len(rows) for key, rows in kind_inventory.items()},
        'entity_observations_by_raw_kind': dict(kind_inventory),
        'temporal_mode_counts': {key: len(rows) for key, rows in mode_inventory.items()},
        'events_by_raw_temporal_mode': dict(mode_inventory),
        'missing_event_link_review_candidates': missing_links,
        'required_final_review': 'Review display routing for raw entity kinds, including individuals/forms/species, uncertain biological referents, legendary/forged/depicted entities and geographical/political objects. Preserve raw kinds and uncertainty; do not force uncertain referents into real creatures/places. Reconcile extended temporal modes with chronology axes while retaining originals and epistemic provenance. No silent alias/type/form conversion.',
        'scope_limit': 'Descriptive structural inventory only; non-core labels and missing links are review candidates, not proven semantic errors or omitted reading. No schema/canon/checkpoint changes or added extraction coverage. Regenerate at final freeze.'})
    errors = [{'id': row.get('proposal_id', row.get('note_id')), 'errors': row['structural_errors']}
              for row in proposals + retractions if row['structural_errors']]
    print(json.dumps({'audit': audit, 'identity_proposals': len(proposals), 'retractions': len(retractions),
                      'identity_structural_errors': errors, 'retrieval_buckets': len(buckets)}, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())

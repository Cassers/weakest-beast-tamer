# Local atlas tooling

Requires Python 3 standard library with SQLite FTS5. Uses no network, installed packages, paid services or audio copies.

Run from this project's directory:

```sh
python3 scripts/atlas.py build
python3 scripts/atlas.py verify
python3 scripts/atlas.py search '"Ren"' --limit 10
python3 scripts/atlas.py validate atlas/extractions/P01-W0001.json
python3 scripts/atlas.py validate --registry editorial/entities.json
python3 -m unittest discover -s scripts -p 'test_atlas.py' -v
```

`--atlas /absolute/output/path` goes before the command when needed. Canonical input locations are explicit in `canonical_sources()` and the project brief. The builder rejects incomplete inputs, changed source hashes/paths, changed window policy and tampered outputs on resume. It never resets existing extraction progress. Every generated immutable artifact has a SHA-256 in `atlas/manifest.json`; the manifest is published last after atomic file replacement. A fresh build and each resume verify verbatim text and complete, unique window ownership against the canonical sources.

Canonical JSONL rows are exactly `{id,part,index,start,end,text}`. `index` is zero-based; stable IDs are one-based. Raw text has no trimming, correction or normalization. Word counts use Python whitespace splitting. Diagnostic ASR warnings and discarded segments are source metadata; only the source's canonical `segments` array participates in the partition.

`atlas/windows.json` contains the exact required keys: `id`, `part`, `owned_first_id`, `owned_last_id`, `owned_segment_count`, `context_first_id`, `context_last_id`, `path`, `owned_words`. Windows own 200 original segments, except the final smaller window in each part; they include up to 25 context segments on either side within that part. Text files label every segment `OWNED` or `CONTEXT` and retain the original English.

SQLite tables: `sources`, `segments`, `windows`, `window_ownership`, `segment_fts` (FTS5), `metadata`. `window_ownership.segment_id` is the primary key; every canonical segment has exactly one owner. Search only retrieves raw text; it makes no semantic or identity decisions.

An extraction artifact must have this shape (placeholder values below are illustrative):

```json
{
  "window_id": "P01-W0001",
  "reviewed_segment_ids": ["all and only this window's owned segment IDs"],
  "entities": [{"local_id": "local-person-1", "name": "verbatim mention", "kind": "character", "aliases": []}],
  "claims": [{"subject": "local-person-1", "predicate": "description", "value": "Spanish claim", "basis": "explicit", "refs": ["P01-S000001"], "quote": "Exact English substring"}],
  "utterances": [{"refs": ["P01-S000001"], "text": "English utterance", "kind": "speech", "speaker": null, "candidates": [], "attribution": "unresolved"}],
  "scenes": [{"refs": ["P01-S000001"], "description": "Spanish scene description"}],
  "notes": []
}
```

The validator requires the six root arrays, a known window, exact owned review coverage without duplicates, valid nonempty `refs` arrays wherever present, and refs for each claim/utterance/scene. References may cite owned segments or this window's context, including context segments owned by the next/previous window. Context segments must never appear in `reviewed_segment_ids`.

Every `quote` must be a nonempty exact substring of cited raw text, with segment boundaries joined by a space, newline or direct concatenation. Whitespace inside each original segment is preserved. Quote normalization/paraphrase is rejected. Speaker IDs must exist in that artifact's entities (`local_id`) or the supplied registry; unresolved speaker is `null`, with candidates/attribution recorded separately. Registry formats: entity array, `{"entities": [...]}`, ID-keyed object, or entity record with `id`/`local_id`.

Validation deliberately leaves entity/claim extensions flexible for the pilot. It does not establish truth, resolve names, check semantic exhaustiveness or approve dialogue attribution. It does not update `Progreso.json`. Duplicate extraction windows in one validation batch are rejected. `validate` without explicit paths checks `atlas/extractions/*.json`; an empty set is an error, never a claim of complete extraction.

Tests use tiny temporary sources. They cover byte-identical raw text, complete partition, context bounds, FTS, idempotence, source/output tamper rejection, exact quotes, missing/duplicate/extra review IDs, unknown refs and speaker IDs, and truthful initial progress.

## Provisional YouTube supplements

```sh
python3 scripts/atlas.py append-supplements
```

The accepted pasted transcripts are appended as provisional **P12/P13**. This numbering follows the user's supplied order, not external canon verification. Their manifest metadata marks `source_quality: lower_youtube_autotranscript`, `part_order: provisional_user` and `canonical_part_number_confirmed: false`. Existing P01–P11 IDs, canonical text, readable files, window files and ownership remain unchanged. Combined SQLite and window manifests extend the exact original prefix. Existing extraction artifacts and reviewed-progress counts are preserved; total counts and source hashes extend to include the supplements.

The parser recognizes a leading visible `M:SS` or `HH:MM:SS`, removes only its exact duplicated Spanish accessibility label, and retains the remaining text verbatim. Each segment's start comes directly from that visible timestamp. Its end is the next segment's start: **a derived interval boundary, not a precise speech end**. The final segment's end is `null` in JSONL/SQLite and `unknown` in readable text. These labels have integer-second precision. P01–P11 keep their original Whisper start/end values.

Every supplementary raw byte is preserved in `atlas/supplementary/P12-raw.txt` / `P13-raw.txt` and covered by the manifest hash. Parse journals retain every original line including its line terminator, classification, timestamp/accessibility label and segment ID where applicable. Chapter headers become separate `P12-C000001`-style events in the `*-chapters.json` files; they are never assigned as dialogue. Blank lines remain in the journal. The exact footer `Sincronizar con el tiempo del video` is explicitly classified as interface metadata. Unknown nonempty lines remain in the parser's journal and cause preflight failure; the corpus is not promoted.

Append preflight verifies the current corpus, compares all existing source records/windows/text artifacts with the staged prefix, rejects changed existing paths/parts and requires contiguous new parts. A deterministic normalized-text hash and sampled word-8-gram check rejects obvious near-entire copies. This is a duplicate-data check, not identity or canon resolution. Results are recorded in `supplementary/duplicate-audit.json`.

Promotion uses atomic file replacement with durable backups and a rollback journal; the manifest is the final commit marker. A failed promotion rolls back. If the process is interrupted, rerunning `append-supplements` restores the prior committed corpus before retrying, or cleans up an already committed extension. Do not run competing corpus mutations during promotion. `build` and `verify` subsequently recognize all registered source paths; a repeated append is a verification-only no-op.

Current supplementary coverage: P12 4,754 timed text lines + 128 chapter headers + 1 blank + 1 footer = all 4,884 raw lines; P13 4,748 + 113 + 1 + 1 = all 4,863 raw lines. Unparsed nonempty lines: zero. Visible timestamps run 00:00:00–10:04:51 for P12 and 00:00:00–10:02:51 for P13; both final ends are unknown.

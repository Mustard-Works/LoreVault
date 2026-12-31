---
id: OPR.99.0.3.1
slice: 01-conflict-core
mission: v030
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Create src/lorevault/checks.py with the handoff's Conflict, the read path, the live-edge set, the merge resolver and run_all_checks with its D12 order, and implement the structural rules LV-CHK-002, LV-CHK-004 and LV-CHK-006."
depends_on: []
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: vault_checks
parent: lorevault
hacf_touches: [src/lorevault/checks.py, tests/test_checks.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_checks.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Conflict core and the structural rules

## Intent

Create `src/lorevault/checks.py` with the handoff's `Conflict`, the read path, the live-edge set, the merge resolver and `run_all_checks`, with its D12 order, and implement the structural rules LV-CHK-002, LV-CHK-004 and LV-CHK-006.

## Covers

US2, US4, US6, US9

## 1. The Confidence Mandate

**Score: 9/10.** The contract is fixed by these sections of the mission spec:
- §2: D1 live edges, D7 and D7a merges, D10, D11 and D12;
- §5.1: imports, data flow and `Conflict`;
- §5.4: the 002, 004 and 006 rows and the formatting;
- §5.10: R50, R58, R62, R63 and R65.

None of it depends on Q1 or Q2. This slice builds the helpers that slices 02 and 03 consume (R69),
so their interfaces must be private functions with the docstring-level contract below.

## Mini-requirements

1. **US9, `Conflict`.**
   - It is the handoff's frozen dataclass, with the field order unchanged.
   - `__post_init__` raises `ValueError` when `rule_id` fails `re.fullmatch(r"LV-CHK-00[1-6]")`,
     `severity` is not `info`, `warn` or `quarantine`, `event_id` or `summary` is empty, or
     `entity_id == ""`.
2. **US9, the read path.**
   - One fresh cursor with `row_factory = None` loads `entities`, `hyperedges`, `incidences`,
     `observations` and `observation_about`, with plain `SELECT ... ORDER BY`.
   - `bytes` text is decoded as UTF-8.
   - Afterwards, `total_changes`, `row_factory`, `text_factory` and `in_transaction` are
     unchanged.
   - An index with no `observation_about` raises `sqlite3.OperationalError`.
3. **The helpers.**
   - The live-edge set: canonical edges that no canonical edge names in `supersedes` (D1).
   - The merge resolver, which maps an id to:
     - its final non-merged id;
     - "missing";
     - or "broken at Z" (null `merged_into`, a missing target, or a loop) (D7, D7a).
   - Both are private, and slices 02 and 03 use them.
4. **US9, `run_all_checks(conn)`.** It concatenates the six rule functions' results, sorts them by
   `(rule_id, event_id, entity_id or "", summary)` and removes exact duplicates. The 001, 003 and
   005 functions are stubs returning `[]` until slices 02 and 03.
5. **US2, LV-CHK-002 per §5.4.**
   - (a) a missing S;
   - (b) a cycle, reported once on its smallest canonical id, with the walk following every
     status; a self-cycle counts;
   - (c) `E.session_recorded < S.session_recorded`, with S of any status.
   - Silent for an equal session, a valid chain, a cycle with no canonical member, and an edge that
     enters a cycle without being on it (R63).
   - The summary templates are exactly the §5.4 ones.
6. **US4, LV-CHK-004 per §5.4** over every canonical edge, including superseded ones. It checks
   incidences and `about` entries, with one conflict per (edge, id).
   - A missing id is `quarantine`.
   - A merged id that resolves is `info`, with the summary naming the final id.
   - A broken chain is `quarantine`, with the summary naming where it breaks.
   - A `provisional:` id is never reported.
7. **US6, LV-CHK-006 per §5.4** over live edges.
   - `provenance.confidence < 0.85` gives one conflict with `entity_id None`. This includes the
     integer `0`. `0.85` does not fire, and neither does an absent confidence.
   - Each distinct `provisional:` id in incidences or `about` gives one conflict with
     `entity_id` = that id.
8. **Imports.**
   - `checks.py` imports only the §5.1 list.
   - The mirrored `ENTITY_STATUSES` and the prefix split each carry a comment naming `schema.py`.

## 3. Implementation Plan (Task List)

- [x] Task 1: `Conflict` with `__post_init__` validation (requirement 1).
- [x] Task 2: `_load(conn)`: a fresh cursor, the five selects, UTF-8 decoding of `bytes`, and the
  maps (edges by id, incidences by edge, observations by edge, `about` by observation, entities by
  id).
- [x] Task 3: `_live_edges(...)` and `_resolve(entity_id, ...)` (requirement 3).
- [x] Task 4: `_chk_002`, `_chk_004` and `_chk_006`, plus stubs `_chk_001`, `_chk_003` and
  `_chk_005`. Then `run_all_checks`, with the sort and duplicate removal.
- [x] Task 5: `tests/test_checks.py`, with a small `tmp_path` vault-builder helper shared by later
  slices:
  - T2: (a), (b) two-cycle, self-cycle, non-canonical-only cycle, cycle entry, (c) with S
    quarantined, equal session, valid chain;
  - T4: missing incidence and `about`, resolving merge, broken null, missing and loop chains,
    `provisional:` not reported, superseded edge still reported;
  - T6: `0.84`, `0`, `0.85`, absent, `provisional:` incidence and `about`, superseded edge silent;
  - T10: `Conflict` validation (including `entity_id=""` and `"LV-CHK-0011"`); two runs equal; the
    connection invariants under the default factory, `sqlite3.Row`, a dict factory and
    `text_factory = bytes`; a pre-v0.2.0 index raising `OperationalError`; mirrored
    `ENTITY_STATUSES` equal to `schema.ENTITY_STATUSES`; the AST import walk.
- [ ] Task 6: Run `tests/test_checks.py` and then the whole suite through the heavy-job lease
  (exit 75 = busy, retry).

## 4. The Negative Space (Constraints)

- **DO NOT** write to the database, change any connection attribute, or leave a transaction open.
- **DO NOT** import `compiler`, `schema` or `queries` in `checks.py`, or anything outside §5.1's
  list.
- **DO NOT** use window functions, JSON SQL functions, or any variable in SQL text.
- **DO NOT** change `schema.py`, `compiler.py`, `queries.py` or the sample vault.
- **DO NOT** treat an absent confidence as low, or report a `provisional:` id under 004.
- **DO NOT** implement 001, 003, 005 or the queue here.

## Proof contract

- [ ] `pytest tests/test_checks.py` exits 0 via the lease, with T2, T4, T6 and T10 each asserting the entire returned list.
- [ ] T10 shows `Conflict` rejecting a bad `rule_id`, a bad severity, an empty `event_id` or `summary`, and `entity_id=""`; equal results under four factory settings; and unchanged connection attributes.
- [ ] The AST import walk passes, and the mirrored `ENTITY_STATUSES` equals `schema.ENTITY_STATUSES`.
- [ ] The whole suite exits 0 via the lease, with no v0.1.0 or v0.2.0 test changed.

## Source material

- `missions/v030/SPEC.md` §2 (D1, D7, D7a, D10-D12), §5.1, §5.4, §5.6 (T2, T4, T6, T10), §5.10 (R50, R58, R62, R63, R65, R69).
- `docs/handoff/v0.3.0.md` (the `Conflict` dataclass and the rule matrix).
- `src/lorevault/compiler.py` (DDL and column names) and `src/lorevault/queries.py` (`_select`, the v0.2.0 read pattern).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- none. Runs first: slices 02, 03 and 04 build on `checks.py` and its helpers.

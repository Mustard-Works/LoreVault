---
id: OPR.99.0.2.2
slice: 02-observer-know
mission: v020
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Build queries.py's observer and canon read paths and what_does_observer_know with validation, the call-time SQLite guard and connection hygiene, proven by the handoff gates and a canary sweep (PROVISIONAL on Q1)."
depends_on: []
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: vault_queries
parent: lorevault
hacf_touches: [src/lorevault/queries.py, src/lorevault/__init__.py, tests/test_queries.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_queries.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Observer and canon read paths (PROVISIONAL Q1)

## Intent

Build `queries.py`'s two read paths and `what_does_observer_know`: the handoff's visibility-mask CTE for every non-dm observer, the canon path for `"dm"`, input validation, the call-time SQLite guard and connection hygiene, proven by the handoff gates and a canary sweep.

## Covers

US1, US2, US3, US4, US7, US8

## 1. The Confidence Mandate

**Score: 9/10.** The CTE, row keys, validation and tests are pinned in mission §5.1, §5.4, §5.5 and
§5.6. **PROVISIONAL on Q1 = A** (mission §2, §2.1): the canon path joins the dm CTE with `LEFT JOIN`.
Under **Q1 = B** it becomes `JOIN` (dm sees only edges with a winning dm observation, dm projection
fields never `null`) and test 3 asserts that instead; row keys, the observer path and every other
test are unchanged. Q2 does not touch this slice.

## Mini-requirements

1. US1: on the sample vault, `what_does_observer_know(conn, "party", 12)` returns
   `evt:duke_poisoned` with `certainty == "suspected"`, a projection containing the faction name
   read from the compiled `entities` row of `faction:rival_faction`, and no string (recursive walk,
   case-insensitive) containing `vance`, `pale chamberlain` or `lord_vance`.
2. US2: at session 14 the same call returns `certainty == "certain"` and a projection naming Lord
   Vance, and no row carries the session-12 projection; a later, less certain observation wins; a
   same-session tie goes to the later list entry.
3. US3: on a `tmp_path` vault with one quarantined and one retracted edge (each with `party`, a
   faction and `dm` observations), the quarantined edge is absent by default and present with
   `include_quarantined=True` for all three observers; the retracted edge is absent either way.
4. US4 `[Q1]`: `what_does_observer_know(conn, "dm", 12)` returns canon rows (§5.4 keys, in order)
   for every visible edge with `session_recorded <= 12`; `evt:harvest_feast` has `null`
   `known_from_session`, `certainty` and `projection`; `incidences` sorted by `(entity_id, role)`.
5. Observer rows have exactly the §5.4 observer-row keys in order, with no `kind` (R28): an edge
   `evt:vance_poisons_duke` of `kind: rumor` observed by `party` returns its id and no `kind`.
6. Knowledge time (R32): an edge recorded at 15 with a party observation known from 5 is absent
   for `party` and `dm` at 5..14 and present at 15.
7. US7 (this slice's half, R43): mission §5.6 test 6's canary sweep over
   `what_does_observer_know` finds zero foreign canaries and exact key sets.
8. US8: results equal under `row_factory` `None`, `sqlite3.Row`, a dict factory and
   `text_factory = bytes`; connection attributes, `total_changes` and `in_transaction` unchanged.
9. Inputs (§5.5, R36): `ValueError` for an empty observer, `-1`, `2**63`; `TypeError` for `True`
   and `"12"`; unknown observer → `[]`; quotes in an observer id bind safely; `"DM"` gets the
   observer path. With `sqlite_version_info` patched to `(3, 24, 0)` after import, the call raises
   `RuntimeError` naming the version.

## 3. Implementation Plan (Task List)

- [ ] Task 1: `src/lorevault/queries.py` module docstring, imports `sqlite3` and `typing` only;
  `_check_sqlite()` (call-time), `_check_observer()`, `_check_session()`.
- [ ] Task 2: `_statuses(include_quarantined)` from two literals; the shared CTE text; the observer
  SQL string (CTE ⋈ `hyperedges` for status, `world_*`, `session_recorded` filter).
- [ ] Task 3: the canon SQL string (`hyperedges` filtered, `LEFT JOIN` the dm CTE `[Q1]`) and a
  second `SELECT` on `incidences` for the returned edge ids, assembled in Python.
- [ ] Task 4: `_rows(conn, sql, params)` on a fresh cursor with `row_factory = None`, decoding
  `bytes` as UTF-8; build dicts in §5.4 key order.
- [ ] Task 5: `what_does_observer_know(conn, observer_id, as_of_session, include_quarantined=False)`
  sorted by `edge_id`; export it in `src/lorevault/__init__.py` `__all__`.
- [ ] Task 6: `tests/test_queries.py`: a sample-vault fixture compiled into `tmp_path`, a
  team-invented quarantine vault, the canary vault builder (shared by slice 04), and the tests for
  requirements 1-9.
- [ ] Task 7: Run the whole `tests/` tree through the host's heavy-job queue (lease).

## 4. The Negative Space (Constraints)

- **DO NOT** return `kind`, `summary`, `incidences`, `provenance_json`, `session_recorded` or
  `supersedes` on an observer row, and **DO NOT** read `kind`, `summary`, `incidences`,
  `provenance_json` or another observer's observations on the observer path.
- **DO NOT** interpolate any argument into SQL; **DO NOT** use `NULLS`, JSON functions or SQL newer
  than 3.25.
- **DO NOT** change `conn.row_factory`, `conn.text_factory`, write, or leave a transaction open.
- **DO NOT** import `compiler.py` or `schema.py` from `queries.py`.
- **DO NOT** build `get_entity_history` or `get_timeline` here (slice 04), or bump the version
  (slice 05).
- **DO NOT** write `lorevault.db` into the repository.

## Proof contract

- [ ] `pytest tests/test_queries.py` exits 0 via the lease, with named tests for requirements 1-9.
- [ ] The AC1 test shows the faction name taken from the compiled `entities` row and the recursive leak walk over every string value.
- [ ] The canary sweep reports its counts (observers × sessions × settings) and zero foreign canaries, and every observer with data is non-empty in some session.
- [ ] `grep -n -E 'NULLS|json_' src/lorevault/queries.py` finds nothing, and `queries.py` imports only `sqlite3` and `typing`.
- [ ] The whole suite exits 0 via the lease (v0.1.0's tests untouched).

## Source material

- `missions/v020/SPEC.md` §2, §2.1, §5.1, §5.4, §5.5, §5.6 (tests 1, 2, 3, 6, 7, 8, 9, 10, 11, 12), §5.10 R28, R32-R37, R43-R45.
- `docs/handoff/v0.2.0.md` (signatures, visibility-mask invariant, AC1-AC3).
- `docs/schema.md` ("Observation ids").

## Intent visual

N/A (non-visual slice).

## Status

- compiled (PROVISIONAL on Q1 = A)

## Dependencies

- none (`queries.py` is new; slice 03 touches disjoint files).

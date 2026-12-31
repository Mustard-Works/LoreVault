---
id: OPR.99.0.2.3
slice: 03-observation-about
mission: v020
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Add an optional add-only about list of entity ids to observations, validated in schema.py, compiled into a new observation_about table, written on the sample vault's party observations and documented, with no v0.1.0 table, column or value changed (PROVISIONAL on Q2; dropped under Q2 = B)."
depends_on: [OPR.99.0.2.1]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: vault_compiler
parent: lorevault
hacf_touches: [src/lorevault/schema.py, src/lorevault/compiler.py, docs/schema.md, tests/test_schema.py, tests/test_compiler.py, tests/fixtures/sample_vault/events/harvest_feast.yaml, tests/fixtures/sample_vault/events/duke_poisoned.yaml]
hacf_oracle: [[python3, "-m", pytest, tests/test_schema.py, tests/test_compiler.py, "-q"], [python3, ".agents/scripts/hyper_data.py", validate]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Observation `about` field (PROVISIONAL Q2)

## Intent

Add an optional, add-only `about` list of entity ids to observations: validated in `schema.py`, compiled into a new `observation_about` table, written on the sample vault's party observations, and documented in `docs/schema.md`, without changing any v0.1.0 table, column or value.

## Covers

US5

## 1. The Confidence Mandate

**Score: 9/10.** The field rules, DDL, sample lines and test changes are pinned in mission
§5.5.2 and §5.10 R30, R31, R38. **PROVISIONAL on Q2 = A.** Under **Q2 = B** this slice is dropped
entirely and slice 04 no longer depends on it. Q1 does not touch it.

## Mini-requirements

1. US5 (linkage half): an observation may carry `about: [<entity id>, ...]`; absent and `[]` parse
   to the same record; each entry passes the ADR-0005 id check used for an incidence's `entity`;
   a non-list, a non-id entry, or a duplicate entry is a `SchemaError` with the file's `.path`
   and a field like `observations[1].about[2]` (the duplicate message names the first index); a
   `dm` observation may carry it.
2. `compile_vault` creates `observation_about (observation_id INTEGER NOT NULL, entity_id TEXT NOT
   NULL, PRIMARY KEY (observation_id, entity_id))` with no FOREIGN KEY and no extra index, filled
   in `(observation_id, entity_id)` order; the four v0.1.0 tables, their columns and
   `idx_obs_lookup` are byte-for-byte the same DDL.
3. R30: `tests/test_compiler.py`'s `TABLES`, `ORDER` (`observation_id, entity_id`) and `COLUMNS`
   gain `observation_about`, so `dump_tables` and the US7 object-set test accept it; no existing
   expected row of the four tables changes; the `"FOREIGN" not in` assertion stays.
4. The sample vault's party observations gain exactly the `about` lists of mission §5.5.2; the
   compiled `observation_about` rows for the sample vault are pinned by an exact-row test; no
   other value in the vault changes.
5. `docs/schema.md` documents `about` (meaning: the entities this observer associates with the
   event in this projection; it may be wrong) and the authoring rule of R28.

## 3. Implementation Plan (Task List)

- [ ] Task 1: `schema.py`: `about` in the observation's allowed fields; `_parse_about()` mirroring
  `_parse_incidences`' list, id and duplicate checks; the observation record gains
  `about: tuple[str, ...] = ()`.
- [ ] Task 2: `compiler.py`: the `observation_about` DDL after the v0.1.0 DDL; insert rows after
  each observation's id is known, sorted by `entity_id`.
- [ ] Task 3: `tests/test_schema.py`: cases for absent, `[]`, a valid list, a non-list, a bad id, a
  duplicate, and a `dm` observation with `about`.
- [ ] Task 4: `tests/test_compiler.py`: R30's three constants; an exact-row test of the sample
  vault's `observation_about`; a check that the four v0.1.0 tables' DDL is unchanged.
- [ ] Task 5: `tests/fixtures/sample_vault/events/harvest_feast.yaml` and `duke_poisoned.yaml`:
  add the `about` lines (a flow-style line may be rewritten to hold the key; no value changes).
- [ ] Task 6: `docs/schema.md`: the field table row, its rules, Forward compatibility (add-only),
  and the authoring rule.
- [ ] Task 7: `python3 .agents/scripts/hyper_data.py validate` exits 0; run the whole `tests/`
  tree through the lease.

## 4. The Negative Space (Constraints)

- **DO NOT** change the four v0.1.0 tables, their columns, `idx_obs_lookup`, or any existing
  sample-vault value.
- **DO NOT** declare a FOREIGN KEY or reject an `about` id that names no entity (ADR-0003).
- **DO NOT** add an index on `observation_about` or `incidences` (R38).
- **DO NOT** add `about` to dm observations in the sample vault.
- **DO NOT** touch `queries.py` (slices 02, 04).

## Proof contract

- [ ] `pytest tests/test_schema.py tests/test_compiler.py` exits 0 via the lease, with named tests for requirements 1-4.
- [ ] `git diff` of the four v0.1.0 tables' DDL strings in `compiler.py` is empty, and `grep -n -E 'FOREIGN|REFERENCES' src/lorevault/compiler.py` finds nothing.
- [ ] `git diff tests/fixtures/sample_vault/` shows only added `about` content (no removed or changed value).
- [ ] `python3 .agents/scripts/hyper_data.py validate` exits 0.
- [ ] The whole suite exits 0 via the lease.

## Source material

- `missions/v020/SPEC.md` §2 (Q2), §5.5.2, §5.9 V2 and V5, §5.10 R30, R31, R38.
- `docs/schema.md`; `src/lorevault/schema.py` (`_parse_incidences`); `tests/test_compiler.py:18-25, 342-377`.

## Intent visual

N/A (non-visual slice).

## Status

- compiled (PROVISIONAL on Q2 = A; dropped under Q2 = B)

## Dependencies

- OPR.99.0.2.1 (slice 01: the strict int resolver in the same `schema.py` and `docs/schema.md`). `[Q2]` Dropped entirely under Q2 = B.

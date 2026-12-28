---
id: OPR.99.0.1.3
slice: 03-schema
mission: v010
status: active
stage: wip
verified: "2026-12-28 against scaffold (hyper_scope slice create)"
created: "2026-12-28"
intent: "Implement schema.py (strict YAML loader, frozen record dataclasses, SchemaError) and docs/schema.md so one entity or event file either becomes a validated record or fails with a precise, bounded message (PROVISIONAL on Q1-Q3)."
depends_on: [OPR.99.0.1.1]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: vault_schema
parent: lorevault
hacf_touches: [src/lorevault/schema.py, docs/schema.md, tests/test_schema.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_schema.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Record schema

## Intent

Implement `schema.py` (strict YAML loader, frozen record dataclasses, `SchemaError`) and `docs/schema.md` so that one entity or event file's text either becomes a validated record or fails with a precise, bounded message.

## Covers

US4, US5

## 1. The Confidence Mandate

**Score: 9/10.** Every field, bound, enum and error case is pinned in mission §5.4. The slice is
**PROVISIONAL** on three of TJ's answers (`qitem-20261228082928-99de745ff19df321`), compiled with the
Recommended options:

- **Q1 = A (int world_time).** Under **B**: `world_time.start`/`end` become non-empty strings
  matching `^-?\d{4,}-\d{2}-\d{2}$`, the int64 bound no longer applies to them, the `WorldTime`
  field types become `str`, and `docs/schema.md` documents lexical ordering. Under **C**: int or
  finite float (not bool, not NaN/inf). Tests for `world_time` change accordingly.
- **Q2 = A (six statuses).** Under **B**: drop `destroyed` and `consumed` from the entity status
  enum; `docs/schema.md` says v0.3.0 reads them from `tags`; the enum test changes.
- **Q3 = A (one record per file).** Under **B**: `load_records()` accepts a mapping or a non-empty
  list of mappings and returns a list, and each record's error path gains `[index]`.

Executed before TJ answers, a non-Recommended answer becomes a fix slice; unexecuted, a replan.

## Mini-requirements

1. US4: `docs/schema.md` documents every field of both record types (required/optional, type,
   default, enum, bounds), the id grammar and prefix convention, known non-enforced values, the
   file rules (mission §5.4.1), the observation-id note (§5.5.2), and the forward-compatibility note
   (later alias-visibility and lifecycle fields are additive only), with one complete example
   entity and one complete example event. A test asserts every field name `schema.py` accepts
   appears in `docs/schema.md`.
2. US5 (record-level half): `schema.py` raises `SchemaError` with `.path` and `.field` for §5.4.4
   cases 1-6, 8 and 9, each with its own test; messages use the vault-relative path passed in and
   render offending values as a type name plus at most 60 characters of a scalar `repr`.

## 3. Implementation Plan (Task List)

- [ ] Task 1: `SchemaError(ValueError)` with `__init__(path: str, field: str | None, message: str)`,
  attributes `.path`, `.field`, and `str(err) == f"{path}: {field}: {message}"` (field `-` when None).
  A helper `describe(value)` returns the bounded rendering (F-12).
- [ ] Task 2: `StrictLoader(yaml.SafeLoader)` whose mapping constructor raises on a duplicate key
  (registered for the default mapping tag). `load_record(text: str, path: str) -> dict` parses with
  it, wraps `yaml.YAMLError` as `SchemaError`, requires exactly one document whose top level is a
  mapping (PROVISIONAL Q3 = A), and rejects empty documents.
- [ ] Task 3: Field checkers: non-empty str; id grammar `^[a-z][a-z0-9_]*:[A-Za-z0-9_.:\-]+$`
  (`re.fullmatch`); int that is not bool within [-2^63, 2^63-1] with per-field lower bounds
  (session ints >= 0, `line_range` items >= 1); finite number in [0, 1] for `confidence`; list of
  non-empty str; enum membership.
- [ ] Task 4: Frozen dataclasses `Provenance`, `WorldTime`, `Incidence`, `Observation`,
  `EntityRecord`, `EventRecord`, and `parse_entity(data, path)` / `parse_event(data, path)` applying
  mission §5.4.2/§5.4.3 exactly: unknown keys rejected at every level, defaults applied, entity
  provenance without `confidence`, duplicate `(entity, role)` in one event rejected (case 8).
- [ ] Task 5: `docs/schema.md` per Mini-requirement 1; mark the Q1/Q2/Q3-dependent rows with a
  short "pending decision" note only in this slice's proof, not in the doc (the doc states the rule
  as built).
- [ ] Task 6: `tests/test_schema.py`: one test per case (1-6, 8, 9) including every YAML trap
  listed in §5.4.4 case 2 and the id cases of case 5 (`npc:a/b`, `npc:../x`, a control
  character); the bounded-message test (a 10 kB string and a YAML alias-expanded list in a str
  field produce a message under 200 characters); the docs-coverage test; a valid full entity
  and event round-trip to the expected dataclasses.
- [ ] Task 7: Run `tests/test_schema.py` and `tests/test_package.py` through the host's heavy-job
  queue (lease; command in the run record/brief).

## 4. The Negative Space (Constraints)

- **DO NOT** import `sqlite3` or know about tables in `schema.py`.
- **DO NOT** check references or cross-field meaning (`end < start`, dangling ids): shape only.
- **DO NOT** use `yaml.load` with an unsafe loader or `yaml.full_load`.
- **DO NOT** turn `certainty`, `role`, `observer`, `type` or the id prefix into enums.
- **DO NOT** export anything from `lorevault/__init__.py` yet (slice 04 does).
- **DO NOT** put an absolute path, home path or the fixture faction name in messages, docs or tests.

## Proof contract

- [ ] `pytest tests/test_schema.py` exits 0 via the lease, with one named test per §5.4.4 case 1-6, 8, 9.
- [ ] The docs-coverage test passes: every accepted field name appears in `docs/schema.md`.
- [ ] A duplicate-key file and a 10 kB-value file each raise `SchemaError` whose `str()` is under 200 characters and starts with the vault-relative path.
- [ ] The proof records which rows are PROVISIONAL (Q1 world_time type, Q2 status enum, Q3 one mapping per file).

## Source material

- `missions/v010/SPEC.md` §1 (shape, never meaning), §2 (provisional table), §5.4, §5.10 R5-R9, R12, R14.
- `docs/handoff/v0.1.0.md` (YAML schemas); `docs/handoff/v0.2.0.md`, `v0.3.0.md`, `v0.4.0.md` for fit only.

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.1.1 (slice 01: the package and the dev environment).

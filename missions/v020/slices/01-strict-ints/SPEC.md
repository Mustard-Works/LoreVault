---
id: OPR.99.0.2.1
slice: 01-strict-ints
mission: v020
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Make StrictLoader resolve only plain decimal integers so YAML 1.1 forms such as 010, 0x1F or 1:30 fail loudly in every int field, and correct docs/schema.md's id-prefix convention to the handoff's (v0.1.0 audit M1, L5)."
depends_on: []
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: vault_schema
parent: lorevault
hacf_touches: [src/lorevault/schema.py, tests/test_schema.py, docs/schema.md]
hacf_oracle: [[python3, "-m", pytest, tests/test_schema.py, tests/test_compiler.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Strict decimal integers and the prefix doc fix (v0.1.0 audit M1, L5)

## Intent

Make `StrictLoader` resolve only plain decimal integers, so YAML 1.1 forms such as `010`, `0x1F` or `1:30` stay strings and fail loudly in every int field (above all `known_from_session`, the axis v0.2.0 filters on), and correct `docs/schema.md`'s id-prefix convention to the handoff's.

## Covers

none: hardens v0.1.0's record schema (audit M1, L5) before v0.2.0's queries read it; no v0.2.0 story

## 1. The Confidence Mandate

**Score: 9/10.** Source: the lead's input to row `qitem-20261231184256-fdd5405a70887af3` (12-31
18:48Z) and the report-only v0.1.0 audit (`v010-shipped-audit.md`, M1 and L5 only; kept off this
repo). Evidence there: `created_session: 010` compiles to 8, `1:30` to 90, `0x1F` to 31, while
`08` fails. Rulings (mission §5.10 R48): the int pattern is the audit's
`^[-+]?(0|[1-9][0-9]*)$`, so `+5` stays accepted (its value does not change); only the int resolver
changes; the sexagesimal float resolver is left as it is (out of scope: the only float field,
`confidence`, is range-checked). Not affected by Q1 or Q2.

## Mini-requirements

1. M1: for every int field (`created_session`, `session_recorded`, `known_from_session`,
   `world_time.start`, `world_time.end`, `provenance.line_range` items), each of `010`, `012`,
   `0x1F`, `0b11`, `0o17`, `1:30`, `1_000` written bare is a `SchemaError` whose field names that
   field ("expected an integer").
2. Still accepted with their decimal values: `0`, `7`, `-5`, `+5`, and the int64 bounds
   `-9223372036854775808` and `9223372036854775807` where the field's range allows them; the
   sample vault compiles to the same rows as before (the existing exact-row tests pass unchanged).
3. The change is local to `StrictLoader`: `yaml.SafeLoader`'s resolvers are unchanged after
   `import lorevault` (`yaml.safe_load("010") == 8` still holds in the test process).
4. `docs/schema.md` "Types in YAML" says integers are plain decimal and names the rejected forms
   (leading zeros, `0x`/`0o`/`0b`, `:` and `_`), with "quote it if you meant text".
5. L5: `docs/schema.md`'s prefix convention lists the handoff's `npc:`, `pc:`, `faction:`,
   `location:`, `item:`, `quest:`, `concept:` plus `evt:` for events, and its example uses
   `location:harbor_gate`.

## 3. Implementation Plan (Task List)

- [x] Task 1: In `schema.py`, give `StrictLoader` its own copy of `yaml_implicit_resolvers` (a
  per-first-character dict of lists; copy each list) with every `tag:yaml.org,2002:int` entry
  removed, then `StrictLoader.add_implicit_resolver("tag:yaml.org,2002:int",
  re.compile(r"^[-+]?(0|[1-9][0-9]*)$"), list("-+0123456789"))`.
- [x] Task 2: `tests/test_schema.py`: a test parametrized over (int field × bad form) for
  requirement 1, one over the accepted forms for requirement 2, and the `SafeLoader` isolation
  check for requirement 3.
- [x] Task 3: `docs/schema.md` edits for requirements 4 and 5.
- [ ] Task 4: Run the whole `tests/` tree through the host's heavy-job queue (lease).

## 4. The Negative Space (Constraints)

- **DO NOT** mutate `yaml.SafeLoader` or any loader but `StrictLoader`.
- **DO NOT** change any other resolver (bool, float, timestamp, null) or `_check_int`'s ranges.
- **DO NOT** change the compiler, the tables or any sample-vault value.
- **DO NOT** take on the audit's other findings (L1-L4); they are not v0.2.0 scope.
- **DO NOT** add a dependency (PyYAML only).

## Proof contract

- [ ] `pytest tests/test_schema.py` exits 0 via the lease, with the parametrized M1 test showing every (field, form) pair rejected at that field.
- [ ] The accepted-forms test shows `0`, `7`, `-5`, `+5` and both int64 bounds keep their values, and the `SafeLoader` isolation test passes.
- [ ] `grep -n -E 'loc:' docs/schema.md` finds nothing, and `grep -n 'location:' docs/schema.md` shows the prefix list and the example.
- [ ] The whole suite exits 0 via the lease, with `tests/test_compiler.py`'s exact-row tests unchanged.

## Source material

- `missions/v020/SPEC.md` §5.10 R48; the lead's 12-31 18:48Z input on the resolve row.
- `src/lorevault/schema.py` (`StrictLoader`, `_check_int`); `docs/schema.md` ("Types in YAML", prefix convention, example).
- `docs/handoff/v0.1.0.md` (entity prefix convention).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- none. Runs first: slice 03 also edits `schema.py` and `docs/schema.md`.

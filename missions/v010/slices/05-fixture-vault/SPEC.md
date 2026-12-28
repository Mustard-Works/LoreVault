---
id: OPR.99.0.1.5
slice: 05-fixture-vault
mission: v010
status: active
stage: wip
verified: "2026-12-28 against scaffold (hyper_scope slice create)"
created: "2026-12-28"
intent: "Hand-write the team-invented sample_vault, register it in SOURCES.yml as own, and pin it with determinism and exact-row tests, keeping the faction name a neutral placeholder (PROVISIONAL on Q1, Q3 and the faction name)."
depends_on: [OPR.99.0.1.4]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: vault_compiler
parent: lorevault
hacf_touches: ["tests/fixtures/sample_vault/**", SOURCES.yml, tests/test_compiler.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_compiler.py, "-q"], [python3, ".agents/scripts/hyper_data.py", validate]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Fixture vault

## Intent

Hand-write the team-invented `tests/fixtures/sample_vault/` that the v0.1.0 to v0.5.0 gates need, register it in `SOURCES.yml` as `own`, and pin it with the determinism and exact-row tests, keeping the faction's display name a neutral placeholder until TJ answers.

## Covers

US8, US9, US12

## 1. The Confidence Mandate

**Score: 9/10.** Content, the placeholder rule and the `SOURCES.yml` entry are pinned in mission
§5.9. **PROVISIONAL** on TJ's answers:

- **Q1 = A** (`qitem-20261228082928-99de745ff19df321`): `world_time.start`/`end` are integers
  (day ordinals). Under **B** they become zero-padded date strings, under **C** numbers; only the
  `world_time` lines of the event files and their expected-row assertions change.
- **Q3 = A**: one record per file. Under **B** nothing must change (one-per-file stays valid); the
  fixture may optionally gain one multi-record file and its assertions.
- **Z** (`qitem-20261228083315-346a3fc30d96a9f5`): the faction's display name is the token
  `FACTION_PLACEHOLDER`, neither "Zhentarim" (A) nor an invented name (B). After TJ answers, the
  swap is exactly two lines (below) and no test changes.
- Q2 does not affect this slice (it uses `active` and `deceased` only).

## Mini-requirements

1. US8: two compiles of `tests/fixtures/sample_vault` into separate files give identical
   `dump_tables()` output, and a copy of the vault whose files are written in reverse sort order
   into a fresh `tmp_path` directory gives the same dump.
2. US9: hand-written expected-row assertions pass for the key records: an `npc:` with no `status`
   reads back `active`; `evt:duke_poisoned`'s hyperedge columns; its incidences; its observations
   in id order (the `dm` one naming Lord Vance, the session-12 `party` one, `suspected`, containing
   the faction's compiled `name` and not `Vance`, the session-14 `party` one, `certain`, naming Lord
   Vance); one `quarantined` event; one `deceased` entity; an alias in canonical JSON.
3. US12 (data half): `SOURCES.yml` holds the fixture entry with verdict `own`;
   `python3 .agents/scripts/hyper_data.py validate` exits 0 and
   `python3 .agents/scripts/hyper_data.py verdict tests/fixtures/sample_vault/entities/lord_vance.yaml`
   reports `own`.

## 3. Implementation Plan (Task List)

- [x] Task 1: Entities, one file each: `duke_aldric.yaml` (`npc:duke_aldric`, `deceased`),
  `lord_vance.yaml` (`npc:lord_vance`, an alias), `rival_faction.yaml`
  (`faction:rival_faction`, `name: FACTION_PLACEHOLDER`), one `item:` (e.g. `item:silver_chalice`),
  one `location:` (e.g. `location:castle_marrow`), and one `pc:`. All names invented by the team;
  none from a published setting.
- [x] Task 2: Events: `duke_poisoned.yaml` (`evt:duke_poisoned`, `kind: event`, `world_time` with
  `calendar` and integer `start`, incidences for the duke, Lord Vance, the faction and the chalice,
  three observations: `dm` session 10 naming Lord Vance; `party` `known_from_session: 12`,
  `certainty: suspected`, projection "The party suspects FACTION_PLACEHOLDER poisoned the duke.";
  `party` `known_from_session: 14`, `certainty: certain`, naming Lord Vance). One more `canonical`
  event and one `status: quarantined` event (e.g. a `rumor`).
- [x] Task 3: `sessions/.gitkeep` (ignored by the compiler; it matches the Master Handoff tree).
- [x] Task 4: Add the `SOURCES.yml` entry from mission §5.9 (`glob`, `verdict: own`, `provenance`,
  `checked{by, on, how}`), with `allow_overlap` only if `hyper_data.py validate` asks for it. Run
  `validate` and `verdict` (Mini-requirement 3).
- [x] Task 5: In `tests/test_compiler.py`: the US8 two-compile and reverse-order tests; the US9
  row assertions. The faction's name is read from the compiled `entities` row of
  `faction:rival_faction`, never hard-coded; the session-12 projection must contain it.
- [x] Task 6: Run the whole `tests/` tree through the host's heavy-job queue (lease).

## 4. The Negative Space (Constraints)

- **DO NOT** write "Zhentarim" or any invented replacement name; `FACTION_PLACEHOLDER` appears in
  exactly two lines: `entities/rival_faction.yaml` (`name:`) and the session-12 projection in
  `events/duke_poisoned.yaml`.
- **DO NOT** use any name, place or text from a published game setting.
- **DO NOT** put inconsistent records (dangling refs, missing `supersedes`) in `sample_vault`;
  they stay in `tmp_path` vaults (slice 04).
- **DO NOT** write golden output files or anything under `tests/candidate_outputs/`.
- **DO NOT** hand-edit `SOURCES.yml` into a shape `hyper_data.py validate` rejects; run it before committing.

## Proof contract

- [ ] `pytest tests/test_compiler.py` exits 0 via the lease, including the US8 and US9 tests.
- [ ] `git grep -n FACTION_PLACEHOLDER` lists exactly two lines, both in `tests/fixtures/sample_vault/`.
- [ ] `hyper_data.py validate` exits 0 and `hyper_data.py verdict tests/fixtures/sample_vault/entities/lord_vance.yaml` reports `own`.
- [ ] The proof notes for TJ: the faction placeholder and the two lines that take the chosen name.

## Source material

- `missions/v010/SPEC.md` §5.9, §5.5.3, §5.10 R16, R17, R20.
- `docs/handoff/v0.2.0.md` acceptance 1-2 (session-12/14 projections); `docs/handoff/v0.5.0.md` (party/dm export split) for fit.
- `SOURCES.yml` (existing entry shape).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.1.4 (slice 04: `compile_vault` and `dump_tables()`).

---
id: OPR.99.0.2
mission: v020
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope mission create)"
created: "2026-12-31"
intent: "Add lorevault.queries: observer-scoped, point-in-time reads of the compiled SQLite index (what_does_observer_know, get_entity_history, get_timeline) that return what the dm, the party or any other observer knew at a given session, with no DM-only or future-session content in any non-dm result and quarantined events hidden by default, released as v0.2.0."
depends_on: []
hacf_schema: 1
hacf_type: SuperPRD
hacf_status: compiled
node_id: null
lore_refs: [ADR-0003, ADR-0005, STORY-0004]
hacf_source: {draft: spec/active/Draft_PRD.md}
---

# SuperPRD: LoreVault v0.2.0 (Epistemic Query Engine & Leakage Firewall)

## Intent

Add `lorevault.queries`: observer-scoped, point-in-time reads of the compiled SQLite index (`what_does_observer_know`, `get_entity_history`, `get_timeline`) that return what the dm, the party or any other observer knew at a given session, with no DM-only or future-session content in any non-dm result and quarantined events hidden by default, released as v0.2.0.

> **Planning only.** Lead rows `qitem-20261231183446-4b84b0cbc96bca74` and
> `qitem-20261231184256-fdd5405a70887af3` (12-31): the pipeline stops at this compiled mission.
> Nobody builds v0.2.0 until TJ or the lead says so.
>
> **PROVISIONAL on Q1 = A and Q2 = A** (TJ's answers pending; Q1 is with TJ, Q2 follows). §2 marks
> exactly which slices and clauses each answer touches, so a B answer is a targeted replan.

Inputs (read-only): `docs/handoff/v0.2.0.md`, `docs/handoff/LoreVault_Master_Handoff.md`,
`docs/handoff/v0.5.0.md` and `v1.0.0.md` (consumers only). Mediated from `spec/active/Draft_PRD.md`
(`85d84a0`) and `spec/active/RedTeam_Report.md` (`94b4dca`, 15 findings, all ruled; the trade-off
log is §5.10), plus the lead's v0.1.0 audit input (M1, L5; R48). Project rules: `CLAUDE.md` ("LoreVault: project rules").

## 1. Introduction & Goals

**Problem.** v0.1.0 compiles a vault into four tables (`entities`, `hyperedges`, `incidences`,
`observations`), but nothing reads them safely. An agent writing a party recap, or a script asking
"what did the Ashen Hand know at session 12?", has to hand-write SQL, and one wrong join puts a DM
secret or a session-14 reveal into a session-12 answer. The three-axis model (Master Handoff rule 6:
world time, session recorded, observer projections) is only worth something if the read side keeps
those axes apart.

**Solution overview.** v0.2.0 delivers:

1. `src/lorevault/queries.py` with the handoff's three functions. Each takes an open connection to
   a compiled index, an observer id and an `as_of_session`, and returns plain `list[dict]` rows.
2. A **leakage firewall**: a non-dm query reads only that observer's own observation rows, chosen by
   the handoff's visibility-mask CTE, and never returns a hyperedge's `kind`, `summary`,
   `incidences`, `session_recorded`, `supersedes` or provenance, or any row of another observer
   (§5.4).
3. Under Q2 = A, an add-only `about` list on observations, so a non-dm entity history never follows
   the DM's `incidences` (§5.5.2).
4. `tests/test_queries.py`: the handoff's four acceptance gates, a canary-token firewall sweep and
   the contract tests (§5.6).
5. `docs/queries.md`, the read-side contract, as `docs/schema.md` is the write-side one.
6. Release docs and the release gate (§5.8). Tag and push belong to the lead, under TJ's standing
   go (12-27, Q4 "A").

**Audience.** A trusted Python caller or agent reading campaign state (recap generators, the v0.4.0
`lore-keeper` skill), and the later consumers: v0.5.0's Foundry exporter and v1.0.0's `lorevault
query` subcommand.

**Guiding principle: absence is the firewall.** A non-dm result is built only from the observer's
own observation rows plus a small, named set of event fields that are visible to every observer of
the event (§5.4, R28). It never fetches DM content to redact it afterwards, because redaction fails
open when a new column or table appears. What is not selected cannot leak. The firewall prevents
accidental cross-observer reads among trusted callers; it is not authorization (R37).

## 2. Confidence Mandate

**Score: 9/10** for the build as compiled. The handoff fixes the signatures, the CTE and the gates;
the red team's 15 findings are all ruled (§5.10). The remaining point is TJ's two open answers,
which are isolated below and fully specified either way.

| # | Open (TJ) | Compiled as (PROVISIONAL) | Under the other answer |
|---|---|---|---|
| Q1 | What the `dm` view is | **A: canon view.** `dm` reads every visible-status edge with `session_recorded <= as_of_session` | **B:** `dm` reads only edges with a winning `dm` observation (§5.5.1 matrix). Touches slice 02 (inner join instead of left join, test 3), slice 04 (dm history edge set), slice 05 (wording). Row keys do not change. |
| Q2 | How a non-dm observer is linked to an entity | **A: `about` list on observations** | **B:** slice 03 is dropped; slice 04's non-dm `get_entity_history` raises `ValueError` (§5.5.1) and US5 is pinned by that refusal; slice 05 drops the `about` docs and records the linkage question as **blocking** for v0.5.0. |

**Clauses marked `[Q1]` or `[Q2]`** below are the ones a B answer replaces; every other clause holds
under any answer. Q2 = C (follow `incidences` for every observer) is rejected: it fails US5's
session-12 Vance check by construction (red team agrees).

### 2.1 The dm / non-dm matrix (RT-02)

| Cell | dm: edge set | dm: rows | dm: entity history | non-dm: entity history |
|---|---|---|---|---|
| **Q1 = A, Q2 = A (compiled)** | every visible edge, `session_recorded <= s` | canon row (§5.4); dm projection fields `null` when no dm observation is visible | follows `incidences`; canon row + `roles` | edges whose winning observation's `about` names the entity; observer row |
| Q1 = A, Q2 = B | as above | as above | as above | `ValueError` |
| Q1 = B, Q2 = A | edges with a winning dm observation (and `session_recorded <= s`) | canon row keys; dm projection fields never `null` | follows `incidences` within that edge set; canon row + `roles` | as Q2 = A |
| Q1 = B, Q2 = B | as Q1 = B | as Q1 = B | as Q1 = B | `ValueError` |

The dm row keys are the same in every cell, so one SQL string per path serves both Q1 answers; Q1
only switches the canon path's join to the dm CTE between `LEFT JOIN` (A) and `JOIN` (B). The dm
never follows `about` (its view is the DM's truth, so `incidences` leaks nothing to it); a `dm`
observation may carry `about`, which is stored and unused in v0.2.0.

### Decided (Draft D1-D6 as amended by the red team)

- **D1 (amended by R28).** A non-dm row carries the observer's projection plus `edge_id`, `status`
  and `world_*` only. `kind` moves to the canon row.
- **D2.** `include_quarantined` on all three functions, default `False`: as the handoff writes it on
  `what_does_observer_know` (positional or keyword), keyword-only on the other two.
- **D3.** `retracted` is never returned, to any observer. Deliberate; `docs/queries.md` says so.
- **D4.** Status has no session axis: a retraction at session 15 changes the session-12 answer for
  every observer. `docs/queries.md` says so on its first screen (R42).
- **D5.** `supersedes` is returned on canon rows, never followed (v0.3.0, `LV-CHK-002`).
- **D6.** The sample vault stays as v0.1.0 shipped it, except Q2 = A's `about` lines `[Q2]`. Every
  other case is built in `tmp_path` from team-invented records.

## 3. Scope

### In scope
- v0.1.0 hardening (lead input, 12-31 18:48Z; R48): `StrictLoader` resolves only plain decimal
  integers (audit M1) and `docs/schema.md`'s id-prefix convention matches the handoff (audit L5).
  The audit's other findings (L1-L4) are not v0.2.0 scope.
- `src/lorevault/queries.py`: the three functions, input validation, the SQLite version guard.
- `src/lorevault/__init__.py`: export the three functions in `__all__`; `__version__ = "0.2.0"`
  (slice 05).
- `tests/test_queries.py` (§5.6).
- `[Q2]` `src/lorevault/schema.py` (`about`), `src/lorevault/compiler.py` (`observation_about`),
  `docs/schema.md`, the sample vault's party observations, `tests/test_schema.py`,
  `tests/test_compiler.py` (including the widened object-set test, R30).
- `docs/queries.md`; `README.md` feature and roadmap lines; `docs/ROADMAP.md`; `CHANGELOG.md`
  `## [0.2.0]`; `docs/Living_Master_Plan.md` change log and Step 4 note.
- `pyproject.toml` and `tests/test_package.py` version `0.2.0`.
- The release gate (§5.8).

### Out of scope
- Fictional-calendar library evaluation; timed entity conditions (TJ 12-28 follow-ups).
- Consistency checks, supersession resolution, quarantine queue writing (v0.3.0).
- Alias resolution and `merged_into` (v0.4.0): `get_entity_history` matches the exact id only.
- Per-observer entity records: no function returns an `entities` row.
- Observer hierarchies: observer ids match exactly; `pc:wren_ashgrove` does not inherit `party`'s
  knowledge (documented, R46).
- A performance target or new index (R38).
- The CLI (v1.0.0) and the Foundry exporter (v0.5.0).
- Any database write and any LLM call.

## 4. User Stories (Atomic)

- **US1** As a recap agent, I want what the party knew at session 12 so that a recap cannot spoil the session-14 reveal. *Acceptance:* On the sample vault, `what_does_observer_know(conn, "party", 12)` returns `evt:duke_poisoned` with `certainty == "suspected"` and a projection containing the faction `name` read from the compiled `entities` row of `faction:rival_faction` (the Ashen Hand, R25), and no string anywhere in the result contains `vance`, `pale chamberlain` or `lord_vance` (case-insensitive, recursive walk). (Handoff AC1.) P0.
- **US2** As a recap agent, I want the latest knowledge to win so that later reveals replace earlier suspicions. *Acceptance:* `what_does_observer_know(conn, "party", 14)` returns `evt:duke_poisoned` with `certainty == "certain"` and a projection naming Lord Vance; no row carries the session-12 projection. A later observation that lowers certainty still wins. (Handoff AC2.) P0.
- **US3** As a caller, I want quarantined events hidden unless I ask so that unvetted lore stays out of answers. *Acceptance:* For `party`, a faction and `dm`, and each function, a quarantined edge with a matching observation is absent by default and present with `include_quarantined=True`; a `retracted` edge is absent either way. (Handoff AC3.) P0.
- **US4** As the DM, I want the DM view at a session so that I see the canon as it stood. `[Q1]` *Acceptance:* `what_does_observer_know(conn, "dm", 12)` returns every visible-status edge with `session_recorded <= 12` as canon rows, with dm projection fields filled where a dm observation is visible and `null` where not (`evt:harvest_feast`). P0.
- **US5** As a caller, I want one entity's history through an observer's eyes so that I can describe a character without leaking. `[Q2]` *Acceptance:* The party's history of `npc:lord_vance` is empty at 12 and holds `evt:duke_poisoned` at 14; of `faction:rival_faction`, holds it at 12 and is empty at 14 (current belief, R39); the dm history follows `incidences` and lists each role. P0.
- **US6** As a caller, I want a timeline in world order so that a recap reads in story order. *Acceptance:* `get_timeline` returns the same edge set as `what_does_observer_know` for the same arguments, ordered per §5.5; an `order_by` outside the allowed set raises `ValueError` and is never put into SQL text. P1.
- **US7** As any caller, I want the firewall proven across the board. *Acceptance:* §5.6's canary sweep finds zero foreign canaries for every swept observer, session 0..20, function and quarantine setting, every swept observer is non-empty in at least one session, and every observer row has exactly §5.4's observer-row keys. P0.
- **US8** As a caller, I want my connection left as I gave it and my results right whatever its factories. *Acceptance:* After any call, `conn.row_factory`, `conn.text_factory` and `conn.total_changes` are unchanged and `conn.in_transaction` is `False` if it was before; results are identical with `row_factory` = `None`, `sqlite3.Row` or a dict factory, and with `text_factory = bytes`. P1.
- **US9** As a maintainer, I want the release documented and proven before it is pushed. *Acceptance:* `docs/queries.md` and the release docs state §5.9's deviations and R37/R39/R42/R46; §5.8 passes on the release commit; `pytest tests/test_queries.py` exits 0 (handoff AC4). P0.

## 5. Technical Specifications

### 5.1 Architecture & trade-offs

`queries.py` is a read-only layer on the compiled index. It imports only `sqlite3` and `typing`
(the handoff's boundary); it does not import `compiler.py` or `schema.py`. It runs only `SELECT`
statements with `?` parameters on a fresh cursor whose `row_factory` is set to `None` (R33). The
one SQL text that varies is the `ORDER BY` clause, chosen from a fixed dict keyed by the validated
`order_by`; the status list is built from two fixed literals.

Two read paths, kept as separate SQL strings so neither can drift into the other:

- **Observer path** (every `observer_id` except the exact string `"dm"`): the handoff's CTE over
  `observations`, joined to `hyperedges` for `status`, the `world_*` columns and the
  `session_recorded <= ?` filter (R32). It never reads `summary`, `kind`, `supersedes`,
  `provenance_json`, `incidences` or another observer's observation.
- **Canon path** (`observer_id == "dm"`): `hyperedges` filtered by status and
  `session_recorded <= ?`, joined to the same CTE run for `"dm"` (`LEFT JOIN` under Q1 = A, `JOIN`
  under Q1 = B `[Q1]`), plus `incidences` read in a second query and assembled in Python.

The visibility mask, verbatim from the handoff and kept as the one shared CTE:

```sql
WITH ranked AS (
  SELECT o.*, ROW_NUMBER() OVER (
    PARTITION BY o.edge_id ORDER BY o.known_from_session DESC, o.id DESC) AS rn
  FROM observations o
  WHERE o.observer = ? AND o.known_from_session <= ?
)
SELECT ... FROM ranked r JOIN hyperedges h ON h.id = r.edge_id
WHERE r.rn = 1 AND h.status IN (<'canonical'> [, 'quarantined']) AND h.session_recorded <= ?
```

`o.id DESC` breaks a tie in favour of the later list entry (`docs/schema.md`, "Observation ids").

**SQL subset (R35).** No `NULLS FIRST/LAST` (sort on `(x IS NULL, x)`), no JSON functions, nothing
newer than SQLite 3.25. Each function checks `sqlite3.sqlite_version_info >= (3, 25, 0)` **at call
time** and raises `RuntimeError` naming the found version otherwise.

**No schema check of the database.** A connection to something that is not a compiled index fails
with `sqlite3.OperationalError` from the first query; the functions do not wrap it.

**Text (R33).** Text values that arrive as `bytes` (a caller's `text_factory`) are decoded as UTF-8
before they are put in a row, so results are identical under any factory.

Trade-off: a dict per row (the handoff's signatures) serialises straight to JSON for v1.0.0's CLI;
the cost is no static typing of keys, so §5.4 is the contract and the tests pin exact key sets.

### 5.2 Blast radius

Measured with `python3 .agents/scripts/hyper_ledger.py impact`: `--nodes vault_compiler` →
`["vault_compiler"]`; `--nodes vault_schema` → `["vault_compiler", "vault_schema"]` (R40). The code
graph is `stale_index` (red team's `hyper_codegraph.py search`), so the radius rests on the ledger's
`files:` globs and direct reads.

| Node | Change |
|---|---|
| `lorevault` (System, `src/lorevault/**`) | `queries.py` new; `__init__.py` exports; `[Q2]` `schema.py`, `compiler.py` |
| new Atomic `vault_queries` (`tests/test_queries.py`, `docs/queries.md`), `depends_on: vault_compiler` | new (written by `hyper_ledger.py` at audit, never by hand) |
| `vault_schema` | slice 01: strict int resolver, `docs/schema.md` types and prefixes, `tests/test_schema.py`; `[Q2]` slice 03: `about` field |
| `vault_compiler` `[Q2]` | `observation_about` table, sample-vault `about` lines, `tests/test_compiler.py` (object-set test widened, R30) |
| `release_docs`, `package_scaffold` | version, README, ROADMAP, CHANGELOG, Living Master Plan, `tests/test_package.py` |

### 5.3 Execution checklist

| # | Slice | Covers | Depends on | Changes under |
|---|---|---|---|---|
| 01 | Strict decimal ints in `StrictLoader`; `docs/schema.md` prefix fix (v0.1.0 audit M1, L5; R48) | none (hardening) | none | none |
| 02 | Observer and canon paths, `what_does_observer_know`, validation, canary sweep (one function) | US1, US2, US3, US4, US7, US8 | none | Q1 |
| 03 | Observation `about`: schema, compiler table, sample vault, tests | US5 (linkage half) | 01 | Q2 (B drops it) |
| 04 | `get_entity_history`, `get_timeline`, sweep extended to all three functions | US3, US5, US6, US7 | 02, 03 `[Q2]` | Q1, Q2 |
| 05 | `docs/queries.md`, README, ROADMAP, CHANGELOG, Living Master Plan, version | US9 | 04 | Q1, Q2 (wording) |
| 06 | Release gate | US9 | 05 | none |

Slice 01 runs first: slice 03 edits the same `schema.py` and `docs/schema.md`. Slices 02 and 03
touch disjoint files; one builder runs every slice one at a time.

### 5.4 Row contract

Every function returns `list[dict[str, Any]]`; every dict in one result has the same keys, in the
order listed (insertion order, so `json.dumps` output is stable).

**Observer row** (non-dm): `edge_id, status, world_calendar, world_start, world_end, observer,
known_from_session, certainty, projection`.

**Canon row** (dm): the observer-row keys, then `kind, summary, session_recorded, supersedes,
incidences`. `observer` is `"dm"`. Under Q1 = A, `known_from_session`, `certainty` and `projection`
are `null` when no dm observation is visible at `as_of_session`, which means "no dm observation",
not "the dm is uncertain" (R45). `incidences` is a list of `{"entity_id", "role"}` sorted by
`(entity_id, role)`.

**Entity-history row:** the row of its view; a canon-view row adds `roles`, the sorted list of
`entity_id`'s roles on that edge. An observer-view row has no `roles` (`about` carries none).

`world_*` are `null` when the event has no `world_time`. Nothing returns `provenance_json`, the
observation `id`, an `about` list or an `entities` row.

**Event fields every observer of an event sees (R28).** `edge_id`, `status` and `world_*` are
written by the DM but returned on observer rows: the id is the row's key, `world_*` orders a
timeline, and `status` is shown only as `canonical`, or `quarantined` when the caller asked for
it. `docs/queries.md` and `docs/schema.md` carry the vault-authoring rule: "an event's `id` and
`world_time` are visible to every observer who has an observation of it; never put a secret in
them."

### 5.5 Function contracts

All three: `observer_id` must be a non-empty `str`, else `ValueError`; `as_of_session` must be an
`int` that is not a `bool`, else `TypeError`, and `0 <= as_of_session <= 2**63 - 1`, else
`ValueError` (R36); `include_quarantined` defaults to `False` (D2). An unknown observer or
entity returns `[]` (ADR-0003: a dangling reference is data). Visibility means: status visible,
`session_recorded <= as_of_session`, and (observer path) a winning observation with
`known_from_session <= as_of_session` (R32).

- `what_does_observer_know(conn, observer_id, as_of_session, include_quarantined=False)`: the
  visible edge set, sorted by `edge_id` (the handoff's signature exactly).
- `get_entity_history(conn, entity_id, observer_id, as_of_session, *, include_quarantined=False)`:
  `entity_id` a non-empty `str`, else `ValueError` (no id-grammar check). Sorted as the timeline's
  default. Edge set and source per §2.1:
  - canon view: visible edges where `entity_id` is incident;
  - observer view `[Q2]`: visible edges whose **winning** observation's `about` contains
    `entity_id` (current belief, R39). Under Q2 = B: `ValueError("entity history for a non-dm
    observer needs observations that name their entities; see v0.5.0")`.
- `get_timeline(conn, observer_id, as_of_session, order_by="world_start", *,
  include_quarantined=False)`: the same edge set as `what_does_observer_know`. `order_by`:
  - `"world_start"`: `world_start` ascending with `null` last, then `world_end` (`null` last), then
    the session key, then `edge_id`;
  - `"known_from_session"`: the session key, then `edge_id`.

  The session key is `known_from_session`; on a canon row, `COALESCE(known_from_session,
  session_recorded)`. Anything else raises `ValueError` listing the two allowed values.

#### 5.5.1 Q2 = B refusal and Q1 = B dm view

See §2.1. Both are one-line switches in the compiled design; a replan rewrites the `[Q1]`/`[Q2]`
clauses of slices 02-05 only.

#### 5.5.2 The `about` field `[Q2]` (slice 03)

- Schema: an observation may carry `about`, a list of entity ids (ADR-0005 grammar, the same check
  as an incidence's `entity`). Absent and `[]` are equal. A duplicate entry is a `SchemaError`
  whose `.path` is the file and whose field is `observations[i].about[j]`, naming the first index
  (as `incidences` does). A `dm` observation may carry it. Not a list, or a non-id entry, is a
  `SchemaError` (R31).
- Compiler: a fifth table, `CREATE TABLE observation_about (observation_id INTEGER NOT NULL,
  entity_id TEXT NOT NULL, PRIMARY KEY (observation_id, entity_id))`, no FOREIGN KEY (ADR-0003),
  no extra index (R38), rows inserted in `(observation_id, entity_id)` order. The four v0.1.0
  tables, their columns and `idx_obs_lookup` are unchanged.
- `tests/test_compiler.py`: `TABLES`, `ORDER` and `COLUMNS` gain `observation_about`, so
  `dump_tables` and the US7 object-set test (`test_compiler.py:365-374`) accept it; the four
  tables' expected rows do not change; the `"FOREIGN" not in` assertion stays (R30, V5).
- Sample vault: `about` lines on the party observations only (dm observations stay as they are):
  `evt:harvest_feast` party@9 `[location:castle_marrow, npc:duke_aldric]`; `evt:duke_poisoned`
  party@12 `[faction:rival_faction, npc:duke_aldric]`, party@14 `[npc:lord_vance,
  npc:duke_aldric]`. No existing value changes. `SOURCES.yml`'s `sample_vault/**` entry still
  covers it (team-invented); `hyper_data.py validate` exits 0.

### 5.6 Tests (`tests/test_queries.py`)

Tests compile into `tmp_path` with `compile_vault` and never write `lorevault.db` into the repo.

1. **Handoff gates on the sample vault:** AC1 (US1), AC2 (US2), with a recursive leak walk over
   every string value. The Ashen Hand assertion reads the faction `name` from the compiled
   `entities` row (R25).
2. **Quarantine (US3):** a `tmp_path` vault (team-invented) holds one quarantined and one retracted
   edge, each with `party`, a faction and `dm` observations; every function × observer, with and
   without `include_quarantined`.
3. **DM view (US4)** `[Q1]`: canon rows, `null` dm fields on `evt:harvest_feast`, `kind` and
   `summary` present.
4. **Entity history (US5)** `[Q2]`: the session-12/14 flip on `npc:lord_vance` and
   `faction:rival_faction`; dm `roles`.
5. **Ordering (US6):** `null` world times last; §5.5 tie-breaks; `order_by="world_start; DROP TABLE
   hyperedges"` raises `ValueError` and the table still exists.
6. **Canary sweep (US7, R34):** a `tmp_path` vault where every dm projection, summary, `kind`,
   incidence entity id and each observer's projection carries a unique sentinel
   (`CANARY-DM-<edge>`, `CANARY-SUM-<edge>`, `CANARY-KIND-<edge>`, `CANARY-INC-<edge>`,
   `CANARY-OBS-<observer>-<edge>`). Observers `party`, `faction:canary_cult`, `pc:canary_pc`,
   `nobody_canary`; each but `nobody_canary` has at least one observation, and one pair of
   observers shares identical projection text. Sessions 0..20, both quarantine settings, every
   function the slice has built: no row of observer X contains a canary that is not X's own; every
   observer row's keys equal §5.4's set exactly; each observer with data is non-empty in some
   session. Slice 02 runs it on `what_does_observer_know`; slice 04 extends the same test to the
   other two (R43).
7. **Event-visible fields (R28):** an edge with the id `evt:vance_poisons_duke` and `kind: rumor`
   observed by `party`: the party row contains the id (documented behaviour) and no `kind` key.
8. **Knowledge time (R32):** an edge recorded at 15 with a party observation `known_from_session:
   5` is absent for party and dm at 5..14 and present at 15.
9. **Tie and lower certainty:** two observations of one observer at the same session → the later
   list entry wins; a later, less certain observation still wins.
10. **Inputs:** empty observer or entity; `True`, `"12"` (`TypeError`); `-1`, `2**63`
    (`ValueError`); unknown observer and entity → `[]`; quotes in an observer id bind safely;
    `"DM"` gets the observer path.
11. **Connection hygiene (US8):** `row_factory` `None`, `sqlite3.Row` and a dict factory, and
    `text_factory = bytes`, all give equal results and leave the connection's attributes,
    `total_changes` and `in_transaction` as they were. The version guard, with
    `sqlite3.sqlite_version_info` monkeypatched to `(3, 24, 0)` after import, raises
    `RuntimeError`. A source check: `queries.py` contains no `NULLS` and no `json_` (R35).
12. **Determinism:** two compiles of the same vault give identical results from every function.

Every test run goes through the host's heavy-job queue (lease). Outputs are deterministic; nothing
routes to `tests/candidate_outputs/`.

### 5.7 Contracts and dependencies

Runtime: standard library plus the existing `pyyaml>=6.0`; development `pytest>=8.0`. **No new
dependency**, so no new licence check; slice 06 re-runs `hyper_scans.py licences` to prove the
tree is unchanged and records the host's `sqlite3.sqlite_version` beside it. No home paths,
hostnames or machine-specific setup in tracked files. Metis stays closed: the CTE and the firewall
come from the handoff's own text only. Tablehand stays unread.

### 5.8 Release gate (slice 06; all on the release commit, before any push)

1. `pytest` (whole suite) exits 0 through the host's heavy-job queue (exit 75 = busy, retry, never a
   verdict).
2. `pip install -e ".[dev]"` exits 0 in a fresh venv.
3. `hyper_scans.py licences` exits 0 and the dependency set equals v0.1.0's.
4. `hyper_scans.py secrets` and `home-paths` over `<base>..HEAD` exit 0, and the run-time scan of
   added lines for the host's hostname and username finds nothing, with the one allowed
   `github.com/<handle>/` form removed first (v010 R26).
5. `hyper_data.py validate` exits 0.
6. `hyper_readme.py check --release v0.2.0` exits 0.
7. `git grep -n -i zhentarim -- src tests README.md CHANGELOG.md docs/queries.md docs/schema.md
   docs/ROADMAP.md` finds nothing (R41: the CHANGELOG's R25 note says "the handoff's
   published-setting faction name" and never names it).

### 5.9 Deviations from the handoff (and from v0.1.0)

| # | Handoff text | This project | Source |
|---|---|---|---|
| R25 | AC1: "the `suspected` Zhentarim projection" | The `suspected` projection naming the invented **Ashen Hand** (`faction:rival_faction`). Every test, doc and gate says Ashen Hand; the handoff is not edited; the CHANGELOG records it without naming the published setting. | TJ 12-28, faction "B"; v010 R25; STORY-0004 |
| V1 | One CTE for every observer | `dm` reads the canon path `[Q1]` | Q1 (provisional A) |
| V2 | Files: `queries.py`, `test_queries.py` only | `about` field, `observation_about` table, sample-vault lines, schema and compiler tests `[Q2]` | Q2 (provisional A) |
| V3 | `include_quarantined` on `what_does_observer_know` only | Also keyword-only on the other two, default `False`; the handoff's signature is unchanged | D2 |
| V4 | (silent) | `docs/queries.md` added | §3 |
| V5 | v0.1.0 US7: "exactly these objects" in `sqlite_master` | A fifth table, `observation_about`; the object-set test widened `[Q2]` | R30 |
| V6 | (silent on row keys) | `kind` returned on canon rows only | R28 |

### 5.10 Trade-off log (resolve, 2026-12-31)

Rulings by resolve on the red team's proposed defaults; TJ was not asked (planning-only run, lead
row `qitem-20261231184256-fdd5405a70887af3`). Each is PROPOSED lore or a mission clause, open to TJ
at `/hyper-lore-approve` or a replan. Numbering continues v010's log.

| R | Finding | Decision |
|---|---|---|
| R28 | RT-01 (High) | Per field: `edge_id` and `world_*` kept on observer rows under a documented authoring rule (a); `status` kept (only `canonical`, or `quarantined` on request); `kind` dropped from observer rows (b), canon rows only. Test 7 pins it. V6. |
| R29 | RT-02 (High) | §2.1 matrix written for all four cells; dm row keys identical in every cell; the dm never follows `about`; Q1 switches one join. |
| R30 | RT-03 (Medium) | Slice 03 adds `observation_about` to `TABLES`/`ORDER`/`COLUMNS` in `tests/test_compiler.py`; the four tables' rows and the no-FK assertion are unchanged. V5. |
| R31 | RT-04 (Medium) | `about` follows `incidences`' rules: ids per ADR-0005, duplicate → `SchemaError`, absent = `[]`, allowed on `dm`. |
| R32 | RT-05 (Medium) | `as_of_session` means "as recorded and known by then": both paths require `session_recorded <= as_of_session`; the observer path also `known_from_session <=`. A `WHERE` on `session_recorded` is allowed; returning it on an observer row is not. Test 8. |
| R33 | RT-06 (Medium) | Fresh cursor with `row_factory = None`; `bytes` text decoded as UTF-8; US8 tested under three row factories and `text_factory = bytes`. |
| R34 | RT-07 (Medium) | Canary-token sweep on a `tmp_path` vault (test 6); the sample vault serves AC1/AC2 only. |
| R35 | RT-08 (Low) | SQL limited to 3.25: no `NULLS`, no JSON functions (`incidences` assembled in Python); a source grep pins it; guard runs at call time. |
| R36 | RT-09 (Low) | `as_of_session` bounded to `[0, 2**63 - 1]`, else `ValueError`. |
| R37 | RT-10 (Low) | `docs/queries.md`: the firewall stops accidental cross-observer reads among trusted callers and is not authorization; `"DM"`/`"gm"` get the observer path (exact match). |
| R38 | RT-11 (Low) | No size or latency target in v0.2.0, and no new index (an `incidences` index would change a v0.1.0 object). |
| R39 | RT-12 (Low) | Observer entity history is **current belief** (winning observation only); stated in US5 and `docs/queries.md` for v0.5.0's architect. |
| R40 | RT-13 (Low) | Both impact runs and the `stale_index` status recorded in §5.2. |
| R41 | RT-14 (Low) | The CHANGELOG never names the published setting, so gate 7 is one grep that must find nothing. |
| R42 | RT-15 (Low) | D4's consequence on the first screen of `docs/queries.md`. |
| R43 | RT §5.3 | US7's proof split: slice 02 sweeps `what_does_observer_know`; slice 04 extends the sweep to the other two. |
| R44 | RT §6 | Negative constraint reworded: never *return* the DM columns, never *read* `summary`, `kind`, `incidences`, `provenance_json`; status/session `WHERE` filters allowed. |
| R45 | RT §5.4 | Canon row keeps `observer: "dm"`; `null` certainty means "no dm observation visible", documented and pinned in test 3. |
| R46 | RT §2, §3 | `docs/queries.md` states the exact-match observer rule (no inheritance from `party`) and that `retracted` is hidden deliberately. Under Q2 = B, the Living Master Plan records the linkage question as blocking for v0.5.0. |
| R48 | Lead input: v0.1.0 audit M1, L5 | New first slice 01. `StrictLoader` gets its own int resolver `^[-+]?(0|[1-9][0-9]*)$` (the audit's; `+5` stays accepted, its value is unchanged), so `010`, `0x1F`, `0b11`, `1:30`, `1_000` fail as non-integers in every int field, `known_from_session` included; `yaml.SafeLoader` is untouched; the float resolver is left alone. `docs/schema.md` lists the handoff's prefixes (`location:`, not `loc:`). Answer-independent. |
| R47 | RT §5.6, §5.7 | The version guard is evaluated per call; slice 06's proof records the host SQLite version. |

## 6. Negative Constraints

- **DO NOT** return a hyperedge's `kind`, `summary`, `incidences`, `provenance_json`,
  `session_recorded` or `supersedes`, or any observation of a different observer, on a non-dm row;
  **DO NOT** read `kind`, `summary`, `incidences`, `provenance_json` or another observer's
  observations on the observer path at all. Filtering on `status` and `session_recorded` is
  allowed (R44).
- **DO NOT** treat any observer id but the exact string `"dm"` as the DM.
- **DO NOT** interpolate any argument into SQL text.
- **DO NOT** use `NULLS FIRST/LAST`, JSON functions or any SQL newer than SQLite 3.25.
- **DO NOT** write to the database, change any connection attribute, or leave a transaction open.
- **DO NOT** add a runtime dependency, call an LLM, read Metis/HAKF code, or read Tablehand.
- **DO NOT** edit `docs/handoff/`. **DO NOT** name Zhentarim (or any published setting) anywhere in
  product files, tests or the CHANGELOG.
- **DO NOT** accept a non-decimal integer form in any int field (R48).
- **DO NOT** change the four v0.1.0 tables, their columns, `idx_obs_lookup`, or any existing
  sample-vault value. Q2 = A only adds a table and `about` lines.
- **DO NOT** follow `supersedes`, `merged_into` or aliases.
- **DO NOT** start building: planning only until TJ or the lead says so.

## 7. Risks & Mitigation

| Risk | Mitigation |
|---|---|
| A future column or join on the observer path leaks DM text | Separate SQL strings per path; exact observer-row key set and the canary sweep (test 6). |
| A DM writes a secret into an event id or world time | Authoring rule in `docs/queries.md` and `docs/schema.md` (R28); a v0.3.0 lint for spoiling ids is a note for the lead, not in scope. |
| Entity history leaks linkage through incidences | Q2: under A the observer path never reads `incidences`; under B it refuses. |
| Status has no time axis | D4, on the first screen of `docs/queries.md` (R42). |
| Old system SQLite | 3.25 subset enforced by a source grep, call-time guard (R35, R47). |
| A caller's connection factories change results | Fresh cursor, bytes decoded (R33), tested. |
| TJ answers B to Q1 or Q2 | §2 and §2.1 isolate the change; a targeted replan of the `[Q1]`/`[Q2]` clauses. |
| 3.11 itself untested | Same CHANGELOG line as v0.1.0; v1.0.0 owns the 3.11 run. |

## 8. Success Metrics

- Handoff AC1-AC4 pass on the sample vault (AC1 read with R25).
- Zero foreign canaries across the canary vault: 4 observers × 21 sessions × 3 functions × 2
  quarantine settings, every observer with data non-empty in some session.
- `pytest` exit 0 on the whole suite; v0.1.0's expected rows unchanged; the only edits to v0.1.0
  tests are R30's `observation_about` entries, `tests/test_package.py`'s version, and R48's added
  schema cases.
- §5.8 gate passes; no new dependency; no `docs/handoff/` diff.

## Slices

<!-- BEGIN HACF GENERATED: slices -->
| id | slice | intent |
|---|---|---|
| OPR.99.0.2.1 | slices/01-strict-ints | Make StrictLoader resolve only plain decimal integers so YAML 1.1 forms such as 010, 0x1F or 1:30 fail loudly in every int field, and correct docs/schema.md's id-prefix convention to the handoff's (v0.1.0 audit M1, L5). |
| OPR.99.0.2.2 | slices/02-observer-know | Build queries.py's observer and canon read paths and what_does_observer_know with validation, the call-time SQLite guard and connection hygiene, proven by the handoff gates and a canary sweep (PROVISIONAL on Q1). |
| OPR.99.0.2.3 | slices/03-observation-about | Add an optional add-only about list of entity ids to observations, validated in schema.py, compiled into a new observation_about table, written on the sample vault's party observations and documented, with no v0.1.0 table, column or value changed (PROVISIONAL on Q2; dropped under Q2 = B). |
| OPR.99.0.2.4 | slices/04-history-timeline | Add get_entity_history (incidences for the dm, the winning observation's about list for every other observer) and get_timeline with a validated order key on slice 02's read paths, and extend the canary sweep to all three functions (PROVISIONAL on Q1, Q2). |
| OPR.99.0.2.5 | slices/05-read-docs | Write docs/queries.md as the read-side contract and update the README, roadmap, CHANGELOG, Living Master Plan and the package version to 0.2.0, recording every deviation from the handoff (PROVISIONAL on Q1, Q2 wording). |
| OPR.99.0.2.6 | slices/06-release-gate | Prove v0.2.0 on its release commit with the mission's release gate (whole suite, fresh install, licences unchanged, privacy scans, data guard, README check, published-name grep) before the lead tags and pushes. |
<!-- END HACF GENERATED: slices -->

## Status

- compiled (PROVISIONAL on Q1 = A, Q2 = A; see §2)

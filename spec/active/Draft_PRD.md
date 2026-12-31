---
intent: 'Add lorevault.queries: observer-scoped, point-in-time reads of the compiled SQLite index (what_does_observer_know, get_entity_history, get_timeline) that return what the dm, the party or any other observer knew at a given session, with no DM-only or future-session content in any non-dm result and quarantined events hidden by default, released as v0.2.0.'
hacf_schema: 1
hacf_type: SuperPRD
hacf_status: draft
lore_refs: [ADR-0003, ADR-0005, STORY-0004]
---

# SuperPRD: LoreVault v0.2.0 (Epistemic Query Engine & Leakage Firewall)

> **Planning only.** Lead row `qitem-20261231183446-4b84b0cbc96bca74` (12-31): the pipeline stops
> at a compiled mission. Nobody builds v0.2.0 until TJ or the lead says so.
>
> **Open for TJ (§2):** Q1 (what the `dm` view is) and Q2 (how a non-dm observer is linked to an
> entity). Each has A/B options and a recommendation; the lead routes them. Nothing in this draft
> was asked of TJ directly.

Inputs (read-only): `docs/handoff/v0.2.0.md` (this milestone), `docs/handoff/LoreVault_Master_Handoff.md`
(global rules), `docs/handoff/v0.5.0.md` and `v1.0.0.md` (read only so this API does not box in the
exporter and the CLI that consume it). Context: `docs/Living_Master_Plan.md`, `missions/v010/SPEC.md`
(what shipped, trade-off log R20-R27), `docs/schema.md`, `src/lorevault/compiler.py`,
`tests/fixtures/sample_vault/`, TJ's decisions log (off-repo). Project rules: `CLAUDE.md`
("LoreVault: project rules").

## 1. Introduction & Goals

**Problem.** v0.1.0 compiles a vault into four tables (`entities`, `hyperedges`, `incidences`,
`observations`), but nothing reads them safely. An agent writing a party recap, or a script asking
"what did the Ashen Hand know at session 12?", has to hand-write SQL, and one wrong join puts a
DM secret or a session-14 reveal into a session-12 answer. The three-axis model (Master Handoff
rule 6: world time, session recorded, observer projections) is only worth something if the read
side keeps those axes apart.

**Solution overview.** v0.2.0 delivers:

1. `src/lorevault/queries.py` with the handoff's three functions: `what_does_observer_know`,
   `get_entity_history` and `get_timeline`. Each takes an open connection to a compiled index, an
   observer id and an `as_of_session`, and returns plain `list[dict]` rows.
2. A **leakage firewall**: a non-dm query reads only that observer's own observation rows, chosen
   by the handoff's visibility-mask CTE, and never returns a hyperedge's `summary`, its
   `incidences`, its `provenance`, or any row of another observer (§5.4).
3. `tests/test_queries.py`: the handoff's four acceptance gates plus leakage sweeps (§5.6).
4. `docs/queries.md`, the read-side contract, as `docs/schema.md` is the write-side one.
5. Release docs (README, ROADMAP, CHANGELOG, Living Master Plan) and the release gate (§5.8).
   Tag and push belong to the lead, under TJ's standing go (12-27, Q4 "A").

**Audience.** A Python caller or agent reading campaign state (recap generators, the v0.4.0
`lore-keeper` skill), and the later consumers built on these functions: v0.5.0's Foundry exporter
(party vs dm bundles) and v1.0.0's `lorevault query` subcommand.

**Guiding principle: absence is the firewall.** A non-dm result is built only from rows that
observer owns. It does not fetch DM content and then redact it, because redaction fails open when
a new column or table appears. What is not selected cannot leak.

## 2. Confidence Mandate

**Score: 7/10.** The signatures, the CTE and the gates are fixed by the handoff, and v0.1.0's
tables are known. Two answers change what the functions return, and one of them (Q2) also touches
the v0.1.0 schema and compiler. §5.3 marks which slices each answer touches.

### Q1. What is the `dm` view?

The handoff's CTE filters `o.observer = ?` for every observer, so read literally, `dm` sees only
edges that carry a `dm` observation. In the sample vault that hides `evt:harvest_feast` (party
observation only) and `evt:chalice_rumor` (no observation) from the DM who wrote them. v0.5.0's
DM bundle "includes canonical + quarantined notes and DM secrets", which reads as the whole canon.

- **A (Recommended): `dm` is the canon view.** For `observer_id == "dm"`, every hyperedge with
  `session_recorded <= as_of_session` and a visible status is returned, with its `summary`,
  `session_recorded`, `supersedes` and `incidences`, plus the winning `dm` observation's
  `certainty`/`projection`/`known_from_session` when there is one (else `null`). Every other
  observer goes through the CTE unchanged. Deviation from the handoff's single-CTE text, recorded
  in §5.9.
- **B: `dm` is an observer like any other.** One code path; the DM sees only edges with a `dm`
  observation, and DM-wide views wait for v0.5.0. The dm row still carries `summary` and
  `incidences` (those are DM content).

Under B, slice 01 drops the canon path and the dm-specific tests in §5.6 change to "dm sees only
edges with a dm observation"; nothing else moves.

### Q2. How is a non-dm observer linked to an entity?

`get_entity_history(entity_id, observer_id, as_of_session)` needs to know which edges concern an
entity. The only link in v0.1.0's tables is `incidences`, which is DM truth: `evt:duke_poisoned`
lists `npc:lord_vance` as `poisoner`. If the party's entity history follows incidences, then at
session 12 asking for `npc:lord_vance`'s history returns the poisoning, which tells the party (or
the recap agent) that Vance is involved two sessions before the reveal. The same hole reaches
v0.5.0: "entities with zero party observations up to `as_of_session` are omitted" would give the
party a Lord Vance journal at session 12 if "party observation of an entity" means "party
observation of an edge the entity is incident on".

- **A (Recommended): an add-only `about` list on observations.** Each observation may carry
  `about: [<entity id>, ...]` (optional, default empty), naming the entities *this observer
  associates with the event in this projection*. It can be wrong, which is the point: the
  party's session-12 observation is about `faction:rival_faction`, its session-14 one about
  `npc:lord_vance`. A non-dm entity history follows the `about` list of the observer's winning
  observation and never `incidences`; the dm history follows `incidences`. Schema change under
  the add-only rule (`docs/schema.md`, Forward compatibility): a new optional field in
  `schema.py`, a new table `observation_about(observation_id INTEGER NOT NULL, entity_id TEXT
  NOT NULL, PRIMARY KEY (observation_id, entity_id))` in the compiler with no foreign key
  (ADR-0003), the four existing tables and their columns untouched. The sample vault gains
  `about` lines on its party observations, and `tests/test_compiler.py`'s exact-row tests gain
  the new table's rows; existing expected rows do not change. Deviation from the handoff's
  "Files to Create / Update" list, recorded in §5.9.
- **B: no schema change; non-dm entity history is refused.** For a non-dm observer,
  `get_entity_history` raises `ValueError("entity history needs the dm view until observations
  name their entities")`. `what_does_observer_know` and `get_timeline` work for everyone. The
  linkage question moves to v0.5.0, which must answer it before its party bundle.
- **C (not recommended): follow incidences for every observer.** Matches the handoff's minimal
  file list, but returns the session-12 Vance link above. Listed only so the trade is visible.

Under B, slice 02 (`about`) is dropped, slice 03's non-dm entity history becomes the refusal and
its test, and the sample vault and compiler tests do not change.

### Decided here (red team may challenge; not questions for TJ)

- **D1. Non-dm rows never carry `summary`, `incidences`, `session_recorded`, `supersedes` or
  `provenance`.** They are the DM's record of the event, not the observer's. A non-dm row is the
  observer's projection plus the event's `edge_id`, `kind`, `status` and `world_time`
  (`world_time` is needed to order a timeline; it reveals when, not who). §5.4 has the exact keys.
- **D2. `include_quarantined` on all three functions.** The handoff gives it only to
  `what_does_observer_know`, but AC3 says quarantined events are omitted "for all observers
  unless `include_quarantined=True`". The other two gain the same keyword-only parameter, default
  `False`, so every handoff call still works. Additive deviation, §5.9.
- **D3. `retracted` is never returned.** The handoff's status filter is `IN ('canonical')` plus
  `'quarantined'` on request; `retracted` has no switch.
- **D4. Status has no session axis.** `hyperedges.status` is the vault's current value, so an
  event quarantined or retracted at session 15 is hidden from a session-12 query too. This is the
  v0.1.0 schema, not a v0.2.0 choice; `docs/queries.md` says so.
- **D5. `supersedes` is returned (dm only), not followed.** Resolving supersession chains and
  their paradoxes is v0.3.0's `LV-CHK-002`.
- **D6. The sample vault stays as v0.1.0 shipped it** (except Q2 = A's `about` lines). The
  quarantine and edge cases the sample cannot show are built by the tests in `tmp_path` from the
  team's own invented records.

## 3. Scope

### In scope
- `src/lorevault/queries.py`: the three functions, input validation, the SQLite version check.
- `src/lorevault/__init__.py`: `__version__ = "0.2.0"`; export the three functions in `__all__`.
- `tests/test_queries.py` (§5.6).
- Q2 = A only: `schema.py` (`about`), `compiler.py` (`observation_about`), `docs/schema.md`,
  the sample vault's party observations, `tests/test_schema.py`, `tests/test_compiler.py`.
- `docs/queries.md`; `README.md` feature section and roadmap lines; `docs/ROADMAP.md`;
  `CHANGELOG.md` `## [0.2.0]`; `docs/Living_Master_Plan.md` change log and a Step 4 note.
- `pyproject.toml` version `0.2.0`.
- The release gate (§5.8).

### Out of scope
- Fictional-calendar library evaluation (TJ 12-28, Q1 follow-up). `world_start`/`world_end` stay
  integers ordered as integers.
- Timed entity conditions (TJ 12-28, Q2 follow-up).
- Consistency checks, supersession resolution, quarantine queue writing (v0.3.0).
- Alias resolution and following `merged_into` (v0.4.0). `get_entity_history` matches the exact
  `entity_id` only.
- Per-observer entity records (what the party knows of an entity's name, aliases or status). No
  function here returns an `entities` row.
- Observer hierarchies (whether `party` includes `pc:wren_ashgrove`'s knowledge). Observer ids
  are matched exactly.
- The CLI (`lorevault query`, v1.0.0) and the Foundry exporter (v0.5.0).
- Any write to the database, and any LLM call (handoff: "No external LLM calls inside query
  functions").

## 4. User Stories (Atomic)

| ID | User Story | Acceptance Criteria | Priority |
|---|---|---|---|
| US1 | As a recap agent, I want what the party knew at session 12 so that a recap cannot spoil the session-14 reveal. | On the sample vault, `what_does_observer_know(conn, "party", 12)` returns `evt:duke_poisoned` with `certainty == "suspected"` and a projection naming the Ashen Hand (R25 deviation, §5.9), and no string anywhere in the result contains `Vance`, `Pale Chamberlain` or `lord_vance` (case-insensitive). (Handoff AC1.) | P0 |
| US2 | As a recap agent, I want the latest knowledge to win so that later reveals replace earlier suspicions. | `what_does_observer_know(conn, "party", 14)` returns `evt:duke_poisoned` with `certainty == "certain"` and a projection naming Lord Vance, and no row carries the session-12 projection. (Handoff AC2.) | P0 |
| US3 | As a caller, I want quarantined events hidden unless I ask so that unvetted lore stays out of answers. | For every observer (party, a faction, `dm`) and all three functions, a quarantined edge with a matching observation is absent by default and present with `include_quarantined=True`; a `retracted` edge is absent either way. (Handoff AC3, D2, D3.) | P0 |
| US4 | As the DM, I want the DM view at a session so that I see the whole canon as it stood. | Per Q1: under A, `what_does_observer_know(conn, "dm", 12)` returns every visible-status edge with `session_recorded <= 12`, with `summary` and `incidences`, `dm` projection fields filled where a `dm` observation exists and `null` where not. Under B, only edges with a `dm` observation. | P0 |
| US5 | As a caller, I want one entity's history through an observer's eyes so that I can describe a character without leaking. | Per Q2: under A, the party's history of `npc:lord_vance` is empty at 12 and holds `evt:duke_poisoned` at 14; the party's history of `faction:rival_faction` holds it at 12 and is empty at 14 (the winning observation no longer names it); the dm history follows incidences and lists each role. Under B, a non-dm call raises `ValueError`. | P0 |
| US6 | As a caller, I want a timeline in world order so that a recap reads in story order. | `get_timeline` returns the same edge set as `what_does_observer_know` for the same arguments, ordered per §5.5; an `order_by` outside the allowed set raises `ValueError` and is never put into SQL text. | P1 |
| US7 | As any caller, I want the firewall proven across the board, not just at one fixture point. | §5.6's sweep: for each non-dm observer id used in the tests and each `as_of_session` 0..20, no value in any row of the three functions equals or contains a `dm` projection, a hyperedge `summary`, or an observation of another observer. | P0 |
| US8 | As a caller, I want my connection left as I gave it. | After any call: `conn.row_factory` is unchanged, `conn.total_changes` is unchanged, and `conn.in_transaction` is `False` if it was before. | P1 |
| US9 | As a maintainer, I want the release proven before it is pushed. | §5.8 passes on the release commit; `pytest tests/test_queries.py` exits 0 (handoff AC4). | P0 |

## 5. Technical Specifications

### 5.1 Architecture & trade-offs

`queries.py` is a read-only layer on the compiled index. It imports only `sqlite3` and `typing`
(the handoff's boundary); it does not import `compiler.py`
or `schema.py`, because it reads tables, not records. It runs only `SELECT` statements with `?`
parameters. The one SQL text that varies is the `ORDER BY` clause, chosen from a fixed dict keyed
by the validated `order_by` value.

Two read paths, kept as separate SQL strings so neither can drift into the other:

- **Observer path** (every `observer_id` except `"dm"`; under Q1 = B, `"dm"` too): the handoff's
  CTE over `observations` alone, joined to `hyperedges` only for `kind`, `status` and the
  world-time columns.
- **Canon path** (Q1 = A, `observer_id == "dm"`): `hyperedges` filtered by status and
  `session_recorded`, left-joined to the same CTE run for `"dm"`, plus `incidences`.

The visibility mask, verbatim from the handoff and kept as the one shared CTE:

```sql
WITH ranked AS (
  SELECT o.*, ROW_NUMBER() OVER (
    PARTITION BY o.edge_id ORDER BY o.known_from_session DESC, o.id DESC) AS rn
  FROM observations o
  WHERE o.observer = ? AND o.known_from_session <= ?
)
SELECT ... FROM ranked r JOIN hyperedges h ON h.id = r.edge_id
WHERE r.rn = 1 AND h.status IN (<'canonical'> [, 'quarantined'])
```

`o.id DESC` breaks a tie in favour of the later entry in the event's list, as `docs/schema.md`
("Observation ids") promises. The status list is built from two fixed literals, never from input.

**SQLite version.** `ROW_NUMBER() OVER` needs SQLite 3.25 or later. Each function checks
`sqlite3.sqlite_version_info >= (3, 25, 0)` and raises `RuntimeError` naming the found version
otherwise. Python 3.11's builds ship far newer; the check makes an old system library fail loudly
rather than with a syntax error.

**No schema check of the database.** A connection to something that is not a compiled index fails
with `sqlite3.OperationalError` from the first query; the functions do not wrap it.

Trade-off: a dict per row (not a dataclass) is what the handoff's signatures say, it serialises
straight to JSON for v1.0.0's CLI, and it lets dm rows carry extra keys. The cost is no static
typing of row keys; §5.4 is the contract and the tests pin the exact key sets.

### 5.2 Blast radius

Measured with `python3 .agents/scripts/hyper_ledger.py impact --nodes vault_compiler` →
`blast_radius: ["vault_compiler"]` (nothing in the graph depends on the compiler yet).

| Node | Q2 = A | Q2 = B |
|---|---|---|
| `lorevault` (System, `src/lorevault/**`) | `queries.py` new, `__init__.py` exports and version | same |
| new Atomic `vault_queries` (`tests/test_queries.py`, `docs/queries.md`), `depends_on: vault_compiler` | new | new |
| `vault_schema` | `about` field, `docs/schema.md`, `tests/test_schema.py` | untouched |
| `vault_compiler` | `observation_about` table, sample vault `about` lines, `tests/test_compiler.py` | untouched |
| `release_docs`, `package_scaffold` | version, README, ROADMAP, CHANGELOG | same |

The new node and its edges are written by `hyper_ledger.py` at audit, never by hand.

### 5.3 Execution checklist

| # | Slice | Stories | Depends on | Changes under |
|---|---|---|---|---|
| 01 | Observer path, canon path, `what_does_observer_know`, validation | US1, US2, US3, US4, US7, US8 | none | Q1 (B drops the canon path) |
| 02 | Observation `about` field: schema, compiler table, sample vault, tests | US5 (prerequisite) | none | Q2 (B drops the slice) |
| 03 | `get_entity_history`, `get_timeline` | US3, US5, US6, US7 | 01, 02 (Q2 = A) | Q1, Q2 |
| 04 | `docs/queries.md`, README, ROADMAP, CHANGELOG, Living Master Plan | US9 | 03 | Q1, Q2 (wording) |
| 05 | Release gate | US9 | 04 | none |

Slices 01 and 02 do not touch the same files and can run in either order; one builder runs them
one at a time (one feature at a time on the build loop).

### 5.4 Row contract

Every function returns `list[dict[str, Any]]`; every dict in one result has the same keys, in the
order listed (insertion order, so `json.dumps` output is stable).

**Observer row** (non-dm; and dm under Q1 = B, plus the dm-only keys):
`edge_id, kind, status, world_calendar, world_start, world_end, observer, known_from_session,
certainty, projection`.

**Canon row** (dm, Q1 = A): the observer-row keys, then `summary, session_recorded, supersedes,
incidences`. `observer` is `"dm"`; `known_from_session`, `certainty` and `projection` are `null`
when the edge has no `dm` observation visible at `as_of_session`. `incidences` is a list of
`{"entity_id", "role"}` sorted by `(entity_id, role)`.

**Entity-history row:** the row of its view (observer or canon), plus, in the canon view,
`roles`: the sorted list of `entity_id`'s roles on that edge. An observer-view history row (Q2 =
A) has no `roles`: `about` carries no role.

`world_*` columns are `null` when the event has no `world_time`. Nothing returns
`provenance_json`, the observation `id`, or an `entities` row.

### 5.5 Function contracts

All three: `observer_id` must be a non-empty `str`, else `ValueError`; `as_of_session` must be an
`int` that is not a `bool` and is `>= 0`, else `TypeError` (wrong type) or `ValueError` (negative);
`include_quarantined` is keyword-only, default `False`. An observer id or entity id that appears
nowhere returns `[]`, not an error (ADR-0003: a dangling reference is data).

- `what_does_observer_know(conn, observer_id, as_of_session, include_quarantined=False)`: the
  visible edge set, sorted by `edge_id`.
- `get_entity_history(conn, entity_id, observer_id, as_of_session, *, include_quarantined=False)`:
  `entity_id` is a non-empty `str`, else `ValueError` (no id-grammar check: ADR-0005's grammar is
  the schema's, and a non-matching id simply finds nothing). Canon view: visible edges where
  `entity_id` is incident. Observer view (Q2 = A): visible edges whose winning observation's
  `about` contains `entity_id`; (Q2 = B): `ValueError`. Sorted as the timeline's default.
- `get_timeline(conn, observer_id, as_of_session, order_by="world_start", *,
  include_quarantined=False)`: the same edge set as `what_does_observer_know`. `order_by` is one
  of:
  - `"world_start"`: `world_start` ascending with `null` last, then `world_end` (`null` last), then
    the session key, then `edge_id`;
  - `"known_from_session"`: the session key, then `edge_id`.

  The session key is `known_from_session`; in a canon row it is
  `COALESCE(known_from_session, session_recorded)`. Anything else raises `ValueError` listing the
  two allowed values.

### 5.6 Tests (`tests/test_queries.py`)

Tests compile into `tmp_path` with `compile_vault` and never write `lorevault.db` into the repo.

1. **Handoff gates on the sample vault:** AC1 (US1), AC2 (US2), with the leak check walking every
   string value of every row recursively. The Ashen Hand assertion reads the faction's `name`
   from the compiled `entities` row, as v0.1.0's tests do (R25).
2. **Quarantine (US3):** `evt:chalice_rumor` has no observation, so it cannot show AC3 for the
   party. A `tmp_path` vault (team-invented records) holds one quarantined and one retracted edge,
   each with `party`, a faction and `dm` observations; every function × observer is checked with
   and without `include_quarantined`.
3. **DM view (US4)** per Q1.
4. **Entity history (US5)** per Q2, including the session-12/14 flip on `npc:lord_vance` and
   `faction:rival_faction`.
5. **Ordering (US6):** `null` world times last; ties broken as §5.5; an invalid `order_by` (for
   example `"world_start; DROP TABLE hyperedges"`) raises `ValueError` and the table still exists.
6. **Firewall sweep (US7):** observers `party`, `faction:rival_faction`, `pc:wren_ashgrove`,
   `nobody`; sessions 0..20; all three functions; both `include_quarantined` values; no row
   value contains any `dm` projection, any `summary`, or any other observer's projection, and no
   observer row has a key outside §5.4's observer-row set.
7. **Tie and supersession of knowledge:** two observations of one observer at the same
   `known_from_session` → the later list entry wins; a later observation that lowers certainty
   still wins (latest knowledge, not highest certainty).
8. **Inputs:** empty observer, `True` as a session, `-1`, `"12"`; unknown observer and entity →
   `[]`; bound parameters with quotes in the observer id.
9. **Connection hygiene (US8)** and the SQLite-version guard (monkeypatched version info).
10. **Determinism:** two compiles of the same vault give identical results from every function.

Every test run goes through the host's heavy-job queue (lease), as in v0.1.0. Outputs are
deterministic; no Candidate Artifact routing (§Phase 4 note).

### 5.7 Contracts and dependencies

Runtime: standard library (`sqlite3`, `typing`) plus the existing `pyyaml>=6.0`; development:
`pytest>=8.0`. **No new dependency**, so no new licence check is needed; slice 05 re-runs
`hyper_scans.py licences` to prove the tree did not change. No home paths, hostnames or
machine-specific setup in tracked files. Metis stays closed: the CTE and the firewall come from
the handoff's own text only. Tablehand stays unread; it will call these functions through the
package.

### 5.8 Release gate (slice 05; all on the release commit, before any push)

1. `pytest` (whole suite) exits 0 through the host's heavy-job queue (exit 75 = busy, retry, never
   a verdict).
2. `pip install -e ".[dev]"` exits 0 in a fresh venv.
3. `hyper_scans.py licences` exits 0 and the dependency set equals v0.1.0's.
4. `hyper_scans.py secrets` and `home-paths` over `<base>..HEAD` exit 0, and the run-time scan of
   added lines for `$(hostname)` and `$(id -un)` finds nothing, with the one allowed
   `github.com/<handle>/` form removed first (R26 from v010).
5. `hyper_data.py validate` exits 0.
6. `hyper_readme.py check --release v0.2.0` exits 0.
7. `git grep -n -i zhentarim -- src tests README.md docs/queries.md docs/schema.md CHANGELOG.md`
   finds nothing outside the CHANGELOG's deviation note (no published-setting names in product
   files; TJ 12-28, faction "B").

### 5.9 Deviations from the handoff

| # | Handoff text | This project | Source |
|---|---|---|---|
| R25 | AC1: "the `suspected` Zhentarim projection" | The `suspected` projection naming the invented **Ashen Hand** (`faction:rival_faction`, `name: Ashen Hand`). Every v0.2.0 test, doc and gate says Ashen Hand. The handoff is not edited; the CHANGELOG records the deviation. | TJ 12-28, faction "B"; v010 R25; STORY-0004 |
| V1 | One CTE for every observer | Q1 = A: `dm` reads the canon path | Q1 (pending) |
| V2 | Files: `queries.py`, `test_queries.py` only | Q2 = A adds the `about` field, the `observation_about` table, sample-vault lines, schema and compiler tests | Q2 (pending) |
| V3 | `include_quarantined` on `what_does_observer_know` only | Keyword-only on all three, default `False` | D2 |
| V4 | (silent) | `docs/queries.md` added as the read-side contract | §3 |

### Phase 3 & 4 notes
All outputs are deterministic functions of the compiled index; nothing routes to
`tests/candidate_outputs/`. The novel-output frontier for v0.2.0 is empty.

## 6. Negative Constraints

- **DO NOT** select a hyperedge `summary`, `incidences`, `provenance_json`, `session_recorded` or
  `supersedes`, or any observation of a different observer, on the observer path. Not even to
  filter it out afterwards.
- **DO NOT** treat any observer id but the exact string `"dm"` as the DM (no case folding, no
  prefixes).
- **DO NOT** interpolate any argument into SQL text. `order_by` selects from a fixed dict; the
  status list is built from literals.
- **DO NOT** write to the database, change `row_factory`, or leave a transaction open.
- **DO NOT** add a runtime dependency, call an LLM, read Metis/HAKF code, or read Tablehand.
- **DO NOT** edit `docs/handoff/`. **DO NOT** name Zhentarim (or any published setting) in
  fixtures, tests or product docs.
- **DO NOT** change the four v0.1.0 tables or their columns (the handoff's DDL contract), or any
  existing sample-vault value. Q2 = A only adds a table and `about` lines.
- **DO NOT** follow `supersedes`, `merged_into` or aliases (v0.3.0, v0.4.0).
- **DO NOT** start building: planning only until TJ or the lead says so.

## 7. Risks & Mitigation

| Risk | Mitigation |
|---|---|
| A future column or join on the observer path leaks DM text | Separate SQL strings per path; §5.6 test 6 pins the exact observer-row key set and sweeps every session. |
| Entity history leaks linkage through incidences | Q2; under A the observer path never reads `incidences`; under B it refuses. |
| Status has no time axis, so a later retraction rewrites the past view | D4, documented in `docs/queries.md`; a session-scoped status is a schema change for TJ later. |
| Old system SQLite without window functions | Version guard with a clear `RuntimeError` (§5.1). |
| Observation `id` is an insertion ordinal, not stable | Used only as the in-edge tie-break, which the schema doc already defines; never returned. |
| v0.5.0's "entities with zero party observations" stays ambiguous | Q2 = A gives it a leak-free meaning (`about`); recorded for v0.5.0's architect. |
| 3.11 itself untested (host Python only) | Same CHANGELOG line as v0.1.0; v1.0.0 owns the 3.11 run. |

## 8. Success Metrics

- Handoff AC1-AC4 pass (AC1 read with R25).
- Zero hits in the §5.6 firewall sweep: 4 observers × 21 sessions × 3 functions × 2 quarantine
  settings.
- `pytest` exit 0 on the whole suite; v0.1.0's tests unchanged except the additive
  `observation_about` rows under Q2 = A.
- §5.8 gate passes; no new dependency; no `docs/handoff/` diff.

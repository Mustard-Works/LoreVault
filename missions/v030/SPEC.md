---
id: OPR.99.0.3
mission: v030
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope mission create)"
created: "2026-12-31"
intent: "Add lorevault.checks: six deterministic, read-only consistency rules (LV-CHK-001 to LV-CHK-006) over the compiled index that return typed Conflict records, and an idempotent writer that appends quarantine-severity conflicts to a structured YAML queue (quarantine/queue.md), released as v0.3.0."
depends_on: []
hacf_schema: 1
hacf_type: SuperPRD
hacf_status: compiled
node_id: null
lore_refs: [ADR-0003, ADR-0005, ADR-0008, STORY-0004]
hacf_source: {draft: spec/active/Draft_PRD.md}
---

# SuperPRD: LoreVault v0.3.0 (Deterministic Consistency Checks & Quarantine)

## Intent

Add `lorevault.checks`: six deterministic, read-only consistency rules (`LV-CHK-001` to `LV-CHK-006`) over the compiled index that return typed `Conflict` records, and an idempotent writer that appends quarantine-severity conflicts to a structured YAML queue (`quarantine/queue.md`), released as v0.3.0.

> **Compiled by resolve, 2026-12-31.** Lead row `qitem-20261231205125-ea9065f8e950d561`, under TJ's
> standing rule of 12-31 ("Everything should be building"). TJ was not asked. Every ruling is a
> mission clause and PROPOSED lore, open to TJ at `/hyper-lore-approve` or in a replan.
>
> **Lead decisions:** **Q1 = B**, with the red team's reference point. **Q2 (RT-02) and RT-03** take
> the red team's recommended fixes. The trade-off log is §5.10 (R50-R70).

Inputs (read-only): `docs/handoff/v0.3.0.md`, `docs/handoff/LoreVault_Master_Handoff.md` (rule 7),
and `docs/handoff/v0.4.0.md`, `v0.5.0.md` and `v1.0.0.md` (consumers only). Mediated from
`spec/active/Draft_PRD.md` (`a47ee17`) and `spec/active/RedTeam_Report.md` (`f09215a`, 19 findings,
all ruled). Project rules: `CLAUDE.md` ("LoreVault: project rules").

**Base.** Branch `feature/v0.3.0` is cut from `feature/v0.2.0` at `1ed23d2`. Every v0.2.0 slice
through 05 is audited PASS-PENDING-TESTS. **v0.2.0's release gate (its slice 06) is still owed**:
only `v0.1.0` is tagged. This mission builds on the v0.2.0 code as it stands. Its slice 06 cannot
start until `v0.2.0` is tagged on an ancestor (§5.8 item 0).

## 1. Introduction & Goals

**Problem.** v0.1.0's compiler checks shape, never meaning (ADR-0003). All of these compile
cleanly: a dangling entity id, a dead NPC at a later feast, two owners of one unique item, a
`supersedes` cycle. v0.2.0 reads that state safely, but nothing says it is wrong. The v0.4.0 Lore
Keeper auto-commits canon optimistically. Master Handoff rule 7 makes that safe only if two things
hold: conflicts are computed deterministically, and contradictions land in a queue a DM reads
instead of being written silently as canon.

**Solution overview.** v0.3.0 delivers:

1. `src/lorevault/checks.py`, containing:
   - the handoff's frozen `Conflict` dataclass;
   - `run_all_checks(conn) -> list[Conflict]`, which runs the six rules of §5.4 over a compiled
     index, read-only and in a deterministic order;
   - `append_quarantine_queue(queue_path, conflicts) -> None`, which appends the
     `quarantine`-severity conflicts to the queue file of §5.5. It is locked, atomic, durable and
     idempotent.
2. `tests/test_checks.py` (§5.6): a synthetic suite built in `tmp_path`. One test triggers each
   rule on its own, including the handoff's two exemption tests. It also pins the sample vault's
   exact conflict list and covers the queue format, idempotency and determinism.
3. `docs/checks.md`, the rule contract and the queue format, as `docs/queries.md` is for reads. It
   includes the **delta gate** that v0.4.0's ingest consumes (§5.7, R52).
4. The release docs and the release gate (§5.8). The lead tags and pushes, under TJ's standing go
   (12-27, Q4 "A").

**Audience.** First, a trusted Python caller: v0.4.0's `ingest.py` quarantine gate. Later
consumers:
- v1.0.0's `lorevault check [--strict]`, which exits 2 when a quarantine-severity conflict fires;
- v0.5.0's exporter, which turns the queue into `dm/journals/quarantine_queue.json`.

**Guiding principle: checks report and never repair.** `run_all_checks` reads the index and
returns conflicts. It never changes a record, a status or the database. Writing
`status: quarantined` into a vault file is v0.4.0's job. The one write in this release is the
queue append, and it only ever adds entries.

**Rule 7 coverage.** Rule 7 routes contradictions, ambiguous merges and retirements to
quarantine. v0.3.0 covers contradictions (001-004, 006). It covers retirement only as a status that
LV-CHK-001 reads. Ambiguous merges are v0.4.0's alias resolver, surfaced here only through
`provisional:` ids (006). `docs/checks.md` says so.

## 2. Confidence Mandate

**Score: 9/10.** The handoff fixes the rule ids, the severities, the dataclass, both signatures and
the acceptance gates. The draft's defaults D1-D14 settle each open phrase in one place. §5.10 rules
on all 19 red-team findings. The lead decided the three product forks: Q1 = B, Q2 = A (the red
team's fix) and RT-03 (the delta gate). One point remains a judgement, Q2's reading, recorded in R51.

### Decided (draft D1-D14 as amended by resolve)

- **D1. Which edges are checked; live edges (R50).** An edge is **live** when its `status` is
  `canonical` and no `canonical` edge names it in `supersedes`.
  - LV-CHK-001, 003, 005 and 006 compare live edges only, on both sides of every comparison. That
    includes 005's earlier citations.
  - LV-CHK-004 checks every canonical edge, superseded or not. A dangling id is wrong wherever it
    stands, and v0.2.0's reads never follow `supersedes`.
  - LV-CHK-002 works on structure:
    - "missing" means no hyperedge row of any status;
    - the cycle walk follows `supersedes` across every row, whatever its status;
    - its `event_id` is always a canonical edge.
  - `quarantined` edges are already in the queue and are not canon. `retracted` edges are
    withdrawn. Every conflict's `event_id` is a canonical edge.
- **D2. World-time comparisons** happen only between edges with the same `world_calendar`, where
  `NULL` equals `NULL`. An edge without `world_time` takes no part in LV-CHK-001 or 003. This holds
  for the reference edge, the appearance edge and both ownership claims, and `docs/checks.md` says
  so.
- **D3. Owner and item (LV-CHK-003).**
  - An ownership claim is a live edge with three things: a `world_start`, at least one incidence
    with role exactly `owner`, and at least one incident entity whose `entities` row has `type`
    exactly `item`.
  - Ids are first resolved through `merged_into` (D7a). Each resolved (item, owner) pair with
    `owner != item` is one claim over that edge's interval.
  - Only `type: item` is checked. An `artifact` or `weapon` type is not (R64, documented).
- **D4. Interval semantics (LV-CHK-003; Q2 = A, R51).** An interval is closed:
  `[world_start, world_end]`.
  - An absent `world_end` means the **single instant** `[start, start]`. Two intervals overlap when
    `s1 <= e2 and s2 <= e1`.
  - A held interval has to carry an end: A owns `[100, 199]`, B owns `[200, 260]`.
  - The first 003 note in `docs/checks.md` reads: "an ownership without `world_end` is a single
    instant; record held intervals with an end". It names the consequence: open-ended acquisitions
    at different instants never collide.
  - An edge with `world_end < world_start` is skipped by 003.
- **D5. Which edge a collision names (LV-CHK-003).** The conflict's `event_id` is the **newer**
  edge: the higher `session_recorded`, then the higher id.
  - This choice is deterministic. It is *not* a claim about which edge ingest quarantines: ingest
    uses the delta gate (§5.7, R52).
  - Two distinct owners of one item inside one edge is a collision on that edge.
  - One conflict per (item, newer edge, older edge), with `entity_id` = the resolved item.
- **D6. Exemptions (LV-CHK-003)** come from the resolved item's `entities` row: the tag
  `non_unique` in `tags_json`, or the `status` `destroyed` or `consumed`.
  - The status is the current one and timeless: an item destroyed at world 500 is exempt at world
    100 too (R64, documented).
  - Events have no `tags`, so the handoff's `tags: ["non_unique"]` can only mean the item entity.
- **D7. Dangling references (LV-CHK-004)** cover two fields: incidences, the handoff's case, and
  the `about` entries of the edge's observations (deviation V2). One conflict per (edge,
  referenced id), whichever field the reference came from.
  - A missing id is `quarantine`.
  - A `merged` entity is resolved by following `merged_into` until it reaches a non-merged entity.
    When that works, the conflict is `info` and its summary names the final id. When the chain
    breaks (`merged_into` is null, names a missing id, or loops), the conflict is `quarantine`
    (V3).
  - An id with the provisional prefix (D10) is left to LV-CHK-006 and never reported by 004.
- **D7a. Merge resolution in 001 and 003 (R58).**
  - Before LV-CHK-001 and 003 evaluate an edge, every incident id whose `merged_into` chain
    resolves is replaced by the id it resolves to. A broken chain or a missing id is left as it is,
    and 004 reports it. 001 then reads the resolved entity's status and roles, and 003 reads the
    resolved item and owners.
  - `entity_id` is the resolved id.
  - Deviation V10.
- **D8. Leaked names (LV-CHK-005, first half; R59, R61).** Take a live edge E and an observation
  O on it whose `observer` is exactly `party` or `public`, with `known_from_session` k.
  - **Candidates.** The entities incident on E, plus the `about` entries of E's `dm` observations.
  - **Withheld.** A candidate is withheld when this observer has **no** observation on a live edge
    whose `about` lists it with `known_from_session <= k`. O's own `about` counts toward this, so
    those entities are never withheld.
  - **Fires.** If O's `projection` contains the `name` or any alias of a withheld entity, that is
    one `warn` conflict per (O, entity), with `entity_id` = that entity. `term` is the first
    matching string in the order: name, then aliases as listed.
  - **Matching.**
    - Both sides are `str.casefold()`ed.
    - The term is wrapped in `(?<!\w)` and `(?!\w)` around `re.escape(term)`, never `\b`.
    - Only a full name or a full alias matches. "the duke" never matches "Duke Aldric of Marrow".
  - **Not detectable.** No alias can be marked secret, so a secret alias of an entity the party
    has already cited is not detected (V5, documented).
  - **The PC case.** A PC the party has never cited counts as withheld. Citing it once in `about`
    silences it (documented, and tested in T5).
- **D9. Uncited first mentions (LV-CHK-005, second half).** "Cites" means O's `about` (TJ's
  v0.2.0 Q2 = A). For each entity Z in O's `about`, it is a `warn` conflict when:
  - the same observer has **no earlier** observation on a live edge (`known_from_session`
    strictly lower) whose `about` lists Z;
  - **and** E has no incidence `(Z, role "introduced")`.

  Observer ids match exactly, so `pc:wren_ashgrove` is not `party` (v0.2.0 R46). Two observations
  in one session that cite Z on different edges both warn, because neither is strictly earlier.
  `docs/checks.md` says so.
- **D10. Provisional ids (LV-CHK-006).** A provisional entity id is any id whose prefix is exactly
  `provisional` (`provisional:<rest>`). It fits the ADR-0005 grammar, so the schema does not
  change. v0.4.0's alias resolver emits this form.
  - A live edge whose incidences or observation `about` entries contain one gets a `quarantine`
    conflict per distinct id, with `entity_id` = that id.
  - Separately, `provenance.confidence < 0.85` is one conflict with `entity_id = None`. A missing
    confidence is not low confidence. Entity provenance is not checked.
  - `provisional` is a **reserved prefix** (R65): no authored record should use it, and 006 fires
    on it regardless. `docs/checks.md` says so, and the compiler does not change.
- **D11. Read path.**
  - Plain `SELECT`s on a fresh cursor whose `row_factory` is `None`. No window functions and no
    JSON functions.
  - `bytes` text is decoded as UTF-8, and the caller's connection is left unchanged (v0.2.0 US8,
    ADR-0008).
  - No SQLite version guard: nothing in it is newer than SQLite 3.8.
  - Rules are evaluated in Python over the loaded rows.
  - A custom `text_factory` that is neither `str` nor `bytes` is not supported, as in v0.2.0.
- **D12. Output order.** Conflicts are sorted by `(rule_id, event_id, entity_id or "", summary)`,
  and exact duplicates are removed. Summaries come from the fixed per-rule templates of §5.4, so
  the same index always gives the same list.
- **D13. Queue scope.** `append_quarantine_queue` writes only conflicts with
  `severity == "quarantine"`. `info` and `warn` are returned for v1.0.0's `check` to print and are
  never queued.
- **D14. Queue idempotency.** Each entry carries an `id`: the first 16 hex characters of the SHA-256
  of `rule_id`, `severity`, `event_id`, `entity_id` and `summary`, joined by `\x1f`. `entity_id`
  None is the empty string, and `Conflict` rejects `entity_id == ""` (R62), so the two never meet.
  - An entry whose `id` is already in the file, whatever its `status`, is not appended again.
  - Existing entries are never rewritten or reordered.

## 3. Scope

### In scope

- `src/lorevault/checks.py`: `Conflict`, `run_all_checks`, `append_quarantine_queue`, and private
  helpers, including the live-edge set, merge resolution, and a private queue reader that the
  idempotency check uses.
- `src/lorevault/__init__.py`: export `Conflict`, `run_all_checks` and `append_quarantine_queue`,
  and set `__version__ = "0.3.0"`.
- `tests/test_checks.py` (§5.6).
- `docs/checks.md` (owned by `release_docs`, like `docs/queries.md`; R68).
- The release docs:
  - the `README.md` feature and roadmap lines, and `docs/ROADMAP.md`;
  - `CHANGELOG.md` `## [0.3.0]`;
  - the change log and the Step 6 note of `docs/Living_Master_Plan.md`;
  - version `0.3.0` in `pyproject.toml` and `tests/test_package.py`.
- The release gate (§5.8).

### Out of scope

- TJ's 12-28 follow-ups:
  - the fictional-calendar library (`world_time` stays as integers within one calendar, D2);
  - timed entity conditions.
- **Time-aware entity status.** 001 and D6 read the current `status` only (R64).
- **Changes to records.** Ingest (v0.4.0) writes them.
- **Running checks during compilation.** `compiler.py`, `schema.py` and `queries.py` do not
  change.
- **Resolving, reading or closing queue entries.** No public queue reader, no export (v0.5.0), and
  no queue pruning (R67).
- **The CLI and its exit codes** (v1.0.0).
- **Rules the matrix does not list:**
  - `world_end < world_start`;
  - `destroyed` or `consumed` items in 001;
  - `observer`, `certainty` or `projection` checks beyond D8 and D9;
  - a location conflict;
  - a valid `supersedes` chain that crosses statuses;
  - a chain that runs *into* a cycle without being on it (R63).
- **Alias resolution and fuzzy or partial-name matching** (v0.4.0).
- **Configurable thresholds, a performance target or smoke test, a new index or a schema
  change** (R70).
- **Model calls.**

## 4. User Stories (Atomic)

- **US1** (P0) As ingest, I want a dead or retired entity's later appearance caught, so that a corpse doesn't walk into canon. *Acceptance:* **Setup.** On a `tmp_path` vault, an NPC is `deceased`, with a live `state_change` at world 100 on which it holds `victim`. **Fires.** A live `event` at world 120 with the NPC as `guest` gives exactly one LV-CHK-001 `quarantine` conflict, with `event_id` = the 120 edge and `entity_id` = the NPC. **No conflict** when any one of these holds: the role is `flashback`, `corpse`, `memory`, `undead` or `mentioned` (handoff acceptance 2 is `flashback`); the kind is `rumor`, `amendment` or `retraction`; the start is ≤ 100; the calendar differs; the appearance edge has no `world_time`; or the edge is `quarantined` or superseded. **Reference point.** A later `state_change` naming the NPC only as `mentioned` does not move it (R57). A superseded `state_change` sets none (R50). **Merged ids.** An appearance under a merged alias id that resolves to the NPC fires, with `entity_id` = the NPC (R58). **Q1 = B.** A `deceased` or `retired` entity with no live `state_change` that has `world_time` and a non-exempt role for it gives one LV-CHK-001 `info` (§5.4).
- **US2** (P0) As a DM, I want broken supersession caught, so that the timeline can't contradict itself. *Acceptance:* **Fires**, each LV-CHK-002 `quarantine` with `entity_id None`: (a) `supersedes` names no hyperedge; (b) `A → B → A`, reported once, on the smallest canonical id in the cycle, and `A → A` is a cycle too; (c) the superseding edge's `session_recorded` is lower than the superseded edge's, whatever S's status. **No conflict:** an equal session; a valid chain; a cycle with no canonical member; a canonical edge whose chain runs into a cycle without being on it (only the cycle is reported) (R63).
- **US3** (P0) As ingest, I want a unique item's double ownership caught. *Acceptance:* **Fires.** Two live edges give one item two different `owner`s over overlapping intervals on one calendar (`[100, 300]` and `[200, 260]`): exactly one LV-CHK-003 `quarantine` conflict, on the newer edge (D5), with `entity_id` = the item. **No conflict** when: the item has the tag `non_unique` (handoff acceptance 2); its status is `destroyed` or `consumed`; the intervals only touch, as `[100, 199]` and `[200, 260]`; both claims are instants at different starts (Q2 = A); the owner is the same; the calendars differ; or the older claim is superseded by an `amendment` naming a new owner over the same interval (R50). **Merged ids.** The item split across a merged id and its target collides (R58).
- **US4** (P0) As a DM, I want dangling references caught and merged ones auto-noted. *Acceptance:* A missing id in an incidence or an `about` entry gives LV-CHK-004 `quarantine`. A `merged` id whose chain ends at a live entity gives LV-CHK-004 `info`, and the summary names the final id. A broken chain (null, missing or loop) gives `quarantine`. A `provisional:` id never gives a 004 conflict.
- **US5** (P1) As a recap agent's operator, I want leaks in party or public text flagged. *Acceptance:* **D8 fires.** A `party` projection on E contains (casefolded, whole term) the alias of an entity incident on E that the party has never cited: LV-CHK-005 `warn`. **D8 is silent** when: the entity was cited by the party at an earlier session; the term is only part of a word (`"Vancekin"` vs `Vance`); or the projection gives only part of the name. A name with a non-word edge (`'Ka`) matches at its edges. **The PC case.** A PC never cited by the party fires; once cited, it does not. **D9.** An `about` entity with no earlier party citation gives LV-CHK-005 `warn`, unless E has `(entity, introduced)`. A `faction:` observer never fires 005.
- **US6** (P0) As ingest, I want low-confidence and provisional extractions held back. *Acceptance:* `provenance.confidence: 0.84` and the integer `0` give LV-CHK-006 `quarantine` with `entity_id None`. `0.85` and an absent confidence do not fire. A `provisional:stranger` incidence or `about` entry gives LV-CHK-006 `quarantine` with `entity_id == "provisional:stranger"`.
- **US7** (P0) As a DM, I want quarantine conflicts in one queue I can read, annotate and diff. *Acceptance:* **On creation.** `append_quarantine_queue` creates the file and any missing parent directory, and writes the §5.5 header and one `lorevault-queue` block per quarantine conflict. **Idempotent.** A second call with the same conflicts leaves the bytes identical. **Never written:** `info` and `warn`. **Kept byte-for-byte:** text outside the entry blocks, a bare `yaml` block and CRLF lines. CRLF entry fences are still recognised, so nothing is duplicated. **Refused.** A queue block that does not parse raises `ValueError` and leaves the file untouched. **Nothing to write.** An empty list, or one with no quarantine conflicts, creates no file, and leaves an existing file's bytes and mtime unchanged. **Safety.** The lock is taken; a symlinked path writes through to its target; an existing mode is kept (R53-R56).
- **US8** (P0) As v1.0.0's e2e test, I want the sample vault to pass `check`. *Acceptance:* `run_all_checks` on the compiled sample vault returns exactly the five conflicts pinned in §5.6 T9, summaries included, in D12 order: one LV-CHK-001 `info` and four LV-CHK-005 `warn`. None is `quarantine`.
- **US9** (P1) As a caller, I want deterministic, side-effect-free checks. *Acceptance:* Two runs give equal lists in D12 order. After a run, `conn.total_changes`, `row_factory`, `text_factory` and `in_transaction` are unchanged. Results are identical under `sqlite3.Row`, a dict factory and `text_factory = bytes`.
- **US10** (P0) As a maintainer, I want the release documented and proven before it is pushed. *Acceptance:* `docs/checks.md` states D1-D14, the rule contract, the queue contract, the delta gate and §5.9. §5.8 passes on the release commit. `pytest tests/test_checks.py` exits 0 (handoff acceptance 3).

## 5. Technical Specifications

### 5.1 Architecture & trade-offs

**Imports.** `checks.py` imports these and nothing else (V6):
- the handoff's boundary: `sqlite3`, `dataclasses`, `typing` and `datetime`;
- more stdlib: `fcntl`, `hashlib`, `os`, `pathlib`, `re`, `secrets` and `json` (`json` only to
  decode `tags_json` and `provenance_json`);
- `yaml`, for the queue.

It does not import `compiler`, `schema` or `queries`. It mirrors two constants, each with a comment
naming `schema.py`:
- `ENTITY_STATUSES`;
- the id grammar's prefix split (the part before the first `:`).

T10 asserts from the test side that the mirrored `ENTITY_STATUSES` equals `schema.ENTITY_STATUSES`.

**Data flow.**
1. Load five row sets with plain `SELECT ... ORDER BY` on one fresh cursor: `entities`,
   `hyperedges`, `incidences`, `observations` and `observation_about`.
2. Build the in-memory maps, the **live-edge set** (D1) and the **merge resolver** (D7, D7a).
3. Run six pure functions, `_chk_001` to `_chk_006`, each taking the maps and returning conflicts.
4. `run_all_checks` concatenates the results, sorts them and removes duplicates (D12).

**Trade-off.** The rules are evaluated in Python, not SQL.
- Each rule is a readable function with its own tests.
- There is no SQLite-version dependency.
- Cycle detection and merge-chain walks are plain loops.
- The cost is memory in proportion to the index, which is fine for a campaign-sized vault.

**Index requirements.**
- An index compiled before v0.2.0 (it has no `observation_about`) raises
  `sqlite3.OperationalError`.
- A connection to a database that is not an index fails at the first query, unwrapped.

**`Conflict`.** The handoff's frozen dataclass, with the field order unchanged. `__post_init__`
raises `ValueError` when:
- `re.fullmatch(r"LV-CHK-00[1-6]", rule_id)` fails;
- `severity` is not one of the three literals;
- `event_id` or `summary` is empty;
- `entity_id == ""` (R62).

### 5.2 Blast radius

Measured with `python3 .agents/scripts/hyper_ledger.py impact` (the draft's runs; the red team
re-ran the second):
- `--files src/lorevault/__init__.py` → `["lorevault"]`;
- `--nodes vault_compiler` → `["vault_compiler", "vault_queries"]`;
- `--nodes release_docs` → `["release_docs"]`.

`hyper_codegraph.py search` returned `stale_index` (backend `codebase-memory-mcp`), so the radius
rests on the ledger's `files:` globs and direct reads.

**New node:** `vault_checks` (Atomic, parent `lorevault`). It owns `src/lorevault/checks.py` and
`tests/test_checks.py`, and `depends_on: [vault_compiler]`.
- `docs/checks.md` joins `release_docs`, as `docs/queries.md` did (R68).
- `vault_schema`, `vault_compiler` and `vault_queries` are not modified.
- `lorevault`, `package_scaffold` and `release_docs` change only in their version, export and doc
  lines.

### 5.3 Execution checklist

1. **01-conflict-core.** `Conflict`; the read path (D11); the live-edge set (D1) and the merge
   resolver (D7a), so that 02 and 03 consume them; `run_all_checks` with sorting and duplicate
   removal; LV-CHK-002, 004 and 006. Tests T2, T4, T6, T10.
2. **02-world-time-rules.** LV-CHK-001 under Q1 = B, and LV-CHK-003 under Q2 = A (D2-D7a).
   Tests T1 and T3.
3. **03-epistemic-guard.** LV-CHK-005 (D8, D9). Tests T5 and the pinned sample-vault list T9.
4. **04-quarantine-queue.** `append_quarantine_queue` (§5.5, D13, D14, R53-R56, R66). Tests T7
   and T8.
5. **05-docs.** `docs/checks.md`; the `__init__` exports; version 0.3.0; the README, ROADMAP,
   CHANGELOG and Living Master Plan entries.
6. **06-release-gate** (§5.8). It starts only after `v0.2.0` is tagged.

01 → 02 → 03 run in order. 04 depends on 01 only. 05 depends on 01-04, and 06 on 05.

### 5.4 Rule contract

**Terms.**
- **Live** (D1): `canonical`, and not superseded by a canonical edge.
- **Incident:** the edge has an `incidences` row for the entity, whatever its role.
- **Exempt roles (001):** `flashback`, `corpse`, `memory`, `undead`, `mentioned`.
- **Exempt kinds (001):** `rumor`, `amendment`, `retraction`.

| Rule | Severity | Fires when | Exempt / silent | `event_id` / `entity_id` | Summary template |
| LV-CHK-001 | quarantine | X (resolved, D7a) is `deceased` or `retired`. Its **reference point** on calendar C is the max `world_start` over live `state_change` edges on C, with `world_time`, on which X holds at least one non-exempt role. A live edge E on C with `world_time` and a non-exempt kind, on which X holds at least one non-exempt role, has `world_start` > the reference point. | E's kind is exempt; every role X holds on E is exempt; X has no reference point on E's calendar; E has no `world_time` | E / X | `"{X} is {status} (since world {ref} on {calendar}) but appears in {E} at world {start}"` |
| LV-CHK-001 | info | (Q1 = B) X is `deceased` or `retired`, has **no** reference point on any calendar, and at least one live edge with a non-exempt kind on which X holds a non-exempt role | X has a reference point on some calendar; X has no such appearance | the smallest such edge id / X | `"{X} is {status} but has no live state_change with world time; its appearances are unchecked"` |
| LV-CHK-002 | quarantine | E is canonical, and: (a) E's `supersedes` names no hyperedge row; (b) E is on a `supersedes` cycle (the walk crosses every status); (c) `E.session_recorded < S.session_recorded`, where S has any status | Equal sessions. (b) is reported once per cycle, on its smallest canonical id; a cycle with no canonical member is silent; an edge whose chain enters a cycle without being on it is not reported | E / None | `"{E} supersedes missing {S}"` · `"supersedes cycle: {ids in walk order from E, joined by ' -> '}"` · `"{E} (session {a}) supersedes later-recorded {S} (session {b})"` |
| LV-CHK-003 | quarantine | Two ownership claims (D3) on one resolved item, with distinct owners and overlapping intervals (D4, instants for an absent end), on one calendar | The item has the tag `non_unique`, or the status `destroyed` or `consumed` (D6) | the newer edge (D5) / item | `"{item} owned by {o1} in {e1} [{s1},{e1end}] and {o2} in {e2} [{s2},{e2end}]"`, with the older claim first |
| LV-CHK-004 | quarantine or info | On any canonical edge, an incidence or `about` id has no `entities` row (quarantine), or names a `merged` entity whose chain resolves (info) or breaks (quarantine) | `provisional:` ids | E / the referenced id | `"{E} references missing entity {X}"` · `"{E} references merged {X}; resolves to {Y}"` · `"{E} references merged {X}; merged_into chain breaks at {Z}"` |
| LV-CHK-005 | warn | D8 (a withheld entity's name or alias appears in the projection) or D9 (an `about` entity with no earlier citation by the same observer, and no `introduced` role) | Observers other than exactly `party` or `public`; edges that are not live | E / the entity | `"{observer} observation at session {k} on {E} names withheld {X} as '{term}'"` · `"{observer} observation at session {k} on {E} cites {X} before any earlier {observer} observation"` |
| LV-CHK-006 | quarantine | On a live edge, `provenance.confidence < 0.85`, or an incidence or `about` id has the prefix `provisional` | An absent confidence; edges that are not live | E / None, or the provisional id | `"{E} confidence {c} is below 0.85"` · `"{E} references provisional entity {X}"` |

**Formatting.**
- World-time bounds render as integers. A missing `world_end` renders as the start.
- A `NULL` calendar renders as `-`.
- `{c}` renders as Python `repr` of the stored number.
- Summaries are single-line: any newline that came from the data becomes a space.

**Role exemption (001).** The appearance counts unless *every* role X holds on E is exempt:
`guest` together with `memory` still fires. The same test decides whether a `state_change`
counts toward the reference point.

### 5.5 Queue file contract (`quarantine/queue.md`)

The caller passes the path; the function does not resolve the vault. The file is Markdown, so a DM
can read and annotate it:

````markdown
# LoreVault quarantine queue

Entries are appended by `lorevault.checks.append_quarantine_queue`. Each entry is one fenced block
whose info string is `yaml lorevault-queue`; other text, other code blocks included, is ignored by
tools and kept as written. This file is DM-only: never place it in a party-exported directory.

```yaml lorevault-queue
id: "3f9c0a1b2c3d4e5f"
rule_id: "LV-CHK-003"
severity: "quarantine"
event_id: "evt:second_claim"
entity_id: "item:silver_chalice"
summary: "item:silver_chalice owned by npc:lord_vance in evt:first_claim [100,300] and pc:wren_ashgrove in evt:second_claim [200,260]"
detected_at: "2027-01-05T18:22:04Z"
status: "open"
```
````

- **Keys.** Each entry has exactly these eight keys, in this order.
  - **Quoting (R55).** Every value is a YAML double-quoted scalar on one line, `id` included. The
    one exception is an absent `entity_id`, written as bare `null`.
  - **`detected_at`** is UTC to the second. It comes from one module-level clock function that
    tests monkeypatch (R66). It is the only field that varies between runs, and it is not part of
    `id`.
  - **`status`** is written as `"open"`. v0.3.0 never writes another value and never changes an
    existing entry.
- **Escaping (R55, R66).** Scalars come from PyYAML's double-quoted emitter: the string alone,
  `default_style='"'`, `allow_unicode=True`, and a width that never folds. Every value must
  round-trip through `yaml.safe_load` to the same string. A quoted value cannot start a line with
  three backticks, so a summary cannot close its fence.
- **Fences (R56).** A line opens an entry when, after `rstrip("\r\n \t")`, it is exactly the
  fence ```` ```yaml lorevault-queue ````. The entry closes at the next line that, stripped the same
  way, is exactly ```` ``` ````. Any other block, a bare ```` ```yaml ```` included, is text.
- **Reading.** Each entry is parsed with `yaml.safe_load`. A block that fails to parse, is not a
  mapping or has no `str` `id` raises `ValueError` naming the block's line number. The file is then
  left untouched.
- **Writing (R53, R54, R56).**
  1. Resolve `queue_path` with `os.path.realpath`, so that a symlink writes through to its target.
  2. Hold an exclusive `fcntl.flock` on the sidecar `<target>.lock` across read, check and replace.
     The lock file is created if missing and never deleted.
  3. Read the existing bytes in binary and copy them verbatim. Append the new entries after them,
     with UTF-8 and LF for new text only. Add an LF first if the file does not end in one, and
     keep one blank line between blocks.
  4. Write to a temporary file in the same directory, `fsync` it, and give it the existing file's
     mode (a new file keeps the temporary file's `0600`).
  5. Swap it in with `os.replace`, then `fsync` the directory.
  6. The header is written only when the file is created.
  7. When nothing is new, nothing is written: the bytes and mtime stay as they are.
- **Order.** New entries are appended in D12 order.
- **Inputs.**
  - `queue_path` is a `str` or a `PathLike`.
  - `conflicts` must be a `list` of `Conflict`, or the call raises `TypeError`.
  - A directory at the resolved path raises `IsADirectoryError`.
- **Retention (R67).** The file only grows, and a resolved entry stays as the DM left it. When a
  conflict's summary changes (data or template), a new entry is appended and the old one stays
  until the DM closes it.

`docs/checks.md` states this format as a contract under the add-only rule: a later version may add
a key, but never rename or remove one. v0.5.0's exporter reads it.

### 5.6 Tests (`tests/test_checks.py`)

**How the tests are built.**
- Every case but T9 is built in `tmp_path` from team-invented records and compiled with
  `compile_vault`. The sample vault is not edited.
- Each "fires" test asserts the **entire** returned list.
- Fixtures avoid `party` observations unless they test 005.

**The tests.**
- **T1.** LV-CHK-001: the positive case, every exemption in US1, an appearance without
  `world_time`, the `mentioned` posthumous `state_change` (no move), a superseded `state_change`
  (no reference point), the merged-alias appearance, and the Q1 = B `info` case. The `info` case
  includes a `state_change` that has no `world_time` and one where X holds only an exempt role.
- **T2.** LV-CHK-002: (a); (b) with a two-cycle, a self-cycle, a non-canonical-only cycle (silent)
  and a cycle entry (only the cycle reported); (c) with S `quarantined`; an equal session and a
  valid chain do not fire.
- **T3.** LV-CHK-003:
  - fires: two edges, and two owners in one edge;
  - does not fire: `non_unique` (handoff acceptance 2), `destroyed`, `consumed`, touching
    intervals, two instants at different starts, the same owner, a different calendar, and a
    superseding amendment;
  - also: the merged-item collision.
- **T4.** LV-CHK-004: missing (an incidence and an `about` entry), merged with a resolving chain,
  merged with a broken chain (null, missing, loop), and a `provisional:` id not reported. A missing
  id on a superseded canonical edge is still reported.
- **T5.** LV-CHK-005:
  - D8 matches: a name match, an alias match, whole-term only (`"Vancekin"`), a casefold match, a
    non-word-edged name, no partial-name match, and an earlier-cited entity not withheld;
  - the PC case: never cited fires, cited does not;
  - D9: an uncited first mention, the `introduced` exemption, a same-session pair both warning, and
    a `faction:` observer not firing.
- **T6.** LV-CHK-006: `0.84` and `0` fire; `0.85` and an absent confidence do not; a `provisional:`
  incidence and `about` entry fire; a superseded edge does not.
- **T7.** Queue format:
  - the header on creation, the key order, and every value double-quoted;
  - an id of digits only, by a monkeypatched hash, reads back as `str` (R55);
  - the escaping vectors round-trip through the reader: a fence plus a newline, a backslash, `"`,
    a tab, a non-BMP character, `#`, `: `, and a leading `*`, `&` or `!`;
  - with the clock monkeypatched, the output is byte-exact.
- **T8.** Queue behaviour:
  - a second call is byte-identical;
  - `info` and `warn` are not written;
  - an empty list creates no file, and on an existing file it leaves bytes and mtime unchanged;
  - a corrupt queue block raises `ValueError` and leaves the file unchanged;
  - a bare `yaml` block written by a DM is kept and does not fail;
  - a CRLF file keeps its bytes, its entries are recognised and none is duplicated;
  - the parent directory is created;
  - `TypeError` and `IsADirectoryError`;
  - a symlinked path writes through, and the link stays a link;
  - an existing `0640` mode is kept;
  - `fcntl.flock` is called with `LOCK_EX` (monkeypatched).
- **T9.** The pinned sample-vault list, asserted whole, in D12 order:
  1. `LV-CHK-001` `info`, `evt:duke_poisoned`, `npc:duke_aldric`:
     `"npc:duke_aldric is deceased but has no live state_change with world time; its appearances are unchecked"`
  2. `LV-CHK-005` `warn`, `evt:duke_poisoned`, `faction:rival_faction`:
     `"party observation at session 12 on evt:duke_poisoned cites faction:rival_faction before any earlier party observation"`
  3. `LV-CHK-005` `warn`, `evt:duke_poisoned`, `npc:lord_vance`:
     `"party observation at session 14 on evt:duke_poisoned cites npc:lord_vance before any earlier party observation"`
  4. `LV-CHK-005` `warn`, `evt:harvest_feast`, `location:castle_marrow`:
     `"party observation at session 9 on evt:harvest_feast cites location:castle_marrow before any earlier party observation"`
  5. `LV-CHK-005` `warn`, `evt:harvest_feast`, `npc:duke_aldric`:
     `"party observation at session 9 on evt:harvest_feast cites npc:duke_aldric before any earlier party observation"`

  Several rules stay silent on this vault:
  - D8 is silent: no withheld name appears in a party projection (resolve checked this by hand
    against the records).
  - 002 is silent: there is no `supersedes`.
  - 003 is silent: there is no `owner` role.
  - 004 is silent: every id resolves.
  - 006 is silent: there is no provenance.
  - `evt:chalice_rumor` is quarantined, so it is skipped.

  If the build finds a different list, that is a finding for the lead, not a reason to edit the
  test.
- **T10.** `Conflict` validation, including `entity_id=""` and a partial `rule_id`. Also:
  determinism; the connection invariants and factory independence (US9); a pre-v0.2.0 index
  raising `OperationalError`; the mirrored `ENTITY_STATUSES` equal to `schema.ENTITY_STATUSES`;
  and an AST walk showing `checks.py` imports nothing outside §5.1's list.

Every test run goes through the host's heavy-job queue (lease). Exit code 75 means the queue was
busy: retry it, and never read it as a verdict.

### 5.7 Contracts and dependencies

- **Runtime:** stdlib plus `pyyaml>=6.0`, unchanged. **Development:** `pytest>=8.0`, unchanged. No
  new dependency (`fcntl` is stdlib on Linux and macOS), so no new licence check. The slice proof
  records "dependency set unchanged" with the `hyper_scans.py licences` output.
- **Public API added:** `Conflict`, `run_all_checks(conn)` and
  `append_quarantine_queue(queue_path, conflicts)`. The signatures match the handoff exactly.
- **The delta gate (R52), the contract v0.4.0 consumes.** `docs/checks.md` states it in these
  words:
  > A candidate introduces a quarantine conflict iff
  > `set(run_all_checks(after)) - set(run_all_checks(before))` contains a conflict with
  > `severity == "quarantine"`.
  - `Conflict` is frozen and hashable, and the D12 summaries are deterministic, so the difference
    is exact.
  - If a candidate changes the summary of an existing conflict (for example, by moving 001's
    reference point), that counts as introducing a conflict. This is deliberate and conservative.
  - `docs/checks.md` also states, per rule, which edge `event_id` names (§5.4). That edge is not
    always the candidate, which is why a filter on `event_id` is not the gate.
- **Writer guidance for v0.4.0 (R57).** `docs/checks.md` says that LV-CHK-001 checks a death or
  retirement only when it is recorded as `kind: state_change` with `world_time`, and that
  otherwise it gives only the Q1 = B `info`.
- **Consumed later:**
  - v0.4.0: the `provisional:` prefix (D10) and the delta gate;
  - v0.5.0: the queue format (§5.5);
  - v1.0.0: "any quarantine conflict" maps to exit code 2.

### 5.8 Release gate (slice 06; all on the release commit, before any push)

0. v0.2.0's release gate has passed, and `v0.2.0` is tagged on an ancestor of the release commit.
1. `pytest` (the whole suite) exits 0 through the heavy-job queue.
2. `pip install -e ".[dev]"` exits 0 in a fresh venv.
3. `python3 .agents/scripts/hyper_scans.py licences` exits 0, and the dependency set equals
   v0.2.0's.
4. The privacy scans:
   - `python3 .agents/scripts/hyper_scans.py secrets` and `home-paths` exit 0 over
     `<base>..HEAD`;
   - a run-time scan of the added lines finds neither the host's hostname nor its username, after
     removing the one allowed `github.com/<handle>/` form (v010 R26).
5. `python3 .agents/scripts/hyper_data.py validate` exits 0.
6. `python3 .agents/scripts/hyper_readme.py check --release v0.3.0` exits 0.
7. `git grep -n -i zhentarim -- src tests README.md CHANGELOG.md docs/checks.md docs/queries.md
   docs/schema.md docs/ROADMAP.md` finds nothing (R25, STORY-0004).

### 5.9 Deviations from the handoff

| # | Handoff text | This project | Source |
| V1 | Files: `checks.py` and `test_checks.py` | Also `docs/checks.md`, the `__init__` exports and the release docs | §3 |
| V2 | LV-CHK-004: "Incidence references" | Also observation `about` entries | D7; v0.2.0 Q2 = A |
| V3 | LV-CHK-004: merged with `merged_into` set → info | A broken chain → quarantine | D7 |
| V4 | LV-CHK-003: the `non_unique` tag | Read from the item *entity*; events have no tags | D6 |
| V5 | LV-CHK-005: "dm-only aliases/secrets"; "cites" | Withheld = not yet cited by this observer (D8); citation is `about` (D9). No alias can be marked secret, so a secret alias of an already-cited entity is not detected | D8, D9, R59 |
| V6 | Boundary: `sqlite3`, `dataclasses`, `typing`, `datetime` | Also `fcntl`, `hashlib`, `json`, `os`, `pathlib`, `re`, `secrets` (stdlib) and `yaml` | §5.1 |
| V7 | (silent) "later" in LV-CHK-001 | The reference point is the max `world_start` of live `state_change` edges where X holds a non-exempt role | Q1 = B, R57 |
| V8 | LV-CHK-001 severity: quarantine | Also `info` for an entity with no usable lifecycle event | Q1 = B, R57 |
| V9 | (silent) superseded edges | Rules 001, 003, 005 and 006 compare live edges (canonical, not superseded by a canonical edge) | R50 |
| V10 | (silent) merged ids in 001/003 | 001 and 003 follow resolving `merged_into` chains | R58 |
| V11 | (silent) "zero conflicts" gate | Defined as the delta gate | R52 |

### 5.10 Trade-off log (resolve, 2026-12-31)

These are rulings on the red-team report (`f09215a`). The lead decided Q1, Q2 and RT-03 (row
`qitem-20261231205125-ea9065f8e950d561`), and the rest take the red team's recommended fix. TJ was
not asked. Each ruling is PROPOSED lore, open to TJ at `/hyper-lore-approve` or in a replan.
Numbering continues v020's log, which ended at R49.

| R | Finding | Decision |
|---|---|---|
| R50 | RT-01 (High) | Live edge = canonical and not superseded by a canonical edge. 001, 003, 005 (including prior citations) and 006 compare live edges. 004 checks every canonical edge. 002 walks every row. V9. Tests: a superseding amendment does not fire 003; a superseded `state_change` sets no reference point. |
| R51 | RT-02 (High), Q2 | Lead: take the red team's recommended fix. The report lists three semantics (A instant, B open-ended, C succession) and gives a concrete fix only for A, so **A stands**. `[200, …]` becomes `[200, 260]` in D4 and US3. The instant rule is the first 003 note in `docs/checks.md`. T3 pins two instants at different starts as silent. Reading recorded for the lead: B or C is a later replan. |
| R52 | RT-03 (High) | Lead: adopt the delta gate as the v0.4.0 contract (§5.7). D5 no longer claims its `event_id` is the edge ingest quarantines. `docs/checks.md` names, per rule, the edge `event_id` points to. V11. The `Conflict` API is unchanged. |
| R53 | RT-04 (Medium) | Exclusive `fcntl.flock` on the sidecar `<target>.lock` across read, check and replace. §7's row is corrected. The unit test monkeypatches `flock`. There is no two-process race test. |
| R54 | RT-05 (Medium) | `fsync` the temporary file before `os.replace`, then the directory. Resolve the symlink with `realpath` and write through to the target. Keep the existing mode; a new file keeps `0600`. |
| R55 | RT-06 (Medium) | Every value is double-quoted except a bare `null` `entity_id`, `id` included, and the example is fixed. PyYAML's double-quoted scalar emitter is used. T7 tests an id of digits only. |
| R56 | RT-07 (Medium) | The entry info string is `yaml lorevault-queue`, and any other block is text. Fences are matched after `rstrip("\r\n \t")`. Existing bytes are copied verbatim, and LF applies to new text only. §6 says byte-for-byte. |
| R57 | RT-08 (Medium), Q1 | Lead: **Q1 = B**. The reference point is the max `world_start` over live canonical `state_change` edges with `world_time` on which X holds a non-exempt role, per calendar. A `deceased` or `retired` X with no reference point on any calendar, and at least one qualifying appearance, gets one `info` on its smallest such edge id. The handoff's `Conflict` needs an `event_id`, so an entity with no appearance is silent. V7, V8. The writer guidance for v0.4.0 goes in `docs/checks.md`. T9 gains the duke's `info`. |
| R58 | RT-09 (Medium) | 001 and 003 resolve incident ids through resolving `merged_into` chains (D7a). Broken chains are left to 004. V10. One test each. |
| R59 | RT-10 (Medium) | Withheld = a candidate (incident on E, or in the `about` of E's dm observations) that this observer has not cited at `known_from_session <= k` on a live edge. V5 gains the secret-alias limit. T5 has the PC line: never cited fires, cited does not. This changes nothing on the sample vault (checked by hand). |
| R60 | RT-11 (Low) | T9 is written in D12 order with full summaries (§5.6), re-derived after R50, R57 and R59. |
| R61 | RT-12 (Low) | `(?<!\w)` and `(?!\w)` instead of `\b`; `str.casefold` on both sides; full names and aliases only, documented. |
| R62 | RT-13 (Low) | `Conflict` rejects `entity_id == ""`. `rule_id` is matched with `re.fullmatch`. |
| R63 | RT-14 (Low) | 002 (c): S of any status. A cycle with no canonical member is silent. A chain entering a cycle is not reported, and only the cycle is. Each gets a test. |
| R64 | RT-15 (Low) | `docs/checks.md` states that exemption statuses are current and timeless and that only `type: item` is checked. "Time-aware entity status" is added to Out of scope. |
| R65 | RT-16 (Low) | `provisional` is a reserved prefix, documented. 006 fires regardless. No compiler change. |
| R66 | RT-17 (Low) | `detected_at` comes from one module-level clock function that tests monkeypatch. The T7 escaping vectors are widened. |
| R67 | RT-18 (Low) | Retention is documented: the file only grows; a summary change appends a new entry; nothing prunes. |
| R68 | RT-19 (Low) | `docs/checks.md` goes to `release_docs`, the `docs/queries.md` convention. `vault_checks` owns `checks.py` and `test_checks.py`. |
| R69 | RT §1, §2 D2, D9, D11, §5.1, §5.3 | `docs/checks.md` states the rule-7 coverage, D2's invisibility of edges without `world_time`, D9's same-session pair, and D11's `text_factory` limit. The mirrored constants carry comments, and T10 asserts their equality. The live-edge set and merge resolver move into slice 01. |
| R70 | RT §5.1 (optional) | No performance smoke test. §3 rules out a target, and a test would cost a heavy-job lease for a campaign-sized vault. A note for the lead if real vaults grow. |

## 6. Negative Constraints

- **DO NOT** modify any record, status or database row in `run_all_checks`, or change the caller's
  connection.
- **DO NOT** rewrite, reorder or delete an existing queue entry, or any text outside the entry
  blocks. Keep it byte-for-byte, line endings included.
- **DO NOT** replace a symlink at `queue_path` with a regular file. Write through to its target.
- **DO NOT** write `info` or `warn` conflicts to the queue.
- **DO NOT** treat a bare `yaml` block as a queue entry.
- **DO NOT** change `schema.py`, `compiler.py`, `queries.py`, `docs/schema.md`, `docs/queries.md`
  or the sample vault.
- **DO NOT** add a dependency, use SQL newer than SQLite 3.8, or put a variable into SQL text.
- **DO NOT** treat a missing `provenance.confidence` as low.
- **DO NOT** match observers by prefix or hierarchy. `party` and `public` are exact strings.
- **DO NOT** count a superseded or non-canonical edge as canon in 001, 003, 005 or 006.
- **DO NOT** name the handoff's published-setting faction in any tracked product file (R25).
- **DO NOT** edit `docs/handoff/`, read Metis or Tablehand, or put a home path or hostname in a
  tracked file.
- **DO NOT** tag or push v0.3.0 before v0.2.0's release gate passes and `v0.2.0` is tagged.

## 7. Risks & Mitigation

| Risk | Mitigation |
|---|---|
| Vaults that record deaths as plain `event`s leave LV-CHK-001 blind | Q1 = B gives each affected entity an `info`, so `check` shows the gap. `docs/checks.md` carries the v0.4.0 writer guidance (R57). |
| A correction through `supersedes` is flagged as a contradiction | Live edges only (R50), with tests. |
| One existing canonical conflict blocks all later ingest | The delta gate is the contract (R52). |
| Open-ended ownership is never caught (Q2 = A) | Documented as the first 003 note; held intervals need an end. B or C is a replan if it bites (R51). |
| D9 warns on every first mention, which is noisy | `warn` only, never queued. `introduced` silences it. The sample vault gives 4 warnings, reported in the slice proof. |
| D8 false positives on short names, or misses at non-word edges | `warn` only. Lookaround boundaries, casefold, `re.escape`. T5 pins the edge cases. |
| Two concurrent writers lose an append, and the event is then quarantined with no entry | `flock` on a sidecar lock across read, check and replace (R53). |
| A crash leaves an empty queue; a symlink is replaced; the mode resets to world-readable | `fsync` of the file and directory, `realpath` write-through, mode kept or `0600` (R54). |
| A summary holds DM secrets | The queue is DM-only (v0.5.0 exports it to `dm/`). The header and `docs/checks.md` say so; the mode is kept (R54). |
| v0.2.0's gate fails after v0.3.0 is built on it | v0.3.0 touches no v0.2.0 module. Fixes merge forward, and gate item 0 blocks the release. |
| A template change re-queues old conflicts under new ids | Templates are a contract in `docs/checks.md`. A change is a CHANGELOG note, and old entries stay (R67). |

## 8. Success Metrics

- Handoff acceptance 1-3:
  - each rule fires alone with the exact `rule_id` and `severity` (T1-T6);
  - the `flashback` and `non_unique` exemptions suppress 001 and 003 (T1, T3);
  - `pytest tests/test_checks.py` exits 0.
- The sample vault gives exactly the five T9 conflicts, with zero quarantine-severity, so v1.0.0's
  e2e keeps exit code 0.
- A repeated `append_quarantine_queue` is byte-identical (T8).
- Every §5.8 item passes on the release commit.

## Slices

<!-- BEGIN HACF GENERATED: slices -->
| id | slice | intent |
|---|---|---|
| OPR.99.0.3.1 | slices/01-conflict-core | Create src/lorevault/checks.py with the handoff's Conflict, the read path, the live-edge set, the merge resolver and run_all_checks with its D12 order, and implement the structural rules LV-CHK-002, LV-CHK-004 and LV-CHK-006. |
| OPR.99.0.3.2 | slices/02-world-time-rules | Implement LV-CHK-001 (Q1 = B reference point and info) and LV-CHK-003 (Q2 = A instant ownership) on slice 01's live edges and merge resolver, with both handoff exemption tests. |
| OPR.99.0.3.3 | slices/03-epistemic-guard | Implement LV-CHK-005 (D8 withheld-name leaks and D9 uncited first mentions for exact party and public observers) and pin the sample vault's exact five-conflict list. |
| OPR.99.0.3.4 | slices/04-quarantine-queue | Implement append_quarantine_queue to the mission 5.5 contract: an idempotent, locked, durable append of quarantine-severity conflicts as quoted yaml lorevault-queue blocks that never alters the DM's text. |
| OPR.99.0.3.5 | slices/05-check-docs | Write docs/checks.md as the rule, queue and delta-gate contract, export the public API, and update the README, roadmap, CHANGELOG, Living Master Plan and the package version to 0.3.0, recording every deviation from the handoff. |
| OPR.99.0.3.6 | slices/06-release-gate | Prove v0.3.0 on its release commit with the mission 5.8 gate (v0.2.0 tagged on an ancestor, whole suite, fresh install, licences unchanged, privacy scans, data guard, README check, published-name grep) before the lead tags and pushes. |
<!-- END HACF GENERATED: slices -->

## Status

- compiled (Q1 = B, Q2 = A, RT-03 delta gate; lead row `qitem-20261231205125-ea9065f8e950d561`, 12-31)

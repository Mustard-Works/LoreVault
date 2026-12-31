---
intent: 'Add lorevault.checks: six deterministic, read-only consistency rules (LV-CHK-001 to LV-CHK-006) over the compiled index that return typed Conflict records, and an idempotent writer that appends quarantine-severity conflicts to a structured YAML queue (quarantine/queue.md), released as v0.3.0.'
hacf_schema: 1
hacf_type: SuperPRD
hacf_status: draft
lore_refs: [ADR-0003, ADR-0005, ADR-0008, STORY-0004]
---

# SuperPRD: LoreVault v0.3.0 (Deterministic Consistency Checks & Quarantine)

## Intent

Add `lorevault.checks`: six deterministic, read-only consistency rules (`LV-CHK-001` to
`LV-CHK-006`) over the compiled index that return typed `Conflict` records, and an idempotent
writer that appends quarantine-severity conflicts to a structured YAML queue
(`quarantine/queue.md`), released as v0.3.0.

> **Draft (architect, 2026-12-31).** Lead row `qitem-20261231203955-c9b86cd2754a7b8a`. Written
> without an interview, under TJ's standing rule of 12-31 ("Everything should be building"). Every
> choice below that the handoff does not fix is a **Recommended default**, numbered D1-D14 in §2.
> The one real fork is listed as **Q1** with options A and B and a recommendation. The draft
> assumes the recommended option (A). Nobody has asked TJ yet. That is the lead's call.

**Inputs (read-only):** `docs/handoff/v0.3.0.md`, `docs/handoff/LoreVault_Master_Handoff.md`
(rule 7), `docs/handoff/v0.4.0.md`, `v0.5.0.md` and `v1.0.0.md` (the consumers of this release),
`docs/Living_Master_Plan.md`, `missions/v010` and `missions/v020`. The decisions log is kept off
the repo. Project rules: `CLAUDE.md` ("LoreVault: project rules").

**Base.** Branch `feature/v0.3.0` was cut from `feature/v0.2.0` at `1ed23d2`. v0.2.0 is built
through slice 05, with every slice audited PASS-PENDING-TESTS. **v0.2.0's release gate (its slice
06) is still owed.** It waits for the host's heavy-job lanes (about 01-04). This mission plans on
the v0.2.0 code as built. Its own release gate comes after v0.2.0's, and v0.3.0 is not tagged
before v0.2.0 (§5.8).

## 1. Introduction & Goals

**Problem.** v0.1.0's compiler checks shape and never meaning (ADR-0003): a dangling entity id, a
dead NPC showing up at a later feast, two owners of one unique item and a `supersedes` cycle all
compile cleanly. v0.2.0 can read that state safely, but nothing tells anyone that it is wrong.
The Lore Keeper skill (v0.4.0) auto-commits canon optimistically. Master Handoff rule 7 makes
that safe only if "zero conflicts" can be computed deterministically, and if contradictions land
in a queue a DM reads instead of being silently written as canon.

**Solution overview.** v0.3.0 delivers:

1. `src/lorevault/checks.py` containing:
   - the handoff's frozen `Conflict` dataclass;
   - `run_all_checks(conn) -> list[Conflict]`, which runs the six rules of §5.4 over a compiled
     index, read-only and in a deterministic order;
   - `append_quarantine_queue(queue_path, conflicts) -> None`, which appends the
     `quarantine`-severity conflicts to the queue file of §5.5. It is atomic and idempotent.
2. `tests/test_checks.py`: a synthetic conflict suite built in `tmp_path` from team-invented
   records. One test triggers each rule on its own, and the handoff's two exemption tests are
   included. The suite also pins the sample vault's exact conflict list and covers the queue
   format, idempotency and determinism (§5.6).
3. `docs/checks.md`: the rule contract (the exact definitions, exemptions and severities) and the
   queue file format. It is to checks what `docs/queries.md` is to reads. v0.4.0 and v0.5.0 build
   on it.
4. The release docs and the release gate (§5.8). The lead tags and pushes, under TJ's standing go
   (12-27, Q4 "A").

**Audience.** A trusted Python caller in the first instance: the v0.4.0 `ingest.py` quarantine
gate. Later consumers are v1.0.0's `lorevault check [--strict]` (exit code 2 when a
quarantine-severity conflict fires) and v0.5.0's exporter, which turns the queue into
`dm/journals/quarantine_queue.json`.

**Guiding principle: checks report and never repair.** `run_all_checks` reads the index and
returns conflicts. It never changes a record, a status or the database. Writing
`status: quarantined` into a vault file is v0.4.0's job. The one write in this release is the
queue append, and it only ever adds entries.

## 2. Confidence Mandate

**Score: 8/10.** The handoff fixes the rule IDs, severities, the dataclass, both signatures and
the acceptance gates. It leaves the meaning of six phrases open: "later" (001), "owner" and
"item" (003), "dm-only aliases/secrets" and "cites" (005), "provisional entity ID" (006), and the
queue file's layout. Defaults D1-D14 fix each one in a single place, and Q1 is the one fork whose
answer changes what the product catches.

### Open question (a real fork; the lead decides whether TJ is asked)

**Q1. What "later" means in LV-CHK-001.** Entity `status` has no time axis. A `deceased` record
does not say *when* the entity died, so "appears in a later `world_start` hyperedge" needs a
reference point.

- **A (Recommended):** The reference point is the `world_start` of the entity's **latest
  canonical `state_change` event**: the latest canonical edge with `kind: state_change` and an
  incidence on the entity, compared on the same calendar. A later non-exempt appearance on that
  calendar is a `quarantine` conflict. An entity with no such event has no reference point, so
  LV-CHK-001 is silent for it, and `docs/checks.md` says so: "record a death or retirement as a
  `state_change` event, or LV-CHK-001 cannot see it". This uses the event kind the schema already
  has for exactly this purpose and invents nothing.
  - Cost: in the sample vault, Duke Aldric is `deceased`, but his death is recorded as
    `kind: event` (`evt:duke_poisoned`), so 001 never sees him.
- **B:** As A, and an entity that is `deceased`/`retired` but has no `state_change` event also
  gets an `info` conflict under LV-CHK-001 ("no lifecycle event; appearances unchecked"). This
  makes the blind spot visible: the sample vault gains one `info` conflict, for the duke. Cost: a
  severity the handoff does not list for this rule (deviation V8), plus one more test and doc
  line.

Either answer leaves v1.0.0's `check` exit code at 0 on the sample vault, because `info` never
quarantines. **Recommendation: A.** It is the handoff's rule as written. B is a cheap later
addition if the blind spot bites.

### Decided (Recommended defaults; red team, challenge freely)

- **D1. Which edges are checked.** Only `canonical` edges are checked, on either side of a
  comparison. `quarantined` edges are already in the queue and are not canon. `retracted` edges
  are withdrawn. So a conflict's `event_id` is always a canonical edge.
  - Why: this matches the v0.4.0 flow. Ingest checks a candidate event as canonical, then writes
    it as quarantined when a quarantine-severity conflict fires, so the next run no longer
    reports it. It also keeps `lorevault check --strict` (v1.0.0) from failing forever on
    entries that are already queued.
  - Exception: LV-CHK-002's "missing" means *no hyperedge row of any status*, and the cycle walk
    follows `supersedes` across every row whatever its status (§5.4).
- **D2. World-time comparisons** happen only between edges with the same `world_calendar` value,
  where `NULL` equals `NULL`. An edge without `world_time` takes no part in LV-CHK-001 or
  LV-CHK-003.
- **D3. Owner and item (LV-CHK-003).** An ownership claim is a canonical edge that has a
  `world_start`, at least one incidence with role exactly `owner`, and at least one incident
  entity whose `entities` row has `type` exactly `item`. Each pair of (item, owner) with
  `owner != item` is one claim over that edge's interval.
- **D4. Interval semantics (LV-CHK-003).** An interval is closed, `[world_start, world_end]`. An
  absent `world_end` means the instant `[start, start]`. Two intervals overlap when
  `s1 <= e2 and s2 <= e1`.
  - So a transfer recorded as two point events never collides. A held interval has to end
    before the next owner's begins (A owns `[100, 199]`, B owns `[200, ...]`); `docs/checks.md`
    says so.
  - An edge with `world_end < world_start` is skipped by 003. Meaning checks for world time are
    out of scope (§3).
- **D5. Which conflict owns a collision (LV-CHK-003).** For a colliding pair of edges, the
  conflict's `event_id` is the **newer** edge: the higher `session_recorded`, then the higher id.
  That is the edge ingest would quarantine.
  - Two distinct owners of one item inside one edge is a collision on that edge.
  - One conflict is reported per (item, newer edge, older edge), with `entity_id` = the item.
- **D6. Exemptions (LV-CHK-003)** come from the *item's* `entities` row: the tag `non_unique` in
  `tags_json`, or `status` `destroyed` or `consumed`. Events have no `tags` field, so the
  handoff's `tags: ["non_unique"]` can only mean the item entity. Acceptance 2 is tested that
  way.
- **D7. Dangling references (LV-CHK-004)** cover incidences, which is the handoff's case, **and**
  the `about` entries of the edge's observations, which v0.2.0 added (deviation V2). One conflict
  is reported per (edge, referenced id), whichever field the reference came from.
  - A missing id is `quarantine`.
  - A `merged` entity is resolved by following `merged_into` until it reaches a non-merged
    entity. When that works, the conflict is `info` and its summary names the final id.
  - When the chain breaks (`merged_into` is null, names a missing id, or loops), the conflict is
    `quarantine` (deviation V3).
  - An id with the provisional prefix (D10) is left to LV-CHK-006 and never reported by 004.
- **D8. Leaked names (LV-CHK-005, first half).** For a canonical edge E and an observation O on
  it whose `observer` is exactly `party` or `public`:
  - The *withheld* entities are the entities incident on E, plus the `about` entries of E's `dm`
    observations, minus O's own `about`.
  - If O's `projection` contains the `name` or any alias of a withheld entity, that is a `warn`
    conflict, with `entity_id` = that entity. The match is case-folded with word boundaries, and
    the pattern is built with `re.escape`.
- **D9. Uncited first mentions (LV-CHK-005, second half).** "Cites" means O's `about` (TJ's
  v0.2.0 Q2 = A). For each entity Z in O's `about`:
  - It is a `warn` conflict when the same observer has **no earlier** canonical observation
    (`known_from_session` strictly lower) whose `about` lists Z...
  - ...unless E has an incidence `(Z, role "introduced")`.
  - Observer ids match exactly, so `pc:wren_ashgrove` is not `party` (v0.2.0 R46).
- **D10. Provisional ids (LV-CHK-006).** A provisional entity id is any id whose prefix is
  exactly `provisional` (`provisional:<rest>`). It fits the existing id grammar (ADR-0005), so
  the schema does not change. v0.4.0's alias resolver emits this form.
  - A canonical edge whose incidences or observation `about` entries contain one is a
    `quarantine` conflict per distinct id, with `entity_id` = that id.
  - Separately, `provenance.confidence < 0.85` is one conflict with `entity_id = None`.
  - A missing confidence is not low confidence: an author-written event has none.
  - Entity provenance carries no confidence and is not checked.
- **D11. Read path.** The function runs plain `SELECT`s, with no window or JSON functions, on a
  fresh cursor whose `row_factory` is `None`. It decodes `bytes` text as UTF-8 and leaves the
  caller's connection unchanged, as in v0.2.0 US8 (ADR-0008). It does not need a SQLite version
  guard, because it uses no SQL newer than SQLite 3.8. Rules are evaluated in Python over the
  rows it loads.
- **D12. Output order.** Conflicts are sorted by `(rule_id, event_id, entity_id or "", summary)`,
  and exact duplicates are removed. Summaries come from fixed per-rule templates (§5.4) that name
  the ids involved, so the same index always gives the same list.
- **D13. Queue scope.** `append_quarantine_queue` writes only conflicts with
  `severity == "quarantine"`. It is the *quarantine* queue, and rule 7 routes contradictions,
  not warnings. `info` and `warn` conflicts are returned by `run_all_checks` for v1.0.0's
  `check` to print, and are never queued.
- **D14. Queue idempotency.** Each entry carries an `id`: the first 16 hex characters of the
  SHA-256 of `rule_id`, `severity`, `event_id`, `entity_id` and `summary`, joined by `\x1f`.
  `entity_id` None is written as the empty string. An entry whose `id` is already in the file,
  whatever its `status`, is not appended again. Existing entries are never rewritten or
  reordered.

## 3. Scope

### In scope

- `src/lorevault/checks.py`: `Conflict`, `run_all_checks`, `append_quarantine_queue`, and
  private helpers, including a private queue reader that the idempotency check uses.
- `src/lorevault/__init__.py`: export `Conflict`, `run_all_checks` and
  `append_quarantine_queue`, and set `__version__ = "0.3.0"`.
- `tests/test_checks.py` (§5.6).
- `docs/checks.md`. Release docs: `README.md` feature and roadmap lines, `docs/ROADMAP.md`,
  `CHANGELOG.md` `## [0.3.0]`, and the change log and Step 6 note of
  `docs/Living_Master_Plan.md`. `pyproject.toml` and `tests/test_package.py` move to version
  `0.3.0`.
- The release gate (§5.8).

### Out of scope

- **TJ's 12-28 follow-ups.** Neither is v0.3.0 scope, because the handoff requires neither:
  - The fictional-calendar library evaluation. `world_time` stays as integers, compared within
    one calendar (D2).
  - Timed entity conditions. LV-CHK-001 reads the single lifecycle `status` only.
- **Changes to records.** Writing `status: quarantined` into a vault file or changing any record
  is ingest (v0.4.0).
- **Running checks during compilation.** `compile_vault` does not run checks; nothing in
  `compiler.py`, `schema.py` or `queries.py` changes.
- **Resolving queue entries.** Reading, resolving or closing queue entries; a public queue reader
  (v0.5.0 may promote the private one); export (v0.5.0).
- **The CLI** (`lorevault check`) and its exit codes (v1.0.0).
- **Rules the matrix does not list:**
  - `world_end < world_start`;
  - `destroyed` or `consumed` items in LV-CHK-001 (the handoff lists only `deceased` and
    `retired`);
  - conflicts in `observer`, `certainty` or `projection` beyond D8 and D9;
  - a location conflict (the Living Master Plan's objectives mention one, but the v0.3.0 matrix
    has none);
  - a `supersedes` chain that is valid but crosses statuses.
- **Alias resolution and fuzzy matching** (v0.4.0). LV-CHK-005 matches exact names and aliases
  only.
- **Configurable thresholds.** The 0.85 confidence cut-off and the role and kind lists are
  constants.
- **Performance.** A performance target, a new index or a schema change.
- **Model calls.** Any LLM call.

## 4. User Stories (Atomic)

| ID | User Story | Acceptance Criteria | Priority |
|---|---|---|---|
| US1 | As ingest, I want a dead or retired entity's later appearance caught so that a corpse doesn't walk into canon. | On a `tmp_path` vault, an NPC is `deceased`, with a canonical `state_change` at world 100. A canonical `event` at world 120 that has the NPC as `guest` gives exactly one conflict: `rule_id == "LV-CHK-001"`, `severity == "quarantine"`, `event_id` = the 120 edge, `entity_id` = the NPC. **No conflict** fires when any one of these is true: the incidence role is `flashback`, `corpse`, `memory`, `undead` or `mentioned`; the kind is `rumor`, `amendment` or `retraction`; the world start is ≤ 100; the calendar is different; or the edge is `quarantined`. The `flashback` case is handoff acceptance 2. | P0 |
| US2 | As a DM, I want broken supersession caught so that the timeline can't contradict itself. | Each of these fires LV-CHK-002 `quarantine` with `entity_id None`: (a) `supersedes` names no hyperedge; (b) `A → B → A`, reported once, on the smaller canonical id in the cycle; (c) the superseding edge's `session_recorded` is lower than the superseded edge's. A self-reference `A → A` is a cycle. An equal session does not fire. A valid chain gives no conflict. | P0 |
| US3 | As ingest, I want a unique item's double ownership caught. | Two canonical edges give one item two different `owner`s over overlapping intervals on one calendar: exactly one LV-CHK-003 `quarantine` conflict, on the newer edge (D5), with `entity_id` = the item. No conflict fires when the item has the tag `non_unique` (handoff acceptance 2), the item's status is `destroyed` or `consumed`, the intervals touch only as `[100,199]` and `[200,…]`, or the owner is the same. | P0 |
| US4 | As a DM, I want dangling references caught and merged ones auto-noted. | A reference to a missing id, in an incidence or an `about` entry, gives LV-CHK-004 `quarantine`. A reference to a `merged` entity whose `merged_into` chain ends at a live entity gives LV-CHK-004 `info`, with the summary naming the final id. A broken chain gives `quarantine`. A `provisional:` id never gives a 004 conflict. | P0 |
| US5 | As a recap agent's operator, I want leaks in party or public text flagged. | A `party` projection on edge E that contains (case-insensitive, whole word) an alias of an entity incident on E but missing from the observation's `about` gives LV-CHK-005 `warn`. A `party` observation whose `about` lists an entity with no earlier party observation of it gives LV-CHK-005 `warn`, unless E has `(entity, introduced)`. A `faction:` observer never fires 005. | P1 |
| US6 | As ingest, I want low-confidence and provisional extractions held back. | `provenance.confidence: 0.84` gives LV-CHK-006 `quarantine` with `entity_id None`. `0.85` and an absent confidence do not fire. A `provisional:stranger` incidence gives LV-CHK-006 `quarantine` with `entity_id == "provisional:stranger"`. | P0 |
| US7 | As a DM, I want quarantine conflicts in one queue I can read and diff. | `append_quarantine_queue` creates the file and its parent directory if they are missing, and writes the §5.5 header and one fenced YAML entry per quarantine conflict. A second call with the same conflicts leaves the file byte-identical. `info` and `warn` are never written. Text outside the entry blocks is kept. An entry block that does not parse raises `ValueError` and leaves the file untouched. An empty list (or one with no quarantine conflicts) creates nothing. | P0 |
| US8 | As v1.0.0's e2e test, I want the sample vault to pass `check`. | `run_all_checks` on the compiled sample vault returns exactly the list pinned in §5.6 (T9). Every entry has severity `warn` and none is `quarantine`. | P0 |
| US9 | As a caller, I want deterministic, side-effect-free checks. | Two runs give equal lists in the D12 order. After a run, `conn.total_changes`, `row_factory`, `text_factory` and `in_transaction` are unchanged. Results are identical with `row_factory` set to `sqlite3.Row` or to a dict factory, and with `text_factory = bytes`. | P1 |
| US10 | As a maintainer, I want the release documented and proven before it is pushed. | `docs/checks.md` states D1-D14 and §5.9. §5.8 passes on the release commit. `pytest tests/test_checks.py` exits 0 (handoff acceptance 3). | P0 |

## 5. Technical Specifications

### 5.1 Architecture & trade-offs

**Imports.** `checks.py` imports `sqlite3`, `dataclasses`, `typing`, `datetime` (the handoff's
boundary), plus `hashlib`, `json`, `os`, `pathlib`, `re`, `secrets` (all stdlib) and `yaml`. It
does not import `compiler`, `schema` or `queries`. It mirrors two constants and documents each
copy:

- `ENTITY_STATUSES`, used for the exemption names;
- the id grammar's prefix split (the part before the first `:`).

**Data flow.** The function loads everything first and evaluates second:

1. It loads five row sets with plain `SELECT ... ORDER BY` on one fresh cursor: `entities`,
   `hyperedges`, `incidences`, `observations`, and `observation_about`.
2. It builds in-memory maps, then runs six pure functions, `_chk_001`…`_chk_006`, each taking
   the maps and returning conflicts.
3. `run_all_checks` concatenates the results, sorts them and removes duplicates (D12).

**Trade-off.** Evaluating in Python instead of SQL keeps each rule a readable, separately tested
function. It removes any SQLite-version dependency, and it lets cycle detection and merge-chain
walks be plain loops. The cost is memory proportional to the index, which is fine for a
campaign-sized vault (thousands of events). §3 rules out a performance target.

**Index requirements.**
- An index compiled before v0.2.0 (one with no `observation_about` table) raises
  `sqlite3.OperationalError`.
- Nothing else checks the schema: a connection to something that is not an index fails at the
  first query, unwrapped, as in v0.2.0.

**`Conflict`.** It is exactly the handoff's frozen dataclass, field order unchanged.
`__post_init__` raises `ValueError` in three cases:
- `rule_id` does not match `LV-CHK-00[1-6]`;
- `severity` is not one of the three literals;
- `event_id` or `summary` is empty.

### 5.2 Blast radius

The radius was measured with `python3 .agents/scripts/hyper_ledger.py impact`:
- `--files src/lorevault/__init__.py` → `["lorevault"]`.
- `--nodes vault_compiler` → `["vault_compiler", "vault_queries"]`. This is the node
  `checks.py` reads from, but nothing in it changes.
- `--nodes release_docs` → `["release_docs"]`.

`python3 .agents/scripts/hyper_codegraph.py search` returned `stale_index` (backend
`codebase-memory-mcp`, 0 results), so the radius rests on the ledger's `files:` globs and direct
reads.

**New node:** `vault_checks` (Atomic). It owns `src/lorevault/checks.py`, `tests/test_checks.py`
and `docs/checks.md`, and it `depends_on: [vault_compiler]`. `vault_schema`,
`vault_compiler` and `vault_queries` are **not modified**. `lorevault` (`__init__.py`),
`package_scaffold` (version) and `release_docs` change only in their version and export lines.

### 5.3 Execution checklist (suggested slices; resolve owns the cut)

1. **01-conflict-core.** The `Conflict` dataclass and its validation; the read path (D11);
   `run_all_checks` with the sorting and duplicate removal; the structural rules LV-CHK-002,
   LV-CHK-004 and LV-CHK-006 (D7 and D10); tests T1, T2, T4, T6 and T10.
2. **02-world-time-rules.** LV-CHK-001 (Q1) and LV-CHK-003 (D2-D6); tests T1-T3, including both
   exemption tests.
3. **03-epistemic-guard.** LV-CHK-005 (D8 and D9); test T5; the pinned sample-vault list (T9).
4. **04-quarantine-queue.** `append_quarantine_queue` (§5.5, D13 and D14); tests T7 and T8.
5. **05-docs.** `docs/checks.md`; the `__init__` exports; version 0.3.0; the README, ROADMAP,
   CHANGELOG and Living Master Plan entries.
6. **06-release-gate** (§5.8). It runs after v0.2.0's gate has passed.

### 5.4 Rule contract

"Canonical" means the edge's `status` is `canonical` (D1). "Incident" means the edge has an
`incidences` row for the entity, whatever its role.

| Rule | Severity | Fires when | Exempt / silent | `event_id` / `entity_id` | Summary template |
|---|---|---|---|---|---|
| LV-CHK-001 | quarantine | Entity X has status `deceased` or `retired`, and its reference point is set (Q1-A: the max `world_start` of canonical `state_change` edges incident on X, per calendar). A canonical edge E is incident on X with `world_start` greater than the reference point on E's calendar. | E's kind is `rumor`, `amendment` or `retraction`; **every** role X holds on E is in {`flashback`, `corpse`, `memory`, `undead`, `mentioned`}; X has no `state_change` edge on that calendar | E / X | `"{X} is {status} (since world {ref} on {calendar}) but appears in {E} at world {start}"` |
| LV-CHK-002 | quarantine | (a) E's `supersedes` names no hyperedge row; (b) E is on a `supersedes` cycle (the walk crosses every status); (c) `E.session_recorded < S.session_recorded` | Equal sessions do not fire; (b) is reported once per cycle, on its smallest canonical id | E / None | `"{E} supersedes missing {S}"` · `"supersedes cycle: {ids in walk order from E}"` · `"{E} (session {a}) supersedes later-recorded {S} (session {b})"` |
| LV-CHK-003 | quarantine | Two ownership claims (D3) on one item with distinct owners and overlapping intervals (D4), on one calendar | The item has tag `non_unique`, or status `destroyed`/`consumed` (D6) | the newer edge (D5) / item | `"{item} owned by {o1} in {e1} [{s1},{e1end}] and {o2} in {e2} [{s2},{e2end}]"` |
| LV-CHK-004 | quarantine or info | An incidence or `about` id has no `entities` row → quarantine. It names a `merged` entity: the chain resolves → info; it breaks → quarantine | `provisional:` ids | E / the referenced id | `"{E} references missing entity {X}"` · `"{E} references merged {X}; resolves to {Y}"` · `"{E} references merged {X}; merged_into chain breaks at {Z}"` |
| LV-CHK-005 | warn | D8 (a withheld entity's name or alias appears in the projection), or D9 (an `about` entity with no earlier same-observer citation and no `introduced` role) | Observers other than exactly `party` or `public` | E / the entity | `"{observer} observation at session {k} on {E} names withheld {X} as '{term}'"` · `"{observer} observation at session {k} on {E} cites {X} before any earlier {observer} observation"` |
| LV-CHK-006 | quarantine | `provenance.confidence < 0.85`; an incidence or `about` id with prefix `provisional` | An absent confidence; non-canonical edges | E / None, or the provisional id | `"{E} confidence {c} is below 0.85"` · `"{E} references provisional entity {X}"` |

**Formatting.** World-time bounds render as integers. A missing `world_end` renders as the start,
and a `NULL` calendar renders as `-`. Summaries are single-line: any newline that came from the
data is replaced with a space.

**LV-CHK-001 role exemption.** X may hold several roles on one edge. The appearance counts unless
*every* role X holds is exempt: `guest` together with `memory` still fires.

### 5.5 Queue file contract (`quarantine/queue.md`)

The caller passes the path; the function does not resolve the vault. The file is Markdown, so
that a DM can read it and annotate it:

````markdown
# LoreVault quarantine queue

Entries are appended by `lorevault.checks.append_quarantine_queue`. Each entry is one fenced
`yaml` block; text outside the blocks is ignored by tools and kept as written.

```yaml
id: 3f9c0a1b2c3d4e5f
rule_id: LV-CHK-003
severity: quarantine
event_id: evt:second_claim
entity_id: item:silver_chalice
summary: "item:silver_chalice owned by ... "
detected_at: "2027-01-05T18:22:04Z"
status: open
```
````

- **Keys.** Each entry has exactly these eight keys, in this order. `entity_id` is `null` when
  absent. `detected_at` is UTC to the second; it is the only field that varies between runs, and
  it is not part of `id` (D14). `status` is written as `open`; v0.3.0 never writes any other
  value and never changes an existing entry.
- **Fences.** Every string value is emitted double-quoted on a single line. So no line inside an
  entry can start with three backticks, and a summary cannot close its fence. A test covers this
  with a summary containing three backticks and a newline.
- **Order.** New entries are appended in the D12 order, after any existing content. A
  single-newline separator is kept between blocks.
- **Reading.** The reader opens a block at a line that is exactly three backticks followed by
  `yaml`, and closes it at the next line that is exactly three backticks. It parses each block
  with `yaml.safe_load`. A block that fails to parse, is not a mapping or has no string `id`
  raises `ValueError` naming the block's line number. The file is then left untouched.
- **Writing.** The new content is written to a temporary file in the same directory and swapped
  in with `os.replace`, as the compiler does. The file is UTF-8 with LF line endings. The header
  is written only when the file is created.
- **Inputs.**
  - `queue_path` may be a `str` or a `PathLike`.
  - `conflicts` must be a `list` of `Conflict`; anything else raises `TypeError`.
  - An existing directory at `queue_path` raises `IsADirectoryError`.

v0.5.0's exporter reads this format, so `docs/checks.md` states it as a contract under the
add-only rule: a later version may add a key, never rename or remove one.

### 5.6 Tests (`tests/test_checks.py`)

Every case except T9 is built in `tmp_path` from team-invented records, compiled with
`compile_vault`. The sample vault is not edited (v0.2.0 D6). Each "fires" test asserts the
**entire** returned list, not just membership, so any other rule that fires on the same data
fails the test. Fixtures avoid `party` observations unless they are testing 005.

- **T1.** LV-CHK-001 positive, plus every exemption in US1. The `flashback` case is handoff
  acceptance 2.
- **T2.** LV-CHK-002 (a), (b) with a two-cycle and a self-cycle, and (c); an equal session and a
  valid chain do not fire.
- **T3.** LV-CHK-003 positive (two edges, and two owners in one edge). The tag `non_unique`
  (handoff acceptance 2), `destroyed`, `consumed`, touching intervals, the same owner and a
  different calendar do not fire.
- **T4.** LV-CHK-004: missing (incidence, and `about`), merged with a resolving chain, and merged
  with a broken chain (null, missing, loop). A `provisional:` id is not reported by 004.
- **T5.** LV-CHK-005: a name match, an alias match, whole-word only (`"Vancekin"` does not
  match `Vance`), a case-folded match, an uncited first mention, the `introduced` exemption, and
  a faction observer not firing.
- **T6.** LV-CHK-006: 0.84 fires, 0.85 does not, absent does not, the integer `0` fires, and a
  `provisional:` incidence and `about` entry fire.
- **T7.** Queue format: the header on creation, the key order, double-quoted strings, an
  adversarial summary (a fence and a newline) that round-trips through the reader, and text
  outside the blocks kept.
- **T8.** Queue behaviour:
  - a second call leaves the file byte-identical;
  - `info` and `warn` conflicts are not written;
  - an empty list creates no file;
  - a corrupt block raises `ValueError` and leaves the file unchanged;
  - the parent directory is created when missing;
  - the `TypeError` and `IsADirectoryError` input cases.
- **T9.** The pinned sample vault list. Under Q1-A it is these four `LV-CHK-005` `warn`
  conflicts, from D9 (uncited first mentions):
  - `evt:harvest_feast`, `location:castle_marrow`, session 9;
  - `evt:harvest_feast`, `npc:duke_aldric`, session 9;
  - `evt:duke_poisoned`, `faction:rival_faction`, session 12;
  - `evt:duke_poisoned`, `npc:lord_vance`, session 14.

  There is no 001 conflict for the duke (no `state_change`), no 004 conflict (every id resolves),
  no 006 conflict (no provenance), and `evt:chalice_rumor` is quarantined, so it is skipped. The
  test asserts the exact list. If the build finds a different list, that is a finding for the
  lead, not a reason to edit the test to match.
- **T10.** `Conflict` validation, determinism (two runs are equal), connection invariants and
  factory independence (US9), a pre-v0.2.0 index raising `OperationalError`, and a check that
  `checks.py` imports nothing outside §5.1's list (by AST walk).

Every test run goes through the host's heavy-job queue (lease), as the project rules require.
Exit code 75 means the queue was busy: retry, and never read it as a verdict.

### 5.7 Contracts and dependencies

- **Runtime:** stdlib plus `pyyaml>=6.0`, unchanged. **Development:** `pytest>=8.0`, unchanged.
  No new dependency, so there is no new licence check. The slice proof records "dependency set
  unchanged" with the `hyper_scans.py licences` output.
- **Public API added:** `Conflict`, `run_all_checks(conn)`,
  `append_quarantine_queue(queue_path, conflicts)`. The two signatures match the handoff exactly.
- **Consumed later:** v0.4.0 relies on the `provisional:` prefix (D10) and the
  "zero quarantine-severity conflicts" gate. v0.5.0 relies on the queue format (§5.5). v1.0.0
  maps "any quarantine conflict" to exit code 2.

### 5.8 Release gate (slice 06; all on the release commit, before any push)

0. v0.2.0's release gate has passed, and `v0.2.0` is tagged on an ancestor of the release
   commit.
1. `pytest` (the whole suite) exits 0 through the heavy-job queue.
2. `pip install -e ".[dev]"` exits 0 in a fresh venv.
3. `python3 .agents/scripts/hyper_scans.py licences` exits 0, and the dependency set equals
   v0.2.0's.
4. `python3 .agents/scripts/hyper_scans.py secrets` and `home-paths` exit 0 over
   `<base>..HEAD`. A run-time scan of the added lines finds neither the host's hostname nor its
   username; the one allowed `github.com/<handle>/` form is removed before that scan (v010 R26).
5. `python3 .agents/scripts/hyper_data.py validate` exits 0.
6. `python3 .agents/scripts/hyper_readme.py check --release v0.3.0` exits 0.
7. `git grep -n -i zhentarim -- src tests README.md CHANGELOG.md docs/checks.md docs/queries.md
   docs/schema.md docs/ROADMAP.md` finds nothing (R25, STORY-0004).

### 5.9 Deviations from the handoff

| # | Handoff text | This project | Source |
|---|---|---|---|
| V1 | Files: `checks.py` and `test_checks.py` | Also `docs/checks.md`, the `__init__` exports and the release docs | §3 |
| V2 | LV-CHK-004: "Incidence references" | Also the observations' `about` entries | D7; v0.2.0 Q2 = A |
| V3 | LV-CHK-004: merged with `merged_into` set → info | A broken `merged_into` chain → quarantine | D7 |
| V4 | LV-CHK-003: the `non_unique` tag | It is read from the item *entity's* tags; events have no tags | D6 |
| V5 | LV-CHK-005: "dm-only aliases/secrets"; "cites" | The withheld-entity name and alias match (D8); citation is `about` (D9) | D8, D9 |
| V6 | Boundary: `sqlite3`, `dataclasses`, `typing`, `datetime` | Also `hashlib`, `json`, `os`, `pathlib`, `re` and `secrets` (stdlib) and `yaml` (queue) | §5.1 |
| V7 | (silent) "later" in LV-CHK-001 | The reference point is the latest `state_change` | Q1 (A) |
| V8 | (only under Q1 = B) | `info` for an entity with no lifecycle event | Q1 (B) |

## 6. Negative Constraints

- **DO NOT** modify any record, status or database row in `run_all_checks`. It is read-only.
- **DO NOT** rewrite, reorder or delete an existing queue entry or any text outside the entry
  blocks.
- **DO NOT** write `info` or `warn` conflicts to the queue.
- **DO NOT** change `schema.py`, `compiler.py`, `queries.py`, `docs/schema.md`, `docs/queries.md`
  or the sample vault.
- **DO NOT** add a dependency, or use SQL newer than SQLite 3.25. In fact the checks need none
  newer than 3.8.
- **DO NOT** put a variable into SQL text. The checks have no caller-controlled SQL at all.
- **DO NOT** treat a missing `provenance.confidence` as low.
- **DO NOT** match observers by prefix or hierarchy. `party` and `public` are exact strings.
- **DO NOT** name the handoff's published-setting faction in any tracked product file (R25).
- **DO NOT** edit `docs/handoff/`, read Metis or Tablehand, or put a home path or hostname in a
  tracked file.
- **DO NOT** tag or push v0.3.0 before v0.2.0's release gate passes and is tagged.

## 7. Risks & Mitigation

| Risk | Mitigation |
|---|---|
| Q1-A makes LV-CHK-001 silent on vaults that record deaths as plain `event`s, including the sample vault | `docs/checks.md` makes it the first rule note. Q1-B is the escalation path, and the lead decides whether to ask TJ. |
| LV-CHK-005's D9 warns on every first mention, which is noisy on real campaigns | It is `warn`, never queued, and never affects `--strict`. The `introduced` role is the documented silencer. Noise is measured on the sample vault (4 warnings) and reported in the slice proof. |
| D8 name matching gives false positives on short names, or misses names inside non-word characters | `warn` only. Matching is whole-word and case-folded, with `re.escape`, and T5 pins the edge cases. |
| Two concurrent writers to the queue lose an append | Local, single-user tool. The atomic replace prevents a torn file; a lost append reappears on the next check run (idempotent). Documented, and no lock. |
| A queue entry's summary contains DM secrets | The queue is DM-only by design (v0.5.0 exports it to `dm/` only). `docs/checks.md` says so, and the queue path must never sit in a party-exported directory. |
| v0.2.0's gate fails after v0.3.0 is built on it | v0.3.0 touches no v0.2.0 module (§5.2). Any v0.2.0 fix merges forward, and gate item 0 blocks the release until then. |
| A summary template change re-queues old conflicts under new ids | Templates are a contract in `docs/checks.md`. A change is a CHANGELOG note, and old entries stay as written. |

## 8. Success Metrics

- Handoff acceptance 1-3 are met: each rule fires alone with an exact `rule_id` and `severity`
  (T1-T6), the `flashback` and `non_unique` exemptions suppress 001 and 003 (T1 and T3), and
  `pytest tests/test_checks.py` exits 0.
- The sample vault gives the exact T9 list, with zero quarantine-severity conflicts (this keeps
  v1.0.0's e2e at exit code 0).
- A second `append_quarantine_queue` with the same input is byte-identical (T8).
- Every item of §5.8 passes on the release commit.

## Slices

(Generated by `/hyper-resolve`.)

## Status

Draft. Next stage: `/hyper-redteam` in a fresh context (spec.red-team).

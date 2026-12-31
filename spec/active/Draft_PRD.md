---
intent: 'Add lorevault.ingest (deterministic alias resolution and the optimistic-commit vs quarantine gate that writes candidate events into the vault), lorevault.git_ops (one scoped local commit per ingested session and a history-preserving revert), and the lore-keeper agent skill that drives them, released as v0.4.0.'
hacf_schema: 1
hacf_type: SuperPRD
hacf_status: draft
lore_refs: [ADR-0004, ADR-0005, ADR-0008, ADR-0009, ADR-0013, ADR-0014, STORY-0004]
---

# SuperPRD: LoreVault v0.4.0 (Alias Resolution, Git Ops & Lore Keeper Skill)

## Intent

Add `lorevault.ingest` (deterministic alias resolution and the optimistic-commit vs quarantine gate
that writes candidate events into the vault), `lorevault.git_ops` (one scoped local commit per
ingested session and a history-preserving revert), and the `lore-keeper` agent skill that drives
them, released as v0.4.0.

> **Draft (architect, 2026-12-31).** Lead row `qitem-20261231212611-c01c68d392210f34`. Written
> without an interview, under TJ's standing rule of 12-31 ("Everything should be building"). Every
> choice the handoff does not fix is a **Recommended default**, numbered D1-D22 in §2. The two
> real forks are **Q1** and **Q2**, each with options A and B and a recommendation. The draft
> assumes A for both. Nobody has asked TJ; that is the lead's call.

**Inputs (read-only):** `docs/handoff/v0.4.0.md`, `docs/handoff/LoreVault_Master_Handoff.md`
(rules 1-7), `docs/handoff/v0.5.0.md` and `v1.0.0.md` (consumers), `docs/Living_Master_Plan.md`,
`missions/v030/SPEC.md` (§5.5 queue contract, §5.7 delta gate R52, D10 provisional ids),
`missions/v020` and `missions/v010`, `docs/schema.md`. The decisions log is kept off the repo.
Project rules: `CLAUDE.md` ("LoreVault: project rules").

**Base.** Branch `feature/v0.4.0` is cut from `feature/v0.3.0` at `2b2741f`. v0.2.0 is built
through slice 05 and v0.3.0 through slice 04, every slice audited PASS-PENDING-TESTS. **Owed before
this release:** v0.2.0 slice 06, v0.3.0 slice 05 (`docs/checks.md`, exports, version 0.3.0) and
v0.3.0 slice 06. This mission plans on the code as built. It consumes `checks.Conflict`,
`run_all_checks` and `append_quarantine_queue` exactly as `missions/v030/SPEC.md` fixes them, and
the delta gate as R52 words it.

## 1. Introduction & Goals

**Problem.** v0.1.0 to v0.3.0 give LoreVault a vault, an index, safe reads and deterministic
conflict detection, but nothing writes canon. Today a DM hand-edits YAML after every session. The
handoff's whole product promise (Master Handoff summary, rule 7, Living Master Plan "UX
Constraint") is that a Lore Keeper agent turns a session into canon **without a manual approval
gate**, and that this is safe because:
- an entity mention never silently becomes the wrong entity (alias resolution);
- anything low-confidence, unresolved or contradictory lands as `status: quarantined` plus a
  `quarantine/queue.md` entry, not as canon (the gate);
- every session's writes are one Git commit that a DM can revert without rewriting history
  (git ops).

**Solution overview.** v0.4.0 delivers:

1. `src/lorevault/ingest.py`:
   - `resolve_entity(conn, mention) -> Resolution`: the handoff's three-step resolver (§5.2);
   - `ingest_session(vault_dir, session_num, candidates) -> IngestResult`: resolves every mention,
     runs the gate per candidate (§5.3), writes one event file per candidate with
     `status: canonical` or `status: quarantined`, and appends the quarantine conflicts to
     `<vault>/quarantine/queue.md` through v0.3.0's writer;
   - `load_candidates(path) -> list[dict]`: the strict YAML reader for a candidate file.
   It never runs `git` and never edits an entity file.
2. `src/lorevault/git_ops.py`: the handoff's `commit_session` and `rollback_session`, plus
   `dirty_paths` (the skill's preflight) and `GitError` (§5.5). Local `git` only, argv lists, no
   remote operation of any kind.
3. `skills/lore-keeper/SKILL.md`: the agent procedure from session log to commit (§5.6).
4. `tests/test_ingest.py`: the resolver, the gate, the writer, both git functions on throwaway
   repos under `tmp_path`, and structural checks on the skill (§5.7).
5. `docs/ingest.md` (the ingest and git contract, as `docs/queries.md` and `docs/checks.md` are for
   theirs), the release docs and the release gate (§5.9).

**Audience.**
- The `lore-keeper` skill, run by an agent after each table session (first caller).
- A trusted Python caller using the SDK (Tablehand, later; it calls LoreVault, never the reverse).
- v1.0.0's CLI: `lorevault rollback --vault <dir> --commit <sha>` wraps `rollback_session`; the
  roadmap's `ingest` subcommand will wrap `ingest_session` + `commit_session`.
- v0.5.0's exporter reads the queue this release appends to (format unchanged).

**Guiding principle: the library decides, the agent extracts.** Everything after extraction is
deterministic: the same vault, session number and candidate list always give the same files, the
same statuses and the same queue entries (apart from `detected_at`). The only judgement in the
loop is the agent's extraction and its confidence score, and the gate is built so that judgement
can only ever reach canon at `>= 0.85` with every mention resolved and no new quarantine conflict.

## 2. Confidence Mandate

**Score: 8/10.** The handoff fixes the resolver's three steps and thresholds, the gate's three
conditions, both git signatures, the commit message and the revert command. It does not define the
ingest entry point, the candidate format, file naming, the commit's scope or what a "retirement"
is. D1-D22 settle each in one place. Two points are product forks (Q1, Q2).

### Open questions (real forks, for the lead; TJ not asked)

- **Q1. Retirements: quarantine always, or gate like everything else?** The inputs disagree.
  Master Handoff rule 7 (a hard constraint) routes "contradictions, ambiguous merges,
  **retirements**, and low-confidence extractions" to quarantine. The Living Master Plan's UX
  constraint says the skill "handles routine updates, consistency checks, and **retirements**
  autonomously". The v0.4.0 handoff's gate lists only confidence, aliases and conflicts.
  - **A (Recommended).** A candidate that retires existing canon (`kind: retraction`, or a
    non-null `supersedes`) is always written `quarantined`, with one queue entry under a new
    ingest rule id `LV-ING-001` (severity `quarantine`). The entity's own lifecycle (`deceased`,
    `retired`) is never changed by ingest in any case (D8), so it stays the DM's edit.
    Cost: `checks.Conflict` must admit `LV-ING-001` (an additive change to v0.3.0's
    validation; `run_all_checks` never emits it).
  - **B.** The handoff's three conditions only. A retraction or amendment with confidence
    `>= 0.85` that introduces no quarantine conflict goes straight to canon; the Git revert is the
    safety net. No change to `checks.py`.
  - *Why A:* rule 7 is listed under "Hard Engineering … Constraints" and is the more specific
    statement about retirements. Retiring canon is the change a DM is least likely to notice in a
    diff, because the old event file is untouched. "Autonomously" still holds for everything
    else, and the queue is asynchronous: nothing blocks.
- **Q2. A unique fuzzy match at ratio `>= 0.90`: link it, or hold it?** Handoff step 3 quarantines
  "ambiguous or fuzzy match (`ratio < 0.90` or multiple candidates)". Read literally, a single
  candidate at `>= 0.90` resolves.
  - **A (Recommended).** Literal: exactly one entity at `>= 0.90` links, and counts as clean. The
    resolution is reported with `method: "fuzzy"` and its ratio in `IngestResult` and in the
    skill's report to the DM.
  - **B.** Any non-exact match is held: the mention gets a provisional id (so LV-CHK-006
    quarantines the event), and the report names the best candidate.
  - *Why A:* it is the handoff's text, and it is what makes typo-level drift
    autonomous ("Duke Aldrik of Marrow", ratio 0.952). *Risk:* two genuinely different short names ("Lord Vane" vs "Lord Vance", ratio
    0.947) link silently. Mitigations: the report lists every fuzzy link, and the session commit
    is revertable. B removes the risk at the cost of a queue entry for every typo.

### Decided (Recommended defaults; red team, challenge these)

- **D1. Entry point.** `ingest_session(vault_dir, session_num, candidates)` ingests one table
  session's candidate events. It is the only writer. One call is one session and later one commit.
  `ingest_session` does not call `git`; the skill (and v1.0.0's CLI) calls `commit_session` after
  it. Reason: ingest stays a pure filesystem function that tests without Git, and a DM can ingest
  into a vault they commit by hand.
- **D2. Candidate format.** A candidate is a mapping in the event-record shape of
  `docs/schema.md`, with these differences:
  - `status` must be absent: ingest decides it. Present → the batch is rejected (D6).
  - `session_recorded` may be absent and is then set to `session_num`. Present and different →
    rejected.
  - `provenance.confidence` is **required** (an extraction always scores itself). Absent →
    rejected. DM-authored YAML does not go through ingest; it is edited and committed directly.
  - `incidences[].entity` and every `observations[].about[]` entry are **mentions**: any
    non-empty string (an id, a name, an alias, or free text). Each is resolved (§5.2) and replaced
    by the resolved id before the record is validated.
  - `observer` is **not** resolved: observer ids match exactly (v0.2.0 R46), so it is copied
    verbatim.
  - `supersedes` is an event id, copied verbatim and never resolved. A dangling one is LV-CHK-002's
    job (it fires in the delta).
  - `id` is required and must match the id grammar (ADR-0005). It must not exist in the vault or
    earlier in the batch, and its prefix must not be `provisional` (v0.3.0 R65).
  - After resolution, the record (with the chosen `status`) must pass `schema.parse_event`.
  - Order matters: candidates are gated in list order (D5).
- **D3. Candidate file.** `load_candidates(path)` reads a UTF-8 YAML file whose top level is a
  list of mappings, through `schema.StrictLoader` (duplicate keys and YAML 1.1 integer forms are
  errors, ADR-0009). It returns plain dicts; validation is `ingest_session`'s. The skill writes the
  file outside `entities/` and `events/`; ingest does not care where.
- **D4. The gate is the delta gate (v0.3.0 R52, ADR-0013).** For candidate `C`:
  - *before* = the vault plus the batch's earlier candidates as decided;
  - *after* = *before* plus `C` written `status: canonical`;
  - `delta = set(run_all_checks(after)) - set(run_all_checks(before))`.
  - `C` is **canonical** iff all of: `confidence >= 0.85`; every mention of `C` resolved without a
    provisional id; `delta` has no `severity == "quarantine"` conflict; and (Q1 = A) `C` retires
    nothing. Otherwise **quarantined**.
  - The first two conditions are also caught by LV-CHK-006 in `delta`; ingest checks them
    explicitly anyway so that the decision does not hinge on a rule's exemptions.
- **D5. Batch semantics.** Candidates are decided one by one in list order, each against *before*
  as defined in D4, so a later candidate sees earlier canonical ones (and is not blocked by
  earlier quarantined ones, which are not live, v0.3.0 D1). All decisions are made in a private
  staging copy of `entities/` and `events/` in a temporary directory, compiled with
  `compile_vault` into temporary databases. **The vault is not touched until every candidate is
  decided.** The vault's own `lorevault.db` is never read or written.
- **D6. All-or-nothing validation.** Every check that can reject the batch (types, D2's rules,
  `parse_event`, id collisions, the vault failing to compile) runs before the first write. A
  rejection raises (`TypeError`, `ValueError` or `SchemaError`) and leaves the vault byte-for-byte
  unchanged. A failure during the write phase (disk, permissions) raises and may leave the event
  files already written; nothing is committed, so `git status` shows them (documented).
- **D7. What is written, in order.**
  1. One new event file per candidate, `events/<name>.yaml` (D9), created exclusively (`O_EXCL`):
     an existing file is never overwritten.
  2. Then, once, through v0.3.0's writer (ADR-0014), `append_quarantine_queue(<vault>/quarantine/queue.md, conflicts)` with the union
     of the quarantined candidates' quarantine conflicts in D12 order. Under v0.3.0's contract the
     writer is idempotent and writes nothing when the list is empty.
  - Canonical candidates' `warn` and `info` delta conflicts are returned, never queued (v0.3.0
    D13).
- **D8. Ingest never edits an entity.** No entity file is created, changed or retired. An unknown
  entity becomes a provisional id (§5.2) and so quarantines its event (LV-CHK-006); the DM creates
  the entity and re-ingests or edits the event. A death is recorded as a `kind: state_change`
  event with `world_time` (the v0.3.0 R57 writer guidance), and the entity's `status` stays the
  DM's edit.
- **D9. Event file name.** From the id `prefix:rest`: `rest` with every `:` replaced by `-`; if
  it starts with `.` or `-`, prefix `_`; then `.yaml`. So `evt:duke_poisoned` →
  `duke_poisoned.yaml`, matching the sample vault. The name never starts with `.` (the compiler
  would skip it) and always ends exactly in `.yaml` (ADR-0004). Two ids that map to one name (or
  differ only in case, on macOS) are a collision: the batch is rejected in D6, before any write.
- **D10. Emitted YAML.** `yaml.safe_dump(record, sort_keys=False, allow_unicode=True,
  default_flow_style=False, width=<no folding>)`, keys in `docs/schema.md` order, `status`
  always written. Ingest re-reads every emitted text through `schema.load_record` and
  `parse_event` and asserts it equals the intended record before writing. Integers stay plain
  decimal (ADR-0009); any string YAML would read as another type is quoted by the dumper and the
  round-trip proves it.
- **D11. Mention normalisation.** `norm(s) = " ".join(unicodedata.normalize("NFKC", s).casefold().split())`.
  Used for name, alias and fuzzy comparison. Ids are compared verbatim first (step 0), then by
  `norm`.
- **D12. Merged entities.** A mention that resolves to a `merged` entity follows `merged_into`
  to the end of the chain (as v0.3.0 D7a), and links to the final id. A broken chain (null,
  missing or a loop) is unresolved: provisional id.
- **D13. Provisional ids (consumes v0.3.0 D10).** `provisional:<slug>_<h>`, where `h` is the first
  8 hex characters of `sha256(norm(mention).encode("utf-8"))` and `slug` is `norm(mention)`
  NFKD-folded to ASCII, with every run of characters outside `[a-z0-9]` replaced by `_`, stripped
  of `_` and cut to 40 characters. An empty slug gives `provisional:<h>`. Deterministic, within
  the id grammar, and the same mention gives the same id across a batch. A mention that already
  has the `provisional:` prefix is kept as written.
- **D14. Ambiguity at every step.** If a step finds more than one entity, the mention is
  ambiguous: it gets a provisional id and the step's entity ids are reported as `candidates`.
  Resolution does not fall through to the next step.
- **D15. Commit scope.** `commit_session` commits exactly two paths under the vault, when they
  exist: `events/` and `quarantine/queue.md`. It uses `git add -A -- <paths>` and then
  `git commit --only -m <msg> -- <paths>`, so the DM's other staged or unstaged work outside those
  paths is never swept in. The vault may be any directory inside a work tree. Lock files
  (`quarantine/queue.md.lock`, `quarantine/ingest.lock`) are never committed. *Not covered:* a DM's
  own uncommitted edits **inside** `events/`; the skill's preflight (`dirty_paths`) stops on them.
- **D16. Nothing to commit.** If the staged diff for the two paths is empty, `commit_session`
  raises `GitError` and makes no commit. An empty session is not a commit (the skill skips it).
- **D17. Rollback guards.** `rollback_session` reverts only a commit that is: a full or
  abbreviated hex sha (4-64 characters) that resolves to one commit; an ancestor of `HEAD`; not a
  merge; and whose subject starts with `lore-keeper: ingest session `. The index must match `HEAD`
  before the revert. On any `git revert` failure it runs `git revert --abort` if a revert is in
  progress, then raises `GitError`, leaving the work tree as it was. History is never rewritten:
  no `reset`, `rebase`, `commit --amend`, `push --force` or `update-ref`.
- **D18. Git environment.** `git` is found with `shutil.which`; missing → `GitError`. Every call is
  `subprocess.run([git, "--literal-pathspecs", "-C", <toplevel>, ...], stdin=DEVNULL,
  capture_output=True, check=False)` with the caller's environment plus `GIT_TERMINAL_PROMPT=0`
  and `LC_ALL=C`. Never `shell=True`. The user's identity, hooks and signing config are honoured:
  no `-c user.*`, no `--no-verify`, no `--no-gpg-sign`. A hook that rejects the commit is a
  `GitError`.
- **D19. No remote, ever.** `git_ops` runs only `rev-parse`, `status`, `add`, `diff`, `commit`,
  `revert`, `merge-base`, `cat-file` and `log`. No `push`, `fetch`, `pull`, `clone`, `remote`,
  `ls-remote` or `submodule`. The handoff demands no remote operation, so there is no fork here.
- **D20. SHA length.** `commit_session` returns `git rev-parse --verify HEAD`: 40 hex characters
  in a SHA-1 repository (the handoff's acceptance 2), 64 in a SHA-256 one (documented, untested).
- **D21. Concurrency.** `ingest_session` holds an exclusive `fcntl.flock` on
  `<vault>/quarantine/ingest.lock` (created if missing, never deleted) from the first read to the
  last write. It is a separate file from the queue writer's own `queue.md.lock`, because two
  `flock`s from one process on separate opens of one file deadlock. `docs/ingest.md` suggests a
  vault `.gitignore` line `quarantine/*.lock`; ingest does not write one.
- **D22. TJ's 12-28 follow-ups are not v0.4.0 scope.** The handoff does not require the
  fictional-calendar library or timed entity conditions. `world_time` stays integers on one
  calendar; status stays the single lifecycle field.

## 3. Scope

### In scope

- `src/lorevault/ingest.py`: `Resolution`, `IngestResult`, `resolve_entity`, `ingest_session`,
  `load_candidates`, private helpers (normalisation, provisional ids, staging, emission, lock).
- `src/lorevault/git_ops.py`: `GitError`, `commit_session`, `rollback_session`, `dirty_paths`.
- `src/lorevault/checks.py` (**Q1 = A only**): `Conflict` admits `LV-ING-001`. Nothing else in
  checks changes; `run_all_checks` never emits it.
- `skills/lore-keeper/SKILL.md`.
- `tests/test_ingest.py`; a small team-invented worked example under `tests/fixtures/ingest/`
  (a short prose session log and its hand-written candidate file), set against the sample vault.
- `src/lorevault/__init__.py`: export the new public names; `__version__ = "0.4.0"`.
- `docs/ingest.md`; the README feature and roadmap lines and `docs/ROADMAP.md`; `CHANGELOG.md`
  `## [0.4.0]`; the change log of `docs/Living_Master_Plan.md`; version `0.4.0` in `pyproject.toml`
  and `tests/test_package.py`.
- The release gate (§5.9).

### Out of scope

- Any model call, prompt or extraction code in the library. Extraction is the agent's.
- Creating, editing, merging or retiring entity records (D8).
- Changing an existing event file; closing or editing queue entries; a queue reader.
- The CLI (`ingest`, `rollback` subcommands are v1.0.0).
- Any remote Git operation, tag or branch management (D19).
- `compiler.py`, `schema.py`, `queries.py`: unchanged. No schema field, status value or table is
  added.
- TJ's 12-28 follow-ups (D22).
- Packaging the skill into the wheel; a Tablehand integration (v1.0.0 docs).
- Configurable thresholds (`0.85`, `0.90` are constants from the handoff).

## 4. User Stories (Atomic)

| ID | User Story | Acceptance Criteria | Priority |
|---|---|---|---|
| US1 | As the lore keeper, I want an exact mention linked to its entity | `resolve_entity` on the sample index: `"npc:duke_aldric"` → method `id`; `"duke aldric of marrow"` → `name`; `"the  PALE chamberlain"` → `alias` (Lord Vance); each returns that entity id and no candidates (handoff acceptance 1) | P0 |
| US2 | As a DM, I want an ambiguous mention held, never merged | Two entities sharing an alias: method `provisional`, both ids in `candidates`, and an event citing it is written `quarantined` with an LV-CHK-006 queue entry (handoff acceptance 1). Two entities both `>= 0.90` fuzzy: same. No entity `>= 0.90`: `provisional`, no candidates | P0 |
| US3 | As the lore keeper, I want a near-miss typo linked (Q2 = A) | A mention with one entity at ratio `>= 0.90` and no other: method `fuzzy`, that id, its ratio. At `0.8999…` it is provisional. Ratios use `difflib.SequenceMatcher(None, a, b, autojunk=False)` on `norm` forms, max over name and aliases | P0 |
| US4 | As a DM, I want a merged entity's mention to land on the survivor | A mention of a `merged` entity with a resolving chain links to the final id; a broken chain gives a provisional id | P1 |
| US5 | As the lore keeper, I want a clean, confident extraction committed as canon | On a `tmp_path` copy of the sample vault: a candidate at `0.85`, all mentions exact, no new quarantine conflict → `events/<name>.yaml` with `status: canonical`, mentions replaced by ids, `session_recorded` filled, and it compiles; no queue file is created | P0 |
| US6 | As a DM, I want low-confidence, unresolved and contradictory extractions quarantined | Each alone gives `status: quarantined` plus its queue entries: confidence `0.84` (LV-CHK-006); an unknown mention (LV-CHK-006 with the provisional id); a dead NPC's later appearance (LV-CHK-001). A pre-existing conflict in the vault does not quarantine an unrelated candidate (delta gate) | P0 |
| US7 | As a DM, I want retirements of canon held for me (Q1 = A) | A `kind: retraction` candidate and a candidate with `supersedes` set, each at `0.95` and otherwise clean, are `quarantined` with one `LV-ING-001` entry; under Q1 = B this story is dropped | P0 |
| US8 | As a DM, I want a bad batch to change nothing | Each rejection in D2/D6/D9 (status present, confidence absent, session mismatch, id collision with the vault or the batch, file-name collision, `provisional:` event id, a schema error after resolution, a vault that does not compile) raises and leaves every vault byte and mtime unchanged | P0 |
| US9 | As the lore keeper, I want later candidates to see earlier ones | Two candidates in one batch where the second collides with the first (LV-CHK-003 overlap): the first is canonical, the second quarantined. Reversing the list reverses the outcome | P1 |
| US10 | As a DM, I want one scoped commit per session | `commit_session` on a throwaway repo: one new commit whose parent is the old `HEAD`, message exactly `lore-keeper: ingest session 007 (2 canonical, 1 quarantined)`, touching only `events/` and `quarantine/queue.md`; a staged file elsewhere stays staged and uncommitted; returns a 40-hex sha equal to `HEAD` (handoff acceptance 2). Nothing to commit → `GitError`, no commit | P0 |
| US11 | As a DM, I want a session undone without rewriting history | `rollback_session` on that commit: a new revert commit on top, the original still in `git log`, the old `HEAD` an ancestor of the new one, and the vault's tracked files equal to the pre-ingest state (handoff acceptance 3). Refused, with no change: a non-lore-keeper commit, a merge, a non-ancestor, an unknown sha, a staged index. A conflicting revert is aborted and raises | P0 |
| US12 | As TJ, I want no Git call that can reach a remote | Every argv `git_ops` runs during the suite is recorded and its subcommand is in the D19 list. `git_ops.py` has no `shell=True`; `ingest.py` does not import `subprocess` | P0 |
| US13 | As an agent, I want a skill that tells me exactly what to do | `skills/lore-keeper/SKILL.md` exists, has `name: lore-keeper` and a `description` in YAML frontmatter, and every `lorevault` name it uses imports. It contains no `push` command and no `--no-verify` | P0 |
| US14 | As a maintainer, I want it deterministic | Ingesting the same batch into two copies of one vault gives byte-identical event files and queue files (clock monkeypatched) | P0 |
| US15 | As a maintainer, I want the release documented and proven | `docs/ingest.md` states D1-D22, §5.2-§5.5 and the Q rulings; §5.9 passes; `pytest tests/test_ingest.py` exits 0 (handoff acceptance 4) | P0 |

## 5. Technical Specifications

### 5.1 Architecture

```
session log (prose, sessions/…)          ┌── agent (skills/lore-keeper/SKILL.md) ──┐
   └─ agent extracts → candidates.yaml ──┤                                         │
                                         │ 1. git_ops.dirty_paths(vault) == []     │
                                         │ 2. ingest.load_candidates(file)         │
                                         │ 3. ingest.ingest_session(vault, n, c)   │
                                         │ 4. git_ops.commit_session(vault, n, …)  │
                                         │ 5. report; rollback_session on request  │
                                         └─────────────────────────────────────────┘
ingest_session:  compile vault → staging copy → per candidate: resolve → build → compile after
                 → run_all_checks delta → decide → (all decided) write events/*.yaml → append queue
```

Imports allowed: `ingest.py`: stdlib (`dataclasses`, `difflib`, `fcntl`, `hashlib`, `os`,
`pathlib`, `shutil`, `sqlite3`, `tempfile`, `typing`, `unicodedata`) plus `yaml` and
`lorevault.compiler`, `lorevault.schema`, `lorevault.checks`. `git_ops.py`: stdlib (`os`, `re`,
`shutil`, `subprocess`, `pathlib`) only. An AST test pins both lists.

### 5.2 Alias resolution (`resolve_entity(conn, mention) -> Resolution`)

```python
@dataclass(frozen=True)
class Resolution:
    mention: str
    entity_id: str                       # a real id, or a provisional: id
    method: Literal["id", "name", "alias", "fuzzy", "provisional"]
    candidates: tuple[str, ...] = ()     # sorted; the ambiguous set, or the fuzzy winner
    ratio: float | None = None           # fuzzy only
```

Read from the compiled index's `entities` rows (plain `SELECT`s, the caller's connection left
unchanged, as ADR-0008). Steps stop at the first that matches anything:

0. `mention` equals an entity id exactly → `id`.
1. `norm(mention)` equals `norm` of an entity's id or name (handoff step 1, case-insensitive).
   One entity → `id` if it matched by id, else `name`. More → ambiguous (D14).
2. `norm(mention)` equals `norm` of any alias (handoff step 2). One entity → `alias`. More →
   ambiguous.
3. Fuzzy (handoff step 3): for each entity, the max ratio over its name and aliases. The entities
   at `>= 0.90`: exactly one → `fuzzy` (Q2 = A); none or several → `provisional` (D13), with the
   several as `candidates`.

Every result that names a `merged` entity is then followed through `merged_into` (D12). Raises
`TypeError` for a non-`str` mention and `ValueError` for an empty or whitespace-only one.

### 5.3 The gate (`ingest_session`)

```python
@dataclass(frozen=True)
class IngestResult:
    session_num: int
    canonical: tuple[str, ...]           # event ids, batch order
    quarantined: tuple[str, ...]         # event ids, batch order
    queued: tuple[Conflict, ...]         # passed to append_quarantine_queue, D12 order
    advisories: tuple[Conflict, ...]     # warn/info delta of canonical candidates
    resolutions: tuple[Resolution, ...]  # one per distinct mention, first-seen order
    written: tuple[Path, ...]            # event files created

def ingest_session(vault_dir: Path, session_num: int,
                   candidates: list[dict[str, Any]]) -> IngestResult: ...
```

- `session_num`: `int`, not `bool`, `>= 0`. `candidates`: a `list` of `dict`. Otherwise
  `TypeError`.
- An empty list returns an empty result and writes nothing.
- Per candidate, D4 decides. The queued conflicts of a quarantined candidate are its delta's
  quarantine conflicts, plus (Q1 = A) one
  `Conflict("LV-ING-001", "quarantine", <id>, "<id> retires canon (<kind>[, supersedes <S>]); held for DM review", None)`.
- `docs/ingest.md` states why a queued conflict's `event_id` can name another edge (v0.3.0 R52:
  rule 003 reports the newer edge, 002 the superseding one).

### 5.4 Files and locking

D7, D9, D10, D21. The queue path is always `<vault>/quarantine/queue.md`; the directory is created
by v0.3.0's writer when first needed. Staging and temporary databases live under one
`tempfile.TemporaryDirectory()` and are removed on every exit path.

### 5.5 Git operations (`git_ops.py`)

```python
class GitError(RuntimeError):
    argv: tuple[str, ...]; returncode: int | None; stderr: str

def commit_session(vault_dir: Path, session_num: int,
                   canonical_count: int, quarantined_count: int) -> str: ...
def rollback_session(vault_dir: Path, commit_sha: str) -> None: ...
def dirty_paths(vault_dir: Path) -> list[str]: ...
```

- **Message** (handoff, exact):
  `f"lore-keeper: ingest session {session_num:03d} ({canonical_count} canonical, {quarantined_count} quarantined)"`.
  All three are `int`, not `bool`, `>= 0`, or `TypeError`/`ValueError`.
- **Repository.** `git rev-parse --show-toplevel` from `vault_dir`; not in a work tree →
  `GitError`. Paths are passed relative to the top level.
- **commit_session:** D15, D16, D18, D20.
- **rollback_session:** D17; `git revert --no-edit <full sha>` (handoff acceptance 3). Returns
  `None`. The index is a disposable build output, so the caller recompiles afterwards
  (`docs/ingest.md` and the skill say so).
- **dirty_paths:** `git status --porcelain=v1 -z --untracked-files=all -- events quarantine/queue.md`
  relative to the vault, returned as vault-relative paths, sorted. The skill stops when it is not
  empty.

### 5.6 The skill (`skills/lore-keeper/SKILL.md`)

Agent Skills format: YAML frontmatter `name: lore-keeper` and a one-paragraph `description`
(trigger: "after a table session, or when a DM hands over a session log"). Sections:

1. **Purpose and limits.** Turns a session log into candidate events; the library decides canon.
   It never edits `entities/`, an existing event file or `quarantine/queue.md`; never sets
   `status`; never pushes or touches a remote; never passes `--no-verify`.
2. **Preflight.** The vault is in a Git work tree; `dirty_paths(vault)` is empty (else stop and
   tell the DM); the session number is known and not already ingested (`git log --grep`).
3. **Extraction.** Read `sessions/session-NNN.md` (or the log given). Write candidates per D2:
   one event per distinct happening; mentions as written in the log (never invent an id for an
   unknown character: write the name, and ingest will hold it); DM-only facts only in `dm`
   observations; party knowledge in `party` observations with `about`; deaths as
   `kind: state_change` with `world_time` (R57); retractions and amendments only when the log says
   canon changed.
4. **Confidence rubric.** `>= 0.95` stated plainly in the log; `0.85-0.94` clearly implied;
   `0.60-0.84` inferred or partly contradicted; `< 0.60` speculative. Score each event, honestly:
   anything under `0.85` is held for the DM, and that is the safe outcome, not a failure.
5. **Run.** A short `python3 -` snippet calling `load_candidates`, `ingest_session`,
   `commit_session` (skipped when both counts are 0).
6. **Report to the DM.** Commit sha; canonical and quarantined ids; each queued entry; every
   `fuzzy` and `provisional` resolution; advisories; how to undo (`rollback_session(vault, sha)`,
   later `lorevault rollback`), then recompile.

### 5.7 Tests (`tests/test_ingest.py`)

- Built in `tmp_path` from the team-invented sample vault (copied, never edited) and small
  synthetic vaults. Every test run goes through the host's heavy-job queue (lease); exit 75 means
  busy, retry, never a verdict.
- **Git isolation fixture.** Each git test: `git init` (default branch set) in `tmp_path`;
  monkeypatched `HOME`, `GIT_CONFIG_GLOBAL` (a temp file with a test identity and
  `commit.gpgsign=false`), `GIT_CONFIG_NOSYSTEM=1`; `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`
  and `GIT_OBJECT_DIRECTORY` removed from the environment (they would point at this repository
  when the suite runs inside a hook). A guard asserts the repo's top level is under `tmp_path`.
  Never this repository, never a remote, never a push. Skipped only when `git` is not installed;
  the release gate requires zero skips here.
- **T1** resolver steps 0-3, case and spacing, ambiguity at each step, the 0.90 boundary (an
  exact ratio pair is computed in the test, not hard-coded), merged chains (US1-US4).
- **T2** gate: canonical at `0.85`; each quarantine cause alone; delta gate ignores a
  pre-existing conflict; Q1 retirement cases; batch order (US5-US7, US9).
- **T3** rejections leave bytes and mtimes unchanged (US8).
- **T4** emission round-trip and determinism, including strings YAML would misread (`"no"`,
  `"2026-01-01"`, `"010"`, a leading `*`, a non-BMP character) (US14).
- **T5** `commit_session` and **T6** `rollback_session` (US10, US11), including a hook that
  rejects the commit (a `pre-commit` script in the temp repo) → `GitError`.
- **T7** no-remote argv recorder, AST import lists, no `shell=True` (US12).
- **T8** skill structure (US13). **T9** the worked example under `tests/fixtures/ingest/` against
  the sample vault: pinned statuses and queue entries.

### 5.8 Blast radius, contracts, dependencies

- **Measured:** `python3 .agents/scripts/hyper_ledger.py impact --nodes
  vault_checks,vault_compiler,vault_schema,release_docs` → `[release_docs, vault_checks,
  vault_compiler, vault_queries, vault_schema]`.
- **New nodes (resolve to register through `hyper_ledger.py`):** `vault_ingest`
  (`src/lorevault/ingest.py`, depends on `vault_compiler`, `vault_schema`, `vault_checks`),
  `vault_git_ops` (`src/lorevault/git_ops.py`, no internal deps), `lore_keeper_skill`
  (`skills/lore-keeper/SKILL.md`, depends on both).
- **Touched:** `package_scaffold` (`__init__.py`, `pyproject.toml` version), `release_docs`,
  `vault_checks` (Q1 = A only: one rule-id pattern).
- **Unchanged:** `vault_compiler`, `vault_schema`, `vault_queries`.
- **Runtime dependencies:** unchanged (stdlib + `pyyaml>=6.0`). The local `git` binary is a
  system tool called as a subprocess, not a Python dependency; `docs/ingest.md` and the README say
  Git is required for `git_ops`. No licence check is owed; the slice proof records "dependency set
  unchanged" with the `hyper_scans.py licences` output.
- **Public API added:** `resolve_entity`, `ingest_session`, `load_candidates`, `Resolution`,
  `IngestResult`, `commit_session`, `rollback_session`, `dirty_paths`, `GitError`. The two git
  signatures match the handoff exactly.
- **Consumed from v0.3.0:** `Conflict`, `run_all_checks`, `append_quarantine_queue`, the delta
  gate (R52), the provisional prefix (D10). **Consumed later:** v1.0.0 wraps `rollback_session`
  and `ingest_session`; v0.5.0 exports the queue.

### 5.9 Release gate (last slice; on the release commit, before any push)

0. v0.3.0's release gate has passed and `v0.3.0` is tagged on an ancestor of the release commit
   (which needs v0.2.0's first).
1. `pytest` (the whole suite) exits 0 through the heavy-job queue, with zero skips in
   `tests/test_ingest.py`.
2. `pip install -e ".[dev]"` exits 0 in a fresh venv.
3. `python3 .agents/scripts/hyper_scans.py licences` exits 0; the dependency set equals v0.3.0's.
4. Privacy scans: `hyper_scans.py secrets` and `home-paths` exit 0 over `<base>..HEAD`.
5. `hyper_readme.py check --release` exits 0.
6. The lead tags and pushes under TJ's standing go (12-27, Q4 "A"). No seat pushes otherwise.

### 5.10 Execution checklist (suggested slices for resolve)

1. `01-alias-resolver`: `Resolution`, `norm`, provisional ids, `resolve_entity` (T1).
2. `02-ingest-gate`: candidates, staging, delta gate, emission, writes, lock, `IngestResult`;
   `LV-ING-001` in `checks.Conflict` under Q1 = A (T2-T4).
3. `03-git-ops`: `git_ops.py` (T5-T7).
4. `04-lore-keeper-skill`: `SKILL.md` and the worked example (T8, T9).
5. `05-ingest-docs`: `docs/ingest.md`, exports, README, roadmap, CHANGELOG, Living Master Plan,
   version 0.4.0. Builds after v0.3.0 slice 05 has landed on this branch's base.
6. `06-release-gate`: §5.9.

## 6. Negative Constraints

- **DO NOT** run any remote Git operation, or any Git command outside the D19 list.
- **DO NOT** use `shell=True`, a string command, `--no-verify`, `--no-gpg-sign` or a `-c`
  identity override.
- **DO NOT** rewrite history: no `reset`, `rebase`, `--amend`, `update-ref` or force anything.
- **DO NOT** run a test Git command against this repository or any directory outside `tmp_path`.
- **DO NOT** overwrite or modify an existing event file, an entity file or an existing queue entry.
- **DO NOT** write to the vault before every candidate in the batch is decided.
- **DO NOT** silently merge an ambiguous mention; never pick "the best" of several candidates.
- **DO NOT** add a runtime dependency, a schema field, a status value or a table.
- **DO NOT** call a model or embed extraction logic in the library.
- **DO NOT** edit `docs/handoff/`; do not read Metis/HAKF or Tablehand; no home paths in tracked
  files; sample data stays team-invented (the faction is the Ashen Hand, STORY-0004).

## 7. Risks & Mitigation

| Risk | Mitigation |
|---|---|
| A fuzzy link merges two distinct characters (Q2 = A) | Every `fuzzy` resolution is reported with its ratio; the session commit reverts cleanly; Q2 = B is one constant away |
| Every new NPC quarantines its event (D8) | Intended by handoff step 3; the report lists provisional ids so the DM can add entities and re-ingest. A later version may let the skill propose entity files |
| A DM's uncommitted edits in `events/` swept into the session commit | `dirty_paths` preflight in the skill; D15 limits the commit to two paths |
| Quadratic cost: two compiles per candidate | Vaults are small (one record per file, hundreds of files); documented; no performance target this release (as v0.3.0 R70) |
| The host's global Git config (hooks, signing, `GIT_DIR` inside a hook) leaks into tests | §5.7 isolation fixture and the top-level guard |
| v0.3.0 slice 05 and v0.4.0 both edit `__init__.py`, the version and the CHANGELOG | Slice 05 here builds after v0.3.0 slice 05 has landed on the base; the lead orders the merges |
| Q1 = A widens a frozen v0.3.0 contract | Additive: one more accepted rule id, never emitted by `run_all_checks`; `docs/checks.md` and `docs/ingest.md` both name it |
| The agent inflates confidence to get canon | The gate still needs resolved mentions and a clean delta; the rubric is in the skill; every commit is revertable |

## 8. Success Metrics

- `pytest tests/test_ingest.py` exits 0 with zero skips (handoff acceptance 4); the whole suite exits
  0.
- Handoff acceptance 1-3 each map to a named test (US1/US2, US10, US11).
- Ingesting the worked example twice into fresh copies gives byte-identical vaults.
- The recorded-argv test shows zero remote subcommands across the suite.
- `docs/ingest.md` lets a reader write a candidate file and predict its status without reading the
  code.

## Slices

(Generated by `/hyper-resolve`.)

## Status

Draft. Open: Q1 and Q2 (the draft assumes A for both). Next stage: `/hyper-redteam` in a fresh context (spec.red-team).

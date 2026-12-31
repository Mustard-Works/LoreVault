---
id: OPR.99.0.4
mission: v040
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope mission create)"
created: "2026-12-31"
intent: "Add lorevault.ingest (deterministic alias resolution and the optimistic-commit vs quarantine gate that writes candidate events into the vault), lorevault.git_ops (one scoped local commit per ingested session and a history-preserving revert), and the lore-keeper agent skill that drives them, released as v0.4.0."
depends_on: []
hacf_schema: 1
hacf_type: SuperPRD
hacf_status: compiled
node_id: null
lore_refs: [ADR-0004, ADR-0005, ADR-0008, ADR-0009, ADR-0011, ADR-0013, ADR-0014, STORY-0004]
hacf_source: {draft: spec/active/Draft_PRD.md}
---

# SuperPRD: LoreVault v0.4.0 (Alias Resolution, Git Ops & Lore Keeper Skill)

## Intent

Add `lorevault.ingest` (deterministic alias resolution and the optimistic-commit vs quarantine gate that writes candidate events into the vault), `lorevault.git_ops` (one scoped local commit per ingested session and a history-preserving revert), and the `lore-keeper` agent skill that drives them, released as v0.4.0.

> **Compiled by resolve, 2026-12-31.** Lead row `qitem-20261231214231-745761bcb1b7ae19`, under TJ's
> standing rule of 12-31 ("Everything should be building"). TJ was not asked. Every ruling is a
> mission clause and PROPOSED lore, open to TJ at `/hyper-lore-approve` or in a replan.
>
> **Lead decisions:** **Q1 = A** (the red team upholds it) with RT-10 closed. **Q2 = B** (RT-01):
> no silent fuzzy link. The five highs (RT-01 to RT-05) take the red team's fixes. The mediums and
> lows take the red team's fixes as resolve rulings. The trade-off log is §5.12 (R71-R89).

Inputs (read-only): `docs/handoff/v0.4.0.md`, `docs/handoff/LoreVault_Master_Handoff.md` (rules
1-7), `docs/handoff/LoreVault_Living_Master_Plan.md` (line 13), and `docs/handoff/v0.5.0.md` and
`v1.0.0.md` (consumers only). Mediated from `spec/active/Draft_PRD.md` (`cb620a3`) and
`spec/active/RedTeam_Report.md` (`398a986`, 17 findings, all ruled). Project rules: `CLAUDE.md`
("LoreVault: project rules").

**Base.** Branch `feature/v0.4.0` is cut from `feature/v0.3.0` at `2b2741f`. v0.2.0 is built
through slice 05 and v0.3.0 through slice 04, each slice audited PASS-PENDING-TESTS. **Owed before
this release:** v0.2.0 slice 06, v0.3.0 slice 05 (`docs/checks.md`, exports, version 0.3.0) and
v0.3.0 slice 06. This mission plans on the code as built. It consumes `checks.Conflict`,
`run_all_checks` and `append_quarantine_queue` as `missions/v030/SPEC.md` fixes them, and the delta
gate as R52 words it. Slice 05 here builds only after v0.3.0 slice 05 has landed on its base. Slice
06 needs `v0.3.0` tagged on an ancestor (§5.10 item 0).

## 1. Introduction & Goals

**Problem.** v0.1.0 to v0.3.0 give LoreVault a vault, an index, safe reads and deterministic
conflict detection, but nothing writes canon. Today a DM hand-edits YAML after every session. The
handoff's promise (Master Handoff rule 7, Living Master Plan line 13) is that a Lore Keeper agent
turns a session into canon **without a manual approval gate**, safely, because:
- a mention never becomes the wrong entity: anything but an exact id, name or alias is held
  (Q2 = B);
- anything low-confidence, unresolved, contradictory, uncheckable or retiring lands as
  `status: quarantined` with a `quarantine/queue.md` entry naming it, not as canon;
- every session's writes are one Git commit that a DM can revert, newest first, without rewriting
  history.

**Solution overview.** v0.4.0 delivers:

1. `src/lorevault/ingest.py`:
   - `resolve_entity(conn, mention) -> Resolution`: the handoff's three-step resolver (§5.2),
     exact matches only;
   - `ingest_session(vault_dir, session_num, candidates) -> IngestResult`: resolves every mention,
     runs the gate per candidate (§5.3), writes one event file per candidate with
     `status: canonical` or `status: quarantined`, and appends the queue entries through v0.3.0's
     writer;
   - `load_candidates(path) -> list[dict]`: the strict YAML reader for a candidate file.
   It never runs `git` and never edits an entity file.
2. `src/lorevault/git_ops.py`: the handoff's `commit_session` and `rollback_session`, plus
   `dirty_paths` (the skill's preflight), `ingested_sessions` (re-ingest and newest-first
   rollback) and `GitError` (§5.5). Local `git` only, argv lists, no remote operation by `git_ops`.
3. `src/lorevault/checks.py`: `Conflict` admits the ingest namespace `LV-ING-00[1-9]` (R71).
   `run_all_checks` never emits it.
4. `skills/lore-keeper/SKILL.md`: the agent procedure from session log to commit (§5.6).
5. `tests/test_ingest.py`: the resolver, the gate, the writer, both git functions on throwaway
   repositories under `tmp_path` behind a full isolation fixture (§5.7), the skill's structure and a
   worked example.
6. `docs/ingest.md` (the ingest and git contract, as `docs/checks.md` is for checks), the release
   docs and the release gate (§5.10).

**Audience.**
- The `lore-keeper` skill, run by an agent after each table session (first caller).
- A trusted Python caller using the SDK (Tablehand, later; it calls LoreVault, never the reverse).
- v1.0.0's CLI: `lorevault rollback --vault <dir> --commit <sha>` wraps `rollback_session`; the
  roadmap's `ingest` subcommand wraps `ingest_session` + `commit_session`.
- v0.5.0's exporter reads the queue this release appends to (format unchanged, new `LV-ING-*`
  rule ids).

**Guiding principle: the library decides, the agent extracts.** Everything after extraction is
deterministic: the same vault, session number and candidate list give the same files, statuses and
queue entries (apart from `detected_at`), on one Python version (R84). The agent's judgement is its
extraction: the confidence score **and the fields it chooses** (`world_time`, roles, `kind`). The
gate compensates for both: a candidate reaches canon only with confidence `>= 0.85`, every mention
an exact match, no new quarantine conflict, nothing retired, and every citation of a gone entity
checkable against its death (§5.3, R72, R73).

## 2. Confidence Mandate

**Score: 9/10.** The handoff fixes the resolver's steps and thresholds, the gate's three
conditions, both git signatures, the commit message and the revert command. The draft's defaults
D1-D22, as amended in §5.12, settle every open phrase. The lead ruled the two product forks (Q1 = A,
Q2 = B) and the five highs. One ruling goes beyond the red team's text and is recorded for the
lead: R72 closes RT-10 by quarantining `state_change` candidates rather than queueing an entry for a
canonical one, because the queue is the list of held events (R79).

### Decided (draft D1-D22 as amended by resolve)

- **D1. Entry point.** `ingest_session(vault_dir, session_num, candidates)` ingests one table
  session's candidates. It is the only writer, and one call is one session and later one commit. It
  does not call `git`; the skill (and v1.0.0's CLI) calls `commit_session` after it.
- **D2. Candidate format.** A candidate is a mapping in the event-record shape of
  `docs/schema.md`, with these differences:
  - `status` must be absent: ingest decides it. Present → the batch is rejected (D6).
  - `session_recorded` may be absent and is then set to `session_num`. Present and different →
    rejected.
  - `provenance.confidence` is **required**. Absent → rejected.
  - `incidences[].entity` and every `observations[].about[]` entry are **mentions**: any non-empty
    string. Each is resolved (§5.2) and replaced by the resolved id before validation.
  - `observer` is copied verbatim (observer ids match exactly, v0.2.0 R46). `supersedes` is an
    event id, copied verbatim and never resolved.
  - `id` is required, matches the id grammar (ADR-0005), exists neither in the vault nor earlier
    in the batch, and its prefix is not `provisional` (v0.3.0 R65).
  - After resolution, the record (with the chosen `status`) must pass `schema.parse_event`. A
    mention that starts `provisional:` but fails the grammar is rejected there; it is never
    re-slugged.
  - Candidates are gated in list order (D5).
- **D3. Candidate file.** `load_candidates(path)` reads a UTF-8 YAML file whose top level is a list
  of mappings, through `schema.StrictLoader` (ADR-0009), and returns plain dicts. Validation is
  `ingest_session`'s. The skill keeps the file outside `entities/`, `events/` and `quarantine/`,
  beside the session log (R88).
- **D4. The gate (delta gate, R52, plus three ingest conditions).** For candidate `C`:
  - *before* = the vault plus the batch's earlier candidates as decided (D5);
  - *after* = *before* plus `C` written `status: canonical`;
  - `delta = set(run_all_checks(after)) - set(run_all_checks(before))`.
  - `C` is **canonical** iff all of:
    1. `confidence >= 0.85`;
    2. every mention of `C` resolved by step 0, 1 or 2 (§5.2), so no provisional id (Q2 = B);
    3. `delta` has no `severity == "quarantine"` conflict;
    4. `C` retires nothing (Q1 = A, R72): `kind` is not `retraction`, `amendment` or
       `state_change`, and `supersedes` is null;
    5. every citation of a gone entity in `C` is checkable (RT-02, R73).
  - Otherwise **quarantined**. Conditions 1 and 2 are also caught by LV-CHK-006 in `delta`; ingest
    checks them explicitly so that the decision does not hinge on a rule's exemptions.
- **D5. Batch semantics.** Candidates are decided one by one in list order, each against *before*,
  so a later candidate sees earlier canonical ones. Each decided candidate is staged as a file with
  its decided status, so an earlier **quarantined** candidate is present but not live: a later
  `supersedes` naming it does not dangle (LV-CHK-002), and it does not block (v0.3.0 D1). All
  decisions happen in a private staging copy of `entities/` and `events/` in one temporary
  directory, compiled with `compile_vault` into temporary databases. **The vault is not touched
  until every candidate is decided.** The vault's own `lorevault.db` is never read or written.
- **D6. All-or-nothing validation.** Every check that can reject the batch runs before the first
  write: types, D2's rules, `parse_event`, id collisions, file-name collisions with each other
  and with every file already in `events/` (case-folded, R77), and the vault failing to compile. A
  rejection raises (`TypeError`, `ValueError` or `SchemaError`) and leaves the vault unchanged,
  with one exemption: the lock (D21, R76).
- **D7. What is written, in order (R77).**
  1. One new event file per candidate, `events/<name>.yaml` (D9), created with `O_EXCL`: an
     existing file is never overwritten.
  2. Then once, through v0.3.0's writer (ADR-0014),
     `append_quarantine_queue(<vault>/quarantine/queue.md, queued)` with the union of the
     quarantined candidates' queued conflicts (§5.3) in v0.3.0 D12 order. The writer writes nothing
     when the list is empty.
  - Any failure in the write phase, the queue append included, unlinks every event file this call
    created (`O_EXCL` proves it created them) and re-raises. The vault is then as before, except for
    the lock.
  - Canonical candidates' `warn` and `info` delta conflicts, and every `LV-ING-004`, are returned
    as advisories, never queued (v0.3.0 D13).
- **D8. Ingest never edits an entity.** No entity file is created, changed or retired. An unknown
  or inexact mention becomes a provisional id and quarantines its event. A death is recorded as a
  `kind: state_change` event with `world_time` (v0.3.0 R57); it is held (D4.4), and the entity's
  `status` stays the DM's edit.
- **D9. Event file name.** From the id `prefix:rest`: `rest` with every `:` replaced by `-`; if it
  starts with `.` or `-`, prefix `_`; then `.yaml`. So `evt:duke_poisoned` → `duke_poisoned.yaml`.
  Two candidate names that collide, or one that collides case-folded with a file already in
  `events/`, reject the batch in D6.
- **D10. Emitted YAML.** `yaml.safe_dump(record, sort_keys=False, allow_unicode=True,
  default_flow_style=False, width=<no folding>)`, keys in `docs/schema.md` order, `status` always
  written. Ingest re-reads every emitted text through `schema.load_record` and `parse_event` and
  asserts it equals the intended record before writing.
- **D11. Mention normalisation.** `norm(s) = " ".join(unicodedata.normalize("NFKC", s).casefold().split())`.
- **D12. Merged entities.** A mention that resolves to a `merged` entity follows `merged_into` to
  the end of the chain (v0.3.0 D7a) and links to the final id. A broken chain (null, missing or a
  loop) is unresolved: provisional, reason `broken_merge`.
- **D13. Provisional ids (consumes v0.3.0 D10).** `provisional:<slug>_<h>`, where `h` is the first
  8 hex characters of `sha256(norm(mention).encode("utf-8"))` and `slug` is `norm(mention)`
  NFKD-folded to ASCII, every run outside `[a-z0-9]` replaced by `_`, stripped of `_` and cut to 40
  characters. An empty slug gives `provisional:<h>`. A mention that already has the `provisional:`
  prefix is kept as written.
- **D14. Ambiguity at every step.** If step 1 or 2 finds more than one entity, the mention is
  ambiguous: provisional, reason `ambiguous`, the step's entity ids as `candidates`. Resolution does
  not fall through to the next step.
- **D15. Commit scope (R74).** `commit_session` commits only new event files directly under
  `<vault>/events/` and a new or modified `<vault>/quarantine/queue.md`, after the preflight of
  §5.5 proves that is all there is. It stages those exact paths (`git add -- <paths>`) and runs
  `git commit --only -m <msg> -- <paths>`, so the DM's other staged or unstaged work is never swept
  in. Lock files are never committed.
- **D16. Nothing to commit.** No entry in the preflight → `GitError`, no commit. The skill skips
  `commit_session` when both counts are 0.
- **D17. Rollback guards (R75, R82).** `rollback_session` reverts only a commit that: is a 4-64
  hex sha resolving to one commit; is an ancestor of `HEAD`; has exactly one parent; has a subject
  starting `lore-keeper: ingest session `; touches only this vault's `events/*.yaml` and
  `quarantine/queue.md`; and is the **newest** entry of `ingested_sessions(vault_dir)`. The index
  must match `HEAD`. Otherwise `GitError`, naming the newer sessions when that is the reason. On any
  `git revert` failure it runs `git revert --abort` if a revert is in progress, then raises
  `GitError`. History is never rewritten.
- **D18. Git environment (R81).** `git` is found with `shutil.which`; missing → `GitError`. Every
  call goes through one private function, `_run`, as
  `subprocess.run([git, "-c", "protocol.allow=never", "--literal-pathspecs", "-C", <dir>, <sub>, ...],
  stdin=DEVNULL, capture_output=True, check=False, timeout=120, env=<env>)`. `<env>` is the
  caller's environment minus the repository-locating variables (`GIT_DIR`, `GIT_WORK_TREE`,
  `GIT_INDEX_FILE`, `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_COMMON_DIR`,
  `GIT_NAMESPACE`, `GIT_PREFIX`), plus `GIT_TERMINAL_PROMPT=0`, `GIT_NO_LAZY_FETCH=1` and
  `LC_ALL=C`. Never `shell=True`. The user's identity, hooks and signing config are honoured: no
  `-c user.*`, no `--no-verify`, no `--no-gpg-sign`. A hook that rejects the commit, and a timeout,
  are `GitError` (R86).
- **D19. No remote operation by `git_ops` (R81).** `git_ops` runs only `rev-parse`, `status`, `add`,
  `diff`, `commit`, `revert`, `merge-base`, `cat-file` and `log`, with transports disabled
  (`protocol.allow=never`) and lazy fetch off. The user's own hooks run as configured; what they do
  is theirs, and `docs/ingest.md` says so.
- **D20. SHA length.** `commit_session` returns `git rev-parse --verify HEAD`: 40 hex characters in
  a SHA-1 repository, 64 in a SHA-256 one (documented, untested).
- **D21. Concurrency (R76).** `ingest_session` holds an exclusive `fcntl.flock` on
  `<vault>/quarantine/ingest.lock` (created with its directory if missing, never deleted) from the
  first read to the last write. It is a separate file from the queue writer's `queue.md.lock`.
  `docs/ingest.md` suggests a vault `.gitignore` line `quarantine/*.lock`. The lock file and the
  `quarantine/` directory are the one exemption to "a rejected batch changes nothing".
- **D22. TJ's 12-28 follow-ups are not v0.4.0 scope.** No fictional-calendar library or timed
  entity conditions.
- **D23. Paths (R87).** The vault-relative path is computed from `os.path.realpath` of both the
  vault and `--show-toplevel`, so a symlinked `vault_dir` works. A vault at the top level uses the
  pathspecs `events` and `quarantine/queue.md`. An unborn `HEAD` is supported by `commit_session`,
  `dirty_paths` and `ingested_sessions` (empty); `rollback_session` on it raises `GitError`.

## 3. Scope

### In scope

- `src/lorevault/ingest.py`: `Resolution`, `IngestResult`, `resolve_entity`, `ingest_session`,
  `load_candidates`, private helpers (normalisation, provisional ids, reference points, staging,
  emission, lock).
- `src/lorevault/git_ops.py`: `GitError`, `commit_session`, `rollback_session`, `dirty_paths`,
  `ingested_sessions`.
- `src/lorevault/checks.py`: the rule-id pattern becomes `LV-CHK-00[1-6]|LV-ING-00[1-9]`, with the
  docstring and error text to match; `tests/test_checks.py`'s bad-id list keeps `LV-CHK-007` and
  adds `LV-ING-000` (R71). Nothing else in checks changes.
- `skills/lore-keeper/SKILL.md`.
- `tests/test_ingest.py`; a team-invented worked example under `tests/fixtures/ingest/` (a short
  prose session log and its hand-written candidate file) and its `SOURCES.yml` entry.
- `src/lorevault/__init__.py`: export the new public names; `__version__ = "0.4.0"`.
- `docs/ingest.md`; a `docs/checks.md` note on the `LV-ING-*` namespace; the README feature and
  roadmap lines and `docs/ROADMAP.md`; `CHANGELOG.md` `## [0.4.0]`; the change log of
  `docs/Living_Master_Plan.md`; version `0.4.0` in `pyproject.toml` and `tests/test_package.py`.
- The release gate (§5.10).

### Out of scope

- Any model call, prompt or extraction code in the library.
- Creating, editing, merging or retiring entity records (D8).
- Changing an existing event file; closing or editing queue entries; a queue reader.
- The CLI (`ingest`, `rollback` subcommands are v1.0.0).
- Any remote Git operation, tag or branch management (D19).
- `compiler.py`, `schema.py`, `queries.py`: unchanged. No schema field, status value or table.
- Fuzzy linking of any kind (Q2 = B). The resolver's ratio only produces suggestions.
- A library-level guard against ingesting one session twice: the skill's preflight does it through
  `ingested_sessions` (R85).
- A durable per-session report file (RT-17): the skill's report is the record; a later version may
  add one (R89).
- TJ's 12-28 follow-ups (D22). Packaging the skill into the wheel; a Tablehand integration.
- Configurable thresholds (`0.85`, `0.90` are the handoff's constants).

## 4. User Stories (Atomic)

- **US1** (P0) As the lore keeper, I want an exact mention linked to its entity. *Acceptance:* On
  the compiled sample vault, `resolve_entity` gives: `"npc:duke_aldric"` → method `id`;
  `"duke aldric of marrow"` → `name`; `"the  PALE chamberlain"` → `alias` (`npc:lord_vance`). Each
  returns that entity id, `reason None` and no candidates (handoff acceptance 1).
- **US2** (P0) As a DM, I want an ambiguous mention held, never merged. *Acceptance:* Two entities
  sharing an alias: method `provisional`, reason `ambiguous`, both ids in `candidates`; an event
  citing it is written `quarantined` with an LV-CHK-006 queue entry (handoff acceptance 1). Two
  entities sharing a name (step 1) behave the same and do not fall through to step 2.
- **US3** (P0) As a DM, I want a near miss held, never linked (Q2 = B). *Acceptance:* On the sample
  vault, `"Duke Alaric of Marrow"` (ratio 0.9524 against Duke Aldric, computed in the test) gives
  method `provisional`, reason `near_match`, `candidates == ("npc:duke_aldric",)` and that ratio; so
  does `"Duke Aldrik of Marrow"`. `"Duke Aldric"` gives reason `no_match` with `npc:duke_aldric`
  among its suggestions. An event citing any of them is `quarantined`. Ratios use
  `difflib.SequenceMatcher(None, a, b, autojunk=False)` on `norm` forms, max over name and aliases,
  never the id.
- **US4** (P1) As a DM, I want a merged entity's mention to land on the survivor. *Acceptance:* A
  mention of a `merged` entity with a resolving chain links to the final id, with the step's
  method; a broken chain (null, missing, loop) gives provisional, reason `broken_merge`.
- **US5** (P0) As the lore keeper, I want a clean, confident extraction committed as canon.
  *Acceptance:* On a `tmp_path` copy of the sample vault, a candidate at `0.85`, all mentions exact,
  citing only active entities, no new quarantine conflict → `events/<name>.yaml` with
  `status: canonical`, mentions replaced by ids, `session_recorded` filled; the vault compiles; no
  queue file is created.
- **US6** (P0) As a DM, I want low-confidence, unresolved, contradictory and uncheckable
  extractions quarantined. *Acceptance:* Each alone gives `status: quarantined` and at least one
  queue entry whose `event_id` is the candidate: confidence `0.84` (LV-CHK-006); an unknown mention
  (LV-CHK-006 with the provisional id); a deceased NPC's appearance after its death on the same
  calendar (LV-CHK-001). **RT-02:** a deceased NPC cited with a non-exempt role and no `world_time`,
  or with `world_time` on a calendar where it has no reference point, or with no reference point at
  all (the sample duke) → `LV-ING-002`. The same citation with role `mentioned`, or as
  `kind: rumor`, is not held by condition 5 and gives an `LV-ING-004` advisory. A pre-existing
  conflict in the vault does not quarantine an unrelated candidate (delta gate).
- **US7** (P0) As a DM, I want retirements of canon held for me (Q1 = A). *Acceptance:* Each at
  `0.95` and otherwise clean is `quarantined` with one `LV-ING-001` entry naming it: a
  `kind: retraction`, a `kind: amendment` without `supersedes`, an `event` with `supersedes`, and a
  `kind: state_change` (a death with `world_time`, RT-10). A retraction of an earlier candidate of
  the same batch is held too.
- **US8** (P0) As a DM, I want a bad batch to change nothing. *Acceptance:* Each rejection in
  D2/D6/D9 (status present, confidence absent, session mismatch, id collision with the vault or the
  batch, a name collision between candidates or with an existing file in `events/` case-folded, a
  `provisional:` event id, a schema error after resolution, a vault that does not compile) raises
  and leaves every vault byte and mtime unchanged, except `quarantine/ingest.lock` and the
  `quarantine/` directory (D21). A write failure injected after the second of three files unlinks
  both and re-raises; a queue-append failure does the same.
- **US9** (P1) As the lore keeper, I want later candidates to see earlier ones. *Acceptance:* Two
  candidates where the second collides with the first (LV-CHK-003 overlap): the first is canonical,
  the second quarantined; reversing the list reverses the outcome. A later candidate whose
  `supersedes` names an earlier quarantined one gets no LV-CHK-002 "missing" conflict.
- **US10** (P0) As a DM, I want one scoped commit per session. *Acceptance:* On a throwaway repo,
  `commit_session` gives one new commit whose parent is the old `HEAD`, message exactly
  `lore-keeper: ingest session 007 (2 canonical, 1 quarantined)`, touching only the three new event
  files and `quarantine/queue.md`; a staged file elsewhere stays staged and uncommitted; it returns a
  40-hex sha equal to `HEAD` (handoff acceptance 2). **Refused with `GitError` and nothing staged
  (RT-04):** a deleted, modified or staged tracked event file; an ignored entry; a file in a
  subdirectory of `events/` or not ending `.yaml`; a deleted `queue.md`; a new-file count different
  from `canonical_count + quarantined_count`; nothing to commit. Works with an unborn `HEAD`, a
  vault at the top level and a symlinked `vault_dir`.
- **US11** (P0) As a DM, I want a session undone without rewriting history. *Acceptance:*
  `rollback_session` on the newest session commit: a new revert commit on top, the original still in
  `git log`, the old `HEAD` an ancestor of the new one, and the vault's tracked files equal to the
  pre-ingest state (handoff acceptance 3). **Newest first (RT-03):** with sessions 7 and 8 ingested,
  rolling back 7 raises `GitError` naming session 8 and changes nothing; rolling back 8 then 7
  succeeds. **Refused, with no change:** a non-lore-keeper commit, a commit touching another path or
  another vault (RT-11), a merge, a root commit, a non-ancestor, an unknown or ambiguous sha, an
  index that differs from `HEAD`, an unborn `HEAD`. A conflicting revert is aborted and raises.
- **US12** (P0) As TJ, I want no Git call that can reach a remote or this repository. *Acceptance:*
  Every argv `git_ops` runs in the suite passes the recorder: subcommand in D19, `-C` under
  `tmp_path`, `-c protocol.allow=never` present. The AST test forbids any launch path but
  `subprocess.run` inside `git_ops._run`. With `GIT_DIR` set to another repository,
  `commit_session` still commits into the vault's repository. After each git test `git remote`
  prints nothing, and this repository's `HEAD` and status are unchanged across the session.
- **US13** (P0) As an agent, I want a skill that tells me exactly what to do. *Acceptance:*
  `skills/lore-keeper/SKILL.md` has YAML frontmatter `name: lore-keeper` and a `description`; every
  `lorevault` name it uses imports; it contains no `push` command, no `--no-verify` and no git
  command other than through `lorevault.git_ops`; it names the preflight, the rubric, the report
  sections of §5.6 and the newest-first rollback.
- **US14** (P0) As a maintainer, I want it deterministic. *Acceptance:* Ingesting the same batch
  into two copies of one vault gives byte-identical event and queue files (clock monkeypatched), on
  one Python version.
- **US15** (P0) As a maintainer, I want the autonomy rate visible before release (RT-12).
  *Acceptance:* T9's worked example uses realistic short forms ("Duke Aldric", "Wren") and pins
  every status, queue entry and resolution; the slice proof records canonical / total, and the
  canonical count after the DM adds the suggested aliases.
- **US16** (P0) As a maintainer, I want the release documented and proven. *Acceptance:*
  `docs/ingest.md` states D1-D23, §5.2-§5.5, the Q rulings and §5.11; §5.10 passes on the release
  commit; `pytest tests/test_ingest.py` exits 0 with zero skips (handoff acceptance 4).

## 5. Technical Specifications

### 5.1 Architecture

```
session log (prose, beside the vault)    ┌── agent (skills/lore-keeper/SKILL.md) ───────┐
   └─ agent extracts → candidates.yaml ──┤ 1. preflight: dirty_paths == [], session not │
                                         │    in ingested_sessions                       │
                                         │ 2. ingest.load_candidates(file)               │
                                         │ 3. ingest.ingest_session(vault, n, c)         │
                                         │ 4. git_ops.commit_session(vault, n, …)        │
                                         │ 5. report; rollback_session newest first      │
                                         └───────────────────────────────────────────────┘
ingest_session: lock → compile vault → validate all → staging copy → per candidate: resolve →
                build → compile after → run_all_checks delta → conditions 1-5 → decide → stage
                → (all decided) write events/*.yaml → append queue (undo created files on failure)
```

Imports allowed (an AST test pins both lists):
- `ingest.py`: stdlib (`dataclasses`, `difflib`, `fcntl`, `hashlib`, `os`, `pathlib`, `shutil`,
  `sqlite3`, `tempfile`, `typing`, `unicodedata`) plus `yaml` and `lorevault.compiler`,
  `lorevault.schema`, `lorevault.checks`. It reads `checks._GONE`, `_EXEMPT_ROLES` and
  `_EXEMPT_KINDS` directly, so the exemptions have one source.
- `git_ops.py`: stdlib (`os`, `re`, `shutil`, `subprocess`, `pathlib`) only; `subprocess` imported
  as a module.

### 5.2 Alias resolution (`resolve_entity(conn, mention) -> Resolution`)

```python
@dataclass(frozen=True)
class Resolution:
    mention: str
    entity_id: str                       # a real id, or a provisional: id
    method: Literal["id", "name", "alias", "provisional"]
    reason: Literal["ambiguous", "near_match", "no_match", "broken_merge"] | None = None
    candidates: tuple[str, ...] = ()     # ambiguous: the matched ids, sorted; otherwise suggestions
    ratio: float | None = None           # step 3 only: the best ratio
```

Reads the compiled index's `entities` rows with plain `SELECT`s, the caller's connection left
unchanged (ADR-0008). Steps stop at the first that matches anything:

0. `mention` equals an entity id exactly → `id`.
1. `norm(mention)` equals `norm` of an entity's id or name. One entity → `id` if it matched by id,
   else `name`. More → `provisional`, `ambiguous` (D14).
2. `norm(mention)` equals `norm` of any alias. One entity → `alias`. More → `ambiguous`.
3. **No link (Q2 = B, R74).** Every entity's ratio is the max over its name and aliases (never its
   id). The mention is `provisional`:
   - `near_match` when one or more entities reach `>= 0.90`: `candidates` = all of them, sorted by
     ratio descending then id;
   - otherwise `no_match`: `candidates` = up to 3 suggestions with ratio `>= 0.50`, in the same
     order (possibly empty).
   `ratio` = the best ratio (or `None` with no entities).

A result naming a `merged` entity is followed through `merged_into` (D12). A mention already
prefixed `provisional:` returns itself, method `provisional`, reason `no_match`, no candidates.
Raises `TypeError` for a non-`str` mention and `ValueError` for an empty or whitespace-only one.
`docs/ingest.md` states that `candidates` means the ambiguous set or the suggestions, by `reason`.

### 5.3 The gate (`ingest_session`)

```python
@dataclass(frozen=True)
class IngestResult:
    session_num: int
    canonical: tuple[str, ...]           # event ids, batch order
    quarantined: tuple[str, ...]         # event ids, batch order
    queued: tuple[Conflict, ...]         # passed to append_quarantine_queue, v0.3.0 D12 order
    advisories: tuple[Conflict, ...]     # warn/info delta of canonical candidates, and LV-ING-004
    resolutions: tuple[Resolution, ...]  # one per distinct mention, first-seen order
    written: tuple[Path, ...]            # event files created

def ingest_session(vault_dir: Path, session_num: int,
                   candidates: list[dict[str, Any]]) -> IngestResult: ...
```

- `session_num`: `int`, not `bool`, `>= 0`. `candidates`: a `list` of `dict`. Otherwise
  `TypeError`. An empty list returns an empty result and writes nothing (the lock aside).
- **Reference points (condition 5).** For a gone entity X (resolved status in `checks._GONE`), its
  reference point per calendar is the max `world_start` over live `state_change` edges of *before*
  with world time on which X holds a role outside `_EXEMPT_ROLES` (ADR-0011, mirrored in a private
  helper; T2 asserts it agrees with LV-CHK-001 on the T2 vaults).
- **Condition 5.** For each incidence of `C` on a gone X with a role outside `_EXEMPT_ROLES`, where
  `C.kind` is not in `_EXEMPT_KINDS`: `C` must have `world_time` on a calendar where X has a
  reference point. Otherwise `C` is held with
  `Conflict("LV-ING-002", "quarantine", C, "<C> cites <X> (<status>) without a world time it can be checked against", X)`.
  A citation of a gone X with an exempt role, or in an exempt kind, gives
  `Conflict("LV-ING-004", "info", C, "<C> cites <X> (<status>) as <role|kind>; not checked against its death", X)`
  as an advisory, whatever C's status.
- **Queued conflicts of a quarantined candidate** (the union is passed to the writer):
  - its delta's quarantine conflicts;
  - `LV-ING-001` when condition 4 fails: `"<C> retires canon or changes state (<kind>[, supersedes <S>]); held for DM review"`, `entity_id None`;
  - `LV-ING-002` per failing citation (condition 5);
  - **the invariant (RT-09, R79):** if none of those has `event_id == C`, one
    `Conflict("LV-ING-003", "quarantine", C, "<C> held: <reasons>", None)`, where `<reasons>` is
    `; `-joined, in this order, from: `confidence <c> below 0.85`, `provisional mention <id>` (each,
    sorted), `conflict on <edge ids>` (the delta's quarantine `event_id`s, sorted). So the queue
    names every held candidate.
- `docs/ingest.md` states why a delta conflict's `event_id` can name another edge (R52: 003 reports
  the newer edge, 002 the superseding one, 001 every appearance after a moved reference point).

### 5.4 Files and locking

D6, D7, D9, D10, D21. The queue path is always `<vault>/quarantine/queue.md`. Staging and
temporary databases live under one `tempfile.TemporaryDirectory()`, removed on every exit path.

### 5.5 Git operations (`git_ops.py`)

```python
class GitError(RuntimeError):
    argv: tuple[str, ...]; returncode: int | None; stderr: str

def commit_session(vault_dir: Path, session_num: int,
                   canonical_count: int, quarantined_count: int) -> str: ...
def rollback_session(vault_dir: Path, commit_sha: str) -> None: ...
def dirty_paths(vault_dir: Path) -> list[str]: ...
def ingested_sessions(vault_dir: Path) -> list[tuple[int, str]]: ...
```

- **Message** (handoff, exact):
  `f"lore-keeper: ingest session {session_num:03d} ({canonical_count} canonical, {quarantined_count} quarantined)"`.
  All three are `int`, not `bool`, `>= 0`, or `TypeError`/`ValueError`.
- **Repository.** `git rev-parse --show-toplevel` from `vault_dir`; not in a work tree →
  `GitError`. Paths relative to the top level (D23).
- **commit_session (D15, D16, R74).** Preflight:
  `git status --porcelain=v1 -z --untracked-files=all --ignored -- <events> <queue>`. Every entry
  must be `??` on a direct child `events/<name>.yaml`, or `??`/` M` on `quarantine/queue.md`. Any
  other entry (a deletion, a modification or staged change of a tracked event file, a rename, an
  ignored `!!` entry, a nested path, a non-`.yaml` name) → `GitError` naming it, nothing staged. The
  number of new event files must equal `canonical_count + quarantined_count`. No entries →
  `GitError`. Then `git add -- <listed paths>`, `git commit --only -m <msg> -- <listed paths>`,
  return `git rev-parse --verify HEAD` (D20).
- **ingested_sessions (R75, R85).** From `git log --format=%H%x00%s%x00%b%x1e -- <events> <queue>`
  (empty on an unborn `HEAD`), newest first: a commit whose subject is
  `lore-keeper: ingest session NNN (…)` is a session; a commit whose body has
  `This reverts commit <sha>.` marks `<sha>` reverted. Returns `[(session_num, full_sha), …]` for
  the un-reverted sessions, newest first. A revert of a revert is not recognised (documented: to
  re-apply a session, re-ingest it).
- **rollback_session (D17).** Order of guards: sha form; `rev-parse --verify --quiet <sha>^{commit}`;
  `merge-base --is-ancestor`; one parent (`cat-file -p`); subject; `diff --name-only <sha>^ <sha>`
  lists only this vault's `events/*.yaml` and `quarantine/queue.md`; it is `ingested_sessions()[0]`;
  `diff --cached --quiet HEAD`. Then `git revert --no-edit <full sha>` (handoff acceptance 3).
  Returns `None`. The caller recompiles, runs `run_all_checks` and reports any quarantine conflict
  (the skill and `docs/ingest.md` say so).
- **dirty_paths:** `git status --porcelain=v1 -z --untracked-files=all -- <events> <queue>`, as
  vault-relative paths, sorted. The skill stops when it is not empty.

### 5.6 The skill (`skills/lore-keeper/SKILL.md`)

Agent Skills format: YAML frontmatter `name: lore-keeper` and a one-paragraph `description`
(trigger: "after a table session, or when a DM hands over a session log"). Sections:

1. **Purpose and limits.** Turns a session log into candidate events; the library decides canon. It
   never edits `entities/`, an existing event file or `quarantine/queue.md`; never sets `status`;
   never runs `git` itself (only through `lorevault.git_ops`); never pushes or touches a remote;
   never passes `--no-verify`. It writes `world_time` on every event that cites a character, and
   never uses an exempt role (`mentioned`, `memory`, …) or `kind: rumor` to avoid a conflict
   (RT-02 backstop).
2. **Preflight.** The vault is in a Git work tree; `dirty_paths(vault)` is empty (else stop and tell
   the DM); the session number is known and not in `ingested_sessions(vault)` (R85).
3. **Extraction.** Read the session log. Write candidates per D2 to a file beside the log (D3), one
   event per distinct happening. Mentions exactly as written in the log: never invent an id and
   never replace a name with a guessed id; ingest holds what is not exact (Q2 = B). DM-only facts
   only in `dm` observations; party knowledge in `party` observations with `about`; deaths as
   `kind: state_change` with `world_time` (they are held for the DM, by design); retractions and
   amendments only when the log says canon changed.
4. **Confidence rubric.** `>= 0.95` stated plainly; `0.85-0.94` clearly implied; `0.60-0.84`
   inferred or partly contradicted; `< 0.60` speculative. Anything under `0.85` is held for the DM,
   and that is the safe outcome, not a failure.
5. **Run.** A short `python3 -` snippet calling `load_candidates`, `ingest_session`,
   `commit_session` (skipped when both counts are 0).
6. **Report to the DM.** Commit sha; canonical and quarantined ids; each queued entry; every
   provisional resolution with its reason and candidates, as "add `<mention>` to the aliases of
   `<id>`?" (R80); every advisory by event id (`LV-ING-004`, `warn`, `info`); each held
   `state_change` as "update the entity's status if it left play" (R72); how to undo:
   `rollback_session(vault, sha)` on the newest session only, then recompile and run
   `run_all_checks` (R75).

### 5.7 Tests (`tests/test_ingest.py`)

- Built in `tmp_path` from the team-invented sample vault (copied, never edited) and small
  synthetic vaults. Every test run goes through the host's heavy-job queue (lease); exit 75 means
  busy, retry, never a verdict.
- **Isolation (RT-05, R78), autouse for the whole file:**
  - delete **every** environment variable whose name starts with `GIT_`, then set
    `GIT_CONFIG_GLOBAL` (a temp file with a test identity, `commit.gpgsign=false`, an
    `init.defaultBranch`, and no `url.*`, `remote.*` or `core.hooksPath`) and
    `GIT_CONFIG_NOSYSTEM=1`;
  - set `GIT_CEILING_DIRECTORIES` to `tmp_path`'s parent, and `HOME` and `XDG_CONFIG_HOME` to temp
    directories;
  - **the recorder** replaces `subprocess.run` (`monkeypatch.setattr(subprocess, "run", …)`) and on
    every call asserts: argv[0] is the git binary, `-c protocol.allow=never` is present, the `-C`
    directory's realpath is under `tmp_path`'s realpath, and the subcommand is in D19; then it calls
    the real function;
  - after each git test, `git -C <repo> remote` prints nothing (run by the test with the real
    function).
- **Session guard:** a session-scoped fixture records this repository's `git rev-parse HEAD` and
  `git --no-optional-locks status --porcelain` before the first test and compares at the end. It is
  read-only.
- **AST (T7):** `git_ops.py` imports `subprocess` only as a module, has exactly one
  `subprocess.run` call and it is inside `_run`, and neither module uses `subprocess.Popen`,
  `call`, `check_call`, `check_output`, `getoutput`, `os.system`, `os.popen`, `os.exec*`,
  `os.spawn*`, `os.posix_spawn*`, `pty` or `shell=True`. `ingest.py` does not import `subprocess`.
- Skipped only when `git` is not installed; the release gate requires zero skips in this file.
- **T1** resolver steps 0-3, case and spacing, ambiguity at steps 1 and 2, near-match and no-match
  suggestions (the Duke Alaric pair, ratios computed in the test), merged chains (US1-US4).
- **T2** gate: canonical at `0.85`; each quarantine cause alone, conditions 1-5; the reference-point
  mirror agrees with LV-CHK-001; the LV-ING-003 invariant on RT-09's cases (a) and (b); delta gate
  ignores a pre-existing conflict; batch order (US5-US7, US9).
- **T3** rejections leave bytes and mtimes unchanged except the lock; injected write and queue
  failures unlink created files (US8).
- **T4** emission round-trip and determinism, including strings YAML would misread (`"no"`,
  `"2026-01-01"`, `"010"`, a leading `*`, a non-BMP character) (US14).
- **T5** `commit_session` and **T6** `rollback_session`, `ingested_sessions` and `dirty_paths`
  (US10, US11), including a `pre-commit` hook that rejects → `GitError`, a hook that sleeps past a
  monkeypatched short timeout → `GitError`, `GIT_DIR` pointing elsewhere (R81), unborn `HEAD`,
  top-level vault and symlinked `vault_dir`.
- **T7** recorder, AST and no-remote checks (US12).
- **T8** skill structure (US13). **T9** the worked example under `tests/fixtures/ingest/` against the
  sample vault: pinned statuses, queue entries and resolutions (US15).

### 5.8 Blast radius

- **Measured:** `python3 .agents/scripts/hyper_ledger.py impact --nodes
  vault_checks,vault_compiler,vault_schema,release_docs` → `[release_docs, vault_checks,
  vault_compiler, vault_queries, vault_schema]` (draft and red team both ran it).
  `hyper_codegraph.py search` returned `stale_index`, so the radius rests on the ledger and `grep`:
  the rule-id pattern is pinned only in `checks.py:32,69-70`, `tests/test_checks.py` (the bad-id
  list) and `missions/v030/SPEC.md` (§5.1, a finished mission: not edited).
- **New nodes (registered by execute through `hyper_ledger.py ensure-node`):** `vault_ingest`
  (Atomic, parent `lorevault`; `tests/test_ingest.py`, `tests/fixtures/ingest/**`; depends on
  `vault_compiler`, `vault_schema`, `vault_checks`), `vault_git_ops` (Atomic, parent `lorevault`; no
  internal deps), `lore_keeper_skill` (`skills/lore-keeper/SKILL.md`; depends on `vault_ingest`,
  `vault_git_ops`, `vault_checks`). `src/lorevault/**` stays owned by `lorevault`, as for
  `vault_checks`.
- **Touched:** `vault_checks` (one pattern, docstring, the bad-id list), `package_scaffold`
  (`pyproject.toml` version), `release_docs`, `vault_compiler` (`SOURCES.yml` gains one entry).
- **Unchanged:** `vault_schema`, `vault_queries`, the compiler's code and the sample vault.

### 5.9 Execution checklist

1. **01-alias-resolver.** `norm`, provisional ids, `Resolution`, `resolve_entity` (T1).
2. **02-ingest-gate.** Candidates, validation, staging, the delta gate and conditions 1-5,
   `LV-ING-001`..`004`, emission, writes with undo, lock, `IngestResult`; the `checks.Conflict`
   pattern (T2-T4).
3. **03-git-ops.** `git_ops.py` with the isolation fixture, recorder and session guard (T5-T7).
4. **04-lore-keeper-skill.** `SKILL.md`, the worked example and its `SOURCES.yml` entry (T8, T9).
5. **05-ingest-docs.** `docs/ingest.md`, the `docs/checks.md` namespace note, exports, README,
   roadmap, CHANGELOG, Living Master Plan, version 0.4.0. Builds after v0.3.0 slice 05 has landed on
   this branch's base.
6. **06-release-gate** (§5.10). Starts only after `v0.3.0` is tagged on an ancestor.

01 → 02 → 04; 03 is independent of 01-02 in code but runs after 02 (one builder, one file
`tests/test_ingest.py`); 04 depends on 02 and 03; 05 on 04; 06 on 05.

### 5.10 Release gate (slice 06; on the release commit, before any push)

0. v0.3.0's release gate has passed and `v0.3.0` is tagged on an ancestor of the release commit
   (which needs v0.2.0's first).
1. `pytest` (the whole suite) exits 0 through the heavy-job queue, with zero skips in
   `tests/test_ingest.py`, and the session guard passing (this repository's `HEAD` and status
   unchanged by the suite).
2. `pip install -e ".[dev]"` exits 0 in a fresh venv.
3. `python3 .agents/scripts/hyper_scans.py licences` exits 0; the dependency set equals v0.3.0's.
   The proof records `git --version` (R81: `GIT_NO_LAZY_FETCH` needs git >= 2.45; older ignores it).
4. Privacy scans: `hyper_scans.py secrets` and `home-paths` exit 0 over `<base>..HEAD`; a run-time
   scan of the added lines finds neither the host's hostname nor its username (v010 R26).
5. `python3 .agents/scripts/hyper_data.py validate` exits 0.
6. `python3 .agents/scripts/hyper_readme.py check --release v0.4.0` exits 0.
7. `git grep -n -i zhentarim -- src tests skills README.md CHANGELOG.md docs/ingest.md
   docs/checks.md docs/ROADMAP.md` finds nothing (STORY-0004).
8. The lead tags and pushes under TJ's standing go (12-27, Q4 "A"). No seat pushes otherwise.

### 5.11 Deviations from the handoff

| # | Handoff text | This project | Source |
|---|---|---|---|
| V1 | Files: `ingest.py`, `git_ops.py`, `SKILL.md`, `test_ingest.py` | Also `checks.py` (rule-id pattern), `docs/ingest.md`, a worked-example fixture, exports and release docs | §3 |
| V2 | Step 3: provisional when "ratio `< 0.90` or multiple candidates" | Every non-exact match is provisional; the ratio only ranks suggestions | Q2 = B, R74 |
| V3 | Gate: confidence, aliases, zero quarantine conflicts | "Zero conflicts" is the delta gate; two more conditions: nothing retired (Q1 = A), gone-entity citations checkable | R52, R71-R73 |
| V4 | (silent) retirements | Retraction, amendment, `supersedes`, and `state_change` candidates are held under `LV-ING-001` | Rule 7, LMP line 13, R71, R72 |
| V5 | `commit_session` "one scoped commit" | Scoped to new event files and the queue, after a preflight that refuses anything else | R74 |
| V6 | `rollback_session` reverts a commit | Only the newest un-reverted session of this vault, touching only its paths | R75, R82 |
| V7 | Uses `subprocess`, `difflib`, `pathlib`, `re` | Also `dataclasses`, `fcntl`, `hashlib`, `os`, `shutil`, `sqlite3`, `tempfile`, `typing`, `unicodedata` (stdlib), `yaml` | §5.1 |
| V8 | Public API: two git functions | Also `dirty_paths`, `ingested_sessions`, `GitError`, `resolve_entity`, `ingest_session`, `load_candidates`, `Resolution`, `IngestResult` | §5.2-§5.5 |

### 5.12 Trade-off log (resolve, 2026-12-31)

Rulings on the red-team report (`398a986`). The lead decided Q1, Q2 and RT-01 to RT-05 (row
`qitem-20261231214231-745761bcb1b7ae19`); the rest take the red team's recommended fix as resolve
rulings. TJ was not asked. Each is PROPOSED lore, open to TJ at `/hyper-lore-approve` or in a
replan. Numbering continues v030's log, which ended at R70.

| R | Finding | Decision |
|---|---|---|
| R71 | Q1, RT-10b | Lead: **Q1 = A upheld**, citing rule 7 and LMP line 13. Retirement = `kind` in {`retraction`, `amendment`} or `supersedes` non-null (an amendment without `supersedes` counts; a retraction of a same-batch candidate is held). `Conflict` accepts `re.fullmatch(r"LV-CHK-00[1-6]|LV-ING-00[1-9]")`; `test_checks.py` keeps `LV-CHK-007` in its bad list and adds `LV-ING-000`. `docs/checks.md` says `run_all_checks` never emits `LV-ING-*` and the v0.5.0 exporter will see the namespace. |
| R72 | RT-10 (Medium; lead: close it) | `kind: state_change` is a retiring candidate under Q1 = A: always quarantined with `LV-ING-001`. A death therefore never reaches canon while the entity stays `active`; the DM sets the status and accepts the event. Chosen over RT-10 (i) (canonical event plus a queue entry) because the queue is the list of held events (R79), and over (ii) because the report is transient. Cost: every state change is a DM review, which is rule 7's intent for lifecycle changes. |
| R73 | RT-02 (High) | Lead: the red team's fourth condition (D4.5, §5.3): a non-exempt-role citation of a gone entity in a non-exempt kind needs `world_time` on a calendar with a reference point, else `LV-ING-002`. Exempt citations give an `LV-ING-004` advisory, listed in the report. The skill's limits forbid exempt roles and kinds as an escape (backstop). |
| R74 | RT-01 (High), Q2 | Lead: **Q2 = B**. Step 3 never links. `near_match` (`>= 0.90`) and `no_match` (best `>= 0.50` suggestions, up to 3) are both provisional; `Resolution` gains `reason`; `method` loses `fuzzy`. US3 pins "Duke Alaric of Marrow". |
| R75 | RT-03 (High) | Lead: the red team's fix. Rollback only of `ingested_sessions()[0]` (newest un-reverted session of this vault); else `GitError` naming the newer sessions. Rolling back an older session is the explicit procedure "newest first". After a rollback the skill recompiles, runs `run_all_checks` and reports quarantine conflicts. US11 pins sessions 7 and 8. |
| R76 | RT-07 (Medium) | The lock file and `quarantine/` are the one stated exemption to US8 (red team's preferred option; no TOCTOU window). |
| R77 | RT-08 (Medium) | D6 also checks names against files already in `events/`, case-folded. Any write-phase failure (queue included) unlinks the files this call created, then re-raises. Queue written last. |
| R78 | RT-05 (High) | Lead: the red team's fixture, in full (§5.7): every `GIT_*` scrubbed, `GIT_CEILING_DIRECTORIES`, temp `HOME`/`XDG_CONFIG_HOME`, autouse for the whole file; the recorder on `subprocess.run` checks subcommand, `-C` under `tmp_path` and the transport switch on every call; the AST test makes `_run` the only launch point; `git remote` empty after each test; a read-only session guard on this repository (`--no-optional-locks`). Never this repository, never a remote. |
| R79 | RT-09 (Medium) | Invariant: every quarantined candidate has a queued entry whose `event_id` is itself; else `LV-ING-003` "held: <reasons>" with a fixed reason vocabulary (§5.3). |
| R80 | RT-12 (Medium) | Mentions stay as written (no agent-chosen ids, consistent with Q2 = B). The report turns each provisional mention with candidates into a one-line alias suggestion. T9 uses realistic short forms and the proof records the autonomy rate (US15). |
| R81 | RT-06 (Medium) | `_run` drops the repository-locating `GIT_*` variables (D18), adds `-c protocol.allow=never` and `GIT_NO_LAZY_FETCH=1`. D19 re-worded: no remote operation by `git_ops`; hooks run as configured. T6 sets `GIT_DIR` to another repo and the commit still lands in the vault's. |
| R82 | RT-11 (Medium) | D17 also requires `diff --name-only <sha>^ <sha>` to list only this vault's `events/*.yaml` and `quarantine/queue.md`, and exactly one parent. |
| R83 | RT-04 (High) | Lead: the red team's fix, with the count check required (§5.5): preflight with `--ignored`; only new direct `events/*.yaml` and a new or modified `queue.md`; count = `canonical + quarantined`; explicit paths, never `add -A`. New negative constraint. Also closes RT-15. |
| R84 | RT §5.2 (questions) | Fuzzy ratios exclude the id. `candidates` meaning is set by `reason` (documented). Determinism is per Python version (NFKC/casefold follow its Unicode tables), documented in `docs/ingest.md`. |
| R85 | RT-14 (Low) | `ingested_sessions` (public, in `git_ops`) is the re-ingest check: un-reverted lore-keeper commits touching this vault's paths. The skill refuses a session already listed. A library-level duplicate guard stays out of scope. |
| R86 | RT-13 (Low) | `timeout=120` on every call; expiry → `GitError`, and `revert --abort` when a revert is in progress. |
| R87 | RT-16 (Low) | D23: realpath on both sides; top-level vault pathspecs; unborn `HEAD` supported except by rollback. Each has a T5/T6 test. |
| R88 | RT §5.6 (question) | The candidate file lives beside the session log, outside `entities/`, `events/` and `quarantine/`; it is kept, and it is never committed by `commit_session`. |
| R89 | RT-15, RT-17 (Low) | RT-15 is closed by R83 (an ignored entry is refused). RT-17: advisories are returned and listed by event id in the report; a durable per-session report file is deferred (§3 Out of scope), a note for the lead. |

## 6. Negative Constraints

- **DO NOT** run any remote Git operation, or any Git command outside the D19 list, or any launch
  path other than `git_ops._run`.
- **DO NOT** use `shell=True`, a string command, `--no-verify`, `--no-gpg-sign` or a `-c` identity
  override.
- **DO NOT** rewrite history: no `reset`, `rebase`, `--amend`, `update-ref` or force anything.
- **DO NOT** commit a deletion, a modification or a rename under `events/`, an ignored file, or
  anything outside the vault's new event files and its queue (R83).
- **DO NOT** run a test Git command against this repository or any directory outside `tmp_path`;
  the only commands that touch this repository are the session guard's two read-only ones.
- **DO NOT** overwrite or modify an existing event file, an entity file or an existing queue entry.
- **DO NOT** write to the vault before every candidate in the batch is decided.
- **DO NOT** link a mention that is not an exact id, name or alias match; never pick "the best" of
  several candidates (Q2 = B).
- **DO NOT** add a runtime dependency, a schema field, a status value or a table.
- **DO NOT** call a model or embed extraction logic in the library.
- **DO NOT** edit `missions/v030/` or any finished slice.
- **DO NOT** edit `docs/handoff/`; do not read Metis/HAKF or Tablehand; no home paths in tracked
  files; sample data stays team-invented (the faction is the Ashen Hand, STORY-0004).
- **DO NOT** tag or push v0.4.0 before v0.3.0's release gate passes and `v0.3.0` is tagged.

## 7. Risks & Mitigation

| Risk | Mitigation |
|---|---|
| Short forms and typos quarantine most events of a real session (Q2 = B, RT-12) | Each provisional mention comes with alias suggestions; a DM fixes a form once in `aliases`. US15 makes the autonomy rate visible before release |
| Every state change and amendment is a DM review (R71, R72) | Intended by rule 7 and LMP line 13; the queue is asynchronous and nothing blocks |
| A DM rolls back an older session directly | Refused with the newer sessions named (R75); the procedure is newest first |
| A DM's edits under `events/` swept into a session commit | The commit preflight refuses anything but new files, and the count must match (R83) |
| The agent steers the gate through `world_time`, roles or `kind` | Condition 5 and `LV-ING-004` advisories (R73); the skill forbids it |
| Quadratic cost: two compiles per candidate | Vaults are small; documented; no performance target this release |
| The host's Git config, `GIT_*` from a hook, or a temp dir inside this checkout reaches tests | The §5.7 fixture, recorder and session guard (R78) |
| `GIT_NO_LAZY_FETCH` ignored on git < 2.45 | `protocol.allow=never` still blocks transports; the gate records `git --version` |
| v0.3.0 slice 05 and this mission both edit `__init__.py`, the version and the CHANGELOG | Slice 05 here builds after v0.3.0 slice 05 has landed; the lead orders the merges |
| Q1 = A widens a frozen v0.3.0 contract | Additive: one namespace, never emitted by `run_all_checks`, named in both docs (R71) |

## 8. Success Metrics

- Handoff acceptance 1-4 each map to a named test: US1/US2 (T1, T2), US10 (T5), US11 (T6),
  `pytest tests/test_ingest.py` exits 0 with zero skips.
- Every quarantined candidate in every test has a queue entry naming it (R79).
- Ingesting the worked example twice into fresh copies gives byte-identical vaults; its autonomy
  rate is recorded.
- The recorder passes on every git call in the suite, and the session guard shows this repository
  unchanged.
- `docs/ingest.md` lets a reader write a candidate file and predict its status without reading the
  code.
- Every §5.10 item passes on the release commit.

## Slices

<!-- BEGIN HACF GENERATED: slices -->
| id | slice | intent |
|---|---|---|
| OPR.99.0.4.1 | slices/01-alias-resolver | Create src/lorevault/ingest.py with norm, deterministic provisional ids, the Resolution dataclass and resolve_entity, the handoff's exact-match resolver under Q2 = B, where every non-exact mention is held as a provisional id with ranked suggestions. |
| OPR.99.0.4.2 | slices/02-ingest-gate | Implement load_candidates and ingest_session: all-or-nothing validation, staged per-candidate decisions by the delta gate plus the Q1 = A retirement and RT-02 citation conditions, LV-ING-001 to LV-ING-004 with the held-candidate invariant, round-tripped emission, locked self-undoing writes, and widen checks.Conflict to LV-ING-00[1-9]. |
| OPR.99.0.4.3 | slices/03-git-ops | Create src/lorevault/git_ops.py with GitError, a preflighted commit_session of only the session's new event files and queue, newest-first rollback_session, dirty_paths and ingested_sessions through one isolated, timed, transport-disabled launch point, and prove no test reaches this repository or a remote. |
| OPR.99.0.4.4 | slices/04-lore-keeper-skill | Write skills/lore-keeper/SKILL.md to the mission 5.6 procedure and a team-invented worked example under tests/fixtures/ingest/ with realistic short-form mentions, with tests that check the skill's structure and pin the example's statuses, queue entries, resolutions and autonomy rate. |
| OPR.99.0.4.5 | slices/05-ingest-docs | Write docs/ingest.md as the ingest and git contract, note the LV-ING namespace in docs/checks.md, export the public API, and update the README, roadmap, CHANGELOG, Living Master Plan and the package version to 0.4.0, recording every deviation from the handoff. |
| OPR.99.0.4.6 | slices/06-release-gate | Prove v0.4.0 on its release commit with the mission 5.10 gate (v0.3.0 tagged on an ancestor, whole suite with zero ingest skips and the repository guard, fresh install, licences unchanged, privacy scans, data guard, README check, published-name grep) before the lead tags and pushes. |
<!-- END HACF GENERATED: slices -->

## Status

- compiled (Q1 = A with RT-10 closed, Q2 = B, highs per the red team; lead row
  `qitem-20261231214231-745761bcb1b7ae19`, 12-31)

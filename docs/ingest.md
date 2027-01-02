# Ingest and Git: `lorevault.ingest` and `lorevault.git_ops`

This is the contract for how a table session becomes canon. `docs/schema.md` says what a vault may
contain, `docs/queries.md` what a reader gets back and `docs/checks.md` what the checks report. This
file says how candidate events get into a vault, when they are held for the DM, and how a session is
committed and undone.

**Read these first.**

- **The library decides, the agent extracts.** An agent (the `lore-keeper` skill) reads a session
  log and writes *candidate* events. Everything after that is deterministic: the same vault, session
  number and candidate list give the same files, statuses and queue entries (apart from `detected_at`
  in the queue), on one Python version. The agent's judgement is its extraction: the confidence score
  and the fields it chooses. The gate compensates for both.
- **A mention never becomes the wrong entity.** Only an exact id, name or alias links a mention to an
  entity. Anything else is held under a provisional id and its event is quarantined.
- **Canon is never retired silently.** A retraction, an amendment, a `supersedes` and a
  `state_change` (a death, for example) are always held for the DM.
- **A session is one Git commit the DM can revert**, newest first, without rewriting history.
- **Git is required** for `lorevault.git_ops`. `ingest_session` itself never runs `git`.

## The public names

All ten are exported from `lorevault`.

```python
resolve_entity(conn, mention) -> Resolution
load_candidates(path) -> list[dict]
ingest_session(vault_dir, session_num, candidates) -> IngestResult
commit_session(vault_dir, session_num, canonical_count, quarantined_count) -> str
rollback_session(vault_dir, commit_sha) -> None
dirty_paths(vault_dir) -> list[str]
ingested_sessions(vault_dir) -> list[tuple[int, str]]
Resolution, IngestResult, GitError
```

`lorevault.ingest` imports the standard library, `yaml` and `lorevault.compiler`, `.schema` and
`.checks`. `lorevault.git_ops` imports `os`, `re`, `shutil`, `subprocess` and `pathlib` only. No
runtime dependency was added.

## The flow

```
session log ──(agent extracts)──> candidates.yaml
preflight:   dirty_paths(vault) == []   and   session not in ingested_sessions(vault)
load_candidates(file) ──> ingest_session(vault, n, candidates) ──> commit_session(vault, n, c, q)
report to the DM; undo with rollback_session(vault, sha), newest session first
```

## Candidates (D2, D3)

A candidate is a mapping in the event-record shape of `docs/schema.md`, with these differences:

- `status` must be **absent**. Ingest decides it; a candidate that carries one rejects the batch.
- `session_recorded` may be absent and is then set to `session_num`. Present and different: rejected.
- `provenance.confidence` is **required**.
- `incidences[].entity` and every `observations[].about[]` entry are **mentions**: any non-empty
  string. Each is resolved (below) and replaced by the resolved id before validation.
- `observer` is copied verbatim (observer ids match exactly). `supersedes` is an event id, copied
  verbatim and never resolved.
- `id` is required, matches the id grammar, exists neither in the vault nor earlier in the batch, and
  its prefix is not `provisional`.
- After resolution the record must pass `schema.parse_event`. A mention that starts `provisional:` but
  fails the id grammar is rejected there; it is never re-slugged.
- **One mention per (entity, role) in an event.** When two mentions in one event resolve to the same
  entity with the same role (`"Vance"` and `"Lord Vance"` both as `actor`), the record has a
  duplicate `(entity, role)` pair and `parse_event` rejects it, so **the whole batch is rejected**,
  not just that candidate. The skill tells the agent to write one mention per `(event, role)`. The
  library does not merge them.

`load_candidates(path)` reads a UTF-8 YAML file whose top level is a list of mappings through the
strict loader (a repeated key is an error) and returns plain dicts. It validates nothing else. Keep
the candidate file beside the session log, outside `entities/`, `events/` and `quarantine/`: it is
kept, and it is never committed by `commit_session`.

## Resolving a mention: `resolve_entity`

The resolver reads the compiled index with plain `SELECT`s and leaves the caller's connection as it
was. Comparison uses `norm(s) = " ".join(unicodedata.normalize("NFKC", s).casefold().split())`. Steps
stop at the first that matches anything:

0. The mention equals an entity id exactly: method `id`.
1. `norm(mention)` equals `norm` of an entity's id or name. One entity: `id` if it matched by id, else
   `name`. More than one: ambiguous.
2. `norm(mention)` equals `norm` of an alias. One entity: `alias`. More than one: ambiguous.
3. **No link.** The mention is held (below).

An ambiguous match at step 1 or 2 does not fall through to the next step. A result that names a
`merged` entity is followed through `merged_into` to the end of the chain and links to the final id; a
chain that is broken (null, missing or a loop) is held with reason `broken_merge`.

```python
@dataclass(frozen=True)
class Resolution:
    mention: str
    entity_id: str                     # a real id, or a provisional: id
    method: "id" | "name" | "alias" | "provisional"
    reason: None | "ambiguous" | "near_match" | "no_match" | "broken_merge"
    candidates: tuple[str, ...]        # see the table
    ratio: float | None                # step 3 only: the best ratio
```

### What `candidates` means, by `reason`

| `reason` | Meaning | `candidates` |
|---|---|---|
| `None` | exact link | empty |
| `ambiguous` | two or more entities matched exactly at step 1 or 2 | the matched ids, sorted |
| `near_match` | step 3; one or more entities reach a ratio of 0.90 or more | every such entity, ratio descending then id |
| `no_match` | step 3; nothing reaches 0.90 | up to three suggestions at 0.50 or more, same order; possibly empty |
| `broken_merge` | the mention matched a merged entity whose chain is broken | that merged id |

**A near match may be a merged entity.** Candidates are *suggestions for the DM*, not links: ingest
never picks one. A `near_match` entity can be the character the table meant (a typo, a short form), a
different one with a similar name, or an entity that has since been merged into another, and only the
DM knows. The usual fix is to add the mention to the right entity's `aliases`, or to record the merge,
so that the *next* session resolves it. The held events already written keep their provisional ids;
the DM edits them by hand if they should change.

The ratio is `difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()` on the `norm` forms, taken
as the maximum over the entity's name and each alias, never its id. A mention already prefixed
`provisional:` returns itself, method `provisional`, reason `no_match`, no candidates. The function
raises `TypeError` for a non-string mention and `ValueError` for an empty or whitespace-only one.

### Provisional ids (D13)

A held mention becomes `provisional:<slug>_<h>`, where `h` is the first 8 hex characters of the
SHA-256 of `norm(mention)` and `slug` is `norm(mention)` folded to ASCII (NFKD), every run outside
`[a-z0-9]` replaced by one `_`, stripped of `_` and cut to 40 characters. An empty slug gives
`provisional:<h>`. The same mention always gives the same id.

## The gate (D4, D5)

Each candidate is decided in list order against the vault plus the batch's earlier candidates as
decided, so a later candidate sees earlier canonical ones. An earlier *quarantined* candidate is
present but not live (`docs/checks.md`, Terms): a later `supersedes` naming it does not dangle, and it
does not block.

For candidate `C`: *before* is that vault, *after* is *before* plus `C` written `canonical`, and

```
delta = set(run_all_checks(after)) - set(run_all_checks(before))
```

This is the delta gate of `docs/checks.md`. A conflict that was already in the vault never quarantines
an unrelated candidate. `C` is written `status: canonical` **only if all five conditions hold**:

1. `provenance.confidence >= 0.85`.
2. Every mention resolved exactly (step 0, 1 or 2), so no provisional id is involved.
3. `delta` contains no `quarantine`-severity conflict.
4. `C` retires nothing: `kind` is not `retraction`, `amendment` or `state_change`, and `supersedes`
   is null.
5. Every citation of a gone entity in `C` is checkable against its death (below).

Otherwise `C` is written `status: quarantined`. Conditions 1 and 2 are also caught by `LV-CHK-006` in
the delta; ingest checks them explicitly so the decision does not depend on that rule's exemptions.

Condition 5 needs a *reference point*: for a gone entity X (`status` `deceased` or `retired`) and a calendar, the latest `world_start` of a live `state_change` on that
calendar on which X holds a role outside the exempt roles. A citation of X with a role outside the
exempt roles, in a kind outside the exempt kinds, is checkable only when `C` has a `world_time` on a
calendar where X has a reference point.

### The `LV-ING` rules (the queue's new namespace)

| Rule | Severity | Raised when |
|---|---|---|
| `LV-ING-001` | quarantine | `C` retires canon or changes state: `kind` of `retraction`, `amendment` or `state_change`, or `supersedes` set. The entry's `event_id` is `C`. |
| `LV-ING-002` | quarantine | `C` cites a gone entity in a non-exempt role and kind without a `world_time` it can be checked against: no `world_time`, a calendar where the entity has no reference point, or no reference point at all. `entity_id` is the entity. |
| `LV-ING-003` | quarantine | `C` is held and no other queued entry names it. The summary is `<C> held: <reasons>`, joined by `; ` in this order: `confidence <c> below 0.85`, `provisional mention <id>` (each, sorted), `conflict on <edge ids>` (sorted). |
| `LV-ING-004` | info | `C` cites a gone entity as an exempt role (`mentioned`, `memory`, `flashback`, `corpse`, `undead`) or in an exempt kind (`rumor`, `amendment`, `retraction`). Advisory only. |

`LV-ING-001`..`003` are queued. `LV-ING-004` is returned in `IngestResult.advisories` and never
queued. `run_all_checks` never emits any `LV-ING-*` rule.

**Every quarantined candidate has a queue entry naming it** (its `event_id` is the candidate's own).
When the delta's conflicts and `LV-ING-001`/`002` already name it, nothing more is added; otherwise
`LV-ING-003` does.

**A delta conflict's `event_id` can name another edge.** The delta's conflicts are reported as
`docs/checks.md` defines them: `LV-CHK-003` names the *newer* of two edges that overlap, `LV-CHK-002`
names the superseding edge, and `LV-CHK-001` names every appearance after a moved reference point.
So a quarantined candidate can be held by a queue entry whose `event_id` is a different, already
canonical event. In that case `LV-ING-003` is *also* written, because no queued entry names `C`; its
`conflict on <edge ids>` reason lists those edges. The two sit next to each other in the queue: the
held candidate's `LV-ING-003`, and the `LV-CHK-003` entry naming the canonical edge it collides with
(the delta, not the candidate, created that conflict).

**`LV-ING-004` is decided per entity.** For each gone entity a candidate cites, if the candidate's
kind is exempt or *all* of that entity's roles in it are exempt, the citation gives an advisory. If the
entity holds even one non-exempt role, condition 5 applies to it. One event citing two dead entities
can therefore give an advisory for one and `LV-ING-002` for the other.

**A `state_change` is always held**, including a death with a `world_time`. The death never reaches
canon while the entity stays `active`; the DM sets the entity's `status` (ingest never edits an entity
file) and accepts the event.

## What is written (D6-D10, D21)

- **All or nothing validation.** Every check that can reject the batch runs before the first write:
  types, the candidate rules above, `parse_event`, event-id collisions, file-name collisions with
  each other and with every file already in `events/` (case-folded), and the vault failing to compile.
  A rejection raises `TypeError`, `ValueError` or `SchemaError` and leaves the vault unchanged, with
  one exception: the lock.
- **Staging.** All decisions are made in a private copy of `entities/` and `events/` in a temporary
  directory, compiled into temporary databases. The vault is not touched until every candidate is
  decided, and the vault's own `lorevault.db` is never read or written. Two compiles per candidate
  make the cost quadratic in the batch size; vaults are small and there is no performance target.
- **Write order.** One new `events/<name>.yaml` per candidate, created with `O_EXCL` (an existing file
  is never overwritten); then once, `append_quarantine_queue` with the quarantined candidates'
  conflicts. Any failure in the write phase, the queue append included, unlinks every event file this
  call created and re-raises.
- **File name.** From the id `prefix:rest`: `rest` with each `:` replaced by `-`; if it starts with
  `.` or `-`, a `_` is prefixed; then `.yaml`. `evt:duke_poisoned` is `duke_poisoned.yaml`.
- **Emitted YAML.** `yaml.safe_dump(..., sort_keys=False, allow_unicode=True,
  default_flow_style=False)` with no line folding, keys in `docs/schema.md` order, `status` always
  written. Ingest re-reads each emitted text through the strict loader and `parse_event` and asserts
  it equals the intended record before writing.
- **Ingest never edits an entity**, an existing event file or an existing queue entry.
- **The lock.** `ingest_session` holds an exclusive `fcntl.flock` on `quarantine/ingest.lock` (made
  with its directory when missing, never deleted) from the first read to the last write. It is a
  separate file from the queue writer's `queue.md.lock`. Add this line to the vault's `.gitignore`:

  ```
  quarantine/*.lock
  ```

- **Determinism is per Python version.** `norm` and the slug follow that Python's Unicode tables
  (NFKC and casefold), so a vault ingested under two Python versions can in rare cases differ in a
  provisional id. One Python version gives byte-identical files and queue entries from the same input.
- **Return value.** `IngestResult` holds the canonical and quarantined event ids in batch order, the
  queued conflicts, the advisories, one `Resolution` per distinct mention (first seen first) and the
  files written. An empty candidate list writes nothing (the lock aside).

## Git: `lorevault.git_ops`

`git_ops` runs only local, read-mostly Git: `rev-parse`, `status`, `add`, `diff`, `commit`, `revert`,
`merge-base`, `cat-file` and `log`. It never runs a remote operation, a tag, a branch change or a
history rewrite (no `reset`, `rebase`, `--amend` or forced anything).

**Git must be installed.** A missing `git`, or a directory that is not in a work tree, raises
`GitError`. Git 2.45 or newer also honours `GIT_NO_LAZY_FETCH`; an older Git ignores it, and
`protocol.allow=never` still blocks every transport.

### How Git is launched (D18, D19)

Every call goes through one private function as `git -c protocol.allow=never --literal-pathspecs -C
<dir> <subcommand> ...` with stdin closed, a 120 second timeout and `shell` never used. The
environment is the caller's minus the repository-locating variables (`GIT_DIR`, `GIT_WORK_TREE`,
`GIT_INDEX_FILE`, `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`, `GIT_COMMON_DIR`,
`GIT_NAMESPACE`, `GIT_PREFIX`), plus `GIT_TERMINAL_PROMPT=0`, `GIT_NO_LAZY_FETCH=1` and `LC_ALL=C`. So a
stray `GIT_DIR` cannot redirect a commit to another repository.

**Hooks run as configured.** The user's identity, hooks and signing configuration are honoured: there
is no identity override, no `--no-verify` and no `--no-gpg-sign`. What a hook does is the hook's. A
hook that rejects the commit, and a timeout, both raise `GitError`.

### `commit_session`

The message is exactly `lore-keeper: ingest session 007 (2 canonical, 1 quarantined)` (the session
number is padded to three digits). The three counts are `int`, not `bool`, and at least 0.

It commits **only** new event files directly under `<vault>/events/` and a new or modified
`<vault>/quarantine/queue.md`, after a preflight proves that is all there is. The preflight reads
`git status --porcelain=v1 -z --untracked-files=all --ignored` over those two paths. Every entry
must be untracked (`??`) on a direct child `events/<name>.yaml`, or `??` or ` M` on
`quarantine/queue.md`. Anything else, such as a deleted, modified or staged event file, a rename, an
ignored entry, a nested path, a name not ending `.yaml` or a deleted queue, raises `GitError` naming
it, with nothing staged. The number of new event files must equal `canonical_count +
quarantined_count`, and no entries at all is also an error (the skill skips `commit_session` when both
counts are 0).

It then stages exactly those paths and runs `git commit --only -m <msg> -- <paths>`, so the DM's other
staged or unstaged work is never swept in. Lock files are never committed. It returns `git rev-parse
--verify HEAD`: 40 hex characters in a SHA-1 repository, 64 in a SHA-256 one (documented, untested).

A vault at the top level of the repository, a symlinked `vault_dir` and an unborn `HEAD` all work:
paths are computed from the real path of both the vault and the repository top level.

### `dirty_paths` and `ingested_sessions`

`dirty_paths(vault_dir)` lists, sorted and vault-relative, the vault's `events/` and
`quarantine/queue.md` paths that differ from `HEAD`. The skill stops when it is not empty.

`ingested_sessions(vault_dir)` returns `[(session_num, full_sha), ...]`, newest first, for the
un-reverted lore-keeper commits that touch this vault's event and queue paths. It reads the log of
those paths: a subject of the form `lore-keeper: ingest session NNN (...)` is a session, and a body
line `This reverts commit <sha>.` marks that session reverted. It is empty on an unborn `HEAD`. A
revert of a revert is not recognised: to re-apply a session, ingest it again. The skill uses this to
refuse a session already ingested; the library has no duplicate guard of its own.

### `rollback_session`: newest first

`rollback_session(vault_dir, commit_sha)` reverts one session commit with `git revert --no-edit`. It
runs only when the commit:

- is a 4 to 64 hex sha that resolves to one commit;
- is an ancestor of `HEAD` and has exactly one parent;
- has a subject beginning `lore-keeper: ingest session `;
- touches only this vault's `events/*.yaml` and `quarantine/queue.md`;
- is the **newest** entry of `ingested_sessions(vault_dir)`.

The index must also match `HEAD`. Otherwise `GitError`, naming the newer sessions when that is the
reason, and nothing changes. **Roll back the newest session first, then the one before.** With
sessions 7 and 8 ingested, rolling back 7 is refused and names 8; roll back 8, then 7. A conflicting
revert is aborted (`git revert --abort`) and raises. History is never rewritten: the original commit
stays in `git log` and a new revert commit sits on top. An unborn `HEAD` raises `GitError`.

**After a rollback, recompile the vault, run `run_all_checks` and report any quarantine conflict.** A
revert removes the session's events and queue entries, but it cannot know what the DM edited since.

### Recovery after a timed-out or hook-rejected commit

A commit that times out or is rejected by a hook raises `GitError` and can leave state behind:

1. Remove a stale lock Git left in the repository's `.git/` directory: `index.lock`, or a
   `next-index-*.lock`. Check first that no other Git process is running in that repository.
2. Unstage the paths the failed call had staged (the `GitError` and `git status` name them). Once the
   repository has a commit, run `git restore --staged -- <paths>`. On a repository with no commit yet
   that fails with `could not resolve 'HEAD'`; run `git rm --cached -q -- <paths>` instead. It is safe
   there because nothing is committed, so every staged path is new. Do not use it after the first
   commit: a path already in `HEAD` would be staged as deleted.
3. Fix the cause (the hook's complaint, a slow disk) and run the session again. Nothing in the vault's
   files was changed by the failed commit; the event files and queue are still on disk, so call
   `commit_session` again with the same counts rather than re-ingesting (a second `ingest_session`
   would reject the ids as already existing).

## Limits

- **No model call.** Extraction, confidence and the fields an agent chooses are the agent's. The gate
  cannot check that a candidate is true.
- **Exact matches only.** There is no fuzzy linking of any kind. Short forms and typos are held until
  the DM adds them as aliases; a session's first ingest is expected to hold some events.
- **Every state change and amendment is a DM review.** That is intended: lifecycle changes are not
  automatic.
- **Not covered.** Editing or closing queue entries, a queue reader, any remote Git operation, a
  fictional-calendar library and timed entity conditions, and configurable thresholds (`0.85` and
  `0.90` are constants).
- **The CLI.** `lorevault rollback` and `lorevault ingest` arrive in v1.0.0.

## Deviations from the handoff

| # | Handoff text | This project |
|---|---|---|
| V1 | Files: `ingest.py`, `git_ops.py`, `SKILL.md`, `test_ingest.py` | Also `checks.py` (the rule-id pattern), this file, a worked-example fixture, exports and the release docs |
| V2 | Step 3 is provisional when the ratio is below 0.90 or there are several candidates | Every non-exact match is provisional; the ratio only ranks suggestions |
| V3 | Gate: confidence, aliases, zero quarantine conflicts | "Zero conflicts" is the delta gate; two more conditions: nothing retired, and gone-entity citations checkable |
| V4 | (silent) retirements | Retractions, amendments, `supersedes` and `state_change` candidates are held under `LV-ING-001` |
| V5 | `commit_session` makes "one scoped commit" | Scoped to new event files and the queue, after a preflight that refuses anything else |
| V6 | `rollback_session` reverts a commit | Only the newest un-reverted session of this vault, touching only its paths |
| V7 | Uses `subprocess`, `difflib`, `pathlib`, `re` | Also `dataclasses`, `fcntl`, `hashlib`, `os`, `shutil`, `sqlite3`, `tempfile`, `typing`, `unicodedata` and `yaml` |
| V8 | Public API: two git functions | Also `dirty_paths`, `ingested_sessions`, `GitError`, `resolve_entity`, `ingest_session`, `load_candidates`, `Resolution` and `IngestResult` |

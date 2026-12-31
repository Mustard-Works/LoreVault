# RedTeam_Report: LoreVault v0.4.0 (Alias Resolution, Git Ops & Lore Keeper Skill)

**For:** `/hyper-resolve` (spec.resolve). **Subject:** `spec/active/Draft_PRD.md` at `cb620a3`
(branch `feature/v0.4.0`). **Lead row:** `qitem-20261231213338-9d149e4b3c0138e7`.
**Seat:** spec.red-team, 2026-12-31, fresh context (the architect's reasoning was not seen).

**What was read.** The draft; `docs/handoff/v0.4.0.md` (input of record); Master Handoff rule 7;
`docs/handoff/LoreVault_Living_Master_Plan.md` lines 13 and 38; `docs/handoff/v0.5.0.md` and
`v1.0.0.md` (consumers); `missions/v030/SPEC.md` (Conflict contract, R52, R57, D10);
`src/lorevault/checks.py`, `schema.py` and `compiler.py` as built; the sample vault's entities.

**What was run.**
- `python3 .agents/scripts/hyper_ledger.py impact --nodes vault_checks,vault_compiler,vault_schema,release_docs`
  → exit 0, `blast_radius: [release_docs, vault_checks, vault_compiler, vault_queries, vault_schema]`.
  This matches §5.8 exactly.
- `python3 .agents/scripts/hyper_codegraph.py search --pattern 'append_quarantine_queue|_RULE_ID' --json`
  → `status: stale_index` (no index recorded). The blast radius therefore rests on the ledger
  plus `grep` over `src/`, `tests/`, `docs/` and `missions/v030/SPEC.md`.
- `python3 .agents/scripts/hyper_lore.py list --json` → 15 nodes. All are `PROPOSED`,
  `origin: agent`. There is no CANON node, no `user-decision` node, and nothing in the graveyard.
  **No lore binds this draft.** The ADRs it cites (0004, 0005, 0008, 0009, 0013, 0014, STORY-0004)
  are used consistently.
- `difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()` over name pairs from the sample
  vault (RT-01).
- A throwaway git repository under the seat's scratch directory, outside this repository, with
  `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_NOSYSTEM=1` (RT-03, RT-04). It used the host's
  `git` and touched nothing in this repository.

## Findings summary

| ID | Severity | Section | Finding |
|---|---|---|---|
| RT-01 | High | Q2, §5.2 | A unique fuzzy match `>= 0.90` silently links distinct entities that share a title or place word, and no rule can detect it afterwards |
| RT-02 | High | D4, §5.3 | The gate's contradiction path depends on fields the agent chooses: no `world_time`, an exempt role or an exempt kind lets a dead NPC's appearance into canon |
| RT-03 | High | D17, US11 | `rollback_session` on any session but the newest fails on a `queue.md` conflict (reproduced), and a successful non-tip revert leaves later canon ungated |
| RT-04 | High | D15, D16 | `commit_session` commits whatever is under `events/`, including deletions and edits of existing event files (reproduced) and leftovers |
| RT-05 | High | §5.7 | Git test isolation has gaps through which a test can reach this repository: no ceiling directory, and an incomplete `GIT_*` scrub |
| RT-06 | Medium | D18, D19 | Production `git_ops` inherits `GIT_DIR`/`GIT_INDEX_FILE` and can still reach a remote without any of the listed subcommands |
| RT-07 | Medium | D21, US8 | The ingest lock creates `quarantine/` and `ingest.lock` on a rejected batch, contradicting US8's "every byte and mtime unchanged" |
| RT-08 | Medium | D6, D7, D9 | A write-phase failure strands files with no queue entries. Collision checks cover ids, not files already on disk |
| RT-09 | Medium | D4, D7 | A quarantined candidate can get zero queue entries, or entries that name only other edges, so the DM never sees it was held |
| RT-10 | Medium | Q1, D8 | Q1 = A is right, but deaths (`state_change`) still reach canon and leave the entity `active`, which blinds LV-CHK-001 |
| RT-11 | Medium | D17 | The rollback guard does not check which paths a commit touches, so another vault's or a hand-forged commit can be reverted |
| RT-12 | Medium | §5.6, D2 | Short-form mentions ("Duke Aldric" 0.69, "Wren" 0.47) always quarantine, so the autonomy promise depends on aliases nobody is told to add |
| RT-13 | Low | D18 | No subprocess timeout: a signing pinentry or a hook can hang the skill indefinitely |
| RT-14 | Low | §5.6 | The re-ingest check (`git log --grep`) blocks re-ingesting after a rollback and spans every vault in the repository |
| RT-15 | Low | D15 | A vault `.gitignore` covering `events/` or `quarantine/` silently drops files from the session commit |
| RT-16 | Low | §5.5 | Path and repo edge cases are unspecified: a symlinked `vault_dir` against `--show-toplevel`, an unborn `HEAD`, a vault at the top level |
| RT-17 | Low | D7 | `warn`/`info` advisories (LV-CHK-005 leaks included) reach canon and survive only in the agent's transient report |

**Count by severity:** High 5 · Medium 7 · Low 5 (17 in all).

**The lead's two rulings, on the merits.**
- **Q1 = A: uphold**, with RT-10's gap closed and the regex change stated (RT-10b).
  Living Master Plan line 13 ("quarantine/flag queue for … entity merges, and **lore
  retirements**") supports A, and the draft did not cite it.
- **Q2 = A: reverse to B** (RT-01). The evidence is below. It is the resolver's and TJ's call; the red team
  recommends B.

**The lead's specific ask: do the git tests stay off this repository and every remote?** Not yet.
The draft's fixture covers the common case but leaves two routes into this repository (RT-05a,
RT-05b). Its argv recorder can also miss launches (RT-05d). All three close with small additions,
listed under RT-05.

---

## §1 Introduction & Goals Analysis

* **Clarifying Questions:**
  - The promise is "the gate is built so that judgement can only ever reach canon at `>= 0.85`
    with every mention resolved and no new quarantine conflict". Is that a claim about the
    *agent's confidence score* only, or about the *agent's choice of fields*? RT-02 shows that
    `world_time`, `incidences[].role` and `kind` are also judgement, and each one switches a rule off.
  - "Every session's writes are one Git commit that a DM can revert": is that every session, or
    only the newest (RT-03)?
* **What-If Scenarios:**
  - The agent records Duke Aldric (deceased) "seen at the feast" with no `world_time`. LV-CHK-001
    skips edges with `start is None` (`checks.py` `_chk_001`), so at most an `info` fires, which
    is never queued. The event goes canonical (RT-02).
  - A DM rolls back session 7 a week later, after session 8 has been ingested. The revert
    conflicts on `quarantine/queue.md` and aborts (RT-03).
* **Points for Improvement:**
  - Restate the guiding principle so the guarantee is honest: "the library decides canon from
    the fields the agent supplies; the exemptions in LV-CHK-001 (role, kind, world time) are
    agent-controlled, and the gate compensates as RT-02 sets out".

## §2 Q1: Retirements Analysis

* **Clarifying Questions:**
  - Q1 = A keys on `kind: retraction` or a non-null `supersedes`. Is `kind: amendment` *without*
    `supersedes` a retirement? Under A as written it goes canonical, although an amendment
    changes the meaning of canon. Recommend: A covers `kind in {retraction, amendment}` **or**
    `supersedes` non-null.
  - Rule 7's "retirements" most plausibly includes an *entity* leaving play: a death or a
    retirement. D8 keeps the entity's `status` manual, which satisfies rule 7 for the status
    field. The *event* that records the death, however, goes straight to canon. Is that intended?
    (RT-10)
  - A retraction that targets an event of the **same batch** (the agent correcting itself) is
    quarantined under A. Intended?
* **What-If Scenarios:**
  - **RT-10 (Medium).** The agent records "Lord Vance is slain" as `kind: state_change` with
    `world_time` at 0.97. It goes canonical. Lord Vance's entity `status` stays `active` until the
    DM edits it (D8). Until then LV-CHK-001 (which watches only `deceased`/`retired`, `_GONE` in
    `checks.py`) passes every later appearance of Vance. Nothing in the queue tells the DM that a
    death happened. The DM only learns it from the agent's transient report (RT-17).
  - **RT-10b.** `LV-ING-001` must pass `Conflict.__post_init__`, which today does
    `re.fullmatch(r"LV-CHK-00[1-6]", rule_id)` (`checks.py:32`, `missions/v030/SPEC.md` line 296).
    `tests/test_checks.py:392-396` pins the rejection of other ids. The draft says "admit
    `LV-ING-001`" but not the new pattern. If the pattern is too wide (say `LV-[A-Z]+-\d{3}`),
    `test_checks.py` loses its guard. If it is too narrow, the next ingest rule (RT-02, RT-09)
    needs another contract change.
* **Points for Improvement:**
  - **Uphold A.** Cite LMP line 13 alongside rule 7.
  - Fix the pattern in one place: `LV-CHK-00[1-6]|LV-ING-00[1-9]`. Update `test_checks.py`'s
    bad-id list to keep `LV-CHK-007` and add `LV-ING-000`. State in `docs/checks.md` that
    `run_all_checks` never emits `LV-ING-*`, and tell the v0.5.0 exporter (queue consumer) that
    the namespace exists.
  - Close RT-10 in one of two ways (resolve chooses):
    - (i) A canonical `state_change` that cites an `active` entity gets a queued
      `LV-ING-00n` entry, "evt:X records a state change for npc:Y; update its status". The event
      stays canonical; only the entity edit is the DM's.
    - (ii) Lighter: the skill's report and `docs/ingest.md` must list each canonical
      `state_change` as "DM: update entity status", and US-level acceptance pins that.

  (i) puts it in the durable queue. (ii) leaves it in the transcript.

## §2 Q2: Fuzzy Linking Analysis

* **Clarifying Questions:**
  - The draft's own example of benign drift, "Duke Aldrik of Marrow", scores 0.9524. "Duke
    **Alaric** of Marrow", a different person (an heir, say), scores the same 0.9524. What
    property of the mention lets a deterministic resolver tell the two apart? None does.
  - Why is a wrong link acceptable when an unresolved one is not? A wrong link writes a *valid*
    id. No rule can tell it from a correct one, and the event file shows the id, not the mention,
    so the DM cannot spot it in the diff.
* **What-If Scenarios (RT-01, High).** Ratios on `norm` forms against the sample vault's own
  names, computed with `SequenceMatcher(None, a, b, autojunk=False)`:

  | Mention (a new, distinct thing) | Existing entity | Ratio | Q2 = A outcome |
  |---|---|---|---|
  | Duke Alaric of Marrow | Duke Aldric of Marrow | 0.9524 | links to the dead duke |
  | Castle Marlow | Castle Marrow | 0.9231 | links to the wrong castle |
  | Ashen Band (a rival gang) | Ashen Hand | 0.9000 | links (exactly at the boundary) |
  | Lord Vane | Lord Vance | 0.9474 | links (the risk the draft names) |
  | the pale chancellor | The Pale Chamberlain | 0.6667 | provisional |

  Fantasy naming (shared titles "Lord/Duke of", shared place words, one-letter variants) is the
  exact regime where the ratio is high and the identity differs. Linking corrupts canon about an
  *existing* entity: "Castle Marrow burns" is recorded against the wrong castle, at confidence
  0.95, with a clean delta. The mitigations the draft offers are both weak:
  - the fuzzy report lives in the agent's turn, not the vault or the commit (the commit message
    is fixed by the handoff);
  - a revert undoes the whole session, and only if it is the newest one (RT-03).
* **Points for Improvement:**
  - **Recommend Q2 = B.** Any fuzzy match is held: provisional id, the best candidate(s) in
    `Resolution.candidates`, and LV-CHK-006 queues the event. It costs one queue entry per typo,
    and the DM fixes that permanently by adding the variant to `aliases`. A typo can be fixed
    once. A wrong merge is silent.
  - It is also consistent with the handoff. Step 3's heading is "Ambiguous **or fuzzy** match",
    and the objective says "deterministic alias resolution". The gate's "entity aliases resolve
    cleanly" can fairly be read as excluding a guess.
  - If resolve keeps A, the minimum is:
    - a margin rule (the winner beats the runner-up by `>= 0.05`, else ambiguous);
    - fuzzy resolutions recorded durably. The queue takes only `quarantine` entries, so the
      record has to be a file the skill keeps beside the session log;
    - a test pinning "Duke Alaric of Marrow" behaviour so the trade-off is visible.

## §2 Decided defaults D1-D22 Analysis

* **Clarifying Questions:**
  - D4: the delta is a set difference over `Conflict` with its `summary`. R52 accepts that a
    candidate moving LV-CHK-001's reference point re-words old conflicts and so counts as
    introducing one. The queued entries then name *old* edges (RT-09). Should the DM's queue
    say *which candidate* was held?
  - D5: earlier quarantined candidates are "not live". Are they present in the staging `events/`
    at all? If they are absent, a later candidate whose `supersedes` names one gets LV-CHK-002
    "missing superseded edge". If they are present, it does not. State which.
  - D6/D9: is a collision checked against **files already on disk** (any name, case-folded on
    macOS), or only between ids? Vault files are not required to be named by D9's rule (the
    compiler reads every non-dot `.yaml`), so `events/duke_poisoned.yaml` could hold a different id.
  - D13: the id grammar (`ID_PATTERN`, `schema.py:21`) has no length cap, and `provisional:` plus
    a 40-char slug plus `_` and 8 hex characters is valid. Confirm a mention that already starts
    `provisional:` but fails the grammar rejects the batch (via `parse_event`) rather than being
    re-slugged.
  - D15: the vault may be "any directory inside a work tree". With two vaults in one repository,
    which vault's session numbers does the skill's re-ingest check look at (RT-14)?
* **What-If Scenarios:**
  - **RT-08 (Medium).** The disk fills after 3 of 5 event files are written (D6). The vault now
    has 3 event files and no queue entries. The quarantined ones among them are invisible. A
    re-run with the same batch is rejected on id collision. The DM must find and delete the files
    by hand. Likewise, an `O_EXCL` failure on a pre-existing file that D6 did not foresee happens
    *mid-write*.
  - **RT-09 (Medium).** A quarantined candidate with no queue entry naming it:
    - (a) an existing canonical event has a dangling `supersedes: evt:C` (an existing LV-CHK-002
      conflict). When C is added canonical it is immediately superseded, so it is not live, so
      LV-CHK-006 never fires for C's low confidence. C is quarantined by D4's explicit check and
      nothing is queued.
    - (b) C is a new `state_change` that moves Duke Aldric's reference point. The new LV-CHK-001
      entries name the *old* appearance edges. The DM's queue lists `evt:harvest_feast` while
      `evt:C` sits quarantined, unnamed.
  - **RT-07 (Medium).** A rejected batch (US8) still opens `quarantine/ingest.lock` with
    `O_CREAT`, creating `quarantine/` and the lock file and bumping the vault directory's mtime.
    US8's "every vault byte and mtime unchanged" fails by construction. `git status` also shows
    `quarantine/ingest.lock` untracked in every vault without the suggested ignore line.
* **Points for Improvement:**
  - D6/D9 (RT-08): add "no file of that name exists in `events/` (compared case-folded)" to
    the pre-write checks. On any write-phase failure, unlink the files *this call* created
    (`O_EXCL` proves it created them) before re-raising. The vault then returns to its prior
    state except for the lock. Write the queue last, as now.
  - D4/D7 (RT-09): add the invariant "every quarantined candidate has at least one queued entry
    whose `event_id` is that candidate". Where the delta gives none naming C, queue a fallback
    `LV-ING-00n` "evt:C held: <reason>", where the reason is low confidence, a provisional
    mention, or a conflict on another edge with its entry ids. That makes the queue a complete
    list of held events, which v0.5.0's export depends on.
  - D21 (RT-07): either state the lock file and `quarantine/` as the one exemption in US8, or
    take the lock only after validation passes. The second leaves a TOCTOU window between
    validation and lock, so prefer the first.
  - D5: say that quarantined batch candidates are staged as files with `status: quarantined`,
    which makes LV-CHK-002 see them as present and not live.

## §3 Scope Analysis

* **Clarifying Questions:**
  - "Changing an existing event file" is out of scope for ingest. Is it also out of scope for
    `commit_session`? Today the commit will happily include such a change (RT-04).
* **What-If Scenarios:**
  - RT-02's and RT-09's fixes need one or two more `LV-ING-*` ids. With the namespace fixed now
    (RT-10b) that stays inside the "Q1 = A only: one rule-id pattern" touch on `vault_checks`.
* **Points for Improvement:**
  - Re-word the `checks.py` scope line to "Conflict admits `LV-ING-00[1-9]`", not
    "`LV-ING-001`".

## §4 User Stories Analysis

* **Clarifying Questions:**
  - US6 tests "a dead NPC's later appearance (LV-CHK-001)" only with `world_time`. What is the
    expected status of the same appearance without `world_time`, or with role `mentioned`? Today:
    canonical (RT-02).
  - US11 tests rollback only on the newest commit. What is the contract for an older one (RT-03)?
* **What-If Scenarios:**
  - US10 says "a staged file elsewhere stays staged". It does not test a staged or unstaged
    **deletion inside `events/`**, which `add -A` commits (RT-04).
* **Points for Improvement:**
  - Add acceptance:
    - US6: the no-`world_time` and exempt-role cases (RT-02).
    - US8: the lock exemption (RT-07).
    - US10: refusal when `events/` holds a deletion or a modified tracked file (RT-04).
    - US11: rollback of a non-tip session (RT-03).
    - US2/US3: the "Duke Alaric" pair (RT-01).

## §5.2 Alias Resolution Analysis

* **Clarifying Questions:**
  - Step 3 takes "the max ratio over its name and aliases". Is the entity **id** (for example
    `npc:lord_vance` normed) excluded from fuzzy matching? Say so.
  - `candidates` holds "the ambiguous set, or the fuzzy winner". Mixing the two meanings in one
    field makes `method` the only discriminator. Fine, but `docs/ingest.md` must say it.
  - NFKC and casefold depend on the Python build's Unicode version, so `norm` and provisional ids
    can differ across Python versions. Is US14's determinism per interpreter, or absolute?
* **What-If Scenarios:**
  - **RT-12 (Medium).** The log says "Duke Aldric" (0.6875 against "Duke Aldric of Marrow") or
    "Wren" (0.4706 against "Wren Ashgrove"). Short forms are the commonest real mention, and
    every one quarantines its event unless the DM has put the short form in `aliases`. The risk
    table names only *new* NPCs. With the skill's "mentions as written in the log", the first
    real session may quarantine most of its events. That is safe, but it defeats "autonomous".
* **Points for Improvement:**
  - Decide (resolve) how short forms reach the index. One option is that the skill's report lists
    each provisional mention with its best non-qualifying candidate, so the DM can add it as an alias in one
    edit. The other is that the skill may write the entity id (step 0) when the log's reference is
    unambiguous against the index, which is agent judgement and must then be reported like a
    fuzzy link.
  - Make T9's worked example use realistic short forms and pin the outcome, so the autonomy rate
    is visible before release.

## §5.3-§5.4 The Gate, Files and Locking Analysis

* **Clarifying Questions:**
  - Which LV-CHK-001 exemptions should ingest accept from an extraction? `_EXEMPT_ROLES` =
    `flashback, corpse, memory, undead, mentioned`. `_EXEMPT_KINDS` = `rumor, amendment,
    retraction`. LV-CHK-001 also skips any edge with no world start (`checks.py` `_chk_001`).
* **What-If Scenarios (RT-02, High):**
  - The agent writes Duke Aldric (deceased) into a session-9 event:
    - with no `world_time`: LV-CHK-001 skips the edge, and only the `info` case can fire, which
      `append_quarantine_queue` drops. The event is **canonical**;
    - with role `mentioned`: exempt. **Canonical**;
    - as `kind: rumor`: exempt. **Canonical** (arguably correct, but the agent chose it).
  - R57 (v0.3.0) made `world_time` *writer guidance*. v0.4.0 is the writer, and the draft
    carries it only as skill prose (§5.6.3), not as a gate condition.
* **Points for Improvement:**
  - Add a fourth gate condition, deterministic and cheap: **a candidate that cites, with a
    non-exempt role, an entity whose resolved status is `deceased` or `retired`, and that has no
    `world_time` on a calendar where that entity has a reference point, is quarantined** (queued as
    `LV-ING-00n`, "cannot be checked against <entity>'s death: no world time"). Exempt roles and
    kinds stay exempt, but the skill's report lists every exempt citation of a gone entity.
  - Alternatively require `world_time` on every candidate (a D2 rejection). That is stricter and
    simpler, but it rejects the whole batch for one omission. The red team prefers the
    quarantine.

## §5.5 Git Operations Analysis

* **Clarifying Questions:**
  - D15 commits "exactly two paths", but *what* under them? Only additions? (RT-04)
  - D17's guard is the subject prefix plus ancestry. Should it also check that the commit touches
    only this vault's two paths? (RT-11)
  - Is a timeout intended (RT-13)?
  - What happens on an unborn `HEAD` (a fresh repository whose first commit is the session)? D16's
    "staged diff" and D17's ancestry both need `HEAD` (RT-16).
* **What-If Scenarios:**
  - **RT-03 (High), reproduced.** Throwaway repo: session 7 and session 8 each add an event file
    and append to `quarantine/queue.md`. `git revert --no-edit HEAD~1` (session 7) gives
    `CONFLICT (content): Merge conflict in quarantine/queue.md`, exit 1. Each session's queue
    append sits at EOF, so session 8's append always breaks the reverse patch. Any edit to a queue
    entry since the commit (a DM closing an entry) has the same effect. So "a DM can revert any
    session" holds only for the newest session that queued anything. Separately, a non-tip revert
    that *does* apply (neither session queued) removes canon that later canonical events were
    gated against. A later `supersedes` then dangles, and LV-CHK-002 conflicts now sit in canon
    with nothing to queue them.
  - **RT-04 (High), reproduced.** With `events/a.yaml` deleted in the work tree and a new
    `events/c.yaml`, `git add -A -- events` stages `D events/a.yaml` and `A events/c.yaml`. The
    lore-keeper commit then deletes canon under the agent's name, and a later rollback restores
    it. The same holds for a modified tracked event file, files left by a failed earlier ingest
    (RT-08), and edits made between the skill's `dirty_paths` preflight and `commit_session`
    (TOCTOU). The commit-message counts are caller-supplied and never checked against what is
    committed.
  - **RT-11 (Medium).** In a repository with two vaults, `rollback_session(vault_a, <sha of a
    vault_b session>)` passes every D17 guard and reverts vault B. A DM's hand commit whose subject
    happens to start `lore-keeper: ingest session ` is likewise revertable.
  - **RT-06 (Medium).**
    - (a) The caller's environment is passed through, with only `GIT_TERMINAL_PROMPT` and
      `LC_ALL` added. `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE` override `-C <toplevel>`.
      If the skill runs inside a git hook or a shell that exported them, `commit_session` commits
      into another repository or index.
    - (b) D19's subcommand list does not guarantee "no remote". In a partial clone, `log`,
      `diff` and `cat-file` lazily fetch missing objects from the promisor remote. The user's own
      hooks may push. D18 honours them, which is right, but the "no remote, ever" claim and
      US12's test overstate it.
  - **RT-13 (Low).** `commit.gpgsign=true` with a pinentry, or a slow `pre-commit` hook, blocks
    `subprocess.run` indefinitely. `stdin=DEVNULL` does not stop a GUI pinentry.
  - **RT-15 (Low).** A vault `.gitignore` covering `events/*.yaml` or `quarantine/` makes `add -A`
    skip files silently. Either the commit is empty (`GitError`, the better case) or the queue
    is never committed, so a rollback leaves the session's queue entries behind.
* **Points for Improvement:**
  - **RT-04:** before staging, `commit_session` runs `git status --porcelain=v1 -z
    --untracked-files=all --ignored -- <events> <queue>` (`status` is in D19). It proceeds only if
    every entry is an untracked `events/*.yaml` or a change to `queue.md`. Optionally it also
    requires the number of new event files to equal `canonical_count + quarantined_count`.
    Otherwise it raises `GitError` with nothing staged. This also closes RT-15 (an ignored entry
    is refused). It keeps the handoff signature and enforces "never modify an existing event file"
    at the layer that commits.
  - **RT-03:** add to D17:
    - "the target must be the newest lore-keeper commit touching this vault's paths that is not
      already reverted; otherwise `GitError` naming the newer sessions (roll back newest first)";
    - the skill and `docs/ingest.md`, after a rollback, recompile and run `run_all_checks` and
      report any quarantine conflict.

    Rolling back an older session, by first reverting every newer one, is then an explicit
    procedure rather than a conflict.
  - **RT-11:** D17 also requires `git diff --name-only <sha>^ <sha>` (`diff` is in D19) to list
    only paths under this vault's `events/` and `quarantine/queue.md`.
  - **RT-06:**
    - (a) `git_ops` builds its environment by dropping every `GIT_*` variable except the ones it
      sets, or refuses to run when `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`,
      `GIT_OBJECT_DIRECTORY`, `GIT_COMMON_DIR` or `GIT_NAMESPACE` is set.
    - (b) Add `-c protocol.allow=never` and `GIT_NO_LAZY_FETCH=1`, which make any transport fail
      inside git. This is not an identity override, so D18 allows it.
    - Re-word D19 to "no remote operation by `git_ops`; the user's hooks run as configured".
  - **RT-13:** add a timeout (for example 120 s) on every call; expiry raises `GitError` and runs
    `revert --abort` if a revert is in progress.
  - **RT-16:** state the behaviour with an unborn `HEAD` (support it, and test it), with a vault at
    the top level (pathspec `events`), and with a symlinked `vault_dir` (compute the vault-relative
    path from `realpath` on both sides).

## §5.6 The Skill Analysis

* **Clarifying Questions:**
  - Where does the candidate file go? "outside `entities/` and `events/`" still allows the vault
    root or `quarantine/`, where it becomes untracked noise. Recommend outside the vault, or a
    named `sessions/` sibling, and say whether it is kept (RT-01's durable fuzzy record would need
    it kept).
  - Preflight "not already ingested (`git log --grep`)". Grep for what pattern, scoped to which
    paths?
* **What-If Scenarios:**
  - **RT-14 (Low).** Session 7 is ingested, rolled back, then re-extracted. `git log --grep
    'ingest session 007'` still finds the original commit, so the skill refuses. In a repository
    with two vaults, vault B's session 7 blocks vault A's. Conversely the library itself does not
    stop a second ingest of the same session with freshly invented ids, which duplicates canon.
  - **RT-17 (Low).** A party observation that leaks a withheld name gives LV-CHK-005 `warn`. It is
    canonical, the advisory goes only into `IngestResult`, and so it survives only in the agent's
    report, which is not durable.
* **Points for Improvement:**
  - RT-14: the preflight looks for an un-reverted lore-keeper commit for that session that touches
    this vault's paths: `git log --grep ... -- <vault>/events`, minus those named in a `Revert`
    commit's body (`This reverts commit <sha>`).
  - RT-17: the report section must list advisories by event id. Resolve may also choose to keep a
    per-session report file beside the session log. It would not be committed by `commit_session`
    (scope), so this is skill-level only.
  - Add to the skill's limits: "write `world_time` on every event that cites a character; never use
    an exempt role (`mentioned`, `memory`, …) to avoid a conflict". This is a backstop to RT-02,
    not a replacement.

## §5.7 Tests Analysis (the lead's specific ask)

* **Clarifying Questions:**
  - Does every git test (including "not in a work tree → `GitError`" and the AST/argv tests) use
    the isolation fixture, or only those that `git init`?
* **What-If Scenarios (RT-05, High):**
  - **(a) No ceiling.** The "not in a work tree" case calls `git_ops` on a plain `tmp_path`
    directory. If `tmp_path` lies inside any repository, git walks up and finds it. That happens with
    `pytest --basetemp=.tmp`, `TMPDIR` inside the checkout, or a CI runner whose temp dir is in its
    workspace. Then `rev-parse --show-toplevel` returns *this repository*. A buggy
    `commit_session` under test would then commit into LoreVault. The draft's guard ("the repo's
    top level is under `tmp_path`") runs only where a repo was initialised.
  - **(b) Incomplete scrub.** The fixture removes `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` and
    `GIT_OBJECT_DIRECTORY`. Inside a hook of this repository, git also exports `GIT_COMMON_DIR`
    (in a worktree), `GIT_PREFIX`, `GIT_CONFIG_PARAMETERS` / `GIT_CONFIG_COUNT` (any `-c` the outer
    command used, which would re-inject config the fixture means to drop),
    `GIT_ALTERNATE_OBJECT_DIRECTORIES` and `GIT_NAMESPACE`.
  - **(c) Remote.** The temp repos have no remote, so a stray push would fail locally. Nothing
    asserts that, though, and nothing asserts the global config the fixture writes has no
    `url.*.insteadOf` or `remote.*`.
  - **(d) Recorder completeness.** The argv recorder proves "no remote subcommand" only for calls
    that go through the patched function. A `from subprocess import run`, `Popen`, `os.system`,
    `os.exec*`, `os.spawn*` or `os.popen` in `git_ops.py` escapes it, and the AST test as drafted
    checks only the import list and `shell=True`.
* **Points for Improvement:**
  - The fixture (autouse for the whole `test_ingest.py`, not only the git tests):
    - deletes **every** environment variable whose name starts with `GIT_`, then sets its own
      (`GIT_CONFIG_GLOBAL`, `GIT_CONFIG_NOSYSTEM=1`);
    - sets `GIT_CEILING_DIRECTORIES` to `tmp_path`'s parent;
    - sets `HOME` and `XDG_CONFIG_HOME` to temp dirs.
  - The recorder wraps the one launch point `git_ops` uses. On **every** call it asserts:
    - the `-C` argument is under `tmp_path`;
    - the subcommand is in D19.

    So the guard covers the no-repo tests too.
  - The AST test forbids, in both modules, any name from `subprocess` other than `run` (git_ops)
    and any of `os.system`, `os.popen`, `os.exec*`, `os.spawn*`, `os.posix_spawn*` and `pty`.
  - After each git test, assert `git -C <tmp repo> remote` prints nothing. Also assert that this
    repository's `HEAD` and `git status --porcelain` are unchanged across the session (a
    session-scoped fixture records them read-only at start and compares at end, without ever
    writing).
  - The suite runs through the heavy-job lease (already stated); keep "exit 75 is busy, never a
    verdict".

## §5.8-§5.9 Blast Radius and Release Gate Analysis

* **Clarifying Questions:**
  - New ledger nodes: `vault_git_ops` "no internal deps". If RT-06/RT-13 add nothing internal,
    that stands. `lore_keeper_skill` depends on both; also on `vault_checks` (the report reads
    `Conflict`)? Resolve should register it through `hyper_ledger.py`, not by hand.
* **What-If Scenarios:**
  - The impact output was re-run and matches §5.8. The code graph is `stale_index`, so any
    consumer of `Conflict` outside `src/` and `tests/` would not show. `grep` found
    `missions/v030/SPEC.md:296`, `tests/test_checks.py:392-396` and `checks.py:32,70` as the only
    places the rule-id pattern is pinned (RT-10b).
  - Gate step 0 (v0.3.0 tagged, which needs v0.2.0) makes v0.4.0's release wait on two owed gates.
    That is consistent with the base note, but nothing in §5.10 schedules them. The lead orders it.
* **Points for Improvement:**
  - The gate should add the RT-05 isolation assertion (this repository's `HEAD` unchanged by
    the suite) as an explicit check line.
  - No new dependency: confirmed (`ingest.py`, `git_ops.py` import lists are stdlib plus `yaml`).
    The `git` binary is a system tool, so no licence check is owed. The proof should record `git
    --version` anyway, because RT-06's `GIT_NO_LAZY_FETCH` needs git >= 2.45 and older versions
    ignore it harmlessly.

## §6-§8 Negative Constraints, Risks, Success Metrics Analysis

* **Clarifying Questions:**
  - "DO NOT overwrite or modify an existing event file". Is this enforced anywhere but `O_EXCL`?
    Today `commit_session` can commit such a change (RT-04).
  - Risk row "The agent inflates confidence" says the gate "still needs resolved mentions and a
    clean delta". The clean delta is itself agent-steerable (RT-02).
* **What-If Scenarios:**
  - The success metric "the recorded-argv test shows zero remote subcommands" can pass while a
    lazy fetch happens (RT-06b) or a launch bypasses the recorder (RT-05d).
* **Points for Improvement:**
  - Add risk rows for RT-01 (wrong fuzzy link, undetectable), RT-03 (rollback newest-first only)
    and RT-12 (short-form quarantine rate).
  - Add the negative constraint "DO NOT commit a deletion or a modification under `events/`"
    (RT-04).

---

## For resolve

- **Blocks the build until ruled:**
  - RT-01 (the Q2 ruling);
  - RT-02 (the gate condition);
  - RT-03 and RT-04 (the git contract);
  - RT-05 (test isolation, the lead's ask).
- **Medium:** each needs a one-line ruling. Most fixes are additive inside the slices already
  planned:
  - 02-ingest-gate takes RT-07, RT-08, RT-09 and RT-10;
  - 03-git-ops takes RT-06 and RT-11;
  - 04-lore-keeper-skill takes RT-12.
- **Low:** fold into the slice that owns the code, or defer with a note.
- No CANON or `user-decision` lore is contradicted. No supersede is proposed.

Next stage: `/hyper-resolve` (spec.resolve).

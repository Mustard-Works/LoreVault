---
id: OPR.99.0.4.3
slice: 03-git-ops
mission: v040
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Create src/lorevault/git_ops.py with GitError, a preflighted commit_session of only the session's new event files and queue, newest-first rollback_session, dirty_paths and ingested_sessions through one isolated, timed, transport-disabled launch point, and prove no test reaches this repository or a remote."
depends_on: [OPR.99.0.4.2]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: vault_git_ops
parent: lorevault
hacf_touches: [src/lorevault/git_ops.py, tests/test_ingest.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_ingest.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Git operations

## Intent

Create `src/lorevault/git_ops.py` with `GitError`, `commit_session` (a preflighted commit of only the session's new event files and queue), newest-first `rollback_session`, `dirty_paths` and `ingested_sessions`, all through one isolated, timed, transport-disabled launch point, and prove in `tests/test_ingest.py` that no test can reach this repository or a remote.

## Covers

US10, US11, US12

## 1. The Confidence Mandate

**Score: 9/10.** The contract is fixed by these sections of the mission spec:
- §2: D15-D20 and D23;
- §5.5: signatures, the preflight, `ingested_sessions`, the rollback guard order;
- §5.7: the isolation fixture, recorder, AST and session guard;
- §5.12: R75, R78, R81-R83, R85-R87.

The handoff fixes the two git signatures and the message. `git commit --only` on an unborn `HEAD`
is part of US10; if the host's git refuses it, that is a finding for the lead, not a workaround.

## Mini-requirements

1. **`_run` (D18).** The only launch point: `subprocess.run([git, "-c", "protocol.allow=never",
   "--literal-pathspecs", "-C", dir, sub, ...], stdin=DEVNULL, capture_output=True, check=False,
   timeout=120, env=...)`; the env drops the eight repository-locating `GIT_*` names and sets
   `GIT_TERMINAL_PROMPT=0`, `GIT_NO_LAZY_FETCH=1`, `LC_ALL=C`. Non-zero exit or timeout →
   `GitError(argv, returncode, stderr)`.
2. **US10, `commit_session`.** Argument checks; top level and vault-relative paths (D23); the
   `--ignored` porcelain preflight accepting only `??` direct `events/*.yaml` and `??`/` M`
   `quarantine/queue.md`; count = `canonical + quarantined`; `add --` and `commit --only -m <msg> --`
   on the listed paths; return `rev-parse --verify HEAD`.
3. **US11, `ingested_sessions` and `rollback_session`.** The log parse of §5.5; the D17 guards in
   §5.5's order; `revert --no-edit <full sha>`; `revert --abort` on failure or timeout when a revert
   is in progress.
4. **`dirty_paths`.** As §5.5.
5. **US12, the tests.** The autouse isolation fixture, the recorder on `subprocess.run`, `git remote`
   empty after each git test, the read-only session guard, and the AST test (§5.7).

## 3. Implementation Plan (Task List)

- [x] Task 1: `GitError`, `_git()` (`shutil.which`), `_env()`, `_run`, `_toplevel_and_rel`.
- [x] Task 2: `dirty_paths` and the preflight parser (NUL-separated porcelain v1).
- [x] Task 3: `commit_session`.
- [x] Task 4: `ingested_sessions` and `rollback_session`.
- [x] Task 5: In `tests/test_ingest.py`: the autouse fixture, recorder, session guard, a temp-repo
  helper, T5, T6, T7.
- [x] Task 6: `hyper_ledger.py ensure-node vault_git_ops` (Atomic, parent `lorevault`, no internal
  deps).
- [ ] Task 7: Run `pytest tests/test_ingest.py -q` through the lease; record `git --version`. (deferred by the lead's ruling: host lanes held to 2027-01-04; not run. `git --version` = 2.53.0)

## 4. The Negative Space (Constraints)

- **DO NOT** run any subcommand outside D19, any remote operation, or any launch path but `_run`.
- **DO NOT** use `shell=True`, `--no-verify`, `--no-gpg-sign`, `-c user.*`, `add -A` or `add .`.
- **DO NOT** reset, rebase, amend, update refs or force anything.
- **DO NOT** run a test git command against this repository or outside `tmp_path`, except the
  session guard's two read-only commands.
- **DO NOT** add a remote to any test repository.

## Proof contract

- [ ] US10: the handoff-acceptance-2 commit (exact message, scoped paths, staged file elsewhere untouched, 40-hex sha = `HEAD`), each listed refusal raises with nothing staged, and unborn `HEAD`, top-level vault and symlinked vault work.
- [ ] US11: the handoff-acceptance-3 revert (history kept, tracked files restored); sessions 7 and 8 roll back only newest first; each listed refusal changes nothing; a conflicting revert aborts.
- [ ] US12: the recorder passes on every call; `GIT_DIR` elsewhere still commits into the vault's repo; `git remote` is empty after each test; the session guard shows this repository unchanged; the AST test passes.
- [ ] A rejecting `pre-commit` hook and a timeout each raise `GitError`.
- [ ] `pytest tests/test_ingest.py -q` exits 0 with zero skips via the lease; `git --version` recorded.

## Source material

- `missions/v040/SPEC.md` §2 (D15-D20, D23), §5.5, §5.7, §5.12 (R75, R78, R81-R83, R85-R87).
- `docs/handoff/v0.4.0.md` ("Git Operations", acceptance 2 and 3).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.4.2 (slice 02), for ordering on the shared test file only; no code dependency.

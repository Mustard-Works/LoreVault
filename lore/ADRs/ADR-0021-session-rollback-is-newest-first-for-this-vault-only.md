**Context.** RT-03 (reproduced): reverting a non-tip session conflicts on `quarantine/queue.md`, and a non-tip revert that applies removes canon later events were gated against. RT-11: the guard did not check which paths a commit touches.

**Decision.** `rollback_session` reverts only the newest entry of `ingested_sessions(vault)` (un-reverted lore-keeper commits touching this vault's paths), with one parent, whose diff lists only this vault's `events/*.yaml` and `queue.md`; otherwise `GitError` naming the newer sessions. A failed revert is aborted. After a rollback the caller recompiles and runs `run_all_checks`.

**Consequences.** Rolling back an older session is an explicit newest-first procedure, never a half-applied revert. `ingested_sessions` also serves as the skill's re-ingest check. Source: mission v040 §2 D17, §5.5, §5.12 R75, R82, R85; deviation V6.

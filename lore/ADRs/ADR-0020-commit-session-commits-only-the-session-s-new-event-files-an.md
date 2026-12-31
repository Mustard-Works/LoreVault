**Context.** RT-04 (reproduced): `git add -A -- events` stages deletions and edits of existing event files, so a session commit could delete canon under the agent's name. RT-15: an ignored path silently drops files.

**Decision.** Before staging, `commit_session` reads `git status --porcelain=v1 -z --untracked-files=all --ignored` over the vault's `events/` and `quarantine/queue.md`. It proceeds only if every entry is a new direct `events/*.yaml` or a new or modified `queue.md`, and the new-file count equals `canonical_count + quarantined_count`; otherwise `GitError` with nothing staged. It stages and commits the listed paths explicitly (`commit --only`).

**Consequences.** "Never modify an existing event file" is enforced at the layer that commits. A DM's stray edits block the commit rather than ride in it. Source: mission v040 §5.5, §5.12 R83; deviation V5.

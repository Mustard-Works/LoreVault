---
id: OPR.99.0.4.5
slice: 05-ingest-docs
mission: v040
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Write docs/ingest.md as the ingest and git contract, note the LV-ING namespace in docs/checks.md, export the public API, and update the README, roadmap, CHANGELOG, Living Master Plan and the package version to 0.4.0, recording every deviation from the handoff."
depends_on: [OPR.99.0.4.4]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: release_docs
parent: null
hacf_touches: [docs/ingest.md, docs/checks.md, src/lorevault/__init__.py, pyproject.toml, tests/test_package.py, CHANGELOG.md, README.md, docs/ROADMAP.md, docs/Living_Master_Plan.md]
hacf_oracle: [[python3, "-m", pytest, tests/test_package.py, tests/test_ingest.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Ingest docs and version 0.4.0

## Intent

Write `docs/ingest.md` as the ingest and git contract, note the `LV-ING-*` namespace in `docs/checks.md`, export the public API, and update the README, roadmap, CHANGELOG, Living Master Plan and the package version to 0.4.0, recording every deviation from the handoff.

## Covers

US16

## 1. The Confidence Mandate

**Score: 9/10.** Content is fixed by the mission (§2 D1-D23, §5.2-§5.5, §5.11, §5.12). The one
ordering constraint: this slice builds only after v0.3.0 slice 05 has landed on this branch's base
(it writes `docs/checks.md`, the version and the CHANGELOG first). If it has not, stop and tell the
lead.

## Mini-requirements

1. **`docs/ingest.md`.** D1-D23; the resolver and the meaning of `candidates` by `reason`; the gate's
   five conditions and the `LV-ING-001`..`004` table with summaries; why a delta entry can name
   another edge; the git contract, newest-first rollback, recompile after rollback; Git required;
   the `quarantine/*.lock` ignore line; determinism per Python version; hooks run as configured;
   §5.11.
2. **`docs/checks.md`.** One note: `Conflict` accepts `LV-ING-00[1-9]`; `run_all_checks` never
   emits them; queue consumers (v0.5.0) will see them.
3. **Exports.** `__init__.py` exports `resolve_entity`, `ingest_session`, `load_candidates`,
   `Resolution`, `IngestResult`, `commit_session`, `rollback_session`, `dirty_paths`,
   `ingested_sessions`, `GitError`; `__version__ = "0.4.0"`; `pyproject.toml` and
   `tests/test_package.py` to 0.4.0.
4. **Release docs.** README feature and roadmap lines (Git required for `git_ops`), `docs/ROADMAP.md`,
   `CHANGELOG.md` `## [0.4.0]` (undated until slice 06), the Living Master Plan change log.

## 3. Implementation Plan (Task List)

- [x] Task 1: Confirm v0.3.0 slice 05 is on the base (`git log` for its commit); else stop.
- [x] Task 2: Write `docs/ingest.md` and the `docs/checks.md` note.
- [x] Task 3: Exports and version.
- [x] Task 4: README, ROADMAP, CHANGELOG, Living Master Plan.
- [ ] Task 5: Run the oracle through the lease.

## 4. The Negative Space (Constraints)

- **DO NOT** edit `docs/handoff/` (the working copy is `docs/Living_Master_Plan.md`).
- **DO NOT** date the CHANGELOG entry; slice 06 does.
- **DO NOT** add a home path, hostname or the handoff's published faction name.

## Proof contract

- [ ] US16: `docs/ingest.md` covers every item in mini-requirement 1, checked off section by section in the proof.
- [ ] `docs/checks.md` carries the namespace note.
- [ ] `import lorevault` exposes the ten new names and `__version__ == "0.4.0"`; `pytest tests/test_package.py tests/test_ingest.py -q` exits 0 via the lease.

## Source material

- `missions/v040/SPEC.md` §2, §5.2-§5.5, §5.11, §5.12.
- `missions/v030/slices/05-check-docs/SPEC.md` (the form).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.4.4 (slice 04), plus v0.3.0 slice 05 (`OPR.99.0.3.5`) landed on the base.

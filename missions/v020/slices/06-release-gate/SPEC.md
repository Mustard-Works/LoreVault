---
id: OPR.99.0.2.6
slice: 06-release-gate
mission: v020
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Prove v0.2.0 on its release commit with the mission's release gate (whole suite, fresh install, licences unchanged, privacy scans, data guard, README check, published-name grep) before the lead tags and pushes."
depends_on: [OPR.99.0.2.5]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: release_docs
parent: null
hacf_touches: [CHANGELOG.md]
hacf_oracle: [[python3, "-m", pytest, "-q"], [python3, ".agents/scripts/hyper_readme.py", check, "--release", v0.2.0], [python3, ".agents/scripts/hyper_scans.py", licences], [python3, ".agents/scripts/hyper_data.py", validate]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Release gate v0.2.0

## Intent

Prove v0.2.0 on its release commit with the mission §5.8 gate (whole suite, fresh install, licences unchanged, privacy scans, data guard, README check, published-name grep) before the lead tags and pushes.

## Covers

US9

## 1. The Confidence Mandate

**Score: 9/10.** Every gate item is a named command with an exit code (mission §5.8). Not affected
by Q1 or Q2, except that under Q2 = B there is no sample-vault change for item 5 to see. The gate
runs only after TJ's answers are in and any replan is built; it never runs on a provisional build
if TJ answered B.

## Mini-requirements

1. US9: on the release commit (CHANGELOG `## [0.2.0]` dated), items 1-7 of mission §5.8 each exit
   0 or find nothing, as written there.
2. The dependency set from `hyper_scans.py licences` equals v0.1.0's; the proof records it and the
   host's `sqlite3.sqlite_version` (R47).
3. `pytest tests/test_queries.py` exits 0 (handoff AC4).

## 3. Implementation Plan (Task List)

- [ ] Task 1: Date the CHANGELOG entry on the release commit.
- [ ] Task 2: Run gate items 1-7 in order; item 1 through the lease (exit 75 = busy, retry).
- [ ] Task 3: Record each command, exit code and the commit sha in the proof; hand the sha to the
  lead.

## 4. The Negative Space (Constraints)

- **DO NOT** tag or push: the lead does, under TJ's standing go, after this gate passes.
- **DO NOT** treat a lease-busy exit as a verdict.
- **DO NOT** change code or tests here; a failure goes back to its slice.

## Proof contract

- [ ] Each of mission §5.8 items 1-7 is recorded with its command and exit code (or empty output) on the release commit's sha.
- [ ] The licence scan's dependency set is listed and equals v0.1.0's, with the host SQLite version beside it.
- [ ] `pytest tests/test_queries.py` exits 0 via the lease (AC4).

## Source material

- `missions/v020/SPEC.md` §5.7, §5.8, §5.10 R41, R47.
- `missions/v010/SPEC.md` §5.8 and R26 (the privacy-scan form).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.2.5 (slice 05: docs and version 0.2.0).

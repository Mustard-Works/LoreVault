---
id: OPR.99.0.3.6
slice: 06-release-gate
mission: v030
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Prove v0.3.0 on its release commit with the mission 5.8 gate (v0.2.0 tagged on an ancestor, whole suite, fresh install, licences unchanged, privacy scans, data guard, README check, published-name grep) before the lead tags and pushes."
depends_on: [OPR.99.0.3.5]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: release_docs
parent: null
hacf_touches: [CHANGELOG.md]
hacf_oracle: [[python3, "-m", pytest, "-q"], [python3, ".agents/scripts/hyper_readme.py", check, "--release", v0.3.0], [python3, ".agents/scripts/hyper_scans.py", licences], [python3, ".agents/scripts/hyper_data.py", validate]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Release gate v0.3.0

## Intent

Prove v0.3.0 on its release commit with the mission §5.8 gate (v0.2.0 tagged on an ancestor, whole suite, fresh install, licences unchanged, privacy scans, data guard, README check, published-name grep) before the lead tags and pushes.

## Covers

US10

## 1. The Confidence Mandate

**Score: 9/10.** Every gate item is a named command with an exit code (mission §5.8). Item 0 is a
hard precondition: today only `v0.1.0` is tagged, so this slice waits until v0.2.0's own slice 06
passes and the lead tags `v0.2.0`.

## Mini-requirements

1. **US10, the precondition.** `git merge-base --is-ancestor v0.2.0 HEAD` exits 0. If it does not,
   stop and report to the lead; run nothing else.
2. **US10, the gate.** On the release commit (with the CHANGELOG `## [0.3.0]` dated), items 1-7 of
   mission §5.8 each exit 0 or find nothing, as written there.
3. **Dependencies.** The dependency set from `hyper_scans.py licences` equals v0.2.0's, and the
   proof records it.
4. **Handoff acceptance 3.** `pytest tests/test_checks.py` exits 0.

## 3. Implementation Plan (Task List)

- [x] Task 1: Check item 0. If it fails, stop and report.
- [x] Task 2: Date the CHANGELOG entry on the release commit.
- [x] Task 3: Run gate items 1-7 in order. Run item 1 through the lease (exit 75 = busy, retry).
- [x] Task 4: Record each command, exit code and the commit sha in the proof, and hand the sha to
  the lead.

## 4. The Negative Space (Constraints)

- **DO NOT** tag or push. The lead does, under TJ's standing go, after this gate passes.
- **DO NOT** start before `v0.2.0` is tagged on an ancestor.
- **DO NOT** treat a lease-busy exit as a verdict.
- **DO NOT** change code or tests here. A failure goes back to its slice.

## Proof contract

- [ ] Item 0: `git merge-base --is-ancestor v0.2.0 HEAD` exits 0, recorded with the tag's sha.
- [ ] Items 1-7 of mission §5.8 are each recorded with the command and the exit code (or empty output), on the release commit's sha.
- [ ] The licence scan's dependency set is listed and equals v0.2.0's.
- [ ] `pytest tests/test_checks.py` exits 0 via the lease (handoff acceptance 3).

## Source material

- `missions/v030/SPEC.md` §5.7 and §5.8.
- `missions/v020/slices/06-release-gate/SPEC.md` and `missions/v010/SPEC.md` R26 (the form of the privacy scan).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.3.5 (slice 05: docs and version 0.3.0), plus v0.2.0's tag (`OPR.99.0.2.6` passed).

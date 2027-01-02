---
id: OPR.99.0.4.6
slice: 06-release-gate
mission: v040
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Prove v0.4.0 on its release commit with the mission 5.10 gate (v0.3.0 tagged on an ancestor, whole suite with zero ingest skips and the repository guard, fresh install, licences unchanged, privacy scans, data guard, README check, published-name grep) before the lead tags and pushes."
depends_on: [OPR.99.0.4.5]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executing
node_id: release_docs
parent: null
hacf_touches: [CHANGELOG.md]
hacf_oracle: [[python3, "-m", pytest, "-q"], [python3, ".agents/scripts/hyper_readme.py", check, "--release", v0.4.0], [python3, ".agents/scripts/hyper_scans.py", licences], [python3, ".agents/scripts/hyper_data.py", validate]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Release gate v0.4.0

## Intent

Prove v0.4.0 on its release commit with the mission §5.10 gate (v0.3.0 tagged on an ancestor, whole suite with zero ingest skips and the repository guard, fresh install, licences unchanged, privacy scans, data guard, README check, published-name grep) before the lead tags and pushes.

## Covers

US16

## 1. The Confidence Mandate

**Score: 9/10.** Every gate item is a named command with an exit code (mission §5.10). Item 0 is a
hard precondition: today only `v0.1.0` is tagged, so this slice waits for v0.2.0's and v0.3.0's
gates and tags.

## Mini-requirements

1. **US16, the precondition.** `git merge-base --is-ancestor v0.3.0 HEAD` exits 0. If not, stop and
   report to the lead; run nothing else.
2. **US16, the gate.** On the release commit (CHANGELOG `## [0.4.0]` dated), items 1-7 of mission
   §5.10 each exit 0 or find nothing, as written there.
3. **Dependencies.** The `hyper_scans.py licences` set equals v0.3.0's; `git --version` recorded.
4. **Handoff acceptance 4.** `pytest tests/test_ingest.py` exits 0 with zero skips.

## 3. Implementation Plan (Task List)

- [x] Task 1: Check item 0. If it fails, stop and report.
- [x] Task 2: Date the CHANGELOG entry on the release commit.
- [ ] Task 3: Run items 1-7 in order; item 1 through the lease (exit 75 = busy, retry).
- [ ] Task 4: Record each command, exit code and the commit sha in the proof; hand the sha to the
  lead.

## 4. The Negative Space (Constraints)

- **DO NOT** tag or push. The lead does, under TJ's standing go, after this gate passes.
- **DO NOT** start before `v0.3.0` is tagged on an ancestor.
- **DO NOT** treat a lease-busy exit as a verdict.
- **DO NOT** change code or tests here. A failure goes back to its slice.

## Proof contract

- [ ] Item 0: `git merge-base --is-ancestor v0.3.0 HEAD` exits 0, recorded with the tag's sha.
- [ ] Items 1-7 of mission §5.10 are each recorded with the command and exit code (or empty output), on the release commit's sha, including zero skips in `tests/test_ingest.py` and the session guard's result.
- [ ] The licence scan's dependency set equals v0.3.0's; `git --version` recorded.
- [ ] US16: `pytest tests/test_ingest.py` exits 0 via the lease (handoff acceptance 4).

## Source material

- `missions/v040/SPEC.md` §5.10.
- `missions/v030/slices/06-release-gate/SPEC.md` (the form).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.4.5 (slice 05), plus v0.3.0's tag (`OPR.99.0.3.6` passed).

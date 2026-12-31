---
id: OPR.99.0.2.5
slice: 05-read-docs
mission: v020
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Write docs/queries.md as the read-side contract and update the README, roadmap, CHANGELOG, Living Master Plan and the package version to 0.2.0, recording every deviation from the handoff."
depends_on: [OPR.99.0.2.4]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: release_docs
parent: null
hacf_touches: [docs/queries.md, README.md, docs/ROADMAP.md, CHANGELOG.md, docs/Living_Master_Plan.md, pyproject.toml, src/lorevault/__init__.py, tests/test_package.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_package.py, "-q"], [python3, ".agents/scripts/hyper_readme.py", check]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Read-side docs and version 0.2.0

## Intent

Write `docs/queries.md` as the read-side contract and update the README, roadmap, CHANGELOG, Living Master Plan and the package version to 0.2.0, recording every deviation from the handoff.

## Covers

US9

## 1. The Confidence Mandate

**Score: 9/10.** Content is fixed by mission §2, §5.4, §5.5, §5.9 and §5.10, including TJ's
Q1 = A and Q2 = A (12-31, R49): the docs describe the dm canon view and the `about` linkage.

## Mini-requirements

1. US9: `docs/queries.md` exists. Its first screen states that status has no session axis (D4,
   R42) and that the firewall is not authorization (R37). It also holds: the three signatures and
   argument rules; the observer and canon row keys (§5.4); `null` dm fields mean "no dm observation
   visible" (R45); the event fields every observer sees and the authoring rule (R28);
   `as_of_session` meaning (R32); entity history as current belief (R39) (TJ: Q2 = A); exact-match
   observers, no inheritance from `party`, `"DM"`/`"gm"` are ordinary observers, and `retracted`
   hidden deliberately (R46); the SQLite 3.25 floor and factory handling (R33, R35).
2. `CHANGELOG.md` `## [0.2.0]` lists the features and the deviations V1-V6 and R25; the R25 line
   says "the handoff's published-setting faction name" and does not name it (R41).
3. `README.md` feature section and roadmap lines, `docs/ROADMAP.md` and `docs/Living_Master_Plan.md`
   (change log and Step 4 note; the handoff copy untouched) describe v0.2.0.
4. Version 0.2.0 everywhere: `pyproject.toml`, `src/lorevault/__init__.py` `__version__`, and
   `tests/test_package.py`'s expected value; after `pip install -e .`,
   `importlib.metadata.version("lorevault") == "0.2.0"`.

## 3. Implementation Plan (Task List)

- [x] Task 1: Write `docs/queries.md` per requirement 1.
- [x] Task 2: `CHANGELOG.md` `## [0.2.0]` (undated until the release commit, as v0.1.0 did).
- [x] Task 3: README, ROADMAP, Living Master Plan lines.
- [x] Task 4: The three version edits; reinstall editable; run `tests/test_package.py` through the
  lease. (Edits done. Reinstall and test run NOT done: host lanes held to 01-04, lead's note; pending.)
- [x] Task 5: `git grep -n -i zhentarim -- src tests README.md CHANGELOG.md docs/queries.md
  docs/schema.md docs/ROADMAP.md` finds nothing.

## 4. The Negative Space (Constraints)

- **DO NOT** edit `docs/handoff/`.
- **DO NOT** name any published setting in any of these files.
- **DO NOT** put home paths, hostnames or the lease command in tracked files.
- **DO NOT** change code beyond the version string.
- **DO NOT** tag or push (the lead, after slice 06).

## Proof contract

- [ ] `docs/queries.md` exists and each item of requirement 1 is found in it by a recorded `grep -n` per item.
- [ ] `pytest tests/test_package.py` exits 0 via the lease after an editable reinstall, with `__version__ == "0.2.0"`.
- [ ] The R41 `git grep` finds nothing.
- [ ] `git diff --stat docs/handoff/` is empty.

## Source material

- `missions/v020/SPEC.md` §2, §5.4, §5.5, §5.8 item 7, §5.9, §5.10.
- `missions/v010/SPEC.md` §5.7 (README and CHANGELOG conventions), §5.10 R23.

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.2.4 (slice 04: all three functions, so the docs describe what was built).

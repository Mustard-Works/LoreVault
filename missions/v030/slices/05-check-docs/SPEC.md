---
id: OPR.99.0.3.5
slice: 05-check-docs
mission: v030
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Write docs/checks.md as the rule, queue and delta-gate contract, export the public API, and update the README, roadmap, CHANGELOG, Living Master Plan and the package version to 0.3.0, recording every deviation from the handoff."
depends_on: [OPR.99.0.3.3, OPR.99.0.3.4]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: audit_failed
node_id: release_docs
parent: null
hacf_touches: [docs/checks.md, src/lorevault/__init__.py, pyproject.toml, tests/test_package.py, CHANGELOG.md, README.md, docs/ROADMAP.md, docs/Living_Master_Plan.md]
hacf_oracle: [[python3, "-m", pytest, tests/test_package.py, tests/test_checks.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Check docs and version 0.3.0

## Intent

Write `docs/checks.md` as the rule, queue and delta-gate contract, export the public API, and update the README, roadmap, CHANGELOG, Living Master Plan and the package version to 0.3.0, recording every deviation from the handoff.

## Covers

US10

## 1. The Confidence Mandate

**Score: 9/10.** The content is fixed by these sections of the mission spec:
- §1: rule 7 coverage;
- §2: D1-D14;
- §5.4: the rule contract;
- §5.5: the queue contract;
- §5.7: the delta gate and the writer guidance;
- §5.9 and §5.10.

## Mini-requirements

1. **US10, `docs/checks.md` exists.** It states:
   - the three signatures;
   - the §5.4 rule table, with the summary templates and the edge `event_id` names per rule;
   - the live-edge definition (R50);
   - D2's invisibility of edges without `world_time`;
   - as the first 003 note, that an ownership without `world_end` is a single instant
     (R51);
   - that exemption statuses are timeless and only `type: item` is checked (R64);
   - the Q1 = B `info`, and the writer guidance for v0.4.0 (R57);
   - D8's PC case, the secret-alias limit and full-term matching (R59, R61);
   - D9's same-session pair;
   - that `provisional` is a reserved prefix (R65);
   - the §5.5 queue format as an add-only contract, with retention (R67);
   - that the queue is DM-only;
   - the delta gate, word for word from §5.7 (R52);
   - the rule-7 coverage;
   - D11's `text_factory` limit.
2. **`src/lorevault/__init__.py`** exports `Conflict`, `run_all_checks` and
   `append_quarantine_queue`.
3. **`CHANGELOG.md`.** `## [0.3.0]` lists the features and deviations V1-V11. It does not name the
   published setting (R25).
4. **The release docs.** The `README.md` feature section and roadmap lines, `docs/ROADMAP.md`, and
   `docs/Living_Master_Plan.md` (its change log and Step 6 note; the handoff copy is untouched)
   describe v0.3.0.
5. **Version 0.3.0** in `pyproject.toml`, in `__version__`, and in `tests/test_package.py`'s
   expected value. After `pip install -e .`, `importlib.metadata.version("lorevault") == "0.3.0"`.

## 3. Implementation Plan (Task List)

- [x] Task 1: Write `docs/checks.md` per requirement 1.
- [x] Task 2: Add the `__init__` exports and set the versions in `__init__`, `pyproject.toml` and
  `tests/test_package.py`.
- [x] Task 3: Add `CHANGELOG.md` `## [0.3.0]`, undated until the release commit.
- [x] Task 4: Update the README, ROADMAP and Living Master Plan lines.
- [ ] Task 5: Reinstall editable, then run `tests/test_package.py` and `tests/test_checks.py`
  through the lease. Run `hyper_readme.py check` and record its result. It is expected to fail
  until slice 06 dates the CHANGELOG (v020 NOTES, slice 05), so it is not this slice's oracle;
  slice 06 runs it with `--release v0.3.0`.

## 4. The Negative Space (Constraints)

- **DO NOT** edit `docs/handoff/`, `docs/schema.md` or `docs/queries.md`.
- **DO NOT** name the handoff's published-setting faction anywhere (R25).
- **DO NOT** put a home path or hostname in any file.
- **DO NOT** change code behaviour here beyond the exports and the version.

## Proof contract

- [ ] `docs/checks.md` contains each item of requirement 1. The proof lists each with its heading or line, and the delta-gate sentence matches mission §5.7 verbatim.
- [ ] `pytest tests/test_package.py tests/test_checks.py` exits 0 via the lease, and `importlib.metadata.version("lorevault") == "0.3.0"`.
- [ ] `git grep -n -i zhentarim -- CHANGELOG.md README.md docs/checks.md` finds nothing, and the `hyper_readme.py check` output is recorded. A failure caused only by the undated `## [0.3.0]` is expected; any other failure is fixed here.

## Source material

- `missions/v030/SPEC.md` §1, §2, §5.4, §5.5, §5.7, §5.9, §5.10.
- `docs/queries.md` (the shape of a contract doc) and `missions/v020/slices/05-read-docs/SPEC.md`.

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.3.3 and OPR.99.0.3.4 (slices 03 and 04: the behaviour documented must exist).

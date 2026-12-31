---
id: OPR.99.0.3.3
slice: 03-epistemic-guard
mission: v030
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Implement LV-CHK-005 (D8 withheld-name leaks and D9 uncited first mentions for exact party and public observers) and pin the sample vault's exact five-conflict list."
depends_on: [OPR.99.0.3.2]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: vault_checks
parent: lorevault
hacf_touches: [src/lorevault/checks.py, tests/test_checks.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_checks.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Epistemic guard LV-CHK-005 and the pinned sample-vault list

## Intent

Implement LV-CHK-005 (D8 withheld-name leaks and D9 uncited first mentions, for the exact observers `party` and `public`) and pin the sample vault's exact five-conflict list.

## Covers

US5, US8

## 1. The Confidence Mandate

**Score: 9/10.** The contract is fixed by these sections of the mission spec:
- §2: D8 and D9;
- §5.4: the 005 row;
- §5.6: T5 and T9;
- §5.10: R59, R60 and R61.

Resolve derived T9 by hand from the sample vault's records after R50, R57 and R59. The build
asserts it as written. A different list is a finding for the lead, not a reason to edit the test.

## Mini-requirements

1. **US5, D8.** For a live edge E and an observation O on it, with `observer` exactly `party` or
   `public` and `known_from_session` k:
   - **Candidates.** The entities incident on E, plus the `about` of E's `dm` observations.
   - **Withheld.** A candidate is withheld when the observer has no observation on a live edge
     that cites it in `about` at `known_from_session <= k`. O's own `about` counts.
   - **Matching.** `str.casefold` on both sides. The pattern is
     `(?<!\w)` + `re.escape(term)` + `(?!\w)`, over the name, then the aliases in order. Only full
     terms match.
   - **Fires.** One `warn` per (O, entity), with the §5.4 template naming the first matching term.
2. **US5, D9.** For each Z in O's `about`, a `warn` fires when:
   - the same observer has no observation with a strictly lower `known_from_session` on a live
     edge whose `about` lists Z;
   - **and** E has no incidence `(Z, "introduced")`.

   The summary is the §5.4 template.
3. **US5, the edge cases.**
   - `"Vancekin"` does not match `Vance`.
   - A name with a non-word edge matches at that edge.
   - A partial name does not match.
   - A PC never cited fires; once cited earlier, it does not.
   - A same-session pair on different edges both warn.
   - A `faction:` observer never fires.
4. **US8.** `run_all_checks` on the compiled sample vault returns exactly the five conflicts of
   mission §5.6 T9, with every field equal, summaries included, in that order. None is
   `quarantine`.

## 3. Implementation Plan (Task List)

- [ ] Task 1: Index the citations: (observer, entity) → the sorted `known_from_session` values from
  live edges' observations.
- [ ] Task 2: `_chk_005`: the D8 pass and the D9 pass, one compiled pattern per term.
- [ ] Task 3: T5, covering every US5 case.
- [ ] Task 4: T9: compile `tests/fixtures/sample_vault` into `tmp_path`, then assert the whole
  five-item list.
- [ ] Task 5: Run `tests/test_checks.py` and the whole suite through the lease. Record the
  sample-vault warning count (4) and the `info` count (1) in the proof (mission §7).

## 4. The Negative Space (Constraints)

- **DO NOT** match observers by prefix or hierarchy, or treat `pc:` ids as `party`.
- **DO NOT** use `\b`, partial or fuzzy matching, or alias resolution.
- **DO NOT** edit the sample vault, or change T9 to match a different build result.
- **DO NOT** count citations from superseded or non-canonical edges.

## Proof contract

- [ ] `pytest tests/test_checks.py` exits 0 via the lease, with T5 covering every US5 case, including the PC line and the non-word edge.
- [ ] T9 asserts the exact five-item list of mission §5.6, summaries included, and passes. The proof records 4 `warn`, 1 `info` and 0 `quarantine`.
- [ ] The whole suite exits 0 via the lease.

## Source material

- `missions/v030/SPEC.md` §2 (D8, D9), §5.4, §5.6 (T5, T9), §5.10 (R59-R61).
- `tests/fixtures/sample_vault/` (read only).
- `docs/handoff/v0.3.0.md` (LV-CHK-005).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.3.2 (slice 02: T9 needs 001's Q1 = B `info` and 003 to be silent).

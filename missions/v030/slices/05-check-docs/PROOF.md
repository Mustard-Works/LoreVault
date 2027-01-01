# PROOF - OPR.99.0.3.5 Check docs and version 0.3.0

> A slice is not done until this file maps every `## Proof contract` item of its SPEC.md to
> evidence under `proof/`. Add each C1 artifact with `hyper_spec.py proof`, which writes the
> artifact's header and lists it under "Artifacts"; never place evidence by hand.

## What this proves

Item 1 - `docs/checks.md` holds every item of requirement 1 (line numbers at the build commit):
- three signatures: "The three signatures" (l.17); rule table with templates and `event_id`/`entity_id`: "The rule table" (l.59), the closed cycle form `supersedes cycle: evt:a -> evt:b -> evt:a` at l.72 (audit 301);
- live-edge definition (R50): "Terms" (l.42); edges without `world_time` invisible (D2): l.91;
- ownership without `world_end` is a single instant (R51): l.112; exemption statuses timeless, only `type: item` checked (R64): l.105;
- Q1 = B `info` and the v0.4.0 writer guidance (R57): l.97 and l.102;
- D8 PC case, secret-alias limit, full-term matching (R59, R61): "005" section, l.133-155; D9 same-session pair: the 005 section;
- `provisional` reserved prefix (R65): l.161;
- queue format as an add-only contract with retention (R67): "Format (an add-only contract)" (l.214) and "Retention" (l.254); queue is DM-only: l.186-190;
- rule-7 coverage: "Rule 7 coverage" (l.166); D11 `text_factory` limit: "Limits" (l.258);
- delta gate: "The delta gate" (l.173); its quoted sentence is §5.7's words, re-wrapped (two lines), no word changed.

Item 2 - UNVERIFIED (lease run pending): `pytest tests/test_package.py tests/test_checks.py` has not returned; the lease job `lorevault-v030-05` was queued behind busy lanes. `importlib.metadata.version("lorevault")` read `0.3.0` after `uv pip install -e .` (exit 0), and `lorevault.__version__` read `0.3.0`.

Item 3 - `git grep -n -i zhentarim -- CHANGELOG.md README.md docs/checks.md` exits 1 (nothing found); `docs/checks.md` was untracked then, so the same case-insensitive search was run with plain `grep` on it, exit 1. `python3 .agents/scripts/hyper_readme.py check` exits 1 with exactly one failure, the expected one: `docs/ROADMAP.md:7: v0.3.0: v0.3.0 is not a released version in CHANGELOG.md` (the `## [0.3.0]` is undated until slice 06). A second failure on the first run (`README.md:16`, the pitch ended before the Built list's v0.3.0) was fixed here with a v0.3.0 pitch bullet.

## Artifacts

- proof/05-qa.md - qa PASS: PASS-PENDING-TESTS: read audit of e524d6f..d4a274b, all six iteration-1 items fixed, no regression; pytest lease and ruff UNVERIFIED, owed at slice 06

## Residue / caveats

- tests: not run. The lease job was queued for over 20 minutes with no start; per the lead's note the result is "pending, at slice 06". Task 5 stays open for the pytest run; the install, the version read and the readme check are done.
- Privacy: the privacy grep over the added lines for home paths, the username and lease tool names exits 1 (nothing found); `docs/checks.md` checked with plain `grep` the same way, exit 1.
- Licences: dependency set unchanged (no package added or changed), so no new licence check.
- Deviation: the slice 01 proof redaction is its own commit (1830519), as the lead asked.
- ruff: not run here.
- Deviation (fix round 1, lead ruling): `hacf_touches` is widened to include `tests/test_compiler.py`, only to update the pinned `__all__` in `test_signature_is_exact` to the nine exported names (same fix as v0.2.0's 703da56).
- Fix round 1 (audit FAIL iteration 1): `docs/checks.md` Conflict signature now has `summary` before `entity_id: str | None = None`; the exemption-statuses bullet moved from 002 to 003; the corrupt-queue list names the unclosed block; the Conflict constructor's non-`str` `ValueError` is stated; the new-file mode reads "created with mode `0600`, subject to the process umask". The code is unchanged.
- Fix round 1 tests: UNVERIFIED, pending at slice 06. The lease job `lorevault-v030-05-fix` (tests/test_compiler.py, test_package.py, test_checks.py) stayed queued behind other rigs' jobs for 20 minutes and never started; `timeout` ended it with exit 124. That is not a verdict.
[What is not covered, and where it is tracked]

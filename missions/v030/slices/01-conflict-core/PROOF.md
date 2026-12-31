# PROOF - OPR.99.0.3.1 Conflict core and the structural rules

> A slice is not done until this file maps every `## Proof contract` item of its SPEC.md to
> evidence under `proof/`. Add each C1 artifact with `hyper_spec.py proof`, which writes the
> artifact's header and lists it under "Artifacts"; never place evidence by hand.

## What this proves

[Each Proof contract item, mapped to the artifact that demonstrates it]

## Artifacts

- proof/01-qa.md - qa PASS: PASS-PENDING-TESTS: read audit of 8647be3..21c43a2 plus python -I probe (T2/T4/T6/T10 expectations matched, 0 mismatches); pytest lease run and ruff UNVERIFIED, owed at release gate

## Residue / caveats

- tests: not run (host lanes held to 01-04); pending. Task 6 and the four proof-contract items
  that need `pytest` stay open until the suite runs through the lease, before the release gate.
- Checked by reading, `py_compile` and an import of `lorevault.checks` only.
- Licences: dependency set unchanged (`hyper_scans.py licences` exit 0, 6 safe: iniconfig,
  packaging, pluggy, pygments, pytest, pyyaml).
- ruff is not installed here, so the 100-column limit was checked by hand and `ruff format`
  was not run.

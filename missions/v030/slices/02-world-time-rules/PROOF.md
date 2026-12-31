# PROOF - OPR.99.0.3.2 World-time rules LV-CHK-001 and LV-CHK-003

> A slice is not done until this file maps every `## Proof contract` item of its SPEC.md to
> evidence under `proof/`. Add each C1 artifact with `hyper_spec.py proof`, which writes the
> artifact's header and lists it under "Artifacts"; never place evidence by hand.

## What this proves

[Each Proof contract item, mapped to the artifact that demonstrates it]

## Artifacts

- proof/02-qa.md - qa PASS: PASS-PENDING-TESTS: read audit of 696b0b6..93f96e9 plus python -I probe (30 T1/T3 functions, 32 cases, 0 mismatches); pytest lease run and ruff UNVERIFIED, owed at release gate

## Residue / caveats

- tests: not run (host lanes held to 01-04); pending. Task 4 and the three proof-contract items
  that need `pytest` stay open until the suite runs through the lease, before the release gate.
- Checked by reading, `py_compile` and an import of `lorevault.checks` only.
- Licences: no dependency or import added; the set is unchanged.
- ruff is not installed here, so the 100-column limit was checked by hand and `ruff format`
  was not run.

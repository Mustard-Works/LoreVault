# PROOF - OPR.99.0.4.1 The alias resolver

> A slice is not done until this file maps every `## Proof contract` item of its SPEC.md to
> evidence under `proof/`. Add each C1 artifact with `hyper_spec.py proof`, which writes the
> artifact's header and lists it under "Artifacts"; never place evidence by hand.

## What this proves

[Each Proof contract item, mapped to the artifact that demonstrates it]

## Artifacts

- proof/01-qa.md - qa PASS: PASS-PENDING-TESTS: read + own -I probe 64/64; pytest owed via lease

## Residue / caveats

- tests: not run (host lanes held to 01-04); pending. Task 5 and every proof-contract item that
  needs `pytest` stay open until the suite runs through the lease, before the release gate.
- Checked by reading, `py_compile` and an import of `lorevault.ingest` only. No resolver logic was
  executed.
- Licences: dependency set unchanged (`difflib`, `hashlib`, `sqlite3`, `unicodedata`,
  `dataclasses` and `typing` are stdlib; `lorevault.checks` is this project's own); no new
  package, so no licence check.
- ruff is not installed here, so the 100-column limit was checked by hand with awk and
  `ruff format` was not run.

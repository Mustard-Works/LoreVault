# PROOF - OPR.99.0.1.1 Scaffold and licence gate

> A slice is not done until this file maps every `## Proof contract` item of its SPEC.md to
> evidence under `proof/`. Add each C1 artifact with `hyper_spec.py proof`, which writes the
> artifact's header and lists it under "Artifacts"; never place evidence by hand.

## What this proves

[Each Proof contract item, mapped to the artifact that demonstrates it]

## Artifacts

- proof/01-licences.md - guard PASS: all 7 locked packages plus flit_core, vendored tomli and uv are on the narrow licence list, read before uv sync
- proof/02-qa.md - qa PASS: fresh-venv install and test_package pass via lease (job=audit-01-fresh rc=0); wheel METADATA License-Expression MIT; licence scan 6/6 safe

## Residue / caveats

[What is not covered, and where it is tracked]

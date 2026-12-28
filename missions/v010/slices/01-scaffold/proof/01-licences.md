---
slice: OPR.99.0.1.1
candidate_sha: 781c418dcff35d72a19e4f2ebe7bba4fd9c69184
artifact_type: guard
verdict: PASS
money_evidence: all 7 locked packages plus flit_core, vendored tomli and uv are
  on the narrow licence list, read before uv sync
---

# Licence records (Task 5, written before `uv sync` or any install)

Read 2026-12-28 from `https://pypi.org/pypi/<name>/<version>/json` (licence fields
`license_expression`, `license`, classifiers only); no package code was read. The lock was made
by `uv lock` (exit 0; it installs nothing). `grep -c colorama uv.lock` = 0.

| Package | Locked version | Licence | How read |
|---|---|---|---|
| pyyaml | 6.0.5 | MIT | PyPI JSON `license` field + MIT classifier |
| pytest | 9.2.0 | MIT | PyPI JSON `license_expression` |
| iniconfig | 2.3.1 | MIT | PyPI JSON `license_expression` |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | PyPI JSON `license_expression` |
| pluggy | 1.7.0 | MIT | PyPI JSON `license` field + MIT classifier |
| pygments | 2.21.1 | BSD-2-Clause | PyPI JSON `license_expression` |
| flit_core (build backend) | 4.2.0 | BSD-3-Clause | PyPI JSON `license_expression`; wheel file index and licence files only (`licenses/LICENSE` header: "BSD 3-clause license") |
| tomli (vendored in flit_core) | 1.2.3 | MIT | wheel's vendored `tomli-1.2.3.dist-info/METADATA` classifier + `LICENSE` header ("MIT License") |
| uv (host tool) | 0.13.8 | MIT OR Apache-2.0 | PyPI JSON `license_expression`; host environment and lock tool, not a dependency |
| lorevault (this project) | 0.1.0 | MIT | its own `LICENSE` |

Every entry is MIT, Apache-2.0, BSD-2-Clause or BSD-3-Clause, or an `OR` expression containing
one. Nothing is outside the narrow list. The lock holds 7 packages: iniconfig, lorevault,
packaging, pluggy, pygments, pytest, pyyaml.

---
id: OPR.99.0.1.1
slice: 01-scaffold
mission: v010
status: active
stage: wip
verified: "2026-12-28 against scaffold (hyper_scope slice create)"
created: "2026-12-28"
intent: "Create the installable lorevault package skeleton (MIT LICENSE, pyproject.toml on flit_core, .gitignore, __init__.py, a Linux+macOS uv.lock) with every dependency's licence read and recorded before anything is installed."
depends_on: []
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: package_scaffold
parent: lorevault
hacf_touches: [LICENSE, pyproject.toml, uv.lock, ".gitignore", README.md, src/lorevault/__init__.py, tests/test_package.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_package.py, "-q"], [python3, ".agents/scripts/hyper_scans.py", licences]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Scaffold and licence gate

## Intent

Create the installable `lorevault` package skeleton (MIT `LICENSE`, `pyproject.toml` on `flit_core`, `.gitignore`, `src/lorevault/__init__.py`, a Linux+macOS `uv.lock`) with every dependency's licence read and recorded before anything is installed.

## Covers

US1, US2, US3

## 1. The Confidence Mandate

**Score: 9/10.** Independent of TJ's open answers. Everything is fixed by mission §5.6 and the
step-A licence readings. The one residual risk is flit_core's handling of PEP 639 fields and the
src layout, which this slice verifies by building (not by reading flit's code); if it fails, stop
and report for replan.

## Mini-requirements

1. US1: `pip install -e ".[dev]"` exits 0 in a fresh venv; `lorevault.__version__ == "0.1.0" ==
   importlib.metadata.version("lorevault")`; the built wheel's METADATA carries
   `License-Expression: MIT` and the `LICENSE` file; every `src/lorevault/**/*.py` parses with
   `ast.parse(src, feature_version=(3, 11))`.
2. US2: `uv.lock` is committed and resolves only for Linux and macOS; every locked package,
   `flit_core` (with its vendored licence files) and uv are recorded in this slice's proof
   (name, version, licence, how read) before `uv sync`; each licence is MIT, Apache-2.0,
   BSD-2-Clause or BSD-3-Clause, or an `OR` expression containing one;
   `python3 .agents/scripts/hyper_scans.py licences` exits 0.
3. US3: `.gitignore`, outside the HACF managed block, ignores `lorevault.db*`, `*.db.tmp-*`,
   `dist/`, `build/`, `__pycache__/`, `.venv/`, `*.egg-info/`, `.pytest_cache/`;
   `git check-ignore lorevault.db lorevault.db.tmp-abc dist/x __pycache__/x` reports all four.

## 3. Implementation Plan (Task List)

- [ ] Task 1: Write `LICENSE`: the standard MIT text, `Copyright (c) 2026 Thomas J. L. Mustard Ph.D.`
- [ ] Task 2: Write `pyproject.toml` from `.agents/schemas/project-templates/pyproject.toml` (keep
  the ruff sections, `known-first-party = ["lorevault"]`) with mission §5.6's `[build-system]`
  (`flit_core>=3.12,<5`, `flit_core.buildapi`), `[project]` (MIT SPDX `license`,
  `license-files = ["LICENSE"]`, `readme = "README.md"`, `pyyaml>=6.0`, extra `dev = ["pytest>=8.0"]`)
  and `[tool.uv] environments` for linux and darwin. A one-line placeholder `README.md`
  (`# LoreVault`) is created if flit needs the readme file to build; slice 02 replaces it.
- [ ] Task 3: Write `src/lorevault/__init__.py` with a module docstring and `__version__ = "0.1.0"`
  only (slice 04 adds the exports). flit reads the version from `[project]`, so `__init__` holds
  no dynamic lookup.
- [ ] Task 4: Append the US3 patterns to `.gitignore` below the HACF block.
- [ ] Task 5: `uv lock` (installs nothing). For each package in `uv.lock`, at its exact version,
  read only `https://pypi.org/pypi/<name>/<version>/json` licence fields (or the wheel's PEP 658
  `.metadata`). Read `flit_core`'s licence and its vendored `*.dist-info` licence lines the same
  way (wheel file index plus licence files only). Record uv (the host tool) with the reason "host
  environment and lock tool, not a dependency". Write the records into this slice's proof.
  Anything outside the narrow list: stop, report to the lead (TJ's call).
- [ ] Task 6: `uv sync --extra dev`, then `python3 .agents/scripts/hyper_scans.py licences`
  against `.venv`; expect exit 0.
- [ ] Task 7: Write `tests/test_package.py`: version equality (`importlib.metadata`), and the `ast`
  3.11 guard over `src/lorevault/**/*.py` (found relative to the test file, not a home path).
- [ ] Task 8: Build a wheel (`uv build --wheel` or `pip wheel --no-deps`, into a temp dir) and
  confirm its METADATA has `License-Expression: MIT`, `License-File: LICENSE`, `Requires-Dist:
  pyyaml>=6.0` and `Requires-Python: >=3.11`. If flit rejects the fields or misses the src layout,
  stop and report (replan); do not switch backends.
- [ ] Task 9: In a fresh venv (temp dir), `pip install -e ".[dev]"` and run `tests/test_package.py`
  through the host's heavy-job queue (lease; command in the run record/brief; exit 75 = busy, retry).

## 4. The Negative Space (Constraints)

- **DO NOT** read any package's code before its licence is recorded as safe; read licence fields,
  LICENSE files and wheel file names only.
- **DO NOT** use setuptools, hatchling or any other backend; **DO NOT** add any dependency beyond
  `pyyaml>=6.0` and `pytest>=8.0`.
- **DO NOT** run `uv sync` or `pip install` before Task 5's records exist.
- **DO NOT** write the lease command, a home path, hostname or username into a tracked file.
- **DO NOT** add `[project.scripts]` or any module beyond `__init__.py`.
- **DO NOT** touch the HACF managed block of `.gitignore` or anything under `docs/handoff/`.

## Proof contract

- [ ] The proof lists every `uv.lock` package plus `flit_core` (and its vendored tomli) and uv,
  each with version, licence and how read, all on the narrow list; `hyper_scans.py licences` exits 0.
- [ ] `uv.lock` holds no win32-only package (e.g. no `colorama`), shown by `grep -c colorama uv.lock` = 0.
- [ ] The built wheel's METADATA shows `License-Expression: MIT` and `License-File: LICENSE`.
- [ ] `pip install -e ".[dev]"` exits 0 in a fresh venv and `pytest tests/test_package.py` exits 0 (via the lease).
- [ ] `git check-ignore -v lorevault.db lorevault.db.tmp-abc dist/x __pycache__/x` prints four matches.

## Source material

- `missions/v010/SPEC.md` §5.6, §5.10 R1-R4, R13; US1-US3.
- `docs/handoff/v0.1.0.md` (dependency boundaries, acceptance 1).
- `CLAUDE.md` "LoreVault: project rules" (licence rule, portability).
- `.agents/schemas/project-templates/pyproject.toml`.

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

None.

LoreVault's build backend is flit_core (BSD-3-Clause), not setuptools.

Why: setuptools 84.2.1 vendors autocommand 2.2.2 under LGPLv3 (read from its wheel's vendored dist-info METADATA and LICENSE, 2026-12-28). The project rule allows only MIT, Apache-2.0 and BSD-2/3-Clause, vendored code included. flit_core 4.2.0 is BSD-3-Clause, has no dependencies, and vendors only tomli 1.2.3 (MIT). hatchling pulls in further packages; uv_build is a statically linked binary whose bundled crates its metadata does not list.

Consequence: pyproject.toml uses flit_core>=3.12,<5 with PEP 639 license fields. If flit cannot build the package as specified, the slice stops for replan; setuptools is not a fallback.

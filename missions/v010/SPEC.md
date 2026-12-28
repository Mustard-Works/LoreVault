---
id: OPR.99.0.1
mission: v010
stage: wip
verified: "2026-12-28 against scaffold (hyper_scope mission create)"
created: "2026-12-28"
intent: "Create the MIT-licensed lorevault Python package with a strict YAML schema for entities and event hyperedges and a deterministic compile_vault that rebuilds lorevault.db from a plain-text campaign vault, released as v0.1.0 with a README to the HACF standard."
depends_on: []
hacf_schema: 1
hacf_type: SuperPRD
hacf_status: compiled
node_id: null
lore_refs: []
hacf_source: {draft: spec/active/Draft_PRD.md}
---

# SuperPRD: LoreVault v0.1.0 (Package Scaffold, Schema & SQLite Compiler)

## Intent

Create the standalone, MIT-licensed `lorevault` Python package. It fixes the YAML format for
campaign entities and temporal event hyperedges and adds `compile_vault`, which rebuilds a
disposable SQLite index (`lorevault.db`) from a plain-text vault. The same input always gives
the same rows. v0.1.0 ships with the README, roadmap and CHANGELOG to the HACF README standard.

> **PROVISIONAL (pending TJ).** Three schema answers and one fixture name are open:
> `qitem-20261228082928-99de745ff19df321` (Q1 `world_time` type, Q2 entity status set, Q3 records
> per file) and `qitem-20261228083315-346a3fc30d96a9f5` (the faction name). This mission is
> compiled with the **Recommended** answers Q1 = A, Q2 = A, Q3 = A, and with a neutral faction
> placeholder (neither A nor B chosen). §2 says exactly what changes under each other answer.
> It is built on the unmerged side branch `feature/v0.1.0`: nothing merges to `main`, tags or
> pushes before TJ's answers and the §5.8 release gate. A non-Recommended answer replans the
> unexecuted slices it touches and adds a fix slice for executed ones.

Inputs (read-only): `docs/handoff/v0.1.0.md`, `docs/handoff/LoreVault_Master_Handoff.md`
(global rules); `docs/handoff/v0.2.0.md`..`v1.0.0.md` read only so this schema does not box them
in. Project rules: `CLAUDE.md` ("LoreVault: project rules"). Compiled from the Draft PRD and the
Red Team report (20 findings, all ruled; the trade-off log is §5.10).

## 1. Introduction & Goals

**Problem.** A tabletop campaign's state (who exists, what happened, when in the world, at which
session it was recorded, and who knows what) is spread across prose notes. Nothing a script or
an agent can query, nothing a Git diff can review. Every later LoreVault version needs one
stable, machine-checkable record format and a fast index built from it.

**Solution overview.** v0.1.0 delivers:

1. The package scaffold: `LICENSE` (MIT), `pyproject.toml` (build backend `flit_core`),
   `.gitignore`, `uv.lock`, `src/lorevault/` (src layout), and a recorded licence check.
2. `schema.py`: the YAML record schema for `entities/*.yaml` and `events/*.yaml`, enforced by
   validation that fails loudly. `docs/schema.md` is its human-readable spec.
3. `compiler.py`: `compile_vault(vault_dir, db_path) -> sqlite3.Connection`, building the four
   tables and `idx_obs_lookup` deterministically.
4. A team-invented fixture vault `tests/fixtures/sample_vault/` and its tests.
5. Release docs: `README.md` (HACF standard), `docs/ROADMAP.md`, `CHANGELOG.md`, and the
   release gate. Tag and push belong to the lead.

**Audience.** A Python developer or agent calling `compile_vault`, and the DM writing YAML by
hand. Later: the `lore-keeper` skill (v0.4.0) and Tablehand via CLI/SDK (v1.0.0).

**Guiding principle: the compiler checks shape, never meaning.** It rejects a malformed record
(missing required field, wrong type, value outside an enum, unknown key, duplicate key, duplicate
id, out-of-range int). It does **not** reject a well-formed but inconsistent record (dangling
reference, missing `supersedes` target, deceased NPC in a later event). Those are v0.3.0's
`LV-CHK-001`..`006`, which run on the compiled database. So the SQLite schema declares **no
foreign keys**.

## 2. Confidence Mandate

**Score: 9/10** for the build as compiled. The handoff fixes the tables, signature, dependency set
and gates; the red team's 20 findings are all ruled (§5.10). The remaining point is the four open
answers below, which are isolated to slices 03-06 and fully specified either way.

| # | Open (TJ) | Compiled as (PROVISIONAL) | What changes under the other answer |
|---|---|---|---|
| Q1 | `world_time.start/end` type | **A: int** in [-2^63, 2^63-1], may be negative; `calendar` a free label | **B** (zero-padded date strings): `start`/`end` become non-empty str matching `^-?\d{4,}-\d{2}-\d{2}$`, columns `world_start`/`world_end` get TEXT affinity, the int64 bound does not apply to them, `docs/schema.md` documents lexical ordering. **C** (any number): int or finite float (not bool, not NaN/inf), columns REAL affinity. Touches slices 03, 04, 05. |
| Q2 | Entity `status` set | **A: six values** `active, retired, deceased, merged, destroyed, consumed` | **B**: four values (drop `destroyed`, `consumed`); `docs/schema.md` says v0.3.0 reads them from `tags`. Touches slice 03 (enum, docs, the enum test) only. |
| Q3 | Records per file | **A: exactly one mapping per file** | **B**: a file holds a mapping or a non-empty list of mappings; each record's error path gains an index (`events/x.yaml[2]`); insert order becomes (file-sort order, list index); duplicate-id message names file and index. Touches slices 03, 04, 05. |
| Z | Fixture faction name | **Neutral placeholder** `FACTION_PLACEHOLDER` (§5.9) | **A** "Zhentarim" or **B** an invented name: the two placeholder lines in the fixture are replaced; no test changes. Slice 06's gate refuses the release while the placeholder remains. |

Settled (red team challenged, resolve ruled): shape-only validation and no FKs; strict unknown
and duplicate keys; id grammar `^[a-z][a-z0-9_]*:[A-Za-z0-9_.:\-]+$` with a prefix convention, not
an enum; `certainty`, `role`, `observer`, `type` free non-empty strings; build backend
`flit_core` (setuptools vendors LGPLv3 `autocommand`); lock scoped to Linux and macOS.

## 3. Scope

### In scope
- `LICENSE` (MIT, `Copyright (c) 2026 Thomas J. L. Mustard Ph.D.`), `pyproject.toml`,
  `.gitignore` (appended outside the HACF block), `uv.lock`.
- `src/lorevault/__init__.py`, `src/lorevault/schema.py`, `src/lorevault/compiler.py`.
- `docs/schema.md`.
- `tests/fixtures/sample_vault/` (team-invented input) and its `SOURCES.yml` entry.
- `tests/test_package.py`, `tests/test_schema.py`, `tests/test_compiler.py`.
- `README.md`, `docs/ROADMAP.md`, `CHANGELOG.md`; one `docs/Living_Master_Plan.md` change-log
  line (the working copy; the handoff copy is untouched).

### Out of scope
- `queries.py`, `checks.py`, `ingest.py`, `git_ops.py`, `exporter/`, `cli.py`,
  `skills/lore-keeper/` (v0.2.0-v1.0.0). No `[project.scripts]`, no CLI.
- Reading `sessions/` (v0.4.0). Referential and semantic validation (v0.3.0).
- Icon and banner art (TJ's image workflow); the README's image lines stay commented.
- CI, PyPI publishing, migrations, `PRAGMA user_version`, a DB metadata table.
- Windows support. A real Python 3.11 interpreter run (deferred to the v1.0.0 gate, F-13).

## 4. User Stories (Atomic)

- **US1** As a developer, I want `pip install -e ".[dev]"` to work so that I can build and test
  LoreVault. *Acceptance:* in a fresh venv (Python >= 3.11) it exits 0; `import lorevault;
  lorevault.__version__ == "0.1.0" == importlib.metadata.version("lorevault")`; the built wheel's
  METADATA has `License-Expression: MIT`; every `src/lorevault/**/*.py` parses with
  `ast.parse(..., feature_version=(3, 11))`. P0.
- **US2** As TJ, I want every dependency permissively licensed so that the public MIT repo stays
  clean. *Acceptance:* `uv.lock` committed, scoped to Linux and macOS; each locked package, the
  build backend and uv recorded in slice 01's proof (name, version, licence, how read) **before**
  `uv sync`; every licence is MIT, Apache-2.0, BSD-2-Clause or BSD-3-Clause, or an `OR` expression
  containing one; `hyper_scans.py licences` exits 0. P0.
- **US3** As a repo owner, I want build outputs kept out of git. *Acceptance:* `.gitignore` ignores
  `lorevault.db*`, `*.db.tmp-*`, `dist/`, `build/`, `__pycache__/`, `.venv/`, `*.egg-info/`,
  `.pytest_cache/`; `git check-ignore lorevault.db lorevault.db.tmp-abc dist/x __pycache__/x`
  reports all four. P0.
- **US4** As a DM, I want a written YAML spec. *Acceptance:* `docs/schema.md` documents every field
  of both record types (required/optional, type, default, enum, bounds), the id grammar and prefix
  convention, known non-enforced values, the file rules (§5.4.1), the observation-id note (F-14),
  the forward-compatibility note (F-09), one complete example of each record; a test asserts every
  field name `schema.py` accepts appears in it. P1.
- **US5** As a DM, I want malformed input rejected with a precise message. *Acceptance:*
  `compile_vault` raises `lorevault.SchemaError` (a `ValueError` with `.path`, `.field`) for each
  §5.4.4 case; the message names the vault-relative path and field, never an absolute path, and
  renders offending values bounded (F-12). One test per case. P0.
- **US6** As a v0.3.0 check author, I want well-formed but inconsistent records compiled as
  written. *Acceptance:* a `tmp_path` vault with an incidence to a missing entity, a `supersedes`
  to a missing event, and `status: merged` with no `merged_into` compiles; the rows are present as
  written. P0.
- **US7** As an engine user, I want the four tables and the index exactly as the handoff specifies.
  *Acceptance:* `sqlite_master` holds `entities`, `hyperedges`, `incidences`, `observations` with
  exactly the §5.5.1 columns in order, `idx_obs_lookup ON observations(observer,
  known_from_session)`, and otherwise only `sqlite_sequence` and SQLite's automatic PK indexes. P0.
- **US8** As an engine user, I want reproducible compiles. *Acceptance:* two compiles of
  `sample_vault` into separate files give identical `dump_tables()` output; a copy of the vault
  written in reverse file order gives the same dump. P0.
- **US9** As an engine user, I want exact rows pinned. *Acceptance:* hand-written expected-row
  assertions for the fixture's key records pass (default `active`, `evt:duke_poisoned`'s columns,
  incidences, observations in id order, canonical JSON). P0.
- **US10** As an engine user, I want a failed compile to leave the last good index untouched.
  *Acceptance:* with an existing `db_path` and a vault with a schema error, the compile raises
  `SchemaError`, the old bytes are unchanged, no temp file remains; a successful compile replaces
  the file and removes stale `-journal`/`-wal`/`-shm` sidecars of `db_path`. P1.
- **US11** As TJ, I want the README to meet the HACF standard. *Acceptance:*
  `hyper_readme.py check --release v0.1.0` exits 0 on the release commit (§5.7). P0.
- **US12** As TJ, I want the public repo free of private data. *Acceptance:* `hyper_scans.py
  secrets` and `home-paths` over `<base>..HEAD` exit 0; a run-time scan of the range's added
  lines for this machine's hostname and username finds nothing; the fixture is in `SOURCES.yml`
  with verdict `own`; `hyper_data.py validate` exits 0. P0.
- **US13** As a maintainer, I want the full suite green as a release gate. *Acceptance:* `pytest`
  over `tests/` exits 0, run through the host's heavy-job queue (lease), on the host's Python. P0.

## 5. Technical Specifications

### 5.1 Architecture & trade-offs

```
vault_dir/                      compile_vault(vault_dir, db_path)
├── entities/*.yaml  ──┐          1. discover: entries of each subdir, rules §5.4.1, NFC sort
├── events/*.yaml    ──┼──────►   2. load: strict SafeLoader (dup keys raise), one mapping/file
└── (anything else: ignored)      3. validate (schema.py) → frozen records or SchemaError
                                  4. write rows to <db_name>.tmp-<random> in one transaction
                                  5. remove db sidecars; os.replace(tmp, db_path); connect
```

- `schema.py` has no SQLite knowledge: YAML text plus a vault-relative path in, frozen dataclasses
  (`EntityRecord`, `EventRecord`, `WorldTime`, `Incidence`, `Observation`, `Provenance`) or
  `SchemaError` out. Defaults are applied here. It owns `SchemaError` and the strict loader.
- `compiler.py` has no YAML-semantics knowledge: it discovers files, calls `schema.py`, checks
  duplicate ids, writes rows.
- Strict unknown-key rejection (one `schema.py` edit per later field, in return no silent canon
  loss). Temp file plus atomic swap (a failed compile never destroys the last good index).

### 5.2 Blast radius

Greenfield: `spec/compiled/architecture.yml` does not exist and the ledger is empty. Nodes:

| Node id | Dimension | Files | depends_on |
|---|---|---|---|
| `lorevault` | System | `src/lorevault/**` | n/a |
| `package_scaffold` | Module | `pyproject.toml`, `uv.lock`, `LICENSE`, `.gitignore`, `src/lorevault/__init__.py`, `tests/test_package.py` | n/a |
| `vault_schema` | Atomic | `src/lorevault/schema.py`, `docs/schema.md`, `tests/test_schema.py` | `package_scaffold` |
| `vault_compiler` | Atomic | `src/lorevault/compiler.py`, `tests/test_compiler.py`, `tests/fixtures/sample_vault/**` | `vault_schema` |
| `release_docs` | Module | `README.md`, `docs/ROADMAP.md`, `CHANGELOG.md` | n/a |

`package_scaffold`, `vault_schema`, `vault_compiler` are `member_of: [lorevault]`. Existing files
touched: `.gitignore` (append outside the HACF block), `SOURCES.yml` (one entry),
`docs/Living_Master_Plan.md` (one line). Never `docs/handoff/**`.

### 5.3 Execution checklist (answer-independent slices first)

| # | Slice | Stories | Depends on | Provisional on |
|---|---|---|---|---|
| 01 | Scaffold and licence gate | US1, US2, US3 | none | none |
| 02 | README, roadmap, CHANGELOG | US11 | 01 | none |
| 03 | Record schema | US4, US5 | 01 | Q1, Q2, Q3 |
| 04 | Compiler | US5, US6, US7, US10 | 03 | Q1, Q3 |
| 05 | Fixture vault | US8, US9, US12 | 04 | Q1, Q3, Z |
| 06 | Release gate | US11, US12, US13 | 02, 05 | Z (the gate refuses the placeholder) |

### 5.4 The YAML record contract (`schema.py`, `docs/schema.md`)

#### 5.4.1 Files (F-06, F-11)
- Only `vault_dir/entities/` and `vault_dir/events/` are read. A missing subdirectory counts as
  empty; an empty vault compiles to empty tables. `vault_dir` must exist and be a directory, else
  `FileNotFoundError` / `NotADirectoryError`.
- In each of those two directories: an entry whose name starts with `.` is skipped. Every other
  entry must be a regular file (after following symlinks) whose name ends exactly in `.yaml`;
  anything else (`.yml`, `Duke.YAML`, `notes.md`, `x.yaml.bak`, a subdirectory, a dangling symlink)
  is a `SchemaError` naming its path. Never silently skipped.
- Order: sorted by `(unicodedata.normalize("NFC", name), name)`.
- Read bytes, decode `utf-8-sig` (a BOM is accepted); a decode error is a `SchemaError`.
- **PROVISIONAL Q3 = A:** each file holds exactly one YAML document whose top level is a mapping.
  Empty files, lists, scalars and multi-document files are `SchemaError`.
- Parse with a `yaml.SafeLoader` subclass whose mapping constructor raises on a duplicate key
  (F-05); never `yaml.load` with an unsafe loader. `yaml.YAMLError` is wrapped as `SchemaError`.
- The file name carries no meaning beyond the sort order.

#### 5.4.2 Entity record
| Field | Req | Type / grammar | Default |
|---|---|---|---|
| `id` | yes | id grammar `^[a-z][a-z0-9_]*:[A-Za-z0-9_.:\-]+$` | n/a |
| `type` | yes | non-empty str (free) | n/a |
| `name` | yes | non-empty str | n/a |
| `created_session` | yes | int, 0 <= n <= 2^63-1 | n/a |
| `aliases` | no | list[non-empty str] | `[]` |
| `status` | no | **PROVISIONAL Q2 = A:** `active, retired, deceased, merged, destroyed, consumed` | `active` |
| `merged_into` | no | id grammar, or null | null |
| `tags` | no | list[non-empty str] | `[]` |
| `provenance` | no | mapping: `source_file` (non-empty str), `line_range` (list of 2 ints, each 1..2^63-1); both optional, no others | absent |

#### 5.4.3 Event hyperedge record
| Field | Req | Type / grammar | Default |
|---|---|---|---|
| `id` | yes | id grammar (convention `evt:`) | n/a |
| `kind` | yes | `event, state_change, rumor, amendment, retraction` | n/a |
| `summary` | yes | non-empty str | n/a |
| `session_recorded` | yes | int, 0..2^63-1 | n/a |
| `world_time` | no | mapping: `calendar` (non-empty str, optional), `start` (required), `end` (optional); **PROVISIONAL Q1 = A:** `start`/`end` int in [-2^63, 2^63-1] | absent (columns NULL) |
| `status` | no | `canonical, quarantined, retracted` | `canonical` |
| `supersedes` | no | id grammar, or null | null |
| `provenance` | no | mapping: `source_file` (non-empty str), `line_range` (as entity), `confidence` (int or finite float in [0, 1]); all optional, no others | absent |
| `incidences` | no | list of `{entity: id grammar, role: non-empty str}` | `[]` |
| `observations` | no | list of `{observer, known_from_session (int 0..2^63-1), certainty, projection}`, all required, strs non-empty | `[]` |

Every int field rejects `bool` (F-07). `end < start` and other cross-field meaning are not checked.

#### 5.4.4 `SchemaError` cases (each gets a test)
1. Missing required field.
2. Wrong type or out of range, incl. YAML traps: `id: no`, `created_session: "3"`,
   `created_session: true`, `name: 2026-01-01`, `confidence: .nan`, `created_session: -1`,
   `created_session: 99999999999999999999`, `line_range: [0, 3]`.
3. A value outside an enum (`status`, `kind`).
4. An unknown key, at top level or inside `world_time`, `provenance`, an incidence, an observation.
5. An id or reference that breaks the id grammar (incl. `npc:a/b`, `npc:../x`, a control char).
6. A non-mapping document, empty file, multi-document file, invalid YAML, undecodable bytes.
7. A duplicate `id` within `entities/` or within `events/`; the message names both files.
8. A duplicate `(entity, role)` pair in one event's `incidences`.
9. A duplicate key in any mapping (F-05).
10. A disallowed directory entry (§5.4.1: `.yml`, wrong case, other extension, subdirectory,
    dangling symlink).

`SchemaError(path: str, field: str | None, message: str)`; `str(err)` is
`"<vault-relative path>: <field>: <message>"`. Offending values render as a type name plus at most
60 characters of a scalar's `repr`, never a container (F-12). The compile stops at the first
error in file-sort order.

### 5.5 SQLite contract (`compiler.py`)

#### 5.5.1 DDL (column names and order exactly as the handoff; no FOREIGN KEY)
```sql
CREATE TABLE entities(id TEXT PRIMARY KEY, type TEXT NOT NULL, name TEXT NOT NULL,
  aliases_json TEXT NOT NULL, status TEXT NOT NULL, merged_into TEXT, tags_json TEXT NOT NULL,
  created_session INTEGER NOT NULL, provenance_json TEXT);
CREATE TABLE hyperedges(id TEXT PRIMARY KEY, kind TEXT NOT NULL, summary TEXT NOT NULL,
  world_calendar TEXT, world_start INTEGER, world_end INTEGER, session_recorded INTEGER NOT NULL,
  status TEXT NOT NULL, supersedes TEXT, provenance_json TEXT);
CREATE TABLE incidences(edge_id TEXT NOT NULL, entity_id TEXT NOT NULL, role TEXT NOT NULL,
  PRIMARY KEY (edge_id, entity_id, role));
CREATE TABLE observations(id INTEGER PRIMARY KEY AUTOINCREMENT, edge_id TEXT NOT NULL,
  observer TEXT NOT NULL, known_from_session INTEGER NOT NULL, certainty TEXT NOT NULL,
  projection TEXT NOT NULL);
CREATE INDEX idx_obs_lookup ON observations(observer, known_from_session);
```
`world_start`/`world_end` INTEGER is **PROVISIONAL Q1 = A** (TEXT under B, REAL under C).

#### 5.5.2 Row encoding
- JSON columns: `json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`.
  `aliases_json`/`tags_json` keep author order, `"[]"` when absent; `provenance_json` NULL when
  absent.
- Insert order: entities in file-sort order, then events in file-sort order; per event, its
  hyperedge row, its incidences in list order, its observations in list order. The observation
  `id` is an insertion ordinal, not a stable identifier (F-14); a duplicate
  `(observer, known_from_session)` within one event is allowed, and the later entry wins v0.2.0's
  `o.id DESC` tie-break. `docs/schema.md` says so.
- One transaction on the temp file.

#### 5.5.3 Determinism oracle
`tests/test_compiler.py` defines `dump_tables(conn) -> str` (test helper, not API): per table in
order entities, hyperedges, incidences, observations, `SELECT * FROM <t> ORDER BY <pk columns>`,
one `json.dumps(list(row))` line per row. Byte-identical `.db` files are not required.

#### 5.5.4 File handling (F-10)
- `db_path`'s parent must exist (`FileNotFoundError`, not auto-created).
- Temp file `<db_path.name>.tmp-<secrets.token_hex(8)>` in `db_path`'s directory. On success:
  close the temp connection, remove any `<db_path>-journal`, `-wal`, `-shm`, then
  `os.replace(tmp, db_path)` and return `sqlite3.connect(db_path)`. On any exception: remove the
  temp file and its `-journal`, re-raise; `db_path` untouched. Default rollback journal.

#### 5.5.5 Public API
`lorevault.__version__ = "0.1.0"`, `lorevault.compile_vault`, `lorevault.SchemaError`. Exactly
`def compile_vault(vault_dir: Path, db_path: Path) -> sqlite3.Connection`.

### 5.6 Packaging & dependencies (F-01..F-04)
- `pyproject.toml` starts from `.agents/schemas/project-templates/pyproject.toml` (ruff config
  kept; ruff is not a dependency):
  - `[build-system] requires = ["flit_core>=3.12,<5"]`, `build-backend = "flit_core.buildapi"`.
  - `[project]`: `name = "lorevault"`, `version = "0.1.0"`, `description`, `readme = "README.md"`,
    `requires-python = ">=3.11"`, `license = "MIT"`, `license-files = ["LICENSE"]`,
    `dependencies = ["pyyaml>=6.0"]`, `[project.optional-dependencies] dev = ["pytest>=8.0"]`.
    No `[project.scripts]`.
  - `[tool.uv] environments = ["sys_platform == 'linux'", "sys_platform == 'darwin'"]`.
- Licence order (F-04): `uv lock` → read each locked package's licence at its exact version
  (PyPI JSON licence fields / PEP 658 core metadata; never code), plus `flit_core` (including its
  vendored licence files) and uv → record in slice 01's proof → `uv sync --extra dev` →
  `hyper_scans.py licences` against that `.venv`. US1's `pip` check is a separate fresh venv.
- Step-A readings (2026-12-28, latest versions, PyPI JSON): PyYAML 6.0.5 MIT; pytest 9.2.0 MIT;
  iniconfig 2.3.1 MIT; packaging 26.4 Apache-2.0 OR BSD-2-Clause; pluggy 1.7.0 MIT; Pygments
  2.21.1 BSD-2-Clause; flit_core 4.2.0 BSD-3-Clause (vendors tomli 1.2.3, MIT); uv MIT OR
  Apache-2.0. Rejected: setuptools 84.2.1 (vendors autocommand 2.2.2, LGPLv3).
- Python floor 3.11; no syntax or stdlib API newer than 3.11; the `ast` guard (US1) covers syntax.

### 5.7 README, roadmap and CHANGELOG
- `README.md` from `.agents/schemas/project-templates/README.md`: name `LoreVault`; tagline
  *"A local-first, Git-backed campaign state engine for tabletop RPGs"*; badge slug
  `Mustard-Works/LoreVault`; icon/banner lines stay inside their HTML comments at
  `assets/brand/icon-256.webp` and `assets/brand/banner-1280x720.webp` (no `assets/brand/` files);
  pitch block with one bullet ending `(v0.1.0).`; `### Schema and SQLite compiler (v0.1.0)`;
  Roadmap Built `v0.1.0`, Planned v0.2.0..v1.0.0 with the Master Handoff titles; References: none
  cited; Get Started: Python 3.11+, `pip install -e ".[dev]"`, a 5-line `compile_vault` example on
  `tests/fixtures/sample_vault`; drop the HACF slash-command table and the TUTORIAL pointer; one
  Development line may say it is built with HACF. Never the fixture's faction name.
- `docs/ROADMAP.md`: `# Roadmap`, `## Built`, `## Planned`, `- vX.Y.Z: <title>` lines.
- `CHANGELOG.md`: dated `## [0.1.0] - YYYY-MM-DD`, a line that tests ran on the host's Python
  only (3.11 itself is untested until v1.0.0), and `### Data licence` with the lines
  `hyper_data.py release-lines` prints.

### 5.8 Release gate (slice 06; all on the release commit, before any push)
1. `pytest` exits 0 through the host's heavy-job queue (lease; command in the run record/brief;
   exit 75 = busy, retry, never a verdict).
2. `pip install -e ".[dev]"` exits 0 in a fresh venv.
3. `hyper_scans.py licences` exits 0, and slice 01's proof holds every record.
4. `hyper_scans.py secrets` and `home-paths` over `<base>..HEAD` exit 0, and a run-time scan of
   the range's added lines for `$(hostname)` and `$(id -un)` finds nothing (never written down).
   The one allowed form is the literal `github.com/<handle>/` link, removed before that scan
   (R26); every other username or hostname hit fails the gate.
5. `hyper_data.py validate` exits 0.
6. `hyper_readme.py check --release v0.1.0` exits 0.
7. `git grep -n FACTION_PLACEHOLDER` finds nothing (TJ's name answer applied). Run scoped to
   product files (slice 06 Task 5); the planning prose names the token by design.

### 5.9 Fixture vault (`tests/fixtures/sample_vault/`)
- Team-invented **input**, hand-written by the seat (lead's ruling on F-16). Not a generated
  output; no golden file; nothing routes to `tests/candidate_outputs/`.
- Content: `evt:duke_poisoned` with a `dm` observation naming Lord Vance as poisoner; a `party`
  observation `known_from_session: 12`, `certainty: suspected`, blaming the faction, with no
  `Vance`; a `party` observation `known_from_session: 14`, `certainty: certain`, naming Lord
  Vance; at least one `quarantined` event; entities `npc:duke_*`, `npc:lord_vance`, the faction,
  one `item:`, one `location:`; one `deceased` entity; at least one alias; `sessions/.gitkeep`.
- **Faction placeholder (Z pending).** Entity id `faction:rival_faction` (neutral, kept under any
  answer). The display name is the token `FACTION_PLACEHOLDER`, written in exactly two lines:
  `entities/rival_faction.yaml` (`name:`) and the session-12 projection in
  `events/duke_poisoned.yaml`. Tests never hard-code it: they read the faction's `name` from the
  compiled `entities` row and assert the session-12 projection contains it. The swap is those two
  lines; slice 06's gate item 7 blocks a release that still has the token.
- `SOURCES.yml` entry: `glob: tests/fixtures/sample_vault/**`, `verdict: own`, a provenance line
  ("Team-invented sample campaign for LoreVault's tests; no third-party setting text"),
  `checked: {by, on, how}`; add `allow_overlap` only if `hyper_data.py validate` requires it.
- US6's inconsistent records live in `tmp_path` vaults inside tests, never in `sample_vault`.

### Phase 3 & 4 notes
- Actors: a local Python caller with the user's file permissions. No network, subprocess, auth or
  daemon. The strict SafeLoader closes YAML deserialization.
- Novel outputs: none. Oracles are two-compile equality, reverse-order equality and hand-written
  row assertions.

### 5.10 Trade-off log (resolve, 2026-12-28)
| R | Finding | Decision |
|---|---|---|
| R1 | F-01 | Lock scoped to Linux + macOS via `[tool.uv] environments`; colorama leaves the lock. |
| R2 | F-02 | Build backend `flit_core` (BSD-3-Clause); setuptools rejected (vendored LGPLv3). |
| R3 | F-03 | Proof asserts the project's narrow licence list; scan exit 0 alone is not the gate. |
| R4 | F-04 | Lock, read licences, record, then sync, then scan. Records live in the proof. |
| R5 | F-05 | Duplicate keys are a `SchemaError` (strict SafeLoader). |
| R6 | F-06 | Dotfiles skipped; every other non-`.yaml` entry or subdirectory is an error; `utf-8-sig`. |
| R7 | F-07 | All ints reject bool, bounded to int64; session ints >= 0, `line_range` >= 1. |
| R8 | F-08 | ASCII id grammar without `/`, `\`, whitespace or control characters. |
| R9 | F-09 | No v0.1.0 change; later lifecycle/alias-visibility fields are additive only. |
| R10 | F-10 | Fixed temp pattern, gitignored; stale db sidecars removed before the swap. |
| R11 | F-11 | NFC sort key with raw-name tie-break. |
| R12 | F-12 | Bounded value rendering in messages. |
| R13 | F-13 | `ast` 3.11 guard now; a real 3.11 run at the v1.0.0 gate. |
| R14 | F-14 | Observation id documented as an ordinal; duplicates allowed, later wins. |
| R15 | F-15 | US7 allows `sqlite_sequence`. |
| R16 | F-16 | Fixture is seat-written input (lead); oracles, no golden files. |
| R17 | F-17 | `SOURCES.yml` entry spelled out; gated by `validate` and `verdict`. |
| R18 | F-18 | Tests run through the host's lease; command kept out of tracked files. |
| R19 | F-19 | Gate scans for hostname and username at run time. |
| R20 | F-20 | Faction name in two fixture lines only; neutral placeholder until TJ answers. |
| R21 | RT §6 | "No subprocess in `src/lorevault/`" is scoped to v0.1.0. |
| R22 | RT §5.2 | Test files join their atomic nodes' `files:`. |
| R23 | Audit, slice 02 (replan) | Pre-release `hyper_readme.py check` exits 3 by design (no dated CHANGELOG version); slice 02's oracle asserts exit 3 with `CHANGELOG.md has no released version`, and its proof adds exit 0 on a scratch copy with the release applied. The exit-0 gate stays in slice 06 (`check --release v0.1.0`). |
| R24 | Audit, slice 03 (replan) | `load_record` takes `str` (slice 03), so §5.4.4 case 6's undecodable bytes can only be caught where the compiler reads the file. Slice 04 owns that test: invalid UTF-8 in a `*.yaml` file raises `SchemaError` with the vault-relative path and leaves no partial DB. Nothing else in slice 04 changes. |
| R25 | TJ's answers (replan of slice 06) | Q1-Q3 = A, the options slices 03-05 were built on: no change to them. Z = **B**: the fixture faction is the invented **the Ashen Hand** (`name: Ashen Hand`; prose says "the Ashen Hand"). The id `faction:rival_faction` and every test stay: tests read the name from the compiled row. **Deviation from `docs/handoff/v0.2.0.md` acceptance 1**, which reads "the `suspected` Zhentarim projection": in this project that gate means the `suspected` projection naming the Ashen Hand. The handoff is not edited; the CHANGELOG records the deviation, and v0.2.0's mission must carry it. |
| R26 | TJ's answer, privacy-scan handle (replan of slice 06) | Gate item 4 accepts the literal `github.com/<handle>/` link form already committed (CLAUDE.md, this SPEC, the archived draft, HACF's upstream links). The run-time scan removes exactly that form from the added lines before it greps for hostname and username; any other hit fails. No history rewrite. This is not a push go: the push still waits on the whole gate. |
| R27 | TJ's answers, Q1/Q2 follow-ups (replan of slice 06) | Slice 06 adds three "Later" lines to `docs/Living_Master_Plan.md` Known Constraints (calendar-library follow-up, timed conditions, status values add-only) and one sentence to `docs/schema.md` Forward compatibility: enum values are add-only too. No schema or code change in v0.1.0. |

## 6. Negative Constraints
- **DO NOT** add a runtime dependency beyond the stdlib and `pyyaml>=6.0`, or a dev dependency
  beyond `pytest>=8.0`, without a licence check and a recorded reason. No DuckDB, NetworkX, ASE,
  or anything GPL/AGPL/LGPL; no setuptools as build backend.
- **DO NOT** read any third-party package's code before its licence is confirmed safe.
- **DO NOT** read, list, search or copy Metis/HAKF (`~/PROJECTS/hakf`,
  `github.com/tjmustard/metis-hakf`), or run any search rooted at `~` or `~/PROJECTS`.
- **DO NOT** read `github.com/Eta-Partners/tablehand`. **DO NOT** use `treg`.
- **DO NOT** edit, rename or delete anything under `docs/handoff/`.
- **DO NOT** put product code or product lore/canon in HACF's `lore/` or `/hyper-lore-*`.
- **DO NOT** declare FOREIGN KEYs or reject referentially inconsistent records.
- **DO NOT** use `yaml.load` with an unsafe loader, `shell=True`, network access, or (in v0.1.0)
  a subprocess in `src/lorevault/`.
- **DO NOT** commit `lorevault.db*`, a venv, or any absolute/home path, hostname, username or
  machine-specific setting (the lease command included).
- **DO NOT** generate or commit icon/banner art, or uncomment the README image lines.
- **DO NOT** choose the faction name: TJ answered Z = B, the invented "the Ashen Hand" (R25).
- **DO NOT** merge to `main`, tag or push: the lead does that after TJ's answers and §5.8.
- **DO NOT** add a CLI entry point (v1.0.0).

## 7. Risks & Mitigation
| # | Risk | Mitigation |
|---|---|---|
| R1 | TJ picks a non-Recommended answer to Q1-Q3 after slices run. | Isolated to slices 03-05 (§2 table); replan unexecuted slices, add a fix slice for executed ones. |
| R2 | Strict keys make each later field a schema change. | Intended; US4's docs test catches drift. |
| R3 | The 3.11 floor is untested at runtime. | `ast` guard now; real 3.11 run at v1.0.0; CHANGELOG says so. |
| R4 | flit_core's PEP 639 or src-layout support differs from expectation. | Slice 01 verifies by building and inspecting wheel METADATA; on failure it stops for replan, never falls back to setuptools. |
| R5 | The faction placeholder ships. | §5.8 gate item 7. |
| R6 | YAML implicit typing turns input into the wrong type. | §5.4.4 case 2, each tested. |
| R7 | Platform ordering (NFC/NFD, AppleDouble). | §5.4.1 rules and tests; macOS itself untested on this host. |
| R8 | A crash mid-build leaves a temp file. | Fixed gitignored pattern (US3) and `finally` cleanup (US10). |
| R9 | `codebase-memory-mcp` unreachable. | Executor and auditor fall back to `git diff` plus `files:` globs. |
| R10 | The licence gate depends on lock platform scope and backend vendored licences. | R1/R2 in §5.10; slice 01 reads both. |

## 8. Success Metrics
- §5.8: 7 of 7 gate items pass on the release commit.
- Handoff v0.1.0 acceptance 1-3 hold: clean `pip install -e ".[dev]"`, identical dumps from two
  compiles, `pytest tests/test_compiler.py` exits 0.
- Every §5.4.4 case and every US6 inconsistency has a passing test.
- v0.2.0 can be specified with no change to the v0.1.0 tables; the fixture holds the session-12
  and session-14 projections.
- Non-binding: a 1,000-entity, 5,000-event synthetic vault compiles in under 10 s on the host CPU.

<!-- BEGIN HACF GENERATED: slices -->
| id | slice | intent |
|---|---|---|
| OPR.99.0.1.1 | slices/01-scaffold | Create the installable lorevault package skeleton (MIT LICENSE, pyproject.toml on flit_core, .gitignore, __init__.py, a Linux+macOS uv.lock) with every dependency's licence read and recorded before anything is installed. |
| OPR.99.0.1.2 | slices/02-release-docs | Write README.md, docs/ROADMAP.md and CHANGELOG.md to the HACF README standard in their pre-release form, so hyper_readme.py check passes now and slice 06 only flips v0.1.0 to released. |
| OPR.99.0.1.3 | slices/03-schema | Implement schema.py (strict YAML loader, frozen record dataclasses, SchemaError) and docs/schema.md so one entity or event file either becomes a validated record or fails with a precise, bounded message (PROVISIONAL on Q1-Q3). |
| OPR.99.0.1.4 | slices/04-compiler | Implement compile_vault: strict file discovery, validation through schema.py, and the four handoff tables plus idx_obs_lookup built in a temp file that atomically replaces db_path (PROVISIONAL on Q1, Q3). |
| OPR.99.0.1.5 | slices/05-fixture-vault | Hand-write the team-invented sample_vault, register it in SOURCES.yml as own, and pin it with determinism and exact-row tests, keeping the faction name a neutral placeholder (PROVISIONAL on Q1, Q3 and the faction name). |
| OPR.99.0.1.6 | slices/06-release-gate | Apply TJ's faction-name answer, flip the docs to released v0.1.0, and run the seven-item release gate on the release commit so the lead can tag and push. |
<!-- END HACF GENERATED: slices -->

## Slices

<!-- BEGIN HACF GENERATED: slices -->
- OPR.99.0.1.1 `01-scaffold`: Scaffold and licence gate
- OPR.99.0.1.2 `02-release-docs`: README, roadmap and CHANGELOG
- OPR.99.0.1.3 `03-schema`: Record schema (PROVISIONAL Q1, Q2, Q3)
- OPR.99.0.1.4 `04-compiler`: Compiler (PROVISIONAL Q1, Q3)
- OPR.99.0.1.5 `05-fixture-vault`: Fixture vault (PROVISIONAL Q1, Q3, faction name)
- OPR.99.0.1.6 `06-release-gate`: Release gate (waits on TJ's answers)
<!-- END HACF GENERATED: slices -->

## Status

- compiled (PROVISIONAL on TJ's answers; see §2)

---
intent: 'Create the MIT-licensed lorevault Python package with a strict YAML schema for entities and event hyperedges and a deterministic compile_vault that rebuilds lorevault.db from a plain-text campaign vault, released as v0.1.0 with a README to the HACF standard.'
hacf_schema: 1
hacf_type: SuperPRD
hacf_status: draft
lore_refs: []
---

# SuperPRD: LoreVault v0.1.0 (Package Scaffold, Schema & SQLite Compiler)

## Intent

Create the standalone, MIT-licensed `lorevault` Python package. It fixes the YAML format for
campaign entities and temporal event hyperedges and adds `compile_vault`, which rebuilds a
disposable SQLite index (`lorevault.db`) from a plain-text vault. The same input always gives
the same rows. v0.1.0 ships with the README, roadmap and CHANGELOG to the HACF README standard.

Inputs (read-only): `docs/handoff/v0.1.0.md` (the milestone),
`docs/handoff/LoreVault_Master_Handoff.md` (global rules). `docs/handoff/v0.2.0.md` to
`v1.0.0.md` were read only so that this schema does not box them in. Project rules: `CLAUDE.md`
("LoreVault: project rules"). Lead's brief: queue row `qitem-20261228082812-9407e020`.

## 1. Introduction & Goals

**Problem.** A tabletop campaign's state (who exists, what happened, when it happened in the
world, at which session it was recorded, and who knows what) is spread across prose notes. There
is nothing a script or an agent can query, and nothing a Git diff can review. Every later
LoreVault version (epistemic queries, consistency checks, ingest, Foundry export, CLI) needs one
stable, machine-checkable record format and a fast index built from it.

**Solution overview.** v0.1.0 delivers:

1. The package scaffold: `LICENSE` (MIT), `pyproject.toml`, `.gitignore`, `uv.lock`, and
   `src/lorevault/` (src layout).
2. `schema.py`: the YAML record schema for `entities/*.yaml` and `events/*.yaml`, enforced by
   validation that fails loudly. `docs/schema.md` is its human-readable spec.
3. `compiler.py`: `compile_vault(vault_dir, db_path) -> sqlite3.Connection`. It builds the four
   tables (`entities`, `hyperedges`, `incidences`, `observations`) and `idx_obs_lookup`
   deterministically.
4. A team-invented fixture vault, `tests/fixtures/sample_vault/`, and `tests/test_compiler.py`.
5. Release docs: `README.md` (HACF standard layout), `docs/ROADMAP.md`, `CHANGELOG.md` with a
   dated `0.1.0` section, and the `v0.1.0` tag. The release gate must pass before the push.

**Audience.** For v0.1.0, a Python developer or agent that calls `compile_vault`, and the DM who
writes the YAML by hand. Later: the `lore-keeper` skill (v0.4.0) and Tablehand, through the CLI
or SDK (v1.0.0).

**Guiding principle: the compiler checks shape, never meaning.** The compiler rejects a record
that is malformed: a missing required field, a wrong type, a value outside an enum, an unknown
key, or a duplicate id. It does **not** reject a record that is well formed but inconsistent
with the rest of the vault: a dangling entity reference, a `supersedes` that names a missing
event or forms a cycle, a deceased NPC in a later event, an overlapping owner. Those are v0.3.0's
`LV-CHK-001`..`006`, and they run *on the compiled database*. If the compiler refused them,
`checks.py` could never see them. So the SQLite schema declares **no foreign keys**.

## 2. Confidence Mandate

**Score: 8/10.** The handoff fixes the tables, the public signature, the dependency set and the
acceptance gates. What it leaves open is the exact YAML value grammar. Three of those gaps need
TJ's judgement. They were asked in one row,
**`qitem-20261228082928-99de745ff19df321`** (to `advisor-lead@kernel`, tag `question-for-tj`).
This draft is written with the Recommended answers:

| # | Question (pending TJ) | Draft assumes | Why it matters |
|---|---|---|---|
| Q1 | Type of `world_time.start` / `world_time.end` | **A: integers** on the campaign's own calendar (an ordinal, e.g. a day number); `calendar` is a free label | v0.2.0 sorts by `world_start`. v0.3.0 tests "later `world_start`" and interval overlap. A fantasy date string does not sort. |
| Q2 | Entity `status` vs v0.3.0's "`destroyed`/`consumed` status" for items | **A: six values**: `active \| retired \| deceased \| merged \| destroyed \| consumed` | v0.1.0's four-value enum would reject the statuses that `LV-CHK-003`'s exemption reads |
| Q3 | Records per YAML file | **A: exactly one record (one mapping) per file** | Fixes the authoring format, the diff granularity and v0.4.0's ingest writer |

If TJ picks another option, the architect amends §5.4 and the affected stories before red team.
The lead decides whether red team waits for the answer.

**Settled by the architect** (derivable from the handoff, or low-stakes; red team may challenge):

- Shape-only validation, and no foreign keys (§1). Derived from v0.3.0's rule matrix.
- Unknown keys are rejected. A typo such as `world_tme` would otherwise drop canon silently.
  Each later version that adds a field updates `schema.py` and `docs/schema.md`.
- Entity and event `id` grammar is `^[a-z][a-z0-9_]*:[^\s]+$`: a lowercase prefix, a colon and
  a non-empty, whitespace-free rest. The prefix list (`npc:`, `pc:`, `faction:`, `location:`,
  `item:`, `quest:`, `concept:`, `evt:`) is a convention that `docs/schema.md` documents, **not**
  an enum. v0.4.0 emits provisional IDs whose prefix the handoff does not name, and a closed
  list would reject them.
- `certainty`, `role`, `observer` and `type` are free non-empty strings. Known values are
  documented, not enforced (`certainty`: `suspected`, `certain`; `observer`: `dm`, `party`,
  `public`, `faction:*`; `role`: `flashback`, `corpse`, `memory`, `undead`, `mentioned`,
  `introduced`, `owner`, ...). Later rules give these values meaning, and v0.1.0 must not guess
  the full list.
- Build backend: setuptools. Environment and lock: uv (see §5.6).

## 3. Scope

### In scope
- `LICENSE` (MIT, `Copyright (c) 2026 Thomas J. L. Mustard Ph.D.`).
- `pyproject.toml`, `.gitignore`, `uv.lock`.
- `src/lorevault/__init__.py`, `src/lorevault/schema.py`, `src/lorevault/compiler.py`.
- `docs/schema.md`, the canonical YAML specification.
- `tests/fixtures/sample_vault/` (team-invented data) and its `SOURCES.yml` entry.
- `tests/test_compiler.py` and `tests/test_schema.py`.
- `README.md` to the HACF README standard, `docs/ROADMAP.md`, `CHANGELOG.md`.
- One `docs/Living_Master_Plan.md` change-log line for the v0.1.0 release (the working copy; the
  handoff copy stays as delivered).

### Out of scope
- `queries.py`, `checks.py`, `ingest.py`, `git_ops.py`, `exporter/`, `cli.py` and
  `skills/lore-keeper/` (v0.2.0 to v1.0.0). There is no `[project.scripts]` entry and no CLI.
- Any reading of `sessions/` (prose logs belong to v0.4.0). The compiler ignores every directory
  except `entities/` and `events/`.
- Referential and semantic validation (§1). That is v0.3.0.
- Icon and banner art. TJ's image workflow makes them in parallel; this mission leaves the
  template's commented image lines in place (§5.7).
- CI workflows, PyPI publishing, schema migrations, `PRAGMA user_version`, a DB metadata table.
  The DB is disposable and always rebuilt, so nothing needs to migrate it.
- Windows support.

## 4. User Stories (Atomic)

| ID | User Story | Acceptance Criteria | Priority |
|---|---|---|---|
| US-001 | As a developer, I want `pip install -e ".[dev]"` to work so that I can build and test LoreVault. | In a fresh venv (Python ≥3.11), `pip install -e ".[dev]"` exits 0. `python3 -c "import lorevault; print(lorevault.__version__)"` prints `0.1.0`. `importlib.metadata.version("lorevault") == lorevault.__version__`. | P0 |
| US-002 | As TJ, I want every dependency to be permissively licensed so that the public MIT repo stays clean. | `uv.lock` is committed. `python3 .agents/scripts/hyper_scans.py licences` exits 0. The slice proof records each package of the runtime and dev tree, plus the build backend: name, version, licence, and how it was read. Nothing GPL/AGPL/LGPL/ASE or outside the CLAUDE.md safe list. | P0 |
| US-003 | As a repo owner, I want build outputs kept out of git so that the index never gets committed. | `.gitignore` (outside the HACF managed block) ignores `lorevault.db`, `dist/`, `__pycache__/`, `.venv/`, `*.egg-info/`, `build/` and `.pytest_cache/`. `git check-ignore lorevault.db dist/x __pycache__/x` reports all three. | P0 |
| US-004 | As a DM, I want a written YAML spec so that I can author entities and events by hand. | `docs/schema.md` documents every field of both record types: required/optional, type, default, enum values, the id grammar and prefix conventions, the known (non-enforced) values, and the one-record-per-file rule. It includes one complete example entity and one complete example event. A test asserts that every field name `schema.py` accepts appears in `docs/schema.md`. | P1 |
| US-005 | As a DM, I want malformed records rejected with a precise message so that bad canon never compiles silently. | `compile_vault` raises `lorevault.SchemaError` (a `ValueError` subclass with `.path` and `.field`) for each case in §5.4.4. The message names the vault-relative path (never an absolute or home path) and the field. A test covers each case. | P0 |
| US-006 | As a later check author (v0.3.0), I want well-formed but inconsistent records compiled as written so that consistency rules can see them. | The fixture or a test vault holds an incidence to a missing entity, a `supersedes` to a missing event, and an entity with `status: merged` and no `merged_into`. `compile_vault` succeeds and the rows are present as written. | P0 |
| US-007 | As an engine user, I want `compile_vault` to build the four tables and the index exactly as the handoff specifies so that later versions can query them. | After a compile, `sqlite_master` holds `entities`, `hyperedges`, `incidences`, `observations` with exactly the §5.5 columns, and `idx_obs_lookup ON observations(observer, known_from_session)`. | P0 |
| US-008 | As an engine user, I want two compiles of the same vault to be identical so that the index is reproducible. | Compiling `sample_vault` into two separate files gives an identical `dump_tables()` serialization (§5.5.3). Copying the vault's files into a fresh directory in reverse order and compiling gives the same dump. | P0 |
| US-009 | As an engine user, I want the compiled rows to carry exact values so that the format contract is pinned. | Hand-written expected-row assertions for the fixture's key records pass: `npc:` default status `active`, the `evt:duke_poisoned` columns, incidences, and its observations in id order. JSON columns use the canonical encoding (§5.5.2). | P0 |
| US-010 | As an engine user, I want a failed compile to leave any existing database untouched so that a bad edit never destroys the last good index. | When `db_path` already holds a database and the vault has a schema error, the compile raises `SchemaError`, the old file's bytes are unchanged, and no temp file is left in its directory. A successful compile replaces the old file. | P1 |
| US-011 | As TJ, I want the README to meet the HACF standard so that LoreVault presents like my other projects. | `python3 .agents/scripts/hyper_readme.py check --release v0.1.0` exits 0 on the release commit. The README has the centred title and tagline, the commented icon/banner lines at `assets/brand/icon-256.webp` and `assets/brand/banner-1280x720.webp`, the `hacf:pitch` block, Features `### ... (v0.1.0)`, and Roadmap Built/Planned (v0.2.0..v1.0.0 with the handoff titles). | P0 |
| US-012 | As TJ, I want the public repo free of private data so that the standing push go stays safe. | `hyper_scans.py secrets --range <base>..HEAD` and `hyper_scans.py home-paths --range <base>..HEAD` exit 0. The fixture vault is recorded in `SOURCES.yml` with verdict `own`. `python3 .agents/scripts/hyper_data.py validate` exits 0. | P0 |
| US-013 | As a project maintainer, I want the full suite green so that v0.1.0 has a release gate. | `pytest` (the whole `tests/` tree) exits 0, run through the host's heavy-job queue lease, on the host's Python (3.14.4 today). | P0 |

## 5. Technical Specifications

### 5.1 Architecture & trade-offs

```
vault_dir/                      compile_vault(vault_dir, db_path)
├── entities/*.yaml  ──┐          1. discover: sorted(dir.glob("*.yaml")) per subdir
├── events/*.yaml    ──┼──────►   2. load: yaml.safe_load, one mapping per file
└── (anything else: ignored)      3. validate (schema.py) → typed records or SchemaError
                                  4. write rows to <db_path>.tmp-<random> in one transaction
                                  5. os.replace(tmp, db_path); return sqlite3.connect(db_path)
```

- `schema.py` has no SQLite knowledge. It turns a parsed YAML mapping plus its vault-relative
  path into a frozen dataclass (`EntityRecord`, `EventRecord`, `WorldTime`, `Incidence`,
  `Observation`, `Provenance`), or raises `SchemaError`. Defaults are applied here.
- `compiler.py` has no YAML-semantics knowledge. It discovers files, calls `schema.py`, checks
  for duplicate ids, and writes rows.
- Trade-off: strict unknown-key rejection costs one `schema.py` edit per later field, and in
  return a typo cannot silently drop canon. Chosen: strict.
- Trade-off: build to a temp file and swap it in atomically, instead of deleting and rewriting
  in place. This costs one extra file during the build. In return a failed compile never
  destroys the last good index. Chosen: temp file plus atomic swap.

### 5.2 Blast radius

Greenfield. `spec/compiled/architecture.yml` does not exist yet, so the ledger is empty and
`hyper_ledger.py impact` has nothing to measure. The code-graph backend is
`codebase-memory-mcp`, and it failed to connect in this architect session. There is no code to
search, so this is not a gap for v0.1.0. Proposed ledger nodes, for resolve to confirm:

| Node id | Dimension | Files | depends_on |
|---|---|---|---|
| `lorevault` | System | `src/lorevault/**` | n/a |
| `package_scaffold` | Module | `pyproject.toml`, `uv.lock`, `LICENSE`, `.gitignore`, `src/lorevault/__init__.py` | n/a |
| `vault_schema` | Atomic | `src/lorevault/schema.py`, `docs/schema.md` | `package_scaffold` |
| `vault_compiler` | Atomic | `src/lorevault/compiler.py` | `vault_schema` |
| `release_docs` | Module | `README.md`, `docs/ROADMAP.md`, `CHANGELOG.md` | n/a |

Each of these has `member_of: [lorevault]`, except `lorevault` itself and `release_docs`.

Files this mission touches that already exist: `.gitignore` (append outside the HACF block),
`SOURCES.yml` (add an entry through the data guard's normal path), and
`docs/Living_Master_Plan.md` (one change-log line). Never touch `docs/handoff/**`.

### 5.3 Execution checklist (a suggested slicing, for resolve)

1. **Scaffold.** `LICENSE`, `pyproject.toml`, `.gitignore`, `src/lorevault/__init__.py`,
   `uv.lock`, and the licence-check record. Stories US-001, US-002, US-003.
2. **Schema.** `schema.py`, `docs/schema.md`, `tests/test_schema.py`. Stories US-004, US-005.
3. **Compiler.** `compiler.py`, `tests/fixtures/sample_vault/`, the `SOURCES.yml` entry,
   `tests/test_compiler.py`. Stories US-006 to US-010, and US-012's data part.
4. **Release docs.** `README.md`, `docs/ROADMAP.md`, `CHANGELOG.md` (with
   `hyper_data.py release-lines`), the Living Master Plan line, and the release gate (§5.8).
   Stories US-011, US-012, US-013.

### 5.4 The YAML record contract (`schema.py`, `docs/schema.md`)

#### 5.4.1 Files
- Only `vault_dir/entities/*.yaml` and `vault_dir/events/*.yaml` are read, in
  `sorted(dir.glob("*.yaml"))` order. A missing subdirectory counts as empty, and an empty vault
  compiles to empty tables. `vault_dir` itself must exist and be a directory, or the compile
  raises `FileNotFoundError` / `NotADirectoryError`.
- A file in `entities/` or `events/` whose name ends in `.yml` is a `SchemaError` ("use
  `.yaml`"). It is never silently skipped. Subdirectories inside `entities/` or `events/` are not
  read.
- Each file holds **exactly one** YAML document whose top level is a mapping (Q3 pending,
  assumed A). Empty files, lists, scalars and multi-document files are each a `SchemaError`.
- Parse with `yaml.safe_load` only, never `yaml.load`. Read files as UTF-8; a decode error is a
  `SchemaError`.
- The file name is not tied to the record `id`, and the compiler derives nothing from it except
  the sort order.

#### 5.4.2 Entity record (`entities/*.yaml`)

| Field | Req | Type / grammar | Default |
|---|---|---|---|
| `id` | yes | str, `^[a-z][a-z0-9_]*:[^\s]+$` | n/a |
| `type` | yes | non-empty str (free) | n/a |
| `name` | yes | non-empty str | n/a |
| `created_session` | yes | int ≥ 0 (not bool) | n/a |
| `aliases` | no | list[non-empty str] | `[]` |
| `status` | no | `active \| retired \| deceased \| merged \| destroyed \| consumed` (Q2, assumed A) | `active` |
| `merged_into` | no | str matching the id grammar, or null | null |
| `tags` | no | list[non-empty str] | `[]` |
| `provenance` | no | mapping: `source_file` (non-empty str), `line_range` (§5.4.3) | absent |

#### 5.4.3 Event hyperedge record (`events/*.yaml`)

| Field | Req | Type / grammar | Default |
|---|---|---|---|
| `id` | yes | str, id grammar (convention `evt:`) | n/a |
| `kind` | yes | `event \| state_change \| rumor \| amendment \| retraction` | n/a |
| `summary` | yes | non-empty str | n/a |
| `session_recorded` | yes | int ≥ 0 (not bool) | n/a |
| `world_time` | no | mapping: `calendar` (non-empty str, optional), `start` (int, required if `world_time` is present), `end` (int, optional) (Q1, assumed A) | absent (columns NULL) |
| `status` | no | `canonical \| quarantined \| retracted` | `canonical` |
| `supersedes` | no | str matching the id grammar, or null | null |
| `provenance` | no | mapping: `source_file` (non-empty str), `line_range` (list of 2 ints ≥ 1), `confidence` (int or float in [0, 1], not bool); every key optional, no others | absent |
| `incidences` | no | list of mappings `{entity: <id grammar>, role: <non-empty str>}` | `[]` |
| `observations` | no | list of mappings `{observer: non-empty str, known_from_session: int ≥ 0, certainty: non-empty str, projection: non-empty str}`, all four required | `[]` |

Entity `provenance` takes `source_file` and `line_range` only. `confidence` belongs to events,
as in the handoff. `end < start`, and other cross-field meaning, are not checked here (§1).

#### 5.4.4 `SchemaError` cases (each gets a test)
1. Missing required field.
2. Wrong type, including YAML's implicit typing traps: `id: no` (bool), `created_session: "3"`
   (str), `created_session: true` (bool), `name: 2026-01-01` (date), `confidence: .nan`.
3. A value outside an enum (`status`, `kind`).
4. An unknown key, at the top level or inside `world_time`, `provenance`, an incidence or an
   observation.
5. An id or reference that breaks the id grammar.
6. A non-mapping document, an empty file, a multi-document file, a `.yml` file, or invalid YAML
   (wrap `yaml.YAMLError`).
7. A duplicate `id` within `entities/`, or within `events/`. The message names both files.
8. A duplicate `(entity, role)` pair within one event's `incidences`. This would violate the
   table's primary key.

`SchemaError(path: str, field: str | None, message: str)`. `str(err)` is
`"<vault-relative path>: <field>: <message>"`. The compiler stops at the **first** error, in
file-sort order. That keeps the result deterministic, and a DM fixes one error at a time.

### 5.5 SQLite contract (`compiler.py`)

#### 5.5.1 DDL (exactly as the handoff; no FOREIGN KEY clauses)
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
Column names and order follow the handoff exactly. The type affinities and `NOT NULL` are the
architect's additions; they are shape-only.

#### 5.5.2 Row encoding
- JSON columns use `json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`.
  `aliases_json` and `tags_json` keep the author's list order (not sorted) and are `"[]"` when
  absent. `provenance_json` is NULL when absent.
- Insert order: entities in file-sort order, then events in file-sort order. For each event,
  insert its hyperedge row, then its incidences in list order, then its observations in list
  order. The observation `id` therefore follows (event file order, list position) and is stable.
- The whole build runs in one transaction on the temp file.

#### 5.5.3 Determinism oracle
`tests/test_compiler.py` defines `dump_tables(conn) -> str`, a test helper and not public API.
For each table, in the order entities, hyperedges, incidences, observations, it runs
`SELECT * FROM <t> ORDER BY <primary key columns>` and emits one `json.dumps(list(row))` line per
row. US-008 compares these dumps. Byte-identical `.db` files are **not** required, because
SQLite page layout is not part of the contract.

#### 5.5.4 File handling
- `db_path`'s parent directory must exist, or the compile raises `FileNotFoundError`. It is not
  auto-created.
- Build into a temp file in `db_path`'s directory (so `os.replace` is atomic on one filesystem).
  On success, `os.replace(tmp, db_path)` and return `sqlite3.connect(db_path)`. On any exception,
  delete the temp file and re-raise. The existing `db_path` stays untouched (US-010).
- A `-journal` or `-wal` sidecar from the temp build must not outlive it. Use the default
  rollback journal and close the temp connection before the swap.

#### 5.5.5 Public API (`lorevault/__init__.py`)
`__version__ = "0.1.0"`, `compile_vault`, `SchemaError`. Nothing else is promised. The
signature is exactly
`def compile_vault(vault_dir: Path, db_path: Path) -> sqlite3.Connection`.

### 5.6 Packaging & dependencies
- `pyproject.toml`:
  - `[project]`: `name = "lorevault"`, `version = "0.1.0"`, `requires-python = ">=3.11"`,
    `dependencies = ["pyyaml>=6.0"]`, `[project.optional-dependencies] dev = ["pytest>=8.0"]`,
    `license = "MIT"` (SPDX) with `license-files = ["LICENSE"]`.
  - `[build-system]`: setuptools at a version that supports PEP 639 licence fields (≥77), and a
    src-layout package find.
  - No `[project.scripts]`.
- `uv.lock` is committed. The project's licence scan reads only `uv.lock`: without it,
  `hyper_scans.py licences` exits 3 ("cannot tell: uv.lock cannot be read"; observed by the
  architect on this repo, 12-28). uv is a developer tool on the host, not a dependency of the
  package. Both routes must work: `pip install -e ".[dev]"` (the handoff gate) and
  `uv sync --extra dev`.
- Licence check **before** reading any package's code. Read only the licence field and the
  LICENSE file, and record each check in the slice proof (package, version, licence, how it was
  read). Expected tree, all to be verified: setuptools (build), PyYAML, pytest, and pytest's
  required dependencies on Python ≥3.11. Prohibited: DuckDB, NetworkX, ASE, and anything copyleft.
- Python floor 3.11, and the code must not use syntax or stdlib APIs newer than 3.11. The host has
  only Python 3.14.4 (`python3 --version`, 12-28). Testing 3.11 itself would need a downloaded
  interpreter (§7, R3).

### 5.7 README, roadmap and CHANGELOG (HACF README standard)
- `README.md` starts from `.agents/schemas/project-templates/README.md`:
  - Name `LoreVault`. Tagline derived from the handoff: *"A local-first, Git-backed campaign
    state engine for tabletop RPGs"* (resolve or TJ may refine).
  - Badge slug `Mustard-Works/LoreVault`.
  - Icon and banner lines stay **inside their HTML comments**, at `assets/brand/icon-256.webp`
    and `assets/brand/banner-1280x720.webp`. `hyper_readme.py` does not read HTML comments, and
    `/hyper-readme-kit` step 11 uncomments them once TJ's images exist. Create no `assets/brand/`
    files and invent no art.
  - The pitch block has one bullet ending `(v0.1.0).`.
  - Features has `### Schema and SQLite compiler (v0.1.0)`.
  - Roadmap: Built has `v0.1.0`; Planned has v0.2.0 to v1.0.0, with the titles from the Master
    Handoff roadmap table.
  - References: none are cited, so the section says so (no DOIs).
  - Get Started uses Python 3.11+ with `pip install -e ".[dev]"`, and a 5-line `compile_vault`
    example against `tests/fixtures/sample_vault`.
  - Drop the template's HACF slash-command table and the `docs/TUTORIAL.md` pointer. HACF is the
    development toolchain, not the product, and the tutorial does not exist. One line in a
    Development section may say the project is built with HACF.
- `docs/ROADMAP.md` comes from the template: `# Roadmap`, `## Built`, `## Planned`, with
  `- vX.Y.Z: <title>` lines.
- `CHANGELOG.md` has a dated `## [0.1.0] - YYYY-MM-DD` section (the release date). It includes
  the `### Data licence` subsection with the lines `python3 .agents/scripts/hyper_data.py
  release-lines` prints.
- The `v0.1.0` tag goes on the release commit. Tagging and pushing belong to the lead, under
  TJ's standing go (CLAUDE.md, Q4 "A").

### 5.8 Release gate (all must pass on the release commit before any push)
1. `pytest` exits 0, run through the host heavy-job queue lease.
2. `pip install -e ".[dev]"` exits 0 in a fresh venv.
3. `python3 .agents/scripts/hyper_scans.py licences` exits 0, and the licence records are in the
   slice proofs.
4. `python3 .agents/scripts/hyper_scans.py secrets --range <base>..HEAD` and
   `... home-paths --range <base>..HEAD` exit 0.
5. `python3 .agents/scripts/hyper_data.py validate` exits 0.
6. `python3 .agents/scripts/hyper_readme.py check --release v0.1.0` exits 0.

### 5.9 Fixture vault (`tests/fixtures/sample_vault/`)
- This is a hand-authored, team-invented **input** vault. It is not a generated output, so the
  Candidate Artifact protocol does not apply (§ Phase 4 below). Add one `SOURCES.yml` entry with
  glob `tests/fixtures/sample_vault/**`, verdict `own`, a provenance line, and who checked it and
  when.
- It must give later versions what their gates need. Every name is invented; none comes from a
  published setting.
  - `evt:duke_poisoned`, with a `dm` observation naming Lord Vance as the poisoner.
  - A `party` observation `known_from_session: 12`, `certainty: suspected`, whose projection
    blames the Zhentarim. The string `Vance` must not appear in it.
  - A `party` observation `known_from_session: 14`, `certainty: certain`, naming Lord Vance.
  - At least one `quarantined` event.
  - Entities `npc:duke_*`, `npc:lord_vance`, `faction:zhentarim`, plus one `item:` and one
    `location:`.
  - One `deceased` entity, and at least one alias.
  - A `sessions/` directory with a `.gitkeep`, matching the Master Handoff tree. It is ignored in
    v0.1.0.
- "Zhentarim" is a name from a published game setting. The handoff fixes the term for v0.2.0's
  gate, and CLAUDE.md says "Adding anyone else's setting or data is TJ's call". The fixture uses
  only the bare name, as an invented faction with no other setting content, and the slice notes
  this for TJ (§7, R5).
- US-006's inconsistent records (a dangling reference, a missing `supersedes` target, a merged
  entity without `merged_into`) live in a **separate** vault built in `tmp_path` inside the test.
  That keeps `sample_vault` clean for the v0.2.0 and v0.5.0 gates.

### Phase 3 & 4 notes (personas, novel outputs)
- **Actors.** In v0.1.0, a local Python caller with the user's own file permissions. There is no
  network, no subprocess, no auth surface and no daemon. `yaml.safe_load` closes the
  YAML-deserialization attack vector.
- **Novel outputs: none.** Every output is deterministic and asserted exactly. Nothing routes to
  `tests/candidate_outputs/`.

## 6. Negative Constraints
- **DO NOT** add a runtime dependency beyond the standard library and `pyyaml>=6.0`, or a dev
  dependency beyond `pytest>=8.0`, without a licence check and a recorded reason. DuckDB,
  NetworkX, ASE and anything GPL/AGPL/LGPL are prohibited.
- **DO NOT** read any third-party package's code before its licence is confirmed safe.
- **DO NOT** read, list, search or copy Metis/HAKF (`~/PROJECTS/hakf`,
  `github.com/tjmustard/metis-hakf`), or run any search rooted at `~` or `~/PROJECTS`. Work from
  the handoff's own text.
- **DO NOT** read `github.com/Eta-Partners/tablehand`.
- **DO NOT** use the `treg` tool or skill.
- **DO NOT** edit, rename or delete anything under `docs/handoff/`.
- **DO NOT** put product code or product "lore"/"canon" files in HACF's `lore/`,
  `lore_hypergraph.yml` or `/hyper-lore-*`. Product code lives in `src/lorevault/`, `tests/` and
  (later) `skills/lore-keeper/`.
- **DO NOT** declare FOREIGN KEYs, or reject referentially inconsistent records, in the compiler.
- **DO NOT** use `yaml.load`, `shell=True`, network access or a subprocess in `src/lorevault/`.
- **DO NOT** commit `lorevault.db`, a venv, or any absolute or home path, hostname or
  machine-specific setting. Error messages use vault-relative paths.
- **DO NOT** generate or commit icon or banner art, or uncomment the README image lines.
- **DO NOT** push, tag or publish. That is the lead's, after the §5.8 gate.
- **DO NOT** add a CLI entry point (v1.0.0).

## 7. Risks & Mitigation

| # | Risk | Mitigation |
|---|---|---|
| R1 | TJ answers Q1 to Q3 differently from the draft, after slices are compiled. | The questions are isolated to §5.4. The architect amends the draft before red team; or, if slices already exist, resolve's replan mode recompiles them. Only the schema slice and the fixture change. |
| R2 | Strict unknown-key rejection makes every later field a schema change. | This is intended: each later version owns its `schema.py`/`docs/schema.md` diff, and the docs test (US-004) catches drift. |
| R3 | The 3.11 floor is untested: the host has only 3.14.4. | Avoid post-3.11 syntax and APIs. Red team or resolve decides whether to fetch a 3.11 interpreter via `uv python install 3.11` (a download; its licence is to be checked) or to accept 3.14-only testing for v0.1.0 and note it in the CHANGELOG. |
| R4 | The licence scan needs `uv.lock`, but the handoff gate says `pip`. | Commit `uv.lock` and keep both install routes working (§5.6). |
| R5 | The "Zhentarim" name comes from a published setting, but is required by the v0.2.0 gate's wording. | Use only the bare name, with invented content. Flag it to TJ through the lead at the fixture slice. If TJ says no, rename it and note the deviation from the v0.2.0 text. |
| R6 | YAML implicit typing (`no`, dates, `.nan`) turns author input into the wrong type. | Strict type checks (§5.4.4 case 2), each tested. |
| R7 | Ordering differs by platform (glob order, filesystem case-sensitivity). | Use the handoff's `sorted(...)`. The reverse-order copy test (US-008) runs on Linux; macOS is untested on this host. |
| R8 | A crash mid-build leaves a stale temp file or WAL sidecar. | Build to a temp file plus atomic swap, clean up in `finally`, use the rollback journal; tested in US-010. |
| R9 | The code-graph MCP (`codebase-memory-mcp`) was unreachable during architecture. | No effect on a greenfield draft. The executor and auditor should use the `git diff` plus `files:` globs fallback if it is still down. |

## 8. Success Metrics
- The §5.8 release gate passes on the release commit: 6 of 6 checks exit 0.
- `handoff v0.1.0` acceptance 1 to 3 all hold: a clean `pip install -e ".[dev]"`, identical
  dumps from two compiles, and `pytest tests/test_compiler.py` exiting 0.
- Every `SchemaError` case in §5.4.4 has a passing test, and so does every US-006 inconsistency.
- v0.2.0 can be specified against this schema with **no** change to the v0.1.0 tables. The
  fixture already holds the session-12 and session-14 projections v0.2.0 tests.
- Non-binding: a 1,000-entity, 5,000-event synthetic vault compiles in under 10 s on the host
  CPU. This is a sanity number, not a gate.

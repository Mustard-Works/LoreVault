---
hacf_type: RedTeamReport
feature: v0.1.0
input: spec/active/Draft_PRD.md (untracked, as read 2026-12-28)
base: a766d4fe4334b15b15af431b3abf6c544a7d9f0a
author: spec-red-team@lorevault-hacf
row: qitem-20261228083309-ba94cd3c
---

# Red Team Report: LoreVault v0.1.0

What this is for: the findings that `/hyper-resolve` triages before it compiles the v0.1.0 mission.
The draft is sound in shape. It follows the handoff tables and signature, puts shape before meaning,
and uses an atomic swap. Most findings harden its edges. Two of them (F-01 and F-02) would block the
release gate or TJ's licence rule if they were left as written.

## Grounds checked

- **Ledger:** `spec/compiled/` is empty, so there are no ledger node ids to cite and no existing
  dependents. The blast radius is greenfield, as §5.2 says.
- **Lore:** `python3 .agents/scripts/hyper_lore.py list --json` returned `[]`. There are no CANON,
  REJECTED or `user-decision` nodes, so no finding cites a lore id.
- **Code graph:** `hyper_codegraph.py search --pattern compile_vault --json` returned
  `status: stale_index` (backend `codebase-memory-mcp`). There is no code yet, so this does not matter.
- **Sources:** `docs/handoff/LoreVault_Master_Handoff.md` (cited below as MH), `docs/handoff/v0.1.0.md`
  to `v1.0.0.md` (cited as H010 to H100), CLAUDE.md "LoreVault: project rules", and lead row
  `qitem-20261228083309-ba94cd3c` §4.
- **Tools read:** these are HACF's own scripts, not third-party code. `hyper_scans.py` (`licences`
  reads `uv.lock` plus `.venv`'s `*.dist-info/METADATA`, default `--venv .venv`, optional `--records`;
  `home-paths` keys on `$HOME`), `hyper_readme.py check` and `hyper_data.py --help`.
  `hyper_scans.py home-paths --range a766d4f..HEAD` gave exit 0 with 0 hits. Host `uv 0.13.8`.
- **Not checked:** the repo's git hooks (my `ls` of the hooks was denied), so F-16's hook question is
  `unknown`. No third-party licence or package was read. Every statement here about PyPI packages
  is my recall, marked "verify", and is not a reading.

## Summary

| ID | Sev | Finding | Depends on |
|---|---|---|---|
| F-01 | **High** | Gate 3 (`hyper_scans.py licences`) will exit 3, not 0: a universal `uv.lock` holds Windows-only packages that `.venv` on Linux does not install | none |
| F-02 | **High** | setuptools vendors third-party packages, and its licence check has to cover them; at least one (recalled: `autocommand`) is reported as LGPL | none |
| F-03 | Med | The scan's safe list is broader than the project rule (MIT, Apache-2.0 and BSD-2/3 only); exit 0 does not prove compliance | none |
| F-04 | Med | Order of steps: the scan needs installed METADATA, while the rule says read the licence *before* installing. The records file has no home | none |
| F-05 | Med | `yaml.safe_load` keeps the last of two duplicate keys silently, which defeats the strict-schema principle | Q3 |
| F-06 | Med | Silent skips (`.YAML`, subdirectories, other files) and unwanted reads (dotfiles such as macOS `._x.yaml`) | Q3 |
| F-07 | Med | Integers above int64 raise `OverflowError`, not `SchemaError`; "not bool" is stated for only some int fields | Q1 |
| F-08 | Med | The id grammar `[^\s]+` admits `/`, `..`, control characters and NUL, which reach later file-writing exporters | none |
| F-09 | Low | Forward fit: `aliases` carries no visibility (LV-CHK-005), and there is no time for a status change (LV-CHK-001) | Q2 |
| F-10 | Low | A killed compile leaves `lorevault.db.tmp-*` and `-journal` files, which are not gitignored | none |
| F-11 | Low | Cross-platform sort: non-ASCII file names (NFC vs NFD) change insert order and observation ids | Q3 |
| F-12 | Low | `SchemaError` messages must not echo an offending value without a bound (YAML alias expansion) | none |
| F-13 | Low | The 3.11 floor is unguarded; a stdlib `ast` feature-version test is cheap; H100 later requires 3.11 runs | none |
| F-14 | Low | The tie-break for observations with the same `(observer, known_from_session)` is undocumented; ids move when files are renamed | none |
| F-15 | Low | US-007's "exactly" clashes with `sqlite_sequence`, which `AUTOINCREMENT` creates | none |
| F-16 | Low | Placing team-authored input in `tests/fixtures/` against the "only the person promotes to fixtures" culture rule; hook not checked | none |
| F-17 | Low | The `SOURCES.yml` entry's "normal path" is unspecified; `hyper_data.py` writes no tracked file | none |
| F-18 | Low | No slice names the heavy-job lease command | none |
| F-19 | Low | The privacy gate covers only this machine's `$HOME`; hostnames and the username are not scanned | none |
| F-20 | Info | "Zhentarim" waits on TJ; keep the rename to one line of fixture | Zhentarim |

---

### 1. Introduction & Goals Analysis

* **Clarifying Questions:**
  - Does "shape, never meaning" admit one exception, an int range bound (F-07)? A range bound is
    a shape constraint of the storage, not a semantic check, so I read it as consistent.
* **What-If Scenarios:**
  - A DM writes two `status:` lines in one file while editing. PyYAML keeps the last one, and the
    first-written canon disappears without an error (F-05). The draft promises that "a typo cannot
    silently drop canon"; this is the one path where it still can.
* **Points for Improvement:**
  - **F-05 (Med).** Load with a `yaml.SafeLoader` subclass whose mapping constructor raises on a
    duplicate key. That makes it §5.4.4 case 9, with its own test. It is still `safe_load`
    semantics (no arbitrary tags). If Q3 changes to many records per file, the same loader still
    applies.

### 2. Confidence Mandate Analysis

* **Clarifying Questions:**
  - The table of decisions the architect settled has no row for the build backend's licence
    (F-02), the lock's platform scope (F-01) or the 3.11 test strategy (F-13). Who decides them,
    resolve or TJ?
* **What-If Scenarios:**
  - TJ answers Q1 = B (string dates). F-07's int bound then no longer applies to `world_time`, and
    v0.2's `order_by="world_start"` sorts strings lexically. That is R1 territory; no new finding.
* **Points for Improvement:**
  - Name which findings would change under each open answer. The Summary's "Depends on" column does
    that for this report.

### 3. Scope Analysis

* **Clarifying Questions:**
  - The scope includes `uv.lock`. Does the lock target every platform, or only Linux and macOS (F-01)?
    The project's platform rule is Linux and macOS, and §3 lists Windows as out of scope.
* **What-If Scenarios:**
  - `tests/fixtures/sample_vault/` is written by a seat. The culture says the person alone promotes
    into `tests/fixtures/` (F-16).
* **Points for Improvement:**
  - **F-16 (Low).** The draft's reasoning holds: this is a hand-authored *input*, and the handoff fixes
    its path (MH tree, H020 acceptance). Have the lead confirm that reading once, and check that no
    repo hook blocks seat writes to `tests/fixtures/`. I could not read the hooks (`unknown`).

### 4. User Stories Analysis

* **Clarifying Questions:**
  - US-002: which venv does the scan read? `hyper_scans.py licences` defaults to `.venv`, while
    US-001's gate is a "fresh venv" for `pip`. The two are different environments (F-01, F-04).
  - US-007: "exactly the §5.5 columns", and must `sqlite_master` hold only those objects? With
    `AUTOINCREMENT` SQLite also creates `sqlite_sequence` (F-15).
  - US-013: what command takes the heavy-job lease (F-18)?
* **What-If Scenarios:**
  - **F-01 (High).** pytest's dependency tree includes, as I recall (verify), `colorama` with the marker
    `sys_platform == "win32"`. A default `uv lock` resolves for every platform, so `uv.lock` lists
    colorama. `uv sync` on Linux does not install it, and the scan then reports "not installed here".
    `exit_code` maps that to 3. As written, gate step 3 can never exit 0 on this host.
  - **F-03 (Med).** A dependency licensed ISC, PSF-2.0 or Unlicense is "safe" to the scan (its list is
    the culture's wider one). It breaks the project rule, "MIT, Apache-2.0 or BSD-2/3-Clause only".
    US-002's exit 0 would pass it.
* **Points for Improvement:**
  - **F-01:** add `[tool.uv] environments = ["sys_platform == 'linux'", "sys_platform == 'darwin'"]`
    to `pyproject.toml`. That lets the lock match the platform rule and removes win32-only packages.
    The alternative is a `--records` file entry for each package not installed here. Either way, state
    in US-002 that the scan runs against the `uv sync --extra dev` `.venv`. Verify by running the gate.
  - **F-03:** US-002 adds an explicit assertion that every recorded licence is MIT, Apache-2.0,
    BSD-2-Clause or BSD-3-Clause, or an `OR` expression containing one of them (for example
    `packaging`, recalled as `Apache-2.0 OR BSD-2-Clause`). Anything else is escalated to TJ.
  - **F-15:** US-007 asserts the four tables and the index, and allows `sqlite_sequence`.

### 5. Technical Specifications Analysis

#### 5.1–5.2 Architecture and blast radius
* **Clarifying Questions:** none. The `schema.py`/`compiler.py` split is clean. The proposed nodes put
  test files in no node. Is that intended, or should `tests/test_*.py` join their atomic nodes'
  `files:` so the blast radius sees them?
* **What-If Scenarios:** none beyond F-10.
* **Points for Improvement:** none.

#### 5.4 YAML record contract
* **Clarifying Questions:**
  - Must a file in `entities/` or `events/` that is neither `*.yaml` nor `*.yml` be ignored or be an
    error? Examples: `Duke.YAML`, `notes.md`, `x.yaml.bak`, `.DS_Store`, `.gitkeep`. So must a
    subdirectory, such as `entities/npcs/`?
  - Does every int field reject `bool`? The draft says "(not bool)" only for `created_session` and
    `session_recorded`. It does not say so for `world_time.start/end`, `known_from_session` or
    `line_range`.
* **What-If Scenarios:**
  - **F-06 (Med).** A DM organises `entities/npcs/*.yaml`. Every file there is silently skipped, so a
    whole class of canon is missing with no error, which is the failure the draft rules out for
    `.yml`. Separately, `Path.glob("*.yaml")` matches dotfiles. Copying a vault through a non-APFS
    volume (exFAT, SMB) on macOS creates `._Duke.yaml` AppleDouble files. Those are binary, fail
    UTF-8 decoding, and abort the compile with a `SchemaError` that names a file the DM never wrote.
    An Emacs lock `.#x.yaml` is a dangling symlink and raises `FileNotFoundError`, not `SchemaError`.
  - **F-07 (Med).** `created_session: 99999999999999999999` passes "int ≥ 0". The insert then raises
    `OverflowError: Python int too large to convert to SQLite INTEGER`, outside the `SchemaError`
    contract (US-005), and the message has no path or field.
  - **F-08 (Med).** `id: "npc:../../etc"`, `id: "item:a/b"` or an id with `\x00` or `\x1b` matches
    `^[a-z][a-z0-9_]*:[^\s]+$`. H050 maps ids to files through a SHA-256 hash (safe), but its Markdown
    recaps and any file named from an id are not specified yet. A control character also reaches
    terminal output in error messages.
  - **F-12 (Low).** A YAML alias bomb in a field that should be a string fails the type check. If the
    error message renders `repr(value)`, the expansion happens while the message is formatted.
  - **F-09 (Low; Q2).** H030's LV-CHK-005 tests for "`dm`-only aliases", and `aliases` is a flat
    `list[str]` with no visibility. LV-CHK-001 says "a later `world_start`" for a deceased entity, but
    an entity carries no time for its status change. With strict unknown-key rejection, v0.3 will
    have to change the entity format. That is allowed by R2, but moving `aliases` from `list[str]` to
    a list of mappings would break every existing vault file.
* **Points for Improvement:**
  - **F-06:** Inside `entities/` and `events/`, skip dotfiles (`name.startswith(".")`). Make every other
    entry that is not a regular `*.yaml` file a `SchemaError`, subdirectories included. That is
    deterministic and never silent. List it as a §5.4.4 case with tests. Alternatively, list an
    explicit ignore set. Either way, decide it; do not leave it to the builder. Also consider reading
    with `encoding="utf-8-sig"`, so a BOM from a Windows-made file is not a type trap.
  - **F-07:** Every int field rejects `bool` and must lie in [−2⁶³, 2⁶³−1]. `created_session`,
    `session_recorded`, `known_from_session` and `line_range` must also be ≥ 0, or ≥ 1 for
    `line_range`. Add the bound as §5.4.4 case 2 with a test. Under Q1 = A, `world_time.start/end` get
    the same int64 bound and may be negative.
  - **F-08:** Restrict the part after the prefix to printable, non-whitespace text without `/`, `\`
    or control characters. A candidate is `^[a-z][a-z0-9_]*:[A-Za-z0-9_.:\-]+$`, which still admits any
    plausible v0.4 provisional form. If resolve wants Unicode names in ids, at least exclude `/`, `\`,
    `..` and characters in Unicode category `C*`.
  - **F-12:** In messages, render at most a type name and a bounded prefix (for example 60 characters)
    of a scalar, never a container.
  - **F-09:** No change is needed in v0.1.0, which is not scope creep. Record in `docs/schema.md` that
    v0.3.0 may extend `aliases` and the entity lifecycle fields, and have resolve state which
    direction it prefers, so v0.1.0 fixtures do not have to be rewritten later.

#### 5.5 SQLite contract
* **Clarifying Questions:**
  - Two observations in one event with the same `observer` and `known_from_session`: are they allowed?
    H020's CTE breaks ties with `o.id DESC`, which makes the later list position win.
* **What-If Scenarios:**
  - **F-10 (Low).** `SIGKILL` or a power loss mid-build skips the `finally`.
    `lorevault.db.tmp-<random>` (and its `-journal`) stays in the working tree. `.gitignore` names
    only `lorevault.db`, so a `git add .` by a human would stage it. The privacy scan does not catch
    it, because it is binary and not a path.
  - **F-14 (Low).** Renaming a file, or reordering files, renumbers every later observation `id`.
    Nothing in v0.1.0 to v1.0.0 stores observation ids, but someone could start doing so.
  - A stale `lorevault.db-journal` that belongs to the *old* file, left by an external writer that
    crashed, survives `os.replace`. SQLite could then treat it as a hot journal for the new file. The
    risk is low, because only the compiler writes the db. Removing `db_path`'s
    `-journal`/`-wal`/`-shm` sidecars before the swap closes it.
* **Points for Improvement:**
  - **F-10:** Ignore `lorevault.db*` (or add `*.tmp-*`), and name the temp file with a fixed,
    ignorable pattern. Extend US-003's `git check-ignore` with a temp-name example.
  - **F-14:** `docs/schema.md` states that the observation `id` is an insertion ordinal and not a
    stable identifier, and that within one event a later list entry wins a tie. Alternatively, reject
    a duplicate `(observer, known_from_session)` in one event as §5.4.4 case 8b. Resolve picks one.
  - Python 3.13 and later emit `ResourceWarning` for an unclosed `sqlite3.Connection`. Tests should
    close the returned connection, or the suite becomes noisy on the host's 3.14.

#### 5.6 Packaging & dependencies
* **Clarifying Questions:**
  - Where does the licence record live in a form the scan can use? `--records` takes a YAML file with
    `licence_records: [{name, version, licence, how_read}]`. Is that file tracked (for example
    `docs/licences.yml`) or only in the slice proof?
  - `.agents/schemas/project-templates/pyproject.toml` exists (it sets ruff and has no
    `[build-system]`). Does the scaffold start from it? The draft does not say.
* **What-If Scenarios:**
  - **F-02 (High).** setuptools ships vendored third-party packages under `setuptools/_vendor/`, each
    under its own licence. As I recall (verify; I did not read it), the vendored set has included
    `autocommand`, which is reported as LGPL-3.0. TJ's brief says "Anything else (tools included)
    needs a licence check", and the project rule says no copyleft. Checking only setuptools'
    top-level MIT would record the build path as clean when it may not be.
  - **F-04 (Med).** The scan judges packages *after* installation: "read its licence before installing
    it" is its own message for a missing package. If the builder runs `uv sync` first and the scan
    second, every package is installed (and on disk) before anyone reads its licence. That breaks the
    order the rule sets.
* **Points for Improvement:**
  - **F-02:** The licence check for the build backend covers its vendored licences, read from the
    package's licence files and metadata, never its code. If any vendored licence is not on the
    project list, take it to TJ, or switch backends. `flit_core` is a candidate to check first. As
    I recall it is BSD-3-Clause with no runtime dependencies and supports PEP 639 `license` and
    `license-files` (verify both). `hatchling` pulls in `pathspec` (recalled as MPL-2.0), which is not
    safe.
  - **F-04:** Write the order into slice 1. (a) Read each package's licence from its PyPI landing page
    or JSON metadata, for the exact locked version. (b) Write the records file. (c) `uv sync --extra
    dev`. (d) Run `hyper_scans.py licences --records <file>` to confirm against the installed
    METADATA. Add uv itself (the host tool) to the records with a reason, as the brief asks.
  - **F-13 (Low).** Add a test that runs `ast.parse(src, feature_version=(3, 11))` over
    `src/lorevault/**/*.py`. It is stdlib, needs no download, and catches post-3.11 syntax.
    stdlib APIs newer than 3.11 stay unguarded. H100 acceptance 3 ("under Python 3.11+") will need a
    real 3.11 run by v1.0.0, so resolve should record now which release takes that step. A
    `uv python install` download needs its own licence check (the interpreter build bundles
    third-party libraries).

#### 5.7–5.8 README, CHANGELOG and release gate
* **Clarifying Questions:**
  - Gate step 2 (`pip install -e ".[dev]"` in a fresh venv) and step 3 (scan of `.venv`) use
    different environments. Is that intended? Yes, as I read it, but say so (F-01).
  - Which command is "the host heavy-job queue lease" (F-18)? Without it, the builder will either
    skip the lease or invent one.
* **What-If Scenarios:**
  - **F-19 (Low).** `home-paths` keys on `$HOME` (`hyper_scans.py` line 328), and no `hacf.homePaths`
    is set in this clone. A fixture, a README example or a test comment containing the host's name or
    the login outside a home path passes the gate. CLAUDE.md bans hostnames in tracked files.
* **Points for Improvement:**
  - **F-18:** Name the lease command, or the file that documents it, in §5.8 and US-013.
  - **F-19:** Add one gate line: `git grep -n -i -e "$(hostname)"` over the range's added files,
    expecting no hits, run locally. The hostname never goes into a tracked file or the report.
    Alternatively, accept the gap and say so.
  - The README checker (`hyper_readme.py`) agrees with §5.7: the pitch markers, a `## … Features`
    heading without a version and `### … (v0.1.0)` subsections, Built/Planned coverage against the
    dated CHANGELOG headings, and `### Data licence` read through `hyper_data.release_check`. I found
    no conflict.

#### 5.9 Fixture vault
* **Clarifying Questions:**
  - Which exact `SOURCES.yml` shape? The existing entry uses `glob`, `verdict`, `provenance`,
    `checked{by,on,how}` and `allow_overlap`. Does the fixture glob need `allow_overlap`?
* **What-If Scenarios:**
  - **F-17 (Low).** "Through the data guard's normal path" has no meaning in the tools:
    `hyper_data.py` "never writes a tracked file", so the entry is hand-edited. A malformed entry
    makes the pre-commit or pre-push guard refuse every later commit.
  - **F-20 (Info; Zhentarim).** If TJ says no, the projection text, the entity id, H020's
    acceptance wording and README examples could all carry the name.
* **Points for Improvement:**
  - **F-17:** Spell out the entry in §5.9. Gate it with `hyper_data.py validate` plus
    `hyper_data.py verdict tests/fixtures/sample_vault/entities/<one>.yaml`, which must report `own`.
  - **F-20:** Keep the name in exactly two places: `faction:zhentarim` and the session-12 projection.
    Never use it in README or docs examples. A rename is then one fixture edit and one test constant.

### 6. Negative Constraints Analysis
* **Clarifying Questions:** "DO NOT use … a subprocess in `src/lorevault/`" matches v0.1.0, but H040
  requires `subprocess` for `git_ops.py`. Is the constraint scoped to v0.1.0? It reads as permanent.
* **What-If Scenarios:** none new.
* **Points for Improvement:** Add "in v0.1.0" to the subprocess line, so a later draft does not inherit
  it as a contradiction.

### 7. Risks & Mitigation Analysis
* **Clarifying Questions:** R3 leaves the 3.11 decision to "red team or resolve". My recommendation is
  F-13 for v0.1.0 (the `ast` guard), plus a CHANGELOG line saying tests ran on 3.14 only.
* **What-If Scenarios:** R7's macOS claim is untested, and F-06 (AppleDouble) and F-11 are concrete
  macOS failure modes for it.
* **Points for Improvement:**
  - **F-11 (Low; Q3).** HFS+ stores names in NFD, and Linux keeps them as written (usually NFC). A
    vault with a file such as `café.yaml` sorts differently on each, so observation ids and the dump
    differ. Either restrict vault file names to ASCII (a `SchemaError` otherwise) or sort by
    `unicodedata.normalize("NFC", name)`. Add a test.
  - Add R10 (F-01/F-02): the licence gate depends on the lock's platform scope and on the backend's
    vendored licences.

### 8. Success Metrics Analysis
* **Clarifying Questions:** The 10 s sanity number names no file sizes. That is fine for a
  non-binding number.
* **What-If Scenarios:** none.
* **Points for Improvement:** None beyond the fact that "6 of 6 checks exit 0" depends on F-01's fix.
  Without it, step 3 exits 3.

---

## For resolve

Must settle before compiling: F-01, F-02, F-04 (licence gate and order), and F-05, F-06, F-07, F-08
(they change §5.4.4's case list and tests). The rest can be one line each in the slice SPECs.
Under the culture, F-02's backend choice and any licence that is not on the project list (F-03) go to TJ.

Next step: the lead routes this report to `/hyper-resolve`.

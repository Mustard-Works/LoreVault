---
id: OPR.99.0.1.4
slice: 04-compiler
mission: v010
status: active
stage: wip
verified: "2026-12-28 against scaffold (hyper_scope slice create)"
created: "2026-12-28"
intent: "Implement compile_vault: strict file discovery, validation through schema.py, and the four handoff tables plus idx_obs_lookup built in a temp file that atomically replaces db_path (PROVISIONAL on Q1, Q3)."
depends_on: [OPR.99.0.1.3]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: vault_compiler
parent: lorevault
hacf_touches: [src/lorevault/compiler.py, src/lorevault/__init__.py, tests/test_compiler.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_compiler.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Compiler

## Intent

Implement `compile_vault(vault_dir, db_path)`: discover vault files by the strict file rules, validate them through `schema.py`, and build the four handoff tables and `idx_obs_lookup` into a temp file that atomically replaces `db_path`, leaving the old index untouched on any failure.

## Covers

US5, US6, US7, US10

## 1. The Confidence Mandate

**Score: 9/10.** The DDL, row encoding, insert order and file handling are pinned in mission §5.4.1
and §5.5. **PROVISIONAL** on TJ's answers (`qitem-20261228082928-99de745ff19df321`), compiled
with the Recommended options:

- **Q1 = A.** `world_start`/`world_end` have INTEGER affinity. Under **B** they become TEXT, under
  **C** REAL; the DDL test changes with them. Nothing else here changes.
- **Q3 = A.** One record per file. Under **B**: records are inserted in (file-sort order, list
  index) order, the duplicate-id message names file and index, and the error path carries
  `[index]`.
- Q2 does not affect this slice (status is stored as written).

## Mini-requirements

1. US5 (file-level half): `compile_vault` raises `SchemaError` for §5.4.4 case 6's undecodable
   bytes (a `*.yaml` file that is not valid UTF-8; `.path` is its vault-relative path, the message
   holds no absolute path, and the build leaves no partial DB), case 7 (duplicate id
   within `entities/` or `events/`, naming both files) and case 10 (a disallowed directory entry:
   `.yml`, `Duke.YAML`, `notes.md`, `x.yaml.bak`, a subdirectory, a dangling symlink), while
   dotfiles (`.gitkeep`, `._x.yaml`, `.DS_Store`) are skipped; a UTF-8 BOM file compiles.
2. US6: a `tmp_path` vault with an incidence to a missing entity, a `supersedes` to a missing
   event and `status: merged` without `merged_into` compiles, and those rows are present as written.
3. US7: after a compile, `sqlite_master` holds the four tables with exactly the §5.5.1 columns in
   order and `idx_obs_lookup ON observations(observer, known_from_session)`, and otherwise only
   `sqlite_sequence` and `sqlite_autoindex_*` entries.
4. US10: with an existing `db_path` and a vault that fails, `SchemaError` propagates, the old
   file's bytes are unchanged and no `*.tmp-*` file remains in the directory; a successful compile
   replaces the file and leaves no `-journal`/`-wal`/`-shm` sidecar of `db_path` or the temp file.

## 3. Implementation Plan (Task List)

- [x] Task 1: `discover(vault_dir) -> list[tuple[str, Path]]` per subdirectory (`entities`, then
  `events`): missing subdir is empty; skip names starting with `.`; any other entry that is not a
  regular file named `*.yaml` (lowercase, exact suffix) is `SchemaError` (case 10); sort by
  `(unicodedata.normalize("NFC", name), name)`; vault-relative POSIX paths for messages.
- [x] Task 2: Read bytes, decode `utf-8-sig` (a `UnicodeDecodeError` → `SchemaError` whose `.path`
  is the vault-relative path; case 6, undecodable bytes), call
  `schema.load_record` and `parse_entity`/`parse_event`. Check duplicate ids per directory (case 7).
- [x] Task 3: The §5.5.1 DDL verbatim and the §5.5.2 row encoding (canonical JSON, insert order).
- [x] Task 4: File handling per §5.5.4: check `db_path.parent` exists; temp
  `<db_path.name>.tmp-<secrets.token_hex(8)>`; one transaction; close; remove `db_path`'s
  `-journal`/`-wal`/`-shm`; `os.replace`; return `sqlite3.connect(db_path)`. On any exception remove
  the temp file and its `-journal` in `finally`, then re-raise.
- [x] Task 5: `lorevault/__init__.py` exports `compile_vault` and `SchemaError` with
  `__all__ = ["__version__", "compile_vault", "SchemaError"]`. Signature exactly
  `def compile_vault(vault_dir: Path, db_path: Path) -> sqlite3.Connection`.
- [x] Task 6: `tests/test_compiler.py` (vaults built in `tmp_path`): `dump_tables()` helper
  (§5.5.3); tests for case 6 (undecodable bytes, e.g. `b"id: \xff\xfe\n"`), case 7 and every
  case-10 variant and the dotfile skips; BOM; NFC/NFD names
  (`café.yaml` written both ways in two vaults give the same order); US6; US7 (`PRAGMA table_info`
  per table and the `sqlite_master` inventory); US10 failure and success paths, including a
  planted stale `lorevault.db-journal` that is gone after success; an empty vault and a vault with
  no `events/` both compile to empty tables. Every test closes the connections it opens.
- [x] Task 7: Run the whole `tests/` tree through the host's heavy-job queue (lease).

## 4. The Negative Space (Constraints)

- **DO NOT** declare FOREIGN KEYs or reject dangling references, missing `supersedes` targets or
  status/field inconsistencies.
- **DO NOT** read `sessions/` or any directory but `entities/` and `events/`.
- **DO NOT** change column names, order or the index definition from §5.5.1.
- **DO NOT** use WAL mode, a subprocess, network access, or `shell=True`.
- **DO NOT** auto-create `db_path.parent` or write anywhere but `db_path`'s directory.
- **DO NOT** add the fixture vault here (slice 05).

## Proof contract

- [ ] `pytest tests/test_compiler.py` exits 0 via the lease, with named tests for cases 6 (undecodable bytes), 7 and 10, US6, US7 and US10.
- [ ] The US10 test shows the old db's SHA-256 unchanged after a failed compile and no `*.tmp-*` left behind.
- [ ] The case 6 test writes `entities/bad.yaml` with invalid UTF-8 bytes and shows `SchemaError` with `.path == "entities/bad.yaml"`, no absolute path in `str(err)`, and no partial DB: a pre-existing `db_path` keeps its SHA-256, a fresh `db_path` is not created, and no `*.tmp-*` remains.
- [ ] A test asserts `list(inspect.signature(lorevault.compile_vault).parameters) == ["vault_dir", "db_path"]` and `typing.get_type_hints(lorevault.compile_vault) == {"vault_dir": Path, "db_path": Path, "return": sqlite3.Connection}`.
- [ ] `grep -n -E 'FOREIGN|REFERENCES|subprocess|shell=True' src/lorevault/compiler.py` finds nothing.

## Source material

- `missions/v010/SPEC.md` §5.1, §5.4.1, §5.4.4 (cases 6 undecodable bytes, 7, 10), §5.5, §5.10 R6, R10, R11, R15, R24.
- `docs/handoff/v0.1.0.md` (SQLite schema, signature, sorted order).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.1.3 (slice 03: `schema.py`, `SchemaError`, the strict loader).

"""Vault compiler: a directory of YAML records becomes a SQLite index.

``compile_vault`` finds the record files, validates each through ``schema.py`` and writes the
tables into a temporary file that atomically replaces the index. A failed compile never touches
the previous index. This module knows files and rows; the meaning of a record lives in
``schema.py``.
"""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lorevault.schema import (
    EntityRecord,
    EventRecord,
    Provenance,
    SchemaError,
    describe,
    load_record,
    parse_entity,
    parse_event,
)

# Column names and order are the handoff's contract. No constraint links tables: a dangling
# reference is data.
DDL = (
    "CREATE TABLE entities(id TEXT PRIMARY KEY, type TEXT NOT NULL, name TEXT NOT NULL,"
    " aliases_json TEXT NOT NULL, status TEXT NOT NULL, merged_into TEXT,"
    " tags_json TEXT NOT NULL, created_session INTEGER NOT NULL, provenance_json TEXT)",
    "CREATE TABLE hyperedges(id TEXT PRIMARY KEY, kind TEXT NOT NULL, summary TEXT NOT NULL,"
    " world_calendar TEXT, world_start INTEGER, world_end INTEGER,"
    " session_recorded INTEGER NOT NULL, status TEXT NOT NULL, supersedes TEXT,"
    " provenance_json TEXT)",
    "CREATE TABLE incidences(edge_id TEXT NOT NULL, entity_id TEXT NOT NULL, role TEXT NOT NULL,"
    " PRIMARY KEY (edge_id, entity_id, role))",
    "CREATE TABLE observations(id INTEGER PRIMARY KEY AUTOINCREMENT, edge_id TEXT NOT NULL,"
    " observer TEXT NOT NULL, known_from_session INTEGER NOT NULL, certainty TEXT NOT NULL,"
    " projection TEXT NOT NULL)",
    "CREATE INDEX idx_obs_lookup ON observations(observer, known_from_session)",
    # Added in v0.2.0 (add-only): the entities an observer associates with the event. No
    # foreign-key constraint and no index: a dangling id is data (ADR-0003), and nothing is
    # added to the v0.1.0 DDL.
    "CREATE TABLE observation_about(observation_id INTEGER NOT NULL, entity_id TEXT NOT NULL,"
    " PRIMARY KEY (observation_id, entity_id))",
)


@dataclass(frozen=True)
class _Loaded:
    """A validated record and the vault-relative path of the file it came from."""

    path: str
    record: Any


def discover(vault_dir: Path, subdir: str) -> list[tuple[str, Path]]:
    """List the record files of one vault subdirectory, in compile order.

    Names starting with ``.`` are skipped. Every other entry must be a regular file (after
    following symlinks) named ``*.yaml`` in lowercase; anything else is an error, never skipped.

    Args:
        vault_dir: The vault root.
        subdir: ``"entities"`` or ``"events"``.

    Returns:
        ``(vault-relative POSIX path, file path)`` pairs sorted by NFC-normalised name, then by
        the raw name. A missing subdirectory gives an empty list.

    Raises:
        SchemaError: For an entry the rules do not allow.
    """
    directory = vault_dir / subdir
    if not directory.exists() and not directory.is_symlink():
        return []
    if not directory.is_dir():
        raise SchemaError(subdir, None, "expected a directory")
    names = sorted(
        (entry.name for entry in os.scandir(directory) if not entry.name.startswith(".")),
        key=lambda name: (unicodedata.normalize("NFC", name), name),
    )
    found: list[tuple[str, Path]] = []
    for name in names:
        rel = f"{subdir}/{name}"
        path = directory / name
        if not path.is_file():
            raise SchemaError(rel, None, "not a regular file")
        if not name.endswith(".yaml"):
            raise SchemaError(rel, None, "file name must end in .yaml (lowercase)")
        found.append((rel, path))
    return found


def _read_text(rel: str, path: Path) -> str:
    """Read a file as UTF-8, accepting a byte order mark."""
    try:
        return path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as err:
        raise SchemaError(rel, None, f"not valid UTF-8 (byte {err.start})") from None


def _load_all(vault_dir: Path, subdir: str, parse: Any) -> list[_Loaded]:
    """Load and validate every file of a subdirectory, rejecting a repeated id."""
    loaded: list[_Loaded] = []
    first_seen: dict[str, str] = {}
    for rel, path in discover(vault_dir, subdir):
        record = parse(load_record(_read_text(rel, path), rel), rel)
        earlier = first_seen.get(record.id)
        if earlier is not None:
            raise SchemaError(rel, "id", f"duplicate {describe(record.id)}; also in {earlier}")
        first_seen[record.id] = rel
        loaded.append(_Loaded(rel, record))
    return loaded


def _json(value: Any) -> str:
    """Encode a JSON column: sorted keys, no spaces, non-ASCII kept."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _provenance_json(provenance: Provenance | None) -> str | None:
    """Encode a provenance block with only the keys the author wrote, or None when absent."""
    if provenance is None:
        return None
    data: dict[str, Any] = {}
    if provenance.source_file is not None:
        data["source_file"] = provenance.source_file
    if provenance.line_range is not None:
        data["line_range"] = list(provenance.line_range)
    if provenance.confidence is not None:
        data["confidence"] = provenance.confidence
    return _json(data)


def _insert_entity(conn: sqlite3.Connection, e: EntityRecord) -> None:
    conn.execute(
        "INSERT INTO entities VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            e.id,
            e.type,
            e.name,
            _json(list(e.aliases)),
            e.status,
            e.merged_into,
            _json(list(e.tags)),
            e.created_session,
            _provenance_json(e.provenance),
        ),
    )


def _insert_event(conn: sqlite3.Connection, e: EventRecord) -> None:
    wt = e.world_time
    conn.execute(
        "INSERT INTO hyperedges VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            e.id,
            e.kind,
            e.summary,
            wt.calendar if wt else None,
            wt.start if wt else None,
            wt.end if wt else None,
            e.session_recorded,
            e.status,
            e.supersedes,
            _provenance_json(e.provenance),
        ),
    )
    for inc in e.incidences:
        conn.execute("INSERT INTO incidences VALUES (?, ?, ?)", (e.id, inc.entity, inc.role))
    for obs in e.observations:
        cursor = conn.execute(
            "INSERT INTO observations(edge_id, observer, known_from_session, certainty,"
            " projection) VALUES (?, ?, ?, ?, ?)",
            (e.id, obs.observer, obs.known_from_session, obs.certainty, obs.projection),
        )
        for entity_id in sorted(obs.about):
            conn.execute(
                "INSERT INTO observation_about VALUES (?, ?)", (cursor.lastrowid, entity_id)
            )


def _build(tmp: Path, entities: list[_Loaded], events: list[_Loaded]) -> None:
    """Write every table into a fresh database file, in one transaction."""
    conn = sqlite3.connect(tmp, isolation_level=None)
    try:
        conn.execute("BEGIN")
        for statement in DDL:
            conn.execute(statement)
        for item in entities:
            _insert_entity(conn, item.record)
        for item in events:
            _insert_event(conn, item.record)
        conn.execute("COMMIT")
    finally:
        conn.close()


def compile_vault(vault_dir: Path, db_path: Path) -> sqlite3.Connection:
    """Compile a vault directory into a SQLite index at ``db_path``.

    Reads only ``entities/`` and ``events/``. The index is built in a temporary file beside
    ``db_path`` and swapped in atomically, so a failed compile leaves any existing index as it
    was.

    Args:
        vault_dir: The vault root; it must exist and be a directory.
        db_path: Where the index goes; its parent directory must already exist.

    Returns:
        An open connection to the new index. The caller closes it.

    Raises:
        FileNotFoundError: ``vault_dir`` or ``db_path``'s parent does not exist.
        NotADirectoryError: ``vault_dir`` or ``db_path``'s parent is not a directory.
        SchemaError: A file or record breaks the rules in ``docs/schema.md``.
    """
    vault_dir = Path(vault_dir)
    db_path = Path(db_path)
    if not vault_dir.exists():
        raise FileNotFoundError("vault directory does not exist")
    if not vault_dir.is_dir():
        raise NotADirectoryError("vault path is not a directory")
    parent = db_path.parent
    if not parent.exists():
        raise FileNotFoundError("the database directory does not exist")
    if not parent.is_dir():
        raise NotADirectoryError("the database directory path is not a directory")

    entities = _load_all(vault_dir, "entities", parse_entity)
    events = _load_all(vault_dir, "events", parse_event)

    tmp = db_path.with_name(f"{db_path.name}.tmp-{secrets.token_hex(8)}")
    try:
        _build(tmp, entities, events)
        for suffix in ("-journal", "-wal", "-shm"):
            Path(f"{db_path}{suffix}").unlink(missing_ok=True)
        os.replace(tmp, db_path)
    finally:
        tmp.unlink(missing_ok=True)
        Path(f"{tmp}-journal").unlink(missing_ok=True)
    return sqlite3.connect(db_path)

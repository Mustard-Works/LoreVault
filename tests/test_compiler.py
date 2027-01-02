"""Compiler: file discovery, the four tables, the atomic swap and the public signature."""

import hashlib
import inspect
import json
import sqlite3
import typing
from pathlib import Path

import pytest

import lorevault
from lorevault import SchemaError, compile_vault

ENTITY_TEXT = "id: npc:a\ntype: npc\nname: A\ncreated_session: 1\n"
EVENT_TEXT = "id: evt:a\nkind: event\nsummary: S\nsession_recorded: 1\n"

TABLES = ("entities", "hyperedges", "incidences", "observations", "observation_about")
ORDER = {
    "entities": "id",
    "hyperedges": "id",
    "incidences": "edge_id, entity_id, role",
    "observations": "id",
    "observation_about": "observation_id, entity_id",
}


def dump_tables(conn):
    """Return every row of the tables as JSON lines, in primary-key order."""
    lines = []
    for table in TABLES:
        for row in conn.execute(f"SELECT * FROM {table} ORDER BY {ORDER[table]}"):
            lines.append(json.dumps(list(row)))
    return "\n".join(lines)


def sha(path):
    """SHA-256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_vault(root, entities=None, events=None):
    """Write a vault under root from {name: text-or-bytes} maps; None leaves the dir out."""
    for sub, files in (("entities", entities), ("events", events)):
        if files is None:
            continue
        (root / sub).mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            data = content if isinstance(content, bytes) else content.encode("utf-8")
            (root / sub / name).write_bytes(data)
    return root


def compiled(vault, db):
    """Compile, dump the tables and close the connection."""
    conn = compile_vault(vault, db)
    try:
        return dump_tables(conn)
    finally:
        conn.close()


def fails(vault, db):
    """Compile a vault that must fail and return the SchemaError."""
    with pytest.raises(SchemaError) as info:
        compile_vault(vault, db).close()
    return info.value


@pytest.fixture
def db(tmp_path):
    """A db path in its own directory, so leftovers are easy to list."""
    folder = tmp_path / "out"
    folder.mkdir()
    return folder / "lorevault.db"


@pytest.fixture
def vault(tmp_path):
    """An empty vault root."""
    root = tmp_path / "vault"
    root.mkdir()
    return root


def leftovers(db):
    """Names beside db_path other than db_path itself."""
    return sorted(p.name for p in db.parent.iterdir() if p != db)


# --- public signature --------------------------------------------------------------------


def test_signature_is_exact():
    assert list(inspect.signature(lorevault.compile_vault).parameters) == ["vault_dir", "db_path"]
    assert typing.get_type_hints(lorevault.compile_vault) == {
        "vault_dir": Path,
        "db_path": Path,
        "return": sqlite3.Connection,
    }
    assert lorevault.__all__ == [
        "__version__",
        "compile_vault",
        "SchemaError",
        "what_does_observer_know",
        "get_entity_history",
        "get_timeline",
        "Conflict",
        "run_all_checks",
        "append_quarantine_queue",
        "resolve_entity",
        "ingest_session",
        "load_candidates",
        "Resolution",
        "IngestResult",
        "commit_session",
        "rollback_session",
        "dirty_paths",
        "ingested_sessions",
        "GitError",
    ]
    assert lorevault.SchemaError is SchemaError


# --- case 6: undecodable bytes -----------------------------------------------------------


def test_case6_undecodable_bytes_fresh_db(vault, db):
    make_vault(vault, entities={"bad.yaml": b"id: \xff\xfe\n"})
    err = fails(vault, db)
    assert err.path == "entities/bad.yaml"
    assert str(vault) not in str(err)
    assert not str(err).startswith("/")
    assert not db.exists()
    assert leftovers(db) == []


def test_case6_undecodable_bytes_keeps_existing_db(vault, db):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT})
    compile_vault(vault, db).close()
    before = sha(db)
    (vault / "entities" / "bad.yaml").write_bytes(b"id: \xff\xfe\n")
    err = fails(vault, db)
    assert err.path == "entities/bad.yaml"
    assert str(vault) not in str(err)
    assert sha(db) == before
    assert leftovers(db) == []


# --- case 7: duplicate ids ---------------------------------------------------------------


def test_case7_duplicate_entity_id_names_both_files(vault, db):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT, "b.yaml": ENTITY_TEXT})
    err = fails(vault, db)
    assert err.path == "entities/b.yaml"
    assert "entities/a.yaml" in str(err)
    assert "entities/b.yaml" in str(err)


def test_case7_duplicate_event_id_names_both_files(vault, db):
    make_vault(vault, events={"1.yaml": EVENT_TEXT, "2.yaml": EVENT_TEXT})
    err = fails(vault, db)
    assert "events/1.yaml" in str(err) and "events/2.yaml" in str(err)


def test_case7_same_id_across_directories_is_allowed(vault, db):
    make_vault(
        vault,
        entities={"a.yaml": ENTITY_TEXT},
        events={"a.yaml": EVENT_TEXT.replace("evt:a", "npc:a")},
    )
    assert compiled(vault, db)


# --- case 10: disallowed entries ---------------------------------------------------------


@pytest.mark.parametrize("name", ["a.yml", "Duke.YAML", "notes.md", "x.yaml.bak", "noext"])
def test_case10_disallowed_file_names(vault, db, name):
    make_vault(vault, entities={name: ENTITY_TEXT})
    err = fails(vault, db)
    assert err.path == f"entities/{name}"
    assert not db.exists()


def test_case10_disallowed_in_events_too(vault, db):
    make_vault(vault, events={"notes.md": "x"})
    assert fails(vault, db).path == "events/notes.md"


def test_case10_subdirectory(vault, db):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT})
    (vault / "entities" / "sub").mkdir()
    assert fails(vault, db).path == "entities/sub"


def test_case10_subdirectory_named_like_a_record(vault, db):
    make_vault(vault, entities={})
    (vault / "entities" / "dir.yaml").mkdir()
    assert fails(vault, db).path == "entities/dir.yaml"


def test_case10_dangling_symlink(vault, db):
    make_vault(vault, entities={})
    (vault / "entities" / "gone.yaml").symlink_to(vault / "nowhere.yaml")
    assert fails(vault, db).path == "entities/gone.yaml"


def test_symlink_to_a_regular_file_is_followed(vault, db, tmp_path):
    make_vault(vault, entities={})
    target = tmp_path / "real.txt"
    target.write_text(ENTITY_TEXT, encoding="utf-8")
    (vault / "entities" / "a.yaml").symlink_to(target)
    assert "npc:a" in compiled(vault, db)


@pytest.mark.parametrize("name", [".gitkeep", "._x.yaml", ".DS_Store"])
def test_dotfiles_are_skipped(vault, db, name):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT, name: "not yaml: ["})
    assert compiled(vault, db).count("npc:a") == 1


def test_only_entities_and_events_are_read(vault, db):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT})
    (vault / "sessions").mkdir()
    (vault / "sessions" / "broken.md").write_text("garbage", encoding="utf-8")
    (vault / "README.md").write_text("garbage", encoding="utf-8")
    assert "npc:a" in compiled(vault, db)


# --- bytes, names and order --------------------------------------------------------------


def test_utf8_bom_compiles(vault, db):
    make_vault(vault, entities={"a.yaml": b"\xef\xbb\xbf" + ENTITY_TEXT.encode("utf-8")})
    assert "npc:a" in compiled(vault, db)


def test_nfc_and_nfd_names_sort_the_same(tmp_path):
    nfc, nfd = "caf\u00e9.yaml", "cafe\u0301.yaml"
    dumps = []
    for i, cafe in enumerate((nfc, nfd)):
        root = tmp_path / f"v{i}"
        root.mkdir()
        make_vault(
            root,
            entities={
                cafe: ENTITY_TEXT.replace("npc:a", "npc:cafe"),
                "b.yaml": ENTITY_TEXT.replace("npc:a", "npc:b"),
                "d.yaml": ENTITY_TEXT.replace("npc:a", "npc:d"),
            },
        )
        out = tmp_path / f"o{i}"
        out.mkdir()
        conn = compile_vault(root, out / "x.db")
        try:
            dumps.append(
                (dump_tables(conn), [r[0] for r in conn.execute("SELECT id FROM entities")])
            )
        finally:
            conn.close()
    assert dumps[0] == dumps[1]
    assert dumps[0][1] == ["npc:b", "npc:cafe", "npc:d"]


def test_insert_order_is_file_sort_order(vault, db):
    make_vault(
        vault,
        entities={
            "b.yaml": ENTITY_TEXT.replace("npc:a", "npc:b"),
            "a.yaml": ENTITY_TEXT.replace("npc:a", "npc:z"),
        },
    )
    conn = compile_vault(vault, db)
    try:
        rows = [r[0] for r in conn.execute("SELECT id FROM entities ORDER BY rowid")]
    finally:
        conn.close()
    assert rows == ["npc:z", "npc:b"]


# --- empty inputs ------------------------------------------------------------------------


def test_empty_vault_compiles_to_empty_tables(vault, db):
    assert compiled(vault, db) == ""


def test_vault_without_events_dir(vault, db):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT})
    conn = compile_vault(vault, db)
    try:
        assert conn.execute("SELECT COUNT(*) FROM entities").fetchone() == (1,)
        assert conn.execute("SELECT COUNT(*) FROM hyperedges").fetchone() == (0,)
    finally:
        conn.close()


def test_missing_vault_and_missing_db_parent(vault, tmp_path, db):
    with pytest.raises(FileNotFoundError):
        compile_vault(tmp_path / "absent", db)
    plain = tmp_path / "file.txt"
    plain.write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        compile_vault(plain, db)
    with pytest.raises(FileNotFoundError):
        compile_vault(vault, tmp_path / "no_such_dir" / "x.db")
    assert not (tmp_path / "no_such_dir").exists()


# --- US6: references are data ------------------------------------------------------------


def test_us6_dangling_references_compile_as_written(vault, db):
    event = (
        "id: evt:a\nkind: amendment\nsummary: S\nsession_recorded: 2\n"
        "supersedes: evt:missing\n"
        "incidences:\n  - {entity: npc:ghost, role: actor}\n"
    )
    entity = ENTITY_TEXT + "status: merged\n"
    make_vault(vault, entities={"a.yaml": entity}, events={"a.yaml": event})
    conn = compile_vault(vault, db)
    try:
        assert conn.execute("SELECT status, merged_into FROM entities").fetchall() == [
            ("merged", None)
        ]
        assert conn.execute("SELECT supersedes FROM hyperedges").fetchall() == [("evt:missing",)]
        assert conn.execute("SELECT edge_id, entity_id, role FROM incidences").fetchall() == [
            ("evt:a", "npc:ghost", "actor")
        ]
    finally:
        conn.close()


# --- US7: the schema ---------------------------------------------------------------------

COLUMNS = {
    "entities": [
        ("id", "TEXT"),
        ("type", "TEXT"),
        ("name", "TEXT"),
        ("aliases_json", "TEXT"),
        ("status", "TEXT"),
        ("merged_into", "TEXT"),
        ("tags_json", "TEXT"),
        ("created_session", "INTEGER"),
        ("provenance_json", "TEXT"),
    ],
    "hyperedges": [
        ("id", "TEXT"),
        ("kind", "TEXT"),
        ("summary", "TEXT"),
        ("world_calendar", "TEXT"),
        ("world_start", "INTEGER"),
        ("world_end", "INTEGER"),
        ("session_recorded", "INTEGER"),
        ("status", "TEXT"),
        ("supersedes", "TEXT"),
        ("provenance_json", "TEXT"),
    ],
    "incidences": [("edge_id", "TEXT"), ("entity_id", "TEXT"), ("role", "TEXT")],
    "observations": [
        ("id", "INTEGER"),
        ("edge_id", "TEXT"),
        ("observer", "TEXT"),
        ("known_from_session", "INTEGER"),
        ("certainty", "TEXT"),
        ("projection", "TEXT"),
    ],
    "observation_about": [("observation_id", "INTEGER"), ("entity_id", "TEXT")],
}


def test_us7_tables_columns_and_index(vault, db):
    conn = compile_vault(vault, db)
    try:
        for table, expected in COLUMNS.items():
            info = conn.execute(f"PRAGMA table_info({table})").fetchall()
            assert [(r[1], r[2]) for r in info] == expected, table
        index_sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE name = 'idx_obs_lookup'"
        ).fetchone()[0]
        assert index_sql == (
            "CREATE INDEX idx_obs_lookup ON observations(observer, known_from_session)"
        )
        objects = conn.execute("SELECT type, name FROM sqlite_master").fetchall()
        extras = [
            name
            for _, name in objects
            if name not in TABLES
            and name != "idx_obs_lookup"
            and name != "sqlite_sequence"
            and not name.startswith("sqlite_autoindex_")
        ]
        assert extras == []
        assert "FOREIGN" not in "".join(
            sql for (sql,) in conn.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL")
        )
    finally:
        conn.close()


def test_row_encoding(vault, db):
    entity = (
        "id: npc:a\ntype: npc\nname: Zo\u00eb\ncreated_session: 3\n"
        "aliases: [Zed, Alpha]\ntags: [b, a]\n"
        "provenance: {line_range: [1, 2], source_file: notes.md}\n"
    )
    event = (
        "id: evt:a\nkind: event\nsummary: S\nsession_recorded: 4\n"
        "world_time: {calendar: Reckoning, start: -5, end: 7}\n"
        "provenance: {confidence: 0.5}\n"
        "incidences:\n  - {entity: npc:a, role: r2}\n  - {entity: npc:a, role: r1}\n"
        "observations:\n"
        "  - {observer: npc:a, known_from_session: 4, certainty: sure, projection: p1}\n"
        "  - {observer: npc:a, known_from_session: 4, certainty: sure, projection: p2}\n"
    )
    make_vault(vault, entities={"a.yaml": entity}, events={"a.yaml": event})
    conn = compile_vault(vault, db)
    try:
        assert conn.execute("SELECT * FROM entities").fetchone() == (
            "npc:a",
            "npc",
            "Zo\u00eb",
            '["Zed","Alpha"]',
            "active",
            None,
            '["b","a"]',
            3,
            '{"line_range":[1,2],"source_file":"notes.md"}',
        )
        assert conn.execute("SELECT * FROM hyperedges").fetchone() == (
            "evt:a",
            "event",
            "S",
            "Reckoning",
            -5,
            7,
            4,
            "canonical",
            None,
            '{"confidence":0.5}',
        )
        assert [r[0] for r in conn.execute("SELECT role FROM incidences ORDER BY rowid")] == [
            "r2",
            "r1",
        ]
        assert [r[0] for r in conn.execute("SELECT projection FROM observations ORDER BY id")] == [
            "p1",
            "p2",
        ]
    finally:
        conn.close()


def test_absent_world_time_and_provenance_are_null(vault, db):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT}, events={"a.yaml": EVENT_TEXT})
    conn = compile_vault(vault, db)
    try:
        assert conn.execute(
            "SELECT world_calendar, world_start, world_end, provenance_json FROM hyperedges"
        ).fetchone() == (None, None, None, None)
        row = conn.execute("SELECT aliases_json, tags_json, provenance_json FROM entities")
        assert row.fetchone() == ("[]", "[]", None)
    finally:
        conn.close()


def test_compile_is_deterministic(vault, db, tmp_path):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT}, events={"a.yaml": EVENT_TEXT})
    other = tmp_path / "other"
    other.mkdir()
    assert compiled(vault, db) == compiled(vault, other / "x.db")


# --- US10: the atomic swap ---------------------------------------------------------------


def test_us10_failed_compile_leaves_old_db_and_no_temp(vault, db):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT})
    compile_vault(vault, db).close()
    before = sha(db)
    make_vault(vault, entities={"b.yaml": "id: [broken\n"})
    fails(vault, db)
    assert sha(db) == before
    assert not [n for n in leftovers(db) if ".tmp-" in n]
    assert leftovers(db) == []


def test_us10_failure_during_build_removes_temp(vault, db, monkeypatch):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT})
    compile_vault(vault, db).close()
    before = sha(db)
    from lorevault import compiler

    def boom(conn, record):
        raise RuntimeError("boom")

    monkeypatch.setattr(compiler, "_insert_entity", boom)
    with pytest.raises(RuntimeError):
        compile_vault(vault, db)
    assert sha(db) == before
    assert leftovers(db) == []


def test_us10_success_replaces_and_leaves_no_sidecars(vault, db):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT})
    compile_vault(vault, db).close()
    first = sha(db)
    make_vault(vault, entities={"b.yaml": ENTITY_TEXT.replace("npc:a", "npc:b")})
    (db.parent / "lorevault.db-journal").write_bytes(b"stale")
    conn = compile_vault(vault, db)
    try:
        assert [r[0] for r in conn.execute("SELECT id FROM entities ORDER BY id")] == [
            "npc:a",
            "npc:b",
        ]
    finally:
        conn.close()
    assert sha(db) != first
    assert leftovers(db) == []


def test_us10_new_db_in_fresh_directory(vault, db):
    make_vault(vault, entities={"a.yaml": ENTITY_TEXT})
    assert not db.exists()
    compile_vault(vault, db).close()
    assert leftovers(db) == []


# --- the sample vault (US8, US9) ---------------------------------------------------------

SAMPLE_VAULT = Path(__file__).parent / "fixtures" / "sample_vault"


def test_us8_sample_vault_two_compiles_match(tmp_path):
    first = tmp_path / "one"
    second = tmp_path / "two"
    first.mkdir()
    second.mkdir()
    assert compiled(SAMPLE_VAULT, first / "a.db") == compiled(SAMPLE_VAULT, second / "b.db")


def test_us8_sample_vault_reverse_write_order_matches(tmp_path, db):
    copy = tmp_path / "reversed"
    for source in sorted(SAMPLE_VAULT.rglob("*"), reverse=True):
        if source.is_file():
            target = copy / source.relative_to(SAMPLE_VAULT)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
    assert compiled(copy, db) == compiled(SAMPLE_VAULT, tmp_path / "ref.db")


@pytest.fixture
def sample(db):
    """An open connection to the compiled sample vault."""
    conn = compile_vault(SAMPLE_VAULT, db)
    yield conn
    conn.close()


def test_us9_entity_rows(sample):
    status = dict(sample.execute("SELECT id, status FROM entities"))
    assert status["npc:lord_vance"] == "active"  # no `status` key in its file
    assert status["npc:duke_aldric"] == "deceased"
    assert sample.execute(
        "SELECT aliases_json FROM entities WHERE id = 'npc:lord_vance'"
    ).fetchone() == ('["The Pale Chamberlain"]',)
    assert {r[0] for r in sample.execute("SELECT type FROM entities")} == {
        "npc",
        "faction",
        "item",
        "location",
        "pc",
    }


def test_us9_poisoning_event_row_and_incidences(sample):
    assert sample.execute("SELECT * FROM hyperedges WHERE id = 'evt:duke_poisoned'").fetchone() == (
        "evt:duke_poisoned",
        "event",
        "Duke Aldric is poisoned at the harvest feast in Castle Marrow.",
        "Marrow Reckoning",
        412,
        None,
        10,
        "canonical",
        None,
        None,
    )
    assert sample.execute(
        "SELECT entity_id, role FROM incidences WHERE edge_id = 'evt:duke_poisoned' ORDER BY rowid"
    ).fetchall() == [
        ("npc:duke_aldric", "victim"),
        ("npc:lord_vance", "poisoner"),
        ("faction:rival_faction", "patron"),
        ("item:silver_chalice", "instrument"),
    ]


def test_us9_poisoning_observations_by_session(sample):
    # The faction's name is read from its compiled row, never written into the test.
    faction = sample.execute("SELECT name FROM entities WHERE id = 'faction:rival_faction'")
    faction_name = faction.fetchone()[0]
    rows = sample.execute(
        "SELECT observer, known_from_session, certainty, projection FROM observations"
        " WHERE edge_id = 'evt:duke_poisoned' ORDER BY id"
    ).fetchall()
    assert [r[:3] for r in rows] == [
        ("dm", 10, "certain"),
        ("party", 12, "suspected"),
        ("party", 14, "certain"),
    ]
    dm, session12, session14 = (r[3] for r in rows)
    assert "Lord Vance" in dm
    assert faction_name in session12 and "Vance" not in session12
    assert "Lord Vance" in session14


def test_us9_quarantined_event(sample):
    rows = sample.execute("SELECT id, status FROM hyperedges WHERE status = 'quarantined'")
    assert rows.fetchall() == [("evt:chalice_rumor", "quarantined")]
    assert {r[0] for r in sample.execute("SELECT status FROM hyperedges")} == {
        "canonical",
        "quarantined",
    }


# --- the observation `about` table (v0.2.0, Q2 = A) ----------------------------------------

V010_DDL = {
    "entities": (
        "CREATE TABLE entities(id TEXT PRIMARY KEY, type TEXT NOT NULL, name TEXT NOT NULL,"
        " aliases_json TEXT NOT NULL, status TEXT NOT NULL, merged_into TEXT,"
        " tags_json TEXT NOT NULL, created_session INTEGER NOT NULL, provenance_json TEXT)"
    ),
    "hyperedges": (
        "CREATE TABLE hyperedges(id TEXT PRIMARY KEY, kind TEXT NOT NULL, summary TEXT NOT NULL,"
        " world_calendar TEXT, world_start INTEGER, world_end INTEGER,"
        " session_recorded INTEGER NOT NULL, status TEXT NOT NULL, supersedes TEXT,"
        " provenance_json TEXT)"
    ),
    "incidences": (
        "CREATE TABLE incidences(edge_id TEXT NOT NULL, entity_id TEXT NOT NULL,"
        " role TEXT NOT NULL, PRIMARY KEY (edge_id, entity_id, role))"
    ),
    "observations": (
        "CREATE TABLE observations(id INTEGER PRIMARY KEY AUTOINCREMENT, edge_id TEXT NOT NULL,"
        " observer TEXT NOT NULL, known_from_session INTEGER NOT NULL, certainty TEXT NOT NULL,"
        " projection TEXT NOT NULL)"
    ),
    "idx_obs_lookup": (
        "CREATE INDEX idx_obs_lookup ON observations(observer, known_from_session)"
    ),
}


def test_about_v010_ddl_is_unchanged(vault, db):
    conn = compile_vault(vault, db)
    try:
        for name, expected in V010_DDL.items():
            row = conn.execute("SELECT sql FROM sqlite_master WHERE name = ?", (name,)).fetchone()
            assert row[0] == expected, name
        about = conn.execute(
            "SELECT sql FROM sqlite_master WHERE name = 'observation_about'"
        ).fetchone()[0]
        assert about == (
            "CREATE TABLE observation_about(observation_id INTEGER NOT NULL,"
            " entity_id TEXT NOT NULL, PRIMARY KEY (observation_id, entity_id))"
        )
        indexes = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")]
        assert [n for n in indexes if not n.startswith("sqlite_autoindex_")] == ["idx_obs_lookup"]
    finally:
        conn.close()


def test_about_rows_are_sorted_and_keyed_by_observation_id(vault, db):
    event = (
        "id: evt:a\nkind: event\nsummary: S\nsession_recorded: 1\n"
        "observations:\n"
        "  - {observer: o, known_from_session: 1, certainty: c, projection: p,"
        " about: [npc:z, npc:b, npc:m]}\n"
        "  - {observer: o, known_from_session: 2, certainty: c, projection: q}\n"
        "  - {observer: o, known_from_session: 3, certainty: c, projection: r, about: []}\n"
        "  - {observer: o, known_from_session: 4, certainty: c, projection: s,"
        " about: [npc:a]}\n"
    )
    make_vault(vault, events={"a.yaml": event})
    conn = compile_vault(vault, db)
    try:
        rows = conn.execute("SELECT * FROM observation_about ORDER BY rowid").fetchall()
        assert rows == [(1, "npc:b"), (1, "npc:m"), (1, "npc:z"), (4, "npc:a")]
    finally:
        conn.close()


def test_about_dangling_id_compiles_as_written(vault, db):
    event = (
        "id: evt:a\nkind: event\nsummary: S\nsession_recorded: 1\n"
        "observations:\n"
        "  - {observer: o, known_from_session: 1, certainty: c, projection: p,"
        " about: [npc:nobody]}\n"
    )
    make_vault(vault, events={"a.yaml": event})
    conn = compile_vault(vault, db)
    try:
        assert conn.execute("SELECT * FROM observation_about").fetchall() == [(1, "npc:nobody")]
    finally:
        conn.close()


def test_about_sample_vault_exact_rows(sample):
    ids = dict(
        ((edge, observer, session), oid)
        for oid, edge, observer, session in sample.execute(
            "SELECT id, edge_id, observer, known_from_session FROM observations"
        )
    )
    rows = sample.execute(
        "SELECT observation_id, entity_id FROM observation_about"
        " ORDER BY observation_id, entity_id"
    ).fetchall()
    feast = ids[("evt:harvest_feast", "party", 9)]
    s12 = ids[("evt:duke_poisoned", "party", 12)]
    s14 = ids[("evt:duke_poisoned", "party", 14)]
    assert rows == sorted(
        [
            (feast, "location:castle_marrow"),
            (feast, "npc:duke_aldric"),
            (s12, "faction:rival_faction"),
            (s12, "npc:duke_aldric"),
            (s14, "npc:duke_aldric"),
            (s14, "npc:lord_vance"),
        ]
    )
    # The dm observation carries no about list.
    dm = ids[("evt:duke_poisoned", "dm", 10)]
    assert all(r[0] != dm for r in rows)

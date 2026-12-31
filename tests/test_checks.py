"""Checks: the Conflict record, the read path and the structural rules (v0.3.0, slice 01).

Every vault here compiles into ``tmp_path``; the sample vault is not touched. Later slices add
their rules' tests to this file and reuse ``entity``, ``event`` and ``compiled`` below.
"""

import ast
import dataclasses
import sqlite3
from pathlib import Path

import pytest
import yaml

from lorevault import compile_vault, schema
from lorevault.checks import ENTITY_STATUSES, Conflict, run_all_checks
from lorevault.compiler import DDL

CHECKS_SOURCE = Path(__file__).resolve().parent.parent / "src" / "lorevault" / "checks.py"

# The imports checks.py may use (mission v030 section 5.1).
ALLOWED_IMPORTS = {
    "sqlite3",
    "dataclasses",
    "typing",
    "datetime",
    "fcntl",
    "hashlib",
    "os",
    "pathlib",
    "re",
    "secrets",
    "json",
    "yaml",
}


# --- helpers (shared with later slices) -------------------------------------------------------


def entity(entity_id, name, kind="npc", **extra):
    """An entity record; ``extra`` sets status, merged_into, aliases or tags."""
    return {"id": entity_id, "type": kind, "name": name, "created_session": 1, **extra}


def event(
    edge_id,
    rec,
    *,
    kind="event",
    status=None,
    world=None,
    supersedes=None,
    incidences=(),
    observations=(),
    confidence=None,
):
    """An event record.

    Incidences are (entity, role) pairs. Observations are (observer, known_from_session,
    certainty, projection) with an optional fifth element: the ``about`` list of entity ids.
    """
    record = {"id": edge_id, "kind": kind, "summary": "A summary.", "session_recorded": rec}
    if status is not None:
        record["status"] = status
    if world is not None:
        record["world_time"] = world
    if supersedes is not None:
        record["supersedes"] = supersedes
    if confidence is not None:
        record["provenance"] = {"confidence": confidence}
    if incidences:
        record["incidences"] = [{"entity": e, "role": r} for e, r in incidences]
    if observations:
        record["observations"] = []
        for observer, known, certainty, projection, *about in observations:
            item = {
                "observer": observer,
                "known_from_session": known,
                "certainty": certainty,
                "projection": projection,
            }
            if about:
                item["about"] = list(about[0])
            record["observations"].append(item)
    return record


def build_vault(root, entities=(), events=()):
    """Write the records as YAML files under ``root`` and return ``root``."""
    for sub, records in (("entities", entities), ("events", events)):
        (root / sub).mkdir(parents=True, exist_ok=True)
        for index, record in enumerate(records):
            text = yaml.safe_dump(record, sort_keys=False)
            (root / sub / f"{index:03d}.yaml").write_text(text, encoding="utf-8")
    return root


def compiled(tmp_path, entities=(), events=()):
    """Build a vault in ``tmp_path`` and return ``(connection, database path)``."""
    vault = build_vault(tmp_path / "vault", entities, events)
    db_path = tmp_path / "index.db"
    return compile_vault(vault, db_path), db_path


def checks_of(tmp_path, entities=(), events=()):
    """Compile a vault, run every check and close the connection."""
    conn, _ = compiled(tmp_path, entities, events)
    try:
        return run_all_checks(conn)
    finally:
        conn.close()


def q(rule, edge, summary, entity_id=None, severity="quarantine"):
    """The expected Conflict, with the severity every structural rule uses by default."""
    return Conflict(rule, severity, edge, summary, entity_id)


# --- T2: LV-CHK-002 ---------------------------------------------------------------------------


def test_002_missing_superseded_edge(tmp_path):
    """(a) A canonical edge superseding an id with no hyperedge row is one conflict."""
    found = checks_of(tmp_path, events=[event("evt:b", 3, supersedes="evt:ghost")])
    assert found == [q("LV-CHK-002", "evt:b", "evt:b supersedes missing evt:ghost")]


def test_002_two_cycle_reported_once_on_smallest_id(tmp_path):
    """(b) A -> B -> A is reported once, on the smallest canonical id, walking from it."""
    found = checks_of(
        tmp_path,
        events=[event("evt:a", 5, supersedes="evt:b"), event("evt:b", 5, supersedes="evt:a")],
    )
    assert found == [q("LV-CHK-002", "evt:a", "supersedes cycle: evt:a -> evt:b -> evt:a")]


def test_002_self_cycle(tmp_path):
    """(b) An edge superseding itself is a cycle."""
    found = checks_of(tmp_path, events=[event("evt:a", 5, supersedes="evt:a")])
    assert found == [q("LV-CHK-002", "evt:a", "supersedes cycle: evt:a -> evt:a")]


def test_002_cycle_without_canonical_member_is_silent(tmp_path):
    """A cycle whose members are all quarantined or retracted gives nothing."""
    found = checks_of(
        tmp_path,
        events=[
            event("evt:a", 5, status="quarantined", supersedes="evt:b"),
            event("evt:b", 5, status="retracted", supersedes="evt:a"),
        ],
    )
    assert found == []


def test_002_cycle_walk_crosses_statuses_and_names_smallest_canonical(tmp_path):
    """The walk follows every status; the report sits on the smallest canonical member."""
    found = checks_of(
        tmp_path,
        events=[
            event("evt:a", 5, status="quarantined", supersedes="evt:b"),
            event("evt:b", 5, supersedes="evt:a"),
        ],
    )
    assert found == [q("LV-CHK-002", "evt:b", "supersedes cycle: evt:b -> evt:a -> evt:b")]


def test_002_chain_entering_a_cycle_is_not_reported(tmp_path):
    """An edge whose chain runs into a cycle without being on it adds nothing."""
    found = checks_of(
        tmp_path,
        events=[
            event("evt:a", 5, supersedes="evt:b"),
            event("evt:b", 5, supersedes="evt:a"),
            event("evt:c", 5, supersedes="evt:a"),
        ],
    )
    assert found == [q("LV-CHK-002", "evt:a", "supersedes cycle: evt:a -> evt:b -> evt:a")]


def test_002_earlier_session_than_quarantined_target(tmp_path):
    """(c) Superseding a later-recorded edge fires whatever the target's status."""
    found = checks_of(
        tmp_path,
        events=[
            event("evt:old", 5, status="quarantined"),
            event("evt:new", 3, supersedes="evt:old"),
        ],
    )
    assert found == [
        q(
            "LV-CHK-002",
            "evt:new",
            "evt:new (session 3) supersedes later-recorded evt:old (session 5)",
        )
    ]


def test_002_equal_session_and_valid_chain_are_silent(tmp_path):
    """An equal session and a chain recorded in order give nothing."""
    found = checks_of(
        tmp_path,
        events=[
            event("evt:a", 1),
            event("evt:b", 1, supersedes="evt:a"),
            event("evt:c", 2, supersedes="evt:b"),
        ],
    )
    assert found == []


# --- T4: LV-CHK-004 ---------------------------------------------------------------------------


def test_004_missing_merged_and_provisional_references(tmp_path):
    """Every reference case on one edge, each (edge, id) once, whichever field named it."""
    entities = [
        entity("npc:alive", "Alive"),
        entity("npc:old", "Old", status="merged", merged_into="npc:alive"),
        entity("npc:null_m", "Null", status="merged"),
        entity("npc:dang_m", "Dangling", status="merged", merged_into="npc:nowhere"),
        entity("npc:loop_a", "Loop A", status="merged", merged_into="npc:loop_b"),
        entity("npc:loop_b", "Loop B", status="merged", merged_into="npc:loop_a"),
    ]
    edge = event(
        "evt:x",
        4,
        incidences=[
            ("npc:alive", "guest"),
            ("npc:ghost", "guest"),
            ("npc:old", "guest"),
            ("npc:null_m", "guest"),
            ("npc:dang_m", "guest"),
            ("npc:loop_a", "guest"),
            ("provisional:stranger", "guest"),
        ],
        observations=[("dm", 4, "certain", "Secret.", ["npc:ghost2", "npc:old"])],
    )
    found = checks_of(tmp_path, entities, [edge])
    assert found == [
        q(
            "LV-CHK-004",
            "evt:x",
            "evt:x references merged npc:dang_m; merged_into chain breaks at npc:nowhere",
            "npc:dang_m",
        ),
        q("LV-CHK-004", "evt:x", "evt:x references missing entity npc:ghost", "npc:ghost"),
        q("LV-CHK-004", "evt:x", "evt:x references missing entity npc:ghost2", "npc:ghost2"),
        q(
            "LV-CHK-004",
            "evt:x",
            "evt:x references merged npc:loop_a; merged_into chain breaks at npc:loop_a",
            "npc:loop_a",
        ),
        q(
            "LV-CHK-004",
            "evt:x",
            "evt:x references merged npc:null_m; merged_into chain breaks at npc:null_m",
            "npc:null_m",
        ),
        q(
            "LV-CHK-004",
            "evt:x",
            "evt:x references merged npc:old; resolves to npc:alive",
            "npc:old",
            severity="info",
        ),
        # 004 leaves provisional ids alone; 006 reports this one.
        q(
            "LV-CHK-006",
            "evt:x",
            "evt:x references provisional entity provisional:stranger",
            "provisional:stranger",
        ),
    ]


def test_004_follows_a_chain_of_merges(tmp_path):
    """A two-step chain resolves to its final entity, named in the summary."""
    entities = [
        entity("npc:final", "Final"),
        entity("npc:mid", "Mid", status="merged", merged_into="npc:final"),
        entity("npc:first", "First", status="merged", merged_into="npc:mid"),
    ]
    found = checks_of(
        tmp_path, entities, [event("evt:x", 1, incidences=[("npc:first", "guest")])]
    )
    assert found == [
        q(
            "LV-CHK-004",
            "evt:x",
            "evt:x references merged npc:first; resolves to npc:final",
            "npc:first",
            severity="info",
        )
    ]


def test_004_superseded_edge_is_still_reported(tmp_path):
    """A missing id on a superseded canonical edge is still wrong."""
    found = checks_of(
        tmp_path,
        events=[
            event("evt:old", 1, incidences=[("npc:ghost", "guest")]),
            event("evt:new", 2, supersedes="evt:old"),
        ],
    )
    assert found == [
        q("LV-CHK-004", "evt:old", "evt:old references missing entity npc:ghost", "npc:ghost")
    ]


def test_004_ignores_non_canonical_edges(tmp_path):
    """A quarantined edge is already in the queue and is not checked."""
    found = checks_of(
        tmp_path,
        events=[event("evt:q", 1, status="quarantined", incidences=[("npc:ghost", "guest")])],
    )
    assert found == []


# --- T6: LV-CHK-006 ---------------------------------------------------------------------------


def test_006_confidence_and_provisional_ids(tmp_path):
    """0.84 and the integer 0 fire; 0.85 and an absent confidence do not; provisional fires."""
    found = checks_of(
        tmp_path,
        events=[
            event("evt:a", 1, confidence=0.84),
            event("evt:b", 1, confidence=0),
            event("evt:c", 1, confidence=0.85),
            event("evt:d", 1),
            event("evt:e", 1, incidences=[("provisional:p1", "guest")]),
            event("evt:f", 1, observations=[("dm", 1, "certain", "Note.", ["provisional:p2"])]),
        ],
    )
    assert found == [
        q("LV-CHK-006", "evt:a", "evt:a confidence 0.84 is below 0.85"),
        q("LV-CHK-006", "evt:b", "evt:b confidence 0 is below 0.85"),
        q(
            "LV-CHK-006",
            "evt:e",
            "evt:e references provisional entity provisional:p1",
            "provisional:p1",
        ),
        q(
            "LV-CHK-006",
            "evt:f",
            "evt:f references provisional entity provisional:p2",
            "provisional:p2",
        ),
    ]


def test_006_superseded_and_quarantined_edges_are_silent(tmp_path):
    """Only live edges are checked: a superseded or quarantined edge gives nothing."""
    found = checks_of(
        tmp_path,
        events=[
            event("evt:old", 1, confidence=0.1, incidences=[("provisional:p", "guest")]),
            event("evt:new", 2, supersedes="evt:old"),
            event("evt:q", 1, status="quarantined", confidence=0.1),
        ],
    )
    assert found == []


# --- T10: Conflict, determinism, connection invariants, imports -------------------------------


def test_conflict_is_frozen_hashable_and_keeps_the_handoff_field_order():
    """The handoff's field order, a default None entity, and equality by value."""
    names = [f.name for f in dataclasses.fields(Conflict)]
    assert names == ["rule_id", "severity", "event_id", "summary", "entity_id"]
    one = Conflict("LV-CHK-002", "quarantine", "evt:a", "text")
    assert one.entity_id is None
    assert one == Conflict("LV-CHK-002", "quarantine", "evt:a", "text", None)
    assert len({one, Conflict("LV-CHK-002", "quarantine", "evt:a", "text")}) == 1
    with pytest.raises(dataclasses.FrozenInstanceError):
        one.summary = "changed"  # type: ignore[misc]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"rule_id": "LV-CHK-007"},
        {"rule_id": "LV-CHK-000"},
        {"rule_id": "LV-CHK-0011"},
        {"rule_id": "xLV-CHK-001"},
        {"rule_id": ""},
        {"severity": "high"},
        {"severity": ""},
        {"event_id": ""},
        {"summary": ""},
        {"entity_id": ""},
    ],
)
def test_conflict_rejects_a_bad_field(kwargs):
    """A bad rule_id (a partial match included), severity, event_id, summary or entity_id."""
    fields = {
        "rule_id": "LV-CHK-001",
        "severity": "info",
        "event_id": "evt:a",
        "summary": "text",
        "entity_id": None,
    } | kwargs
    with pytest.raises(ValueError):
        Conflict(**fields)


@pytest.mark.parametrize("severity", ["info", "warn", "quarantine"])
@pytest.mark.parametrize("rule", [f"LV-CHK-00{n}" for n in range(1, 7)])
def test_conflict_accepts_every_rule_and_severity(rule, severity):
    """All six rule ids and all three severities are valid."""
    assert Conflict(rule, severity, "evt:a", "text", "npc:x").rule_id == rule


def _mixed_vault(tmp_path):
    """A vault that triggers 002, 004 and 006 at once, for determinism and invariant tests."""
    return compiled(
        tmp_path,
        [entity("npc:old", "Old", status="merged", merged_into="npc:new")],
        [
            event("evt:a", 5, supersedes="evt:b"),
            event("evt:b", 5, supersedes="evt:a"),
            event("evt:c", 2, supersedes="evt:ghost", confidence=0.5),
            event(
                "evt:d",
                1,
                incidences=[("npc:old", "guest"), ("npc:lost", "guest")],
                observations=[("dm", 1, "certain", "Note.", ["provisional:x"])],
            ),
        ],
    )


def test_two_runs_give_equal_ordered_lists(tmp_path):
    """The same index gives the same list, in (rule, event, entity, summary) order."""
    conn, _ = _mixed_vault(tmp_path)
    try:
        first = run_all_checks(conn)
        second = run_all_checks(conn)
    finally:
        conn.close()
    assert first == second
    assert len(first) == 6
    keys = [(c.rule_id, c.event_id, c.entity_id or "", c.summary) for c in first]
    assert keys == sorted(keys)
    assert len(set(first)) == len(first)


def _dict_factory(cursor, row):
    return {column[0]: value for column, value in zip(cursor.description, row, strict=True)}


@pytest.mark.parametrize(
    ("attribute", "value"),
    [
        (None, None),
        ("row_factory", sqlite3.Row),
        ("row_factory", _dict_factory),
        ("text_factory", bytes),
    ],
    ids=["default", "sqlite3.Row", "dict-factory", "bytes-text"],
)
def test_results_and_connection_are_independent_of_the_factories(tmp_path, attribute, value):
    """Equal results under every factory, and the connection's attributes are left as found."""
    conn, db_path = _mixed_vault(tmp_path)
    baseline = run_all_checks(conn)
    conn.close()
    other = sqlite3.connect(db_path)
    try:
        if attribute is not None:
            setattr(other, attribute, value)
        before = (
            other.total_changes,
            other.row_factory,
            other.text_factory,
            other.in_transaction,
        )
        found = run_all_checks(other)
        after = (
            other.total_changes,
            other.row_factory,
            other.text_factory,
            other.in_transaction,
        )
    finally:
        other.close()
    assert found == baseline
    assert after == before
    assert before[3] is False


def test_an_index_without_observation_about_raises(tmp_path):
    """An index compiled before v0.2.0 has no observation_about table."""
    db_path = tmp_path / "old.db"
    old = sqlite3.connect(db_path)
    for statement in DDL:
        if "observation_about" not in statement:
            old.execute(statement)
    old.commit()
    try:
        with pytest.raises(sqlite3.OperationalError):
            run_all_checks(old)
    finally:
        old.close()


def test_an_empty_vault_has_no_conflicts(tmp_path):
    """No records, no conflicts."""
    assert checks_of(tmp_path) == []


def test_mirrored_entity_statuses_match_the_schema():
    """checks.py mirrors schema.ENTITY_STATUSES instead of importing it."""
    assert ENTITY_STATUSES == schema.ENTITY_STATUSES


def test_checks_imports_only_the_allowed_modules():
    """An AST walk: nothing outside mission v030 section 5.1's list, and no sibling module."""
    tree = ast.parse(CHECKS_SOURCE.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative import"
            imported.add((node.module or "").split(".")[0])
    assert imported <= ALLOWED_IMPORTS, sorted(imported - ALLOWED_IMPORTS)

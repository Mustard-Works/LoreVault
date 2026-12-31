"""Checks: the Conflict record, the read path, the rules and the queue (v0.3.0).

Every vault here compiles into ``tmp_path``; the sample vault is not touched. Later slices add
their rules' tests to this file and reuse ``entity``, ``event`` and ``compiled`` below.
"""

import ast
import dataclasses
import fcntl
import hashlib
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from lorevault import checks, compile_vault, schema
from lorevault.checks import ENTITY_STATUSES, Conflict, append_quarantine_queue, run_all_checks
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
        {"rule_id": "LV-ING-000"},
        {"rule_id": "LV-ING-0011"},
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


@pytest.mark.parametrize("rule", [f"LV-ING-00{n}" for n in range(1, 10)])
def test_conflict_accepts_the_ingest_namespace(rule):
    """R71: LV-ING-001 to LV-ING-009 are valid rule ids."""
    assert Conflict(rule, "quarantine", "evt:a", "text").rule_id == rule
    assert Conflict("LV-ING-001", "quarantine", "evt:a", "text").rule_id == "LV-ING-001"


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


# --- T1: LV-CHK-001 ---------------------------------------------------------------------------


def at(start, end=None, calendar="Reckoning"):
    """A ``world_time`` mapping."""
    world = {"start": start}
    if calendar is not None:
        world["calendar"] = calendar
    if end is not None:
        world["end"] = end
    return world


DUKE = "npc:duke"


def duke_entities(status="deceased"):
    return [entity(DUKE, "Duke Aldric", status=status), entity("npc:friend", "Friend")]


def death(edge_id="evt:a", start=100, **extra):
    """A live state_change in which the duke is the subject."""
    return event(
        edge_id, 1, kind="state_change", world=at(start), incidences=[(DUKE, "subject")], **extra
    )


def appears(edge_id, start, role="guest", rec=2, **extra):
    return event(edge_id, rec, world=at(start), incidences=[(DUKE, role)], **extra)


def since(ref, edge_id, start, calendar="Reckoning", status="deceased"):
    return (
        f"{DUKE} is {status} (since world {ref} on {calendar}) but appears in {edge_id}"
        f" at world {start}"
    )


def test_001_appearance_after_the_state_change_fires(tmp_path):
    """The positive case: the state_change itself is silent, the later appearance fires."""
    found = checks_of(tmp_path, duke_entities(), [death(), appears("evt:b", 150)])
    assert found == [q("LV-CHK-001", "evt:b", since(100, "evt:b", 150), DUKE)]


def test_001_retired_status_fires_and_names_it(tmp_path):
    found = checks_of(tmp_path, duke_entities("retired"), [death(), appears("evt:b", 150)])
    assert found == [q("LV-CHK-001", "evt:b", since(100, "evt:b", 150, status="retired"), DUKE)]


def test_001_a_null_calendar_renders_as_a_dash(tmp_path):
    state = event(
        "evt:a",
        1,
        kind="state_change",
        world=at(100, calendar=None),
        incidences=[(DUKE, "subject")],
    )
    late = event("evt:b", 2, world=at(150, calendar=None), incidences=[(DUKE, "guest")])
    found = checks_of(tmp_path, duke_entities(), [state, late])
    assert found == [q("LV-CHK-001", "evt:b", since(100, "evt:b", 150, calendar="-"), DUKE)]


def test_001_every_exemption_is_silent(tmp_path):
    """Exempt roles, kinds, start <= reference, other calendar, no world time, not live."""
    events = [
        death(),
        appears("evt:b01", 200, "flashback"),
        appears("evt:b02", 200, "corpse"),
        appears("evt:b03", 200, "memory"),
        appears("evt:b04", 200, "undead"),
        appears("evt:b05", 200, "mentioned"),
        appears("evt:b06", 200, kind="rumor"),
        appears("evt:b07", 200, kind="amendment"),
        appears("evt:b08", 200, kind="retraction"),
        appears("evt:b09", 100),  # start == reference point
        appears("evt:b10", 50),  # before it
        event("evt:b11", 2, world=at(300, calendar="Other"), incidences=[(DUKE, "guest")]),
        event("evt:b12", 2, incidences=[(DUKE, "guest")]),  # no world_time
        appears("evt:b13", 400, status="quarantined"),
        appears("evt:b14", 400, status="retracted"),
        appears("evt:b15", 500),  # superseded by evt:b16 below
        event("evt:b16", 3, kind="amendment", supersedes="evt:b15"),
    ]
    assert checks_of(tmp_path, duke_entities(), events) == []


def test_001_guest_together_with_memory_still_fires(tmp_path):
    late = event("evt:b", 2, world=at(150), incidences=[(DUKE, "guest"), (DUKE, "memory")])
    found = checks_of(tmp_path, duke_entities(), [death(), late])
    assert found == [q("LV-CHK-001", "evt:b", since(100, "evt:b", 150), DUKE)]


def test_001_a_living_entity_is_silent(tmp_path):
    found = checks_of(tmp_path, duke_entities("active"), [death(), appears("evt:b", 150)])
    assert found == []


def test_001_a_mentioned_state_change_does_not_move_the_reference_point(tmp_path):
    """A later state_change naming the duke only as mentioned leaves the point at 100."""
    mention = event(
        "evt:m", 1, kind="state_change", world=at(300), incidences=[(DUKE, "mentioned")]
    )
    found = checks_of(tmp_path, duke_entities(), [death(), mention, appears("evt:e", 200)])
    assert found == [q("LV-CHK-001", "evt:e", since(100, "evt:e", 200), DUKE)]


def test_001_a_superseded_state_change_sets_no_reference_point(tmp_path):
    """The superseded state_change at 300 counts for nothing: the point stays at 100."""
    events = [
        death("evt:a0", 100),
        death("evt:a1", 300),
        event("evt:a2", 3, kind="amendment", supersedes="evt:a1"),
        appears("evt:e", 200),
    ]
    found = checks_of(tmp_path, duke_entities(), events)
    assert found == [q("LV-CHK-001", "evt:e", since(100, "evt:e", 200), DUKE)]


def test_001_the_reference_point_is_the_latest_state_change(tmp_path):
    events = [death("evt:a0", 100), death("evt:a1", 300), appears("evt:e", 200)]
    assert checks_of(tmp_path, duke_entities(), events) == []


def test_001_an_appearance_under_a_merged_id_fires_on_the_resolved_entity(tmp_path):
    entities = duke_entities() + [entity("npc:dukey", "Dukey", status="merged", merged_into=DUKE)]
    late = event("evt:b", 2, world=at(150), incidences=[("npc:dukey", "guest")])
    found = checks_of(tmp_path, entities, [death(), late])
    assert found == [
        q("LV-CHK-001", "evt:b", since(100, "evt:b", 150), DUKE),
        q(
            "LV-CHK-004",
            "evt:b",
            "evt:b references merged npc:dukey; resolves to npc:duke",
            "npc:dukey",
            severity="info",
        ),
    ]


NO_POINT = (
    "npc:duke is {status} but has no live state_change with world time;"
    " its appearances are unchecked"
)


def test_001_info_when_there_is_no_reference_point(tmp_path):
    """Q1 = B: one info on the smallest qualifying edge, whatever its world time."""
    events = [
        appears("evt:a", 10, "mentioned"),  # exempt role: does not qualify
        appears("evt:b", 50),
        appears("evt:c", 60),
        appears("evt:z", 70, kind="rumor"),  # exempt kind: does not qualify
    ]
    found = checks_of(tmp_path, duke_entities(), events)
    assert found == [
        q("LV-CHK-001", "evt:b", NO_POINT.format(status="deceased"), DUKE, severity="info")
    ]


def test_001_info_is_triggered_by_a_state_change_without_world_time(tmp_path):
    state = event("evt:a", 1, kind="state_change", incidences=[(DUKE, "subject")])
    found = checks_of(tmp_path, duke_entities("retired"), [state])
    assert found == [
        q("LV-CHK-001", "evt:a", NO_POINT.format(status="retired"), DUKE, severity="info")
    ]


def test_001_info_is_triggered_when_the_duke_is_only_mentioned_in_a_state_change(tmp_path):
    """The mentioned state_change sets no point, so the other appearance gets the info."""
    mention = event(
        "evt:a", 1, kind="state_change", world=at(100), incidences=[(DUKE, "mentioned")]
    )
    found = checks_of(tmp_path, duke_entities(), [mention, appears("evt:b", 150)])
    assert found == [
        q("LV-CHK-001", "evt:b", NO_POINT.format(status="deceased"), DUKE, severity="info")
    ]


def test_001_info_is_silent_without_a_qualifying_appearance(tmp_path):
    events = [
        appears("evt:a", 10, "mentioned"),
        appears("evt:b", 20, "corpse"),
        appears("evt:c", 30, kind="rumor"),
        appears("evt:d", 40, status="quarantined"),
    ]
    assert checks_of(tmp_path, duke_entities(), events) == []
    assert checks_of(tmp_path / "none", duke_entities(), []) == []


def test_001_a_reference_point_on_another_calendar_silences_the_info(tmp_path):
    state = event(
        "evt:a",
        1,
        kind="state_change",
        world=at(100, calendar="Other"),
        incidences=[(DUKE, "subject")],
    )
    found = checks_of(tmp_path, duke_entities(), [state, appears("evt:b", 150)])
    assert found == []


# --- T3: LV-CHK-003 ---------------------------------------------------------------------------

SWORD = "item:sword"


def sword_entities(**extra):
    return [
        entity(SWORD, "Sword", kind="item", **extra),
        entity("npc:a", "Alder"),
        entity("npc:b", "Birch"),
    ]


def holds(edge_id, rec, owner, start, end=None, *, item=SWORD, calendar="Reckoning", **extra):
    """An edge in which ``owner`` owns ``item`` over [start, end] (an instant without end)."""
    world = at(start, end, calendar)
    return event(
        edge_id, rec, world=world, incidences=[(item, "object"), (owner, "owner")], **extra
    )


def clash(older, o1, s1, e1, newer, o2, s2, e2, item=SWORD):
    summary = f"{item} owned by {o1} in {older} [{s1},{e1}] and {o2} in {newer} [{s2},{e2}]"
    return q("LV-CHK-003", newer, summary, item)


def test_003_two_owners_over_overlapping_intervals_fire_on_the_newer_edge(tmp_path):
    events = [holds("evt:a", 1, "npc:a", 100, 199), holds("evt:b", 2, "npc:b", 150, 260)]
    found = checks_of(tmp_path, sword_entities(), events)
    assert found == [clash("evt:a", "npc:a", 100, 199, "evt:b", "npc:b", 150, 260)]


def test_003_the_newer_edge_is_the_higher_session_then_the_higher_id(tmp_path):
    by_session = [holds("evt:a", 5, "npc:a", 100, 199), holds("evt:b", 2, "npc:b", 150, 260)]
    found = checks_of(tmp_path / "s", sword_entities(), by_session)
    assert found == [clash("evt:b", "npc:b", 150, 260, "evt:a", "npc:a", 100, 199)]
    by_id = [holds("evt:a", 3, "npc:a", 100, 199), holds("evt:b", 3, "npc:b", 150, 260)]
    found = checks_of(tmp_path / "i", sword_entities(), by_id)
    assert found == [clash("evt:a", "npc:a", 100, 199, "evt:b", "npc:b", 150, 260)]


def test_003_two_owners_in_one_edge_collide_on_that_edge(tmp_path):
    both = event(
        "evt:a",
        1,
        world=at(100, 199),
        incidences=[(SWORD, "object"), ("npc:a", "owner"), ("npc:b", "owner")],
    )
    found = checks_of(tmp_path, sword_entities(), [both])
    assert found == [clash("evt:a", "npc:a", 100, 199, "evt:a", "npc:b", 100, 199)]


def test_003_equal_instants_collide_and_an_instant_inside_an_interval_collides(tmp_path):
    same = [holds("evt:a", 1, "npc:a", 100), holds("evt:b", 2, "npc:b", 100)]
    found = checks_of(tmp_path / "x", sword_entities(), same)
    assert found == [clash("evt:a", "npc:a", 100, 100, "evt:b", "npc:b", 100, 100)]
    inside = [holds("evt:a", 1, "npc:a", 100, 199), holds("evt:b", 2, "npc:b", 150)]
    found = checks_of(tmp_path / "y", sword_entities(), inside)
    assert found == [clash("evt:a", "npc:a", 100, 199, "evt:b", "npc:b", 150, 150)]


def test_003_three_owners_give_one_conflict_per_overlapping_pair(tmp_path):
    entities = sword_entities() + [entity("npc:c", "Cedar")]
    events = [
        holds("evt:a", 1, "npc:a", 100, 199),
        holds("evt:b", 2, "npc:b", 150, 160),
        holds("evt:c", 3, "npc:c", 155, 300),
    ]
    found = checks_of(tmp_path, entities, events)
    assert found == [
        clash("evt:a", "npc:a", 100, 199, "evt:b", "npc:b", 150, 160),
        clash("evt:a", "npc:a", 100, 199, "evt:c", "npc:c", 155, 300),
        clash("evt:b", "npc:b", 150, 160, "evt:c", "npc:c", 155, 300),
    ]


@pytest.mark.parametrize(
    "extra",
    [{"tags": ["non_unique"]}, {"status": "destroyed"}, {"status": "consumed"}],
    ids=["non_unique", "destroyed", "consumed"],
)
def test_003_exempt_items_are_silent(tmp_path, extra):
    events = [holds("evt:a", 1, "npc:a", 100, 199), holds("evt:b", 2, "npc:b", 150, 260)]
    assert checks_of(tmp_path, sword_entities(**extra), events) == []


def test_003_touching_intervals_do_not_collide(tmp_path):
    events = [holds("evt:a", 1, "npc:a", 100, 199), holds("evt:b", 2, "npc:b", 200, 260)]
    assert checks_of(tmp_path, sword_entities(), events) == []


def test_003_two_instants_at_different_starts_do_not_collide(tmp_path):
    """Q2 = A: an acquisition without world_end is one instant, not open-ended."""
    events = [holds("evt:a", 1, "npc:a", 100), holds("evt:b", 2, "npc:b", 200)]
    assert checks_of(tmp_path, sword_entities(), events) == []


def test_003_the_same_owner_twice_is_silent(tmp_path):
    events = [holds("evt:a", 1, "npc:a", 100, 199), holds("evt:b", 2, "npc:a", 150, 260)]
    assert checks_of(tmp_path, sword_entities(), events) == []


def test_003_different_calendars_do_not_collide(tmp_path):
    events = [
        holds("evt:a", 1, "npc:a", 100, 199),
        holds("evt:b", 2, "npc:b", 150, 260, calendar="Other"),
    ]
    assert checks_of(tmp_path, sword_entities(), events) == []


def test_003_a_superseded_older_claim_is_not_a_claim(tmp_path):
    """The amendment retires evt:a, so evt:b's overlapping claim stands alone."""
    events = [
        holds("evt:a", 1, "npc:a", 100, 199),
        event("evt:am", 3, kind="amendment", supersedes="evt:a"),
        holds("evt:b", 2, "npc:b", 150, 260),
    ]
    assert checks_of(tmp_path, sword_entities(), events) == []


def test_003_quarantined_claims_and_missing_world_time_are_silent(tmp_path):
    events = [
        holds("evt:a", 1, "npc:a", 100, 199),
        holds("evt:b", 2, "npc:b", 150, 260, status="quarantined"),
        event("evt:c", 3, incidences=[(SWORD, "object"), ("npc:b", "owner")]),
    ]
    assert checks_of(tmp_path, sword_entities(), events) == []


def test_003_an_edge_whose_end_precedes_its_start_is_skipped(tmp_path):
    events = [holds("evt:a", 1, "npc:a", 200, 100), holds("evt:b", 2, "npc:b", 150, 160)]
    assert checks_of(tmp_path, sword_entities(), events) == []


def test_003_only_items_are_checked(tmp_path):
    entities = [entity(SWORD, "Sword", kind="weapon"), entity("npc:a", "A"), entity("npc:b", "B")]
    events = [holds("evt:a", 1, "npc:a", 100, 199), holds("evt:b", 2, "npc:b", 150, 260)]
    assert checks_of(tmp_path, entities, events) == []


def test_003_an_item_split_across_a_merged_id_collides(tmp_path):
    entities = sword_entities() + [
        entity("item:blade", "Blade", kind="item", status="merged", merged_into=SWORD)
    ]
    events = [
        holds("evt:a", 1, "npc:a", 100, 199),
        holds("evt:b", 2, "npc:b", 150, 260, item="item:blade"),
    ]
    found = checks_of(tmp_path, entities, events)
    assert found == [
        clash("evt:a", "npc:a", 100, 199, "evt:b", "npc:b", 150, 260),
        q(
            "LV-CHK-004",
            "evt:b",
            "evt:b references merged item:blade; resolves to item:sword",
            "item:blade",
            severity="info",
        ),
    ]


# --- T5: LV-CHK-005 ---------------------------------------------------------------------------

SAMPLE_VAULT = Path(__file__).resolve().parent / "fixtures" / "sample_vault"
VANCE = "npc:vance"
FRIEND = "npc:friend"


def w(observer, k, edge, who, term):
    """A D8 warn: a withheld name appears in a projection."""
    summary = f"{observer} observation at session {k} on {edge} names withheld {who} as '{term}'"
    return q("LV-CHK-005", edge, summary, who, severity="warn")


def c(observer, k, edge, who):
    """A D9 warn: an entity cited before any earlier citation by the observer."""
    summary = (
        f"{observer} observation at session {k} on {edge} cites {who}"
        f" before any earlier {observer} observation"
    )
    return q("LV-CHK-005", edge, summary, who, severity="warn")


def vance_entities(name="Lord Vance", aliases=("The Pale Chamberlain", "'Ka")):
    return [entity(VANCE, name, aliases=list(aliases)), entity(FRIEND, "Friend")]


def leak(text, observer="party", k=5, rec=5, edge="evt:e", **extra):
    """An edge on Vance and a friend, with one observation of ``observer`` and no ``about``."""
    return event(
        edge,
        rec,
        incidences=[(VANCE, "subject"), (FRIEND, "witness")],
        observations=[(observer, k, "certain", text)],
        **extra,
    )


def test_005_a_name_match_fires_with_the_name_as_the_term(tmp_path):
    events = [leak("The party hears that Lord Vance fled.")]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [w("party", 5, "evt:e", VANCE, "Lord Vance")]


def test_005_an_alias_match_fires_with_the_alias_as_the_term(tmp_path):
    events = [leak("The Pale Chamberlain fled.")]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [w("party", 5, "evt:e", VANCE, "The Pale Chamberlain")]


def test_005_the_name_comes_before_the_aliases(tmp_path):
    events = [leak("The Pale Chamberlain, Lord Vance, fled.")]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [w("party", 5, "evt:e", VANCE, "Lord Vance")]


def test_005_the_public_observer_fires_and_the_term_keeps_its_case(tmp_path):
    events = [leak("LORD VANCE FLED.", observer="public")]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [w("public", 5, "evt:e", VANCE, "Lord Vance")]


def test_005_only_a_whole_term_matches(tmp_path):
    entities = vance_entities(name="Vance", aliases=())
    assert checks_of(tmp_path, entities, [leak("Vancekin fled.")]) == []
    assert checks_of(tmp_path / "b", entities, [leak("Unvance fled.")]) == []
    found = checks_of(tmp_path / "c", entities, [leak("Vance, fled.")])
    assert found == [w("party", 5, "evt:e", VANCE, "Vance")]


def test_005_a_partial_name_does_not_match(tmp_path):
    events = [leak("Vance fled, and so did the Pale one.")]
    assert checks_of(tmp_path, vance_entities(), events) == []


def test_005_a_name_with_a_non_word_edge_matches_at_that_edge(tmp_path):
    found = checks_of(tmp_path, vance_entities(), [leak("Then 'Ka rose.")])
    assert found == [w("party", 5, "evt:e", VANCE, "'Ka")]
    found = checks_of(tmp_path / "b", vance_entities(), [leak("Then ('Ka) rose.")])
    assert found == [w("party", 5, "evt:e", VANCE, "'Ka")]
    assert checks_of(tmp_path / "c", vance_entities(), [leak("Then Ka rose.")]) == []


def test_005_regex_metacharacters_in_a_name_are_literal(tmp_path):
    entities = vance_entities(name="V.nce", aliases=())
    assert checks_of(tmp_path, entities, [leak("Vance fled.")]) == []
    found = checks_of(tmp_path / "b", entities, [leak("V.nce fled.")])
    assert found == [w("party", 5, "evt:e", VANCE, "V.nce")]


def test_005_an_earlier_citation_means_not_withheld(tmp_path):
    events = [
        event(
            "evt:a",
            1,
            incidences=[(VANCE, "subject")],
            observations=[("party", 1, "certain", "The party meets him.", [VANCE])],
        ),
        leak("The party hears that Lord Vance fled."),
    ]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [c("party", 1, "evt:a", VANCE)]


def test_005_a_citation_in_the_same_session_also_silences_d8(tmp_path):
    events = [
        event(
            "evt:a",
            5,
            incidences=[(VANCE, "subject")],
            observations=[("party", 5, "certain", "The party meets him.", [VANCE])],
        ),
        leak("The party hears that Lord Vance fled."),
    ]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [c("party", 5, "evt:a", VANCE)]


def test_005_a_later_citation_does_not_silence_d8(tmp_path):
    events = [
        leak("The party hears that Lord Vance fled."),
        event(
            "evt:z",
            9,
            incidences=[(VANCE, "subject")],
            observations=[("party", 9, "certain", "The party meets him.", [VANCE])],
        ),
    ]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [w("party", 5, "evt:e", VANCE, "Lord Vance"), c("party", 9, "evt:z", VANCE)]


def test_005_the_observation_own_about_counts_as_a_citation(tmp_path):
    events = [
        event(
            "evt:e",
            5,
            incidences=[(VANCE, "subject")],
            observations=[("party", 5, "certain", "Lord Vance fled.", [VANCE])],
        )
    ]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [c("party", 5, "evt:e", VANCE)]


def test_005_another_observers_citation_does_not_count(tmp_path):
    events = [
        event(
            "evt:a",
            1,
            incidences=[(VANCE, "subject")],
            observations=[("public", 1, "certain", "A rumour.", [VANCE])],
        ),
        leak("The party hears that Lord Vance fled."),
    ]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [c("public", 1, "evt:a", VANCE), w("party", 5, "evt:e", VANCE, "Lord Vance")]


def test_005_a_dm_about_entity_is_a_candidate(tmp_path):
    events = [
        event(
            "evt:e",
            5,
            incidences=[(FRIEND, "witness")],
            observations=[
                ("dm", 5, "certain", "The friend knows.", [VANCE]),
                ("party", 5, "certain", "The party hears that Lord Vance fled."),
            ],
        )
    ]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [w("party", 5, "evt:e", VANCE, "Lord Vance")]


def test_005_an_entity_on_no_candidate_list_is_not_checked(tmp_path):
    events = [
        event(
            "evt:e",
            5,
            incidences=[(FRIEND, "witness")],
            observations=[("party", 5, "certain", "Lord Vance fled.")],
        )
    ]
    assert checks_of(tmp_path, vance_entities(), events) == []


def test_005_superseded_and_quarantined_citations_do_not_count(tmp_path):
    events = [
        event(
            "evt:old",
            1,
            incidences=[(VANCE, "subject")],
            observations=[("party", 1, "certain", "The party meets him.", [VANCE])],
        ),
        event("evt:new", 2, supersedes="evt:old", incidences=[(FRIEND, "witness")]),
        event(
            "evt:q",
            1,
            status="quarantined",
            incidences=[(VANCE, "subject")],
            observations=[("party", 1, "certain", "The party meets him.", [VANCE])],
        ),
        leak("The party hears that Lord Vance fled."),
    ]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [w("party", 5, "evt:e", VANCE, "Lord Vance")]


def test_005_a_superseded_edge_itself_is_not_checked(tmp_path):
    events = [
        leak("The party hears that Lord Vance fled.", edge="evt:old", rec=1, k=1),
        event("evt:new", 2, supersedes="evt:old", incidences=[(FRIEND, "witness")]),
    ]
    assert checks_of(tmp_path, vance_entities(), events) == []


def test_005_a_never_cited_pc_fires_and_a_cited_pc_does_not(tmp_path):
    wren = "pc:wren"
    entities = vance_entities() + [entity(wren, "Wren Ashgrove", kind="pc")]
    feast = event(
        "evt:f",
        5,
        incidences=[(wren, "guest")],
        observations=[("party", 5, "certain", "Wren Ashgrove bows.")],
    )
    assert checks_of(tmp_path, entities, [feast]) == [w("party", 5, "evt:f", wren, "Wren Ashgrove")]
    cite = event(
        "evt:a",
        1,
        incidences=[(wren, "guest")],
        observations=[("party", 1, "certain", "The party arrives.", [wren])],
    )
    found = checks_of(tmp_path / "b", entities, [cite, feast])
    assert found == [c("party", 1, "evt:a", wren)]


def test_005_a_pc_observer_is_not_the_party(tmp_path):
    events = [leak("Lord Vance fled.", observer="pc:wren")]
    assert checks_of(tmp_path, vance_entities(), events) == []


def test_005_an_uncited_first_mention_warns(tmp_path):
    events = [
        event(
            "evt:e",
            5,
            incidences=[(VANCE, "subject")],
            observations=[("party", 5, "certain", "The party meets him.", [VANCE])],
        )
    ]
    assert checks_of(tmp_path, vance_entities(), events) == [c("party", 5, "evt:e", VANCE)]


def test_005_a_strictly_earlier_citation_silences_d9(tmp_path):
    events = [
        event(
            f"evt:{k}",
            k,
            incidences=[(VANCE, "subject")],
            observations=[("party", k, "certain", "The party meets him.", [VANCE])],
        )
        for k in (3, 6)
    ]
    assert checks_of(tmp_path, vance_entities(), events) == [c("party", 3, "evt:3", VANCE)]


def test_005_the_introduced_role_exempts_d9(tmp_path):
    events = [
        event(
            "evt:e",
            5,
            incidences=[(VANCE, "introduced")],
            observations=[("party", 5, "certain", "The party meets him.", [VANCE])],
        )
    ]
    assert checks_of(tmp_path, vance_entities(), events) == []


def test_005_the_introduced_role_is_per_entity_and_per_edge(tmp_path):
    events = [
        event(
            "evt:e",
            5,
            incidences=[(VANCE, "introduced"), (FRIEND, "witness")],
            observations=[("party", 5, "certain", "Both are met.", [VANCE, FRIEND])],
        )
    ]
    assert checks_of(tmp_path, vance_entities(), events) == [c("party", 5, "evt:e", FRIEND)]


def test_005_a_same_session_pair_on_different_edges_both_warn(tmp_path):
    events = [
        event(
            edge,
            5,
            incidences=[(VANCE, "subject")],
            observations=[("party", 5, "certain", "The party meets him.", [VANCE])],
        )
        for edge in ("evt:a", "evt:b")
    ]
    found = checks_of(tmp_path, vance_entities(), events)
    assert found == [c("party", 5, "evt:a", VANCE), c("party", 5, "evt:b", VANCE)]


def test_005_other_observers_never_fire(tmp_path):
    for n, observer in enumerate(("faction:guild", "pc:wren", "dm", "Party", "party ")):
        event_ = event(
            "evt:e",
            5,
            incidences=[(VANCE, "subject")],
            observations=[(observer, 5, "certain", "Lord Vance fled.", [VANCE])],
        )
        assert checks_of(tmp_path / str(n), vance_entities(), [event_]) == []


# --- T9: the sample vault ---------------------------------------------------------------------


def test_the_sample_vault_gives_the_pinned_five_conflicts(tmp_path):
    conn = compile_vault(SAMPLE_VAULT, tmp_path / "index.db")
    try:
        found = run_all_checks(conn)
    finally:
        conn.close()
    assert found == [
        Conflict(
            "LV-CHK-001",
            "info",
            "evt:duke_poisoned",
            "npc:duke_aldric is deceased but has no live state_change with world time;"
            " its appearances are unchecked",
            "npc:duke_aldric",
        ),
        c("party", 12, "evt:duke_poisoned", "faction:rival_faction"),
        c("party", 14, "evt:duke_poisoned", "npc:lord_vance"),
        c("party", 9, "evt:harvest_feast", "location:castle_marrow"),
        c("party", 9, "evt:harvest_feast", "npc:duke_aldric"),
    ]
    assert [f.severity for f in found].count("warn") == 4
    assert [f.severity for f in found].count("info") == 1
    assert "quarantine" not in {f.severity for f in found}


# --- T7 and T8: the quarantine queue ----------------------------------------------------------

CLOCK = datetime(2027, 1, 5, 18, 22, 4, tzinfo=timezone.utc)

# The header of section 5.5, copied here so that a change to the writer cannot hide.
QUEUE_HEADER = (
    "# LoreVault quarantine queue\n"
    "\n"
    "Entries are appended by `lorevault.checks.append_quarantine_queue`. Each entry is one fenced"
    " block\n"
    "whose info string is `yaml lorevault-queue`; other text, other code blocks included, is"
    " ignored by\n"
    "tools and kept as written. This file is DM-only: never place it in a party-exported"
    " directory.\n"
)


@pytest.fixture
def clock(monkeypatch):
    """Freeze the queue clock (R66)."""
    monkeypatch.setattr(checks, "_utcnow", lambda: CLOCK)


def qconf(summary="a summary", entity_id="item:chalice", event_id="evt:a", severity="quarantine"):
    """A conflict for the queue tests; the defaults are a quarantine LV-CHK-003."""
    return Conflict("LV-CHK-003", severity, event_id, summary, entity_id)


def expected_id(conflict):
    """The D14 id, computed here from the definition and not from the writer."""
    parts = [conflict.rule_id, conflict.severity, conflict.event_id]
    parts += [conflict.entity_id or "", conflict.summary]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def queue_entries(path):
    """The parsed ``yaml lorevault-queue`` blocks of a queue file, in file order."""
    text = Path(path).read_bytes().decode("utf-8")
    blocks = re.findall(r"```yaml lorevault-queue\r?\n(.*?)\r?\n```\r?\n", text, re.S)
    return [yaml.safe_load(block) for block in blocks]


def block_text(conflict, summary_literal=None):
    """The exact bytes of one entry for a conflict whose strings need no escaping."""
    entity = "null" if conflict.entity_id is None else f'"{conflict.entity_id}"'
    return (
        "```yaml lorevault-queue\n"
        f'id: "{expected_id(conflict)}"\n'
        f'rule_id: "{conflict.rule_id}"\n'
        f'severity: "{conflict.severity}"\n'
        f'event_id: "{conflict.event_id}"\n'
        f"entity_id: {entity}\n"
        f'summary: "{summary_literal or conflict.summary}"\n'
        'detected_at: "2027-01-05T18:22:04Z"\n'
        'status: "open"\n'
        "```\n"
    )


def test_07_a_new_file_gets_the_header_and_byte_exact_blocks(tmp_path, clock):
    first = Conflict("LV-CHK-002", "quarantine", "evt:b", "evt:b supersedes missing evt:ghost")
    second = qconf("item:chalice owned twice", "item:chalice", "evt:second_claim")
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [second, first])  # given out of order; D12 puts 002 first
    assert queue.read_bytes() == (
        QUEUE_HEADER.encode() + b"\n" + (block_text(first) + "\n" + block_text(second)).encode()
    )


def test_07_every_value_is_double_quoted_and_the_keys_are_in_order(tmp_path, clock):
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf(entity_id=None)])
    (entry,) = queue_entries(queue)
    assert list(entry) == [
        "id",
        "rule_id",
        "severity",
        "event_id",
        "entity_id",
        "summary",
        "detected_at",
        "status",
    ]
    assert entry["entity_id"] is None
    lines = queue.read_text(encoding="utf-8").split("\n")
    body = lines[lines.index("```yaml lorevault-queue") + 1 :]
    for line in body[:8]:
        key, _, value = line.partition(": ")
        assert value == "null" if key == "entity_id" else re.fullmatch(r'".*"', value)
    assert entry["status"] == "open"
    assert entry["detected_at"] == "2027-01-05T18:22:04Z"


def test_07_an_id_of_digits_only_reads_back_as_a_string(tmp_path, clock, monkeypatch):
    monkeypatch.setattr(checks, "_entry_id", lambda conflict: "1234567890123456")
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf()])
    assert 'id: "1234567890123456"\n' in queue.read_text(encoding="utf-8")
    (entry,) = queue_entries(queue)
    assert entry["id"] == "1234567890123456"
    assert isinstance(entry["id"], str)


def test_07_the_id_is_the_first_16_hex_of_the_sha256(tmp_path, clock):
    conflict = qconf("one", None)
    append_quarantine_queue(tmp_path / "queue.md", [conflict])
    (entry,) = queue_entries(tmp_path / "queue.md")
    assert entry["id"] == expected_id(conflict)
    assert re.fullmatch(r"[0-9a-f]{16}", entry["id"])


ESCAPE_VECTORS = [
    "fence\n```\nmore",
    "```",
    "back\\slash",
    'say "hi"',
    "tab\there",
    "dragon \U0001f409 and caf\u00e9",
    "# not a comment",
    "key: value",
    "*star",
    "&anchor",
    "!tag",
    "- dash",
    "  padded  ",
    "line\r\nbreak",
    "x" * 400,
]


@pytest.mark.parametrize("summary", ESCAPE_VECTORS)
def test_07_escaping_vectors_round_trip(tmp_path, clock, summary):
    queue = tmp_path / "queue.md"
    conflict = qconf(summary, entity_id="item:*odd & !chalice")
    append_quarantine_queue(queue, [conflict])
    (entry,) = queue_entries(queue)
    assert entry["summary"] == summary
    assert entry["entity_id"] == "item:*odd & !chalice"
    fences = [line for line in queue.read_text(encoding="utf-8").split("\n") if line[:3] == "```"]
    assert fences == ["```yaml lorevault-queue", "```"]
    append_quarantine_queue(queue, [conflict])  # the writer reads its own output back
    assert len(queue_entries(queue)) == 1


# --- T8 ---------------------------------------------------------------------------------------


def test_08_a_second_call_is_byte_identical(tmp_path, clock):
    queue = tmp_path / "queue.md"
    batch = [qconf("one"), qconf("two", "item:b", "evt:b")]
    append_quarantine_queue(queue, batch)
    before = queue.read_bytes()
    append_quarantine_queue(queue, batch)
    assert queue.read_bytes() == before
    assert len(queue_entries(queue)) == 2


def test_08_a_later_call_with_a_new_conflict_appends_only_that(tmp_path, clock):
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf("one")])
    before = queue.read_bytes()
    append_quarantine_queue(queue, [qconf("one"), qconf("two")])
    after = queue.read_bytes()
    assert after.startswith(before)
    assert after[len(before) :] == b"\n" + block_text(qconf("two")).encode()


def test_08_info_and_warn_are_not_written(tmp_path, clock):
    queue = tmp_path / "queue.md"
    batch = [qconf("i", severity="info"), qconf("w", severity="warn"), qconf("q")]
    append_quarantine_queue(queue, batch)
    assert [e["summary"] for e in queue_entries(queue)] == ["q"]
    assert {e["severity"] for e in queue_entries(queue)} == {"quarantine"}


def test_08_nothing_to_write_creates_no_file(tmp_path, clock):
    queue = tmp_path / "sub" / "queue.md"
    append_quarantine_queue(queue, [])
    append_quarantine_queue(queue, [qconf(severity="info"), qconf("w", severity="warn")])
    assert not queue.exists()
    assert not queue.parent.exists()
    assert not (tmp_path / "sub" / "queue.md.lock").exists()


def test_08_nothing_new_leaves_an_existing_file_untouched(tmp_path, clock):
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf()])
    os.utime(queue, ns=(1_000_000_000, 1_000_000_000))
    before = (queue.read_bytes(), queue.stat().st_mtime_ns)
    append_quarantine_queue(queue, [])
    append_quarantine_queue(queue, [qconf(severity="info")])
    append_quarantine_queue(queue, [qconf()])
    assert (queue.read_bytes(), queue.stat().st_mtime_ns) == before


def test_08_an_entry_the_dm_closed_is_not_appended_again(tmp_path, clock):
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf()])
    text = queue.read_text(encoding="utf-8").replace('status: "open"', 'status: "resolved"')
    queue.write_text(text, encoding="utf-8")
    append_quarantine_queue(queue, [qconf()])
    assert queue.read_text(encoding="utf-8") == text


@pytest.mark.parametrize(
    ("block", "line"),
    [
        ("id: [unclosed\n", 3),
        ("- just\n- a list\n", 3),
        ("id: 12\n", 3),
        ("rule_id: LV-CHK-001\n", 3),
        ("", 3),
    ],
)
def test_08_a_corrupt_queue_block_raises_and_leaves_the_file(tmp_path, clock, block, line):
    queue = tmp_path / "queue.md"
    original = f"My notes\n\n```yaml lorevault-queue\n{block}```\n".encode()
    queue.write_bytes(original)
    with pytest.raises(ValueError, match=rf"line {line}\b"):
        append_quarantine_queue(queue, [qconf()])
    assert queue.read_bytes() == original


def test_08_an_unclosed_queue_block_raises_and_leaves_the_file(tmp_path, clock):
    queue = tmp_path / "queue.md"
    original = b"```yaml lorevault-queue\nid: \"abc\"\n"
    queue.write_bytes(original)
    with pytest.raises(ValueError, match=r"line 1\b"):
        append_quarantine_queue(queue, [qconf()])
    assert queue.read_bytes() == original


def test_08_a_bare_yaml_block_and_other_text_are_kept(tmp_path, clock):
    queue = tmp_path / "queue.md"
    original = (
        b"# My table notes\n\n```yaml\nid: [this is not a queue entry\n```\n\n"
        b"```python\nprint('hi')\n```\n\nTrailing words, no final newline"
    )
    queue.write_bytes(original)
    append_quarantine_queue(queue, [qconf()])
    after = queue.read_bytes()
    assert after.startswith(original)
    assert after[len(original) :] == b"\n\n" + block_text(qconf()).encode()
    assert not after.startswith(QUEUE_HEADER.encode())


def test_08_a_crlf_file_keeps_its_bytes_and_nothing_is_duplicated(tmp_path, clock):
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf("one")])
    crlf = queue.read_bytes().replace(b"\n", b"\r\n")
    queue.write_bytes(crlf)
    append_quarantine_queue(queue, [qconf("one")])
    assert queue.read_bytes() == crlf
    append_quarantine_queue(queue, [qconf("one"), qconf("two")])
    after = queue.read_bytes()
    assert after.startswith(crlf)
    added = after[len(crlf) :]
    assert b"\r" not in added
    assert [e["summary"] for e in queue_entries(queue)] == ["one", "two"]


def test_08_trailing_spaces_on_a_fence_are_still_recognised(tmp_path, clock):
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf("one")])
    padded = queue.read_bytes().replace(b"lorevault-queue\n", b"lorevault-queue \t\n")
    queue.write_bytes(padded)
    append_quarantine_queue(queue, [qconf("one")])
    assert queue.read_bytes() == padded


def test_08_missing_parent_directories_are_created(tmp_path, clock):
    queue = tmp_path / "quarantine" / "deeper" / "queue.md"
    append_quarantine_queue(str(queue), [qconf()])
    assert queue.read_bytes().startswith(QUEUE_HEADER.encode())
    assert queue.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("bad", [(qconf(),), "text", None, [qconf(), "not a conflict"], {qconf()}])
def test_08_conflicts_must_be_a_list_of_conflicts(tmp_path, bad):
    with pytest.raises(TypeError):
        append_quarantine_queue(tmp_path / "queue.md", bad)
    assert not (tmp_path / "queue.md").exists()


def test_08_a_directory_at_the_path_raises(tmp_path):
    with pytest.raises(IsADirectoryError):
        append_quarantine_queue(tmp_path, [qconf()])


def test_08_a_symlink_is_written_through_and_stays_a_link(tmp_path, clock):
    real = tmp_path / "real" / "queue.md"
    append_quarantine_queue(real, [qconf("one")])
    link = tmp_path / "link.md"
    link.symlink_to(real)
    append_quarantine_queue(link, [qconf("two")])
    assert link.is_symlink()
    assert os.readlink(link) == str(real)
    assert [e["summary"] for e in queue_entries(real)] == ["one", "two"]


def test_08_an_existing_mode_is_kept(tmp_path, clock):
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf("one")])
    os.chmod(queue, 0o640)
    append_quarantine_queue(queue, [qconf("two")])
    assert queue.stat().st_mode & 0o7777 == 0o640


def test_08_the_lock_is_taken_exclusively_and_the_lock_file_stays(tmp_path, clock, monkeypatch):
    calls = []
    real_flock = fcntl.flock

    def spy(fd, operation):
        calls.append(operation)
        return real_flock(fd, operation)

    monkeypatch.setattr(checks.fcntl, "flock", spy)
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf()])
    assert calls == [fcntl.LOCK_EX]
    assert (tmp_path / "queue.md.lock").exists()
    append_quarantine_queue(queue, [qconf("two")])
    assert (tmp_path / "queue.md.lock").exists()


def test_08_no_temporary_file_is_left_behind(tmp_path, clock):
    queue = tmp_path / "queue.md"
    append_quarantine_queue(queue, [qconf("one")])
    append_quarantine_queue(queue, [qconf("two")])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["queue.md", "queue.md.lock"]

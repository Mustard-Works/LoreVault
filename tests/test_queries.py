"""Queries: the observer and canon read paths of what_does_observer_know (v0.2.0, slice 02).

Every vault here compiles into ``tmp_path``; nothing writes ``lorevault.db`` into the repository.
"""

import ast
import sqlite3
from pathlib import Path

import pytest
import yaml

import lorevault
from lorevault import compile_vault, queries, what_does_observer_know

SAMPLE = Path(__file__).parent / "fixtures" / "sample_vault"

OBSERVER_KEYS = [
    "edge_id",
    "status",
    "world_calendar",
    "world_start",
    "world_end",
    "observer",
    "known_from_session",
    "certainty",
    "projection",
]
CANON_KEYS = OBSERVER_KEYS + ["kind", "summary", "session_recorded", "supersedes", "incidences"]


# --- helpers ---------------------------------------------------------------------------------


def strings(value):
    """Yield every string in a nested result, dict keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings(key)
            yield from strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from strings(item)


def entity(entity_id, name, kind="npc"):
    """An entity record."""
    return {"id": entity_id, "type": kind, "name": name, "created_session": 1}


def event(
    edge_id,
    rec,
    *,
    kind="event",
    summary="A summary.",
    status=None,
    world=None,
    incidences=(),
    observations=(),
    provenance=None,
):
    """An event record; observations are (observer, known_from_session, certainty, projection)."""
    record = {"id": edge_id, "kind": kind, "summary": summary, "session_recorded": rec}
    if status is not None:
        record["status"] = status
    if world is not None:
        record["world_time"] = world
    if provenance is not None:
        record["provenance"] = provenance
    if incidences:
        record["incidences"] = [{"entity": e, "role": r} for e, r in incidences]
    if observations:
        record["observations"] = [
            {"observer": o, "known_from_session": k, "certainty": c, "projection": p}
            for o, k, c, p in observations
        ]
    return record


def build_vault(root, entities=(), events=()):
    """Write entity and event records as YAML files under root and return root."""
    for sub, records in (("entities", entities), ("events", events)):
        (root / sub).mkdir(parents=True, exist_ok=True)
        for index, record in enumerate(records):
            text = yaml.safe_dump(record, sort_keys=False)
            (root / sub / f"{index:03d}.yaml").write_text(text, encoding="utf-8")
    return root


CANARY_OBSERVERS = ("party", "faction:canary_cult", "pc:canary_pc", "nobody_canary")


def build_canary_vault(root):
    """Build the canary vault (shared with slice 04): every secret field carries a sentinel.

    Returns ``(vault, tokens)`` where ``tokens`` maps each observer (and ``"dm"``) to the canary
    strings that are legitimately its own. ``kind`` is an enum, so it cannot carry a sentinel;
    its absence is pinned by the exact key set instead. ``provenance`` carries ``CANARY-PROV-``
    and no function may ever return it.
    """
    spec = {
        # edge: (recorded, status, world, {observer: [known_from_session, ...]}, dm_known)
        "evt:e0": (2, None, {"start": 10}, {"party": [3], "faction:canary_cult": [4],
                                             "pc:canary_pc": [2]}, [2]),
        "evt:e1": (5, None, {"calendar": "Cal", "start": 7, "end": 9}, {"party": [8, 12],
                                                                         "pc:canary_pc": [6]}, [5]),
        "evt:e2": (7, "quarantined", None, {"party": [7], "faction:canary_cult": [9]}, [7]),
        "evt:e3": (10, "retracted", {"start": 1}, {"party": [10]}, [10]),
        "evt:e4": (15, None, None, {"party": [5]}, [15]),
        "evt:e5": (3, None, {"start": 3}, {}, [3]),
        "evt:e6": (1, None, None, {"party": [1], "pc:canary_pc": [1], "faction:canary_cult": [1]},
                   []),
        "evt:e7": (6, None, {"start": 5}, {"faction:canary_cult": [6]}, [6]),
    }  # fmt: skip
    own = {"dm": set()} | {observer: set() for observer in CANARY_OBSERVERS}
    events = []
    for edge, (rec, status, world, observers, dm_known) in spec.items():
        observations = []
        for known in dm_known:
            token = f"CANARY-DM-{edge}"
            own["dm"].add(token)
            observations.append(("dm", known, "certain", token))
        for observer, knowns in observers.items():
            for known in knowns:
                if edge == "evt:e6":
                    text = "shared rumour text"  # identical projection for several observers
                else:
                    text = f"CANARY-OBS-{observer}-{edge}"
                    own[observer].add(text)
                observations.append((observer, known, "suspected", text))
        own["dm"].update({f"CANARY-SUM-{edge}", f"CANARY-INC-{edge}"})
        events.append(
            event(
                edge,
                rec,
                kind="rumor" if edge == "evt:e2" else "event",
                summary=f"CANARY-SUM-{edge}",
                status=status,
                world=world,
                incidences=[(f"item:CANARY-INC-{edge}", "subject")],
                observations=observations,
                provenance={"source_file": f"CANARY-PROV-{edge}"},
            )
        )
    return build_vault(root, [entity("faction:canary_cult", "Cult", "faction")], events), own


def compile_to(tmp_path, vault, name="index.db"):
    """Compile a vault into tmp_path and return the open connection."""
    return compile_vault(vault, tmp_path / name)


@pytest.fixture
def sample(tmp_path):
    """The sample vault compiled into tmp_path."""
    conn = compile_to(tmp_path, SAMPLE)
    yield conn
    conn.close()


def ids(rows):
    """The edge ids of a result, in order."""
    return [row["edge_id"] for row in rows]


def by_id(rows, edge_id):
    """The single row for one edge id."""
    (row,) = [r for r in rows if r["edge_id"] == edge_id]
    return row


# --- requirement 1 and 2: the handoff gates -------------------------------------------------


def test_ac1_party_session_12_suspects_the_faction_without_leaking(sample):
    rows = what_does_observer_know(sample, "party", 12)
    row = by_id(rows, "evt:duke_poisoned")
    assert row["certainty"] == "suspected"
    faction = sample.execute(
        "SELECT name FROM entities WHERE id = ?", ("faction:rival_faction",)
    ).fetchone()[0]
    assert faction in row["projection"]
    for text in strings(rows):
        lowered = text.lower()
        assert "vance" not in lowered
        assert "pale chamberlain" not in lowered
        assert "lord_vance" not in lowered


def test_ac2_party_session_14_learns_lord_vance(sample):
    rows = what_does_observer_know(sample, "party", 14)
    row = by_id(rows, "evt:duke_poisoned")
    assert row["certainty"] == "certain"
    assert "Lord Vance" in row["projection"]
    faction = sample.execute(
        "SELECT name FROM entities WHERE id = ?", ("faction:rival_faction",)
    ).fetchone()[0]
    assert not any(faction in r["projection"] for r in rows)  # no session-12 projection survives


# --- requirement 3: quarantine ---------------------------------------------------------------


def test_quarantined_hidden_by_default_and_retracted_never(tmp_path):
    seen = [("dm", 1, "certain", "dm view"), ("party", 1, "certain", "party view"),
            ("faction:f1", 1, "certain", "faction view")]  # fmt: skip
    vault = build_vault(
        tmp_path / "v",
        [entity("faction:f1", "F", "faction")],
        [
            event("evt:ok", 1, observations=seen),
            event("evt:quar", 1, status="quarantined", observations=seen),
            event("evt:ret", 1, status="retracted", observations=seen),
        ],
    )
    conn = compile_to(tmp_path, vault)
    for observer in ("party", "faction:f1", "dm"):
        assert ids(what_does_observer_know(conn, observer, 5)) == ["evt:ok"]
        assert ids(what_does_observer_know(conn, observer, 5, include_quarantined=True)) == [
            "evt:ok",
            "evt:quar",
        ]
        assert ids(what_does_observer_know(conn, observer, 5, True)) == ["evt:ok", "evt:quar"]
    conn.close()


# --- requirement 4: the dm canon view (TJ: Q1 = A) -------------------------------------------


def test_dm_view_is_canon_with_null_projection_where_unobserved(sample):
    rows = what_does_observer_know(sample, "dm", 12)
    assert ids(rows) == ["evt:duke_poisoned", "evt:harvest_feast"]  # chalice is quarantined
    assert all(list(row) == CANON_KEYS for row in rows)
    feast = by_id(rows, "evt:harvest_feast")
    assert feast["known_from_session"] is None
    assert feast["certainty"] is None
    assert feast["projection"] is None
    assert feast["observer"] == "dm"
    assert feast["kind"] == "event"
    assert feast["summary"].startswith("The harvest feast")
    poisoned = by_id(rows, "evt:duke_poisoned")
    assert poisoned["known_from_session"] == 10
    assert poisoned["certainty"] == "certain"
    assert "Lord Vance" in poisoned["projection"]
    assert poisoned["session_recorded"] == 10
    assert poisoned["supersedes"] is None
    assert poisoned["incidences"] == [
        {"entity_id": "faction:rival_faction", "role": "patron"},
        {"entity_id": "item:silver_chalice", "role": "instrument"},
        {"entity_id": "npc:duke_aldric", "role": "victim"},
        {"entity_id": "npc:lord_vance", "role": "poisoner"},
    ]


def test_dm_view_respects_recording_session_and_quarantine(sample):
    assert ids(what_does_observer_know(sample, "dm", 9)) == ["evt:harvest_feast"]
    rows = what_does_observer_know(sample, "dm", 12, include_quarantined=True)
    assert ids(rows) == ["evt:chalice_rumor", "evt:duke_poisoned", "evt:harvest_feast"]
    rumor = by_id(rows, "evt:chalice_rumor")
    assert rumor["status"] == "quarantined"
    assert rumor["projection"] is None


# --- requirement 5: observer row keys, no kind (R28) -----------------------------------------


def test_observer_rows_have_exact_keys_and_no_kind(tmp_path):
    vault = build_vault(
        tmp_path / "v",
        [],
        [
            event(
                "evt:vance_poisons_duke",
                1,
                kind="rumor",
                world={"calendar": "Reckoning", "start": 3, "end": 4},
                observations=[("party", 1, "suspected", "Something happened.")],
            )
        ],
    )
    conn = compile_to(tmp_path, vault)
    (row,) = what_does_observer_know(conn, "party", 1)
    assert row["edge_id"] == "evt:vance_poisons_duke"
    assert "kind" not in row
    assert list(row) == OBSERVER_KEYS
    assert (row["world_calendar"], row["world_start"], row["world_end"]) == ("Reckoning", 3, 4)
    conn.close()


# --- requirement 6: knowledge time (R32) -----------------------------------------------------


def test_edge_recorded_at_15_is_absent_before_15(tmp_path):
    vault = build_vault(
        tmp_path / "v",
        [],
        [
            event(
                "evt:late",
                15,
                observations=[("party", 5, "certain", "p"), ("dm", 15, "certain", "d")],
            )
        ],
    )
    conn = compile_to(tmp_path, vault)
    for session in range(5, 15):
        assert what_does_observer_know(conn, "party", session) == []
        assert what_does_observer_know(conn, "dm", session) == []
    assert ids(what_does_observer_know(conn, "party", 15)) == ["evt:late"]
    assert ids(what_does_observer_know(conn, "dm", 15)) == ["evt:late"]
    conn.close()


# --- requirement 9 (tie and lower certainty) --------------------------------------------------


def test_same_session_tie_goes_to_the_later_entry_and_later_less_certain_wins(tmp_path):
    vault = build_vault(
        tmp_path / "v",
        [],
        [
            event("evt:tie", 1, observations=[("party", 5, "certain", "first"),
                                              ("party", 5, "suspected", "second")]),
            event("evt:lower", 1, observations=[("party", 3, "certain", "sure"),
                                                ("party", 6, "doubtful", "unsure")]),
        ],
    )  # fmt: skip
    conn = compile_to(tmp_path, vault)
    rows = what_does_observer_know(conn, "party", 5)
    assert by_id(rows, "evt:tie")["projection"] == "second"
    assert by_id(rows, "evt:lower")["projection"] == "sure"
    rows = what_does_observer_know(conn, "party", 6)
    assert by_id(rows, "evt:lower")["projection"] == "unsure"
    assert by_id(rows, "evt:lower")["certainty"] == "doubtful"
    conn.close()


# --- requirement 9 (inputs, R36) --------------------------------------------------------------


def test_input_validation(sample):
    for bad in ("", None, 7):
        with pytest.raises(ValueError):
            what_does_observer_know(sample, bad, 12)
    for bad in (-1, 2**63):
        with pytest.raises(ValueError):
            what_does_observer_know(sample, "party", bad)
    for bad in (True, False, "12", 1.0, None):
        with pytest.raises(TypeError):
            what_does_observer_know(sample, "party", bad)
    assert what_does_observer_know(sample, "party", 0) == []
    assert what_does_observer_know(sample, "party", 2**63 - 1) != []


def test_unknown_observer_and_quotes_bind_safely(sample):
    assert what_does_observer_know(sample, "nobody", 20) == []
    nasty = "x'; DROP TABLE observations; --"
    assert what_does_observer_know(sample, nasty, 20) == []
    assert sample.execute("SELECT count(*) FROM observations").fetchone()[0] > 0


def test_uppercase_dm_is_an_ordinary_observer(tmp_path):
    vault = build_vault(
        tmp_path / "v",
        [],
        [
            event(
                "evt:x",
                1,
                observations=[("DM", 1, "certain", "shouted"), ("dm", 1, "certain", "real")],
            )
        ],
    )
    conn = compile_to(tmp_path, vault)
    (row,) = what_does_observer_know(conn, "DM", 1)
    assert list(row) == OBSERVER_KEYS
    assert row["projection"] == "shouted"
    (row,) = what_does_observer_know(conn, "dm", 1)
    assert list(row) == CANON_KEYS
    conn.close()


def test_sqlite_version_guard_is_checked_per_call(sample, monkeypatch):
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 24, 0))
    with pytest.raises(RuntimeError, match=r"3\.24\.0"):
        what_does_observer_know(sample, "party", 12)


# --- requirement 8: connection hygiene (US8, R33) ---------------------------------------------


def _dict_factory(cursor, row):
    """A dict row factory, to prove the queries ignore the caller's."""
    return {col[0]: value for col, value in zip(cursor.description, row)}


def test_results_and_connection_unchanged_under_any_factory(sample):
    calls = [("party", 12, False), ("party", 14, True), ("dm", 12, False), ("dm", 14, True),
             ("nobody", 14, False)]  # fmt: skip

    def run():
        return [what_does_observer_know(sample, o, s, q) for o, s, q in calls]

    def attrs():
        return (sample.row_factory, sample.text_factory, sample.total_changes,
                sample.in_transaction, sample.isolation_level)  # fmt: skip

    baseline = run()
    for row_factory, text_factory in (
        (None, str),
        (sqlite3.Row, str),
        (_dict_factory, str),
        (None, bytes),
    ):
        sample.row_factory = row_factory
        sample.text_factory = text_factory
        before = attrs()
        assert run() == baseline
        assert attrs() == before
        assert sample.in_transaction is False


# --- the source rules (R35, R44) --------------------------------------------------------------


def test_source_has_no_null_ordering_or_json_functions_and_imports_only_stdlib_pair():
    path = Path(queries.__file__)
    source = path.read_text(encoding="utf-8")
    assert "NULLS" not in source
    assert "json_" not in source
    imported = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
    assert imported == {"sqlite3", "typing"}


def test_observer_sql_never_reads_dm_columns():
    sql = queries._observer_sql("(?, ?)").lower()
    for word in ("kind", "summary", "incidences", "provenance", "supersedes"):
        assert word not in sql


def test_function_is_exported():
    assert "what_does_observer_know" in lorevault.__all__


# --- requirement 12 (this slice's half): determinism -----------------------------------------


def test_two_compiles_give_identical_results(tmp_path):
    first = compile_to(tmp_path, SAMPLE, "a.db")
    second = compile_to(tmp_path, SAMPLE, "b.db")
    for observer in ("dm", "party", "nobody"):
        for session in (0, 9, 12, 14, 20):
            for quarantined in (False, True):
                a = what_does_observer_know(first, observer, session, quarantined)
                b = what_does_observer_know(second, observer, session, quarantined)
                assert a == b
    first.close()
    second.close()


# --- requirement 7: the canary sweep (US7, R34, R43) ------------------------------------------


def test_canary_sweep_finds_no_foreign_canary(tmp_path, capsys):
    vault, own = build_canary_vault(tmp_path / "canary")
    conn = compile_to(tmp_path, vault)
    everything = set().union(*own.values())
    # Provenance is stored but never returned, to anyone: it is foreign to every observer.
    everything |= {f"CANARY-PROV-evt:e{n}" for n in range(8)}
    swept = ("dm",) + CANARY_OBSERVERS
    calls = 0
    nonempty = {observer: False for observer in swept}
    for observer in swept:
        keys = CANON_KEYS if observer == "dm" else OBSERVER_KEYS
        for session in range(0, 21):
            for quarantined in (False, True):
                rows = what_does_observer_know(conn, observer, session, quarantined)
                calls += 1
                nonempty[observer] = nonempty[observer] or bool(rows)
                assert all(list(row) == keys for row in rows)
                found = {t for t in everything for s in strings(rows) if t in s}
                assert found <= own[observer], (observer, session, found - own[observer])
    conn.close()
    print(f"canary sweep: {len(swept)} observers x 21 sessions x 1 function x 2 settings"
          f" = {calls} calls, 0 foreign canaries")  # fmt: skip
    assert calls == len(swept) * 21 * 2
    assert nonempty == {"dm": True, "party": True, "faction:canary_cult": True,
                        "pc:canary_pc": True, "nobody_canary": False}  # fmt: skip

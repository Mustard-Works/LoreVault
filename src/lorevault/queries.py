"""Observer-scoped, point-in-time reads of a compiled LoreVault index.

``what_does_observer_know`` answers "what did this observer know at this session?" with plain
``list[dict]`` rows. Absence is the firewall: the observer path selects only that observer's own
winning observation plus the event fields every observer of an event sees (``edge_id``,
``status`` and the ``world_*`` columns); it never reads the DM-only columns, so there is nothing
to redact. The firewall stops accidental cross-observer reads among trusted callers. It is not
authorization.

Only ``SELECT`` statements with ``?`` parameters run, on a fresh cursor, so the caller's
connection attributes, transaction state and row factory are left as they were. The SQL stays
within SQLite 3.25 (window functions, no JSON functions, no null-ordering clause).
"""

import sqlite3
from typing import Any

_MIN_SQLITE = (3, 25, 0)
_MAX_SESSION = 2**63 - 1

# The handoff's visibility mask: the observer's latest observation known by the session; the
# later list entry (higher id) wins a same-session tie. Shared by both read paths.
_RANKED_CTE = (
    "WITH ranked AS ("
    " SELECT o.edge_id AS edge_id, o.observer AS observer,"
    " o.known_from_session AS known_from_session, o.certainty AS certainty,"
    " o.projection AS projection,"
    " ROW_NUMBER() OVER (PARTITION BY o.edge_id"
    " ORDER BY o.known_from_session DESC, o.id DESC) AS rn"
    " FROM observations o WHERE o.observer = ? AND o.known_from_session <= ?)"
)

# Placeholder lists for the visible statuses; the status values themselves are bound.
_STATUS_MARKS = {False: "(?)", True: "(?, ?)"}
_STATUS_VALUES = {False: ("canonical",), True: ("canonical", "quarantined")}

_OBSERVER_COLUMNS = (
    "edge_id",
    "status",
    "world_calendar",
    "world_start",
    "world_end",
    "observer",
    "known_from_session",
    "certainty",
    "projection",
)
_CANON_COLUMNS = _OBSERVER_COLUMNS + (
    "kind",
    "summary",
    "session_recorded",
    "supersedes",
    "incidences",
)


def _check_sqlite() -> None:
    """Refuse an SQLite older than 3.25, read at call time so a patched version is honoured."""
    found = tuple(sqlite3.sqlite_version_info)
    if found < _MIN_SQLITE:
        name = ".".join(str(part) for part in found)
        raise RuntimeError(f"lorevault.queries needs SQLite 3.25 or newer; found {name}")


def _check_observer(observer_id: Any) -> None:
    if not isinstance(observer_id, str) or not observer_id:
        raise ValueError("observer_id must be a non-empty string")


def _check_session(as_of_session: Any) -> None:
    if isinstance(as_of_session, bool) or not isinstance(as_of_session, int):
        raise TypeError("as_of_session must be an int")
    if not 0 <= as_of_session <= _MAX_SESSION:
        raise ValueError("as_of_session must be between 0 and 2**63 - 1")


def _statuses(include_quarantined: bool) -> tuple[str, tuple[str, ...]]:
    """The status placeholder list and its bound values, from two fixed literals."""
    key = bool(include_quarantined)
    return _STATUS_MARKS[key], _STATUS_VALUES[key]


def _observer_sql(marks: str) -> str:
    """The observer path: the CTE joined to ``hyperedges`` for status, world time and recording.

    It selects no summary, kind, supersedes, provenance or incidence, and no other observer's row.
    """
    return (
        _RANKED_CTE
        + " SELECT h.id, h.status, h.world_calendar, h.world_start, h.world_end,"
        " r.observer, r.known_from_session, r.certainty, r.projection"
        " FROM ranked r JOIN hyperedges h ON h.id = r.edge_id"
        f" WHERE r.rn = 1 AND h.status IN {marks} AND h.session_recorded <= ?"
        " ORDER BY h.id"
    )


def _canon_sql(marks: str) -> str:
    """The canon path: every visible edge, with the dm's winning observation joined on if any."""
    return (
        _RANKED_CTE
        + " SELECT h.id, h.status, h.world_calendar, h.world_start, h.world_end,"
        " r.known_from_session, r.certainty, r.projection,"
        " h.kind, h.summary, h.session_recorded, h.supersedes"
        " FROM hyperedges h LEFT JOIN ranked r ON r.edge_id = h.id AND r.rn = 1"
        f" WHERE h.status IN {marks} AND h.session_recorded <= ?"
        " ORDER BY h.id"
    )


def _incidence_sql(marks: str) -> str:
    return (
        "SELECT i.edge_id, i.entity_id, i.role FROM incidences i"
        " JOIN hyperedges h ON h.id = i.edge_id"
        f" WHERE h.status IN {marks} AND h.session_recorded <= ?"
        " ORDER BY i.edge_id, i.entity_id, i.role"
    )


def _text(value: Any) -> Any:
    """Decode bytes (a caller's ``text_factory``) as UTF-8 so results match under any factory."""
    return value.decode("utf-8") if isinstance(value, bytes) else value


def _rows(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...]) -> list[tuple[Any, ...]]:
    """Run one SELECT on a fresh cursor with no row factory; return plain tuples."""
    cursor = conn.cursor()
    try:
        cursor.row_factory = None
        cursor.execute(sql, params)
        return [tuple(_text(value) for value in row) for row in cursor.fetchall()]
    finally:
        cursor.close()


def what_does_observer_know(
    conn: sqlite3.Connection,
    observer_id: str,
    as_of_session: int,
    include_quarantined: bool = False,
) -> list[dict[str, Any]]:
    """Return what ``observer_id`` knew at ``as_of_session``, sorted by ``edge_id``.

    Any observer but the exact string ``"dm"`` gets observer rows: ``edge_id``, ``status``,
    ``world_calendar``, ``world_start``, ``world_end``, ``observer``, ``known_from_session``,
    ``certainty`` and ``projection``. ``"dm"`` gets canon rows: those keys, then ``kind``,
    ``summary``, ``session_recorded``, ``supersedes`` and ``incidences``; the dm projection
    fields are ``None`` where no dm observation is visible. An edge is visible when its status
    is ``canonical`` (or ``quarantined`` on request) and it was recorded by ``as_of_session``;
    ``retracted`` is never returned. An unknown observer returns ``[]``.

    Raises ``ValueError`` for an empty observer or a session outside 0..2**63-1, ``TypeError``
    for a session that is not an ``int`` (a ``bool`` included) and ``RuntimeError`` for an
    SQLite older than 3.25.
    """
    _check_sqlite()
    _check_observer(observer_id)
    _check_session(as_of_session)
    marks, values = _statuses(include_quarantined)

    if observer_id != "dm":
        sql = _observer_sql(marks)
        params = (observer_id, as_of_session, *values, as_of_session)
        return [dict(zip(_OBSERVER_COLUMNS, row)) for row in _rows(conn, sql, params)]

    params = (observer_id, as_of_session, *values, as_of_session)
    canon = _rows(conn, _canon_sql(marks), params)
    incidences: dict[str, list[dict[str, str]]] = {}
    for edge_id, entity_id, role in _rows(conn, _incidence_sql(marks), (*values, as_of_session)):
        incidences.setdefault(edge_id, []).append({"entity_id": entity_id, "role": role})
    result = []
    for row in canon:
        # row: id, status, world_* (3), then the dm projection (3), then kind..supersedes (4).
        in_order = (*row[:5], "dm", *row[5:], incidences.get(row[0], []))
        result.append(dict(zip(_CANON_COLUMNS, in_order)))
    return result

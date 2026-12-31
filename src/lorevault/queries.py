"""Observer-scoped, point-in-time reads of a compiled LoreVault index.

``what_does_observer_know`` answers "what did this observer know at this session?" with plain
``list[dict]`` rows; ``get_entity_history`` and ``get_timeline`` read the same two paths.
Absence is the firewall: the observer path selects only that observer's own winning
observation plus the event fields every observer of an event sees (``edge_id``,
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
    " o.projection AS projection, o.id AS obs_id,"
    " ROW_NUMBER() OVER (PARTITION BY o.edge_id"
    " ORDER BY o.known_from_session DESC, o.id DESC) AS rn"
    " FROM observations o WHERE o.observer = ? AND o.known_from_session <= ?)"
)

# Placeholder lists for the visible statuses; the status values themselves are bound.
_STATUS_MARKS = {False: "(?)", True: "(?, ?)"}
_STATUS_VALUES = {False: ("canonical",), True: ("canonical", "quarantined")}

# The two timeline orders: fixed ORDER BY texts chosen by dictionary lookup, so a caller's
# ``order_by`` is only ever a key and never reaches the SQL. ``(x IS NULL, x)`` puts a missing
# value last without a null-ordering clause. The session key is the winning observation's
# session, or on a canon edge with no dm observation the session it was recorded.
_SESSION_KEY = "COALESCE(r.known_from_session, h.session_recorded)"
_ORDER_BY = {
    "world_start": (
        "h.world_start IS NULL, h.world_start, h.world_end IS NULL, h.world_end,"
        f" {_SESSION_KEY}, h.id"
    ),
    "known_from_session": f"{_SESSION_KEY}, h.id",
}

# Edge filters for an entity's history, one per view (bound parameter: the entity id).
_INCIDENT_FILTER = (
    " AND EXISTS (SELECT 1 FROM incidences i WHERE i.edge_id = h.id AND i.entity_id = ?)"
)
_ABOUT_FILTER = (
    " AND EXISTS (SELECT 1 FROM observation_about a"
    " WHERE a.observation_id = r.obs_id AND a.entity_id = ?)"
)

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


def _check_entity(entity_id: Any) -> None:
    if not isinstance(entity_id, str) or not entity_id:
        raise ValueError("entity_id must be a non-empty string")


def _check_order_by(order_by: Any) -> str:
    """Return the ORDER BY text for an allowed ``order_by``; refuse anything else."""
    if not isinstance(order_by, str) or order_by not in _ORDER_BY:
        allowed = " and ".join(repr(name) for name in _ORDER_BY)
        raise ValueError(f"order_by must be one of {allowed}")
    return _ORDER_BY[order_by]


def _statuses(include_quarantined: bool) -> tuple[str, tuple[str, ...]]:
    """The status placeholder list and its bound values, from two fixed literals."""
    key = bool(include_quarantined)
    return _STATUS_MARKS[key], _STATUS_VALUES[key]


def _observer_sql(marks: str, order: str = "h.id", extra: str = "") -> str:
    """The observer path: the CTE joined to ``hyperedges`` for status, world time and recording.

    It selects no summary, kind, supersedes, provenance or incidence, and no other observer's row.
    ``order`` and ``extra`` are fixed fragments from this module, never a caller's text.
    """
    return (
        _RANKED_CTE
        + " SELECT h.id, h.status, h.world_calendar, h.world_start, h.world_end,"
        " r.observer, r.known_from_session, r.certainty, r.projection"
        " FROM ranked r JOIN hyperedges h ON h.id = r.edge_id"
        f" WHERE r.rn = 1 AND h.status IN {marks} AND h.session_recorded <= ?{extra}"
        f" ORDER BY {order}"
    )


def _canon_sql(marks: str, order: str = "h.id", extra: str = "") -> str:
    """The canon path: every visible edge, with the dm's winning observation joined on if any."""
    return (
        _RANKED_CTE
        + " SELECT h.id, h.status, h.world_calendar, h.world_start, h.world_end,"
        " r.known_from_session, r.certainty, r.projection,"
        " h.kind, h.summary, h.session_recorded, h.supersedes"
        " FROM hyperedges h LEFT JOIN ranked r ON r.edge_id = h.id AND r.rn = 1"
        f" WHERE h.status IN {marks} AND h.session_recorded <= ?{extra}"
        f" ORDER BY {order}"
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
    return _read(conn, observer_id, as_of_session, include_quarantined, "h.id", None)


def _read(
    conn: sqlite3.Connection,
    observer_id: str,
    as_of_session: int,
    include_quarantined: bool,
    order: str,
    entity_id: str | None,
) -> list[dict[str, Any]]:
    """The two read paths, already validated. ``entity_id`` narrows to one entity's edges.

    The canon view (``"dm"``) filters on ``incidences`` and adds ``roles``; the observer view
    filters on the ``about`` list of the winning observation only, so current belief decides.
    """
    marks, values = _statuses(include_quarantined)
    params: tuple[Any, ...] = (observer_id, as_of_session, *values, as_of_session)

    if observer_id != "dm":
        extra = "" if entity_id is None else _ABOUT_FILTER
        if entity_id is not None:
            params += (entity_id,)
        rows = _rows(conn, _observer_sql(marks, order, extra), params)
        return [dict(zip(_OBSERVER_COLUMNS, row)) for row in rows]

    extra = "" if entity_id is None else _INCIDENT_FILTER
    if entity_id is not None:
        params += (entity_id,)
    canon = _rows(conn, _canon_sql(marks, order, extra), params)
    incidences: dict[str, list[dict[str, str]]] = {}
    for edge_id, incident, role in _rows(conn, _incidence_sql(marks), (*values, as_of_session)):
        incidences.setdefault(edge_id, []).append({"entity_id": incident, "role": role})
    result = []
    for row in canon:
        # row: id, status, world_* (3), then the dm projection (3), then kind..supersedes (4).
        in_order = (*row[:5], "dm", *row[5:], incidences.get(row[0], []))
        item = dict(zip(_CANON_COLUMNS, in_order))
        if entity_id is not None:
            # Already sorted by (entity_id, role), so the roles come out sorted.
            item["roles"] = [i["role"] for i in item["incidences"] if i["entity_id"] == entity_id]
        result.append(item)
    return result


def get_entity_history(
    conn: sqlite3.Connection,
    entity_id: str,
    observer_id: str,
    as_of_session: int,
    *,
    include_quarantined: bool = False,
) -> list[dict[str, Any]]:
    """Return the visible edges that involve ``entity_id`` for ``observer_id``, in timeline order.

    Ordered like ``get_timeline`` with its default ``order_by``. ``"dm"`` gets canon rows for
    every visible edge where the entity is incident, each with ``roles``, the sorted list of the
    entity's roles on that edge. Any other observer gets observer rows (no ``roles``) for the
    edges whose winning observation, the observer's latest known by ``as_of_session``, lists
    the entity in its ``about``; an earlier observation's ``about`` selects nothing. The id is
    matched exactly: no alias, ``merged_into`` or ``supersedes`` is followed. An unknown entity
    or observer returns ``[]``.

    Raises ``ValueError`` for an empty entity or observer or an out-of-range session,
    ``TypeError`` for a session that is not an ``int`` and ``RuntimeError`` for SQLite < 3.25.
    """
    _check_sqlite()
    _check_entity(entity_id)
    _check_observer(observer_id)
    _check_session(as_of_session)
    order = _ORDER_BY["world_start"]
    return _read(conn, observer_id, as_of_session, include_quarantined, order, entity_id)


def get_timeline(
    conn: sqlite3.Connection,
    observer_id: str,
    as_of_session: int,
    order_by: str = "world_start",
    *,
    include_quarantined: bool = False,
) -> list[dict[str, Any]]:
    """Return the edge set of ``what_does_observer_know``, ordered by ``order_by``.

    ``"world_start"`` sorts ``world_start`` ascending with missing times last, then ``world_end``
    (missing last), the session key and ``edge_id``. ``"known_from_session"`` sorts by the
    session key, then ``edge_id``. The session key is ``known_from_session``; on a canon row,
    the dm's, or the session the edge was recorded where no dm observation is visible.

    Raises ``ValueError`` for any other ``order_by`` (it never reaches the SQL) and otherwise as
    ``what_does_observer_know``.
    """
    _check_sqlite()
    _check_observer(observer_id)
    _check_session(as_of_session)
    order = _check_order_by(order_by)
    return _read(conn, observer_id, as_of_session, include_quarantined, order, None)

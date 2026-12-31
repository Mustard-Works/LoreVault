"""Deterministic, read-only consistency checks over a compiled LoreVault index.

``run_all_checks`` reads the index on a fresh cursor, evaluates the rules in Python over the
loaded rows and returns typed ``Conflict`` records in one fixed order. It never writes: the
caller's connection is left as it was. Checks report and never repair.

``append_quarantine_queue`` is the one writer: it appends quarantine conflicts to the DM's
Markdown queue file, idempotently and durably, and never alters the DM's text.

This module imports only the set allowed by mission v030 section 5.1: ``sqlite3``,
``dataclasses``, ``typing``, ``datetime``, ``fcntl``, ``hashlib``, ``os``, ``pathlib``, ``re``,
``secrets``, ``json`` and ``yaml``. It does not import ``compiler``, ``schema`` or ``queries``.
"""

import fcntl
import hashlib
import json
import os
import re
import secrets
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import yaml

# Mirrored from schema.py (ENTITY_STATUSES); tests/test_checks.py asserts the two stay equal.
ENTITY_STATUSES = ("active", "retired", "deceased", "merged", "destroyed", "consumed")

_RULE_ID = re.compile(r"LV-CHK-00[1-6]|LV-ING-00[1-9]")
_SEVERITIES = ("info", "warn", "quarantine")
_PROVISIONAL = "provisional"
_CONFIDENCE_FLOOR = 0.85
_GONE = ("deceased", "retired")  # statuses LV-CHK-001 watches
_EXEMPT_ROLES = frozenset({"flashback", "corpse", "memory", "undead", "mentioned"})
_EXEMPT_KINDS = frozenset({"rumor", "amendment", "retraction"})
_UNIQUE_EXEMPT_STATUSES = ("destroyed", "consumed")
_NON_UNIQUE = "non_unique"


@dataclass(frozen=True)
class Conflict:
    """One finding of a consistency rule.

    Attributes:
        rule_id: ``LV-CHK-001`` to ``LV-CHK-006`` (the checks), or ``LV-ING-001`` to
            ``LV-ING-009`` (the ingest gate; ``run_all_checks`` never emits it).
        severity: ``info``, ``warn`` or ``quarantine``.
        event_id: The canonical edge the finding names; never empty.
        summary: A single-line, template-built description; never empty.
        entity_id: The entity concerned, or ``None`` when no entity is.
    """

    rule_id: str
    severity: Literal["info", "warn", "quarantine"]
    event_id: str
    summary: str
    entity_id: str | None = None

    def __post_init__(self) -> None:
        """Refuse a malformed finding.

        Raises:
            ValueError: ``rule_id`` is not ``LV-CHK-001`` to ``LV-CHK-006`` or ``LV-ING-001`` to
                ``LV-ING-009`` in full, ``severity`` is not one of the three literals, ``event_id``
                or ``summary`` is empty, or ``entity_id`` is the empty string.
        """
        if not isinstance(self.rule_id, str) or _RULE_ID.fullmatch(self.rule_id) is None:
            raise ValueError(
                "rule_id must be LV-CHK-001 to LV-CHK-006 or LV-ING-001 to LV-ING-009,"
                f" got {self.rule_id!r}"
            )
        if self.severity not in _SEVERITIES:
            raise ValueError(f"severity must be one of {', '.join(_SEVERITIES)}")
        if not isinstance(self.event_id, str) or self.event_id == "":
            raise ValueError("event_id must be a non-empty string")
        if not isinstance(self.summary, str) or self.summary == "":
            raise ValueError("summary must be a non-empty string")
        entity_id = self.entity_id
        if entity_id is not None and (not isinstance(entity_id, str) or entity_id == ""):
            raise ValueError("entity_id must be None or a non-empty string")


# --- the loaded index -------------------------------------------------------------------------


@dataclass(frozen=True)
class _Entity:
    id: str
    type: str
    name: str
    aliases: tuple[str, ...]
    status: str
    merged_into: str | None
    tags: tuple[str, ...]


@dataclass(frozen=True)
class _Edge:
    id: str
    kind: str
    summary: str
    calendar: str | None
    start: int | None
    end: int | None
    session: int
    status: str
    supersedes: str | None
    provenance: dict[str, Any]


@dataclass(frozen=True)
class _Obs:
    id: int
    edge_id: str
    observer: str
    known_from: int
    certainty: str
    projection: str
    about: tuple[str, ...]


@dataclass(frozen=True)
class _Index:
    """Every row of the five tables, keyed for the rules.

    ``edges`` and ``entities`` map an id to its row; ``incidences`` maps an edge id to its sorted
    ``(entity id, role)`` pairs and ``observations`` an edge id to its observations in row order.
    """

    entities: dict[str, _Entity]
    edges: dict[str, _Edge]
    incidences: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    observations: dict[str, list[_Obs]] = field(default_factory=dict)


def _text(value: Any) -> Any:
    """Decode bytes (a caller's ``text_factory``) as UTF-8 so results match under any factory."""
    return value.decode("utf-8") if isinstance(value, bytes) else value


def _select(cursor: sqlite3.Cursor, sql: str) -> list[tuple[Any, ...]]:
    """Run one constant SELECT and return plain tuples with text decoded."""
    cursor.execute(sql)
    return [tuple(_text(value) for value in row) for row in cursor.fetchall()]


def _json_list(text: str) -> tuple[str, ...]:
    return tuple(json.loads(text))


def _json_map(text: str | None) -> dict[str, Any]:
    """Decode a provenance column; an absent block or a non-mapping gives an empty dict."""
    if text is None:
        return {}
    value = json.loads(text)
    return value if isinstance(value, dict) else {}


def _load(conn: sqlite3.Connection) -> _Index:
    """Load the five tables on a fresh cursor with no row factory.

    The caller's connection attributes and transaction state are untouched: only plain SELECTs
    run, and the cursor is closed afterwards.

    Raises:
        sqlite3.OperationalError: A table is missing, such as ``observation_about`` in an index
            compiled before v0.2.0.
    """
    cursor = conn.cursor()
    try:
        cursor.row_factory = None
        entity_rows = _select(
            cursor,
            "SELECT id, type, name, aliases_json, status, merged_into, tags_json"
            " FROM entities ORDER BY id",
        )
        edge_rows = _select(
            cursor,
            "SELECT id, kind, summary, world_calendar, world_start, world_end,"
            " session_recorded, status, supersedes, provenance_json FROM hyperedges ORDER BY id",
        )
        incidence_rows = _select(
            cursor,
            "SELECT edge_id, entity_id, role FROM incidences ORDER BY edge_id, entity_id, role",
        )
        observation_rows = _select(
            cursor,
            "SELECT id, edge_id, observer, known_from_session, certainty, projection"
            " FROM observations ORDER BY id",
        )
        about_rows = _select(
            cursor,
            "SELECT observation_id, entity_id FROM observation_about"
            " ORDER BY observation_id, entity_id",
        )
    finally:
        cursor.close()

    entities = {
        row[0]: _Entity(
            row[0], row[1], row[2], _json_list(row[3]), row[4], row[5], _json_list(row[6])
        )
        for row in entity_rows
    }
    edges = {row[0]: _Edge(*row[:9], _json_map(row[9])) for row in edge_rows}
    about: dict[int, list[str]] = {}
    for observation_id, entity_id in about_rows:
        about.setdefault(observation_id, []).append(entity_id)
    incidences: dict[str, list[tuple[str, str]]] = {}
    for edge_id, entity_id, role in incidence_rows:
        incidences.setdefault(edge_id, []).append((entity_id, role))
    observations: dict[str, list[_Obs]] = {}
    for oid, edge_id, observer, known_from, certainty, projection in observation_rows:
        found_about = tuple(about.get(oid, ()))
        observations.setdefault(edge_id, []).append(
            _Obs(oid, edge_id, observer, known_from, certainty, projection, found_about)
        )
    return _Index(entities, edges, incidences, observations)


# --- helpers shared by the rules --------------------------------------------------------------


def _prefix(entity_id: str) -> str:
    """The part of an id before its first colon (the id grammar's prefix, as in schema.py)."""
    return entity_id.split(":", 1)[0]


def _live_edges(edges: dict[str, _Edge]) -> frozenset[str]:
    """The ids of live edges: canonical, and named in no canonical edge's ``supersedes`` (D1)."""
    superseded = {e.supersedes for e in edges.values() if e.status == "canonical" and e.supersedes}
    return frozenset(
        edge_id
        for edge_id, e in edges.items()
        if e.status == "canonical" and edge_id not in superseded
    )


def _resolve(entity_id: str, entities: dict[str, _Entity]) -> tuple[str, str]:
    """Follow ``merged_into`` from an id to the entity it finally names (D7, D7a).

    Returns:
        ``("ok", final id)`` when the id is a non-merged entity or its merge chain ends at one;
        ``("missing", id)`` when the id has no ``entities`` row;
        ``("broken", Z)`` when a chain breaks, where Z is the merged entity whose
        ``merged_into`` is null, the missing id it names, or the id a loop returns to.
    """
    current = entity_id
    seen: set[str] = set()
    while True:
        entity = entities.get(current)
        if entity is None:
            return ("missing", current) if current == entity_id else ("broken", current)
        if entity.status != "merged":
            return ("ok", current)
        if current in seen:
            return ("broken", current)
        seen.add(current)
        if entity.merged_into is None:
            return ("broken", current)
        current = entity.merged_into


def _refs(index: _Index, edge_id: str) -> list[str]:
    """Every distinct entity id an edge references, sorted: incidences and ``about`` entries."""
    ids = {entity_id for entity_id, _role in index.incidences.get(edge_id, ())}
    for observation in index.observations.get(edge_id, ()):
        ids.update(observation.about)
    return sorted(ids)


def _one_line(text: str) -> str:
    """Make a summary single-line: a newline that came from the data becomes a space."""
    return text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")


def _conflict(
    rule_id: str, severity: str, event_id: str, summary: str, entity_id: str | None = None
) -> Conflict:
    return Conflict(rule_id, severity, event_id, _one_line(summary), entity_id)  # type: ignore


# --- the rules --------------------------------------------------------------------------------


def _resolved_roles(index: _Index, edge_id: str) -> dict[str, set[str]]:
    """The roles each incident entity holds on an edge, ids resolved through merges (D7a).

    A broken chain or a missing id is left as it is: LV-CHK-004 reports it.
    """
    roles: dict[str, set[str]] = {}
    for entity_id, role in index.incidences.get(edge_id, ()):
        kind, where = _resolve(entity_id, index.entities)
        roles.setdefault(where if kind == "ok" else entity_id, set()).add(role)
    return roles


def _calendar_label(calendar: str | None) -> str:
    return "-" if calendar is None else calendar


def _chk_001(index: _Index) -> list[Conflict]:
    """LV-CHK-001: a deceased or retired entity appears after its last state change (D2, Q1 = B).

    The reference point of X on a calendar is the latest ``world_start`` over live
    ``state_change`` edges with world time on which X holds a non-exempt role. Only edges with
    world time on the same calendar are compared; the ``info`` case covers an X with no
    reference point anywhere but at least one live, non-exempt appearance.
    """
    live = sorted(_live_edges(index.edges))
    # X -> [(edge id, kind, calendar, start, has a non-exempt role)] over live edges.
    watched: dict[str, list[tuple[str, str, str | None, int | None]]] = {}
    for edge_id in live:
        e = index.edges[edge_id]
        for x, roles in _resolved_roles(index, edge_id).items():
            entity = index.entities.get(x)
            if entity is None or entity.status not in _GONE or roles <= _EXEMPT_ROLES:
                continue
            watched.setdefault(x, []).append((edge_id, e.kind, e.calendar, e.start))

    found: list[Conflict] = []
    for x in sorted(watched):
        status = index.entities[x].status
        reference: dict[str | None, int] = {}
        for _edge_id, kind, calendar, start in watched[x]:
            if kind == "state_change" and start is not None:
                reference[calendar] = max(start, reference.get(calendar, start))
        if not reference:
            appearances = [edge_id for edge_id, kind, *_ in watched[x] if kind not in _EXEMPT_KINDS]
            if appearances:
                summary = (
                    f"{x} is {status} but has no live state_change with world time;"
                    " its appearances are unchecked"
                )
                found.append(_conflict("LV-CHK-001", "info", min(appearances), summary, x))
            continue
        for edge_id, kind, calendar, start in watched[x]:
            if kind in _EXEMPT_KINDS or start is None or calendar not in reference:
                continue
            if start > reference[calendar]:
                summary = (
                    f"{x} is {status} (since world {reference[calendar]} on"
                    f" {_calendar_label(calendar)}) but appears in {edge_id} at world {start}"
                )
                found.append(_conflict("LV-CHK-001", "quarantine", edge_id, summary, x))
    return found


def _cycles(edges: dict[str, _Edge]) -> list[list[str]]:
    """Every ``supersedes`` cycle across all rows, whatever their status, each listed once."""
    done: set[str] = set()
    cycles: list[list[str]] = []
    for start in sorted(edges):
        if start in done:
            continue
        path: list[str] = []
        position: dict[str, int] = {}
        node: str | None = start
        while node is not None and node in edges and node not in done:
            if node in position:
                cycles.append(path[position[node] :])
                break
            position[node] = len(path)
            path.append(node)
            node = edges[node].supersedes
        done.update(path)
    return cycles


def _chk_002(index: _Index) -> list[Conflict]:
    """LV-CHK-002: a missing superseded edge, a ``supersedes`` cycle, or a later-recorded one."""
    edges = index.edges
    found: list[Conflict] = []
    for edge_id, e in edges.items():
        if e.status != "canonical" or e.supersedes is None:
            continue
        target = edges.get(e.supersedes)
        if target is None:
            summary = f"{edge_id} supersedes missing {e.supersedes}"
            found.append(_conflict("LV-CHK-002", "quarantine", edge_id, summary))
        elif e.session < target.session:
            found.append(
                _conflict(
                    "LV-CHK-002",
                    "quarantine",
                    edge_id,
                    f"{edge_id} (session {e.session}) supersedes later-recorded {target.id}"
                    f" (session {target.session})",
                )
            )
    for cycle in _cycles(edges):
        canonical = [i for i in cycle if edges[i].status == "canonical"]
        if not canonical:
            continue
        first = min(canonical)
        turn = cycle.index(first)
        walk = cycle[turn:] + cycle[:turn] + [first]
        found.append(
            _conflict("LV-CHK-002", "quarantine", first, "supersedes cycle: " + " -> ".join(walk))
        )
    return found


def _chk_003(index: _Index) -> list[Conflict]:
    """LV-CHK-003: one unique item owned by two owners over overlapping world time (D3-D6).

    A claim is a live edge with ``world_start``, an ``owner`` incidence and an ``item`` entity,
    over the closed interval ``[start, end]``; an absent end is the instant ``[start, start]``
    (Q2 = A) and ``end < start`` is skipped. Claims group by (item, calendar), and each
    overlapping pair of distinct owners is reported once per (item, newer edge, older edge).
    """
    claims: dict[tuple[str, str | None], list[tuple[tuple[int, str], str, int, int]]] = {}
    for edge_id in sorted(_live_edges(index.edges)):
        e = index.edges[edge_id]
        if e.start is None:
            continue
        end = e.start if e.end is None else e.end
        if end < e.start:
            continue
        roles = _resolved_roles(index, edge_id)
        owners = sorted(x for x, r in roles.items() if "owner" in r)
        for item in sorted(roles):
            row = index.entities.get(item)
            if row is None or row.type != "item":
                continue
            if _NON_UNIQUE in row.tags or row.status in _UNIQUE_EXEMPT_STATUSES:
                continue
            for owner in owners:
                if owner != item:
                    claim = ((e.session, edge_id), owner, e.start, end)
                    claims.setdefault((item, e.calendar), []).append(claim)

    found: list[Conflict] = []
    for (item, _calendar), group in sorted(claims.items(), key=lambda kv: kv[0][0]):
        group.sort()
        seen: set[tuple[str, str]] = set()
        for i, older in enumerate(group):
            for newer in group[i + 1 :]:
                (_, old_owner, old_start, old_end) = older
                (_, new_owner, new_start, new_end) = newer
                if old_owner == new_owner or old_start > new_end or new_start > old_end:
                    continue
                pair = (older[0][1], newer[0][1])
                if pair in seen:
                    continue
                seen.add(pair)
                summary = (
                    f"{item} owned by {old_owner} in {pair[0]} [{old_start},{old_end}]"
                    f" and {new_owner} in {pair[1]} [{new_start},{new_end}]"
                )
                found.append(_conflict("LV-CHK-003", "quarantine", pair[1], summary, item))
    return found


def _chk_004(index: _Index) -> list[Conflict]:
    """LV-CHK-004: dangling and merged references on every canonical edge, superseded or not."""
    found: list[Conflict] = []
    for edge_id, e in index.edges.items():
        if e.status != "canonical":
            continue
        for ref in _refs(index, edge_id):
            if _prefix(ref) == _PROVISIONAL:
                continue  # left to LV-CHK-006
            entity = index.entities.get(ref)
            if entity is None:
                summary = f"{edge_id} references missing entity {ref}"
                found.append(_conflict("LV-CHK-004", "quarantine", edge_id, summary, ref))
            elif entity.status == "merged":
                kind, where = _resolve(ref, index.entities)
                if kind == "ok":
                    found.append(
                        _conflict(
                            "LV-CHK-004",
                            "info",
                            edge_id,
                            f"{edge_id} references merged {ref}; resolves to {where}",
                            ref,
                        )
                    )
                else:
                    summary = f"{edge_id} references merged {ref}; "
                    summary += f"merged_into chain breaks at {where}"
                    found.append(_conflict("LV-CHK-004", "quarantine", edge_id, summary, ref))
    return found


_OBSERVERS_005 = frozenset({"party", "public"})


def _citations(index: _Index, live: frozenset[str]) -> dict[tuple[str, str], list[int]]:
    """Map (observer, entity) to the sorted ``known_from_session`` values that cite it.

    Only observations on live edges count (D1): a superseded or non-canonical edge cites nothing.
    "Cites" means the entity is in the observation's ``about`` (v0.2.0 Q2 = A).
    """
    cited: dict[tuple[str, str], list[int]] = {}
    for edge_id in sorted(live):
        for o in index.observations.get(edge_id, ()):
            for entity_id in o.about:
                cited.setdefault((o.observer, entity_id), []).append(o.known_from)
    for sessions in cited.values():
        sessions.sort()
    return cited


def _chk_005(index: _Index) -> list[Conflict]:
    """LV-CHK-005: a party or public observation leaks a withheld name or cites out of turn.

    Only the observers exactly ``party`` and ``public`` are checked, on live edges (D8, D9, R59,
    R61). D8: an entity incident on the edge, or in the ``about`` of its ``dm`` observations, that
    the observer has not cited at ``known_from_session <= k`` is withheld, and a projection that
    contains its name or one of its aliases (casefolded, whole term, no ``\\b``) warns. D9: an
    ``about`` entity with no strictly earlier citation by the observer, and no ``introduced`` role
    on the edge, warns.
    """
    live = _live_edges(index.edges)
    cited = _citations(index, live)
    found: list[Conflict] = []
    for edge_id in sorted(live):
        observations = index.observations.get(edge_id, ())
        incident = {entity_id for entity_id, _role in index.incidences.get(edge_id, ())}
        introduced = {
            entity_id
            for entity_id, role in index.incidences.get(edge_id, ())
            if role == "introduced"
        }
        candidates = set(incident)
        for o in observations:
            if o.observer == "dm":
                candidates.update(o.about)
        for o in observations:
            if o.observer not in _OBSERVERS_005:
                continue
            haystack = o.projection.casefold()
            for entity_id in sorted(candidates):
                entity = index.entities.get(entity_id)
                sessions = cited.get((o.observer, entity_id), ())
                if entity is None or any(k <= o.known_from for k in sessions):
                    continue
                for term in (entity.name, *entity.aliases):
                    if term == "":
                        continue
                    pattern = r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)"
                    if re.search(pattern, haystack):
                        summary = (
                            f"{o.observer} observation at session {o.known_from} on {edge_id}"
                            f" names withheld {entity_id} as '{term}'"
                        )
                        found.append(_conflict("LV-CHK-005", "warn", edge_id, summary, entity_id))
                        break
            for entity_id in sorted(set(o.about)):
                earlier = any(k < o.known_from for k in cited.get((o.observer, entity_id), ()))
                if not earlier and entity_id not in introduced:
                    summary = (
                        f"{o.observer} observation at session {o.known_from} on {edge_id}"
                        f" cites {entity_id} before any earlier {o.observer} observation"
                    )
                    found.append(_conflict("LV-CHK-005", "warn", edge_id, summary, entity_id))
    return found


def _chk_006(index: _Index) -> list[Conflict]:
    """LV-CHK-006: low confidence or a provisional id on a live edge."""
    live = _live_edges(index.edges)
    found: list[Conflict] = []
    for edge_id in sorted(live):
        confidence = index.edges[edge_id].provenance.get("confidence")
        numeric = isinstance(confidence, (int, float)) and not isinstance(confidence, bool)
        if numeric and confidence < _CONFIDENCE_FLOOR:
            found.append(
                _conflict(
                    "LV-CHK-006",
                    "quarantine",
                    edge_id,
                    f"{edge_id} confidence {confidence!r} is below 0.85",
                )
            )
        for ref in _refs(index, edge_id):
            if _prefix(ref) == _PROVISIONAL:
                found.append(
                    _conflict(
                        "LV-CHK-006",
                        "quarantine",
                        edge_id,
                        f"{edge_id} references provisional entity {ref}",
                        ref,
                    )
                )
    return found


def run_all_checks(conn: sqlite3.Connection) -> list[Conflict]:
    """Run the six consistency rules over a compiled index.

    Read-only: only SELECTs run, on a fresh cursor, so the connection's ``total_changes``,
    ``row_factory``, ``text_factory`` and ``in_transaction`` are unchanged.

    Args:
        conn: An open connection to a compiled index.

    Returns:
        The conflicts sorted by ``(rule_id, event_id, entity_id or "", summary)``, exact
        duplicates removed. The same index always gives the same list.

    Raises:
        sqlite3.OperationalError: The index lacks a table (one compiled before v0.2.0).
    """
    index = _load(conn)
    found: list[Conflict] = []
    for rule in (_chk_001, _chk_002, _chk_003, _chk_004, _chk_005, _chk_006):
        found.extend(rule(index))
    found.sort(key=lambda c: (c.rule_id, c.event_id, c.entity_id or "", c.summary))
    return list(dict.fromkeys(found))


# --- the quarantine queue ---------------------------------------------------------------------

_FENCE_OPEN = "```yaml lorevault-queue"
_FENCE_CLOSE = "```"
_QUEUE_KEYS = (
    "id",
    "rule_id",
    "severity",
    "event_id",
    "entity_id",
    "summary",
    "detected_at",
    "status",
)
_NO_FOLD = 2**31  # a width PyYAML's emitter never reaches, so a scalar stays on one line
_QUEUE_HEADER = (
    "# LoreVault quarantine queue\n"
    "\n"
    "Entries are appended by `lorevault.checks.append_quarantine_queue`. Each entry is one fenced"
    " block\n"
    "whose info string is `yaml lorevault-queue`; other text, other code blocks included, is"
    " ignored by\n"
    "tools and kept as written. This file is DM-only: never place it in a party-exported"
    " directory.\n"
)


def _entry_id(conflict: Conflict) -> str:
    """The queue id of a conflict (D14): 16 hex characters of the SHA-256 of its identity.

    The fields are ``rule_id``, ``severity``, ``event_id``, ``entity_id`` and ``summary`` joined by
    ``\\x1f``; an absent ``entity_id`` is the empty string, which ``Conflict`` never allows.
    """
    parts = (
        conflict.rule_id,
        conflict.severity,
        conflict.event_id,
        conflict.entity_id or "",
        conflict.summary,
    )
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def _utcnow() -> datetime:
    """The clock for ``detected_at``: the current UTC time. Tests monkeypatch this (R66)."""
    return datetime.now(timezone.utc)


def _quote(text: str) -> str:
    """One YAML double-quoted scalar on one line, from PyYAML's emitter (R55).

    ``yaml.safe_load`` reads it back as exactly ``text``, whatever ``text`` holds: a quote, a
    backslash, a newline, three backticks or a leading ``*`` are all escaped inside the quotes.
    """
    emitted = yaml.dump(
        text,
        Dumper=yaml.SafeDumper,
        default_style='"',
        allow_unicode=True,
        width=_NO_FOLD,
    )
    emitted = emitted[:-1] if emitted.endswith("\n") else emitted
    if "\n" in emitted or not (len(emitted) >= 2 and emitted[0] == emitted[-1] == '"'):
        raise ValueError("could not emit a one-line double-quoted scalar")
    return emitted


def _read_queue(data: bytes) -> set[str]:
    """The ids of every ``yaml lorevault-queue`` block in a queue file's bytes (R56).

    A line opens an entry when, after ``rstrip("\\r\\n \\t")``, it is exactly the fence
    ```` ```yaml lorevault-queue ````; the entry closes at the next line that strips to
    ```` ``` ````. Every other line, other blocks and a bare ```` ```yaml ```` included, is text.

    Raises:
        ValueError: A queue block is not closed, does not parse, is not a mapping or has no ``str``
            ``id``. The message names the line number of the block's opening fence.
    """
    ids: set[str] = set()
    lines = data.decode("utf-8", errors="replace").split("\n")
    number = 0
    while number < len(lines):
        if lines[number].rstrip("\r\n \t") != _FENCE_OPEN:
            number += 1
            continue
        opened = number + 1  # 1-based line of the fence
        body: list[str] = []
        number += 1
        while number < len(lines) and lines[number].rstrip("\r\n \t") != _FENCE_CLOSE:
            body.append(lines[number])
            number += 1
        if number >= len(lines):
            raise ValueError(f"queue block at line {opened} is not closed")
        number += 1  # past the closing fence
        try:
            entry = yaml.safe_load("\n".join(body))
        except yaml.YAMLError as error:
            raise ValueError(f"queue block at line {opened} does not parse: {error}") from None
        if not isinstance(entry, dict):
            raise ValueError(f"queue block at line {opened} is not a mapping")
        if not isinstance(entry.get("id"), str):
            raise ValueError(f"queue block at line {opened} has no string id")
        ids.add(entry["id"])
    return ids


def _entry_text(conflict: Conflict, entry_id: str, detected_at: str) -> str:
    """One queue entry: the fenced block with the eight keys in order, LF line ends (R55)."""
    values = (
        _quote(entry_id),
        _quote(conflict.rule_id),
        _quote(conflict.severity),
        _quote(conflict.event_id),
        "null" if conflict.entity_id is None else _quote(conflict.entity_id),
        _quote(conflict.summary),
        _quote(detected_at),
        _quote("open"),
    )
    body = "".join(f"{key}: {value}\n" for key, value in zip(_QUEUE_KEYS, values))
    return f"{_FENCE_OPEN}\n{body}{_FENCE_CLOSE}\n"


def _fsync_directory(directory: str) -> None:
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _replace_durably(target: str, data: bytes, mode: int | None) -> None:
    """Write ``data`` to ``target`` through a same-directory temp file (R54).

    The temp file is ``fsync``ed and given ``mode`` (a new file keeps ``0600``), swapped in with
    ``os.replace``, and the directory is ``fsync``ed.
    """
    directory = os.path.dirname(target)
    tmp = os.path.join(directory, f".{os.path.basename(target)}.tmp-{secrets.token_hex(8)}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise
    _fsync_directory(directory)


def append_quarantine_queue(queue_path: str | os.PathLike[str], conflicts: list[Conflict]) -> None:
    """Append quarantine conflicts to the DM's queue file as quoted ``lorevault-queue`` blocks.

    Only ``severity == "quarantine"`` is written (D13). An entry whose ``id`` (D14) is already in
    the file, whatever its ``status``, is skipped, so a second call changes nothing. The existing
    bytes are copied verbatim and new text is appended with LF; the header is written only when
    the file is created. The write is atomic and durable, under an exclusive ``flock`` on the
    sidecar ``<target>.lock`` (R53, R54).

    Args:
        queue_path: The queue file; a symlink is resolved and written through.
        conflicts: A list of ``Conflict``; new entries go in D12 order.

    Raises:
        TypeError: ``conflicts`` is not a ``list`` of ``Conflict``.
        IsADirectoryError: The resolved path is a directory.
        ValueError: An existing queue block does not parse. Nothing is written.
    """
    if not isinstance(conflicts, list) or not all(isinstance(c, Conflict) for c in conflicts):
        raise TypeError("conflicts must be a list of Conflict")
    target = os.path.realpath(os.fspath(Path(queue_path)))
    if os.path.isdir(target):
        raise IsADirectoryError(f"queue path is a directory: {target}")
    wanted = sorted(
        (c for c in conflicts if c.severity == "quarantine"),
        key=lambda c: (c.rule_id, c.event_id, c.entity_id or "", c.summary),
    )
    if not wanted:
        return

    os.makedirs(os.path.dirname(target), exist_ok=True)
    lock_fd = os.open(target + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        try:
            with open(target, "rb") as handle:
                existing: bytes | None = handle.read()
        except FileNotFoundError:
            existing = None
        known = _read_queue(existing or b"")
        detected_at = _utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        fresh: list[str] = []
        for conflict in wanted:
            entry_id = _entry_id(conflict)
            if entry_id in known:
                continue
            known.add(entry_id)
            fresh.append(_entry_text(conflict, entry_id, detected_at))
        if not fresh:
            return
        if existing is None:
            data = (_QUEUE_HEADER + "\n" + "\n".join(fresh)).encode("utf-8")
            mode = None
        else:
            # Keep one blank line between blocks; the existing bytes stay as they are.
            gap = b""
            if existing and not existing.endswith(b"\n"):
                gap = b"\n\n"
            elif existing and not existing.endswith((b"\n\n", b"\n\r\n")):
                gap = b"\n"
            data = existing + gap + "\n".join(fresh).encode("utf-8")
            mode = os.stat(target).st_mode & 0o7777
        _replace_durably(target, data, mode)
    finally:
        os.close(lock_fd)  # closing drops the flock; the lock file stays

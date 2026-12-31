"""Ingest: alias resolution and the gate that writes candidate events into a vault (v0.4.0).

Two halves live here. ``resolve_entity`` turns a mention into an entity id or holds it.
``load_candidates`` and ``ingest_session`` decide each candidate event and write it.

``resolve_entity`` is the handoff's resolver under the lead's ruling Q2 = B: only an exact id, name
or alias links a mention to an entity. Anything else (an ambiguous match, a near match, no match, a
broken merge chain) is held as a deterministic ``provisional:`` id, with ranked suggestions for the
DM. A fuzzy ratio never links. The function reads the compiled index with plain ``SELECT``
statements on a fresh cursor and leaves the caller's connection as it was.

``ingest_session`` is the only writer. It validates the whole batch first, decides every candidate
in a private staging copy, and only then writes new event files (``O_EXCL``, never an overwrite)
and appends the quarantine queue through ``checks.append_quarantine_queue``. A failure in the write
phase unlinks the files this call created. It never runs ``git``, never edits an entity file and
never reads or writes the vault's own ``lorevault.db``.

This module imports only the set allowed by mission v040 section 5.1: the standard library listed
there, ``yaml`` and ``lorevault.compiler``, ``lorevault.schema`` and ``lorevault.checks``. It reads
the checks module's private loader helpers, merge-chain walker and exemption sets directly, so each
has one source.
"""

import difflib
import fcntl
import hashlib
import os
import shutil
import sqlite3
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Literal

import yaml

from lorevault import checks, compiler, schema

_PROVISIONAL_PREFIX = "provisional:"
_NEAR_MATCH = 0.90  # at or above: a near match, never linked (Q2 = B)
_SUGGESTION_FLOOR = 0.50  # at or above: offered as a suggestion
_MAX_SUGGESTIONS = 3
_SLUG_LIMIT = 40

# Q1 = A, RT-10 (R72): a ``state_change`` candidate is a retirement and is always held under
# LV-ING-001. If TJ answers "B", set this to False and replan; nothing else reads the rule.
_STATE_CHANGE_HELD = True
_RETIRING_KINDS = frozenset(
    {"retraction", "amendment"} | ({"state_change"} if _STATE_CHANGE_HELD else set())
)
_NO_FOLD = 2**31  # a width PyYAML's emitter never reaches, so a scalar stays on one line
_LOCK_NAME = "ingest.lock"


@dataclass(frozen=True)
class Resolution:
    """How one mention resolved.

    Attributes:
        mention: The mention as given.
        entity_id: A real entity id, or a ``provisional:`` id when the mention is held.
        method: ``id``, ``name`` or ``alias`` for an exact link; ``provisional`` otherwise.
        reason: ``None`` for an exact link; else ``ambiguous``, ``near_match``, ``no_match`` or
            ``broken_merge``.
        candidates: For ``ambiguous`` the matched ids, sorted; for ``near_match`` and
            ``no_match`` the suggestions (ratio descending, then id); for ``broken_merge`` the
            merged id; otherwise empty.
        ratio: The best fuzzy ratio (step 3 only), else ``None``.
    """

    mention: str
    entity_id: str
    method: Literal["id", "name", "alias", "provisional"]
    reason: Literal["ambiguous", "near_match", "no_match", "broken_merge"] | None = None
    candidates: tuple[str, ...] = ()
    ratio: float | None = None


def _norm(text: str) -> str:
    """Normalise for comparison: NFKC, casefold, whitespace runs collapsed and trimmed (D11)."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _provisional_id(mention: str) -> str:
    """The deterministic held id for a mention (D13).

    A mention already prefixed ``provisional:`` is returned as written. Otherwise the id is
    ``provisional:<slug>_<h>``: ``h`` the first 8 hex characters of the SHA-256 of the normalised
    mention, ``slug`` its ASCII fold with every run outside ``[a-z0-9]`` turned into one ``_``,
    stripped of ``_`` and cut to 40 characters. An empty slug gives ``provisional:<h>``.
    """
    if mention.startswith(_PROVISIONAL_PREFIX):
        return mention
    normal = _norm(mention)
    digest = hashlib.sha256(normal.encode("utf-8")).hexdigest()[:8]
    folded = unicodedata.normalize("NFKD", normal).encode("ascii", "ignore").decode("ascii")
    pieces: list[str] = []
    for char in folded:
        pieces.append(char if "a" <= char <= "z" or "0" <= char <= "9" else "_")
    runs = [run for run in "".join(pieces).split("_") if run]
    slug = "_".join(runs)[:_SLUG_LIMIT]
    return f"{_PROVISIONAL_PREFIX}{slug}_{digest}" if slug else f"{_PROVISIONAL_PREFIX}{digest}"


def _load_entities(conn: sqlite3.Connection) -> dict[str, checks._Entity]:
    """Read the ``entities`` rows on a fresh cursor, keyed by id (ADR-0008)."""
    cursor = conn.cursor()
    try:
        cursor.row_factory = None
        rows = checks._select(
            cursor,
            "SELECT id, type, name, aliases_json, status, merged_into, tags_json"
            " FROM entities ORDER BY id",
        )
    finally:
        cursor.close()
    return {
        row[0]: checks._Entity(
            row[0], row[1], row[2], checks._json_list(row[3]), row[4], row[5], ()
        )
        for row in rows
    }


def _held(mention: str, reason: str, candidates: tuple[str, ...], ratio: float | None = None):
    """A provisional resolution for a mention that no exact step linked."""
    return Resolution(mention, _provisional_id(mention), "provisional", reason, candidates, ratio)


def _linked(
    mention: str, matched: str, method: str, entities: dict[str, checks._Entity]
) -> Resolution:
    """Link a mention to one entity, following a ``merged`` entity to the end of its chain (D12)."""
    state, final = checks._resolve(matched, entities)
    if state == "ok":
        return Resolution(mention, final, method)
    return _held(mention, "broken_merge", (matched,))


def resolve_entity(conn: sqlite3.Connection, mention: str) -> Resolution:
    """Resolve a mention against the compiled index, exact matches only (§5.2, Q2 = B).

    Steps stop at the first that matches anything: 0, the mention is an entity id; 1, its
    normalised form equals that of an entity's id or name; 2, it equals that of an alias; 3, no
    link: the mention is held with the entities whose best name or alias ratio is ``>= 0.90`` (a
    near match) or, failing that, up to three suggestions at ``>= 0.50``. More than one entity at
    step 1 or 2 is ambiguous and does not fall through. The ratio never uses the id.

    Args:
        conn: A connection to a compiled index. Only ``SELECT`` statements run, on a fresh cursor.
        mention: The text to resolve.

    Returns:
        The ``Resolution``. A mention already prefixed ``provisional:`` returns itself.

    Raises:
        TypeError: ``mention`` is not a ``str``.
        ValueError: ``mention`` is empty or only whitespace.
    """
    if not isinstance(mention, str):
        raise TypeError(f"mention must be a str, not {type(mention).__name__}")
    if not mention.strip():
        raise ValueError("mention must not be empty or only whitespace")
    if mention.startswith(_PROVISIONAL_PREFIX):
        return Resolution(mention, mention, "provisional", "no_match")

    entities = _load_entities(conn)
    if mention in entities:  # step 0
        return _linked(mention, mention, "id", entities)

    wanted = _norm(mention)
    by_id = {e.id for e in entities.values() if _norm(e.id) == wanted}
    by_name = {e.id for e in entities.values() if _norm(e.name) == wanted}
    step_one = by_id | by_name  # step 1
    if len(step_one) > 1:
        return _held(mention, "ambiguous", tuple(sorted(step_one)))
    if step_one:
        (only,) = step_one
        return _linked(mention, only, "id" if only in by_id else "name", entities)

    step_two = {e.id for e in entities.values() if wanted in {_norm(a) for a in e.aliases}}
    if len(step_two) > 1:  # step 2
        return _held(mention, "ambiguous", tuple(sorted(step_two)))
    if step_two:
        (only,) = step_two
        return _linked(mention, only, "alias", entities)

    ratios: list[tuple[float, str]] = []  # step 3: never links
    for entity in entities.values():
        best = max(
            difflib.SequenceMatcher(None, wanted, _norm(term), autojunk=False).ratio()
            for term in (entity.name, *entity.aliases)
        )
        ratios.append((best, entity.id))
    ratios.sort(key=lambda pair: (-pair[0], pair[1]))
    best_ratio = ratios[0][0] if ratios else None
    near = tuple(eid for ratio, eid in ratios if ratio >= _NEAR_MATCH)
    if near:
        return _held(mention, "near_match", near, best_ratio)
    suggestions = tuple(eid for ratio, eid in ratios if ratio >= _SUGGESTION_FLOOR)
    return _held(mention, "no_match", suggestions[:_MAX_SUGGESTIONS], best_ratio)


# --- the gate (slice 02) ----------------------------------------------------------------------


@dataclass(frozen=True)
class IngestResult:
    """What one ``ingest_session`` call decided and wrote.

    Attributes:
        session_num: The session the candidates were ingested into.
        canonical: Event ids written ``canonical``, in batch order.
        quarantined: Event ids written ``quarantined``, in batch order.
        queued: The conflicts passed to ``append_quarantine_queue``, in queue order.
        advisories: ``warn`` and ``info`` delta conflicts of canonical candidates, and every
            ``LV-ING-004``; returned, never queued.
        resolutions: One per distinct mention, first-seen order.
        written: The event files created, in batch order.
    """

    session_num: int
    canonical: tuple[str, ...]
    quarantined: tuple[str, ...]
    queued: tuple[checks.Conflict, ...]
    advisories: tuple[checks.Conflict, ...]
    resolutions: tuple[Resolution, ...]
    written: tuple[Path, ...]


@dataclass(frozen=True)
class _Prepared:
    """A validated candidate: its record, its parsed form, its file name and both texts."""

    record: dict[str, Any]
    event: schema.EventRecord
    name: str
    texts: dict[str, str]  # status -> the emitted YAML


def load_candidates(path: str | os.PathLike[str]) -> list[dict[str, Any]]:
    """Read a candidate file: UTF-8 YAML whose top level is a list of mappings (D3).

    The file is read through ``schema.StrictLoader`` (ADR-0009), so a repeated key is an error.
    Validation of each candidate is ``ingest_session``'s.

    Args:
        path: The candidate file.

    Returns:
        The candidates as plain dicts, in file order.

    Raises:
        ValueError: The file is not UTF-8, is not one YAML document, or its top level is not a
            list of mappings.
        OSError: The file cannot be read.
    """
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        raise ValueError(f"candidate file is not valid UTF-8 (byte {err.start})") from None
    loader = None
    try:
        loader = schema.StrictLoader(text)
        data = loader.get_single_data()
    except yaml.YAMLError as err:
        raise ValueError(
            f"candidate file is not one valid YAML document ({type(err).__name__})"
        ) from None
    except (RecursionError, OverflowError) as err:
        raise ValueError(f"candidate file is unreadable YAML ({type(err).__name__})") from None
    finally:
        if loader is not None:
            loader.dispose()
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise ValueError("candidate file must be a list of mappings")
    return data


def _clone(value: Any) -> Any:
    """A copy of nested dicts and lists, so the caller's candidates are never edited."""
    if isinstance(value, dict):
        return {key: _clone(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_clone(item) for item in value]
    return value


def _event_filename(event_id: str) -> str:
    """The event file name for an id (D9): ``rest`` with ``:`` as ``-``, ``_``-guarded."""
    name = event_id.split(":", 1)[1].replace(":", "-")
    if name.startswith((".", "-")):
        name = "_" + name
    return name + ".yaml"


def _mention_slots(record: dict[str, Any]) -> Iterator[tuple[Any, Any]]:
    """Yield ``(holder, key)`` for each mention: an incidence's entity and every ``about`` entry."""
    incidences = record.get("incidences")
    if isinstance(incidences, list):
        for item in incidences:
            if isinstance(item, dict) and isinstance(item.get("entity"), str):
                yield item, "entity"
    observations = record.get("observations")
    if isinstance(observations, list):
        for item in observations:
            about = item.get("about") if isinstance(item, dict) else None
            if isinstance(about, list):
                for index, entry in enumerate(about):
                    if isinstance(entry, str):
                        yield about, index


def _pick(mapping: Any, fields: tuple[str, ...]) -> Any:
    """The keys of ``mapping`` in the schema's order; anything else is returned as it is."""
    if not isinstance(mapping, dict):
        return mapping
    return {key: mapping[key] for key in fields if key in mapping}


def _ordered(record: dict[str, Any], status: str) -> dict[str, Any]:
    """The record with ``status`` set and every key in ``docs/schema.md`` order (D10)."""
    nested = {
        "world_time": schema.WORLD_TIME_FIELDS,
        "provenance": schema.EVENT_PROVENANCE_FIELDS,
    }
    out: dict[str, Any] = {}
    for key in schema.EVENT_FIELDS:
        if key == "status":
            out[key] = status
        elif key not in record:
            continue
        elif key in nested:
            out[key] = _pick(record[key], nested[key])
        elif key == "incidences":
            out[key] = [_pick(item, schema.INCIDENCE_FIELDS) for item in record[key]]
        elif key == "observations":
            out[key] = [_pick(item, schema.OBSERVATION_FIELDS) for item in record[key]]
        else:
            out[key] = record[key]
    return out


def _emit(record: dict[str, Any], status: str, name: str) -> str:
    """Emit one event file's text and prove it reads back as the same record (D10).

    Raises:
        ValueError: The emitted text does not read back equal to the intended record.
    """
    ordered = _ordered(record, status)
    text = yaml.safe_dump(
        ordered,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=_NO_FOLD,
    )
    back = schema.load_record(text, name)
    if back != ordered or schema.parse_event(back, name) != schema.parse_event(ordered, name):
        raise ValueError(f"{name}: the emitted YAML does not read back as the same record")
    return text


def _validate(
    session_num: int,
    candidates: list[dict[str, Any]],
    conn: sqlite3.Connection,
    index: checks._Index,
    existing_names: set[str],
) -> tuple[list[_Prepared], dict[str, Resolution]]:
    """Run every check that can reject the batch, before any write (D2, D6, D9).

    Raises:
        TypeError: A candidate's field has the wrong type where ingest reads it directly.
        ValueError: A D2/D6/D9 rule fails. ``SchemaError`` (a ``ValueError``) when
            ``parse_event`` rejects a resolved record.
    """
    resolutions: dict[str, Resolution] = {}
    seen_ids: set[str] = set()
    seen_names: set[str] = set(existing_names)
    prepared: list[_Prepared] = []
    for position, candidate in enumerate(candidates):
        where = f"candidate {position}"
        if "status" in candidate:
            raise ValueError(f"{where}: status must be absent; ingest decides it")
        provenance = candidate.get("provenance")
        if not isinstance(provenance, dict) or "confidence" not in provenance:
            raise ValueError(f"{where}: provenance.confidence is required")
        recorded = candidate.get("session_recorded", session_num)
        if type(recorded) is not int or recorded != session_num:
            raise ValueError(f"{where}: session_recorded must be absent or equal {session_num}")
        event_id = candidate.get("id")
        if not isinstance(event_id, str) or schema.ID_PATTERN.fullmatch(event_id) is None:
            raise ValueError(f"{where}: id is missing or not a valid id")
        if checks._prefix(event_id) == checks._PROVISIONAL:
            raise ValueError(f"{where}: an event id must not start with 'provisional'")
        if event_id in index.edges or event_id in seen_ids:
            raise ValueError(f"{where}: event id {event_id} already exists in the vault or batch")
        seen_ids.add(event_id)
        name = _event_filename(event_id)
        if name.casefold() in seen_names:
            raise ValueError(f"{where}: file name {name} collides with another event file")
        seen_names.add(name.casefold())

        record = _clone(candidate)
        record["session_recorded"] = session_num
        for holder, key in _mention_slots(record):
            mention = holder[key]
            if mention not in resolutions:
                resolutions[mention] = resolve_entity(conn, mention)
            holder[key] = resolutions[mention].entity_id
        event = schema.parse_event({**record, "status": "canonical"}, f"events/{name}")
        texts = {status: _emit(record, status, name) for status in ("canonical", "quarantined")}
        prepared.append(_Prepared(record, event, name, texts))
    return prepared, resolutions


def _reference_points(index: checks._Index) -> dict[str, dict[str | None, int]]:
    """Per gone entity and calendar, the latest world time of a live ``state_change`` it is in.

    A private mirror of LV-CHK-001's reference point (ADR-0011): the max ``world_start`` over live
    ``state_change`` edges with world time on which the entity holds a non-exempt role.
    """
    points: dict[str, dict[str | None, int]] = {}
    for edge_id in sorted(checks._live_edges(index.edges)):
        edge = index.edges[edge_id]
        if edge.kind != "state_change" or edge.start is None:
            continue
        for entity_id, roles in checks._resolved_roles(index, edge_id).items():
            entity = index.entities.get(entity_id)
            if entity is None or entity.status not in checks._GONE:
                continue
            if roles <= checks._EXEMPT_ROLES:
                continue
            calendars = points.setdefault(entity_id, {})
            calendars[edge.calendar] = max(edge.start, calendars.get(edge.calendar, edge.start))
    return points


def _sort_key(conflict: checks.Conflict) -> tuple[str, str, str, str]:
    return (conflict.rule_id, conflict.event_id, conflict.entity_id or "", conflict.summary)


def _gate(
    event: schema.EventRecord, before: checks._Index, delta: list[checks.Conflict]
) -> tuple[bool, list[checks.Conflict], list[checks.Conflict]]:
    """Decide one candidate (D4): conditions 1-5, its queued conflicts and its advisories.

    Args:
        event: The candidate, parsed, with its mentions already resolved.
        before: The index of the staging vault before the candidate (the reference points).
        delta: The conflicts the candidate adds, ``after`` minus ``before``.

    Returns:
        ``(canonical, queued, advisories)``. ``queued`` is empty for a canonical candidate.
    """
    cid = event.id
    confidence = event.provenance.confidence if event.provenance else None
    if confidence is None:  # _validate requires it
        raise ValueError(f"{cid}: provenance.confidence is required")
    refs = {inc.entity for inc in event.incidences}
    for observation in event.observations:
        refs.update(observation.about)
    provisional = sorted(r for r in refs if checks._prefix(r) == checks._PROVISIONAL)
    blocking = [c for c in delta if c.severity == "quarantine"]

    held_ing: list[checks.Conflict] = []
    advisories: list[checks.Conflict] = []
    retires = event.kind in _RETIRING_KINDS or event.supersedes is not None
    if retires:
        detail = event.kind + (f", supersedes {event.supersedes}" if event.supersedes else "")
        held_ing.append(
            checks.Conflict(
                "LV-ING-001",
                "quarantine",
                cid,
                f"{cid} retires canon or changes state ({detail}); held for DM review",
            )
        )

    points = _reference_points(before)
    for entity_id in sorted({inc.entity for inc in event.incidences}):
        entity = before.entities.get(entity_id)
        if entity is None or entity.status not in checks._GONE:
            continue
        roles = {inc.role for inc in event.incidences if inc.entity == entity_id}
        subject = f"{cid} cites {entity_id} ({entity.status})"
        if event.kind in checks._EXEMPT_KINDS or roles <= checks._EXEMPT_ROLES:
            as_what = event.kind if event.kind in checks._EXEMPT_KINDS else ", ".join(sorted(roles))
            advisories.append(
                checks.Conflict(
                    "LV-ING-004",
                    "info",
                    cid,
                    f"{subject} as {as_what}; not checked against its death",
                    entity_id,
                )
            )
        else:
            world = event.world_time
            if world is None or world.calendar not in points.get(entity_id, {}):
                held_ing.append(
                    checks.Conflict(
                        "LV-ING-002",
                        "quarantine",
                        cid,
                        f"{subject} without a world time it can be checked against",
                        entity_id,
                    )
                )

    canonical = (
        confidence >= checks._CONFIDENCE_FLOOR
        and not provisional
        and not blocking
        and not held_ing
    )
    if canonical:
        advisories.extend(c for c in delta if c.severity != "quarantine")
        return True, [], advisories

    queued = blocking + held_ing
    if not any(c.event_id == cid for c in queued):  # RT-09, R79: name every held candidate
        reasons: list[str] = []
        if confidence < checks._CONFIDENCE_FLOOR:
            reasons.append(f"confidence {confidence!r} below 0.85")
        reasons.extend(f"provisional mention {p}" for p in provisional)
        edge_ids = sorted({c.event_id for c in blocking})
        if edge_ids:
            reasons.append("conflict on " + ", ".join(edge_ids))
        queued.append(
            checks.Conflict("LV-ING-003", "quarantine", cid, f"{cid} held: {'; '.join(reasons)}")
        )
    return False, queued, advisories


def _decide(
    vault: Path, prepared: list[_Prepared]
) -> tuple[list[bool], list[checks.Conflict], list[checks.Conflict]]:
    """Decide every candidate in a private staging copy (D4, D5); the vault is not touched."""
    outcome: list[bool] = []
    queued: list[checks.Conflict] = []
    advisories: list[checks.Conflict] = []
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        stage = tmp / "stage"
        for sub in ("entities", "events"):
            if (vault / sub).is_dir():
                shutil.copytree(vault / sub, stage / sub)
            else:
                (stage / sub).mkdir(parents=True)
        for number, item in enumerate(prepared):
            conn = compiler.compile_vault(stage, tmp / f"before-{number}.db")
            try:
                before = checks._load(conn)
                before_set = set(checks.run_all_checks(conn))
            finally:
                conn.close()
            target = stage / "events" / item.name
            target.write_text(item.texts["canonical"], encoding="utf-8")
            conn = compiler.compile_vault(stage, tmp / f"after-{number}.db")
            try:
                after_set = set(checks.run_all_checks(conn))
            finally:
                conn.close()
            delta = sorted(after_set - before_set, key=_sort_key)
            canonical, held, notes = _gate(item.event, before, delta)
            if not canonical:
                target.write_text(item.texts["quarantined"], encoding="utf-8")
            outcome.append(canonical)
            queued.extend(held)
            advisories.extend(notes)
    return outcome, queued, advisories


def _write_event(path: Path, text: str) -> None:
    """Create one event file with ``O_EXCL`` (never an overwrite); remove it if the write fails."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(text.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        raise


def ingest_session(
    vault_dir: str | os.PathLike[str], session_num: int, candidates: list[dict[str, Any]]
) -> IngestResult:
    """Ingest one table session's candidate events into a vault (§5.3, D1-D10, D21).

    Every candidate is validated first, then decided in list order against a private staging copy
    by the delta gate (R52) plus the Q1 = A retirement rule and the RT-02 citation rule. Only when
    all are decided does it write: one new ``events/<name>.yaml`` per candidate with
    ``status: canonical`` or ``quarantined``, then one ``append_quarantine_queue`` call. A failure
    in the write phase removes the files this call created. It holds an exclusive lock on
    ``quarantine/ingest.lock`` throughout. It never runs ``git`` and never edits an entity.

    Args:
        vault_dir: The vault root; it must exist.
        session_num: The session being ingested; an ``int``, not a ``bool``, at least 0.
        candidates: A list of candidate mappings (D2). Not edited.

    Returns:
        The ``IngestResult``. An empty list writes nothing (the lock aside).

    Raises:
        TypeError: ``vault_dir``, ``session_num`` or ``candidates`` has the wrong type.
        FileNotFoundError, NotADirectoryError: ``vault_dir`` is not a directory.
        ValueError: The batch breaks a D2, D6 or D9 rule; ``SchemaError`` for a record that fails
            ``parse_event`` after resolution or a vault that does not compile.
    """
    if not isinstance(vault_dir, (str, os.PathLike)):
        raise TypeError("vault_dir must be a path")
    if isinstance(session_num, bool) or not isinstance(session_num, int) or session_num < 0:
        raise TypeError("session_num must be an int, not a bool, and at least 0")
    if not isinstance(candidates, list) or not all(isinstance(c, dict) for c in candidates):
        raise TypeError("candidates must be a list of dicts")
    vault = Path(vault_dir)
    if not vault.exists():
        raise FileNotFoundError("vault directory does not exist")
    if not vault.is_dir():
        raise NotADirectoryError("vault path is not a directory")

    quarantine_dir = vault / "quarantine"
    quarantine_dir.mkdir(exist_ok=True)
    lock_fd = os.open(quarantine_dir / _LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        return _ingest_locked(vault, session_num, candidates)
    finally:
        os.close(lock_fd)  # closing drops the flock; the lock file stays


def _ingest_locked(
    vault: Path, session_num: int, candidates: list[dict[str, Any]]
) -> IngestResult:
    """The body of ``ingest_session``, run while the lock is held."""
    if not candidates:
        return IngestResult(session_num, (), (), (), (), (), ())
    events_dir = vault / "events"
    existing = (
        {name.casefold() for name in os.listdir(events_dir)} if events_dir.is_dir() else set()
    )
    with tempfile.TemporaryDirectory() as tmp_name:
        conn = compiler.compile_vault(vault, Path(tmp_name) / "vault.db")
        try:
            index = checks._load(conn)
            prepared, resolutions = _validate(session_num, candidates, conn, index, existing)
        finally:
            conn.close()
    outcome, queued, advisories = _decide(vault, prepared)

    made_dir = not events_dir.exists()
    created: list[Path] = []
    try:
        events_dir.mkdir(exist_ok=True)
        for item, canonical in zip(prepared, outcome):
            path = events_dir / item.name
            _write_event(path, item.texts["canonical" if canonical else "quarantined"])
            created.append(path)
        checks._fsync_directory(os.fspath(events_dir))
        queue = sorted(dict.fromkeys(queued), key=_sort_key)
        checks.append_quarantine_queue(vault / "quarantine" / "queue.md", queue)
    except BaseException:
        for path in created:
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
        if made_dir:
            try:
                os.rmdir(events_dir)
            except OSError:
                pass
        raise
    return IngestResult(
        session_num,
        tuple(i.event.id for i, ok in zip(prepared, outcome) if ok),
        tuple(i.event.id for i, ok in zip(prepared, outcome) if not ok),
        tuple(queue),
        tuple(sorted(dict.fromkeys(advisories), key=_sort_key)),
        tuple(resolutions.values()),
        tuple(created),
    )

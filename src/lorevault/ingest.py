"""Alias resolution for ingest: turn a mention into an entity id, or hold it (v0.4.0).

``resolve_entity`` is the handoff's resolver under the lead's ruling Q2 = B: only an exact id, name
or alias links a mention to an entity. Anything else (an ambiguous match, a near match, no match, a
broken merge chain) is held as a deterministic ``provisional:`` id, with ranked suggestions for the
DM. A fuzzy ratio never links. The function reads the compiled index with plain ``SELECT``
statements on a fresh cursor and leaves the caller's connection as it was.

This module imports only the set allowed by mission v040 section 5.1 (the later slices use the
rest of that list) plus ``lorevault.checks``. It reads that module's private loader helpers and its
merge-chain walker directly, so each has one source.
"""

import difflib
import hashlib
import sqlite3
import unicodedata
from dataclasses import dataclass
from typing import Literal

from lorevault import checks

_PROVISIONAL_PREFIX = "provisional:"
_NEAR_MATCH = 0.90  # at or above: a near match, never linked (Q2 = B)
_SUGGESTION_FLOOR = 0.50  # at or above: offered as a suggestion
_MAX_SUGGESTIONS = 3
_SLUG_LIMIT = 40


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

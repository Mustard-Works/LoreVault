"""Record schema: one entity or event file's text becomes a validated record or a SchemaError.

This module checks shape only: types, bounds, enums and the id grammar. It never checks
references or cross-field meaning (a dangling id, ``end < start``) and knows nothing about
storage. The rules it applies are written out in ``docs/schema.md``.
"""

from __future__ import annotations

import datetime
import math
import re
from dataclasses import dataclass
from typing import Any

import yaml

INT64_MIN = -(2**63)
INT64_MAX = 2**63 - 1

ID_PATTERN = re.compile(r"[a-z][a-z0-9_]*:[A-Za-z0-9_.:\-]+")

ENTITY_STATUSES = ("active", "retired", "deceased", "merged", "destroyed", "consumed")
EVENT_KINDS = ("event", "state_change", "rumor", "amendment", "retraction")
EVENT_STATUSES = ("canonical", "quarantined", "retracted")

# Every field name each level accepts. The parsers below read these tuples, and the
# documentation-coverage test reads them too, so a new field cannot skip docs/schema.md.
ENTITY_FIELDS = (
    "id",
    "type",
    "name",
    "created_session",
    "aliases",
    "status",
    "merged_into",
    "tags",
    "provenance",
)
EVENT_FIELDS = (
    "id",
    "kind",
    "summary",
    "session_recorded",
    "world_time",
    "status",
    "supersedes",
    "provenance",
    "incidences",
    "observations",
)
WORLD_TIME_FIELDS = ("calendar", "start", "end")
ENTITY_PROVENANCE_FIELDS = ("source_file", "line_range")
EVENT_PROVENANCE_FIELDS = ("source_file", "line_range", "confidence")
INCIDENCE_FIELDS = ("entity", "role")
OBSERVATION_FIELDS = ("observer", "known_from_session", "certainty", "projection", "about")
_OBSERVATION_REQUIRED = ("observer", "known_from_session", "certainty", "projection")

_ENTITY_REQUIRED = ("id", "type", "name", "created_session")
_EVENT_REQUIRED = ("id", "kind", "summary", "session_recorded")

_SCALARS = (str, int, float, bool, type(None), bytes, datetime.date, datetime.datetime)
_REPR_LIMIT = 60
_PROBLEM_LIMIT = 80
_SAFE_KEY = re.compile(r"[A-Za-z0-9_.\-]{1,60}")


def describe(value: Any) -> str:
    """Render a value for an error message: its type name, plus a bounded scalar repr.

    A container renders as its type name alone, so a message never grows with the input.

    Args:
        value: Any parsed YAML value.

    Returns:
        The type name, then at most 60 characters of the repr of a scalar.
    """
    name = type(value).__name__
    if not isinstance(value, _SCALARS):
        return name
    try:
        text = repr(value)
    except ValueError:  # an int too large to render
        return name
    if len(text) > _REPR_LIMIT:
        text = text[: _REPR_LIMIT - 3] + "..."
    return f"{name} {text}"


class SchemaError(ValueError):
    """A record that does not fit the schema.

    Attributes:
        path: The vault-relative path of the file, as the caller passed it.
        field: The offending field, or None when no single field is at fault.
    """

    def __init__(self, path: str, field: str | None, message: str) -> None:
        """Build the error; ``str(err)`` is ``"<path>: <field>: <message>"``."""
        self.path = path
        self.field = field
        self.message = message
        super().__init__(f"{path}: {field if field is not None else '-'}: {message}")


class _DuplicateKey(yaml.YAMLError):
    """Raised by StrictLoader; load_record turns it into a SchemaError."""

    def __init__(self, key: Any, line: int) -> None:
        self.key = key
        self.line = line
        super().__init__("duplicate key")


class StrictLoader(yaml.SafeLoader):
    """A SafeLoader that raises on a duplicate key in any mapping."""

    def construct_mapping(self, node: yaml.Node, deep: bool = False) -> dict[Any, Any]:
        """Build a mapping, refusing a key that appears twice."""
        if isinstance(node, yaml.MappingNode):
            self.flatten_mapping(node)
            seen: set[Any] = set()
            for key_node, _ in node.value:
                key = self.construct_object(key_node, deep=True)
                try:
                    if key in seen:
                        raise _DuplicateKey(key, key_node.start_mark.line + 1)
                    seen.add(key)
                except TypeError:
                    break  # unhashable key: the base class raises its own YAML error
        return super().construct_mapping(node, deep=deep)


# Give StrictLoader its own resolver table (copying each list) so SafeLoader is untouched,
# then drop YAML 1.1's int resolver (it reads 010 as 8, 0x1F as 31, 1:30 as 90) and add one
# that accepts only plain decimal integers. Everything else that is not a plain decimal
# integer stays a string, which _check_int then rejects at the field.
StrictLoader.yaml_implicit_resolvers = {
    first: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:int"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
StrictLoader.add_implicit_resolver(
    "tag:yaml.org,2002:int",
    re.compile(r"^[-+]?(0|[1-9][0-9]*)$"),
    list("-+0123456789"),
)


def load_record(text: str, path: str) -> dict[str, Any]:
    """Parse one file's text into its single top-level mapping.

    Args:
        text: The decoded file text.
        path: The vault-relative path, used in every error.

    Returns:
        The top-level mapping, unvalidated.

    Raises:
        SchemaError: Invalid YAML, a duplicate key, an empty file, more than one document, or
            a top level that is not a mapping.
    """
    loader = None
    try:
        loader = StrictLoader(text)  # the reader checks for unprintable characters here
        if not loader.check_data():
            raise SchemaError(path, None, "empty document")
        data = loader.get_data()
        if loader.check_data():
            raise SchemaError(path, None, "more than one YAML document")
    except SchemaError:
        raise
    except _DuplicateKey as err:
        raise SchemaError(
            path, None, f"duplicate key {describe(err.key)} at line {err.line}"
        ) from None
    except yaml.YAMLError as err:
        raise SchemaError(path, None, _yaml_problem(err)) from None
    except (ValueError, RecursionError, OverflowError) as err:
        raise SchemaError(path, None, f"unreadable YAML ({type(err).__name__})") from None
    finally:
        if loader is not None:
            loader.dispose()
    if not isinstance(data, dict):
        raise SchemaError(path, None, f"top level must be a mapping, got {describe(data)}")
    return data


def _yaml_problem(err: yaml.YAMLError) -> str:
    """Summarise a YAML error in a bounded message, without echoing source text."""
    mark = getattr(err, "problem_mark", None)
    where = f" at line {mark.line + 1}" if mark is not None else ""
    problem = getattr(err, "problem", None) or getattr(err, "reason", None)
    if not isinstance(problem, str):
        return f"invalid YAML{where}"
    return f"invalid YAML{where}: {problem[:_PROBLEM_LIMIT]}"


# --- field checkers ---------------------------------------------------------------------


def _name(prefix: str, key: str) -> str:
    return f"{prefix}{key}"


def _check_str(value: Any, path: str, field: str) -> str:
    if not isinstance(value, str):
        raise SchemaError(path, field, f"expected a string, got {describe(value)}")
    if value == "":
        raise SchemaError(path, field, "must not be empty")
    return value


def _check_id(value: Any, path: str, field: str) -> str:
    if not isinstance(value, str):
        raise SchemaError(path, field, f"expected an id string, got {describe(value)}")
    if ID_PATTERN.fullmatch(value) is None:
        raise SchemaError(path, field, f"not a valid id: {describe(value)}")
    return value


def _check_int(value: Any, path: str, field: str, low: int, high: int = INT64_MAX) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SchemaError(path, field, f"expected an integer, got {describe(value)}")
    if not low <= value <= high:
        raise SchemaError(path, field, f"out of range {low}..{high}: {describe(value)}")
    return value


def _check_confidence(value: Any, path: str, field: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchemaError(path, field, f"expected a number, got {describe(value)}")
    if isinstance(value, float) and not math.isfinite(value):
        raise SchemaError(path, field, f"must be finite: {describe(value)}")
    if not 0 <= value <= 1:
        raise SchemaError(path, field, f"out of range 0..1: {describe(value)}")
    return value


def _check_str_list(value: Any, path: str, field: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise SchemaError(path, field, f"expected a list, got {describe(value)}")
    return tuple(_check_str(item, path, f"{field}[{i}]") for i, item in enumerate(value))


def _check_enum(value: Any, path: str, field: str, allowed: tuple[str, ...]) -> str:
    if not isinstance(value, str):
        raise SchemaError(path, field, f"expected a string, got {describe(value)}")
    if value not in allowed:
        raise SchemaError(path, field, f"not one of {', '.join(allowed)}: {describe(value)}")
    return value


def _check_mapping(
    value: Any, path: str, field: str | None, allowed: tuple[str, ...], required: tuple[str, ...]
) -> dict[str, Any]:
    """Require a mapping with no unknown key and every required key present."""
    prefix = f"{field}." if field is not None else ""
    if not isinstance(value, dict):
        raise SchemaError(path, field, f"expected a mapping, got {describe(value)}")
    for key in value:
        if not isinstance(key, str) or key not in allowed:
            safe = isinstance(key, str) and _SAFE_KEY.fullmatch(key) is not None
            where = _name(prefix, key) if safe else field
            raise SchemaError(path, where, f"unknown key {describe(key)}")
    for key in required:
        if key not in value:
            raise SchemaError(path, _name(prefix, key), "required field is missing")
    return value


# --- records ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Provenance:
    """Where a record came from; ``confidence`` is set on events only."""

    source_file: str | None = None
    line_range: tuple[int, int] | None = None
    confidence: int | float | None = None


@dataclass(frozen=True)
class WorldTime:
    """When an event happened in the fiction."""

    start: int
    calendar: str | None = None
    end: int | None = None


@dataclass(frozen=True)
class Incidence:
    """One entity taking part in an event, in a role."""

    entity: str
    role: str


@dataclass(frozen=True)
class Observation:
    """What one observer knew of an event, from which session, and how sure."""

    observer: str
    known_from_session: int
    certainty: str
    projection: str
    about: tuple[str, ...] = ()


@dataclass(frozen=True)
class EntityRecord:
    """A validated entity file."""

    id: str
    type: str
    name: str
    created_session: int
    aliases: tuple[str, ...] = ()
    status: str = "active"
    merged_into: str | None = None
    tags: tuple[str, ...] = ()
    provenance: Provenance | None = None


@dataclass(frozen=True)
class EventRecord:
    """A validated event hyperedge file."""

    id: str
    kind: str
    summary: str
    session_recorded: int
    world_time: WorldTime | None = None
    status: str = "canonical"
    supersedes: str | None = None
    provenance: Provenance | None = None
    incidences: tuple[Incidence, ...] = ()
    observations: tuple[Observation, ...] = ()


def _parse_provenance(value: Any, path: str, with_confidence: bool) -> Provenance:
    allowed = EVENT_PROVENANCE_FIELDS if with_confidence else ENTITY_PROVENANCE_FIELDS
    data = _check_mapping(value, path, "provenance", allowed, ())
    source_file = None
    if "source_file" in data:
        source_file = _check_str(data["source_file"], path, "provenance.source_file")
    line_range = None
    if "line_range" in data:
        raw = data["line_range"]
        field = "provenance.line_range"
        if not isinstance(raw, list) or len(raw) != 2:
            raise SchemaError(path, field, f"expected a list of 2 integers, got {describe(raw)}")
        line_range = (
            _check_int(raw[0], path, f"{field}[0]", 1),
            _check_int(raw[1], path, f"{field}[1]", 1),
        )
    confidence = None
    if "confidence" in data:
        confidence = _check_confidence(data["confidence"], path, "provenance.confidence")
    return Provenance(source_file, line_range, confidence)


def _parse_world_time(value: Any, path: str) -> WorldTime:
    data = _check_mapping(value, path, "world_time", WORLD_TIME_FIELDS, ("start",))
    calendar = None
    if "calendar" in data:
        calendar = _check_str(data["calendar"], path, "world_time.calendar")
    start = _check_int(data["start"], path, "world_time.start", INT64_MIN)
    end = None
    if "end" in data:
        end = _check_int(data["end"], path, "world_time.end", INT64_MIN)
    return WorldTime(start=start, calendar=calendar, end=end)


def _parse_incidences(value: Any, path: str) -> tuple[Incidence, ...]:
    if not isinstance(value, list):
        raise SchemaError(path, "incidences", f"expected a list, got {describe(value)}")
    result: list[Incidence] = []
    first_seen: dict[tuple[str, str], int] = {}
    for i, item in enumerate(value):
        field = f"incidences[{i}]"
        data = _check_mapping(item, path, field, INCIDENCE_FIELDS, INCIDENCE_FIELDS)
        entity = _check_id(data["entity"], path, f"{field}.entity")
        role = _check_str(data["role"], path, f"{field}.role")
        pair = (entity, role)
        if pair in first_seen:
            raise SchemaError(
                path,
                field,
                f"duplicate (entity, role) pair, first at incidences[{first_seen[pair]}]: "
                f"{describe(entity)}, {describe(role)}",
            )
        first_seen[pair] = i
        result.append(Incidence(entity, role))
    return tuple(result)


def _parse_about(value: Any, path: str, field: str) -> tuple[str, ...]:
    """Check an observation's ``about`` list: ids only, no repeats."""
    if not isinstance(value, list):
        raise SchemaError(path, field, f"expected a list, got {describe(value)}")
    result: list[str] = []
    first_seen: dict[str, int] = {}
    for j, item in enumerate(value):
        entry = f"{field}[{j}]"
        entity = _check_id(item, path, entry)
        if entity in first_seen:
            raise SchemaError(
                path,
                entry,
                f"duplicate entity, first at {field}[{first_seen[entity]}]: {describe(entity)}",
            )
        first_seen[entity] = j
        result.append(entity)
    return tuple(result)


def _parse_observations(value: Any, path: str) -> tuple[Observation, ...]:
    if not isinstance(value, list):
        raise SchemaError(path, "observations", f"expected a list, got {describe(value)}")
    result: list[Observation] = []
    for i, item in enumerate(value):
        field = f"observations[{i}]"
        data = _check_mapping(item, path, field, OBSERVATION_FIELDS, _OBSERVATION_REQUIRED)
        about: tuple[str, ...] = ()
        if "about" in data:
            about = _parse_about(data["about"], path, f"{field}.about")
        result.append(
            Observation(
                observer=_check_str(data["observer"], path, f"{field}.observer"),
                known_from_session=_check_int(
                    data["known_from_session"], path, f"{field}.known_from_session", 0
                ),
                certainty=_check_str(data["certainty"], path, f"{field}.certainty"),
                projection=_check_str(data["projection"], path, f"{field}.projection"),
                about=about,
            )
        )
    return tuple(result)


def parse_entity(data: Any, path: str) -> EntityRecord:
    """Validate a loaded mapping as an entity record.

    Args:
        data: The mapping ``load_record`` returned.
        path: The vault-relative path, used in every error.

    Returns:
        The frozen record, defaults applied.

    Raises:
        SchemaError: On any case in docs/schema.md.
    """
    top = _check_mapping(data, path, None, ENTITY_FIELDS, _ENTITY_REQUIRED)
    kwargs: dict[str, Any] = {
        "id": _check_id(top["id"], path, "id"),
        "type": _check_str(top["type"], path, "type"),
        "name": _check_str(top["name"], path, "name"),
        "created_session": _check_int(top["created_session"], path, "created_session", 0),
    }
    if "aliases" in top:
        kwargs["aliases"] = _check_str_list(top["aliases"], path, "aliases")
    if "status" in top:
        kwargs["status"] = _check_enum(top["status"], path, "status", ENTITY_STATUSES)
    if "merged_into" in top and top["merged_into"] is not None:
        kwargs["merged_into"] = _check_id(top["merged_into"], path, "merged_into")
    if "tags" in top:
        kwargs["tags"] = _check_str_list(top["tags"], path, "tags")
    if "provenance" in top:
        kwargs["provenance"] = _parse_provenance(top["provenance"], path, False)
    return EntityRecord(**kwargs)


def parse_event(data: Any, path: str) -> EventRecord:
    """Validate a loaded mapping as an event hyperedge record.

    Args:
        data: The mapping ``load_record`` returned.
        path: The vault-relative path, used in every error.

    Returns:
        The frozen record, defaults applied.

    Raises:
        SchemaError: On any case in docs/schema.md.
    """
    top = _check_mapping(data, path, None, EVENT_FIELDS, _EVENT_REQUIRED)
    kwargs: dict[str, Any] = {
        "id": _check_id(top["id"], path, "id"),
        "kind": _check_enum(top["kind"], path, "kind", EVENT_KINDS),
        "summary": _check_str(top["summary"], path, "summary"),
        "session_recorded": _check_int(top["session_recorded"], path, "session_recorded", 0),
    }
    if "world_time" in top:
        kwargs["world_time"] = _parse_world_time(top["world_time"], path)
    if "status" in top:
        kwargs["status"] = _check_enum(top["status"], path, "status", EVENT_STATUSES)
    if "supersedes" in top and top["supersedes"] is not None:
        kwargs["supersedes"] = _check_id(top["supersedes"], path, "supersedes")
    if "provenance" in top:
        kwargs["provenance"] = _parse_provenance(top["provenance"], path, True)
    if "incidences" in top:
        kwargs["incidences"] = _parse_incidences(top["incidences"], path)
    if "observations" in top:
        kwargs["observations"] = _parse_observations(top["observations"], path)
    return EventRecord(**kwargs)

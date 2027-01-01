"""Record schema: each SchemaError case, the bounded messages and the docs coverage."""

from pathlib import Path

import pytest

from lorevault import schema
from lorevault.schema import (
    EntityRecord,
    EventRecord,
    Incidence,
    Observation,
    Provenance,
    SchemaError,
    WorldTime,
    load_record,
    parse_entity,
    parse_event,
)

PATH = "entities/a.yaml"
DOCS = Path(__file__).resolve().parent.parent / "docs" / "schema.md"

ENTITY = {"id": "npc:a", "type": "npc", "name": "A", "created_session": "1"}
EVENT = {"id": "evt:a", "kind": "event", "summary": "S", "session_recorded": "1"}


def render(base, **over):
    """Render YAML text from raw YAML values; a value of None drops the key."""
    merged = {**base, **over}
    return "".join(f"{k}: {v}\n" for k, v in merged.items() if v is not None)


def entity(**over):
    """Load and validate an entity built from the base fields plus overrides."""
    return parse_entity(load_record(render(ENTITY, **over), PATH), PATH)


def event(**over):
    """Load and validate an event built from the base fields plus overrides."""
    return parse_event(load_record(render(EVENT, **over), PATH), PATH)


def fails(call, field=None):
    """Run call, require a SchemaError at PATH (and at field when given), and return it."""
    with pytest.raises(SchemaError) as info:
        call()
    err = info.value
    assert err.path == PATH
    assert str(err).startswith(f"{PATH}: ")
    if field is not None:
        assert err.field == field
    return err


# --- case 1 -----------------------------------------------------------------------------


@pytest.mark.parametrize("field", ["id", "type", "name", "created_session"])
def test_case1_missing_required_entity_field(field):
    err = fails(lambda: entity(**{field: None}), field)
    assert "missing" in err.message


@pytest.mark.parametrize("field", ["id", "kind", "summary", "session_recorded"])
def test_case1_missing_required_event_field(field):
    fails(lambda: event(**{field: None}), field)


def test_case1_missing_required_nested_fields():
    fails(lambda: event(world_time="{calendar: x}"), "world_time.start")
    fails(lambda: event(incidences="[{entity: 'npc:a'}]"), "incidences[0].role")
    fails(lambda: event(observations="[{observer: x}]"), "observations[0].known_from_session")


# --- case 2 -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("over", "field"),
    [
        ({"id": "no"}, "id"),
        ({"created_session": '"3"'}, "created_session"),
        ({"created_session": "true"}, "created_session"),
        ({"created_session": "3.0"}, "created_session"),
        ({"name": "2026-01-01"}, "name"),
        ({"name": "''"}, "name"),
        ({"created_session": "-1"}, "created_session"),
        ({"created_session": "99999999999999999999"}, "created_session"),
        ({"aliases": "x"}, "aliases"),
        ({"aliases": "['']"}, "aliases[0]"),
        ({"tags": "[1]"}, "tags[0]"),
        ({"provenance": "[1]"}, "provenance"),
        ({"provenance": "{line_range: [0, 3]}"}, "provenance.line_range[0]"),
        ({"provenance": "{line_range: [1]}"}, "provenance.line_range"),
        ({"provenance": "{line_range: [1, true]}"}, "provenance.line_range[1]"),
        ({"provenance": "{source_file: ''}"}, "provenance.source_file"),
        ({"merged_into": "5"}, "merged_into"),
    ],
)
def test_case2_wrong_type_or_range_entity(over, field):
    fails(lambda: entity(**over), field)


@pytest.mark.parametrize(
    ("over", "field"),
    [
        ({"session_recorded": "true"}, "session_recorded"),
        ({"session_recorded": "-1"}, "session_recorded"),
        ({"summary": "[a]"}, "summary"),
        ({"world_time": "{start: true}"}, "world_time.start"),
        ({"world_time": "{start: 1.5}"}, "world_time.start"),
        ({"world_time": f"{{start: {2**63}}}"}, "world_time.start"),
        ({"world_time": f"{{start: {-(2**63) - 1}}}"}, "world_time.start"),
        ({"world_time": "{start: 1, end: x}"}, "world_time.end"),
        ({"world_time": "{start: 1, calendar: 3}"}, "world_time.calendar"),
        ({"provenance": "{confidence: .nan}"}, "provenance.confidence"),
        ({"provenance": "{confidence: .inf}"}, "provenance.confidence"),
        ({"provenance": "{confidence: 1.5}"}, "provenance.confidence"),
        ({"provenance": "{confidence: -0.1}"}, "provenance.confidence"),
        ({"provenance": "{confidence: true}"}, "provenance.confidence"),
        ({"provenance": "{confidence: '0.5'}"}, "provenance.confidence"),
        ({"incidences": "{entity: 'npc:a'}"}, "incidences"),
        ({"incidences": "[{entity: 'npc:a', role: 3}]"}, "incidences[0].role"),
        ({"observations": "[{observer: x, known_from_session: -1, certainty: c, projection: p}]"},
         "observations[0].known_from_session"),
        ({"observations": "[{observer: x, known_from_session: true, certainty: c, projection: p}]"},
         "observations[0].known_from_session"),
        ({"observations": "[{observer: '', known_from_session: 1, certainty: c, projection: p}]"},
         "observations[0].observer"),
    ],
)
def test_case2_wrong_type_or_range_event(over, field):
    fails(lambda: event(**over), field)


# --- strict decimal integers (v0.1.0 audit M1) -------------------------------------------

BAD_INT_FORMS = ["010", "012", "0x1F", "0b11", "0o17", "1:30", "1_000"]

# (builder, override for a bare value, field the error must name)
INT_FIELDS = [
    ("entity", lambda v: {"created_session": v}, "created_session"),
    ("event", lambda v: {"session_recorded": v}, "session_recorded"),
    (
        "event",
        lambda v: {
            "observations": (
                f"[{{observer: x, known_from_session: {v}, certainty: c, projection: p}}]"
            )
        },
        "observations[0].known_from_session",
    ),
    ("event", lambda v: {"world_time": f"{{start: {v}}}"}, "world_time.start"),
    ("event", lambda v: {"world_time": f"{{start: 1, end: {v}}}"}, "world_time.end"),
    ("entity", lambda v: {"provenance": f"{{line_range: [{v}, 3]}}"}, "provenance.line_range[0]"),
    ("entity", lambda v: {"provenance": f"{{line_range: [1, {v}]}}"}, "provenance.line_range[1]"),
]


@pytest.mark.parametrize("form", BAD_INT_FORMS)
@pytest.mark.parametrize(
    ("kind", "over", "field"), INT_FIELDS, ids=[f[2] for f in INT_FIELDS]
)
def test_m1_non_decimal_int_forms_are_rejected_at_their_field(kind, over, field, form):
    build = entity if kind == "entity" else event
    err = fails(lambda: build(**over(form)), field)
    assert "expected an integer" in err.message


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("0", 0),
        ("7", 7),
        ("-5", -5),
        ("+5", 5),
        ("-9223372036854775808", -(2**63)),
        ("9223372036854775807", 2**63 - 1),
    ],
)
def test_m1_plain_decimal_forms_keep_their_values(text, value):
    assert event(world_time=f"{{start: {text}}}").world_time.start == value
    if value >= 0:
        assert entity(created_session=text).created_session == value
        assert event(session_recorded=text).session_recorded == value


def test_m1_safeloader_is_not_changed_by_strictloader():
    import yaml

    assert yaml.safe_load("010") == 8
    assert yaml.safe_load("0x1F") == 31
    assert yaml.load("010", Loader=schema.StrictLoader) == "010"


def test_case2_bounds_are_inclusive():
    assert entity(created_session="0").created_session == 0
    assert entity(created_session=str(2**63 - 1)).created_session == 2**63 - 1
    assert event(world_time=f"{{start: {-(2**63)}, end: {2**63 - 1}}}").world_time == WorldTime(
        start=-(2**63), end=2**63 - 1
    )
    assert event(provenance="{confidence: 0}").provenance.confidence == 0
    assert event(provenance="{confidence: 1.0}").provenance.confidence == 1.0
    assert entity(provenance="{line_range: [1, 1]}").provenance.line_range == (1, 1)


# --- case 3 -----------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["alive", "Active", "''", "1"])
def test_case3_entity_status_outside_enum(status):
    fails(lambda: entity(status=status), "status")


@pytest.mark.parametrize("kind", ["Event", "memory", "''"])
def test_case3_event_kind_outside_enum(kind):
    fails(lambda: event(kind=kind), "kind")


def test_case3_event_status_outside_enum():
    fails(lambda: event(status="draft"), "status")


def test_case3_every_enum_member_is_accepted():
    for status in schema.ENTITY_STATUSES:
        assert entity(status=status).status == status
    for kind in schema.EVENT_KINDS:
        assert event(kind=kind).kind == kind
    for status in schema.EVENT_STATUSES:
        assert event(status=status).status == status


def test_case3_free_text_fields_are_not_enums():
    assert entity(type="starship").type == "starship"
    record = event(
        observations="[{observer: whoever, known_from_session: 0, certainty: hunch,"
        " projection: p}]",
        incidences="[{entity: 'zzz:q', role: bystander}]",
    )
    assert record.observations[0].certainty == "hunch"
    assert record.incidences[0].entity == "zzz:q"


# --- case 4 -----------------------------------------------------------------------------


def test_case4_unknown_key_at_top_level():
    fails(lambda: entity(colour="red"), "colour")
    fails(lambda: event(colour="red"), "colour")
    # An entity key is unknown on an event, and the other way round.
    fails(lambda: event(name="x"), "name")
    fails(lambda: entity(kind="event"), "kind")


@pytest.mark.parametrize(
    ("over", "field"),
    [
        ({"world_time": "{start: 1, zone: x}"}, "world_time.zone"),
        ({"provenance": "{note: x}"}, "provenance.note"),
        ({"incidences": "[{entity: 'npc:a', role: r, weight: 1}]"}, "incidences[0].weight"),
        (
            {
                "observations": "[{observer: o, known_from_session: 1, certainty: c,"
                " projection: p, extra: 1}]"
            },
            "observations[0].extra",
        ),
    ],
)
def test_case4_unknown_key_in_nested_mapping_of_an_event(over, field):
    fails(lambda: event(**over), field)


def test_case4_entity_provenance_has_no_confidence():
    fails(lambda: entity(provenance="{confidence: 0.5}"), "provenance.confidence")


def test_case4_non_string_key_is_unknown():
    err = fails(lambda: parse_entity(load_record("1: x\n", PATH), PATH))
    assert "unknown key" in err.message


# --- case 5 -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        "'npc:a/b'",
        "'npc:../x'",
        "'npc:a\\b'",
        "'npc:a b'",
        '"npc:a\\x01b"',
        '"npc:a\\nb"',
        '"npc:a\\n"',
        "'NPC:a'",
        "'1npc:a'",
        "'npc'",
        "'npc:'",
        "':a'",
        "'npc:é'",
    ],
)
def test_case5_id_breaking_the_grammar(bad):
    fails(lambda: entity(id=bad), "id")
    fails(lambda: event(id=bad), "id")


def test_case5_references_use_the_same_grammar():
    fails(lambda: entity(merged_into="'npc:a/b'"), "merged_into")
    fails(lambda: event(supersedes="'npc:../x'"), "supersedes")
    fails(lambda: event(incidences="[{entity: 'npc:a/b', role: r}]"), "incidences[0].entity")


def test_case5_a_valid_id_and_a_null_reference():
    record = entity(id="'npc:Duke-1.a_b:c'", merged_into="null")
    assert record.id == "npc:Duke-1.a_b:c"
    assert record.merged_into is None
    assert event(supersedes="null").supersedes is None


# --- case 6 -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["", "   \n", "# only a comment\n", "---\n", "- a\n- b\n", "just text\n", "42\n", "[1, 2]\n"],
)
def test_case6_empty_or_non_mapping_document(text):
    fails(lambda: load_record(text, PATH))


def test_case6_multi_document_file():
    err = fails(lambda: load_record("id: npc:a\n---\nid: npc:b\n", PATH))
    assert "document" in err.message


@pytest.mark.parametrize(
    "text",
    ["id: [unclosed\n", "a: b: c\n", "key: 'unterminated\n", "\tid: x\n", "id: *missing\n",
     "id: !!python/object:os.system x\n", "id: x\x07y\n"],
)
def test_case6_invalid_yaml(text):
    err = fails(lambda: load_record(text, PATH))
    assert len(str(err)) < 200


def test_case6_non_mapping_value_for_a_mapping_field():
    fails(lambda: parse_entity([], PATH))
    fails(lambda: parse_entity(None, PATH))


# --- case 8 -----------------------------------------------------------------------------


def test_case8_duplicate_entity_role_pair_in_one_event():
    err = fails(
        lambda: event(incidences="[{entity: 'npc:a', role: r}, {entity: 'npc:b', role: r},"
                      " {entity: 'npc:a', role: r}]"),
        "incidences[2]",
    )
    assert "incidences[0]" in err.message


def test_case8_same_entity_in_two_roles_is_allowed():
    record = event(incidences="[{entity: 'npc:a', role: r}, {entity: 'npc:a', role: s}]")
    assert record.incidences == (Incidence("npc:a", "r"), Incidence("npc:a", "s"))


# --- case 9 -----------------------------------------------------------------------------


def test_case9_duplicate_key_at_top_level():
    err = fails(lambda: load_record("id: npc:a\nid: npc:b\n", PATH))
    assert "duplicate key" in err.message
    assert "line 2" in err.message


def test_case9_duplicate_key_in_a_nested_mapping():
    text = render(EVENT) + "world_time:\n  start: 1\n  start: 2\n"
    err = fails(lambda: load_record(text, PATH))
    assert "duplicate key" in err.message


def test_case9_duplicate_key_in_a_flow_mapping_and_after_a_merge():
    fails(lambda: load_record("a: {x: 1, x: 2}\n", PATH))
    fails(lambda: load_record("base: &b {x: 1}\nm:\n  <<: *b\n  x: 2\n", PATH))


# --- bounded messages -------------------------------------------------------------------


def test_bounded_message_for_a_duplicate_key_file():
    err = fails(lambda: load_record("id: npc:a\nid: npc:b\n", PATH))
    assert len(str(err)) < 200


def test_bounded_message_for_a_10kb_value():
    big = "x" * 10_000
    for call in (
        lambda: entity(name="3", created_session=f"'{big}'"),
        lambda: entity(id=f"'{big}'"),
        lambda: entity(status=f"'{big}'"),
        lambda: entity(**{big: "1"}),
        lambda: load_record(f"{big}: 1\n{big}: 2\n", PATH),
        lambda: load_record(f"id: *{big}\n", PATH),
    ):
        err = fails(call)
        assert len(str(err)) < 200, str(err)
    assert big not in str(fails(lambda: entity(created_session=f"'{big}'")))


def test_bounded_message_for_an_alias_expanded_list():
    rows = "".join(f"{k}: {v}\n" for k, v in ENTITY.items() if k != "name")
    data = load_record("base: &a [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]\nname: *a\n" + rows, PATH)
    data.pop("base")
    err = fails(lambda: parse_entity(data, PATH), "name")
    assert len(str(err)) < 200
    assert "list" in err.message and "[1" not in err.message


def test_describe_renders_scalars_bounded_and_containers_as_type_only():
    assert schema.describe(5) == "int 5"
    assert schema.describe("ab") == "str 'ab'"
    assert schema.describe([1, 2]) == "list"
    assert schema.describe({"a": 1}) == "dict"
    long = schema.describe("y" * 500)
    assert long.startswith("str '") and len(long) <= len("str ") + 60


def test_schema_error_str_and_attributes():
    err = SchemaError("events/a.yaml", None, "bad")
    assert (err.path, err.field) == ("events/a.yaml", None)
    assert str(err) == "events/a.yaml: -: bad"
    assert str(SchemaError("p", "f", "m")) == "p: f: m"
    assert isinstance(err, ValueError)


# --- observation `about` (v0.2.0, Q2 = A) ---------------------------------------------------


def about_event(about=None, observer="o"):
    """An event with one observation; about is raw YAML text, or None to leave the key out."""
    extra = "" if about is None else f", about: {about}"
    return event(
        observations=f"[{{observer: {observer}, known_from_session: 1, certainty: c,"
        f" projection: p{extra}}}]"
    )


def test_about_absent_and_empty_are_the_same_record():
    assert about_event().observations[0].about == ()
    assert about_event("[]") == about_event()


def test_about_valid_list_keeps_order():
    record = about_event("[npc:b, faction:a, 'loc:c.d-e']")
    assert record.observations[0].about == ("npc:b", "faction:a", "loc:c.d-e")


def test_about_on_a_dm_observation_is_accepted():
    assert about_event("[npc:a]", observer="dm").observations[0].about == ("npc:a",)


@pytest.mark.parametrize("bad", ["npc:a", "{npc: a}", "5", "null", "true"])
def test_about_not_a_list_is_an_error(bad):
    err = fails(lambda: about_event(bad), "observations[0].about")
    assert "expected a list" in err.message


@pytest.mark.parametrize("entry", ["Npc:a", "npc", "'npc: a'", "5", "''", "[npc:a]", "null"])
def test_about_bad_entry_is_an_error_at_its_index(entry):
    fails(lambda: about_event(f"[npc:ok, {entry}]"), "observations[0].about[1]")


def test_about_duplicate_names_the_first_index():
    err = fails(lambda: about_event("[npc:a, npc:b, npc:a]"), "observations[0].about[2]")
    assert "first at observations[0].about[0]" in err.message


def test_about_field_is_numbered_by_observation():
    text = (
        "[{observer: o, known_from_session: 1, certainty: c, projection: p},"
        " {observer: o, known_from_session: 2, certainty: c, projection: p, about: [npc:a, 7]}]"
    )
    fails(lambda: event(observations=text), "observations[1].about[1]")


def test_about_is_an_accepted_observation_field_but_not_required():
    assert "about" in schema.OBSERVATION_FIELDS
    over = {"observations": "[{observer: o, about: []}]"}
    fails(lambda: event(**over), "observations[0].known_from_session")


# --- docs coverage and round-trips ------------------------------------------------------


def test_docs_name_every_accepted_field():
    docs = DOCS.read_text(encoding="utf-8")
    names = {
        *schema.ENTITY_FIELDS,
        *schema.EVENT_FIELDS,
        *schema.WORLD_TIME_FIELDS,
        *schema.ENTITY_PROVENANCE_FIELDS,
        *schema.EVENT_PROVENANCE_FIELDS,
        *schema.INCIDENCE_FIELDS,
        *schema.OBSERVATION_FIELDS,
    }
    missing = sorted(name for name in names if f"`{name}`" not in docs)
    assert not missing, f"docs/schema.md does not name: {missing}"


def test_docs_examples_are_valid_records():
    docs = DOCS.read_text(encoding="utf-8")
    blocks = [part.split("```", 1)[0] for part in docs.split("```yaml\n")[1:]]
    assert len(blocks) == 2
    assert isinstance(parse_entity(load_record(blocks[0], PATH), PATH), EntityRecord)
    assert isinstance(parse_event(load_record(blocks[1], PATH), PATH), EventRecord)


def test_defaults_applied():
    record = entity()
    assert record == EntityRecord(id="npc:a", type="npc", name="A", created_session=1)
    assert (record.aliases, record.tags, record.status) == ((), (), "active")
    plain = event()
    assert plain == EventRecord(id="evt:a", kind="event", summary="S", session_recorded=1)
    assert (plain.world_time, plain.provenance, plain.status) == (None, None, "canonical")


def test_full_entity_round_trip():
    text = (
        "id: npc:a\ntype: npc\nname: A\ncreated_session: 2\naliases: [x, y]\nstatus: merged\n"
        "merged_into: npc:b\ntags: [t]\nprovenance: {source_file: s.md, line_range: [3, 4]}\n"
    )
    assert parse_entity(load_record(text, PATH), PATH) == EntityRecord(
        id="npc:a",
        type="npc",
        name="A",
        created_session=2,
        aliases=("x", "y"),
        status="merged",
        merged_into="npc:b",
        tags=("t",),
        provenance=Provenance(source_file="s.md", line_range=(3, 4)),
    )


def test_full_event_round_trip_with_bom_free_text_and_utf8():
    text = (
        "id: evt:a\nkind: rumor\nsummary: Zażółć\nsession_recorded: 5\n"
        "world_time: {calendar: c, start: -3, end: 4}\nstatus: quarantined\nsupersedes: evt:z\n"
        "provenance: {source_file: s.md, line_range: [1, 2], confidence: 0.25}\n"
        "incidences: [{entity: 'npc:a', role: r}, {entity: 'loc:b', role: w}]\n"
        "observations: [{observer: o, known_from_session: 6, certainty: c, projection: p},"
        " {observer: o, known_from_session: 6, certainty: d, projection: q}]\n"
    )
    assert parse_event(load_record(text, PATH), PATH) == EventRecord(
        id="evt:a",
        kind="rumor",
        summary="Zażółć",
        session_recorded=5,
        world_time=WorldTime(start=-3, calendar="c", end=4),
        status="quarantined",
        supersedes="evt:z",
        provenance=Provenance("s.md", (1, 2), 0.25),
        incidences=(Incidence("npc:a", "r"), Incidence("loc:b", "w")),
        observations=(Observation("o", 6, "c", "p"), Observation("o", 6, "d", "q")),
    )


def test_records_are_frozen():
    record = entity()
    with pytest.raises(AttributeError):
        record.name = "B"


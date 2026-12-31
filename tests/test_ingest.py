"""Ingest: the alias resolver (v0.4.0 slice 01; later slices add their tests to this file).

Every vault here compiles into ``tmp_path``; the sample vault is copied, never edited.
"""

import ast
import difflib
import shutil
import sqlite3
from pathlib import Path

import pytest
import yaml

from lorevault import compile_vault, schema
from lorevault.ingest import Resolution, _norm, _provisional_id, resolve_entity

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_VAULT = ROOT / "tests" / "fixtures" / "sample_vault"
INGEST_SOURCE = ROOT / "src" / "lorevault" / "ingest.py"

# The imports ingest.py may use (mission v040 section 5.1).
ALLOWED_IMPORTS = {
    "dataclasses",
    "difflib",
    "fcntl",
    "hashlib",
    "os",
    "pathlib",
    "shutil",
    "sqlite3",
    "tempfile",
    "typing",
    "unicodedata",
    "yaml",
    "lorevault",
}


# --- helpers ----------------------------------------------------------------------------------


def entity(entity_id, name, kind="npc", **extra):
    """An entity record; ``extra`` sets status, merged_into, aliases or tags."""
    return {"id": entity_id, "type": kind, "name": name, "created_session": 1, **extra}


def compiled(tmp_path, entities=()):
    """Write ``entities`` as a vault under ``tmp_path`` and return its open connection."""
    vault = tmp_path / "vault"
    (vault / "entities").mkdir(parents=True)
    (vault / "events").mkdir()
    for index, record in enumerate(entities):
        text = yaml.safe_dump(record, sort_keys=False)
        (vault / "entities" / f"{index:03d}.yaml").write_text(text, encoding="utf-8")
    return compile_vault(vault, tmp_path / "index.db")


@pytest.fixture
def sample(tmp_path):
    """The compiled sample vault, built from a ``tmp_path`` copy."""
    vault = tmp_path / "sample"
    shutil.copytree(SAMPLE_VAULT, vault)
    conn = compile_vault(vault, tmp_path / "sample.db")
    yield conn
    conn.close()


def ratio(a, b):
    """The mission's ratio, computed here so no number is hard-coded."""
    return difflib.SequenceMatcher(None, _norm(a), _norm(b), autojunk=False).ratio()


# --- T1: US1 exact steps ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mention", "entity_id", "method"),
    [
        ("npc:duke_aldric", "npc:duke_aldric", "id"),
        ("duke aldric of marrow", "npc:duke_aldric", "name"),
        ("the  PALE chamberlain", "npc:lord_vance", "alias"),
    ],
)
def test_us1_exact_mentions_link(sample, mention, entity_id, method):
    """US1: an id, a name and an alias resolve with no reason, candidates or ratio."""
    assert resolve_entity(sample, mention) == Resolution(mention, entity_id, method)


def test_step1_matches_a_normalised_id(sample):
    """Step 1 compares ``norm`` of the id too, and reports the method ``id``."""
    result = resolve_entity(sample, "NPC:Duke_ALDRIC")
    assert (result.entity_id, result.method, result.reason) == ("npc:duke_aldric", "id", None)


def test_norm_is_nfkc_casefold_and_single_spaced():
    """D11: compatibility forms fold, case folds, whitespace runs collapse."""
    assert _norm("  Ｄuke \t ALDRIC\nof   Marrow ") == "duke aldric of marrow"
    assert _norm("Straße") == "strasse"


def test_step0_wins_before_normalisation(tmp_path):
    """A verbatim id is step 0, even when another entity's name normalises to the same text."""
    conn = compiled(
        tmp_path,
        [entity("npc:a", "Alpha"), entity("npc:b", "NPC:A")],
    )
    result = resolve_entity(conn, "npc:a")
    assert (result.entity_id, result.method) == ("npc:a", "id")
    conn.close()


# --- T1: US2 ambiguity ------------------------------------------------------------------------


def test_us2_shared_alias_is_ambiguous(tmp_path):
    """US2: one alias on two entities is held, with both ids sorted in ``candidates``."""
    conn = compiled(
        tmp_path,
        [
            entity("npc:b", "Bram", aliases=["The Smith"]),
            entity("npc:a", "Ada", aliases=["the  smith"]),
        ],
    )
    result = resolve_entity(conn, "THE SMITH")
    assert result == Resolution(
        "THE SMITH",
        _provisional_id("THE SMITH"),
        "provisional",
        "ambiguous",
        ("npc:a", "npc:b"),
    )
    conn.close()


def test_us2_shared_name_is_ambiguous_and_does_not_fall_through(tmp_path):
    """US2 / D14: two names at step 1 are ambiguous; a third entity's alias at step 2 is ignored."""
    conn = compiled(
        tmp_path,
        [
            entity("npc:a", "Twin"),
            entity("npc:b", "twin"),
            entity("npc:c", "Cee", aliases=["TWIN"]),
        ],
    )
    result = resolve_entity(conn, "Twin")
    assert (result.method, result.reason) == ("provisional", "ambiguous")
    assert result.candidates == ("npc:a", "npc:b")
    conn.close()


def test_name_and_id_of_different_entities_is_ambiguous(tmp_path):
    """Step 1 spans id and name together: two entities matching either way are ambiguous."""
    conn = compiled(tmp_path, [entity("npc:ada", "Ada"), entity("npc:b", "NPC:ADA")])
    result = resolve_entity(conn, "Npc:Ada")
    assert (result.reason, result.candidates) == ("ambiguous", ("npc:ada", "npc:b"))
    conn.close()


# --- T1: US3 no silent link -------------------------------------------------------------------


@pytest.mark.parametrize("mention", ["Duke Alaric of Marrow", "Duke Aldrik of Marrow"])
def test_us3_near_match_is_held_not_linked(sample, mention):
    """US3 (Q2 = B): a ratio of 0.90 or more names the entity as a candidate and never links."""
    expected = ratio(mention, "Duke Aldric of Marrow")
    assert expected >= 0.90
    result = resolve_entity(sample, mention)
    assert result == Resolution(
        mention,
        _provisional_id(mention),
        "provisional",
        "near_match",
        ("npc:duke_aldric",),
        expected,
    )


def test_us3_shorter_mention_is_no_match_with_a_suggestion(sample):
    """US3: "Duke Aldric" is below 0.90 but above 0.50, so it is suggested, not linked."""
    expected = ratio("Duke Aldric", "Duke Aldric of Marrow")
    assert 0.50 <= expected < 0.90
    result = resolve_entity(sample, "Duke Aldric")
    assert (result.method, result.reason) == ("provisional", "no_match")
    assert "npc:duke_aldric" in result.candidates
    assert result.ratio == expected


def test_us3_unrelated_mention_has_no_suggestions(sample):
    """A mention with nothing at 0.50 is held with empty candidates and its best ratio."""
    result = resolve_entity(sample, "Zzzzzz")
    assert (result.reason, result.candidates) == ("no_match", ())
    assert result.ratio is not None and result.ratio < 0.50


def test_us3_no_entities_gives_ratio_none(tmp_path):
    """With no entities there is no best ratio."""
    conn = compiled(tmp_path)
    result = resolve_entity(conn, "Anyone")
    assert (result.reason, result.candidates, result.ratio) == ("no_match", (), None)
    conn.close()


def test_us3_suggestions_are_capped_at_three_ordered_by_ratio_then_id(tmp_path):
    """No more than three suggestions; ties break by id."""
    conn = compiled(
        tmp_path,
        [entity(f"npc:{c}", f"Marrow {c.upper()}") for c in "dcba"] + [entity("npc:z", "Marrow")],
    )
    result = resolve_entity(conn, "marrow x")
    assert result.reason == "no_match"
    assert result.candidates == ("npc:a", "npc:b", "npc:c")
    conn.close()


def test_us3_near_match_lists_every_entity_at_or_above_the_threshold(tmp_path):
    """Near matches are all candidates, best first; a lower one is left out."""
    conn = compiled(
        tmp_path,
        [
            entity("npc:y", "Marrowy"),
            entity("npc:x", "Marrowx"),
            entity("npc:k", "Marrow Keep"),
        ],
    )
    result = resolve_entity(conn, "Marrow")
    assert result.reason == "near_match"
    assert result.candidates == ("npc:x", "npc:y")
    assert result.ratio == ratio("Marrow", "Marrowx")
    conn.close()


def test_us3_the_ratio_uses_aliases_and_never_the_id(tmp_path):
    """An alias can make a near match; a near-identical id cannot."""
    conn = compiled(
        tmp_path,
        [
            entity("npc:vance", "Lord Vance", aliases=["The Pale Chamberlain"]),
            entity("npc:zzzz", "Qqqq"),
        ],
    )
    near = resolve_entity(conn, "The Pale Chamberlian")
    assert (near.reason, near.candidates) == ("near_match", ("npc:vance",))
    by_id = resolve_entity(conn, "npc:zzzy")
    assert (by_id.reason, by_id.candidates) == ("no_match", ())
    conn.close()


# --- T1: US4 merges ---------------------------------------------------------------------------


def test_us4_a_resolving_chain_links_to_the_final_id_with_the_step_method(tmp_path):
    """US4: a -> b -> c follows to c; the method stays the one the mention matched by."""
    conn = compiled(
        tmp_path,
        [
            entity("npc:a", "Old Name", status="merged", merged_into="npc:b"),
            entity("npc:b", "Middle", status="merged", merged_into="npc:c", aliases=["Mid"]),
            entity("npc:c", "Final"),
        ],
    )
    assert resolve_entity(conn, "old name") == Resolution("old name", "npc:c", "name")
    assert resolve_entity(conn, "MID") == Resolution("MID", "npc:c", "alias")
    assert resolve_entity(conn, "npc:a") == Resolution("npc:a", "npc:c", "id")
    conn.close()


@pytest.mark.parametrize(
    "records",
    [
        [entity("npc:a", "Gone", status="merged")],
        [entity("npc:a", "Gone", status="merged", merged_into="npc:ghost")],
        [
            entity("npc:a", "Gone", status="merged", merged_into="npc:b"),
            entity("npc:b", "Other", status="merged", merged_into="npc:a"),
        ],
    ],
    ids=["null", "missing", "loop"],
)
def test_us4_a_broken_chain_is_held(tmp_path, records):
    """US4: a null, missing or looping chain is held as ``broken_merge``, naming the merged id."""
    conn = compiled(tmp_path, records)
    result = resolve_entity(conn, "Gone")
    assert result == Resolution(
        "Gone", _provisional_id("Gone"), "provisional", "broken_merge", ("npc:a",)
    )
    conn.close()


# --- T1: provisional ids ----------------------------------------------------------------------


def test_provisional_id_is_deterministic_and_inside_the_id_grammar():
    """D13: the same mention gives the same id, and it matches ``schema.ID_PATTERN``."""
    first = _provisional_id("Duke Aldrik of Marrow")
    assert first == _provisional_id("  duke   ALDRIK of marrow ")
    assert first.startswith("provisional:duke_aldrik_of_marrow_")
    assert schema.ID_PATTERN.fullmatch(first)
    assert len(first.rsplit("_", 1)[1]) == 8


def test_provisional_id_slug_rules():
    """D13: ASCII fold, runs of other characters become one ``_``, the slug is cut to 40."""
    assert _provisional_id("Zoë  the Wise!").startswith("provisional:zoe_the_wise_")
    long = _provisional_id("a" * 80)
    assert long.split(":", 1)[1].rsplit("_", 1)[0] == "a" * 40
    assert schema.ID_PATTERN.fullmatch(long)


def test_provisional_id_with_an_empty_slug_is_just_the_hash():
    """D13: a mention with no ASCII letter or digit gives ``provisional:<h>``."""
    result = _provisional_id("龍!!")
    assert schema.ID_PATTERN.fullmatch(result)
    assert len(result.split(":", 1)[1]) == 8 and "_" not in result


def test_distinct_mentions_get_distinct_ids():
    """The hash separates mentions whose slugs agree."""
    assert _provisional_id("a b") != _provisional_id("a-b")


def test_a_provisional_mention_is_kept_as_written(sample):
    """A ``provisional:`` mention returns itself: method ``provisional``, ``no_match``."""
    mention = "provisional:someone_1a2b3c4d"
    expected = Resolution(mention, mention, "provisional", "no_match")
    assert resolve_entity(sample, mention) == expected


# --- T1: input and read path ------------------------------------------------------------------


@pytest.mark.parametrize("bad", [None, 7, b"npc:a", ["npc:a"]])
def test_non_str_mention_is_a_type_error(sample, bad):
    """A non-``str`` mention raises ``TypeError``."""
    with pytest.raises(TypeError):
        resolve_entity(sample, bad)


@pytest.mark.parametrize("bad", ["", "   ", "\t\n"])
def test_empty_mention_is_a_value_error(sample, bad):
    """An empty or whitespace-only mention raises ``ValueError``."""
    with pytest.raises(ValueError):
        resolve_entity(sample, bad)


def test_the_callers_connection_is_left_unchanged(sample):
    """ADR-0008: row factory, text factory, change count and transaction state survive."""
    sample.row_factory = sqlite3.Row
    sample.text_factory = str
    before = (
        sample.row_factory,
        sample.text_factory,
        sample.total_changes,
        sample.in_transaction,
    )
    for mention in ("npc:duke_aldric", "Duke Alaric of Marrow", "nobody"):
        resolve_entity(sample, mention)
    after = (
        sample.row_factory,
        sample.text_factory,
        sample.total_changes,
        sample.in_transaction,
    )
    assert after == before


def test_a_resolver_on_an_open_transaction_does_not_end_it(sample):
    """The resolver neither commits nor rolls back the caller's transaction."""
    sample.execute("CREATE TEMP TABLE scratch(x)")
    sample.execute("INSERT INTO scratch VALUES (1)")
    assert sample.in_transaction
    resolve_entity(sample, "npc:duke_aldric")
    assert sample.in_transaction
    sample.rollback()


def test_ingest_imports_only_the_allowed_modules():
    """§5.1: the module's imports are inside the allowed list, and never ``subprocess``."""
    tree = ast.parse(INGEST_SOURCE.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add((node.module or "").split(".")[0])
    assert names <= ALLOWED_IMPORTS
    assert "subprocess" not in names

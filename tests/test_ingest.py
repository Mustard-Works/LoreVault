"""Ingest: the alias resolver (T1) and the gate and writer (T2-T4); later slices add more.

Every vault here compiles into ``tmp_path``; the sample vault is copied, never edited.
"""

import ast
import copy
import difflib
import os
import re
import shutil
import sqlite3
import subprocess
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from lorevault import checks, compile_vault, git_ops, ingest, schema
from lorevault.checks import Conflict, run_all_checks
from lorevault.git_ops import (
    GitError,
    commit_session,
    dirty_paths,
    ingested_sessions,
    rollback_session,
)
from lorevault.ingest import (
    Resolution,
    _norm,
    _provisional_id,
    ingest_session,
    load_candidates,
    resolve_entity,
)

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
# Of lorevault's own modules, ingest.py may import only these three (slice 01 audit).
ALLOWED_LOREVAULT = {"compiler", "schema", "checks"}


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
    own = set()  # the lorevault submodules imported, however they are spelled
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                names.add(parts[0])
                if parts[0] == "lorevault":
                    own.add(parts[1] if len(parts) > 1 else "")
        elif isinstance(node, ast.ImportFrom):
            parts = (node.module or "").split(".")
            names.add(parts[0])
            if parts[0] == "lorevault":
                if len(parts) > 1:
                    own.add(parts[1])
                else:
                    own.update(alias.name for alias in node.names)
    assert names <= ALLOWED_IMPORTS
    assert own <= ALLOWED_LOREVAULT
    assert "subprocess" not in names


# --- helpers for the gate (T2-T4) -------------------------------------------------------------


def cand(event_id, mentions=(("npc:lord_vance", "actor"),), confidence=0.9, kind="event", **extra):
    """A candidate: ``mentions`` are (mention, role) pairs; ``extra`` adds or replaces keys."""
    record = {
        "id": event_id,
        "kind": kind,
        "summary": "Something happens.",
        "provenance": {"confidence": confidence},
        "incidences": [{"entity": m, "role": r} for m, r in mentions],
    }
    record.update(extra)
    return record


def make_vault(root, entities=(), events=()):
    """Write entity and event records as YAML under ``root`` and return it."""
    for sub, records in (("entities", entities), ("events", events)):
        (root / sub).mkdir(parents=True, exist_ok=True)
        for index, record in enumerate(records):
            text = yaml.safe_dump(record, sort_keys=False)
            (root / sub / f"{index:03d}.yaml").write_text(text, encoding="utf-8")
    return root


def existing(event_id, session=5, kind="event", world=None, confidence=0.9, **extra):
    """An event record already in a vault."""
    record = {"id": event_id, "kind": kind, "summary": "Earlier.", "session_recorded": session}
    if world is not None:
        record["world_time"] = world
    if confidence is not None:
        record["provenance"] = {"confidence": confidence}
    record.update(extra)
    return record


@pytest.fixture
def vault(tmp_path):
    """A ``tmp_path`` copy of the sample vault."""
    target = tmp_path / "sample_vault"
    shutil.copytree(SAMPLE_VAULT, target)
    return target


@pytest.fixture
def ghost_vault(tmp_path):
    """A vault with a deceased npc:ghost whose reference point is world 100 on calendar ``c``."""
    return make_vault(
        tmp_path / "ghost_vault",
        [
            entity("npc:ghost", "Ghost", status="deceased"),
            entity("npc:ghost2", "Ghost Two", status="deceased"),
            entity("npc:vance", "Vance"),
        ],
        [
            existing(
                "evt:ghost_dies",
                session=3,
                kind="state_change",
                world={"calendar": "c", "start": 100},
                incidences=[{"entity": "npc:ghost", "role": "subject"}],
            )
        ],
    )


def read_event(vault_dir, name):
    """The raw record of ``events/<name>``."""
    text = (vault_dir / "events" / name).read_text(encoding="utf-8")
    return schema.load_record(text, name)


def snapshot(vault_dir, directories=True):
    """Bytes and mtime of everything outside ``quarantine/`` (the lock's one exemption, D21).

    A directory's own mtime moves when a file is created and unlinked in it, so a test of the
    undo path passes ``directories=False`` and compares files only.
    """
    state = {}
    for path in sorted(vault_dir.rglob("*")):
        relative = path.relative_to(vault_dir)
        if relative.parts[0] == "quarantine" or (path.is_dir() and not directories):
            continue
        data = path.read_bytes() if path.is_file() else None
        state[str(relative)] = (data, path.stat().st_mtime_ns)
    return state


def queue_text(vault_dir):
    """The queue file's text, or ``None`` when there is none."""
    path = vault_dir / "quarantine" / "queue.md"
    return path.read_text(encoding="utf-8") if path.exists() else None


def rules(conflicts):
    """The (rule id, event id) pairs of some conflicts, in order."""
    return [(c.rule_id, c.event_id) for c in conflicts]


def assert_invariant(result):
    """RT-09: every quarantined candidate has a queued entry naming it."""
    named = {c.event_id for c in result.queued}
    assert set(result.quarantined) <= named


def fixed_clock(monkeypatch):
    """Pin ``detected_at`` (R66) so queue files can be compared byte for byte."""
    moment = datetime(2027, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(checks, "_utcnow", lambda: moment)


# --- load_candidates (D3) ---------------------------------------------------------------------


def test_load_candidates_reads_a_list_of_mappings(tmp_path):
    """The top level is a list of mappings, returned as plain dicts in file order."""
    path = tmp_path / "c.yaml"
    text = "- {id: 'evt:a', kind: event}\n- {id: 'evt:b', kind: rumor}\n"
    path.write_text(text, encoding="utf-8")
    found = load_candidates(path)
    assert found == [{"id": "evt:a", "kind": "event"}, {"id": "evt:b", "kind": "rumor"}]
    assert all(type(item) is dict for item in found)


def test_load_candidates_keeps_strings_yaml_would_misread(tmp_path):
    """The strict loader reads ``010`` as text and ``0.85`` as a float (ADR-0009)."""
    path = tmp_path / "c.yaml"
    path.write_text("- {id: 'evt:a', note: '010', confidence: 0.85, v: 010}\n", encoding="utf-8")
    (item,) = load_candidates(path)
    assert item["confidence"] == 0.85
    assert item["note"] == "010"
    assert item["v"] == "010"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "id: evt:a\n",
        "- evt:a\n",
        "- {id: a}\n- 3\n",
        "- {id: a, id: b}\n",
        "- {id: a}\n---\n- {id: b}\n",
        "- {id: [\n",
    ],
)
def test_load_candidates_rejects_a_bad_file(tmp_path, text):
    """An empty file, a non-list, a non-mapping item, a repeated key, two documents, bad YAML."""
    path = tmp_path / "c.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        load_candidates(path)


def test_load_candidates_rejects_bytes_that_are_not_utf8(tmp_path):
    """Invalid UTF-8 is a ``ValueError``."""
    path = tmp_path / "c.yaml"
    path.write_bytes(b"- {id: '\xff'}\n")
    with pytest.raises(ValueError):
        load_candidates(path)


# --- T2: US5 canonical ------------------------------------------------------------------------


def test_us5_a_clean_candidate_at_the_floor_is_written_canonical(vault):
    """0.85, exact mentions, no conflict: canonical, ids substituted, session filled, no queue."""
    candidate = cand(
        "evt:vance_visits",
        [("Lord Vance", "actor"), ("location:castle_marrow", "venue")],
        confidence=0.85,
        observations=[
            {
                "observer": "dm",
                "known_from_session": 20,
                "certainty": "certain",
                "projection": "Quiet.",
                "about": ["the  PALE chamberlain"],
            }
        ],
    )
    result = ingest_session(vault, 20, [candidate])
    assert result.canonical == ("evt:vance_visits",)
    assert result.quarantined == ()
    assert result.queued == ()
    assert result.written == (vault / "events" / "vance_visits.yaml",)
    written = read_event(vault, "vance_visits.yaml")
    assert written["status"] == "canonical"
    assert written["session_recorded"] == 20
    assert [i["entity"] for i in written["incidences"]] == [
        "npc:lord_vance",
        "location:castle_marrow",
    ]
    assert written["observations"][0]["about"] == ["npc:lord_vance"]
    assert queue_text(vault) is None
    conn = compile_vault(vault, vault.parent / "after.db")
    try:
        assert not [c for c in run_all_checks(conn) if c.severity == "quarantine"]
    finally:
        conn.close()
    assert [r.mention for r in result.resolutions] == [
        "Lord Vance",
        "location:castle_marrow",
        "the  PALE chamberlain",
    ]


def test_ingest_does_not_edit_the_callers_candidates(vault):
    """The candidate dicts are copied, never changed."""
    candidates = [cand("evt:n1", [("Lord Vance", "actor")])]
    before = copy.deepcopy(candidates)
    ingest_session(vault, 20, candidates)
    assert candidates == before


def test_an_empty_batch_writes_nothing_but_the_lock(vault):
    """No candidates: an empty result, the vault bytes unchanged, a lock file left behind."""
    before = snapshot(vault)
    result = ingest_session(vault, 20, [])
    assert result == ingest.IngestResult(20, (), (), (), (), (), ())
    assert snapshot(vault) == before
    assert [p.name for p in (vault / "quarantine").iterdir()] == ["ingest.lock"]


def test_the_vaults_own_database_is_never_touched(vault):
    """``lorevault.db`` is neither read nor written (D5)."""
    database = vault / "lorevault.db"
    database.write_bytes(b"not a database")
    stamp = database.stat().st_mtime_ns
    ingest_session(vault, 20, [cand("evt:n1")])
    assert database.read_bytes() == b"not a database"
    assert database.stat().st_mtime_ns == stamp


def test_run_all_checks_never_emits_the_ingest_namespace(vault):
    """R71: LV-ING-* comes only from ingest, never from the checks."""
    ingest_session(vault, 20, [cand("evt:n1", confidence=0.5), cand("evt:n2", kind="retraction")])
    conn = compile_vault(vault, vault.parent / "after.db")
    try:
        assert not [c for c in run_all_checks(conn) if c.rule_id.startswith("LV-ING")]
    finally:
        conn.close()


# --- T2: US6 quarantine causes ----------------------------------------------------------------


def test_us6_low_confidence_is_quarantined_and_queued(vault):
    """0.84 gives LV-CHK-006 naming the candidate."""
    result = ingest_session(vault, 20, [cand("evt:n1", confidence=0.84)])
    assert result.quarantined == ("evt:n1",)
    assert rules(result.queued) == [("LV-CHK-006", "evt:n1")]
    assert read_event(vault, "n1.yaml")["status"] == "quarantined"
    assert 'event_id: "evt:n1"' in queue_text(vault)
    assert_invariant(result)


def test_us6_an_unknown_mention_is_held_as_a_provisional_id(vault):
    """An unknown mention becomes a provisional id; LV-CHK-006 names the candidate."""
    result = ingest_session(vault, 20, [cand("evt:n1", [("Zorblax", "actor")])])
    held = _provisional_id("Zorblax")
    assert result.quarantined == ("evt:n1",)
    assert rules(result.queued) == [("LV-CHK-006", "evt:n1")]
    assert result.queued[0].entity_id == held
    assert read_event(vault, "n1.yaml")["incidences"] == [{"entity": held, "role": "actor"}]
    assert result.resolutions[0].method == "provisional"


def test_us6_an_appearance_after_death_is_quarantined(ghost_vault):
    """LV-CHK-001 in the delta holds the candidate."""
    world = {"calendar": "c", "start": 150}
    candidate = cand("evt:n1", [("npc:ghost", "actor")], world_time=world)
    result = ingest_session(ghost_vault, 20, [candidate])
    assert result.quarantined == ("evt:n1",)
    assert rules(result.queued) == [("LV-CHK-001", "evt:n1")]
    assert_invariant(result)


@pytest.mark.parametrize(
    ("mention", "world"),
    [
        ("npc:ghost", None),
        ("npc:ghost", {"calendar": "other", "start": 150}),
        ("npc:ghost2", {"calendar": "c", "start": 150}),
    ],
    ids=["no world time", "calendar without a reference point", "no reference point at all"],
)
def test_us6_rt02_an_uncheckable_citation_of_a_gone_entity_is_held(ghost_vault, mention, world):
    """Condition 5: LV-ING-002 when the citation cannot be checked against the death."""
    extra = {} if world is None else {"world_time": world}
    result = ingest_session(ghost_vault, 20, [cand("evt:n1", [(mention, "actor")], **extra)])
    assert result.quarantined == ("evt:n1",)
    assert result.queued == (
        Conflict(
            "LV-ING-002",
            "quarantine",
            "evt:n1",
            f"evt:n1 cites {mention} (deceased) without a world time it can be checked against",
            mention,
        ),
    )


def test_us6_an_exempt_role_gives_an_advisory_and_stays_canonical(ghost_vault):
    """A ``mentioned`` citation is not held by condition 5: LV-ING-004, not queued."""
    result = ingest_session(ghost_vault, 20, [cand("evt:n1", [("npc:ghost", "mentioned")])])
    assert result.canonical == ("evt:n1",)
    assert result.queued == ()
    assert result.advisories == (
        Conflict(
            "LV-ING-004",
            "info",
            "evt:n1",
            "evt:n1 cites npc:ghost (deceased) as mentioned; not checked against its death",
            "npc:ghost",
        ),
    )
    assert queue_text(ghost_vault) is None


def test_us6_an_exempt_kind_gives_an_advisory_and_stays_canonical(ghost_vault):
    """A rumor citing a gone entity in a real role is not held either."""
    candidate = cand("evt:n1", [("npc:ghost2", "actor")], kind="rumor")
    result = ingest_session(ghost_vault, 20, [candidate])
    assert result.canonical == ("evt:n1",)
    assert result.advisories == (
        Conflict(
            "LV-ING-004",
            "info",
            "evt:n1",
            "evt:n1 cites npc:ghost2 (deceased) as rumor; not checked against its death",
            "npc:ghost2",
        ),
    )


def test_us6_a_checkable_citation_is_not_held(ghost_vault):
    """World time on a calendar with a reference point, not after it, is canonical."""
    world = {"calendar": "c", "start": 90}
    result = ingest_session(
        ghost_vault, 20, [cand("evt:n1", [("npc:ghost", "actor")], world_time=world)]
    )
    assert result.canonical == ("evt:n1",)
    assert result.queued == ()


def test_us6_a_pre_existing_conflict_does_not_block_an_unrelated_candidate(tmp_path):
    """The delta gate: a quarantine conflict already in the vault is not the candidate's."""
    root = make_vault(
        tmp_path / "v",
        [entity("npc:a", "A")],
        [existing("evt:bad", confidence=0.5)],
    )
    conn = compile_vault(root, tmp_path / "before.db")
    try:
        assert [c.rule_id for c in run_all_checks(conn) if c.severity == "quarantine"]
    finally:
        conn.close()
    result = ingest_session(root, 20, [cand("evt:fine", [("npc:a", "actor")])])
    assert result.canonical == ("evt:fine",)
    assert result.queued == ()


def test_us6_a_warn_delta_of_a_canonical_candidate_is_an_advisory(vault):
    """Warn and info conflicts of a canonical candidate are returned, never queued."""
    observation = {
        "observer": "party",
        "known_from_session": 3,
        "certainty": "certain",
        "projection": "Something quiet.",
        "about": ["npc:lord_vance"],
    }
    result = ingest_session(vault, 20, [cand("evt:n1", [], observations=[observation])])
    assert result.canonical == ("evt:n1",)
    assert result.queued == ()
    assert [(c.rule_id, c.severity, c.event_id) for c in result.advisories] == [
        ("LV-CHK-005", "warn", "evt:n1")
    ]


def test_us6_the_reference_point_mirror_agrees_with_lv_chk_001(tmp_path):
    """ADR-0011: the private mirror's reference matches the world time LV-CHK-001 reports."""
    root = make_vault(
        tmp_path / "v",
        [entity("npc:g", "G", status="deceased")],
        [
            existing(
                "evt:d1",
                session=1,
                kind="state_change",
                world={"calendar": "c", "start": 100},
                incidences=[{"entity": "npc:g", "role": "subject"}],
            ),
            existing(
                "evt:d2",
                session=2,
                kind="state_change",
                world={"calendar": "c", "start": 120},
                incidences=[{"entity": "npc:g", "role": "subject"}],
            ),
            existing(
                "evt:d3",
                session=3,
                kind="state_change",
                world={"calendar": "c", "start": 500},
                incidences=[{"entity": "npc:g", "role": "mentioned"}],
            ),
            existing(
                "evt:late",
                session=4,
                world={"calendar": "c", "start": 130},
                incidences=[{"entity": "npc:g", "role": "actor"}],
            ),
        ],
    )
    conn = compile_vault(root, tmp_path / "x.db")
    try:
        points = ingest._reference_points(checks._load(conn))
        found = [c for c in run_all_checks(conn) if c.rule_id == "LV-CHK-001"]
    finally:
        conn.close()
    assert points == {"npc:g": {"c": 120}}
    assert [c.event_id for c in found] == ["evt:late"]
    assert "since world 120 on c" in found[0].summary


# --- T2: US7 retirements (Q1 = A, RT-10) ------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "extra", "detail"),
    [
        ("retraction", {}, "retraction"),
        ("amendment", {}, "amendment"),
        ("event", {"supersedes": "evt:duke_poisoned"}, "event, supersedes evt:duke_poisoned"),
        ("rumor", {"supersedes": "evt:harvest_feast"}, "rumor, supersedes evt:harvest_feast"),
    ],
)
def test_us7_a_retirement_is_held_under_lv_ing_001(vault, kind, extra, detail):
    """A retraction, an amendment, or any ``supersedes`` is held with exactly one entry."""
    result = ingest_session(vault, 20, [cand("evt:n1", kind=kind, confidence=0.95, **extra)])
    assert result.quarantined == ("evt:n1",)
    assert result.queued == (
        Conflict(
            "LV-ING-001",
            "quarantine",
            "evt:n1",
            f"evt:n1 retires canon or changes state ({detail}); held for DM review",
        ),
    )


def test_us7_a_retraction_of_a_same_batch_candidate_is_held_too(vault):
    """The earlier candidate stays canonical; the retraction of it is held."""
    first = cand("evt:n1", confidence=0.95)
    second = cand("evt:n2", kind="retraction", supersedes="evt:n1", confidence=0.95)
    result = ingest_session(vault, 20, [first, second])
    assert result.canonical == ("evt:n1",)
    assert result.quarantined == ("evt:n2",)
    assert rules(result.queued) == [("LV-ING-001", "evt:n2")]


# RT-10 / R72: the state_change rule lives in ingest._STATE_CHANGE_HELD. If TJ answers B, this
# test is the one to change with it.
def test_rt10_a_state_change_is_held_under_lv_ing_001(vault):
    """A death with world time, otherwise clean at 0.95, is held for the DM (R72)."""
    death = cand(
        "evt:vance_dies",
        [("npc:lord_vance", "victim")],
        kind="state_change",
        confidence=0.95,
        world_time={"calendar": "Marrow Reckoning", "start": 430},
    )
    result = ingest_session(vault, 20, [death])
    assert result.quarantined == ("evt:vance_dies",)
    assert result.queued == (
        Conflict(
            "LV-ING-001",
            "quarantine",
            "evt:vance_dies",
            "evt:vance_dies retires canon or changes state (state_change); held for DM review",
        ),
    )
    assert ingest._STATE_CHANGE_HELD is True


# --- T2: US9 batch order, RT-09 ----------------------------------------------------------------


@pytest.fixture
def ring_vault(tmp_path):
    """A unique item and two possible owners, for LV-CHK-003 overlaps."""
    return make_vault(
        tmp_path / "ring_vault",
        [entity("item:ring", "Ring", kind="item"), entity("npc:a", "A"), entity("npc:b", "B")],
    )


def _claim(event_id, owner):
    return cand(
        event_id,
        [(owner, "owner"), ("item:ring", "subject")],
        world_time={"calendar": "c", "start": 10},
        session_recorded=5,
    )


def test_us9_a_later_candidate_sees_an_earlier_one(ring_vault):
    """The LV-CHK-003 pair flips with the list order."""
    one, two = _claim("evt:x1", "npc:a"), _claim("evt:y1", "npc:b")
    result = ingest_session(ring_vault, 5, [one, two])
    assert (result.canonical, result.quarantined) == (("evt:x1",), ("evt:y1",))
    assert_invariant(result)


def test_us9_reversing_the_list_reverses_the_outcome(ring_vault):
    """RT-09 case (a): the conflict names the other edge, so LV-ING-003 names the held one."""
    one, two = _claim("evt:x1", "npc:a"), _claim("evt:y1", "npc:b")
    result = ingest_session(ring_vault, 5, [two, one])
    assert (result.canonical, result.quarantined) == (("evt:y1",), ("evt:x1",))
    held = [c for c in result.queued if c.event_id == "evt:x1"]
    assert held == [
        Conflict("LV-ING-003", "quarantine", "evt:x1", "evt:x1 held: conflict on evt:y1")
    ]
    assert_invariant(result)


def test_us9_a_supersedes_on_an_earlier_quarantined_candidate_does_not_dangle(vault):
    """The staged quarantined file is present, so no LV-CHK-002 'missing' for the later one."""
    earlier = cand("evt:a1", confidence=0.5)
    later = cand("evt:b1", supersedes="evt:a1", confidence=0.95)
    result = ingest_session(vault, 20, [earlier, later])
    assert result.quarantined == ("evt:a1", "evt:b1")
    assert "LV-CHK-002" not in {c.rule_id for c in result.queued}
    assert ("LV-ING-001", "evt:b1") in rules(result.queued)


def test_us9_without_the_earlier_candidate_the_supersedes_does_dangle(vault):
    """The control: the same candidate alone supersedes a missing id."""
    later = cand("evt:b1", supersedes="evt:a1", confidence=0.95)
    result = ingest_session(vault, 20, [later])
    assert ("LV-CHK-002", "evt:b1") in rules(result.queued)


def test_rt09_a_held_candidate_whose_conflict_names_an_existing_edge_is_still_queued(tmp_path):
    """Case (a) against the vault: 003 reports the newer edge, which is the existing one."""
    root = make_vault(
        tmp_path / "v",
        [entity("item:ring", "Ring", kind="item"), entity("npc:a", "A"), entity("npc:b", "B")],
        [
            existing(
                "evt:z_old",
                session=5,
                world={"calendar": "c", "start": 10},
                incidences=[
                    {"entity": "npc:a", "role": "owner"},
                    {"entity": "item:ring", "role": "subject"},
                ],
            )
        ],
    )
    result = ingest_session(root, 5, [_claim("evt:a_new", "npc:b")])
    assert result.quarantined == ("evt:a_new",)
    assert Conflict(
        "LV-ING-003", "quarantine", "evt:a_new", "evt:a_new held: conflict on evt:z_old"
    ) in result.queued


def test_rt09_a_candidate_superseded_by_an_existing_edge_is_held_by_confidence(tmp_path):
    """Case (b): LV-CHK-006 cannot fire for a non-live edge, so LV-ING-003 states the reason."""
    root = make_vault(
        tmp_path / "v",
        [entity("npc:a", "A")],
        [existing("evt:old_super", supersedes="evt:lowc")],
    )
    result = ingest_session(root, 5, [cand("evt:lowc", [("npc:a", "actor")], confidence=0.5)])
    assert result.quarantined == ("evt:lowc",)
    assert result.queued == (
        Conflict(
            "LV-ING-003", "quarantine", "evt:lowc", "evt:lowc held: confidence 0.5 below 0.85"
        ),
    )


def test_rt09_the_reason_list_names_a_provisional_mention_after_the_confidence(tmp_path):
    """The reasons are joined in the fixed order: confidence, then each provisional mention."""
    root = make_vault(
        tmp_path / "v",
        [entity("npc:a", "A")],
        [existing("evt:old_super", supersedes="evt:lowc")],
    )
    held = _provisional_id("Zorblax")
    candidate = cand("evt:lowc", [("npc:a", "actor"), ("Zorblax", "actor")], confidence=0.5)
    result = ingest_session(root, 5, [candidate])
    assert result.queued == (
        Conflict(
            "LV-ING-003",
            "quarantine",
            "evt:lowc",
            f"evt:lowc held: confidence 0.5 below 0.85; provisional mention {held}",
        ),
    )


# --- T3: US8 all-or-nothing -------------------------------------------------------------------

REJECTIONS = [
    ("status present", lambda: [cand("evt:n1", status="canonical")], ValueError),
    (
        "no provenance",
        lambda: [{k: v for k, v in cand("evt:n1").items() if k != "provenance"}],
        ValueError,
    ),
    (
        "confidence absent",
        lambda: [cand("evt:n1", provenance={"source_file": "s.md"})],
        ValueError,
    ),
    ("session mismatch", lambda: [cand("evt:n1", session_recorded=99)], ValueError),
    ("id in the vault", lambda: [cand("evt:duke_poisoned")], ValueError),
    ("id twice in the batch", lambda: [cand("evt:n1"), cand("evt:n1")], ValueError),
    ("same file name twice", lambda: [cand("evt:a:b"), cand("evt:a-b")], ValueError),
    ("file name case-folded", lambda: [cand("evt:Duke_Poisoned")], ValueError),
    ("provisional event id", lambda: [cand("provisional:n1")], ValueError),
    ("not an id", lambda: [cand("not an id")], ValueError),
    ("no id", lambda: [{k: v for k, v in cand("evt:n1").items() if k != "id"}], ValueError),
    ("empty mention", lambda: [cand("evt:n1", [("", "actor")])], ValueError),
    ("schema error", lambda: [cand("evt:n1", kind="bogus")], schema.SchemaError),
    ("unknown field", lambda: [cand("evt:n1", mood="grim")], schema.SchemaError),
    (
        "second candidate bad",
        lambda: [cand("evt:n1"), cand("evt:n2", kind="bogus")],
        schema.SchemaError,
    ),
    (
        "bad provisional mention",
        lambda: [cand("evt:n1", [("provisional:Not Valid!", "actor")])],
        schema.SchemaError,
    ),
]


@pytest.mark.parametrize(
    ("build", "error"), [(b, e) for _, b, e in REJECTIONS], ids=[n for n, _, _ in REJECTIONS]
)
def test_us8_a_rejected_batch_changes_nothing(vault, build, error):
    """Every bytes and mtime outside the lock is as it was."""
    before = snapshot(vault)
    with pytest.raises(error):
        ingest_session(vault, 20, build())
    assert snapshot(vault) == before
    assert queue_text(vault) is None


def test_us8_a_vault_that_does_not_compile_is_rejected_unchanged(vault):
    """A broken entity file fails the batch before any write."""
    (vault / "entities" / "broken.yaml").write_text("id: [\n", encoding="utf-8")
    before = snapshot(vault)
    with pytest.raises(schema.SchemaError):
        ingest_session(vault, 20, [cand("evt:n1")])
    assert snapshot(vault) == before


def test_us8_a_rejected_batch_leaves_only_the_lock_in_quarantine(vault):
    """D21: the lock file and the directory are the one exemption."""
    with pytest.raises(ValueError):
        ingest_session(vault, 20, [cand("evt:n1", status="canonical")])
    assert [p.name for p in (vault / "quarantine").iterdir()] == ["ingest.lock"]


@pytest.mark.parametrize(
    ("number", "candidates"),
    [
        (True, []),
        (-1, []),
        ("7", []),
        (7.0, []),
        (7, ()),
        (7, [3]),
        (7, "x"),
    ],
)
def test_us8_wrong_argument_types_are_a_type_error(vault, number, candidates):
    """session_num is an int (not a bool) of at least 0; candidates a list of dicts."""
    before = snapshot(vault)
    with pytest.raises(TypeError):
        ingest_session(vault, number, candidates)
    assert snapshot(vault) == before


def test_us8_a_missing_vault_is_not_created(tmp_path):
    """A path that does not exist raises and is not made."""
    with pytest.raises(FileNotFoundError):
        ingest_session(tmp_path / "nope", 1, [])
    assert not (tmp_path / "nope").exists()


def test_us8_a_write_failure_unlinks_the_files_this_call_created(vault, monkeypatch):
    """A failure on the third file removes the first two and re-raises (R77)."""
    before = snapshot(vault, directories=False)
    real = ingest._write_event
    done = []

    def flaky(path, text):
        if len(done) == 2:
            raise OSError("disk full")
        real(path, text)
        done.append(path)

    monkeypatch.setattr(ingest, "_write_event", flaky)
    batch = [cand("evt:n1"), cand("evt:n2"), cand("evt:n3")]
    with pytest.raises(OSError, match="disk full"):
        ingest_session(vault, 20, batch)
    assert len(done) == 2
    assert not any(path.exists() for path in done)
    assert snapshot(vault, directories=False) == before
    assert sorted(p.name for p in (vault / "events").iterdir()) == sorted(
        p.name for p in (SAMPLE_VAULT / "events").iterdir()
    )
    assert queue_text(vault) is None


def test_us8_a_queue_failure_unlinks_the_event_files(vault, monkeypatch):
    """The queue is written last; its failure removes every event file of the call."""
    before = snapshot(vault, directories=False)

    def boom(path, conflicts):
        raise RuntimeError("queue down")

    monkeypatch.setattr(checks, "append_quarantine_queue", boom)
    batch = [cand("evt:n1"), cand("evt:n2", confidence=0.5)]
    with pytest.raises(RuntimeError, match="queue down"):
        ingest_session(vault, 20, batch)
    assert snapshot(vault, directories=False) == before
    assert queue_text(vault) is None


def test_us8_an_existing_file_is_never_overwritten(vault, monkeypatch):
    """``O_EXCL``: a file that appears after validation is kept and the call fails."""
    target = vault / "events" / "n1.yaml"
    real = ingest._write_event

    def late(path, text):
        if path.name == "n1.yaml":
            target.write_text("someone else's file\n", encoding="utf-8")
        real(path, text)

    monkeypatch.setattr(ingest, "_write_event", late)
    with pytest.raises(FileExistsError):
        ingest_session(vault, 20, [cand("evt:n1")])
    assert target.read_text(encoding="utf-8") == "someone else's file\n"


def test_the_events_directory_is_made_and_removed_with_the_batch(tmp_path, monkeypatch):
    """A vault with no ``events/`` gets one on success; a failed call leaves none."""
    root = make_vault(tmp_path / "v", [entity("npc:a", "A")])
    (root / "events").rmdir()

    def boom(path, conflicts):
        raise RuntimeError("queue down")

    with monkeypatch.context() as patch:
        patch.setattr(checks, "append_quarantine_queue", boom)
        with pytest.raises(RuntimeError):
            ingest_session(root, 1, [cand("evt:n1", [("npc:a", "actor")])])
    assert not (root / "events").exists()
    ingest_session(root, 1, [cand("evt:n1", [("npc:a", "actor")])])
    assert (root / "events" / "n1.yaml").is_file()


# --- T4: US14 emission and determinism --------------------------------------------------------


def test_us14_two_copies_give_byte_identical_files(tmp_path, monkeypatch):
    """The same batch into two copies of one vault gives identical event and queue files."""
    fixed_clock(monkeypatch)
    batch = [
        cand("evt:n1", [("Lord Vance", "actor")], confidence=0.9),
        cand("evt:n2", [("Zorblax", "actor")], confidence=0.7),
        cand("evt:n3", kind="retraction"),
    ]
    outputs = []
    for label in ("one", "two"):
        copy_dir = tmp_path / label
        shutil.copytree(SAMPLE_VAULT, copy_dir)
        ingest_session(copy_dir, 20, copy.deepcopy(batch))
        files = {p.name: p.read_bytes() for p in sorted((copy_dir / "events").iterdir())}
        outputs.append((files, (copy_dir / "quarantine" / "queue.md").read_bytes()))
    assert outputs[0] == outputs[1]


def test_us14_keys_are_written_in_schema_order_and_status_is_always_there(vault):
    """The emitted file follows ``docs/schema.md``'s key order."""
    candidate = cand(
        "evt:n1",
        [("npc:lord_vance", "actor")],
        world_time={"end": 12, "start": 10, "calendar": "c"},
        supersedes=None,
        observations=[
            {
                "about": [],
                "projection": "p",
                "certainty": "certain",
                "known_from_session": 20,
                "observer": "dm",
            }
        ],
    )
    ingest_session(vault, 20, [candidate])
    record = read_event(vault, "n1.yaml")
    assert list(record) == [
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
    ]
    assert list(record["world_time"]) == ["calendar", "start", "end"]
    assert list(record["observations"][0]) == [
        "observer",
        "known_from_session",
        "certainty",
        "projection",
        "about",
    ]


MISREAD = [
    "no",
    "yes",
    "null",
    "2026-01-01",
    "010",
    "1_000",
    "0x1F",
    "*star",
    "& anchor",
    "\U0001f409 x",
]


@pytest.mark.parametrize("text", MISREAD)
def test_us14_strings_yaml_would_misread_round_trip(vault, text):
    """Each such string comes back as the same string, in every free-text place."""
    candidate = cand(
        "evt:n1",
        [("npc:lord_vance", text)],
        summary=text,
        observations=[
            {
                "observer": text,
                "known_from_session": 20,
                "certainty": text,
                "projection": text,
            }
        ],
    )
    ingest_session(vault, 20, [candidate])
    record = read_event(vault, "n1.yaml")
    assert record["summary"] == text
    assert record["incidences"] == [{"entity": "npc:lord_vance", "role": text}]
    parsed = schema.parse_event(record, "n1.yaml")
    assert parsed.observations[0].observer == text
    assert parsed.observations[0].projection == text
    conn = compile_vault(vault, vault.parent / "after.db")
    conn.close()


def test_us14_a_multiline_summary_round_trips(vault):
    """Newlines and quotes in a summary survive emission."""
    text = 'He said "no"\nthen left: #1'
    ingest_session(vault, 20, [cand("evt:n1", summary=text)])
    assert read_event(vault, "n1.yaml")["summary"] == text


def test_resolutions_are_one_per_distinct_mention_in_first_seen_order(vault):
    """A repeated mention is resolved once; the order is the batch's reading order."""
    batch = [
        cand("evt:n1", [("Lord Vance", "actor"), ("Zorblax", "actor")]),
        cand(
            "evt:n2",
            [("Zorblax", "actor"), ("Lord Vance", "witness"), ("pc:wren_ashgrove", "x")],
        ),
    ]
    result = ingest_session(vault, 20, batch)
    assert [r.mention for r in result.resolutions] == ["Lord Vance", "Zorblax", "pc:wren_ashgrove"]
    assert [r.method for r in result.resolutions] == ["name", "provisional", "id"]


def test_the_queue_gets_one_entry_per_held_candidate(vault):
    """Each quarantined candidate is named in the queue file."""
    batch = [cand("evt:n1", confidence=0.5), cand("evt:n2", kind="amendment")]
    result = ingest_session(vault, 20, batch)
    text = queue_text(vault)
    assert text.count("```yaml lorevault-queue") == len(result.queued) == 2
    assert 'event_id: "evt:n1"' in text and 'event_id: "evt:n2"' in text
    assert_invariant(result)


# --- git operations (T5-T7): every Git call runs in a throwaway repository under tmp_path -------

GIT = shutil.which("git")
requires_git = pytest.mark.skipif(GIT is None, reason="git is not installed")
_REAL_RUN = subprocess.run  # the unpatched function, captured at import
# The subcommands git_ops may run (mission v040 D19), and no others.
D19 = {"rev-parse", "status", "add", "diff", "commit", "revert", "merge-base", "cat-file", "log"}
_FORBIDDEN_SETUP = {"push", "fetch", "pull", "clone", "ls-remote", "submodule"}


def _under(path, root):
    path = os.path.realpath(path)
    return path == root or path.startswith(root + os.sep)


@pytest.fixture(scope="session", autouse=True)
def this_repository_is_untouched():
    """Read-only guard: this repository's HEAD and status are the same after the whole run."""
    if GIT is None:
        yield
        return
    root = str(ROOT)

    def snapshot_now():
        head = _REAL_RUN(
            [GIT, "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, check=False
        )
        status = _REAL_RUN(
            [GIT, "--no-optional-locks", "-C", root, "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=False,
        )
        return (head.returncode, head.stdout, status.returncode, status.stdout)

    before = snapshot_now()
    yield
    if before[0] == 0 and before[2] == 0:  # skip when this tree is not a repository
        assert snapshot_now() == before


@pytest.fixture(autouse=True)
def git_isolation(tmp_path, tmp_path_factory, monkeypatch):
    """Scrub Git's environment, point it at temp config, and record every ``subprocess.run`` call.

    The recorder asserts, on every call, that argv[0] is the git binary, that
    ``-c protocol.allow=never`` is present, that the ``-C`` directory is under ``tmp_path`` and
    that the subcommand is one of D19. After the test, every repository it made has no remote.
    """
    state = types.SimpleNamespace(calls=[], repos=[], root=os.path.realpath(tmp_path))
    if GIT is None:
        yield state
        return
    for name in [n for n in os.environ if n.startswith("GIT_")]:
        monkeypatch.delenv(name)
    config_dir = tmp_path_factory.mktemp("gitconfig")
    config = config_dir / "gitconfig"
    config.write_text(
        "[user]\n\tname = Test Keeper\n\temail = keeper@example.invalid\n"
        "[commit]\n\tgpgsign = false\n[init]\n\tdefaultBranch = main\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", os.path.realpath(tmp_path.parent))
    monkeypatch.setenv("HOME", str(tmp_path_factory.mktemp("home")))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg")))

    def recorder(argv, *args, **kwargs):
        argv = list(argv)
        assert argv[0] == GIT
        assert argv[1:3] == ["-c", "protocol.allow=never"]
        at = argv.index("-C")
        assert _under(argv[at + 1], state.root), argv
        assert argv[at + 2] in D19, argv
        state.calls.append(argv)
        return _REAL_RUN(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", recorder)
    yield state
    for repo in state.repos:
        if Path(repo).exists():
            assert git(repo, "remote", root=state.root).strip() == ""


def git(repo, *args, check=True, root=None):
    """Run a setup or inspection command in a test repository (never through ``git_ops``)."""
    assert args[0] not in _FORBIDDEN_SETUP
    assert args[0] != "remote" or args == ("remote",)
    root = root or os.path.realpath(Path(repo).parent)
    assert _under(repo, root)
    done = _REAL_RUN(
        [GIT, "-c", "protocol.allow=never", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=120,
        check=False,
    )
    if check:
        assert done.returncode == 0, (args, done.stderr)
    return done.stdout


def make_repo(isolation, tmp_path, name="repo", seed=True, vault="vault"):
    """A new repository under ``tmp_path``; ``vault`` ("" = the top level) holds a committed
    ``events/old.yaml`` and ``quarantine/queue.md`` when ``seed`` is true.
    Returns ``(repo, vault)``."""
    repo = tmp_path / name
    repo.mkdir()
    isolation.repos.append(repo)
    git(repo, "init", "-q", root=isolation.root)
    vault_dir = repo / vault if vault else repo
    (vault_dir / "events").mkdir(parents=True)
    (vault_dir / "quarantine").mkdir()
    if seed:
        (vault_dir / "events" / "old.yaml").write_text("id: evt:old\n", encoding="utf-8")
        (vault_dir / "quarantine" / "queue.md").write_text("a\nb\nc\n", encoding="utf-8")
        (repo / ".gitignore").write_text("ig.yaml\n", encoding="utf-8")
        git(repo, "add", "--", ".", root=isolation.root)
        git(repo, "commit", "-q", "-m", "seed", root=isolation.root)
    return repo, vault_dir


def write_event(vault_dir, name):
    (vault_dir / "events" / name).write_text(f"id: evt:{name}\n", encoding="utf-8")


def head(repo):
    return git(repo, "rev-parse", "HEAD").strip()


def staged(repo):
    return git(repo, "diff", "--cached", "--name-only").split()


@requires_git
def test_us10_commit_session_commits_only_the_sessions_paths(git_isolation, tmp_path):
    """Handoff acceptance 2: one scoped commit, exact message, a 40-hex sha equal to HEAD."""
    repo, vault = make_repo(git_isolation, tmp_path)
    (repo / "notes.md").write_text("dm notes\n", encoding="utf-8")
    git(repo, "add", "--", "notes.md")
    write_event(vault, "a.yaml")
    write_event(vault, "b.yaml")
    (vault / "quarantine" / "queue.md").write_text("a\nB\nc\n", encoding="utf-8")
    sha = commit_session(vault, 7, 1, 1)
    assert re.fullmatch(r"[0-9a-f]{40}", sha)
    assert sha == head(repo)
    assert (
        git(repo, "log", "-1", "--format=%s").strip()
        == "lore-keeper: ingest session 007 (1 canonical, 1 quarantined)"
    )
    changed = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").split()
    assert sorted(changed) == [
        "vault/events/a.yaml",
        "vault/events/b.yaml",
        "vault/quarantine/queue.md",
    ]
    assert staged(repo) == ["notes.md"]  # the DM's staged file was not swept in
    assert git_isolation.calls  # the recorder saw every call


@requires_git
def test_us10_a_new_queue_file_and_events_commit(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path, seed=False)
    write_event(vault, "a.yaml")
    (vault / "quarantine" / "queue.md").write_text("q\n", encoding="utf-8")
    commit_session(vault, 1, 1, 0)
    changed = git(
        repo, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", "HEAD"
    ).split()
    assert sorted(changed) == ["vault/events/a.yaml", "vault/quarantine/queue.md"]


def _case_nothing(repo, vault):
    return (1, 0)


def _case_count_mismatch(repo, vault):
    write_event(vault, "new.yaml")
    return (1, 1)


def _case_modified_event(repo, vault):
    (vault / "events" / "old.yaml").write_text("id: changed\n", encoding="utf-8")
    write_event(vault, "new.yaml")
    return (1, 0)


def _case_deleted_event(repo, vault):
    (vault / "events" / "old.yaml").unlink()
    write_event(vault, "new.yaml")
    return (1, 0)


def _case_staged_event(repo, vault):
    (vault / "events" / "old.yaml").write_text("id: changed\n", encoding="utf-8")
    git(repo, "add", "--", "vault/events/old.yaml")
    write_event(vault, "new.yaml")
    return (1, 0)


def _case_renamed_event(repo, vault):
    git(repo, "mv", "vault/events/old.yaml", "vault/events/moved.yaml")
    write_event(vault, "new.yaml")
    return (1, 0)


def _case_ignored(repo, vault):
    write_event(vault, "new.yaml")
    write_event(vault, "ig.yaml")
    return (1, 0)


def _case_nested(repo, vault):
    (vault / "events" / "sub").mkdir()
    (vault / "events" / "sub" / "x.yaml").write_text("id: x\n", encoding="utf-8")
    return (1, 0)


def _case_not_yaml(repo, vault):
    write_event(vault, "new.yaml")
    (vault / "events" / "readme.txt").write_text("x\n", encoding="utf-8")
    return (1, 0)


def _case_queue_staged(repo, vault):
    (vault / "quarantine" / "queue.md").write_text("a\nB\nc\n", encoding="utf-8")
    git(repo, "add", "--", "vault/quarantine/queue.md")
    write_event(vault, "new.yaml")
    return (1, 0)


@requires_git
@pytest.mark.parametrize(
    "case",
    [
        _case_nothing,
        _case_count_mismatch,
        _case_modified_event,
        _case_deleted_event,
        _case_staged_event,
        _case_renamed_event,
        _case_ignored,
        _case_nested,
        _case_not_yaml,
        _case_queue_staged,
    ],
)
def test_us10_each_refusal_raises_and_stages_nothing(case, git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    canonical, quarantined = case(repo, vault)
    index_before, head_before = staged(repo), head(repo)
    with pytest.raises(GitError):
        commit_session(vault, 3, canonical, quarantined)
    assert staged(repo) == index_before
    assert head(repo) == head_before


@requires_git
@pytest.mark.parametrize(
    ("args", "error"),
    [
        ((True, 0, 0), TypeError),
        (("7", 0, 0), TypeError),
        ((7, 1.0, 0), TypeError),
        ((7, 0, True), TypeError),
        ((-1, 0, 0), ValueError),
        ((7, -1, 0), ValueError),
        ((7, 0, -1), ValueError),
    ],
)
def test_us10_argument_checks_come_before_any_git_call(args, error, git_isolation, tmp_path):
    with pytest.raises(error):
        commit_session(tmp_path, *args)
    assert git_isolation.calls == []


@requires_git
def test_us10_outside_a_work_tree_is_a_git_error(git_isolation, tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(GitError) as caught:
        dirty_paths(plain)
    assert caught.value.returncode == 128
    assert caught.value.argv[0] == GIT
    assert caught.value.stderr


@requires_git
def test_us10_missing_git_is_a_git_error(git_isolation, tmp_path, monkeypatch):
    monkeypatch.setattr(git_ops.shutil, "which", lambda name: None)
    with pytest.raises(GitError):
        dirty_paths(tmp_path)


@requires_git
def test_us10_an_unborn_head_commits(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path, seed=False)
    write_event(vault, "a.yaml")
    assert dirty_paths(vault) == ["events/a.yaml"]
    sha = commit_session(vault, 1, 1, 0)
    assert sha == head(repo)
    assert ingested_sessions(vault) == [(1, sha)]


@requires_git
def test_us10_a_vault_at_the_top_level_commits(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path, vault="")
    write_event(vault, "a.yaml")
    (vault / "quarantine" / "queue.md").write_text("a\nB\nc\n", encoding="utf-8")
    assert dirty_paths(vault) == ["events/a.yaml", "quarantine/queue.md"]
    commit_session(vault, 2, 1, 0)
    changed = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").split()
    assert sorted(changed) == ["events/a.yaml", "quarantine/queue.md"]


@requires_git
def test_us10_a_symlinked_vault_dir_commits(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    link = tmp_path / "link"
    link.symlink_to(vault)
    write_event(vault, "a.yaml")
    assert dirty_paths(link) == ["events/a.yaml"]
    sha = commit_session(link, 4, 1, 0)
    assert sha == head(repo)
    assert ingested_sessions(link) == [(4, sha)]


@requires_git
def test_us12_a_git_dir_elsewhere_still_commits_into_the_vaults_repo(
    git_isolation, tmp_path, monkeypatch
):
    repo, vault = make_repo(git_isolation, tmp_path)
    other, _other_vault = make_repo(git_isolation, tmp_path, name="other")
    other_head, repo_head = head(other), head(repo)
    write_event(vault, "a.yaml")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other / ".git" / "index"))
    sha = commit_session(vault, 5, 1, 0)
    monkeypatch.delenv("GIT_DIR")
    monkeypatch.delenv("GIT_WORK_TREE")
    monkeypatch.delenv("GIT_INDEX_FILE")
    assert head(repo) == sha != repo_head
    assert head(other) == other_head


def _install_hook(repo, script):
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text(script, encoding="utf-8")
    hook.chmod(0o755)


@requires_git
def test_a_rejecting_pre_commit_hook_is_a_git_error(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    _install_hook(repo, "#!/bin/sh\necho no >&2\nexit 1\n")
    write_event(vault, "a.yaml")
    before = head(repo)
    with pytest.raises(GitError) as caught:
        commit_session(vault, 1, 1, 0)
    assert caught.value.returncode == 1
    assert head(repo) == before


@requires_git
def test_a_timeout_is_a_git_error(git_isolation, tmp_path, monkeypatch):
    repo, vault = make_repo(git_isolation, tmp_path)
    _install_hook(repo, "#!/bin/sh\nsleep 2\n")
    write_event(vault, "a.yaml")
    monkeypatch.setattr(git_ops, "_TIMEOUT", 0.5)
    before = head(repo)
    with pytest.raises(GitError) as caught:
        commit_session(vault, 1, 1, 0)
    assert caught.value.returncode is None
    assert "timed out" in caught.value.stderr
    assert head(repo) == before


def session(repo, vault, number, name, queue=None):
    """Ingest-commit one session: a new event file (and an optional queue edit)."""
    write_event(vault, name)
    if queue is not None:
        (vault / "quarantine" / "queue.md").write_text(queue, encoding="utf-8")
    return commit_session(vault, number, 1, 0)


@requires_git
def test_us11_rollback_reverts_the_newest_session_and_keeps_history(git_isolation, tmp_path):
    """Handoff acceptance 3, and sessions 7 and 8 roll back only newest first."""
    repo, vault = make_repo(git_isolation, tmp_path)
    sha7 = session(repo, vault, 7, "e7.yaml")
    sha8 = session(repo, vault, 8, "e8.yaml")
    assert ingested_sessions(vault) == [(8, sha8), (7, sha7)]
    state = (head(repo), git(repo, "status", "--porcelain"))
    with pytest.raises(GitError, match="008"):
        rollback_session(vault, sha7)
    assert (head(repo), git(repo, "status", "--porcelain")) == state
    commits_before = int(git(repo, "rev-list", "--count", "HEAD"))
    rollback_session(vault, sha8[:10])  # an abbreviated sha resolves to the full one
    assert int(git(repo, "rev-list", "--count", "HEAD")) == commits_before + 1
    git(repo, "merge-base", "--is-ancestor", sha8, "HEAD")  # history kept
    assert not (vault / "events" / "e8.yaml").exists()
    assert (vault / "events" / "e7.yaml").exists()
    assert ingested_sessions(vault) == [(7, sha7)]
    rollback_session(vault, sha7)
    assert not (vault / "events" / "e7.yaml").exists()
    assert ingested_sessions(vault) == []
    assert git(repo, "status", "--porcelain").strip() == ""


@requires_git
def test_us11_ingested_sessions_ignores_other_commits_and_other_paths(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    assert ingested_sessions(vault) == []
    (repo / "notes.md").write_text("n\n", encoding="utf-8")
    git(repo, "add", "--", "notes.md")
    git(repo, "commit", "-q", "-m", "lore-keeper: ingest session 001 (1 canonical, 0 quarantined)")
    (vault / "events" / "old.yaml").write_text("id: edited\n", encoding="utf-8")
    git(repo, "add", "--", "vault/events/old.yaml")
    git(repo, "commit", "-q", "-m", "a DM edit")
    assert ingested_sessions(vault) == []  # the lookalike touched no vault path


def _unchanged(repo, action):
    """Run ``action``, expect a ``GitError``; HEAD, index and tree stay as before."""
    state = (head(repo), git(repo, "status", "--porcelain"), staged(repo))
    with pytest.raises(GitError):
        action()
    assert (head(repo), git(repo, "status", "--porcelain"), staged(repo)) == state


@requires_git
@pytest.mark.parametrize("bad", ["", "abc", "xyz123", "not a sha", "0" * 65, "deadbeef" * 5])
def test_us11_a_bad_or_unknown_sha_is_refused(bad, git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    session(repo, vault, 1, "e1.yaml")
    _unchanged(repo, lambda: rollback_session(vault, bad))


@requires_git
def test_us11_a_non_string_sha_is_a_type_error(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    with pytest.raises(TypeError):
        rollback_session(vault, 1234)


@requires_git
def test_us11_a_root_commit_and_a_foreign_subject_are_refused(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    root_sha = git(repo, "rev-list", "--max-parents=0", "HEAD").strip()
    _unchanged(repo, lambda: rollback_session(vault, root_sha))  # no parent
    write_event(vault, "e1.yaml")
    git(repo, "add", "--", "vault/events/e1.yaml")
    git(repo, "commit", "-q", "-m", "a DM commit")
    dm_sha = head(repo)
    _unchanged(repo, lambda: rollback_session(vault, dm_sha))  # subject


@requires_git
def test_us11_a_commit_touching_other_paths_is_refused(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    write_event(vault, "e1.yaml")
    (repo / "notes.md").write_text("n\n", encoding="utf-8")
    git(repo, "add", "--", "vault/events/e1.yaml", "notes.md")
    git(repo, "commit", "-q", "-m", "lore-keeper: ingest session 001 (1 canonical, 0 quarantined)")
    sha = head(repo)
    _unchanged(repo, lambda: rollback_session(vault, sha))


@requires_git
def test_us11_a_commit_that_is_not_an_ancestor_is_refused(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    git(repo, "checkout", "-q", "-b", "side")
    sha = session(repo, vault, 1, "e1.yaml")
    git(repo, "checkout", "-q", "main")
    _unchanged(repo, lambda: rollback_session(vault, sha))


@requires_git
def test_us11_a_merge_commit_is_refused(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    git(repo, "checkout", "-q", "-b", "side")
    (repo / "side.md").write_text("s\n", encoding="utf-8")
    git(repo, "add", "--", "side.md")
    git(repo, "commit", "-q", "-m", "side")
    git(repo, "checkout", "-q", "main")
    subject = "lore-keeper: ingest session 001 (0 canonical, 0 quarantined)"
    git(repo, "merge", "-q", "--no-ff", "-m", subject, "side")
    sha = head(repo)
    _unchanged(repo, lambda: rollback_session(vault, sha))


@requires_git
def test_us11_a_session_of_another_vault_is_refused(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    other = repo / "other"
    (other / "events").mkdir(parents=True)
    (other / "quarantine").mkdir()
    sha = session(repo, other, 1, "e1.yaml")
    _unchanged(repo, lambda: rollback_session(vault, sha))
    assert ingested_sessions(vault) == []
    assert ingested_sessions(other) == [(1, sha)]


@requires_git
def test_us11_a_reverted_session_cannot_be_rolled_back_again(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    sha = session(repo, vault, 1, "e1.yaml")
    rollback_session(vault, sha)
    _unchanged(repo, lambda: rollback_session(vault, sha))


@requires_git
def test_us11_a_dirty_index_is_refused(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    sha = session(repo, vault, 1, "e1.yaml")
    (repo / "notes.md").write_text("n\n", encoding="utf-8")
    git(repo, "add", "--", "notes.md")
    _unchanged(repo, lambda: rollback_session(vault, sha))


@requires_git
def test_us11_a_conflicting_revert_is_aborted(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    sha = session(repo, vault, 8, "e8.yaml", queue="a\nB8\nc\n")
    (vault / "quarantine" / "queue.md").write_text("a\nB9\nc\n", encoding="utf-8")
    git(repo, "add", "--", "vault/quarantine/queue.md")
    git(repo, "commit", "-q", "-m", "a DM edit")
    before = head(repo)
    with pytest.raises(GitError):
        rollback_session(vault, sha)
    assert head(repo) == before
    assert git(repo, "status", "--porcelain").strip() == ""
    assert git(repo, "rev-parse", "-q", "--verify", "REVERT_HEAD", check=False) == ""
    assert (vault / "events" / "e8.yaml").exists()


@requires_git
def test_us11_the_session_number_is_read_from_the_subject(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    sha = session(repo, vault, 1234, "e1.yaml")
    assert ingested_sessions(vault) == [(1234, sha)]


@requires_git
def test_dirty_paths_lists_only_the_vaults_event_and_queue_paths_sorted(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    assert dirty_paths(vault) == []
    (repo / "notes.md").write_text("n\n", encoding="utf-8")  # outside the vault: not listed
    (vault / "quarantine" / "ingest.lock").write_text("", encoding="utf-8")  # a lock: not listed
    assert dirty_paths(vault) == []
    write_event(vault, "z.yaml")
    (vault / "events" / "old.yaml").write_text("id: changed\n", encoding="utf-8")
    (vault / "quarantine" / "queue.md").write_text("changed\n", encoding="utf-8")
    git(repo, "add", "--", "vault/events/z.yaml")
    assert dirty_paths(vault) == ["events/old.yaml", "events/z.yaml", "quarantine/queue.md"]


@requires_git
def test_us12_the_recorder_saw_only_d19_subcommands_and_no_remote_exists(git_isolation, tmp_path):
    repo, vault = make_repo(git_isolation, tmp_path)
    sha = session(repo, vault, 1, "e1.yaml")
    dirty_paths(vault)
    rollback_session(vault, sha)
    seen = {call[call.index("-C") + 2] for call in git_isolation.calls}
    assert seen <= D19
    assert {"rev-parse", "status", "add", "commit", "log", "revert"} <= seen
    assert all("--literal-pathspecs" in call for call in git_isolation.calls)
    assert git(repo, "remote").strip() == ""


@requires_git
def test_us12_the_isolation_fixture_scrubbed_the_environment(git_isolation):
    assert {n for n in os.environ if n.startswith("GIT_")} == {
        "GIT_CONFIG_GLOBAL",
        "GIT_CONFIG_NOSYSTEM",
        "GIT_CEILING_DIRECTORIES",
    }
    assert os.environ["GIT_CONFIG_NOSYSTEM"] == "1"
    assert os.path.realpath(os.environ["GIT_CEILING_DIRECTORIES"]) == os.path.dirname(
        git_isolation.root
    )


GIT_OPS_SOURCE = ROOT / "src" / "lorevault" / "git_ops.py"
_BANNED_SUBPROCESS = {"Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"}
_BANNED_STRINGS = {
    "--no-verify",
    "--no-gpg-sign",
    "--amend",
    "--force",
    "push",
    "fetch",
    "pull",
    "clone",
    "reset",
    "rebase",
    "update-ref",
}


def _scan(source, strings=True):
    """Return ``(imports, run_calls, banned)`` for a module's source (T7)."""
    tree = ast.parse(source)
    imports, run_calls, banned = [], [], []
    parents = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports += [(a.name, None) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            imports.append((node.module or "", [a.name for a in node.names]))
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            owner, attr = node.value.id, node.attr
            if owner == "subprocess" and attr == "run":
                scope = node
                while scope in parents and not isinstance(scope, ast.FunctionDef):
                    scope = parents[scope]
                run_calls.append(getattr(scope, "name", None))
            elif owner == "subprocess" and attr in _BANNED_SUBPROCESS:
                banned.append(f"subprocess.{attr}")
            elif owner == "os" and re.fullmatch(r"system|popen|exec.*|spawn.*|posix_spawn.*", attr):
                banned.append(f"os.{attr}")
        elif isinstance(node, ast.keyword) and node.arg == "shell":
            banned.append("shell=")
        elif strings and isinstance(node, ast.Constant) and node.value in _BANNED_STRINGS:
            banned.append(repr(node.value))
    return imports, run_calls, banned


def test_us12_git_ops_has_one_launch_point_and_no_banned_call():
    imports, run_calls, banned = _scan(GIT_OPS_SOURCE.read_text(encoding="utf-8"))
    assert sorted(name for name, names in imports if names is None) == [
        "os",
        "re",
        "shutil",
        "subprocess",
    ]
    assert [(m, n) for m, n in imports if n is not None] == [("pathlib", ["Path"])]
    assert run_calls == ["_run"]  # exactly one subprocess.run, inside _run
    assert banned == []


def test_us12_neither_module_uses_a_second_launch_path():
    _imports, _run_calls, banned = _scan(INGEST_SOURCE.read_text(encoding="utf-8"), strings=False)
    assert banned == []
    assert all(name != "pty" for name, _ in _scan(GIT_OPS_SOURCE.read_text(encoding="utf-8"))[0])


def test_us12_the_scan_catches_what_it_bans():
    """The scanner is not vacuous: it flags each banned form."""
    sample = (
        "import subprocess, os\nimport pty\n"
        "subprocess.run(['git'], shell=True)\nsubprocess.Popen(['git'])\nos.system('x')\n"
        "x = '--no-verify'\n"
    )
    imports, run_calls, banned = _scan(sample)
    assert run_calls == [None]
    assert {"shell=", "subprocess.Popen", "os.system", "'--no-verify'"} <= set(banned)
    assert ("pty", None) in imports


# --- T8: the lore-keeper skill's structure (US13) ---------------------------------------------

SKILL = ROOT / "skills" / "lore-keeper" / "SKILL.md"
SECTIONS = (
    "## 1. Purpose and limits",
    "## 2. Preflight",
    "## 3. Extraction",
    "## 4. Confidence rubric",
    "## 5. Run",
    "## 6. Report to the DM",
)
# Every public name the skill may call from the library; each must be imported where it is used.
SKILL_NAMES = {
    "commit_session",
    "dirty_paths",
    "ingested_sessions",
    "rollback_session",
    "ingest_session",
    "load_candidates",
    "run_all_checks",
    "compile_vault",
}
RAW_GIT = re.compile(
    r"\bgit\s+(add|commit|push|pull|fetch|reset|checkout|switch|restore|revert|rm|stash|rebase"
    r"|merge|tag|remote|config|clean|init|clone|cherry-pick|apply|am)\b"
)


def skill_text():
    """The skill file's text."""
    return SKILL.read_text(encoding="utf-8")


def fenced(text, language):
    """The bodies of every fenced block of ``language`` in ``text``."""
    return re.findall(rf"^```{language}\n(.*?)^```$", text, flags=re.DOTALL | re.MULTILINE)


def test_us13_the_frontmatter_names_the_skill_and_has_one_paragraph_of_description():
    """US13: `name: lore-keeper` and a one-paragraph description naming the trigger."""
    text = skill_text()
    assert text.startswith("---\n")
    head = text.split("\n---\n", 1)[0][4:]
    meta = yaml.safe_load(head)
    assert set(meta) == {"name", "description"}
    assert meta["name"] == "lore-keeper"
    assert isinstance(meta["description"], str) and meta["description"].strip()
    assert "\n\n" not in meta["description"].strip()
    assert "after a table session" in meta["description"]
    assert "session log" in meta["description"]


def test_us13_the_six_sections_are_there_in_order():
    """US13: the six mission 5.6 sections, in order, and no other level-two heading."""
    text = skill_text()
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert tuple(headings) == SECTIONS


def test_us13_every_python_snippet_parses_and_every_import_resolves():
    """US13: each snippet parses; each `lorevault` name it uses exists and is imported there."""
    blocks = fenced(skill_text(), "python")
    assert len(blocks) >= 3
    called_anywhere = set()
    for source in blocks:
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("lorevault"):
                module = __import__(node.module, fromlist=["_"])
                for alias in node.names:
                    assert hasattr(module, alias.name), f"{node.module} has no {alias.name}"
                    imported.add(alias.asname or alias.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] != "subprocess"
        used = {
            n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in SKILL_NAMES
        }
        assert used <= imported, f"used but not imported: {sorted(used - imported)}"
        called_anywhere |= used
    assert called_anywhere == SKILL_NAMES


def test_us13_the_skill_runs_the_preflight_the_run_and_the_undo_in_the_mission_order():
    """US13: preflight, then load, ingest and commit; the undo is newest first, then recompile."""
    text = skill_text()
    assert "dirty_paths(vault) == []" in text
    assert "not in [number for number, _sha in ingested_sessions(vault)]" in text
    assert text.index("load_candidates(") < text.index("ingest_session(vault")
    assert text.index("ingest_session(vault") < text.index("commit_session(vault")
    assert "if result.canonical or result.quarantined:" in text
    undo = text[text.index("rollback_session(vault, sha)") :]
    assert undo.index("compile_vault(") < undo.index("run_all_checks(")
    assert "ingested_sessions(vault)[0]" in text  # newest first


def test_us13_no_forbidden_string_anywhere_in_the_skill():
    """US13: no raw git command, no skipped hook flag, no push or subprocess in any snippet."""
    text = skill_text()
    assert "--no-verify" not in text
    assert RAW_GIT.search(text) is None
    for source in fenced(text, "python") + fenced(text, "yaml"):
        for banned in ("push", "subprocess", "os.system", "shell=", "--no-verify", "git "):
            assert banned not in source, banned


def test_us13_the_skill_states_the_limits_and_the_extraction_rules():
    """US13: the limits, the one-mention rule and the report items are in the text."""
    text = skill_text()
    for phrase in (
        "never** set `status`",
        "never** run `git` yourself",
        "You never push",
        "never skip the commit hooks",
        "world_time` on **every** event that cites a character",
        "never use an exempt role",
        "Never invent an id",
        "never replace a name with an id you guessed",
        "One mention per entity, per role, per event",
        "reject the whole batch",
        "kind: state_change",
        "LV-ING-001",
        "LV-ING-004",
        "Anything under `0.85` is held for the DM",
        "Only the newest session can be rolled back",
        "Add `<mention>` to the aliases of `<id>`?",
        "update the entity's status if it left play",
    ):
        assert phrase in text, phrase
    # The candidate example in the skill never carries a status.
    for block in fenced(text, "yaml"):
        for item in yaml.safe_load(block):
            assert "status" not in item


# --- T9: the worked example against the sample vault (US15) -----------------------------------

EXAMPLE = ROOT / "tests" / "fixtures" / "ingest"
EXAMPLE_LOG = EXAMPLE / "session-009.md"
EXAMPLE_CANDIDATES = EXAMPLE / "session-009.candidates.yaml"
EXAMPLE_ORDER = (
    "evt:ledger_found",
    "evt:wren_confronts_vance",
    "evt:duke_remembered",
    "evt:duke_at_the_gate",
    "evt:duke_speaks_in_crypt",
    "evt:corvin_offers_passage",
    "evt:vance_flees",
)


def queue_rows(result):
    """The queued conflicts as (rule, severity, event, entity, summary), in queue order."""
    return [(c.rule_id, c.severity, c.event_id, c.entity_id, c.summary) for c in result.queued]


def statuses(vault_dir):
    """Each example event's written status, by event id."""
    return {
        event_id: read_event(vault_dir, ingest._event_filename(event_id))["status"]
        for event_id in EXAMPLE_ORDER
    }


def test_us15_the_example_candidates_are_the_files_and_carry_no_status():
    """US15: the candidate file is the example, with short forms as written and no status."""
    candidates = load_candidates(EXAMPLE_CANDIDATES)
    assert tuple(c["id"] for c in candidates) == EXAMPLE_ORDER
    assert all("status" not in c and "session_recorded" not in c for c in candidates)
    log = EXAMPLE_LOG.read_text(encoding="utf-8")
    for candidate in candidates:
        low, high = candidate["provenance"]["line_range"]
        assert candidate["provenance"]["source_file"] == EXAMPLE_LOG.name
        assert 1 <= low <= high <= len(log.splitlines())
    # The short forms are written as the log writes them, never as ids.
    mentions = {i["entity"] for c in candidates for i in c["incidences"]}
    assert {"Wren", "Duke Aldric", "The Pale Chamberlain", "Brother Corvin"} <= mentions
    assert not [m for m in mentions if ":" in m]
    # No role is repeated for one mention in one event (the skill's one-mention rule).
    for candidate in candidates:
        pairs = [(i["entity"], i["role"]) for i in candidate["incidences"]]
        assert len(pairs) == len(set(pairs))


def test_us15_the_worked_example_is_held_more_often_than_it_is_filed(vault):
    """T9: two of seven are canonical; every other one is held, each for the rule named here."""
    result = ingest_session(vault, 9, load_candidates(EXAMPLE_CANDIDATES))
    wren = _provisional_id("Wren")
    duke = _provisional_id("Duke Aldric")
    corvin = _provisional_id("Brother Corvin")

    assert result.canonical == ("evt:ledger_found", "evt:duke_remembered")
    assert result.quarantined == (
        "evt:wren_confronts_vance",
        "evt:duke_at_the_gate",
        "evt:duke_speaks_in_crypt",
        "evt:corvin_offers_passage",
        "evt:vance_flees",
    )
    assert statuses(vault) == {
        "evt:ledger_found": "canonical",
        "evt:wren_confronts_vance": "quarantined",
        "evt:duke_remembered": "canonical",
        "evt:duke_at_the_gate": "quarantined",
        "evt:duke_speaks_in_crypt": "quarantined",
        "evt:corvin_offers_passage": "quarantined",
        "evt:vance_flees": "quarantined",
    }
    assert (len(result.canonical), len(result.canonical) + len(result.quarantined)) == (2, 7)
    assert_invariant(result)

    # Queue order is (rule, event, entity, summary). Each entry, with the rule behind it:
    #  - LV-CHK-006: a provisional mention (Wren, Duke Aldric, Brother Corvin) or confidence 0.8;
    #  - LV-ING-001: a state_change is always held for the DM (R72);
    #  - LV-ING-002: the deceased duke in a speaking role, with no state_change to check against.
    assert queue_rows(result) == [
        (
            "LV-CHK-006",
            "quarantine",
            "evt:corvin_offers_passage",
            corvin,
            f"evt:corvin_offers_passage references provisional entity {corvin}",
        ),
        (
            "LV-CHK-006",
            "quarantine",
            "evt:duke_at_the_gate",
            None,
            "evt:duke_at_the_gate confidence 0.8 is below 0.85",
        ),
        (
            "LV-CHK-006",
            "quarantine",
            "evt:duke_at_the_gate",
            duke,
            f"evt:duke_at_the_gate references provisional entity {duke}",
        ),
        (
            "LV-CHK-006",
            "quarantine",
            "evt:duke_speaks_in_crypt",
            wren,
            f"evt:duke_speaks_in_crypt references provisional entity {wren}",
        ),
        (
            "LV-CHK-006",
            "quarantine",
            "evt:wren_confronts_vance",
            wren,
            f"evt:wren_confronts_vance references provisional entity {wren}",
        ),
        (
            "LV-ING-001",
            "quarantine",
            "evt:vance_flees",
            None,
            "evt:vance_flees retires canon or changes state (state_change); held for DM review",
        ),
        (
            "LV-ING-002",
            "quarantine",
            "evt:duke_speaks_in_crypt",
            "npc:duke_aldric",
            "evt:duke_speaks_in_crypt cites npc:duke_aldric (deceased) without a world time"
            " it can be checked against",
        ),
    ]
    assert [
        (c.rule_id, c.severity, c.event_id, c.entity_id, c.summary) for c in result.advisories
    ] == [
        (
            "LV-ING-004",
            "info",
            "evt:duke_remembered",
            "npc:duke_aldric",
            "evt:duke_remembered cites npc:duke_aldric (deceased) as memory;"
            " not checked against its death",
        )
    ]

    # Resolutions: one per distinct mention, first seen first. Only exact names and aliases link.
    assert result.resolutions == (
        Resolution("Lord Vance", "npc:lord_vance", "name"),
        Resolution("Castle Marrow", "location:castle_marrow", "name"),
        Resolution("Wren", wren, "provisional", "no_match", (), ratio("Wren", "Wren Ashgrove")),
        Resolution("The Pale Chamberlain", "npc:lord_vance", "alias"),
        Resolution("Duke Aldric of Marrow", "npc:duke_aldric", "name"),
        Resolution(
            "Duke Aldric",
            duke,
            "provisional",
            "no_match",
            ("npc:duke_aldric",),
            ratio("Duke Aldric", "Duke Aldric of Marrow"),
        ),
        Resolution(
            "Brother Corvin",
            corvin,
            "provisional",
            "no_match",
            (),
            result.resolutions[-1].ratio,
        ),
    )
    # "Wren" is below the 0.50 suggestion floor and "Duke Aldric" is above it but below 0.90.
    assert ratio("Wren", "Wren Ashgrove") < 0.50
    assert 0.50 <= ratio("Duke Aldric", "Duke Aldric of Marrow") < 0.90
    assert result.resolutions[-1].ratio < 0.50


def test_us15_adding_the_aliases_the_dm_would_accept_files_one_more(tmp_path):
    """T9: Duke Aldric was suggested; Wren was not, so the DM adds that alias knowing the PC.

    Two aliases are added to a fresh copy and the same candidates are ingested again: three of
    seven are canonical (Wren's confrontation joins them). The duke at the gate stays held by
    confidence 0.8 and by LV-ING-002; the crypt scene stays held by LV-ING-002.
    """
    vault = tmp_path / "with_aliases"
    shutil.copytree(SAMPLE_VAULT, vault)
    for name, alias in (("duke_aldric.yaml", "Duke Aldric"), ("pc_wren.yaml", "Wren")):
        path = vault / "entities" / name
        text = path.read_text(encoding="utf-8").rstrip("\n")
        path.write_text(f"{text}\naliases: [{alias}]\n", encoding="utf-8")

    result = ingest_session(vault, 9, load_candidates(EXAMPLE_CANDIDATES))
    corvin = _provisional_id("Brother Corvin")

    assert result.canonical == (
        "evt:ledger_found",
        "evt:wren_confronts_vance",
        "evt:duke_remembered",
    )
    assert result.quarantined == (
        "evt:duke_at_the_gate",
        "evt:duke_speaks_in_crypt",
        "evt:corvin_offers_passage",
        "evt:vance_flees",
    )
    assert statuses(vault) == {
        "evt:ledger_found": "canonical",
        "evt:wren_confronts_vance": "canonical",
        "evt:duke_remembered": "canonical",
        "evt:duke_at_the_gate": "quarantined",
        "evt:duke_speaks_in_crypt": "quarantined",
        "evt:corvin_offers_passage": "quarantined",
        "evt:vance_flees": "quarantined",
    }
    assert (len(result.canonical), len(result.canonical) + len(result.quarantined)) == (3, 7)
    assert_invariant(result)
    assert queue_rows(result) == [
        (
            "LV-CHK-006",
            "quarantine",
            "evt:corvin_offers_passage",
            corvin,
            f"evt:corvin_offers_passage references provisional entity {corvin}",
        ),
        (
            "LV-CHK-006",
            "quarantine",
            "evt:duke_at_the_gate",
            None,
            "evt:duke_at_the_gate confidence 0.8 is below 0.85",
        ),
        (
            "LV-ING-001",
            "quarantine",
            "evt:vance_flees",
            None,
            "evt:vance_flees retires canon or changes state (state_change); held for DM review",
        ),
        (
            "LV-ING-002",
            "quarantine",
            "evt:duke_at_the_gate",
            "npc:duke_aldric",
            "evt:duke_at_the_gate cites npc:duke_aldric (deceased) without a world time"
            " it can be checked against",
        ),
        (
            "LV-ING-002",
            "quarantine",
            "evt:duke_speaks_in_crypt",
            "npc:duke_aldric",
            "evt:duke_speaks_in_crypt cites npc:duke_aldric (deceased) without a world time"
            " it can be checked against",
        ),
    ]
    by_mention = {r.mention: r for r in result.resolutions}
    assert by_mention["Wren"] == Resolution("Wren", "pc:wren_ashgrove", "alias")
    assert by_mention["Duke Aldric"] == Resolution("Duke Aldric", "npc:duke_aldric", "alias")
    assert by_mention["Brother Corvin"].reason == "no_match"  # still an unknown new NPC
    # The aliases changed only which mentions link; the written events are the same files.
    assert [p.name for p in result.written] == [
        ingest._event_filename(event_id) for event_id in EXAMPLE_ORDER
    ]

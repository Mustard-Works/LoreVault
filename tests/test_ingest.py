"""Ingest: the alias resolver (T1) and the gate and writer (T2-T4); later slices add more.

Every vault here compiles into ``tmp_path``; the sample vault is copied, never edited.
"""

import ast
import copy
import difflib
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from lorevault import checks, compile_vault, ingest, schema
from lorevault.checks import Conflict, run_all_checks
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

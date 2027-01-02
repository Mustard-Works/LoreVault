# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.4.0] - 2027-01-01

### Added
- `lorevault.ingest`: `resolve_entity(conn, mention)` links a mention only on an exact id, name or alias and holds every other mention (ambiguous, near match, no match, broken merge chain) under a deterministic `provisional:` id with ranked suggestions. `load_candidates(path)` reads a candidate file strictly, and `ingest_session(vault_dir, session_num, candidates)` validates a whole batch, decides each candidate with the delta gate plus three ingest conditions, and writes one event file per candidate as `canonical` or `quarantined`, then the quarantine queue. It is locked, all-or-nothing and undoes its own writes on failure.
- `LV-ING-001` to `LV-ING-004`: retiring canon (a retraction, an amendment, `supersedes` or a `state_change`) is always held; a gone entity's citation must be checkable against its death; a held candidate always has a queue entry naming it; exempt citations give an advisory.
- `lorevault.git_ops`: `commit_session` makes one commit of only the session's new event files and queue after a preflight, `rollback_session` reverts only the newest un-reverted session without rewriting history, and `dirty_paths`, `ingested_sessions` and `GitError` support them. Local Git only; Git is required for this module.
- `skills/lore-keeper/SKILL.md`, the agent procedure from session log to commit, and a worked example under `tests/fixtures/ingest/`.
- `docs/ingest.md`, the ingest and Git contract, and `tests/test_ingest.py`.

### Changed
- `Conflict` accepts the rule ids `LV-ING-001` to `LV-ING-009` as well as `LV-CHK-001` to `LV-CHK-006`; `run_all_checks` never emits them.
- The package exports the ten new names.

### Deviations from the handoff
- V1: `checks.py`, `docs/ingest.md`, a worked-example fixture, the package exports and the release docs were added to the handoff's four files.
- V2: every non-exact match is held; the fuzzy ratio only ranks suggestions.
- V3: the "zero conflicts" gate is the delta gate, plus two conditions (nothing retired; gone-entity citations checkable).
- V4: retractions, amendments, `supersedes` and `state_change` candidates are held under `LV-ING-001`.
- V5: `commit_session` commits only new event files and the queue, after a preflight that refuses anything else.
- V6: `rollback_session` reverts only the newest un-reverted session of the vault, touching only its paths.
- V7: the ingest and Git modules also use the standard-library modules `dataclasses`, `fcntl`, `hashlib`, `os`, `shutil`, `sqlite3`, `tempfile`, `typing` and `unicodedata`, and `yaml`.
- V8: the public API also has `dirty_paths`, `ingested_sessions`, `GitError`, `resolve_entity`, `ingest_session`, `load_candidates`, `Resolution` and `IngestResult`.

### Data licence
The worked example and the sample vault are the team's own invention (no third-party setting text);
`release-lines` lists no third-party data.

### Notes
- Tests ran on the host's Python only; Python 3.11 is untested until v1.0.0.

## [0.3.0] - 2027-01-01

### Added
- `lorevault.checks`: `run_all_checks(conn)` runs six deterministic, read-only consistency rules (`LV-CHK-001` to `LV-CHK-006`) over a compiled index and returns typed, frozen `Conflict` records in a fixed order: a dead or retired entity's later appearance, broken `supersedes` chains, two owners of one unique item, dangling and merged references, names leaked into party or public text, and low-confidence or `provisional:` extractions.
- `append_quarantine_queue(queue_path, conflicts)` appends the `quarantine`-severity conflicts to a Markdown queue file for the DM. It is locked, atomic, idempotent and add-only: existing entries and the text around them are kept byte for byte.
- `docs/checks.md`, the rule, queue and delta-gate contract.
- `tests/test_checks.py`, a synthetic suite with one test per rule, the queue behaviour and a pinned conflict list for the sample vault.

### Changed
- The package exports `Conflict`, `run_all_checks` and `append_quarantine_queue`.

### Deviations from the handoff
- V1: `docs/checks.md`, the package exports and the release docs were added to the handoff's two files.
- V2: LV-CHK-004 also checks the `about` entries of observations.
- V3: a `merged` id whose `merged_into` chain breaks is `quarantine`, not `info`.
- V4: LV-CHK-003 reads the `non_unique` tag from the item entity, because events have no tags.
- V5: LV-CHK-005's "withheld" means not yet cited by that observer, and "cites" means the observation's `about`; a secret alias of an already-cited entity is not detected.
- V6: `checks.py` also uses the standard-library modules `fcntl`, `hashlib`, `json`, `os`, `pathlib`, `re` and `secrets`, and `yaml`.
- V7: LV-CHK-001's "later" is the latest live `state_change` on which the entity holds a non-exempt role.
- V8: LV-CHK-001 also gives an `info` for a dead or retired entity with no usable lifecycle event.
- V9: rules 001, 003, 005 and 006 compare live edges only (canonical and not superseded).
- V10: rules 001 and 003 follow `merged_into` chains that resolve.
- V11: the "zero conflicts" gate is defined as the delta gate in `docs/checks.md`.

### Data licence
The sample vault is unchanged and is the team's own invention (no third-party setting text);
`release-lines` lists no third-party data.

### Notes
- Tests ran on the host's Python only; Python 3.11 is untested until v1.0.0.

## [0.2.0] - 2026-12-31

### Added
- `lorevault.queries`: `what_does_observer_know`, `get_entity_history` and `get_timeline`, point-in-time reads of the compiled index for the dm, the party or any other observer. A non-dm result is built only from that observer's own observations, so DM-only and future-session content cannot appear in it; quarantined events are hidden unless asked for (`include_quarantined`), and `retracted` events are never returned.
- An optional `about` list of entity ids on observations, stored in a new `observation_about` table, so a non-dm entity history follows what the observer believes and never the DM's `incidences`.
- `docs/queries.md`, the read-side contract, and a canary-token firewall test sweep.

### Changed
- `StrictLoader` accepts only plain decimal integers, so `010`, `0x1F`, `1:30` and `1_000` fail as non-integers in every int field.
- `docs/schema.md` lists the handoff's id prefixes (`location:`, not `loc:`).

### Deviations from the handoff
- V1: the `dm` observer reads a canon view (every visible event, with `null` projection fields where the dm has no visible observation) instead of the one shared CTE.
- V2: the `about` field, the `observation_about` table, the sample vault's `about` lines and their tests were added.
- V3: `include_quarantined` is also on `get_entity_history` and `get_timeline` (keyword-only, default `False`); the handoff's signature is unchanged.
- V4: `docs/queries.md` was added.
- V5: the v0.1.0 object-set test now expects a fifth table, `observation_about`.
- V6: `kind` is returned on canon (dm) rows only.
- R25: the acceptance gate's `suspected` projection is the one naming the invented Ashen Hand, not the handoff's published-setting faction name.

### Data licence
The sample vault, including its new `about` lines, is the team's own invention (no third-party setting text); `release-lines` lists no third-party data.

### Notes
- Tests ran on the host's Python only; Python 3.11 is untested until v1.0.0.

## [0.1.0] - 2026-12-28

### Added
- Package scaffold: `pyproject.toml` on `flit_core`, MIT `LICENSE`, Python 3.11+.
- YAML record schema for entities and events, documented in `docs/schema.md`.
- `compile_vault`: a deterministic SQLite compiler with an atomic rebuild.
- A sample vault for tests.
- README and roadmap.

### Data licence
The sample vault is the team's own invention (no third-party setting text); `release-lines` lists no
third-party data.

### Notes
- Tests ran on the host's Python only; Python 3.11 is untested until v1.0.0.
- The sample vault's faction is the invented Ashen Hand, not the published-setting name the v0.2.0 handoff gate uses; that gate's `suspected` projection is the one naming the Ashen Hand.

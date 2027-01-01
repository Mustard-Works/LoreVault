# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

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

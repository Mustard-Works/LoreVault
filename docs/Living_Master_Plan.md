# LoreVault Living Master Plan

## Project Objectives
- Build LoreVault, a standalone, local-first, Git-backed temporal hypergraph state engine and CLI/Python library (MIT license) for tabletop RPG campaign management.
- Ingest both structured author edits and unstructured prose session logs via an automated Lore Keeper agent skill that runs after each session or update to keep canon consistent, updated, and retired without heavy manual approval gates.
- Enforce deterministic visibility masks (separating DM canon from party and faction knowledge) to prevent spoiler leaks during agent queries and player-facing recap generation.
- Provide automated consistency checks (timeline paradoxes, dead NPC appearances, location conflicts) and clean one-way export to self-hosted Foundry VTT workflows and Tablehand skills.

## Current Hypotheses & Architecture
- Repository Boundary (Decided): Standalone repository (`LoreVault`), invoked via CLI/Python API by external agent skills such as Tablehand (`github.com/Eta-Partners/tablehand`) rather than bundled inside Tablehand.
- License (Decided): MIT License, zero copyleft dependencies.
- Source of Truth: Plain-text YAML/Markdown stored in Git for human readability, branching, and diffability, compiled into a disposable, gitignored SQLite index.
- Ingestion & Curation Model (Decided): Support both structured YAML/Markdown event authoring and automated extraction from unstructured session logs via a Lore Keeper skill using optimistic auto-commits for high-confidence updates (backed by Git revertability) plus an asynchronous quarantine/flag queue for contradictions, entity merges, and lore retirements.
- Temporal & Epistemic Model (Decided): Model three axes explicitly rather than a single visibility flag on events: (1) in-world chronology, (2) table session sequence, and (3) observer-scoped knowledge/belief hyperedges projecting what specific observers (DM, party, factions) know or falsely believe at a given session.
- Storage & Query Engine (Decided for v1): Use Python's built-in SQLite with a normalized hypergraph incidence schema (`entities`, `hyperedges`, `incidences`, `observations`) and recursive CTEs rather than heavier analytical engines (DuckDB) or binary graph files committed to Git.
- Foundry VTT Integration (Decided): One-way export only for v1 (generating visibility-masked Markdown/JSON journal entries and compendiums into Foundry's data directory).

## Actionable Steps
### High-Level Roadmap
1. Phase 1: Schema & Core Hypergraph Engine (Complete at planning level)
2. Phase 2: Git-Friendly Authoring & Lore Keeper Skill (Complete at planning level)
3. Phase 3: Visibility-Masked Queries & Consistency Checks (Complete at planning level)
4. Phase 4: Tablehand & Foundry VTT One-Way Export (Complete at planning level)

### Immediate Atomic Steps
- [x] Step 1: Confirm project name (LoreVault), repo boundary (standalone), ingestion mode (both, automated via Lore Keeper skill), and Foundry VTT depth (one-way export). (Completed 2026-12-26)
- [x] Step 1b: Confirm optimistic auto-commit + quarantine safeguard and MIT license. (Completed 2026-12-27)
- [x] Step 2: Finalize the formal data model specification (`schema.md`). (Completed 2026-12-27)
- [x] Step 3: Scaffold the standalone `lorevault` Python package (`pyproject.toml`, MIT license, `src/lorevault/compiler.py`). (Approved at planning level 2026-12-27)
- [x] Step 4: Define point-in-time masked query function (`what_does_observer_know`) and leakage test fixture. (Approved at planning level 2026-12-27; built in v0.2.0 as `lorevault.queries`, with the `dm` canon view and the observation `about` list recorded in `CHANGELOG.md` and `docs/queries.md`)
- [x] Step 5: Lock the Lore Keeper skill specification (`SKILL.md`). (Approved at planning level 2026-12-27)
- [x] Step 6: Lock deterministic consistency check rules (`src/lorevault/checks.py`, `LV-CHK-001` through `LV-CHK-006`) and quarantine payload format. (Approved at planning level 2026-12-27; built in v0.3.0 as `lorevault.checks`, with the rule, queue and delta-gate contract in `docs/checks.md` and the deviations V1-V11 in `CHANGELOG.md`)
- [x] Step 7: Lock the one-way Foundry VTT export mapping (`src/lorevault/exporter/foundry.py`) for visibility-masked journals, entity compendiums, and deterministic 16-char IDs. (Approved at planning level 2026-12-27)

## Known Constraints & Open Questions
- License Constraint: MIT License; zero copyleft (GPL/AGPL/LGPL) dependencies.
- Workflow Constraint: Must remain local-first, plain-text Git compatible, and independent of hosted SaaS or proprietary VTT replacements.
- UX Constraint: Avoid cumbersome manual canon promotion gates; the Lore Keeper skill handles routine updates, consistency checks, and retirements autonomously.
- Later (not v0.1.0): fictional-calendar support. Evaluate the options in TJ's notes on open-source fictional calendar libraries, with a licence check before any library's code is read. Until then `world_time.start`/`end` are integers on the campaign's own calendar (TJ 2026-12-28, Q1 "A for now").
- Later (not v0.1.0): timed entity conditions that switch on and off at world times (for example corrupted/cleansed, cursed/curse lifted), kept separate from the single lifecycle `status` (TJ 2026-12-28, Q2).
- Versioning rule (TJ 2027-01-01): from now on a fix or adjustment to something that already exists ships as a point release `0.x.y`; something new a user would use moves to the next `0.x`. Planned milestone versions are not renumbered.
- Status values can be added later: entity and event `status` values are add-only, like schema fields. A later version may add a value but never renames or removes one, so files written earlier stay valid (TJ 2026-12-28, Q2).

## The Graveyard
*No failed iterations or discarded designs yet.*

## Custom Commands
*No custom commands defined yet.*

## Change Log
- 2026-11-26: Initialized Living Master Plan for CampaignGraph / LoreVault, captured initial architectural hypothesis, and added first-principles critique and scoping questions.
- 2026-12-26: Locked project name (LoreVault), standalone repository boundary, one-way Foundry VTT export, and dual ingestion powered by an automated Lore Keeper skill; added Step 5 and challenged silent-drift risk with optimistic auto-commit + quarantine safeguard (proposed).
- 2026-12-27: Accepted optimistic auto-commit + quarantine queue pattern for Lore Keeper and MIT license; drafted Step 2 (`schema.md`) specification for review.
- 2026-12-27: Adopted `schema.md` structure; scaffolded `pyproject.toml`, SQLite compiler (`src/lorevault/compiler.py`), and masked query/leakage tests (`tests/test_compiler.py`).
- 2026-12-27: Marked Steps 3 and 4 approved at the planning level; drafted Step 5 (Lore Keeper skill specification).
- 2026-12-27: Approved and locked Step 5 (Lore Keeper skill spec); added Steps 6 (consistency checks) and 7 (one-way Foundry VTT export mapping).
- 2026-12-27: Drafted Step 6 consistency check rule matrix (`LV-CHK-001` through `LV-CHK-006`) and quarantine payload format.
- 2026-12-27: Approved and locked Step 6 consistency check rule matrix; drafted Step 7 one-way Foundry VTT export mapping.
- 2026-12-27: Approved and locked Step 7 one-way Foundry VTT export mapping; v1 planning architecture complete across all 4 phases.
- 2026-12-28: Released v0.1.0 (package scaffold, schema, SQLite compiler, sample vault); recorded the fictional-calendar and timed-condition "Later" items and the add-only status rule.
- 2026-12-31: Built v0.2.0 (observer-scoped queries, leakage firewall, `about` list on observations, `docs/queries.md`); deviations from the handoff are listed in `CHANGELOG.md`. Release date follows the tag.
- 2026-12-31: Built v0.3.0 (deterministic consistency checks `LV-CHK-001` to `LV-CHK-006`, the DM-only quarantine queue, `docs/checks.md`); deviations from the handoff are listed in `CHANGELOG.md`. Release date follows the tag.
- 2027-01-01: Built v0.4.0 (exact-match alias resolution, the ingest gate with `LV-ING-001` to `LV-ING-004`, scoped Git commit and newest-first rollback, the `lore-keeper` skill, `docs/ingest.md`); deviations from the handoff are listed in `CHANGELOG.md`. Release date follows the tag.
- 2027-01-01: Recorded TJ's versioning rule (point release for a fix or adjustment, next `0.x` for something new; planned milestones are not renumbered).

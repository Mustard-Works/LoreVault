---
id: OPR.99.0.1.2
slice: 02-release-docs
mission: v010
status: active
stage: wip
verified: "2026-12-28 against scaffold (hyper_scope slice create)"
created: "2026-12-28"
intent: "Write README.md, docs/ROADMAP.md and CHANGELOG.md to the HACF README standard in their pre-release form, so hyper_readme.py check passes now and slice 06 only flips v0.1.0 to released."
depends_on: [OPR.99.0.1.1]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: release_docs
parent: null
hacf_touches: [README.md, docs/ROADMAP.md, CHANGELOG.md]
hacf_oracle: [[python3, ".agents/scripts/hyper_readme.py", check]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: README, roadmap and CHANGELOG

## Intent

Write `README.md`, `docs/ROADMAP.md` and `CHANGELOG.md` to the HACF README standard for LoreVault, in their pre-release form, so that `hyper_readme.py check` passes now and slice 06 only has to flip v0.1.0 to released.

## Covers

US11

## 1. The Confidence Mandate

**Score: 9/10.** Independent of TJ's open answers: the README names the public API and the
release titles, never the schema details Q1-Q3 decide or the fixture's faction name. The template's
own header comment fixes the pre-release shape ("Until the v0.1.0 release, Features and Built name
v0.1.0 while docs/ROADMAP.md lists it as Planned").

## Mini-requirements

1. US11 (pre-release half): `python3 .agents/scripts/hyper_readme.py check` exits 0 with the
   README, `docs/ROADMAP.md` and `CHANGELOG.md` as this slice leaves them, and the README holds
   every element mission §5.7 lists (title, tagline, commented icon/banner lines, pitch block, badges,
   Features `### Schema and SQLite compiler (v0.1.0)`, Get Started, Roadmap Built/Planned,
   References "none cited", License).

## 3. Implementation Plan (Task List)

- [ ] Task 1: Copy `.agents/schemas/project-templates/README.md` to `README.md` and fill it per
  mission §5.7: name `LoreVault`, tagline, badge slug `Mustard-Works/LoreVault`, the icon and
  banner `<img>` lines left inside their HTML comments at `assets/brand/icon-256.webp` and
  `assets/brand/banner-1280x720.webp`.
- [ ] Task 2: Pitch block: an intro with no version ending in a colon, then one bullet ending
  `(v0.1.0).` (the schema and deterministic SQLite compiler).
- [ ] Task 3: Features: `### Schema and SQLite compiler (v0.1.0)` describing the YAML record
  format (link `docs/schema.md`), `compile_vault`, determinism and the atomic rebuild.
- [ ] Task 4: Get Started: Python 3.11+, `pip install -e ".[dev]"`, and a 5-line example:
  `from pathlib import Path`, `from lorevault import compile_vault`,
  `conn = compile_vault(Path("tests/fixtures/sample_vault"), Path("lorevault.db"))`, a
  `SELECT id, name FROM entities` loop. No faction name, no home path.
- [ ] Task 5: Replace the template's architecture/directory sections with LoreVault's (the v0.1.0
  tree from mission §3), drop the HACF slash-command table and the TUTORIAL pointer, keep one
  Development line saying the project is built with HACF as its toolchain. Keep the template's
  required section order.
- [ ] Task 6: Roadmap: Built `v0.1.0`; Planned v0.2.0 Epistemic Query Engine & Leakage Firewall,
  v0.3.0 Deterministic Consistency Checks & Quarantine, v0.4.0 Alias Resolution, Git Ops & Lore
  Keeper Skill, v0.5.0 One-Way Foundry VTT Exporter, v1.0.0 Unified CLI, Tablehand Integration &
  Release (the Master Handoff titles, verbatim). References: one line saying none are cited.
  License: MIT, holder as in `LICENSE`.
- [ ] Task 7: `docs/ROADMAP.md` from the template: `# Roadmap`, `## Built` (empty for now),
  `## Planned` with `- v0.1.0: Package Scaffold, Schema & SQLite Compiler` and the five later lines.
- [ ] Task 8: `CHANGELOG.md` with a Keep-a-Changelog header and an `## [Unreleased]` section
  listing the v0.1.0 additions; slice 06 dates it and adds `### Data licence`.
- [ ] Task 9: Run `hyper_readme.py check`; fix until it exits 0.

## 4. The Negative Space (Constraints)

- **DO NOT** create `assets/brand/` files, generate art, or uncomment the image lines.
- **DO NOT** name the fixture's faction (placeholder or real) anywhere in these files.
- **DO NOT** date the CHANGELOG release or move v0.1.0 to Built in `docs/ROADMAP.md` (slice 06).
- **DO NOT** describe Q1-Q3-dependent details (world_time type, status list, records per file)
  in the README; link `docs/schema.md` instead.
- **DO NOT** write a home path, hostname or machine-specific setup.

## Proof contract

- [ ] `python3 .agents/scripts/hyper_readme.py check` exits 0 (output pasted in the proof).
- [ ] `grep -n 'assets/brand' README.md` shows both image lines inside `<!-- ... -->`.
- [ ] `grep -c -i -e FACTION_PLACEHOLDER -e zhentarim README.md docs/ROADMAP.md CHANGELOG.md` is 0 for each file.

## Source material

- `missions/v010/SPEC.md` §5.7; US11.
- `.agents/schemas/project-templates/README.md` (its header comment is the standard).
- `docs/handoff/LoreVault_Master_Handoff.md` (roadmap titles, directory tree).

## Intent visual

N/A (non-visual slice; images are TJ's separate workflow).

## Status

- compiled

## Dependencies

- OPR.99.0.1.1 (slice 01: the `pyproject.toml` description and `LICENSE` holder it cites).

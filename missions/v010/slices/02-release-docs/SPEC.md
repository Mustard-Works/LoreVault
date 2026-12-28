---
id: OPR.99.0.1.2
slice: 02-release-docs
mission: v010
status: active
stage: wip
verified: "2026-12-28 against scaffold (hyper_scope slice create)"
created: "2026-12-28"
intent: "Write README.md, docs/ROADMAP.md and CHANGELOG.md to the HACF README standard in their pre-release form, so that once slice 06 flips v0.1.0 to released, hyper_readme.py check passes with no other change."
depends_on: [OPR.99.0.1.1]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: release_docs
parent: null
hacf_touches: [README.md, docs/ROADMAP.md, CHANGELOG.md]
hacf_oracle: [[python3, "-c", "import subprocess,sys; r=subprocess.run([sys.executable,'.agents/scripts/hyper_readme.py','check'],capture_output=True,text=True); sys.exit(0 if r.returncode==3 and 'CHANGELOG.md has no released version' in r.stdout+r.stderr else 1)"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: README, roadmap and CHANGELOG

## Intent

Write `README.md`, `docs/ROADMAP.md` and `CHANGELOG.md` to the HACF README standard for LoreVault, in their pre-release form, so that slice 06 only has to flip v0.1.0 to released for `hyper_readme.py check`
to pass. Before a release `check` cannot pass: with no dated `## [X.Y.Z]` heading it exits 3
(`CHANGELOG.md has no released version`) before it reads the README (replan R23).

## Covers

US11

## 1. The Confidence Mandate

**Score: 9/10.** Independent of TJ's open answers: the README names the public API and the
release titles, never the schema details Q1-Q3 decide or the fixture's faction name. The template's
own header comment fixes the pre-release shape ("Until the v0.1.0 release, Features and Built name
v0.1.0 while docs/ROADMAP.md lists it as Planned"). That shape does not make `check` pass before the
release: the checker exits 3 until CHANGELOG.md has a dated version, so this slice proves its README
on a scratch copy with the release applied (replan R23).

## Mini-requirements

1. US11 (pre-release half): with the README, `docs/ROADMAP.md` and `CHANGELOG.md` as this slice
   leaves them, `python3 .agents/scripts/hyper_readme.py check` exits 3 with exactly
   `CHANGELOG.md has no released version`; on a scratch copy of the tree (outside the repository)
   where only the release is applied (`## [0.1.0] - <date>` added under `## [Unreleased]` in
   CHANGELOG.md, and the v0.1.0 line moved from Planned to Built in `docs/ROADMAP.md`), `check`
   exits 0 with the README unchanged. The README holds
   every element mission §5.7 lists (title, tagline, commented icon/banner lines, pitch block, badges,
   Features `### Schema and SQLite compiler (v0.1.0)`, Get Started, Roadmap Built/Planned,
   References "none cited", License).

## 3. Implementation Plan (Task List)

- [x] Task 1: Copy `.agents/schemas/project-templates/README.md` to `README.md` and fill it per
  mission §5.7: name `LoreVault`, tagline, badge slug `Mustard-Works/LoreVault`, the icon and
  banner `<img>` lines left inside their HTML comments at `assets/brand/icon-256.webp` and
  `assets/brand/banner-1280x720.webp`.
- [x] Task 2: Pitch block: an intro with no version ending in a colon, then one bullet ending
  `(v0.1.0).` (the schema and deterministic SQLite compiler).
- [x] Task 3: Features: `### Schema and SQLite compiler (v0.1.0)` describing the YAML record
  format (link `docs/schema.md`), `compile_vault`, determinism and the atomic rebuild.
- [x] Task 4: Get Started: Python 3.11+, `pip install -e ".[dev]"`, and a 5-line example:
  `from pathlib import Path`, `from lorevault import compile_vault`,
  `conn = compile_vault(Path("tests/fixtures/sample_vault"), Path("lorevault.db"))`, a
  `SELECT id, name FROM entities` loop. No faction name, no home path.
- [x] Task 5: Replace the template's architecture/directory sections with LoreVault's (the v0.1.0
  tree from mission §3), drop the HACF slash-command table and the TUTORIAL pointer, keep one
  Development line saying the project is built with HACF as its toolchain. Keep the template's
  required section order.
- [x] Task 6: Roadmap: Built `v0.1.0`; Planned v0.2.0 Epistemic Query Engine & Leakage Firewall,
  v0.3.0 Deterministic Consistency Checks & Quarantine, v0.4.0 Alias Resolution, Git Ops & Lore
  Keeper Skill, v0.5.0 One-Way Foundry VTT Exporter, v1.0.0 Unified CLI, Tablehand Integration &
  Release (the Master Handoff titles, verbatim). References: one line saying none are cited.
  License: MIT, holder as in `LICENSE`.
- [x] Task 7: `docs/ROADMAP.md` from the template: `# Roadmap`, `## Built` (empty for now),
  `## Planned` with `- v0.1.0: Package Scaffold, Schema & SQLite Compiler` and the five later lines.
- [x] Task 8: `CHANGELOG.md` with a Keep-a-Changelog header and an `## [Unreleased]` section
  listing the v0.1.0 additions; slice 06 dates it and adds `### Data licence`.
- [ ] Task 9: Run `hyper_readme.py check` on the tree (expect exit 3, `CHANGELOG.md has no released
  version`), then on a scratch copy outside the repository with only the release applied (expect
  exit 0); fix the README until both hold. Neither the scratch copy nor its dated files are committed.

## 4. The Negative Space (Constraints)

- **DO NOT** create `assets/brand/` files, generate art, or uncomment the image lines.
- **DO NOT** name the fixture's faction (placeholder or real) anywhere in these files.
- **DO NOT** date the CHANGELOG release or move v0.1.0 to Built in `docs/ROADMAP.md` (slice 06).
- **DO NOT** describe Q1-Q3-dependent details (world_time type, status list, records per file)
  in the README; link `docs/schema.md` instead.
- **DO NOT** write a home path, hostname or machine-specific setup.

## Proof contract

- [ ] `python3 .agents/scripts/hyper_readme.py check` exits 3 with exactly `CHANGELOG.md has no released
  version` on the tree (the `hacf_oracle` asserts this), and exits 0 on a scratch copy with only the
  release applied (both outputs and the scratch edits pasted in the proof).
- [x] `grep -n 'assets/brand' README.md` shows both image lines inside `<!-- ... -->`.
- [x] `grep -c -i -e FACTION_PLACEHOLDER -e zhentarim README.md docs/ROADMAP.md CHANGELOG.md` is 0 for each file.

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

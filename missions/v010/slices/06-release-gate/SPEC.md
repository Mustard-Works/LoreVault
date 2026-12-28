---
id: OPR.99.0.1.6
slice: 06-release-gate
mission: v010
status: active
stage: wip
verified: "2026-12-28 against scaffold (hyper_scope slice create)"
created: "2026-12-28"
intent: "Apply TJ's faction-name answer, flip the docs to released v0.1.0, and run the seven-item release gate on the release commit so the lead can tag and push."
depends_on: [OPR.99.0.1.2, OPR.99.0.1.5]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: release_docs
parent: null
hacf_touches: [CHANGELOG.md, docs/ROADMAP.md, README.md, docs/Living_Master_Plan.md, tests/fixtures/sample_vault/entities/rival_faction.yaml, tests/fixtures/sample_vault/events/duke_poisoned.yaml]
hacf_oracle: [[python3, "-m", pytest, "-q"], [python3, ".agents/scripts/hyper_readme.py", check, "--release", v0.1.0], [python3, ".agents/scripts/hyper_scans.py", licences], [python3, ".agents/scripts/hyper_data.py", validate]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Release gate

## Intent

Apply TJ's faction-name answer, flip the docs to released v0.1.0 (dated CHANGELOG with its data-licence lines, ROADMAP Built, the Living Master Plan line), and run the seven-item release gate on the release commit so the lead can tag and push.

## Covers

US11, US12, US13

## 1. The Confidence Mandate

**Score: 9/10.** Every gate command is named in mission §5.8 and was run or read during
architecture and red team. **Do not start this slice before** the lead has relayed TJ's answers
to `qitem-20261228082928-99de745ff19df321` (Q1-Q3) and `qitem-20261228083315-346a3fc30d96a9f5`
(faction name), and any replan or fix slice they cause has been audited. If the faction answer has
not arrived, stop at Task 1 and report blocked.

- **Z = A** ("Zhentarim"): Task 1 writes `Zhentarim` into the two placeholder lines.
- **Z = B** (invented name): Task 1 writes TJ's or the lead's named replacement into the same two
  lines, and the CHANGELOG notes the deviation from `docs/handoff/v0.2.0.md` acceptance 1's wording.
- Q1-Q3 do not change this slice's tasks; they change slices 03-05 before it.

## Mini-requirements

1. US11 (release half): `python3 .agents/scripts/hyper_readme.py check --release v0.1.0` exits 0:
   `CHANGELOG.md` has a dated `## [0.1.0] - YYYY-MM-DD` section with a `### Data licence`
   subsection holding the lines `hyper_data.py release-lines` prints and a line that tests ran on
   the host's Python only (3.11 untested until v1.0.0); `docs/ROADMAP.md` lists v0.1.0 under Built.
2. US12: `hyper_scans.py secrets --range <base>..HEAD` and `hyper_scans.py home-paths --range
   <base>..HEAD` exit 0; a run-time scan of the range's added lines for this machine's hostname and
   username finds nothing; `hyper_data.py validate` exits 0; the product-scoped
   `git grep -n FACTION_PLACEHOLDER -- . ':(exclude)missions/' ':(exclude)spec/' ':(exclude)lore/' ':(exclude)docs/handoff/'` finds nothing (exit 1). The pathspecs leave out the
   planning prose (`missions/`, `spec/`, `lore/`) that names the token by design, and TJ's
   read-only `docs/handoff/`.
3. US13: `pytest` over the whole `tests/` tree exits 0 through the host's heavy-job queue (lease),
   `pip install -e ".[dev]"` exits 0 in a fresh venv, and `hyper_scans.py licences` exits 0.

## 3. Implementation Plan (Task List)

- [ ] Task 1: Replace `FACTION_PLACEHOLDER` in its two lines (`entities/rival_faction.yaml`
  `name:`, the session-12 projection in `events/duke_poisoned.yaml`) with the name TJ's answer
  gives. The id `faction:rival_faction` stays. Run the suite (lease).
- [ ] Task 2: `CHANGELOG.md`: rename `[Unreleased]` to `## [0.1.0] - <release date>`, add
  `### Data licence` with `hyper_data.py release-lines` output verbatim, the "tested on the host's
  Python only" line, and (Z = B only) the v0.2.0 wording deviation.
- [ ] Task 3: `docs/ROADMAP.md`: move `v0.1.0` from Planned to Built.
- [ ] Task 4: `docs/Living_Master_Plan.md`: one change-log line for the v0.1.0 release (the working
  copy only; never `docs/handoff/`).
- [ ] Task 5: Run gate items 1-7 of mission §5.8 on the release commit and paste each command, exit
  code and the commit sha into the proof. The hostname/username scan is run as
  `git diff <base>..HEAD --unified=0 | grep '^+' | grep -n -i -F -e "$(hostname)" -e "$(id -un)"`
  (expect no output); its terms are never written to a file or the proof. Gate item 7 (the
  token grep) is run as the product-scoped `git grep -n FACTION_PLACEHOLDER -- . ':(exclude)missions/' ':(exclude)spec/' ':(exclude)lore/' ':(exclude)docs/handoff/'`
  (expect no output, exit 1), not the unscoped form §5.8 shows, which matches the planning prose.
- [ ] Task 6: Hand the gate result to the lead. The lead merges, tags `v0.1.0` and pushes under
  TJ's standing go; this slice does none of that.

## 4. The Negative Space (Constraints)

- **DO NOT** start before TJ's answers are relayed; **DO NOT** pick the faction name yourself.
- **DO NOT** merge to `main`, tag or push.
- **DO NOT** edit `docs/handoff/**` or uncomment README image lines.
- **DO NOT** write the hostname, username, a home path or the lease command into any file or proof.
- **DO NOT** treat lease exit 75 as a verdict; retry.

## Proof contract

- [ ] Gate items 1-7 each recorded with command, exit code 0 and the release commit sha.
- [ ] `hyper_readme.py check --release v0.1.0` exits 0.
- [ ] `git grep -n FACTION_PLACEHOLDER -- . ':(exclude)missions/' ':(exclude)spec/' ':(exclude)lore/' ':(exclude)docs/handoff/'` prints nothing and exits 1.
- [ ] `pytest` over `tests/` exits 0 via the lease on the release commit.

## Source material

- `missions/v010/SPEC.md` §5.7, §5.8, §5.9, §5.10 R18-R20; US11-US13.
- `CLAUDE.md` "LoreVault: project rules" (standing push go after the gate; portability).
- The run record for the lease command (not tracked).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.1.2 (slice 02: README, ROADMAP, CHANGELOG to flip).
- OPR.99.0.1.5 (slice 05: the fixture and its `SOURCES.yml` entry).
- TJ's answers relayed by the lead (not a slice).

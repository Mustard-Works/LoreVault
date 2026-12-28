---
id: OPR.99.0.1.6
slice: 06-release-gate
mission: v010
status: active
stage: wip
verified: "2026-12-28 against scaffold (hyper_scope slice create)"
created: "2026-12-28"
intent: "Apply TJ's faction-name answer (the Ashen Hand), flip the docs to released v0.1.0, and run the seven-item release gate on the release commit so the lead can tag and push."
depends_on: [OPR.99.0.1.2, OPR.99.0.1.5]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: release_docs
parent: null
hacf_touches: [CHANGELOG.md, docs/ROADMAP.md, README.md, docs/Living_Master_Plan.md, docs/schema.md, tests/fixtures/sample_vault/entities/rival_faction.yaml, tests/fixtures/sample_vault/events/duke_poisoned.yaml]
hacf_oracle: [[python3, "-m", pytest, "-q"], [python3, ".agents/scripts/hyper_readme.py", check, "--release", v0.1.0], [python3, ".agents/scripts/hyper_scans.py", licences], [python3, ".agents/scripts/hyper_data.py", validate]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Release gate

## Intent

Apply TJ's faction-name answer (the Ashen Hand), flip the docs to released v0.1.0 (dated CHANGELOG with its data-licence lines and the v0.2.0 wording deviation, ROADMAP Built, the Living Master Plan release line and three "Later" lines, the add-only enum sentence in `docs/schema.md`), and run the seven-item release gate on the release commit so the lead can tag and push.

## Covers

US11, US12, US13

## 1. The Confidence Mandate

**Score: 9/10.** Every gate command is named in mission §5.8 and was run or read during
architecture and red team. TJ's answers are in (mission §5.10 R25-R27), so nothing blocks the start:

- **Q1-Q3 = A**, the options slices 03-05 were built on. No change to them or to this slice's tests.
- **Z = B**: the invented faction **the Ashen Hand**. The id `faction:rival_faction` stays, and
  no test changes: `test_us9_poisoning_observations_by_session` reads the name from the compiled
  `entities` row and asserts the session-12 projection contains it.
- **Privacy scan**: the literal `github.com/<handle>/` link form is accepted (R26); every other
  username or hostname hit still fails.
- The README icon is out of scope: `hyper_readme.py` has no icon or banner check, and the image
  lines stay commented.

## Mini-requirements

1. US11 (release half): `python3 .agents/scripts/hyper_readme.py check --release v0.1.0` exits 0:
   `CHANGELOG.md` has a dated `## [0.1.0] - YYYY-MM-DD` section with a `### Data licence`
   subsection holding the lines `hyper_data.py release-lines` prints, a line that tests ran on
   the host's Python only (3.11 untested until v1.0.0), and the v0.2.0 wording deviation (Task 2);
   `docs/ROADMAP.md` lists v0.1.0 under Built.
2. US12: `hyper_scans.py secrets --range <base>..HEAD` and `hyper_scans.py home-paths --range
   <base>..HEAD` exit 0; the run-time scan of the range's added lines for this machine's hostname
   and username, after removing the literal `github.com/<handle>/` form (R26), finds nothing;
   `hyper_data.py validate` exits 0; the product-scoped
   `git grep -n FACTION_PLACEHOLDER -- . ':(exclude)missions/' ':(exclude)spec/' ':(exclude)lore/' ':(exclude)docs/handoff/'` finds nothing (exit 1). The pathspecs leave out the
   planning prose (`missions/`, `spec/`, `lore/`) that names the token by design, and TJ's
   read-only `docs/handoff/`.
3. US13: `pytest` over the whole `tests/` tree exits 0 through the host's heavy-job queue (lease),
   `pip install -e ".[dev]"` exits 0 in a fresh venv, and `hyper_scans.py licences` exits 0.
4. Release docs (R27): `docs/Living_Master_Plan.md` carries the three "Later" lines of Task 4 and
   `docs/schema.md` the add-only enum sentence of Task 5, with no home path, hostname or username.

## 3. Implementation Plan (Task List)

- [ ] Task 1: Replace `FACTION_PLACEHOLDER` in its two fixture lines, exactly:
  - `tests/fixtures/sample_vault/entities/rival_faction.yaml`: `name: FACTION_PLACEHOLDER` becomes
    `name: Ashen Hand`.
  - `tests/fixtures/sample_vault/events/duke_poisoned.yaml`, the session-12 projection:
    `The party suspects FACTION_PLACEHOLDER poisoned the duke.` becomes
    `The party suspects the Ashen Hand poisoned the duke.`
  The id `faction:rival_faction`, the file names and every test stay as they are. Run the suite
  (lease); `hyper_data.py validate` still exits 0.
- [ ] Task 2: `CHANGELOG.md`: rename `[Unreleased]` to `## [0.1.0] - <release date>`, add
  `### Data licence` with `hyper_data.py release-lines` output verbatim, the "tested on the host's
  Python only" line, and this deviation line (or the same facts in one sentence): "The sample
  vault's faction is the invented Ashen Hand, not the published-setting name the v0.2.0 handoff
  gate uses; that gate's `suspected` projection is the one naming the Ashen Hand." Never write a
  published-setting name into the CHANGELOG or README.
- [ ] Task 3: `docs/ROADMAP.md`: move `v0.1.0` from Planned to Built.
- [ ] Task 4: `docs/Living_Master_Plan.md` (the working copy only; never `docs/handoff/`):
  - one change-log line for the v0.1.0 release;
  - under "Known Constraints & Open Questions", after the `UX Constraint:` line, these three lines
    verbatim (TJ 2026-12-28, Q1 and Q2):

```
- Later (not v0.1.0): fictional-calendar support. Evaluate the options in TJ's notes on open-source fictional calendar libraries, with a licence check before any library's code is read. Until then `world_time.start`/`end` are integers on the campaign's own calendar (TJ 2026-12-28, Q1 "A for now").
- Later (not v0.1.0): timed entity conditions that switch on and off at world times (for example corrupted/cleansed, cursed/curse lifted), kept separate from the single lifecycle `status` (TJ 2026-12-28, Q2).
- Status values can be added later: entity and event `status` values are add-only, like schema fields. A later version may add a value but never renames or removes one, so files written earlier stay valid (TJ 2026-12-28, Q2).
```

- [ ] Task 5: `docs/schema.md`, section `## Forward compatibility`: append to its paragraph the
  sentence "Enum values are add-only too: a later version may add a status, never rename or remove
  one." No other schema, code or test change. Run `tests/test_schema.py` (lease) so the US4 docs
  test still passes.
- [ ] Task 6: Run gate items 1-7 of mission §5.8 on the release commit and paste each command, exit
  code and the commit sha into the proof. The hostname/username scan is run as
  `git diff <base>..HEAD --unified=0 | grep '^+' | sed "s#github\.com/$(id -un)/##g" | grep -n -i -F -e "$(hostname)" -e "$(id -un)"`
  (expect no output). The `sed` removes only the literal `github.com/<handle>/` link form TJ
  accepted (R26); any other hit on the same line still matches, and any match fails the gate.
  Its terms are never written to a file or the proof. Gate item 7 (the token grep) is run as the
  product-scoped `git grep -n FACTION_PLACEHOLDER -- . ':(exclude)missions/' ':(exclude)spec/' ':(exclude)lore/' ':(exclude)docs/handoff/'`
  (expect no output, exit 1), not the unscoped form §5.8 shows, which matches the planning prose.
- [ ] Task 7: Hand the gate result to the lead. The lead merges, tags `v0.1.0` and pushes under
  TJ's standing go; this slice does none of that.

## 4. The Negative Space (Constraints)

- **DO NOT** use any faction name other than the Ashen Hand, and never write a published-setting
  name into the fixture, README or CHANGELOG.
- **DO NOT** change the id `faction:rival_faction`, any test, or slices 03-05's code.
- **DO NOT** merge to `main`, tag or push.
- **DO NOT** edit `docs/handoff/**` or uncomment README image lines; the README icon is out of scope.
- **DO NOT** write the hostname, username, a home path (the drafts folder included) or the lease
  command into any file or proof.
- **DO NOT** widen the privacy-scan allowance past the literal `github.com/<handle>/` form, or
  rewrite history.
- **DO NOT** treat lease exit 75 as a verdict; retry.

## Proof contract

- [ ] Gate items 1-7 each recorded with command, exit code 0 and the release commit sha.
- [ ] `hyper_readme.py check --release v0.1.0` exits 0.
- [ ] `git grep -n FACTION_PLACEHOLDER -- . ':(exclude)missions/' ':(exclude)spec/' ':(exclude)lore/' ':(exclude)docs/handoff/'` prints nothing and exits 1.
- [ ] `git grep -n 'Ashen Hand' -- tests/fixtures/sample_vault` prints exactly the two Task 1 lines.
- [ ] The hostname/username scan with the `github.com/<handle>/` removal prints nothing.
- [ ] `docs/Living_Master_Plan.md` holds the three Task 4 lines and `docs/schema.md` the Task 5
  sentence (`grep -c` on each recorded).
- [ ] `pytest` over `tests/` exits 0 via the lease on the release commit.

## Source material

- `missions/v010/SPEC.md` §5.7, §5.8, §5.9, §5.10 R18-R20 and R25-R27; US11-US13.
- TJ's answer rows: `qitem-20261228183848-c96530b9069c2ba8` (Q1-Q3),
  `qitem-20261228184134-0e474ccc990fe628` (faction), `qitem-20261228162129-f45b5d1fe3e21ea2`
  (privacy-scan handle), relayed in `qitem-20261228184213-7989fbf8`.
- `CLAUDE.md` "LoreVault: project rules" (standing push go after the gate; portability).
- The run record for the lease command (not tracked).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.1.2 (slice 02: README, ROADMAP, CHANGELOG to flip).
- OPR.99.0.1.5 (slice 05: the fixture and its `SOURCES.yml` entry).
- TJ's answers, relayed by the lead (received 2026-12-28).

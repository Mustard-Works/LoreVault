---
id: OPR.99.0.4.4
slice: 04-lore-keeper-skill
mission: v040
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Write skills/lore-keeper/SKILL.md to the mission 5.6 procedure and a team-invented worked example under tests/fixtures/ingest/ with realistic short-form mentions, with tests that check the skill's structure and pin the example's statuses, queue entries, resolutions and autonomy rate."
depends_on: [OPR.99.0.4.2, OPR.99.0.4.3]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: lore_keeper_skill
parent: null
hacf_touches: [skills/lore-keeper/SKILL.md, "tests/fixtures/ingest/**", tests/test_ingest.py, SOURCES.yml]
hacf_oracle: [[python3, "-m", pytest, tests/test_ingest.py, "-q"], [python3, ".agents/scripts/hyper_data.py", validate]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: The lore-keeper skill and worked example

## Intent

Write `skills/lore-keeper/SKILL.md` to the mission §5.6 procedure and a team-invented worked example under `tests/fixtures/ingest/` (a short prose session log with realistic short-form mentions and its candidate file), with tests that check the skill's structure and pin the example's statuses, queue entries, resolutions and autonomy rate.

## Covers

US13, US15

## 1. The Confidence Mandate

**Score: 9/10.** The contract is fixed by mission §5.6 (the six sections), §5.7 (T8, T9) and
§5.12 (R72, R73, R75, R80, R85, R88). The example's exact outcomes are derived by the builder from
the gate as built and pinned; the proof explains each one by its rule.

## Mini-requirements

1. **US13, the skill.** Frontmatter `name: lore-keeper` and a one-paragraph `description`; the six
   §5.6 sections; preflight with `dirty_paths` and `ingested_sessions`; no `push`, no `--no-verify`,
   no raw `git` command; every `lorevault` name it uses imports; rollback is newest first, then
   recompile and `run_all_checks`.
2. **US15, the worked example.** `tests/fixtures/ingest/session-009.md` (prose) and
   `session-009.candidates.yaml` against the sample vault. It contains at least: one clean
   canonical event; short forms "Duke Aldric" and "Wren" as written; an unknown new NPC; a
   `state_change`; an appearance of the deceased duke. All names and places are the team's own
   invention (STORY-0004).
3. **T9.** Ingest into a `tmp_path` copy; pin every status, queued entry (rule, event, entity,
   summary) and resolution. Then add the suggested aliases to the copy's entities and re-ingest a
   fresh copy; pin the new canonical count.
4. **Data guard.** `SOURCES.yml` gains `tests/fixtures/ingest/**`, verdict `own`, provenance
   "team-invented worked example", checked by the builder.

## 3. Implementation Plan (Task List)

- [x] Task 1: Write `SKILL.md`.
- [x] Task 2: Write the session log and candidate file.
- [x] Task 3: Add the `SOURCES.yml` entry; run `hyper_data.py validate`.
- [x] Task 4: T8 (frontmatter parse, import check by AST over the snippet, forbidden strings) and T9.
- [x] Task 5: `hyper_ledger.py ensure-node lore_keeper_skill` (files `skills/lore-keeper/SKILL.md`,
  depends on `vault_ingest`, `vault_git_ops`, `vault_checks`); add `tests/fixtures/ingest/**` to
  `vault_ingest`.
- [ ] Task 6: Run `pytest tests/test_ingest.py -q` through the lease.

## 4. The Negative Space (Constraints)

- **DO NOT** copy any published setting's names or text; no faction from the handoff's examples.
- **DO NOT** let the skill set `status`, edit entities or existing events, or run git directly.
- **DO NOT** tell the agent to substitute ids for names it read in the log (Q2 = B).
- **DO NOT** write the example's outcomes into `tests/candidate_outputs/` or promote anything.

## Proof contract

- [ ] US13: T8 passes: frontmatter, sections, imports resolve, no forbidden strings.
- [ ] US15: T9 pins every status, queue entry and resolution of the worked example; the proof states canonical / total before and after adding the suggested aliases, and the rule behind each held event.
- [ ] `hyper_data.py validate` exits 0 with the new `SOURCES.yml` entry.
- [ ] `pytest tests/test_ingest.py -q` exits 0 via the lease.

## Source material

- `missions/v040/SPEC.md` §5.6, §5.7, §5.12.
- `tests/fixtures/sample_vault/` (read-only); `SOURCES.yml`.

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.4.2 (slice 02: the gate) and OPR.99.0.4.3 (slice 03: git ops).

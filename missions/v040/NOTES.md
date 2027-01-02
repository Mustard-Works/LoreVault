---
mission: OPR.99.0.4
name: v040
created: "2026-12-31"
---

# Notes - v040

Context and observations that help the mission but do not change its `SPEC.md` contract or its
`PROGRESS.md` acceptance checklist belong here. `hyper_lore.py note --mission <dir>` appends them.

## Notes

- 2026-12-31 - mission scaffolded.
- 2026-12-31 [field-note] (agent:hyper-resolve, slice OPR.99.0.4) Resolve compiled 6 slices from Draft cb620a3 and RedTeam 398a986 (17 findings ruled R71-R89; Q1=A widened to state_change to close RT-10 (R72), Q2=B, highs per red team). Ingest rule ids LV-ING-001..004. Node registration left to execute (ensure-node). Slice 05 waits on v030 slice 05; slice 06 on the v0.3.0 tag. Durable per-session report (RT-17) deferred. Lore ADR-0016..0022 PROPOSED. anchors: none
- 2026-12-31 [field-note] (agent:hyper-execute, slice OPR.99.0.4.1) Resolver reuses checks private helpers (_select, _json_list, _Entity, _resolve) so the merge walk has one source. broken_merge candidates name the entity the mention matched, not the chain break; the SPEC says only the merged id. Tests not run: lanes held to 01-04. anchors: none
- 2026-12-31 [field-note] (agent:hyper-execute, slice OPR.99.0.4.2) 02-ingest-gate: tests not run (host lanes held to 2027-01-04); code and T2-T4 checked by reading and py_compile only. RT-10 rule is one constant, ingest._STATE_CHANGE_HELD, tested in test_rt10_*. A delta LV-CHK-003 conflict can name an already-canonical event (the newer edge); section 5.3 queues it literally, so a queue entry may name a canonical event as well as the held candidate's LV-ING-003. anchors: none
- 2026-12-31 [field-note] (agent:hyper-execute, slice OPR.99.0.4.3) git_ops written and tests T5-T7 appended; NOT run (lanes held to 01-04). Unverified risk: commit --only on an unborn HEAD (test_us10_an_unborn_head_commits) - if host git refuses, finding for lead. _run is passed the work-tree top (realpath) after one rev-parse from vault_dir, so pathspecs are top-relative. anchors: none
- 2026-12-31 [field-note] (agent:hyper-execute, slice OPR.99.0.4.4) Slice 04: ensure-node --from-spec skips glob and owned paths, so the tests/fixtures/ingest/** glob was set on vault_ingest with --files (kept tests/test_ingest.py). The candidate example resolves "Wren" below the 0.50 suggestion floor (0.47): no suggestion is offered, so the DM adds that alias unprompted. Pins were derived by reading the gate; tests not run (lanes held to 01-04). anchors: none
- 2027-01-02 [field-note] (agent:hyper-execute, slice OPR.99.0.4.5) Lease queue was over 20 minutes for job lorevault-v040-05 (host busy); oracle and ruff recorded pending for slice 06, not a verdict. anchors: none

## Lore capture

- replans: <filled by the lead at mission close>
- stories: <STORY ids proposed by the scribe, or none>

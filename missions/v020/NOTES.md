---
mission: OPR.99.0.2
name: v020
created: "2026-12-31"
---

# Notes - v020

Context and observations that help the mission but do not change its `SPEC.md` contract or its
`PROGRESS.md` acceptance checklist belong here. `hyper_lore.py note --mission <dir>` appends them.

## Notes

- 2026-12-31 - mission scaffolded.
- 2026-12-31 [field-note] (agent:hyper-execute, slice OPR.99.0.2.1) tests: not run (host lanes held to 2027-01-04T05:08Z); pending. Checked by py_compile and a python import of StrictLoader only. Task 4 (lease run of tests/) left unticked. anchors: none
- 2026-12-31 [field-note] (agent:hyper-execute, slice OPR.99.0.2.2) tests: not run (host lanes held to 01-04); pending. Canary vault cannot put a sentinel in kind (an enum): key-set check pins its absence; CANARY-PROV on provenance added instead. Ledger node vault_queries was registered with no depends_on (slice has depends_on: []); mission 5.2 says depends_on vault_compiler. anchors: none
- 2026-12-31 [field-note] (agent:hyper-execute, slice OPR.99.0.2.3) tests: not run (host lanes held to 01-04); pending. Checked by py_compile, a smoke compile of the sample vault (observation_about rows as pinned) and hyper_data.py validate (exit 0). Sample vault feast is a flow-style line rewritten to hold about. anchors: none
- 2026-12-31 [field-note] (agent:hyper-execute, slice OPR.99.0.2.4) Slice 04: _RANKED_CTE gained o.id AS obs_id so the observer history filter joins the winning row (rn=1) to observation_about; canary vault observations now carry about lists. Tests unrun (lanes held to 01-04). anchors: none
- 2026-12-31 [field-note] (agent:hyper-execute, slice OPR.99.0.2.5) 05: hyper_readme.py check (no --release) fails once v0.2.0 is in README Built/ROADMAP Built while CHANGELOG [0.2.0] is undated; passes only when slice 06 dates it. Pre-release form can't keep Built/Planned as v0.1.0 did, because v0.1.0 is now a released tag. anchors: none

## Lore capture

- replans: <filled by the lead at mission close>
- stories: <STORY ids proposed by the scribe, or none>

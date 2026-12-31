**Context.** A correction through `supersedes` leaves the superseded edge `canonical`, so 001 and 003 compared the correction against the edge it corrects and quarantined the designed retcon path (RT-01). A merged alias id let a dead NPC or a split item escape 001 and 003 (RT-09).

**Decision.** Consistency checks compare **live** edges: `status: canonical` and not named in `supersedes` by any canonical edge. LV-CHK-001, 003, 005 (including its prior citations) and 006 use live edges only; 004 checks every canonical edge; 002 walks every row. Before 001 and 003, incident ids are replaced by the id their `merged_into` chain resolves to; a broken chain is left for 004.

**Consequences.** A superseding amendment never conflicts with the edge it replaces, and a superseded death sets no reference point. `docs/checks.md` states the definition (deviations V9, V10). Source: mission v030 §2 D1, D7a, §5.10 R50, R58.

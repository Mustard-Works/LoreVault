**Context.** LV-CHK-003 needs interval semantics for an ownership with no `world_end`: an instant, open-ended, or held until the next claim (RT-02, Q2). The draft's `[200, …]` notation contradicted its own instant rule.

**Decision.** An absent `world_end` is the single instant `[start, start]`; intervals are closed and overlap when `s1 <= e2 and s2 <= e1`. Held ownership must be recorded with an end. Taken as the red team's concrete fix under the lead's instruction; the open-ended (B) and succession (C) semantics are left for a later replan.

**Consequences.** Two open-ended acquisitions at different instants never collide, so 003 catches explicit overlapping intervals and same-instant claims only. This is the first 003 note in `docs/checks.md`. Source: mission v030 §2 D4, §5.10 R51.

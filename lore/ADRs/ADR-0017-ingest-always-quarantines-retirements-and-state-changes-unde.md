**Context.** Master Handoff rule 7 and Living Master Plan line 13 route lore retirements to quarantine; the v0.4.0 gate text lists only confidence, aliases and conflicts. RT-10: a canonical death `state_change` leaves the entity `active`, which blinds LV-CHK-001.

**Decision.** Q1 = A (lead), widened: a candidate whose `kind` is `retraction`, `amendment` or `state_change`, or whose `supersedes` is set, is always written `quarantined` with one `LV-ING-001` queue entry. `checks.Conflict` accepts `LV-CHK-00[1-6]|LV-ING-00[1-9]`; `run_all_checks` never emits `LV-ING-*`.

**Consequences.** No retirement or lifecycle change reaches canon without the DM, who also sets the entity's status. Every state change is a DM review. The queue namespace grows; v0.5.0's exporter must accept it. Source: mission v040 §2 D4, §5.12 R71, R72; deviation V4.

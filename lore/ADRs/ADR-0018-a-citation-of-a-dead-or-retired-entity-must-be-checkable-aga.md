**Context.** RT-02: LV-CHK-001 skips an appearance with no `world_time`, with an exempt role, or in an exempt kind, so the agent's choice of fields could put a dead NPC into canon with a clean delta.

**Decision.** A fifth gate condition: a candidate that cites an entity whose status is `deceased` or `retired` with a non-exempt role, in a non-exempt kind, must carry `world_time` on a calendar where that entity has a reference point (ADR-0011); otherwise it is quarantined with `LV-ING-002`. Exempt-role or exempt-kind citations give an `LV-ING-004` info advisory listed in the skill's report. Exemption sets are read from `checks.py`.

**Consequences.** The gate no longer depends on the agent supplying world time. The skill also forbids exempt roles and kinds as an escape. Source: mission v040 §5.3, §5.12 R73.

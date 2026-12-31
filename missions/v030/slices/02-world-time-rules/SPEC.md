---
id: OPR.99.0.3.2
slice: 02-world-time-rules
mission: v030
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Implement LV-CHK-001 (Q1 = B reference point and info) and LV-CHK-003 (Q2 = A instant ownership) on slice 01's live edges and merge resolver, with both handoff exemption tests."
depends_on: [OPR.99.0.3.1]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: vault_checks
parent: lorevault
hacf_touches: [src/lorevault/checks.py, tests/test_checks.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_checks.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: World-time rules LV-CHK-001 and LV-CHK-003

## Intent

Implement LV-CHK-001 (the lifecycle rule, with Q1 = B's reference point and `info`) and LV-CHK-003 (unique-item ownership, with Q2 = A's instant semantics) on slice 01's live edges and merge resolver, with both handoff exemption tests.

## Covers

US1, US3

## 1. The Confidence Mandate

**Score: 9/10.** The contract is fixed by these sections of the mission spec:
- §2: D2-D7a;
- §5.4: the two 001 rows, the 003 row, the formatting and the role exemption;
- §5.10: R50, R51, R57 and R58.

The lead decided Q1 = B. Resolve compiled Q2 as A, the red team's concrete fix (R51); B or C would
be a replan of this slice only.

## Mini-requirements

1. **US1, LV-CHK-001 `quarantine`.**
   - X is resolved (D7a) and has status `deceased` or `retired`.
   - X's reference point on calendar C is the max `world_start` over live `state_change` edges on
     C, with `world_time`, on which X holds a non-exempt role.
   - A live edge E on C with `world_time` and a non-exempt kind, on which X holds a non-exempt
     role, with `world_start` > the reference point, gives one conflict with `event_id` E and
     `entity_id` X. The summary is the §5.4 template.
2. **US1, the exemptions.** No conflict fires when:
   - every role X holds on E is in {`flashback`, `corpse`, `memory`, `undead`, `mentioned`};
   - E's kind is `rumor`, `amendment` or `retraction`;
   - the start ≤ the reference point;
   - the calendar differs;
   - E has no `world_time`;
   - E is quarantined or superseded.

   `guest` together with `memory` still fires.
3. **US1, the reference point.**
   - A later `state_change` naming X only as `mentioned` does not move it.
   - A superseded `state_change` sets none.
   - An appearance under a merged id that resolves to X fires, with `entity_id` = X.
4. **US1, Q1 = B `info`.**
   - When: X is `deceased` or `retired`, has no reference point on any calendar, and has at least
     one live edge with a non-exempt kind on which it holds a non-exempt role.
   - Result: one `info`, with `event_id` = the smallest such edge id and the §5.4 template.
   - Its trigger cases include a `state_change` without `world_time`, and one where X is only
     `mentioned`.
   - X with no qualifying appearance is silent.
5. **US3, LV-CHK-003.**
   - Ownership claims are defined per D3, on resolved ids, with intervals per D4: an absent end is
     an instant; the interval is closed; an edge with `end < start` is skipped.
   - Distinct owners of one item whose intervals overlap on one calendar give one conflict per
     (item, newer edge, older edge). `event_id` is the newer edge (higher `session_recorded`, then
     higher id) and `entity_id` is the item.
   - Two owners in one edge collide on that edge.
6. **US3, the exemptions and silence.** No conflict fires when:
   - the item has the tag `non_unique`, or the status `destroyed` or `consumed`;
   - the intervals only touch (`[100,199]` and `[200,260]`);
   - both claims are instants at different starts;
   - the owner is the same;
   - the calendars differ;
   - the older claim is superseded by an `amendment`.

   The item split across a merged id and its target collides.

## 3. Implementation Plan (Task List)

- [ ] Task 1: `_chk_001`: resolved incidences per live edge, the reference points per (X,
  calendar), the `quarantine` pass, then the `info` pass.
- [ ] Task 2: `_chk_003`: collect claims as (item, owner, edge, calendar, start, end), group them
  by (item, calendar), pairwise overlap, and emit on the newer edge.
- [ ] Task 3: Tests:
  - T1: every US1 case, including handoff acceptance 2's `flashback`;
  - T3: every US3 case, including handoff acceptance 2's `non_unique`.

  Each "fires" test asserts the entire list.
- [ ] Task 4: Run `tests/test_checks.py` and the whole suite through the lease.

## 4. The Negative Space (Constraints)

- **DO NOT** read an edge without `world_time` as world 0, or compare across calendars.
- **DO NOT** count a superseded or non-canonical edge as a reference point, a claim or an
  appearance.
- **DO NOT** treat an absent `world_end` as open-ended (Q2 = A, R51).
- **DO NOT** apply 001 to `destroyed` or `consumed` entities, or read any status as time-aware.
- **DO NOT** change slice 01's rules or helpers' contracts. A needed change goes back to the lead.

## Proof contract

- [ ] `pytest tests/test_checks.py` exits 0 via the lease, with T1 covering every US1 case (`flashback` = handoff acceptance 2) and the Q1 = B `info` cases.
- [ ] T3 covers every US3 case (`non_unique` = handoff acceptance 2), including touching intervals, two instants, the superseding amendment and the merged-item collision.
- [ ] The whole suite exits 0 via the lease.

## Source material

- `missions/v030/SPEC.md` §2 (D2-D7a), §5.4, §5.6 (T1, T3), §5.10 (R50, R51, R57, R58).
- `docs/handoff/v0.3.0.md` (LV-CHK-001 and 003, acceptance 2).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.3.1 (slice 01: `checks.py`, the live-edge set and the merge resolver).

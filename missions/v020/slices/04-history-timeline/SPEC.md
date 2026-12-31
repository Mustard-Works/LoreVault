---
id: OPR.99.0.2.4
slice: 04-history-timeline
mission: v020
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Add get_entity_history (incidences for the dm, the winning observation's about list for every other observer) and get_timeline with a validated order key on slice 02's read paths, and extend the canary sweep to all three functions (PROVISIONAL on Q1, Q2)."
depends_on: [OPR.99.0.2.2, OPR.99.0.2.3]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: vault_queries
parent: lorevault
hacf_touches: [src/lorevault/queries.py, src/lorevault/__init__.py, tests/test_queries.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_queries.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: Entity history and timeline (PROVISIONAL Q1, Q2)

## Intent

Add `get_entity_history` and `get_timeline` on slice 02's two read paths: entity history through `incidences` for the dm and through the winning observation's `about` list for every other observer, a timeline ordered by a validated key, and the canary sweep extended to all three functions.

## Covers

US3, US5, US6, US7

## 1. The Confidence Mandate

**Score: 9/10.** Contracts are pinned in mission §2.1, §5.4 and §5.5. **PROVISIONAL:**

- **Q2 = A.** A non-dm history reads `observation_about` for the winning observation. Under
  **Q2 = B**: a non-dm call raises `ValueError("entity history for a non-dm observer needs
  observations that name their entities; see v0.5.0")`, US5's non-dm acceptance is that
  refusal, and this slice no longer depends on slice 03.
- **Q1 = A.** The dm history covers every visible edge. Under **Q1 = B** it covers only edges with
  a winning dm observation (slice 02's inner join); the dm still follows `incidences`.

## Mini-requirements

1. US5 `[Q2]`: on the sample vault, `party`'s history of `npc:lord_vance` is `[]` at 12 and holds
   `evt:duke_poisoned` at 14; of `faction:rival_faction`, holds it at 12 and is `[]` at 14
   (current belief, R39); observer-view rows have the observer-row keys and no `roles`.
2. US5 (dm) `[Q1]`: `dm`'s history of `npc:lord_vance` at 12 holds `evt:duke_poisoned` as a canon
   row plus `roles == ["poisoner"]`; an entity with two roles on one edge lists both, sorted.
3. US6: `get_timeline` returns the same edge set as `what_does_observer_know` for the same
   arguments; `order_by="world_start"` puts `null` world times last and breaks ties by
   `world_end` (`null` last), the session key, then `edge_id`; `"known_from_session"` orders by the
   session key then `edge_id`; on a canon row the session key is `COALESCE(known_from_session,
   session_recorded)`.
4. US6: `order_by="world_start; DROP TABLE hyperedges"` and any other value raise `ValueError`
   naming the two allowed values, and `hyperedges` still exists.
5. US3: the slice-02 quarantine vault shows both new functions omit the quarantined edge by
   default, include it with `include_quarantined=True` (keyword-only), and never return the
   retracted one.
6. US7 (R43): mission §5.6 test 6's canary sweep, extended to `get_entity_history` (over every
   canary entity id) and `get_timeline` (both `order_by` values), finds zero foreign canaries and
   exact key sets.
7. Inputs: empty `entity_id` → `ValueError`; unknown entity → `[]`; the slice-02 observer and
   session checks apply to both functions.

## 3. Implementation Plan (Task List)

- [ ] Task 1: `_ORDER_BY` fixed dict of two `ORDER BY` texts using `(x IS NULL, x)` (no `NULLS`);
  `_check_order_by()`.
- [ ] Task 2: `get_timeline(conn, observer_id, as_of_session, order_by="world_start", *,
  include_quarantined=False)` on the slice-02 paths.
- [ ] Task 3: `get_entity_history(conn, entity_id, observer_id, as_of_session, *,
  include_quarantined=False)`: canon view filters on `incidences.entity_id` and adds `roles`;
  observer view `[Q2]` joins the winning observation (`rn = 1`) to `observation_about`.
- [ ] Task 4: Export both in `src/lorevault/__init__.py` `__all__`.
- [ ] Task 5: `tests/test_queries.py`: tests for requirements 1-7; extend the canary sweep.
- [ ] Task 6: Run the whole `tests/` tree through the lease.

## 4. The Negative Space (Constraints)

- **DO NOT** read `incidences` on the observer path, or `about` on the canon path.
- **DO NOT** let a non-winning observation's `about` select an edge.
- **DO NOT** put `order_by` or any argument into SQL text; **DO NOT** use `NULLS` or JSON
  functions.
- **DO NOT** follow `supersedes`, `merged_into` or aliases; match `entity_id` exactly.
- **DO NOT** change slice 02's row keys or the v0.1.0/`observation_about` schema.

## Proof contract

- [ ] `pytest tests/test_queries.py` exits 0 via the lease, with named tests for requirements 1-7.
- [ ] The US5 test shows the session-12/14 flip for both `npc:lord_vance` and `faction:rival_faction` for `party`, and the dm `roles`.
- [ ] The SQL-injection test shows `ValueError` and `hyperedges` still present afterwards.
- [ ] The extended canary sweep reports its counts across all three functions and zero foreign canaries.
- [ ] `grep -n -E 'NULLS|json_' src/lorevault/queries.py` finds nothing; the whole suite exits 0 via the lease.

## Source material

- `missions/v020/SPEC.md` §2.1, §5.4, §5.5, §5.6 (tests 2, 4, 5, 6, 10), §5.10 R29, R39, R43.
- `docs/handoff/v0.2.0.md` (signatures).

## Intent visual

N/A (non-visual slice).

## Status

- compiled (PROVISIONAL on Q1 = A, Q2 = A)

## Dependencies

- OPR.99.0.2.2 (slice 02: the read paths, validation and the canary vault builder).
- OPR.99.0.2.3 (slice 03: `observation_about`) `[Q2]`; under Q2 = B this dependency is removed.

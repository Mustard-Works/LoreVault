**Context.** v0.4.0's ingest gate was stated as "zero quarantine-severity conflicts". A conflict's `event_id` is not always the candidate (001, 002 (b), 003's tie-break), and a whole-index count blocks every ingest after the first canonical conflict (RT-03).

**Decision.** The gate is a delta: a candidate introduces a quarantine conflict iff `set(run_all_checks(after)) - set(run_all_checks(before))` contains one with `severity == "quarantine"`. `Conflict` stays the handoff's frozen, hashable dataclass, and summaries are deterministic templates, so the difference is exact. A candidate that changes an existing conflict's summary counts as introducing one.

**Consequences.** One bad canonical edge no longer quarantines all later ingest, and no filter on `event_id` is needed. `docs/checks.md` states the sentence verbatim and names, per rule, the edge `event_id` points to. Source: mission v030 §5.7, §5.10 R52; deviation V11.

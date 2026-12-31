---
id: OPR.99.0.4.2
slice: 02-ingest-gate
mission: v040
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Implement load_candidates and ingest_session: all-or-nothing validation, staged per-candidate decisions by the delta gate plus the Q1 = A retirement and RT-02 citation conditions, LV-ING-001 to LV-ING-004 with the held-candidate invariant, round-tripped emission, locked self-undoing writes, and widen checks.Conflict to LV-ING-00[1-9]."
depends_on: [OPR.99.0.4.1]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: vault_ingest
parent: lorevault
hacf_touches: [src/lorevault/ingest.py, src/lorevault/checks.py, tests/test_ingest.py, tests/test_checks.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_ingest.py, tests/test_checks.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: The ingest gate and writer

## Intent

Implement `load_candidates` and `ingest_session` in `ingest.py`: all-or-nothing validation, staged per-candidate decisions by the delta gate plus the Q1 = A retirement and RT-02 citation conditions, the `LV-ING-001` to `LV-ING-004` conflicts with the held-candidate invariant, round-tripped emission, locked writes that undo themselves on failure, and widen `checks.Conflict` to the `LV-ING-00[1-9]` namespace.

## Covers

US5, US6, US7, US8, US9, US14

## 1. The Confidence Mandate

**Score: 9/10.** The contract is fixed by these sections of the mission spec:
- §2: D1-D10 and D21;
- §5.3: `IngestResult`, the five conditions, reference points, the queued conflicts and their
  summaries;
- §5.4; §5.12: R71-R73, R76, R77, R79.

The one judgement is the reference-point mirror (ADR-0011), pinned by a test that compares it with
LV-CHK-001 on the same vaults.

## Mini-requirements

1. **`checks.Conflict` (R71).** `_RULE_ID` becomes `LV-CHK-00[1-6]|LV-ING-00[1-9]` (still
   `fullmatch`); docstring and error text name both. `test_checks.py`'s bad-id list keeps
   `LV-CHK-007` and adds `LV-ING-000`; one test accepts `LV-ING-001`. Nothing else in `checks.py`
   changes.
2. **`load_candidates(path)` (D3).** UTF-8 YAML through `schema.StrictLoader`; the top level must
   be a list of mappings (else `ValueError`); returns plain dicts.
3. **US8, validation (D2, D6, D9).** Before any write: types; `status` absent; `confidence`
   present; `session_recorded` absent or equal; id grammar, not `provisional`, unique against vault
   and batch; D9 names unique among candidates and against every existing `events/` file
   case-folded; `parse_event` after resolution; the vault compiles. Any failure raises and changes
   nothing but the lock (D21).
4. **US5-US7, US9, the decision (D4, D5).** Staging copy in one `TemporaryDirectory`; per candidate
   in order, compile *before* and *after*, `delta` = set difference of `run_all_checks`; conditions
   1-5; stage the decided file with its status. The vault's own `lorevault.db` is never touched.
5. **Conditions 4 and 5.** Retirement: `kind` in {`retraction`, `amendment`, `state_change`} or
   `supersedes` set → `LV-ING-001`. Gone-entity citation without a checkable world time →
   `LV-ING-002`; exempt role or kind → `LV-ING-004` advisory. Exemption sets are read from
   `checks._GONE`, `_EXEMPT_ROLES`, `_EXEMPT_KINDS`.
6. **The invariant (R79).** Each quarantined candidate gets `LV-ING-003` with the §5.3 reason
   vocabulary when no other queued entry names it.
7. **Writes (D7, R77).** `O_EXCL` event files, then one `append_quarantine_queue` call; any
   failure unlinks this call's files and re-raises. `fcntl.flock` on `quarantine/ingest.lock` from
   the first read to the last write.
8. **US14, emission (D10).** `yaml.safe_dump` with the §2 D10 arguments, keys in
   `docs/schema.md` order, re-read through `load_record` and `parse_event` and asserted equal.
9. **`IngestResult`** fields exactly as §5.3; `resolutions` one per distinct mention, first-seen
   order.

## 3. Implementation Plan (Task List)

- [x] Task 1: Widen `_RULE_ID` and the `Conflict` docstring; update `test_checks.py`'s bad-id list.
- [x] Task 2: `load_candidates` and the validation pass (no writes).
- [x] Task 3: Staging, the per-candidate delta, reference points and conditions 1-5.
- [x] Task 4: The `LV-ING-*` conflicts, the invariant and `IngestResult`.
- [x] Task 5: Emission with round-trip, the lock, `O_EXCL` writes, the undo path, the queue append.
- [x] Task 6: Tests T2, T3, T4 in `tests/test_ingest.py`; `detected_at` via a monkeypatched
  `checks._utcnow`; failures injected by monkeypatching the write and the queue writer.
- [ ] Task 7: Run `pytest tests/test_ingest.py tests/test_checks.py -q` through the lease. (deferred by the lead's ruling: host lanes held to 2027-01-04; not run)

## 4. The Negative Space (Constraints)

- **DO NOT** write to the vault before every candidate is decided, or overwrite any file.
- **DO NOT** edit an entity file, an existing event file or an existing queue entry.
- **DO NOT** let `run_all_checks` emit `LV-ING-*`, or change any rule in `checks.py`.
- **DO NOT** queue `info` or `warn` conflicts, or put a canonical candidate in the queue.
- **DO NOT** read or write the vault's own `lorevault.db`.
- **DO NOT** import `subprocess` in `ingest.py`.

## Proof contract

- [ ] US5: a `0.85` clean candidate is written `canonical` with ids substituted and `session_recorded` filled; the vault compiles; no queue file exists.
- [ ] US6: confidence `0.84`, an unknown mention, an LV-CHK-001 appearance, and the three LV-ING-002 cases are each `quarantined` with an entry naming the candidate; `mentioned` and `rumor` give LV-ING-004 advisories; a pre-existing conflict does not block an unrelated candidate; the reference-point mirror agrees with LV-CHK-001.
- [ ] US7: retraction, amendment without `supersedes`, `supersedes`, `state_change`, and a same-batch retraction each give one LV-ING-001.
- [ ] US8: every listed rejection leaves bytes and mtimes unchanged except the lock; injected write and queue failures unlink created files.
- [ ] US9: the LV-CHK-003 pair flips with list order; a `supersedes` on an earlier quarantined candidate gives no LV-CHK-002 "missing".
- [ ] RT-09: cases (a) and (b) each queue LV-ING-003 for the held candidate.
- [ ] US14: two copies give byte-identical event and queue files; the misreadable strings round-trip.
- [ ] `Conflict("LV-ING-001", …)` is accepted and `LV-ING-000`, `LV-CHK-007` are refused; `pytest tests/test_ingest.py tests/test_checks.py -q` exits 0 via the lease.

## Source material

- `missions/v040/SPEC.md` §2 (D1-D10, D21), §5.3, §5.4, §5.12 (R71-R73, R76, R77, R79).
- `missions/v030/SPEC.md` §5.5 (queue contract) and R52, R57 (read-only).
- `src/lorevault/checks.py`, `schema.py`, `compiler.py`; `docs/schema.md` (key order).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.4.1 (slice 01: the resolver).

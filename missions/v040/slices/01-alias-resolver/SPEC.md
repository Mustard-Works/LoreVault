---
id: OPR.99.0.4.1
slice: 01-alias-resolver
mission: v040
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Create src/lorevault/ingest.py with norm, deterministic provisional ids, the Resolution dataclass and resolve_entity, the handoff's exact-match resolver under Q2 = B, where every non-exact mention is held as a provisional id with ranked suggestions."
depends_on: []
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: compiled
node_id: vault_ingest
parent: lorevault
hacf_touches: [src/lorevault/ingest.py, tests/test_ingest.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_ingest.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: The alias resolver

## Intent

Create `src/lorevault/ingest.py` with `norm`, deterministic provisional ids, the `Resolution` dataclass and `resolve_entity`, the handoff's exact-match resolver under Q2 = B, where every non-exact mention is held as a provisional id with ranked suggestions.

## Covers

US1, US2, US3, US4

## 1. The Confidence Mandate

**Score: 9/10.** The contract is fixed by these sections of the mission spec:
- §2: D11 normalisation, D12 merged chains, D13 provisional ids, D14 ambiguity;
- §5.2: the `Resolution` dataclass and steps 0-3;
- §5.12: R74 (Q2 = B) and R84.

The ratio thresholds (`0.90` near match, `0.50` suggestion floor, at most 3 suggestions) are mission
constants. Nothing here depends on Git or on the gate.

## Mini-requirements

1. **`norm`.** `" ".join(unicodedata.normalize("NFKC", s).casefold().split())`, private.
2. **Provisional ids (D13).** `provisional:<slug>_<h>`: `h` = first 8 hex of
   `sha256(norm(mention).encode("utf-8"))`; `slug` = `norm(mention)` NFKD-folded to ASCII, every run
   outside `[a-z0-9]` → `_`, stripped of `_`, cut to 40. Empty slug → `provisional:<h>`. A mention
   already prefixed `provisional:` is returned as written. The result matches `schema.ID_PATTERN`.
3. **US1, exact steps.** Step 0 (verbatim id) → `id`; step 1 (`norm` equals `norm` of id or name)
   → `id` or `name`; step 2 (`norm` equals `norm` of an alias) → `alias`. `reason None`, no
   candidates, `ratio None`.
4. **US2, ambiguity (D14).** More than one entity at step 1 or 2 → `provisional`, reason
   `ambiguous`, the matched ids sorted in `candidates`. No fall-through.
5. **US3, no link (Q2 = B).** Step 3 ratios with `difflib.SequenceMatcher(None, a, b,
   autojunk=False)` on `norm` forms, max over name and aliases, never the id. `near_match` when any
   entity reaches `>= 0.90` (all of them as candidates); else `no_match` with up to 3 suggestions at
   `>= 0.50`; both sorted by ratio descending then id; `ratio` = best ratio.
6. **US4, merges (D12).** A resolved `merged` entity follows `merged_into` to its end; a broken
   chain (null, missing, loop) → `provisional`, reason `broken_merge`, the merged id in
   `candidates`.
7. **Read path.** Plain `SELECT`s on a fresh cursor; the caller's `row_factory`, `text_factory`,
   `total_changes` and `in_transaction` unchanged (ADR-0008). `TypeError` for a non-`str` mention,
   `ValueError` for an empty or whitespace-only one.

## 3. Implementation Plan (Task List)

- [ ] Task 1: Create `ingest.py` with the module docstring, the §5.1 import list, `Resolution` and
  the two private helpers (`_norm`, `_provisional_id`).
- [ ] Task 2: Implement `resolve_entity` steps 0-2 and ambiguity, then step 3 and suggestions,
  then merge following.
- [ ] Task 3: Create `tests/test_ingest.py` with T1 on the compiled sample vault (a `tmp_path`
  copy) and small synthetic vaults; compute the Duke Alaric ratios in the test.
- [ ] Task 4: Register the node with `hyper_ledger.py ensure-node vault_ingest` (Atomic, parent
  `lorevault`, files `tests/test_ingest.py`, depends on `vault_compiler`, `vault_schema`,
  `vault_checks`).
- [ ] Task 5: Run `pytest tests/test_ingest.py -q` through the lease.

## 4. The Negative Space (Constraints)

- **DO NOT** link a mention by ratio, ever (Q2 = B).
- **DO NOT** match the id in step 3, or pick one of several entities.
- **DO NOT** import `subprocess`, or anything outside §5.1's list.
- **DO NOT** change the caller's connection or write to the index.
- **DO NOT** edit the sample vault.

## Proof contract

- [ ] US1: the three handoff-acceptance-1 mentions resolve with methods `id`, `name`, `alias` and no candidates.
- [ ] US2: a shared alias and a shared name each give `provisional`/`ambiguous` with both ids, and step 1 does not fall through.
- [ ] US3: "Duke Alaric of Marrow" and "Duke Aldrik of Marrow" give `near_match` with `npc:duke_aldric`; "Duke Aldric" gives `no_match` with it among the suggestions; ratios computed in the test.
- [ ] US4: a resolving chain links to the final id; null, missing and loop chains give `broken_merge`.
- [ ] Provisional ids are deterministic, within `schema.ID_PATTERN`, and `provisional:` mentions are kept.
- [ ] `pytest tests/test_ingest.py -q` exits 0 via the lease (or the busy/held state is recorded, never a verdict).

## Source material

- `missions/v040/SPEC.md` §2 (D11-D14), §5.2, §5.12 (R74, R84).
- `docs/handoff/v0.4.0.md` ("Alias Resolution"); `src/lorevault/schema.py` (`ID_PATTERN`).
- `tests/fixtures/sample_vault/entities/` (read-only).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- None inside this mission. Builds on v0.3.0 slices 01-04 as audited.

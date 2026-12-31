# RedTeam_Report: LoreVault v0.2.0 (Epistemic Query Engine & Leakage Firewall)

**Purpose.** Adversarial review of `spec/active/Draft_PRD.md` (commit `85d84a0`, branch
`feature/v0.2.0`). This is the input to `/hyper-resolve`. Planning only: nothing here asks for a
build.

**Read.** `spec/active/Draft_PRD.md`; `docs/handoff/v0.2.0.md` (input of record, read-only);
`docs/handoff/v0.5.0.md` and `v1.0.0.md` (consumers only); `docs/schema.md`;
`src/lorevault/compiler.py`; `src/lorevault/__init__.py`; `tests/test_compiler.py:18,342-377`;
`tests/fixtures/sample_vault/` (all three events, `lord_vance`, `rival_faction`);
`spec/compiled/architecture.yml`.

**Tools.**
- `python3 .agents/scripts/hyper_lore.py list --json`: nine nodes (ADR-0001..0005,
  STORY-0001..0004), **all `PROPOSED`, all `origin: agent`**. No CANON node, no `user-decision`
  node and no graveyard node exists, so R23 binds nothing here. The findings cite ADR-0003,
  ADR-0005 and STORY-0004 as context only, not as constraints.
- `python3 .agents/scripts/hyper_codegraph.py search --pattern observations --json`: `status:
  stale_index`, no index recorded. The blast radius below comes from the ledger, `files:` globs
  and direct reads instead.
- `python3 .agents/scripts/hyper_ledger.py impact --nodes vault_schema` →
  `blast_radius: ["vault_compiler", "vault_schema"]` (the draft measured `vault_compiler` only).

**Severity count:** Critical 0 · High 2 · Medium 5 · Low 8 (15 findings).

## Findings summary

| ID | Sev | Section | Finding | Q1/Q2 dependence |
|---|---|---|---|---|
| RT-01 | High | §1, D1, §5.4 | DM-authored fields (`edge_id`, `kind`, `status`, `world_*`) are on the observer row, so "absence is the firewall" leaks through them | None |
| RT-02 | High | §2, §5.4, §5.5 | The 2×2 of Q1 × Q2 is not specified for the dm (entity history, row keys) | Exists in 3 of 4 cells |
| RT-03 | Medium | Q2-A, §5.2, §8 | Q2 = A fails an existing v0.1.0 test (`test_compiler.py:365-374` rejects any extra SQLite object), contrary to "existing expected rows do not change" | Q2 = A only |
| RT-04 | Medium | Q2-A | `about` has no validation rules: a duplicate entry raises a raw `IntegrityError`, not `SchemaError` | Q2 = A only |
| RT-05 | Medium | §5.1, §5.5 | The observer path ignores `session_recorded` and the canon path filters on it, so the two views disagree at the same session | Q1 = A only |
| RT-06 | Medium | US8, §5.1 | Results are wrong under a caller's `row_factory` or `text_factory`; US8 tests only that they are unchanged | None |
| RT-07 | Medium | US7, §5.6 | The substring firewall sweep fails on shared projection text, misses paraphrase, and runs over observers with no data | None |
| RT-08 | Low | §5.1 | The SQLite 3.25 guard does not cover `NULLS LAST` (3.30) or JSON1 (`json_group_array`) | None |
| RT-09 | Low | §5.5 | `as_of_session` has no upper bound; > 2^63-1 raises `OverflowError` from binding | None |
| RT-10 | Low | §2 Q1, §6 | `"dm"` is a string convention, not access control; that is not stated for v1.0.0's CLI and Tablehand | Sharper under Q1 = A |
| RT-11 | Low | §8, §5.x | No size or latency NFR; `incidences` and `observation_about` have no `entity_id` index | Index part: Q2 = A |
| RT-12 | Low | US5 | "Winning observation only" entity history erases earlier beliefs; is that what v0.5.0's journals want? | Q2 = A only |
| RT-13 | Low | §5.2 | Blast radius measured on `vault_compiler` only; the code graph is unindexed | Q2 = A |
| RT-14 | Low | §5.8 gate 7 | `git grep` cannot tell "outside the CHANGELOG's deviation note" | None |
| RT-15 | Low | D4 | A later retraction silently rewrites every past view; this needs a sentence on the read side, not only in Risks | None |

## Effect of TJ's open answers

- **Q1 = A (canon view):** RT-02 and RT-05 apply, and RT-10 gets sharper because `"dm"` returns
  the whole canon. **Q1 = B:** RT-05 disappears (both paths filter on `known_from_session` only).
  RT-02 still applies, because B's dm row still carries `summary` and `incidences`, so B is not
  "one code path" (§2 Q1-B vs §5.4).
- **Q2 = A (`about`):** RT-03, RT-04, RT-12 and the index half of RT-11 apply. **Q2 = B:** those
  four go away; RT-02 still applies for the dm. **Q2 = C:** I agree with the draft that it
  leaks. US5's session-12 Vance check fails by construction; reject it.
- **Unchanged by either answer:** RT-01, RT-06, RT-07, RT-08, RT-09, RT-14, RT-15. The two
  Highs do not wait on TJ. RT-01 is open under every answer. RT-02 needs resolve to write out the
  cells for whichever answers come back.
- My read on the recommendations: A/A is coherent once RT-02 to RT-05 are fixed. B/B is the
  smallest safe build. I raise no objection to either recommendation.

---

### 1. Introduction & Goals Analysis

* **Clarifying Questions:**
  - "Absence is the firewall" claims a non-dm result holds only rows the observer owns. But D1
    puts `edge_id`, `kind`, `status`, `world_calendar`, `world_start` and `world_end` on every
    observer row, and all six are written by the DM, not the observer. Which of them does the
    product accept as a known side channel, and where is that written for vault authors? (RT-01)
  - The handoff's objective says no "future reveals". Does "future" mean after `as_of_session` by
    `known_from_session` only, or also an edge whose `session_recorded` is later? (RT-05)
* **What-If Scenarios:**
  - **RT-01.** A DM names an event `evt:vance_poisons_duke` (ADR-0005's grammar allows it) and
    gives the party a session-12 "suspects the Ashen Hand" observation. Every party query at
    session 12 returns `edge_id: "evt:vance_poisons_duke"`. US1's leak check would catch this on
    the sample vault, but only because the sample id happens to be spoiler-free. Nothing protects
    a real vault.
  - **RT-01.** `kind: rumor` on a party row tells a recap agent that the DM treats the party's
    "certain" knowledge as rumour. `world_start: 412` tells the party *when* an event happened in
    the world, which the party may not know (D1 says it "reveals when, not who", but "when" is
    itself DM truth). With `include_quarantined=True`, `status: quarantined` tells the party the
    DM has not vetted the event.
* **Points for Improvement:**
  - **RT-01 (High).** Pick one per field and write it down:
    (a) keep the field, and add a vault-authoring rule to `docs/queries.md` and `docs/schema.md`
    ("an event's `id`, `kind` and `world_time` are visible to every observer of it; never put a
    secret in them"); or
    (b) drop it from the observer row (`kind`, `status`; `world_*` too if observer-scoped time
    is wanted later, but `get_timeline` needs an order key, so (a) fits `world_*`).
    Whichever is chosen, extend US1/US7 so the tmp-path fixture includes a spoiling edge id, and
    assert the documented behaviour: present under (a), absent under (b). A v0.3.0 lint for
    spoiling ids is a possible follow-up for the lead to note. It is not in scope here.

### 2. Confidence Mandate (Q1, Q2, D1-D6) Analysis

* **Clarifying Questions:**
  - **RT-02.** Under **Q1 = B**, what does `get_entity_history(conn, e, "dm", s)` do? §5.5
    defines the canon view by `incidences`, but B has no canon view. Under B + Q2 = A, does the
    dm follow `about` on its own observations, or incidences? Under B + Q2 = B, does the dm
    raise `ValueError` like everyone else (the message says "needs the dm view")?
  - **RT-02.** Under Q1 = B, §5.4 says the dm row is the observer row "plus the dm-only keys",
    and §2 says "the dm row still carries `summary` and `incidences`". Which keys exactly, in what
    order, and is `session_recorded`/`supersedes` among them? If they differ from the observer
    row, B needs two SQL strings too, and its "one code path" advantage is overstated.
  - **RT-04.** Under Q2 = A: are `about` entries ids under ADR-0005's grammar? Is a duplicate
    within one observation an error? Is `about: []` the same as absent? May a `dm` observation
    carry `about`, and what does it mean if it does under Q1 = A, where the dm follows
    incidences?
  - D3: should a `retracted` event really be invisible to the dm with no switch? v0.3.0's
    consistency checks and v0.5.0's DM bundle might want it. That is not a v0.2.0 change, but
    `docs/queries.md` should say it was deliberate.
* **What-If Scenarios:**
  - **RT-04.** An author writes `about: [npc:lord_vance, npc:lord_vance]`. Under Q2 = A the
    compiler inserts both into `observation_about` with `PRIMARY KEY (observation_id,
    entity_id)`. The compile dies with `sqlite3.IntegrityError`, which breaks `docs/schema.md`
    ("Every failure is a `SchemaError` with a `.path`").
  - **RT-02.** A builder takes the slice-03 spec under Q1 = B, Q2 = A and must invent the dm's
    entity history. Two builders would ship two behaviours.
* **Points for Improvement:**
  - **RT-02 (High).** Resolve writes a 2×2 table (Q1 A/B × Q2 A/B) giving, for the dm and for a
    non-dm observer: the row keys of each function, the entity-history source (incidences /
    `about` / `ValueError`), and the test that pins it. Then cut the cells TJ's answers rule out.
  - **RT-04 (Medium).** Give `about` the same rules as `incidences`: each entry an id
    (ADR-0005); a duplicate is a `SchemaError` naming the path and field; `[]` and absent are
    equal; same for `dm` observations. Add the cases to `tests/test_schema.py`.

### 3. Scope Analysis

* **Clarifying Questions:**
  - "Per-observer entity records ... No function here returns an `entities` row." v0.5.0 omits
    "entities with zero `party` observations". With Q2 = B, v0.5.0 inherits an open leak question
    (the draft says so). Should the v0.2.0 CHANGELOG or Living Master Plan record that as a
    **blocking** question for v0.5.0, not just a note?
  - Observer hierarchies are out. `pc:wren_ashgrove` attends the feast (incidence role `guest`),
    but only `party` observes it. Should `docs/queries.md` state that a PC observer sees nothing
    of what its party saw?
* **What-If Scenarios:**
  - A recap agent asks for `pc:wren_ashgrove` at session 12 and gets `[]`, then reads that as
    "Wren knows nothing" and writes the recap. That is an exact-match semantics surprise, not a
    leak.
* **Points for Improvement:**
  - Write the exact-match observer rule and its consequence (no inheritance from `party`) in
    `docs/queries.md`. This is documentation, not a feature.

### 4. User Stories Analysis

* **Clarifying Questions:**
  - US5 (Q2 = A): the party's history of `faction:rival_faction` "is empty at 14". Is entity
    history meant as *current belief* (winning observation only) or *belief history* (every
    observation that ever named the entity)? (RT-12)
  - US7 says "no value contains another observer's projection". In the sample vault only
    `party` and `dm` observe anything, so the sweep for `faction:rival_faction`,
    `pc:wren_ashgrove` and `nobody` runs on empty results. What does it prove for them? (RT-07)
  - US8 pins `row_factory` and `in_transaction`. What does a function return when the caller's
    connection already has `row_factory = sqlite3.Row` or a dict factory, or
    `text_factory = bytes`? (RT-06)
* **What-If Scenarios:**
  - **RT-12.** v0.5.0 builds a party journal of the Ashen Hand from `get_entity_history` at
    session 14. The session-12 suspicion, which the party really did hold, is gone. That may be
    wanted (no stale beliefs) or not (a journal is a history). Either way it is a product
    semantic, and the stories do not decide it.
  - **RT-07.** Two observers legitimately share text, for example `party` and `pc:wren_ashgrove`
    both "The party attends the feast." The sweep flags the PC's own row as a leak of the
    party's projection, and the test fails on correct output. The reverse also happens: a party
    projection that paraphrases the dm projection ("Vance dosed the chalice") passes a
    containment check.
* **Points for Improvement:**
  - **RT-12 (Low).** Have resolve state "current belief" explicitly in US5, and add one line to
    `docs/queries.md` so v0.5.0's architect inherits the choice rather than the ambiguity.
  - **RT-07 (Medium).** Build the US7 sweep on a tmp-path vault with **canary tokens**: every
    dm projection, summary, incidence entity id and each observer's projection carries a unique
    sentinel (`CANARY-DM-<edge>`, `CANARY-SUM-<edge>`, `CANARY-OBS-<observer>-<edge>`). Give
    every swept observer at least one observation, and include one shared-text pair. Assert that
    no foreign canary appears, and keep the exact key-set assertion. Run the sample-vault check
    as AC1/AC2 only.

### 5.1 Architecture & trade-offs Analysis

* **Clarifying Questions:**
  - **RT-08.** Will the `ORDER BY` use `NULLS LAST` (SQLite 3.30+) and will `incidences` be
    aggregated in SQL with `json_group_array` (JSON1, built in by default only from 3.38)? The
    3.25 guard covers neither.
  - **RT-06.** Will the functions read rows by index? If so, how do they behave when
    `conn.row_factory` is the caller's?
  - **RT-10.** Is the firewall meant to stop *accidents* among trusted callers, or a *hostile*
    caller? Anyone can pass `"dm"`.
* **What-If Scenarios:**
  - **RT-06.** A caller sets `conn.row_factory = lambda c, r: dict(zip([d[0] for d in
    c.description], r))`. Index access returns dict keys, and every row comes back wrong or the
    call raises `KeyError`. With `text_factory = bytes`, projections come back as `bytes`, and
    the "walk every string value" leak checks skip them.
  - **RT-08.** A macOS system Python linked to SQLite 3.28 passes the 3.25 guard, then fails
    with `OperationalError: near "NULLS"` on the first timeline call. That is exactly the "syntax
    error" the guard exists to prevent.
* **Points for Improvement:**
  - **RT-06 (Medium).** Run every query on a fresh cursor with `cur.row_factory = None`. This
    leaves `conn.row_factory` untouched and makes index access safe. Either require the default
    `text_factory` (and say so in `docs/queries.md`) or decode `bytes` explicitly. Add a US8 test
    with `sqlite3.Row` and a dict factory set on the connection.
  - **RT-08 (Low).** Forbid `NULLS LAST` (sort on `(x IS NULL, x)`) and JSON functions
    (assemble `incidences` in Python), so that 3.25 is the true minimum. Or raise the guard to
    whatever the SQL really uses. Add a test that greps `queries.py` for `NULLS` and `json_`.
  - **RT-10 (Low).** One paragraph in `docs/queries.md`: the firewall prevents accidental
    cross-observer reads among trusted callers; it is not authorization. v1.0.0's `lorevault
    query --observer dm` and Tablehand rely on the caller choosing the observer. Also note that
    a vault observer spelled `DM` or `gm` gets the observer path silently (exact match, §6).

### 5.2 Blast radius Analysis

* **Clarifying Questions:**
  - **RT-13.** Under Q2 = A, `vault_schema` changes. Its measured impact is `["vault_compiler",
    "vault_schema"]` (run above), not the `vault_compiler`-only figure in §5.2. Is any other node
    reading `schema.py` records? The ledger says no, but the code graph is `stale_index`, so this
    rests on `files:` globs only.
* **What-If Scenarios:**
  - **RT-03.** Slice 02 (Q2 = A) adds `observation_about`. `tests/test_compiler.py:365-374`
    collects every `sqlite_master` object not in `TABLES` (line 18: the four v0.1.0 tables),
    `idx_obs_lookup`, `sqlite_sequence` or an autoindex, and asserts `extras == []`. The new
    table makes v0.1.0's shape test fail. The builder must then edit an existing v0.1.0
    assertion, which §2 Q2-A ("existing expected rows do not change") and §8 ("v0.1.0's tests
    unchanged except the additive `observation_about` rows") say will not happen.
* **Points for Improvement:**
  - **RT-03 (Medium).** In §2 Q2-A, §5.2 and §8, state that slice 02 changes `TABLES` (or the
    extras whitelist) in `tests/test_compiler.py` and why, and record it in §5.9 as a deviation
    from v0.1.0's "exactly these objects" contract. The `"FOREIGN" not in ...` assertion still
    holds (ADR-0003, no FK), so keep it.
  - **RT-13 (Low).** Record the `vault_schema` impact run in §5.2, and the code-graph status
    (`stale_index`) as the reason the radius rests on globs.

### 5.3 Execution checklist Analysis

* **Clarifying Questions:**
  - Slice 01 owns US7 (the firewall sweep), but two of the three functions are built in slice 03.
    Does slice 01 sweep `what_does_observer_know` only, with slice 03 extending it? The checklist
    implies the full sweep lands in 01.
* **What-If Scenarios:**
  - Slice 01's audit demands US7 "across all three functions" and fails because two do not exist
    yet.
* **Points for Improvement:**
  - Split US7's proof: slice 01 sweeps `what_does_observer_know`, slice 03 extends the same
    canary sweep to the other two. Name that in each slice's `## Covers`.

### 5.4 Row contract Analysis

* **Clarifying Questions:**
  - Covered by RT-01 (which observer-row keys are DM-authored) and RT-02 (dm keys under Q1 = B).
  - Canon row: `known_from_session`/`certainty`/`projection` are `null` without a dm observation,
    but `observer` is still `"dm"`. Is that intended, rather than `null`?
* **What-If Scenarios:**
  - A JSON consumer (v1.0.0 CLI) treats `observer: "dm", certainty: null` as "the dm is
    uncertain" rather than "no dm observation exists".
* **Points for Improvement:**
  - Say in `docs/queries.md` what `null` certainty means on a canon row ("no dm observation
    visible at this session"), and pin it in test 3.

### 5.5 Function contracts Analysis

* **Clarifying Questions:**
  - **RT-05 (Q1 = A).** The observer path filters only `o.known_from_session <= ?`. The canon
    path filters `h.session_recorded <= ?`. The schema allows `known_from_session <
    session_recorded` (ADR-0003: shape, not meaning). Which axis does `as_of_session` mean?
  - **RT-09.** What is the valid range of `as_of_session`?
* **What-If Scenarios:**
  - **RT-05.** At session 15 the DM records `evt:x` (`session_recorded: 15`) with a party
    observation `known_from_session: 5` (a retcon: "the party had always known"). At
    `as_of_session=5` the party sees `evt:x`, but the dm canon view does not. The two views
    disagree, and US6's "same edge set" property cannot hold across them. A recap regenerated
    today for session 5 differs from the one written at session 5. That may be correct
    (retcon), but nothing says so.
  - **RT-09.** `as_of_session=2**63` passes the `int`/`>= 0` checks, and binding raises
    `OverflowError`, which is neither the `TypeError` nor the `ValueError` the contract
    promises.
* **Points for Improvement:**
  - **RT-05 (Medium).** Define `as_of_session` once for both paths. Either: "knowledge time:
    the observer path uses `known_from_session`; the canon path uses
    `COALESCE(dm.known_from_session, session_recorded)`"; or "both paths also require
    `session_recorded <= as_of_session`" (no retcons visible before they are recorded). Add one
    test with a retroactive observation.
  - **RT-09 (Low).** Validate `0 <= as_of_session <= 2**63 - 1` (the schema's own bound) and
    raise `ValueError` outside it.

### 5.6 Tests Analysis

* **Clarifying Questions:**
  - Test 6 sweeps 4 observers × 21 sessions × 3 functions × 2 settings on the sample vault, where
    3 of the 4 observers have no observations. See RT-07.
  - Test 9 monkeypatches `sqlite3.sqlite_version_info`. Is the guard evaluated at call time (so
    the patch takes effect), not at import?
* **What-If Scenarios:**
  - The guard is written as a module-level constant at import, test 9 patches after import,
    and the test passes vacuously or fails depending on order.
* **Points for Improvement:**
  - RT-07 as above. Specify that the version check runs inside each call, which the draft
    already implies ("Each function checks").

### 5.7 Contracts and dependencies Analysis

* **Clarifying Questions:** None. No new dependency, the licence re-scan is in the gate, and
  Metis and Tablehand stay closed.
* **What-If Scenarios:**
  - None beyond RT-08: the "dependency" that can actually differ by host is the system SQLite
    library, not a package.
* **Points for Improvement:**
  - Record the host's `sqlite3.sqlite_version` in the slice-05 proof, beside the licence result.

### 5.8 Release gate Analysis

* **Clarifying Questions:**
  - **RT-14.** Gate 7 says `git grep -n -i zhentarim` "finds nothing outside the CHANGELOG's
    deviation note". How is that judged mechanically?
* **What-If Scenarios:**
  - A second Zhentarim mention lands in `CHANGELOG.md` outside the note, and the gate passes
    because a reviewer sees "CHANGELOG" hits and expects them.
* **Points for Improvement:**
  - **RT-14 (Low).** Make it two checks: `git grep -i zhentarim -- src tests README.md
    docs/queries.md docs/schema.md` finds nothing, and `git grep -c -i zhentarim -- CHANGELOG.md`
    equals the exact count the deviation note needs.

### 5.9 Deviations from the handoff Analysis

* **Clarifying Questions:**
  - Should RT-03 (the v0.1.0 shape-test change) and RT-01's chosen treatment of `kind`/`status`
    be listed here? The first changes v0.1.0's contract; the second could narrow the handoff's
    implied row.
* **What-If Scenarios:**
  - An auditor compares the build with the handoff, finds the `test_compiler.py` edit, and has
    no deviation row to match it to.
* **Points for Improvement:**
  - Add V5 (Q2 = A: v0.1.0 object-set test widened) and, if RT-01 (b) is chosen, V6 (observer
    row drops `kind`/`status`).

### 6. Negative Constraints Analysis

* **Clarifying Questions:**
  - "DO NOT select ... `session_recorded` ... on the observer path." Under RT-05's second
    option the observer path must *filter* on `session_recorded` without returning it. Does a
    `WHERE` count as "select"? The constraint should say "return".
* **What-If Scenarios:**
  - A builder reads "not even to filter it out afterwards" literally and refuses a
    `session_recorded` `WHERE` clause that resolve chose.
* **Points for Improvement:**
  - Reword it to: never *return* those columns, and never *read* `summary`, `incidences` or
    `provenance_json` on the observer path. A `WHERE` on `session_recorded` or `status` is
    allowed.

### 7. Risks & Mitigation Analysis

* **Clarifying Questions:**
  - **RT-15.** D4 (status has no session axis) appears in Risks. Does the read-side doc say
    plainly that a retraction at session 15 changes the session-12 answer for every observer,
    including the party's past recap?
  - **RT-11.** What vault size is v0.2.0 expected to serve?
* **What-If Scenarios:**
  - **RT-15.** A recap generator re-run after a retraction produces a different session-12 recap
    than the one the players received. A consumer that caches recaps sees a "changed past" with
    no signal.
  - **RT-11.** Canon-path entity history filters `incidences` by `entity_id`. The table's only
    index is its PK `(edge_id, entity_id, role)`, so each call is a full scan. Same for
    `observation_about` keyed `(observation_id, entity_id)` under Q2 = A.
* **Points for Improvement:**
  - **RT-15 (Low).** Put the D4 consequence in `docs/queries.md`'s first screen, not only in the
    PRD.
  - **RT-11 (Low).** State an NFR or state "no target in v0.2.0". If an index is wanted, add it
    only to the new `observation_about` table (Q2 = A). An index on `incidences` is a v0.1.0
    object change that trips the same shape test as RT-03.

### 8. Success Metrics Analysis

* **Clarifying Questions:**
  - "Zero hits in the §5.6 firewall sweep": zero hits of what, once RT-07's canaries replace
    substring checks?
* **What-If Scenarios:**
  - The metric is met on a sweep that, for three of its four observers, checked empty lists.
* **Points for Improvement:**
  - Restate as: zero foreign canaries across the canary vault, every swept observer non-empty
    in at least one session, and AC1-AC4 on the sample vault. Fix the "v0.1.0 tests unchanged"
    line per RT-03.

---

## Next step

Run `/hyper-resolve` on this report and `spec/active/Draft_PRD.md` to triage the findings and
compile the v0.2.0 mission. RT-02 needs TJ's Q1/Q2 answers before its cells can be cut. RT-01
can be decided by resolve without TJ unless the lead prefers to ask.

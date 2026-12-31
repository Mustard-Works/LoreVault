# RedTeam_Report: LoreVault v0.3.0 (Deterministic Consistency Checks & Quarantine)

**For:** `/hyper-resolve` (spec.resolve). **Subject:** `spec/active/Draft_PRD.md` at `a47ee17`
(branch `feature/v0.3.0`). **Red team:** spec.red-team, 2026-12-31, lead row
`qitem-20261231204548-417fb05f8dd856db`. **Input of record:** `docs/handoff/v0.3.0.md` (read-only).

## What was checked, and how

- **Draft and handoff.** I read the whole draft (516 lines), the v0.3.0 handoff and Master
  Handoff rule 7, and grepped v0.4.0, v0.5.0 and v1.0.0 for the consumer contracts.
- **Code and data.** I read the live schema and DDL in `src/lorevault/schema.py` and
  `src/lorevault/compiler.py`, the read path in `src/lorevault/queries.py`, and all 9 records of
  `tests/fixtures/sample_vault/`.
- **Ledger.** I re-ran `python3 .agents/scripts/hyper_ledger.py impact --nodes vault_compiler`. It
  returned `["vault_compiler", "vault_queries"]`, which matches §5.2.
- **Code graph.** `python3 .agents/scripts/hyper_codegraph.py search` returned
  `status: stale_index` (backend `codebase-memory-mcp`, 0 results), the same as the draft saw. The
  blast radius rests on the nodes' `files:` globs and direct reads.
- **Lore.** I ran `python3 .agents/scripts/hyper_lore.py list --json`. All 13 nodes (ADR-0001 to
  ADR-0009, STORY-0001 to STORY-0004) are `PROPOSED` with `origin: agent`. **No node is binding
  under R23.** Nothing is CANON or `user-decision`, and nothing is in the graveyard. I cite
  ADR-0003, ADR-0005, ADR-0008 and STORY-0004 as context, not as constraints.

**Confirmed against the code** (no finding):

- T9's four LV-CHK-005 warnings are what D9 gives on the sample vault, and under Q1-A no
  quarantine-severity conflict fires there.
- `confidence` is an int or float in `0..1` on events only.
- Entity statuses, event kinds and event statuses match the draft.
- `provisional:<rest>` fits `ID_PATTERN`.
- `secrets` and `os.replace` mirror the compiler's write.

## Findings summary

| Id | Sev | Section | Finding (one line) |
|---|---|---|---|
| RT-01 | High | D1, §5.4 | Superseded edges stay `canonical`. LV-CHK-001 and LV-CHK-003 compare against them, so a correction made through `supersedes` is quarantined against the edge it corrects. |
| RT-02 | High | D4, US3 | An absent `world_end` is an instant, so ordinary open-ended ownership never collides. US3's `[200, …]` contradicts D4. This is a product fork, as large as Q1. |
| RT-03 | High | D5, §5.7 | Ingest's "zero quarantine conflicts" gate is unworkable as written. `event_id` is not always the candidate, and one existing canonical conflict quarantines every later ingest. |
| RT-04 | Medium | §7 risk 4 | "A lost append reappears on the next run" is false. Once ingest marks the edge quarantined, D1 hides it, so the loss is permanent. |
| RT-05 | Medium | §5.5 Writing | The queue is hand-annotated, non-derived state. Write-and-replace without fsync can leave it empty after a crash, and it replaces a symlink and resets the file mode. |
| RT-06 | Medium | §5.5 example | The example writes `id` unquoted. An id of digits only (about 1 in 1,845) loads as an int, and the reader then refuses the whole file forever. |
| RT-07 | Medium | §5.5 Reading | The reader is fragile. A DM's own ```` ```yaml ```` block bricks every append, and CRLF fences hide entries, which then get duplicated. "Kept as written" conflicts with "LF line endings". |
| RT-08 | Medium | Q1 | The challenge to Q1-A: its blind spot is the norm (the sample vault, and v0.4.0 says nothing about `state_change`), and a posthumous `state_change` moves the reference point forward. |
| RT-09 | Medium | D7 vs 001/003 | A reference through a `merged` id escapes LV-CHK-001 and LV-CHK-003: the dead duke under his merged alias id, or one item split across two ids. |
| RT-10 | Medium | D8 | "Withheld" is not "dm-only". It flags PCs and venues the party plainly knows, and it misses the real secret-alias case. |
| RT-11 | Low | T9 | The draft lists T9 out of D12 order; the asserted order is ambiguous. |
| RT-12 | Low | D8 | `\b` fails at names that start or end with a non-word character. Case-folding is unspecified. Partial names ("Vance", "the duke") are never matched, and the draft does not say so. |
| RT-13 | Low | §5.1 Conflict | `entity_id=""` and `None` hash to the same D14 id. Whether `rule_id` must match fully is unstated. |
| RT-14 | Low | LV-CHK-002 | Undefined cases: the status of S in (c); a cycle with no canonical member; a chain that runs into a cycle without being on it. |
| RT-15 | Low | D6, D3 | Exemption statuses are timeless (an item destroyed at 500 is exempt at 100), and `type` must be exactly `item`. Neither is documented as a limit. |
| RT-16 | Low | D10 | `provisional` is a reserved prefix by convention only. An authored `provisional:` entity fires LV-CHK-006 forever. |
| RT-17 | Low | T7, §5.5 | `detected_at` needs an injectable clock for byte-exact tests. The escaping test vectors are too thin. |
| RT-18 | Low | §5.5, NFR | Retention: the queue grows without bound, and an entry goes stale when its summary changes. Neither is documented. |
| RT-19 | Low | §5.2 | `docs/checks.md` goes to the new node, but `docs/queries.md` lives in `release_docs`. Pick one convention. |

**Count: 0 Critical, 3 High, 7 Medium, 9 Low.** No finding contradicts binding lore (there is
none). No finding adds product scope.

---

## Header and §1 Introduction & Goals Analysis

* **Clarifying Questions:**
  - §1 says rule 7 needs "zero conflicts" computed deterministically. Is "zero" meant over the
    whole index, or over the conflicts the candidate introduces? The answer decides whether
    v0.4.0's gate is usable at all (RT-03).
  - Rule 7 also routes "ambiguous merges" and "retirements" to quarantine. Is it deliberate that
    no v0.3.0 rule covers a retirement as such? LV-CHK-001 only uses retirement as a status. If so,
    `docs/checks.md` should say which rule-7 routes v0.3.0 does not cover.
* **What-If Scenarios:**
  - A DM hand-writes one canonical event with a typo'd entity id. LV-CHK-004 fires `quarantine`.
    Under a whole-index gate, every v0.4.0 ingest after that is quarantined until someone fixes the
    typo. The "optimistic auto-commit" of rule 7 silently becomes "quarantine everything".
* **Points for Improvement:**
  - State in §1 that the quarantine gate is a *delta* (RT-03), not an absolute count.

## §2 Confidence Mandate: Q1 Analysis (RT-08)

The lead took Q1-A. Challenged on the merits:

* **Clarifying Questions:**
  - Does v0.4.0's `lore-keeper` record a death or retirement as `kind: state_change`? The v0.4.0
    handoff never mentions `state_change` (grep of `docs/handoff/v0.4.0.md`: no hit). If it does
    not, LV-CHK-001 is silent in production as well as on the sample vault. In that case it never
    protects the one gate (rule 7) it exists for.
  - Which `state_change` edges count as X's lifecycle event? Q1-A takes the max `world_start` of
    *every* canonical `state_change` incident on X, whatever X's role.
* **What-If Scenarios:**
  - **A posthumous event masks the death.** The duke dies (a `state_change` at 412, role
    `victim`). At world 500 a canonical `state_change` "the duke's will passes the march to Vance"
    names the duke as `mentioned`. The reference point moves to 500, so a corpse at a feast at 450
    is not caught.
  - **A superseded death still counts.** A death `state_change` is retconned by a canonical
    `amendment` that `supersedes` it (the duke survived). The superseded edge is still
    `canonical`, so 001 keeps quarantining every later appearance of a living duke (RT-01).
  - The death `state_change` has no `world_time` (D2). Then there is no reference point, and 001
    is silent without saying so. Q1-B's `info` would not fire either, because a `state_change` does
    exist.
* **Points for Improvement:**
  - **Recommendation: B** over A. The blind spot is not an edge case: it is how the team's own
    model data records a death. B costs one `info` line, one test and deviation V8. It never gates
    (`info` is never queued) and keeps v1.0.0's exit code at 0. It also makes v1.0.0's
    `lorevault check` show the gap instead of reporting a clean bill.
  - If A stands, carry a binding note forward to v0.4.0: the Lore Keeper must write a death or
    retirement as `kind: state_change` with `world_time`. Put that sentence in `docs/checks.md`
    as a requirement on writers, not a tip.
  - Under either option, the reference point should be the max `world_start` over **live**
    canonical (RT-01) `state_change` edges on which X holds **at least one non-exempt role**. B's
    `info` should also cover "has `state_change` edges, but none with `world_time`".

## §2 Decided defaults D1-D14 Analysis

### D1 / §5.4: superseded edges (RT-01, High)

* **Clarifying Questions:**
  - Is an edge that a canonical edge `supersedes` still part of canon for 001, 003, 005 and 006?
    The schema keeps its `status: canonical` (`docs/queries.md` line 83: "`supersedes` is returned
    as stored and is never followed"), and the draft never says.
* **What-If Scenarios:**
  - **A corrected owner.** `evt:a` says Vance owns the chalice, world 100-300. The DM corrects it
    with `evt:b` (`kind: amendment`, `supersedes: evt:a`): Wren owned it, same interval. Both are
    canonical, so LV-CHK-003 fires `quarantine` on `evt:b`. The designed correction path is the one
    path that gets quarantined, and under a whole-index gate (RT-03) it blocks ingest.
  - A death retcon behaves the same way under LV-CHK-001 (see Q1).
* **Points for Improvement:**
  - Define a **live** edge: `status == canonical`, and no canonical edge `supersedes` it. Rules 001,
    003, 005 (prior citations, D9) and 006 compare live edges only. LV-CHK-002 keeps walking every
    row (D1's exception stands).
  - Add tests: an amendment that supersedes an ownership claim does not fire 003, and a superseded
    `state_change` sets no reference point.

### D2: calendars (no finding)

The `NULL`-equals-`NULL` comparison is sound. `docs/checks.md` should say that an edge without
`world_time` is invisible to 001 and 003. That holds for the appearance edge too, not only the
reference edge.

### D3-D5: ownership (RT-02 High, RT-03 High, RT-15 Low)

* **Clarifying Questions:**
  - **RT-02.** How does a DM record "Vance owns the chalice from 412 on"? Under D4 an absent
    `world_end` is the instant `[412, 412]`. US3 and D4 write the later claim as `[200, …]`, which
    reads as open-ended and contradicts D4's own rule.
  - Which semantics does the product want: **(A)** instant (the draft's), **(B)** open-ended to
    +∞, or **(C)** held until the item's next ownership claim (succession)?
* **What-If Scenarios:**
  - Under A, a thief and the rightful heir each "acquire" the chalice with no end (at 150 and at
    160). Two instants never overlap, so LV-CHK-003 is silent. In practice it catches only
    explicit intervals and same-instant claims, the rarest shapes in session notes.
  - Under B, every honest sale recorded as two open-ended claims quarantines, unless the first
    claim was given an end.
  - **RT-03, D5's tie-break.** The candidate and an existing canonical edge share
    `session_recorded` (both from session 15), and the existing edge's id sorts higher. The
    conflict's `event_id` is then the *existing* edge. Ingest, filtering by its candidate, sees no
    conflict and commits it canonical.
* **Points for Improvement:**
  - Raise RT-02 to the lead as **Q2**, beside Q1. It decides what LV-CHK-003 catches. If A stands:
    fix the `[200, …]` notation in D4 and US3 to `[200, 260]`, and put "an ownership without
    `world_end` is a single instant; record held intervals with an end" first in the 003 notes of
    `docs/checks.md`.
  - Drop D5's claim that `event_id` "is the edge ingest would quarantine", or make it true only
    under the delta gate (RT-03).
  - **RT-15.** Document that exemption statuses are current and timeless, and that `type` must be
    exactly `item` (an `artifact` or `weapon` type is never checked).

### D6 (no separate finding)

Reading `non_unique` from the item entity's tags is the only reading the schema allows (events
have no `tags`). V4 states it correctly. See RT-15 for the timeless status.

### D7: dangling references and merges (RT-09, Medium)

* **Clarifying Questions:**
  - Do 001 and 003 evaluate an incidence on a merged id as the entity it resolves to?
* **What-If Scenarios:**
  - `npc:old_duke` (`merged`, `merged_into: npc:duke_aldric`, who is `deceased`) appears at a later
    feast. LV-CHK-004 gives `info`. LV-CHK-001 checks `npc:old_duke`, whose status is `merged`, and
    stays silent: the corpse walks in under an alias id.
  - The chalice exists as `item:chalice` (merged) and `item:silver_chalice`, with one owner claim on
    each. LV-CHK-003 sees two items and stays silent.
* **Points for Improvement:**
  - Before 001 and 003, map every referenced id through a resolving `merged_into` chain. A broken
    chain stays as it is: 004 already quarantines it. Add one test for each rule.

### D8: leaked names (RT-10 Medium, RT-12 Low)

* **Clarifying Questions:**
  - The handoff says "`dm`-only aliases/secrets". D8 treats *every* incident entity missing from
    O's `about` as withheld, including PCs, the venue the party stands in, and entities the party
    cited sessions ago. Is that the intent?
* **What-If Scenarios:**
  - A party projection reads "Wren Ashgrove attends the feast" and leaves `pc:wren_ashgrove` out
    of `about`. D8 warns that the party's own PC was leaked.
  - The actual secret-alias case: the party knows Lord Vance (cited), and a party projection says
    "The Pale Chamberlain was seen". Vance is in O's `about`, so he is not withheld, and the secret
    alias passes unflagged. The schema has no per-alias visibility, so the handoff's case cannot be
    expressed. V5 does not say this.
  - **RT-12.** A name like `'Ka` or `Dr.` fails `\b` at its non-word edge. The projection "the
    duke" never matches the name "Duke Aldric of Marrow".
* **Points for Improvement:**
  - Narrow "withheld" to entities this observer has **no** canonical observation citing at
    session ≤ k, plus the `about` of E's `dm` observations. That is closer to "dm-only", and it
    reuses D9's index.
  - State in V5 and `docs/checks.md` that an alias cannot be marked secret, so a secret alias of a
    known entity is not detected.
  - Use `(?<!\w)` and `(?!\w)` instead of `\b`, and choose one folding: `str.casefold` on both
    sides, or `re.IGNORECASE`. Document that only full names and full aliases match.

### D9: uncited first mentions (no blocking finding)

It is the handoff's rule as written. Two party observations in the same session that cite Z on
different edges both warn, because neither is strictly earlier. That is acceptable, but
`docs/checks.md` should say so. With RT-01, a superseded edge's observations should not count as
prior citations.

### D10: provisional ids (RT-16, Low)

* **What-If Scenarios:**
  - A DM authors an entity `provisional:hooded_stranger` on purpose. The compiler accepts it
    (ADR-0005 grammar), and LV-CHK-006 quarantines every canonical edge that cites it.
* **Points for Improvement:**
  - `docs/checks.md` states that `provisional` is a reserved prefix: no authored record should use
    it, and 006 fires regardless. No compiler change is needed (the compiler is out of scope).

### D11: read path (no finding)

It follows v0.2.0's `_select` pattern (`queries.py:163-170`) and ADR-0008. A caller's custom
`text_factory` callable that is neither `str` nor `bytes` is not covered, the same as in v0.2.0.
That is acceptable, and it should be inherited explicitly in the docs.

### D12: output order (RT-11, Low)

* **Points for Improvement:**
  - T9 lists `evt:harvest_feast` first, but D12 sorts `evt:duke_poisoned` first
    (`"evt:d" < "evt:h"`). Write T9 in D12 order:
    1. duke_poisoned, `faction:rival_faction`
    2. duke_poisoned, `npc:lord_vance`
    3. harvest_feast, `location:castle_marrow`
    4. harvest_feast, `npc:duke_aldric`

    Assert the whole list, summaries included.

### D13 / D14: queue scope and ids (RT-13, Low)

* **What-If Scenarios:**
  - A caller builds `Conflict(..., entity_id="")`. It hashes the same as `None` under D14, so two
    different conflicts share one id and the second is never queued.
* **Points for Improvement:**
  - `__post_init__` rejects `entity_id == ""`, and matches `rule_id` with `re.fullmatch`.

## §3 Scope Analysis

* **Clarifying Questions:**
  - Is "a `supersedes` chain that is valid but crosses statuses" (out of scope) the same question
    as RT-01? It is not. RT-01 concerns whether a superseded canonical edge is live, which is
    in-scope rule semantics, not a new rule.
* **What-If Scenarios:**
  - None beyond those above. The scope fence is tight and matches the handoff.
* **Points for Improvement:**
  - Add to Out of scope: "time-aware entity status (D6 and 001 read the current status only)". It
    is already implied by TJ's 12-28 timed-conditions item, but it is the reason for RT-15.

## §4 User Stories Analysis

* **Clarifying Questions:**
  - **US1.** Does "world start ≤ 100" also cover appearance edges without `world_time` (D2)? Add
    that case to T1.
  - **US3.** The `[200,…]` notation (RT-02).
  - **US7.** "An empty list creates nothing." On an existing file, it should also leave the bytes
    and mtime untouched, with no rewrite.
* **What-If Scenarios:**
  - **US8.** If RT-01, RT-08 (B) or RT-10 is accepted, the pinned T9 list changes: B adds one
    `info` for the duke, and the D8 narrowing changes nothing on the sample vault (checked by
    hand). Resolve should re-derive T9 after triage rather than carry the current four lines.
* **Points for Improvement:**
  - US5 tests the D8 definition. Whatever RT-10 decides, add the PC-name case as an explicit
    fires or does-not-fire line.

## §5.1 Architecture & trade-offs Analysis

* **Clarifying Questions:**
  - Load-all-then-evaluate is sound for a campaign-sized vault. Should one smoke test (for example
    5,000 edges in under a few seconds) guard against an accidental O(n²) in 003, or in 005's
    per-observation regex build? §3 rules out a *target*, not a guard. This is optional.
* **What-If Scenarios:**
  - A pre-v0.2.0 index raises `OperationalError` at the `observation_about` query (accepted, T10).
* **Points for Improvement:**
  - None blocking. The mirrored constants (`ENTITY_STATUSES`, the prefix split) should each carry
    a comment naming `schema.py`, and T10 can assert equality with `schema.ENTITY_STATUSES` from
    the test side without importing it in `checks.py`.

## §5.2 Blast radius Analysis (RT-19, Low)

* **Verified:** the `vault_compiler` impact is `["vault_compiler", "vault_queries"]`. The code graph
  is `stale_index`.
* **Points for Improvement:**
  - `docs/queries.md` belongs to `release_docs` (`architecture.yml`), but the draft gives
    `docs/checks.md` to the new `vault_checks` node. Either convention works, but pick one and
    record it so that `/hyper-audit`'s file ownership stays coherent.

## §5.3 Execution checklist Analysis

* **What-If Scenarios:**
  - Slice 02 needs RT-01's "live edge" helper, but slice 01 owns the read path. Put the live-edge
    computation, and the merge resolution of RT-09, in slice 01, so that 02 and 03 consume it.
  - T9 sits in slice 03 but depends on 001 and 003 (slice 02) staying silent. The order is fine as
    long as 02 precedes 03.

## §5.4 Rule contract Analysis

Covered by RT-01, RT-02, RT-08, RT-09, RT-10 and RT-12. In addition, **RT-14 (Low)** on
LV-CHK-002:

* **Clarifying Questions:**
  - (c) compares E with S. Must S be canonical? The draft says E only.
  - (b) A cycle whose members are all quarantined or retracted has no canonical id to report on.
    Is it silent? That is consistent with D1, but say so.
  - A canonical edge whose chain runs *into* a cycle without being on it is not reported. Confirm
    that this is intended.
* **Points for Improvement:**
  - Add one sentence for each case to the 002 row, and a test for the cycle-entry case.

## §5.5 Queue file contract Analysis (RT-04, RT-05, RT-06, RT-07, RT-17, RT-18)

* **Clarifying Questions:**
  - "Every string value is emitted double-quoted." The example shows `id`, `rule_id`, `event_id`,
    `entity_id`, `severity` and `status` unquoted. Which is the contract?
  - Is the emitter hand-written or `yaml.dump`? The escaping rules differ: hand-written must
    escape `\`, `"` and control characters per YAML 1.1.
* **What-If Scenarios:**
  - **RT-06.** D14's id is 16 hex characters. Written unquoted, an id of digits only (probability
    (10/16)^16 ≈ 1/1,845) loads as an `int` under `yaml.safe_load`. The reader then raises
    `ValueError` ("no string id") on that block on every later call, and **no conflict can be
    queued again** until a human edits the file.
  - **RT-07.**
    - A DM pastes their own ```` ```yaml ```` snippet as a note. It has no `id`, so the reader
      raises `ValueError` and the queue bricks.
    - An editor saves CRLF. The line ```` ```yaml\r ```` is not "exactly" the fence, so every
      entry becomes invisible to the reader, and the next call appends duplicates of all of them.
    - "The file is UTF-8 with LF line endings" plus a whole-file rewrite would normalise the DM's
      CRLF text, contradicting "kept as written".
  - **RT-04.**
    1. Ingest and a manual run append concurrently, and one append is lost.
    2. Ingest then writes the event `status: quarantined`.
    3. D1 hides quarantined edges, so no later run re-reports it.

    The result is a quarantined event with no queue entry, invisible to the DM. §7's "reappears
    on the next check run" is false.
  - **RT-05.**
    - `os.replace` without `fsync` can leave a zero-length `queue.md` after a power loss on ext4.
      The compiler's database is rebuildable; this file is not (a DM's statuses and notes).
    - If `queue.md` is a symlink into a DM-private directory, `os.replace` swaps the link for a
      regular file in the vault.
    - A fresh temp file also resets the mode.
* **Points for Improvement:**
  - **RT-06.** Quote **every** scalar except `null`, the `id` included, and fix the example to
    match. Add a T7 case with an id of digits only (inject a hash or build a colliding Conflict).
  - **RT-07.**
    - Match fence lines after `rstrip("\r\n \t")`.
    - Copy the existing bytes verbatim (`open(..., newline="")`, or binary) and only append. LF
      applies to new text only.
    - Either give entry blocks a distinct info string (for example ```` ```yaml lorevault-queue ````),
      so other `yaml` blocks are text, or say in the header that bare `yaml` fences are reserved.
      The format is being defined now, so the first is cheaper than a v0.5.0 migration.
  - **RT-04.** Hold an exclusive `fcntl.flock` on a sidecar lock file (`queue.md.lock`; POSIX is
    available on both supported platforms) across read-check-replace. Correct the §7 row.
  - **RT-05.**
    - `fsync` the temp file before `os.replace`, and the directory after.
    - Resolve a symlinked `queue_path` with `os.path.realpath` and replace the target.
    - Copy the existing file's mode.
  - **RT-17.** Take `detected_at` from one module-level clock function that T7 and T8 monkeypatch.
    Add escaping vectors: a backslash, `"`, a tab, a non-BMP character, `#`, `: ` and a leading
    `*`/`&`/`!`.
  - **RT-18.** Document retention: the file only grows, and a resolved entry stays resolved. When
    a conflict's summary changes (data or template), a new entry is appended and the old one stays
    `open` until the DM closes it.

## §5.6 Tests Analysis

* **Points for Improvement:**
  - Add a test for each finding that resolve accepts: RT-01 (supersede amendment), RT-02 (Q2
    outcome), RT-06 (an id of digits only), RT-07 (CRLF fences, a foreign `yaml` block), RT-09
    (merged-id evasion), RT-10 (the PC name), RT-14 (a cycle entry) and RT-17 (escaping).
  - A test of RT-04's lock needs two processes. A unit test that the lock file is taken
    (`fcntl.flock` monkeypatched) is enough. A real race test is not worth the heavy-job lease.

## §5.7 Contracts and dependencies Analysis (RT-03, High)

* **Clarifying Questions:**
  - "v0.4.0 relies on the 'zero quarantine-severity conflicts' gate." Zero over what?
* **What-If Scenarios:**
  - `event_id` names an edge other than the candidate in these cases:
    - **001**: the candidate is a late-recorded `state_change`, and the conflict names the old
      appearance edge;
    - **002 (b)**: the candidate closes a cycle, and the conflict names the smallest canonical id;
    - **003**: the D5 tie described above.

    A per-candidate filter on `event_id` misses all three. A whole-index count blocks every ingest
    after the first canonical conflict.
* **Points for Improvement:**
  - Write the gate into `docs/checks.md` as the contract v0.4.0 consumes: **"the candidate
    introduces a quarantine conflict iff `set(run_all_checks(after)) - set(run_all_checks(before))`
    contains one with `severity == 'quarantine'`"**. Conflict is frozen and hashable, and D12's
    deterministic summaries make the set difference exact.
  - Also document, per rule, which edge `event_id` names.
  - No API change is needed, and the dataclass stays the handoff's.

## §5.8 Release gate Analysis (no finding)

Item 0 (v0.2.0 tagged on an ancestor) is right. `git tag` shows only `v0.1.0` today, so slice 06
cannot start before v0.2.0's slice 06 passes.

## §5.9 Deviations Analysis

* **Points for Improvement:**
  - V5 should add: "no alias can be marked secret, so a secret alias of an already-cited entity is
    not detected" (RT-10).
  - If RT-01 is accepted, add V9: "rules compare live edges (canonical and not superseded by a
    canonical edge)". The handoff is silent on superseded edges.
  - If RT-09 is accepted, add V10: "001 and 003 follow resolving `merged_into` chains".

## §6 Negative Constraints Analysis

* **Points for Improvement:**
  - Under RT-07, "DO NOT rewrite … any text outside the entry blocks" needs "byte-for-byte,
    including line endings".
  - Add "DO NOT follow a symlink out of … / DO NOT replace a symlink at `queue_path`" (RT-05).

## §7 Risks & Mitigation Analysis

* **Points for Improvement:**
  - Row 4 (concurrent writers): the mitigation is wrong (RT-04). Replace it with the lock.
  - Row 1 (Q1-A silence): add the v0.4.0 binding note or Q1-B (RT-08).
  - Missing row: "a correction through `supersedes` is flagged as a contradiction" (RT-01).
  - Missing row: "one existing canonical conflict blocks all later ingest" (RT-03).
  - Row 5 (DM secrets in the queue): add the symlink and mode point (RT-05). A mode reset to
    `0644` on a shared machine exposes the queue.

## §8 Success Metrics Analysis (no finding)

The metrics are measurable and tied to tests. Once triage settles RT-01, RT-02 and RT-08, re-derive
"the exact T9 list".

---

## Decisions needed (for resolve and the lead)

1. **Q1**: keep A or take B (RT-08). The red team recommends **B**, or A plus a binding
   `state_change` writer rule for v0.4.0.
2. **Q2 (new)**: LV-CHK-003 interval semantics for an absent `world_end` (RT-02).
3. **RT-03**: adopt the delta-gate wording as the v0.4.0 contract.

Every other finding has a direct fix above that needs no product decision.

**Next:** run `/hyper-resolve` to triage these findings.

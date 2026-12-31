# Read-side contract: `lorevault.queries`

This is the contract for reading a compiled LoreVault index. `docs/schema.md` is the write-side
contract (what a vault may contain); this file says what a reader gets back.

**Read these two things first.**

- **Status has no session axis.** A hyperedge's `status` is one value, not a history. If an event
  is retracted at session 15, it disappears from the session-12 answer for every observer, because
  the question "what was its status at session 12?" has no stored answer. `as_of_session` limits
  what was recorded and known by then; it does not rewind `status`.
- **The firewall is not authorization.** It stops accidental cross-observer reads among trusted
  callers, such as a recap script that passes the wrong observer id. It does not authenticate
  anyone. Whoever holds the database file or the connection can read every table directly. Do not
  treat a query result as a permission decision.

## The three functions

All three take an open `sqlite3.Connection` to a compiled index, return `list[dict]`, and only read.
They are exported from `lorevault`.

```python
what_does_observer_know(conn, observer_id, as_of_session, include_quarantined=False)
get_entity_history(conn, entity_id, observer_id, as_of_session, *, include_quarantined=False)
get_timeline(conn, observer_id, as_of_session, order_by="world_start", *, include_quarantined=False)
```

### Argument rules

- `observer_id` is a non-empty `str`, else `ValueError`.
- `entity_id` (`get_entity_history`) is a non-empty `str`, else `ValueError`. It is not checked
  against the id grammar.
- `as_of_session` is an `int` that is not a `bool`, else `TypeError`; it must be between 0 and
  `2**63 - 1`, else `ValueError`.
- `include_quarantined` defaults to `False`. On `what_does_observer_know` it may be positional or a
  keyword; on the other two it is keyword-only.
- `order_by` (`get_timeline`) is `"world_start"` or `"known_from_session"`, else `ValueError`. The
  value is only ever a lookup key and never reaches the SQL text.
- An unknown observer or entity returns `[]`: a dangling reference is data, not an error.

### What is visible

An event is visible to a caller when all of these hold:

1. its status is `canonical`, or `quarantined` when the caller passed `include_quarantined=True`;
2. it was recorded by the session asked for (`session_recorded <= as_of_session`);
3. for any observer but `dm`, that observer has a winning observation known by then
   (`known_from_session <= as_of_session`).

`as_of_session` therefore means "as recorded and known by then" (R32). The winning observation is
the observer's latest one known by `as_of_session`; if two share a session, the later list entry
wins. A later observation that is less certain still wins.

`retracted` events are never returned, to any observer, with or without `include_quarantined`. That
is deliberate.

### Ordering

- `what_does_observer_know`: sorted by `edge_id`.
- `get_timeline`: the same edge set as `what_does_observer_know`.
  - `"world_start"`: `world_start` ascending with missing times last, then `world_end` (missing
    last), then the session key, then `edge_id`.
  - `"known_from_session"`: the session key, then `edge_id`.
  - The session key is `known_from_session`; on a `dm` row with no dm observation, it is
    `session_recorded`.
- `get_entity_history`: ordered like `get_timeline` with its default `order_by`.

## Row keys

Every dict in one result has the same keys, in the order listed. Nothing returns `provenance_json`,
an observation `id`, an `about` list or an `entities` row.

**Observer row** (every observer except `dm`):

`edge_id`, `status`, `world_calendar`, `world_start`, `world_end`, `observer`,
`known_from_session`, `certainty`, `projection`

**Canon row** (`dm`): the observer-row keys, then

`kind`, `summary`, `session_recorded`, `supersedes`, `incidences`

`observer` is `"dm"`. `incidences` is a list of `{"entity_id", "role"}` sorted by
`(entity_id, role)`. `supersedes` is returned as stored and is never followed.

**Entity-history row:** the row of its view. A `dm` entity-history row adds `roles`, the sorted list
of the entity's roles on that edge. An observer entity-history row has no `roles`.

`world_calendar`, `world_start` and `world_end` are `None` when the event has no `world_time`.

### `None` on the dm view

The `dm` view reads every visible event, including events the dm never wrote an observation for. On
those, `known_from_session`, `certainty` and `projection` are `None`. That means **"no dm
observation is visible at this session"**, not "the dm is uncertain" (R45).

## What each view shows

| | event set | rows | entity history |
|---|---|---|---|
| `dm` | every visible event, `session_recorded <= as_of_session` | canon row | follows `incidences`; canon row plus `roles` |
| any other observer | events with a winning observation of that observer | observer row | events whose winning observation's `about` names the entity; observer row |

The `dm` view is the canon as it stood at that session. A non-dm view is only what that observer was
told.

### Entity history is current belief

For a non-dm observer, `get_entity_history` follows the `about` list of the **winning** observation
only (R39). It is the observer's current belief, not a log of everything they ever linked to the
entity. On the sample vault, the party's history of `npc:lord_vance` is empty at session 12 and holds
`evt:duke_poisoned` at 14. For `faction:rival_faction` it is the other way round: the event is listed
at 12, and not at 14, because the later observation's `about` no longer names the faction. If you need
"everything the party ever suspected", this is not that function.

The `dm` never follows `about`. Its history follows `incidences`, which are the DM's own truth.

## Observer ids

- Observer ids match **exactly**. `pc:wren_ashgrove` does not inherit what `party` knows, and `party`
  does not see a faction's observations. If a character should know something, give that observer
  an observation of it.
- Only the exact string `"dm"` gets the canon view. `"DM"`, `"gm"` and every other spelling are
  ordinary observers: they get the observer path and see only their own observations (R37).

## Authoring rule

An event's `id` and `world_time` are visible to every observer who has an observation of it. Never
put a secret in them. The same rule is in `docs/schema.md`. (`status` is shown too, but only as
`canonical`, or `quarantined` when the caller asked for it.)

## Connection, SQLite and text handling

- Each call runs only `SELECT` statements with bound parameters, on its own cursor. It leaves
  `conn.row_factory`, `conn.text_factory`, `conn.total_changes` and the transaction state as they
  were.
- Results are identical whatever the connection's `row_factory` (`None`, `sqlite3.Row`, a dict
  factory) and with `text_factory = bytes`; bytes are decoded as UTF-8.
- The queries need **SQLite 3.25 or newer** (window functions). Each call checks
  `sqlite3.sqlite_version_info` when it runs and raises `RuntimeError` naming the version it found
  if it is older.
- Pointing a function at a database that is not a compiled index fails with `sqlite3.OperationalError`
  from the first query; the functions do not wrap it.
- There is no size or latency target in v0.2.0 and no new index.

## Deviations from the handoff

Recorded in `CHANGELOG.md` under `[0.2.0]`: the `dm` canon view (V1), the `about` list and
`observation_about` table (V2), `include_quarantined` on all three functions (V3), this file (V4),
the fifth table in the object-set test (V5), and `kind` on canon rows only (V6), plus the
handoff's acceptance-gate faction (R25).

# Consistency checks and the quarantine queue: `lorevault.checks`

This is the contract for LoreVault's consistency checks. `docs/schema.md` says what a vault may
contain and `docs/queries.md` says what a reader gets back; this file says what the checks report
and what the queue file looks like.

**Read these first.**

- **Checks report and never repair.** `run_all_checks` reads the compiled index and returns
  conflicts. It never changes a record, a status or the database. Writing `status: quarantined`
  into a vault file is the Lore Keeper's job (v0.4.0). The one write in this release is the queue
  append, and it only ever adds entries.
- **The rules are deterministic, not omniscient.** They catch the contradictions listed below and
  no others. A clean result means "none of these six rules fired", not "the campaign is
  consistent".

## The three signatures

All three are exported from `lorevault`.

```python
@dataclass(frozen=True)
class Conflict:
    rule_id: str                      # "LV-CHK-001" .. "LV-CHK-006", or "LV-ING-001" .. "LV-ING-009"
    severity: Literal["info", "warn", "quarantine"]
    event_id: str
    summary: str
    entity_id: str | None = None

run_all_checks(conn: sqlite3.Connection) -> list[Conflict]
append_quarantine_queue(queue_path: str | os.PathLike, conflicts: list[Conflict]) -> None
```

`Conflict` is frozen and hashable. Its constructor raises `ValueError` when `rule_id` does not fully
match `LV-CHK-00[1-6]` or `LV-ING-00[1-9]`, when `severity` is not one of the three literals, when `event_id` or
`summary` is empty, when `entity_id == ""` (use `None` for no entity), or when any field that should be
a `str` is not one.

`run_all_checks` takes an open `sqlite3.Connection` to a compiled index. An index compiled before
v0.2.0 has no `observation_about` table and raises `sqlite3.OperationalError`; a connection to a
database that is not an index fails at the first query, unwrapped.

## Terms

- **Live edge.** A hyperedge is live when its `status` is `canonical` and no `canonical` edge names
  it in `supersedes`. Rules 001, 003, 005 and 006 compare live edges only, on both sides of every
  comparison (that includes 005's earlier citations). Rule 004 checks every canonical edge,
  superseded or not: a dangling id is wrong wherever it stands. Rule 002 works on structure: it
  walks `supersedes` across every row, whatever its status. `quarantined` edges are already in the
  queue and are not canon; `retracted` edges are withdrawn. Every conflict's `event_id` is a
  canonical edge.
- **Incident.** An edge is incident on an entity when it has an `incidences` row for it, whatever
  the role.
- **Exempt roles (001).** `flashback`, `corpse`, `memory`, `undead`, `mentioned`.
- **Exempt kinds (001).** `rumor`, `amendment`, `retraction`.
- **Merged ids.** Rules 001 and 003 first replace every incident id whose `merged_into` chain
  resolves with the id it resolves to. A broken chain or a missing id is left as it is, and rule
  004 reports it. `entity_id` is the resolved id.

**The `LV-ING-*` namespace.** `Conflict` also accepts `LV-ING-00[1-9]`, the ingest rules of
`docs/ingest.md` (v0.4.0). `run_all_checks` never emits them: only `ingest_session` creates them, and
it queues them through `append_quarantine_queue` like any other quarantine conflict. A consumer of the
queue (the v0.5.0 exporter) will therefore see both namespaces.

## The rule table

| Rule | Severity | Fires when | Silent when | `event_id` / `entity_id` | Summary template |
|---|---|---|---|---|---|
| LV-CHK-001 | quarantine | X (resolved) is `deceased` or `retired`. Its **reference point** on calendar C is the max `world_start` over live `state_change` edges on C, with `world_time`, on which X holds at least one non-exempt role. A live edge E on C with `world_time` and a non-exempt kind, on which X holds at least one non-exempt role, has `world_start` greater than the reference point. | E's kind is exempt; every role X holds on E is exempt; X has no reference point on E's calendar; E has no `world_time` | E / X | `{X} is {status} (since world {ref} on {calendar}) but appears in {E} at world {start}` |
| LV-CHK-001 | info | X is `deceased` or `retired`, has no reference point on any calendar, and at least one live edge with a non-exempt kind on which X holds a non-exempt role | X has a reference point on some calendar; X has no such appearance | the smallest such edge id / X | `{X} is {status} but has no live state_change with world time; its appearances are unchecked` |
| LV-CHK-002 | quarantine | E is canonical and (a) its `supersedes` names no hyperedge row; (b) it is on a `supersedes` cycle; or (c) `E.session_recorded < S.session_recorded`, where S is the superseded edge, of any status | Equal sessions. A valid chain. A cycle with no canonical member. An edge whose chain runs into a cycle without being on it (only the cycle is reported) | E / `None` | `{E} supersedes missing {S}` · `supersedes cycle: {ids in walk order from E, joined by ' -> '}` · `{E} (session {a}) supersedes later-recorded {S} (session {b})` |
| LV-CHK-003 | quarantine | Two ownership claims on one resolved item, with distinct owners and overlapping intervals, on one calendar | The item has the tag `non_unique`, or the status `destroyed` or `consumed` | the newer edge / the item | `{item} owned by {o1} in {e1} [{s1},{e1end}] and {o2} in {e2} [{s2},{e2end}]`, the older claim first |
| LV-CHK-004 | quarantine or info | On any canonical edge, an incidence or an `about` id has no `entities` row (quarantine), or names a `merged` entity whose chain resolves (info) or breaks (quarantine) | `provisional:` ids | E / the referenced id | `{E} references missing entity {X}` · `{E} references merged {X}; resolves to {Y}` · `{E} references merged {X}; merged_into chain breaks at {Z}` |
| LV-CHK-005 | warn | A withheld entity's name or alias appears in a `party` or `public` projection, or an `about` entity has no earlier citation by the same observer and no `introduced` role | Other observers; edges that are not live | E / the entity | `{observer} observation at session {k} on {E} names withheld {X} as '{term}'` · `{observer} observation at session {k} on {E} cites {X} before any earlier {observer} observation` |
| LV-CHK-006 | quarantine | On a live edge, `provenance.confidence < 0.85`, or an incidence or `about` id has the prefix `provisional` | An absent confidence; edges that are not live | E / `None`, or the provisional id | `{E} confidence {c} is below 0.85` · `{E} references provisional entity {X}` |

**A cycle summary is closed.** The walk ends on the edge it started from, so `evt:a` superseding
`evt:b` superseding `evt:a` reads `supersedes cycle: evt:a -> evt:b -> evt:a`, and a self-cycle reads
`supersedes cycle: evt:a -> evt:a`. It is reported once, on the smallest canonical id in the cycle.

**The edge `event_id` names is not always the candidate.** 003 names the newer of two colliding
edges; 001 names the later appearance; 002 names the canonical edge that is on the fault. A filter
on `event_id` is therefore not the delta gate (below).

### Formatting

- World-time bounds render as integers. A missing `world_end` renders as the start.
- A `NULL` calendar renders as `-`.
- `{c}` renders as Python `repr` of the stored number.
- Summaries are single-line: a newline that came from the data becomes a space.
- Conflicts are sorted by `(rule_id, event_id, entity_id or "", summary)` and exact duplicates are
  removed, so the same index always gives the same list.

### World time (001, 003)

- Comparisons happen only between edges with the same `world_calendar`, where `NULL` equals `NULL`.
- **An edge without `world_time` is invisible to 001 and 003.** This holds for the reference edge,
  the appearance edge and both ownership claims. Record a death, a retirement or an acquisition
  with a `world_time`, or the rule cannot see it.

### 001: deaths, retirements and the writer guidance

- **Writer guidance (for the v0.4.0 Lore Keeper).** 001 checks a death or retirement only when it is
  recorded as `kind: state_change` with `world_time`, on which the entity holds a role that is not
  exempt. Otherwise the rule gives only the `info` above.
- A later `state_change` that names the entity only as `mentioned` does not move its reference
  point. A superseded `state_change` sets none.
- **Q1 = B `info`.** A `deceased` or `retired` entity with no usable lifecycle event gets one `info`
  on the smallest edge id on which it appears. An entity with no appearance is silent, because a
  `Conflict` needs an `event_id`.

### 003: ownership

- **An ownership without `world_end` is a single instant; record held intervals with an end.** An
  interval is closed, `[world_start, world_end]`, and two intervals overlap when `s1 <= e2 and
  s2 <= e1`. Open-ended acquisitions at different instants therefore never collide. A claim held
  over a span must carry its end: `[100, 199]` and `[200, 260]` do not collide, because they only
  touch.
- An ownership claim is a live edge with a `world_start`, at least one incidence with role exactly
  `owner`, and at least one incident entity whose type is exactly `item`. Each resolved
  (item, owner) pair with `owner != item` is one claim. An edge with `world_end < world_start` is
  skipped.
- One conflict per (item, newer edge, older edge). Two distinct owners inside one edge are a
  collision on that edge.
- The exemptions come from the item *entity*: the tag `non_unique` in its tags, or the status
  `destroyed` or `consumed`. Events have no tags.
- **Exemption statuses are timeless, and only `type: item` is checked.** The entity's *current*
  `status` is read, so an item destroyed at world 500 is exempt at world 100 too; there is no
  time-aware entity status. Only an entity whose `type` is exactly `item` takes part in 003: an
  `artifact` or `weapon` type is not checked.

### 004: dangling references

Two fields are read: incidences, and the `about` entries of the edge's observations. One conflict
per (edge, referenced id). A `merged` entity is followed through `merged_into` until it reaches a
non-merged entity; a chain that is null, names a missing id or loops is broken, and is a
`quarantine`.

### 005: leaked names and uncited first mentions

- **Withheld names.** Take a live edge E and an observation on it whose `observer` is exactly
  `party` or `public`, known from session k. The candidates are the entities incident on E plus the
  `about` entries of E's `dm` observations. A candidate is **withheld** when this observer has no
  observation on a live edge whose `about` lists it with `known_from_session <= k`; the observation's
  own `about` counts. If its `projection` contains the `name` or any alias of a withheld entity,
  that is one `warn` per (observation, entity).
- **Matching.** Both sides are `str.casefold()`ed, and the term is wrapped in `(?<!\w)` and
  `(?!\w)` around `re.escape(term)`. Only a full name or a full alias matches: "the duke" never
  matches "Duke Aldric of Marrow", and "Vancekin" never matches "Vance". A name with a non-word
  edge (`'Ka`) matches at its edges.
- **The PC case.** A PC the party has never cited counts as withheld. Citing it once in `about`
  silences it.
- **The secret-alias limit.** No alias can be marked secret, so a secret alias of an entity the
  party has already cited is not detected.
- **Uncited first mentions.** "Cites" means the observation's `about`. For each entity Z in it, the
  rule warns when the same observer has no earlier observation (strictly lower
  `known_from_session`) on a live edge that lists Z, and E has no incidence `(Z, role "introduced")`.
  Observer ids match exactly, so `pc:wren_ashgrove` is not `party`. **Two observations in one
  session that cite Z on different edges both warn**, because neither is strictly earlier.
- A `faction:` observer never fires 005.

### 006: low confidence and provisional ids

- `provenance.confidence < 0.85` is one conflict with `entity_id = None`. `0.85` and an absent
  confidence do not fire: a missing confidence is not low confidence. Entity provenance is not
  checked.
- **`provisional` is a reserved prefix.** An id of the form `provisional:<rest>` fits the id
  grammar, so the schema and compiler accept it. No authored record should use it, and 006 fires on
  it regardless. A live edge whose incidences or `about` entries contain one gets a `quarantine`
  per distinct id. v0.4.0's alias resolver emits this form for an ambiguous merge.

## Rule 7 coverage

The Master Handoff's rule 7 routes contradictions, ambiguous merges and retirements to quarantine.
v0.3.0 covers **contradictions** (001 to 004 and 006). It covers **retirement** only as a status that
001 reads. **Ambiguous merges** belong to v0.4.0's alias resolver and surface here only through
`provisional:` ids (006).

## The delta gate

This is the contract v0.4.0's ingest consumes.

> A candidate introduces a quarantine conflict iff
> `set(run_all_checks(after)) - set(run_all_checks(before))` contains a conflict with
> `severity == "quarantine"`.

`Conflict` is frozen and hashable and the summaries are deterministic, so the difference is exact. If
a candidate changes the summary of an existing conflict (for example by moving 001's reference
point), that counts as introducing a conflict. This is deliberate and conservative. "Zero
conflicts" is not the gate: an index may already hold conflicts that the candidate did not cause.

## The queue file: `quarantine/queue.md`

`append_quarantine_queue(queue_path, conflicts)` appends the `quarantine`-severity conflicts to a
queue file. The caller passes the path; the function does not resolve the vault. **The queue is
DM-only:** never place it in a party-exported directory. `info` and `warn` conflicts are returned by
`run_all_checks` for a caller to print and are never queued.

The file is Markdown, so a DM can read and annotate it:

````markdown
# LoreVault quarantine queue

Entries are appended by `lorevault.checks.append_quarantine_queue`. Each entry is one fenced block
whose info string is `yaml lorevault-queue`; other text, other code blocks included, is ignored by
tools and kept as written. This file is DM-only: never place it in a party-exported directory.

```yaml lorevault-queue
id: "3f9c0a1b2c3d4e5f"
rule_id: "LV-CHK-003"
severity: "quarantine"
event_id: "evt:second_claim"
entity_id: "item:silver_chalice"
summary: "item:silver_chalice owned by npc:lord_vance in evt:first_claim [100,300] and pc:wren_ashgrove in evt:second_claim [200,260]"
detected_at: "2027-01-05T18:22:04Z"
status: "open"
```
````

### Format (an add-only contract)

**A later version may add a key, but never rename or remove one.** v0.5.0's exporter reads this
format.

- **Keys.** Each entry has exactly these eight keys, in this order. Every value is a YAML
  double-quoted scalar on one line, `id` included; the one exception is an absent `entity_id`,
  written as a bare `null`.
- **`id`** is the first 16 hex characters of the SHA-256 of `rule_id`, `severity`, `event_id`,
  `entity_id` and `summary`, joined by `\x1f` (`entity_id` `None` is the empty string).
- **`detected_at`** is UTC to the second. It is the only field that varies between runs and is not
  part of `id`.
- **`status`** is written as `"open"`. v0.3.0 never writes another value and never changes an
  existing entry.
- **Escaping.** Scalars come from PyYAML's double-quoted emitter and round-trip through
  `yaml.safe_load` to the same string. A quoted value cannot start a line with three backticks, so a
  summary cannot close its fence.
- **Fences.** A line opens an entry when, with trailing CR, LF, spaces and tabs removed, it is
  exactly ` ```yaml lorevault-queue `. The entry closes at the next line that, stripped the same way,
  is exactly ` ``` `. Any other block, a bare ` ```yaml ` included, is text.

### Behaviour

- **Idempotent.** An entry whose `id` is already in the file, whatever its `status`, is not appended
  again. Calling twice with the same conflicts leaves the bytes identical.
- **Add-only, byte-for-byte.** Existing entries and all text outside them (a DM's notes, a bare
  `yaml` block, CRLF line endings) are copied verbatim and never rewritten, reordered or deleted.
  New text is UTF-8 with LF line endings. New entries are appended in the order above.
- **Refuses a corrupt queue.** A queue block that does not parse, is not a mapping or has no `str`
  `id`, or a block that is never closed, raises `ValueError` naming the block's line number, and the file is left untouched.
- **Nothing to write, nothing written.** An empty list, or one with no quarantine conflicts, creates
  no file, and leaves an existing file's bytes and mtime unchanged. The header is written only when
  the file is created, along with any missing parent directory.
- **Safe to run twice at once.** The function takes an exclusive `fcntl.flock` on the sidecar
  `<target>.lock` across read, check and replace (the lock file is created if missing and never
  deleted), writes a temporary file beside the target, `fsync`s it, and swaps it in with
  `os.replace`, then `fsync`s the directory. A symlinked `queue_path` writes through to its target
  and stays a link. An existing file's mode is kept; a new file is created with mode `0600`, subject to the process umask.
- **Inputs.** `queue_path` is a `str` or a `PathLike`. `conflicts` must be a `list` of `Conflict`,
  else `TypeError`. A directory at the path raises `IsADirectoryError`.
- **Retention.** The file only grows, and a resolved entry stays as the DM left it. When a
  conflict's summary changes (because the data or a template changed), a new entry is appended and
  the old one stays until the DM closes it. Nothing prunes the queue.

## Limits

- **Read path.** The checks use plain `SELECT`s on a fresh cursor whose `row_factory` is `None`, with
  no window or JSON functions, so no SQLite-version guard is needed. `bytes` text is decoded as
  UTF-8 and the caller's connection is left unchanged. A custom `text_factory` that is neither `str`
  nor `bytes` is not supported, as in `docs/queries.md`.
- **Not covered.** `world_end < world_start`; `destroyed` or `consumed` items in 001; `observer`,
  `certainty` and `projection` checks beyond 005; a location conflict; a valid `supersedes` chain
  that crosses statuses; alias resolution and fuzzy or partial-name matching (v0.4.0); a fictional
  calendar and timed entity conditions (`world_time` stays integers within one calendar).
- **Not a permission check.** Like the query firewall, 005 catches accidents among trusted callers.
  It is not authorization.
- **The CLI.** `lorevault check` and its exit codes arrive in v1.0.0, which will map any quarantine
  conflict to exit code 2.

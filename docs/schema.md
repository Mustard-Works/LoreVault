# Record schema

A LoreVault vault is a directory of YAML files. `entities/` holds one file per entity and
`events/` holds one file per event. This page is the contract for those files, as
`src/lorevault/schema.py` enforces it. The schema checks shape only: types, bounds, enums and
the id grammar. It never checks that an id points at something, or that one field agrees with
another (an event whose `end` is before its `start` is accepted).

## File rules

- Only `entities/` and `events/` inside the vault directory are read. A missing subdirectory
  counts as empty, and anything else in the vault is ignored.
- In each of those two directories an entry whose name starts with `.` is skipped. Every other
  entry must be a regular file (symlinks are followed) whose name ends exactly in `.yaml`.
  `.yml`, `Duke.YAML`, `notes.md`, `x.yaml.bak`, a subdirectory and a dangling symlink are errors
  that name the path. Nothing is skipped silently.
- Files are read in the order of `(unicodedata.normalize("NFC", name), name)`. The file name
  carries no other meaning.
- A file is UTF-8; a leading byte-order mark is accepted. Bytes that do not decode are an error.
- A file holds exactly one YAML document, and its top level is a mapping. An empty file, a list,
  a scalar and a file with more than one document are errors.
- A key may appear only once in any mapping. A repeated key is an error, not a silent override.
- The first error in file order stops the compile.

## Errors

Every failure is a `SchemaError` with a `.path` (the vault-relative path), a `.field` (the
offending field, or `None`) and a message. `str(err)` is `<path>: <field>: <message>`, with `-`
for a missing field. A message shows an offending value as its type name plus at most 60
characters of a scalar's `repr`, and shows a container as its type name only, so a message stays
short whatever the file holds.

## Ids

An id matches `^[a-z][a-z0-9_]*:[A-Za-z0-9_.:\-]+$`: a lowercase prefix, a colon, then ASCII
letters, digits and `_ . : -`. It never contains `/`, `\`, whitespace or a control character.
The prefix is a convention (`npc:`, `pc:`, `faction:`, `location:`, `item:`, `quest:` and
`concept:` for entities, and `evt:` for events), not a rule: the
schema does not check which prefix an entity or an event uses.

## Entity record

| Field | Required | Type | Default | Notes |
|---|---|---|---|---|
| `id` | yes | id | none | |
| `type` | yes | non-empty string | none | Free text; not an enum. |
| `name` | yes | non-empty string | none | |
| `created_session` | yes | integer, 0 to 2^63-1 | none | |
| `aliases` | no | list of non-empty strings | empty list | |
| `status` | no | `active`, `retired`, `deceased`, `merged`, `destroyed`, `consumed` | `active` | |
| `merged_into` | no | id, or `null` | `null` | |
| `tags` | no | list of non-empty strings | empty list | |
| `provenance` | no | mapping, below | absent | |

Entity `provenance` takes `source_file` (non-empty string) and `line_range` (a list of exactly two
integers, each 1 to 2^63-1). Both are optional and nothing else is accepted.

## Event record

| Field | Required | Type | Default | Notes |
|---|---|---|---|---|
| `id` | yes | id | none | By convention `evt:`. |
| `kind` | yes | `event`, `state_change`, `rumor`, `amendment`, `retraction` | none | |
| `summary` | yes | non-empty string | none | |
| `session_recorded` | yes | integer, 0 to 2^63-1 | none | |
| `world_time` | no | mapping, below | absent | |
| `status` | no | `canonical`, `quarantined`, `retracted` | `canonical` | |
| `supersedes` | no | id, or `null` | `null` | |
| `provenance` | no | mapping, below | absent | |
| `incidences` | no | list of incidences | empty list | |
| `observations` | no | list of observations | empty list | |

`world_time` takes `calendar` (non-empty string, optional), `start` (required) and `end`
(optional). `start` and `end` are integers from -2^63 to 2^63-1. The unit is the author's: the
schema does not say what one step means.

Event `provenance` takes `source_file` and `line_range` as above, plus `confidence`: an integer
or a finite float from 0 to 1. All three are optional and nothing else is accepted.

An incidence is a mapping with `entity` (an id) and `role` (a non-empty string), both required.
The same `(entity, role)` pair twice in one event is an error. One entity may appear in several
roles, and several entities may share a role.

An observation is a mapping with `observer` (non-empty string), `known_from_session` (integer,
0 to 2^63-1), `certainty` (non-empty string) and `projection` (non-empty string). All four are
required. `observer`, `certainty` and `role` are free text; the schema does not turn any of them
into an enum.

An observation may also carry `about`, a list of entity ids (optional; absent and `[]` are the
same). `about` names the entities this observer associates with the event in this projection. It
records what the observer believes, so it may be wrong, and it need not match the event's
`incidences`. Each entry is an id, checked like an incidence's `entity`; a non-list, a bad id or
the same id twice in one list is an error, and the error names the first index of a duplicate. A
`dm` observation may carry `about` too. An id that names no entity is accepted, as everywhere
else (a reference is data). Compiling stores each entry as one row of the `observation_about`
table.

Authoring rule: an event's `id` and `world_time` are visible to every observer who has an
observation of it; never put a secret in them.

## Types in YAML

Integers are real integers: `true`, `"3"`, `3.0` and a number past the bounds are errors. They
are plain decimal: a leading `+` or `-` is fine, but leading zeros (`010`), `0x`, `0o` and `0b`
forms, a `:` (`1:30`) and a `_` (`1_000`) are errors, because YAML would otherwise read them as
another number. Quote it if you meant text. Bare
words YAML turns into other types are caught by the same rule, so quote them: `id: no` is the
boolean false, and `name: 2026-01-01` is a date, so both are errors until written as `"no"` or
`"2026-01-01"`. A `null` is accepted only for `merged_into` and `supersedes`; to leave any other
optional field out, omit the key. A key the schema does not list is an error at every level, so a
misspelled field never goes silently missing.

## Known non-enforced values

These are free text on purpose, and the schema accepts any non-empty string for them: entity
`type`, the id prefix, a role, an `observer`, a `certainty`, a `projection`, a `calendar`.

## Observation ids

When a vault is compiled, an observation gets an `id` that is its insertion ordinal. It is not a
stable identifier: it changes when an earlier observation is added or removed. Within one event
the same `(observer, known_from_session)` may appear more than once, and the later entry in the
list is the one that wins a tie.

## Forward compatibility

Later versions add fields (alias visibility, lifecycle, and so on) and never change or remove one
that is listed here. Because an unknown key is an error, a file written for a later version is
refused by an earlier one rather than loaded with fields dropped. Enum values are add-only too: a
later version may add a status, never rename or remove one.

The observation `about` field is such an addition (v0.2.0). It adds one table,
`observation_about`, and changes no v0.1.0 table, column or index.

## Example entity

```yaml
id: npc:harbor_warden
type: npc
name: Maren Holt
created_session: 3
aliases:
  - The Warden
  - Old Holt
status: active
tags:
  - harbor
  - guard
provenance:
  source_file: notes/session-03.md
  line_range: [12, 18]
```

## Example event

```yaml
id: evt:harbor_gate_closed
kind: event
summary: The harbor gate is shut and the chain raised.
session_recorded: 4
world_time:
  calendar: reckoning
  start: 1412
  end: 1413
status: canonical
supersedes: null
provenance:
  source_file: notes/session-04.md
  line_range: [40, 52]
  confidence: 0.9
incidences:
  - entity: npc:harbor_warden
    role: actor
  - entity: location:harbor_gate
    role: location
observations:
  - observer: npc:harbor_warden
    known_from_session: 4
    certainty: witnessed
    projection: I saw the chain go up.
```

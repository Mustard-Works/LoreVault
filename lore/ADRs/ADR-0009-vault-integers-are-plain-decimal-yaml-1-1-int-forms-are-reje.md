**Context.** The report-only audit of shipped v0.1.0 (M1) found that `StrictLoader` kept PyYAML's YAML 1.1 int resolver: `010` compiles to 8, `1:30` to 90, `0x1F` to 31, while `08` fails. `known_from_session` is the axis v0.2.0's queries filter on, so a zero-padded session silently leaks later knowledge into an earlier session.

**Decision.** `StrictLoader` has its own int resolver, `^[-+]?(0|[1-9][0-9]*)$`; every other form stays a string and fails `_check_int` with a `SchemaError` at its field. `yaml.SafeLoader` is not modified. `+5` stays accepted because its value does not change. The float resolver is unchanged. `docs/schema.md` says integers are plain decimal, and its id-prefix list follows the handoff (`location:`, not `loc:`; audit L5).

**Consequences.** A vault with a non-decimal integer now fails to compile where it used to compile with a different value; the sample vault has none. Source: mission v020 slice 01, §5.10 R48.

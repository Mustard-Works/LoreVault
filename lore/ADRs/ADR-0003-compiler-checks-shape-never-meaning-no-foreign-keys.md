The vault compiler checks shape, never meaning, and the SQLite index declares no foreign keys.

Why: v0.3.0's consistency rules (LV-CHK-001..006) run on the compiled database and must see dangling references, missing supersedes targets and status inconsistencies. If the compiler refused them, those checks could never fire. The compiler rejects malformed records only: missing or unknown or duplicate keys, wrong types, out-of-range ints, values outside an enum, duplicate ids.

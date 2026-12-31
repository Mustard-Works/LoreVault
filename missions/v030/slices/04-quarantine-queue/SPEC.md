---
id: OPR.99.0.3.4
slice: 04-quarantine-queue
mission: v030
status: active
stage: wip
verified: "2026-12-31 against scaffold (hyper_scope slice create)"
created: "2026-12-31"
intent: "Implement append_quarantine_queue to the mission 5.5 contract: an idempotent, locked, durable append of quarantine-severity conflicts as quoted yaml lorevault-queue blocks that never alters the DM's text."
depends_on: [OPR.99.0.3.1]
hacf_schema: 1
hacf_type: MiniPRD
hacf_status: executed
node_id: vault_checks
parent: lorevault
hacf_touches: [src/lorevault/checks.py, tests/test_checks.py]
hacf_oracle: [[python3, "-m", pytest, tests/test_checks.py, "-q"]]
lore_refs: []
hacf_legacy_source: null
hacf_legacy_order: null
---

# MiniPRD: The quarantine queue writer

## Intent

Implement `append_quarantine_queue(queue_path, conflicts)` to the mission §5.5 contract: an idempotent, locked, durable append of quarantine-severity conflicts as quoted `yaml lorevault-queue` blocks, which never changes the DM's text.

## Covers

US7

## 1. The Confidence Mandate

**Score: 9/10.** The contract is fixed by these sections of the mission spec:
- §2: D13 and D14;
- §5.5: every bullet;
- §5.10: R53-R56, R66 and R67.

The one implementation choice left open is how to call PyYAML's double-quoted emitter. The
round-trip tests decide it, not a reading of PyYAML internals.

## Mini-requirements

1. **US7, scope and idempotency.**
   - Only `severity == "quarantine"` is written (D13).
   - Each entry's `id` is the D14 hash.
   - An id already in the file, whatever its status, is skipped.
   - A second call is byte-identical.
2. **US7, the format.**
   - The header is written on creation only.
   - Each entry is a ```` ```yaml lorevault-queue ```` block with the eight keys in order.
   - Every value is double-quoted, except a bare `null` `entity_id`.
   - `detected_at` comes from a module-level clock function.
   - New entries go in D12 order.
3. **US7, reading.**
   - Fences are matched after `rstrip("\r\n \t")`.
   - Bare `yaml` and other blocks are text.
   - A queue block that does not parse, is not a mapping, or has no `str` `id` raises `ValueError`
     naming its line number, and nothing is written.
4. **US7, writing.**
   - Resolve the path with `realpath` and take `flock(LOCK_EX)` on `<target>.lock`.
   - Copy the existing bytes verbatim, and append LF text.
   - Write a temporary file in the same directory, `fsync` it and set its mode: the existing mode,
     or `0600` for a new file.
   - `os.replace` it, then `fsync` the directory.
   - Create a missing parent directory.
   - When nothing is new: no file is created, and an existing file's bytes and mtime are
     unchanged.
5. **US7, inputs.**
   - `queue_path` is a `str` or a `PathLike`.
   - A `conflicts` that is not a `list` of `Conflict` raises `TypeError`.
   - A directory at the resolved path raises `IsADirectoryError`.

## 3. Implementation Plan (Task List)

- [x] Task 1: `_entry_id(conflict)`, `_utcnow()` and `_quote(s)` (the PyYAML double-quoted
  scalar, one line).
- [x] Task 2: `_read_queue(bytes) -> set[str]` of ids, with the fence and error rules.
- [x] Task 3: `append_quarantine_queue`: validate the input, filter, resolve the path, lock, read,
  skip known ids, then either return or write atomically with `fsync` and the mode.
- [x] Task 4: T7: the header, key order, quoting, the digits-only id (monkeypatched hash), the
  escaping vectors round-tripping, and byte-exact output under a monkeypatched clock.
- [x] Task 5: T8: every case listed in mission §5.6 T8.
- [ ] Task 6: Run `tests/test_checks.py` and the whole suite through the lease.

## 4. The Negative Space (Constraints)

- **DO NOT** rewrite, reorder or delete an existing entry, or any text outside the entry blocks.
  Keep them byte-for-byte, line endings included.
- **DO NOT** replace a symlink with a regular file, or widen an existing file's mode.
- **DO NOT** write `info` or `warn`, or write any `status` but `open`.
- **DO NOT** delete the lock file, or add a lock timeout or a dependency.
- **DO NOT** resolve the vault path. The caller passes `queue_path`.

## Proof contract

- [ ] `pytest tests/test_checks.py` exits 0 via the lease, with T7 showing the quoted format, the digits-only id read back as `str`, and every escaping vector round-tripping.
- [ ] T8 shows byte-identical repeats, unchanged bytes and mtime on a no-op, CRLF and bare-`yaml` text kept, the symlink written through, the mode kept, and `flock` taken with `LOCK_EX`.
- [ ] The whole suite exits 0 via the lease.

## Source material

- `missions/v030/SPEC.md` §2 (D13, D14), §5.5, §5.6 (T7, T8), §5.10 (R53-R56, R66, R67).
- `src/lorevault/compiler.py` (the `secrets` temp-name and `os.replace` write pattern).

## Intent visual

N/A (non-visual slice).

## Status

- compiled

## Dependencies

- OPR.99.0.3.1 (slice 01: `Conflict` and the D12 order). Independent of slices 02 and 03.

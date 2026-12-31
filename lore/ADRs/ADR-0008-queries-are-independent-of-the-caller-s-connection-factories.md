**Context.** `queries.py` takes a caller's connection. Its results broke under a caller's `row_factory` or `text_factory` (RT-06), and SQL such as `NULLS LAST` or JSON functions needs a newer SQLite than the 3.25 the window function requires (RT-08).

**Decision.** Every query runs on a fresh cursor with `row_factory = None`, text arriving as `bytes` is decoded as UTF-8, and no connection attribute is changed. The SQL uses nothing newer than SQLite 3.25: nulls are sorted with `(x IS NULL, x)`, `incidences` are assembled in Python, and a source check forbids `NULLS` and `json_`. The 3.25 guard runs at call time.

**Consequences.** Results are identical under any connection factory, and an old system SQLite fails with a clear `RuntimeError`, not a syntax error. Source: mission v020 §5.1, §5.10 R33, R35, R47.

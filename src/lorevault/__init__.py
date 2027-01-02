"""LoreVault: a local-first, Git-backed campaign state engine for tabletop RPGs."""

__version__ = "0.4.0"

from lorevault.checks import (  # noqa: E402
    Conflict,
    append_quarantine_queue,
    run_all_checks,
)
from lorevault.compiler import compile_vault  # noqa: E402
from lorevault.git_ops import (  # noqa: E402
    GitError,
    commit_session,
    dirty_paths,
    ingested_sessions,
    rollback_session,
)
from lorevault.ingest import (  # noqa: E402
    IngestResult,
    Resolution,
    ingest_session,
    load_candidates,
    resolve_entity,
)
from lorevault.queries import (  # noqa: E402
    get_entity_history,
    get_timeline,
    what_does_observer_know,
)
from lorevault.schema import SchemaError  # noqa: E402

__all__ = [
    "__version__",
    "compile_vault",
    "SchemaError",
    "what_does_observer_know",
    "get_entity_history",
    "get_timeline",
    "Conflict",
    "run_all_checks",
    "append_quarantine_queue",
    "resolve_entity",
    "ingest_session",
    "load_candidates",
    "Resolution",
    "IngestResult",
    "commit_session",
    "rollback_session",
    "dirty_paths",
    "ingested_sessions",
    "GitError",
]

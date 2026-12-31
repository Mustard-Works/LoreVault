"""LoreVault: a local-first, Git-backed campaign state engine for tabletop RPGs."""

__version__ = "0.1.0"

from lorevault.compiler import compile_vault  # noqa: E402
from lorevault.queries import what_does_observer_know  # noqa: E402
from lorevault.schema import SchemaError  # noqa: E402

__all__ = ["__version__", "compile_vault", "SchemaError", "what_does_observer_know"]

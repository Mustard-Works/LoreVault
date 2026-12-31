"""Package-level checks: version agreement and the Python 3.11 syntax floor."""

import ast
import importlib.metadata
from pathlib import Path

import lorevault

SRC = Path(__file__).resolve().parent.parent / "src" / "lorevault"


def test_version_matches_metadata():
    """The module attribute, the installed metadata and the release agree."""
    assert lorevault.__version__ == "0.2.0"
    assert importlib.metadata.version("lorevault") == lorevault.__version__


def test_sources_parse_as_python_311():
    """Every module parses with the 3.11 grammar, whatever Python runs the test."""
    files = sorted(SRC.rglob("*.py"))
    assert files, "no sources found under src/lorevault"
    for path in files:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 11))

# LoreVault Master Handoff

## Executive Summary & Mission

LoreVault is a standalone, local-first, Git-backed temporal hypergraph state engine, CLI, and Python library for tabletop RPG campaign management. It enables DMs and narrative agents to ingest both structured YAML/Markdown edits and unstructured prose session logs, maintain a consistent canonical world state without manual approval bottlenecks, enforce deterministic visibility masks separating DM canon from party and faction knowledge, and export spoiler-safe artifacts one way into Foundry VTT and external Tablehand workflows.

This handoff suite contains zero-ambiguity engineering specifications for an autonomous HACF software factory rig covering `v0.1.0` through `v1.0.0`. Every module path, schema field, rule ID, CLI command, and acceptance test is explicitly defined.

## Hard Engineering, Licensing, and Clean-Room Constraints

1. **License:** MIT License. Zero copyleft (`GPL`, `AGPL`, `LGPL`, `ASE`) dependencies permitted.
2. **Core Runtime Dependencies:** Python 3.11+, standard library (`sqlite3`, `pathlib`, `json`, `hashlib`, `dataclasses`, `argparse`), and `pyyaml>=6.0`. Development dependencies: `pytest>=8.0`.
3. **Local-First & Git-Friendly:** Plain-text YAML and Markdown files under Git serve as the single source of truth. The compiled SQLite database (`lorevault.db`) is a disposable, gitignored materialized index rebuilt deterministically from plain text.
4. **No Mandatory Daemons or SaaS:** No hosted services, no mandatory MCP server, and no direct writes into running Foundry VTT LevelDB databases.
5. **Clean-Room & Portfolio Boundaries:** Standalone repository (`LoreVault`). External agent skills such as Tablehand (`github.com/Eta-Partners/tablehand`) invoke LoreVault via CLI or Python SDK. Hypergraph modeling patterns are adapted cleanly from HAKF / Metis (`github.com/tjmustard/metis-hakf`) without bundling sibling repo code.
6. **Three-Axis Temporal & Epistemic Model:** Never collapse visibility into a single boolean or tier tag on events. Always separate (1) in-world chronology (`world_time`), (2) table session sequence (`session_recorded`), and (3) observer-scoped knowledge/belief projections (`observations`).
7. **Autonomous Curation Safeguard:** The `lore-keeper` skill uses optimistic auto-commits (`status: canonical`, confidence `>= 0.85`, zero conflicts) backed by Git revertability, and routes contradictions, ambiguous merges, retirements, and low-confidence extractions to `status: quarantined` plus `quarantine/queue.md`.

## Repository Directory Tree

    LoreVault/
    ├── LICENSE
    ├── pyproject.toml
    ├── README.md
    ├── .gitignore
    ├── docs/
    │   ├── schema.md
    │   └── handoff/
    │       ├── LoreVault_Master_Handoff.md
    │       ├── LoreVault_Living_Master_Plan.md
    │       ├── v0.1.0.md
    │       ├── v0.2.0.md
    │       ├── v0.3.0.md
    │       ├── v0.4.0.md
    │       ├── v0.5.0.md
    │       └── v1.0.0.md
    ├── skills/
    │   └── lore-keeper/
    │       └── SKILL.md
    ├── src/
    │   └── lorevault/
    │       ├── __init__.py
    │       ├── schema.py
    │       ├── compiler.py
    │       ├── queries.py
    │       ├── checks.py
    │       ├── git_ops.py
    │       ├── ingest.py
    │       ├── cli.py
    │       └── exporter/
    │           ├── __init__.py
    │           └── foundry.py
    └── tests/
        ├── fixtures/
        │   └── sample_vault/
        │       ├── entities/
        │       ├── events/
        │       └── sessions/
        ├── test_compiler.py
        ├── test_queries.py
        ├── test_checks.py
        ├── test_ingest.py
        └── test_foundry_export.py

## Version Roadmap Table

| Version | Title | Primary Deliverable | Key Acceptance Gate |
| :--- | :--- | :--- | :--- |
| `v0.1.0` | Package Scaffold, Schema & SQLite Compiler | `pyproject.toml`, MIT `LICENSE`, `schema.py`, `compiler.py`, canonical YAML spec | Deterministic SQLite rebuild twice from fixtures yields identical rows and passes `pytest` |
| `v0.2.0` | Epistemic Query Engine & Leakage Firewall | `queries.py` (`what_does_observer_know`, entity/timeline traversal) | Zero DM spoiler leakage at session 12 vs. session 14 reveal; quarantined items hidden by default |
| `v0.3.0` | Deterministic Consistency Checks & Quarantine | `checks.py` (`LV-CHK-001` through `LV-CHK-006`), `quarantine/queue.md` writer | Synthetic conflict fixture suite triggers all 6 rules with exact severities and exemptions |
| `v0.4.0` | Alias Resolution, Git Ops & Lore Keeper Skill | `ingest.py`, `git_ops.py`, `skills/lore-keeper/SKILL.md` | High-confidence updates auto-commit; low-confidence/conflicting updates quarantine; rollback reverts cleanly |
| `v0.5.0` | One-Way Foundry VTT Exporter | `exporter/foundry.py` generating `party/` and `dm/` JSON/Markdown bundles | Deterministic 16-char SHA-256 IDs; zero DM/quarantine content in `party/` export directory |
| `v1.0.0` | Unified CLI, Tablehand Integration & Release | `cli.py` (`compile`, `query`, `check`, `ingest`, `rollback`, `export foundry`), docs | End-to-end campaign workflow CLI smoke test passes with exit code 0 and zero copyleft deps |

## Embedded Living Master Plan Template

See `LoreVault_Living_Master_Plan.md` in this handoff suite for the active, unabridged private project record.

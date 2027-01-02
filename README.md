<!--
README standard. `python3 .agents/scripts/hyper_readme.py check` reads this file.
The release badge shows v0.4.0.
-->

<div align="center">
    <img src="assets/brand/icon-256.webp" alt="LoreVault icon" width="128"/>
    <h1>LoreVault</h1>
    <h3><em>A local-first, Git-backed campaign state engine for tabletop RPGs</em></h3>
</div>

<p align="center">
    <img src="assets/brand/banner-1280x720.webp" alt="LoreVault banner" width="640"/>
</p>

<!-- hacf:pitch -->
<p align="center">
    <strong>LoreVault is a campaign state engine for tabletop RPGs. It keeps your campaign's canon as plain YAML files in a Git repository and compiles them into a SQLite index you can query. It covers the path from records on disk to a deterministic database:</strong>
</p>

<!-- one bullet per released version, oldest first -->
- A YAML record schema and a deterministic SQLite compiler (v0.1.0);
- Observer-scoped, point-in-time queries that keep DM-only and future-session content out of what a player or faction knew (v0.2.0);
- Deterministic consistency checks that return typed conflicts, and a DM-only quarantine queue for the ones that must not become canon silently (v0.3.0);
- Exact-match alias resolution, a gate that writes candidate events as canon or quarantine, and one revertible Git commit per session (v0.4.0).
<!-- /hacf:pitch -->

<p align="center">
    <a href="https://github.com/Mustard-Works/LoreVault/releases/latest"><img src="https://img.shields.io/badge/release-v0.4.0-blue" alt="Latest Release"/></a>
    <a href="https://github.com/Mustard-Works/LoreVault/stargazers"><img src="https://img.shields.io/github/stars/Mustard-Works/LoreVault?style=social" alt="GitHub stars"/></a>
    <a href="https://github.com/Mustard-Works/LoreVault/blob/main/LICENSE"><img src="https://img.shields.io/github/license/Mustard-Works/LoreVault" alt="License"/></a>
</p>

---

## Table of Contents

- [🤔 What is LoreVault?](#-what-is-lorevault)
- [✨ Features](#-features)
- [⚡ Get Started](#-get-started)
- [📚 Core Architecture](#-core-architecture)
- [📂 Directory Structure](#-directory-structure)
- [🛠️ Development](#️-development)
- [🗺️ Roadmap](#️-roadmap)
- [📚 References](#-references)
- [📄 License](#-license)

## 🤔 What is LoreVault?

A campaign accumulates facts: who did what, when, and who knows about it. LoreVault keeps those
facts as human-readable YAML records (entities and events) that live in Git, so every change to
canon is reviewable and reversible. A compiler turns the records into a SQLite database, so later
versions can ask questions of the campaign without reading every file.

## ✨ Features

### Schema and SQLite compiler (v0.1.0)
- **YAML record format**: entities and events with strict validation, documented in [docs/schema.md](docs/schema.md).
- **`compile_vault`**: reads a vault directory and writes a SQLite database.
- **Deterministic**: compiling the same vault twice yields identical rows.
- **Atomic rebuild**: the database is built beside the old one and swapped in, so a failed compile never destroys the last good index.

### Epistemic queries and leakage firewall (v0.2.0)
- **`what_does_observer_know`**: what the dm, the party or any other observer knew at a given session.
- **`get_entity_history`** and **`get_timeline`**: one entity's history, or the whole timeline in world order, through one observer's eyes.
- **Firewall by absence**: a non-dm result is built only from that observer's own observations, never from DM text. It stops accidental cross-observer reads; it is not authorization.
- **Quarantine aware**: quarantined events are hidden unless asked for; retracted events are never returned.
- The read-side contract is in [docs/queries.md](docs/queries.md).

### Consistency checks and quarantine queue (v0.3.0)
- **`run_all_checks`**: six deterministic, read-only rules (`LV-CHK-001` to `LV-CHK-006`) over a compiled index, returning typed `Conflict` records in a fixed order: a dead or retired entity's later appearance, broken `supersedes` chains, two owners of one unique item, dangling or merged references, names leaked into party or public text, and low-confidence or `provisional:` extractions.
- **`append_quarantine_queue`**: appends the quarantine-severity conflicts to a DM-only Markdown queue. It is idempotent and add-only, and it keeps everything already in the file byte for byte.
- **Checks report, never repair**: nothing in a vault or database changes.
- The rule, queue and delta-gate contract is in [docs/checks.md](docs/checks.md).

### Ingest, Git ops and the Lore Keeper skill (v0.4.0)
- **`resolve_entity`**: links a mention only on an exact id, name or alias; anything else is held under a provisional id with suggestions for the DM.
- **`ingest_session`**: decides each candidate event (canonical or quarantined) with the delta gate plus rules that always hold retirements and unchecked citations of the dead, and writes them all or none.
- **`commit_session`** and **`rollback_session`**: one scoped commit per session, and a history-preserving revert, newest session first. Git is required for `git_ops`; it runs local Git only.
- **`skills/lore-keeper/SKILL.md`**: the agent procedure from session log to commit.
- The ingest and Git contract is in [docs/ingest.md](docs/ingest.md).

## ⚡ Get Started

### 1. Prerequisites

- Python 3.11 or newer.

### 2. Install

```bash
pip install -e ".[dev]"
```

### 3. Compile a vault

```python
from pathlib import Path
from lorevault import compile_vault
conn = compile_vault(Path("tests/fixtures/sample_vault"), Path("lorevault.db"))
for row in conn.execute("SELECT id, name FROM entities"):
    print(row)
```

## 📚 Core Architecture

`schema.py` turns YAML text into validated, frozen records and knows nothing about SQLite.
`compiler.py` discovers files, calls the schema, and writes rows, and knows nothing about YAML
semantics. `queries.py` only reads the compiled index, with `SELECT` statements. `checks.py` does the same for its rules, and its one write is the quarantine queue file. `ingest.py` is the only writer of events, and `git_ops.py` the only caller of Git. The compiled
`lorevault.db` is a build output, never committed.

## 📂 Directory Structure

- `src/lorevault/` - the package: `schema.py` and `compiler.py` at v0.1.0, `queries.py` at v0.2.0, `checks.py` at v0.3.0, `ingest.py` and `git_ops.py` at v0.4.0.
- `tests/` - unit tests and the sample vault in `tests/fixtures/sample_vault/`.
- `docs/` - the record schema (`schema.md`), the read-side contract (`queries.md`), the checks and queue contract (`checks.md`), the ingest and Git contract (`ingest.md`) and the roadmap (`ROADMAP.md`).

## 🛠️ Development

This project is built with the Hypergraph Agentic Coding Framework (HACF) as its toolchain.

## 🗺️ Roadmap

The plan is kept in [docs/ROADMAP.md](docs/ROADMAP.md).

### Built
- v0.1.0: Package Scaffold, Schema & SQLite Compiler
- v0.2.0: Epistemic Query Engine & Leakage Firewall
- v0.3.0: Deterministic Consistency Checks & Quarantine
- v0.4.0: Alias Resolution, Git Ops & Lore Keeper Skill

### Planned
- v0.5.0: One-Way Foundry VTT Exporter
- v1.0.0: Unified CLI, Tablehand Integration & Release

## 📚 References

None are cited.

## 📄 License

This project is licensed under the terms of the MIT open source license. Please refer to the [LICENSE](./LICENSE) file for the full terms.

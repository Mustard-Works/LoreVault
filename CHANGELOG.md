# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-12-28

### Added
- Package scaffold: `pyproject.toml` on `flit_core`, MIT `LICENSE`, Python 3.11+.
- YAML record schema for entities and events, documented in `docs/schema.md`.
- `compile_vault`: a deterministic SQLite compiler with an atomic rebuild.
- A sample vault for tests.
- README and roadmap.

### Data licence
The sample vault is the team's own invention (no third-party setting text); `release-lines` lists no
third-party data.

### Notes
- Tests ran on the host's Python only; Python 3.11 is untested until v1.0.0.
- The sample vault's faction is the invented Ashen Hand, not the published-setting name the v0.2.0 handoff gate uses; that gate's `suspected` projection is the one naming the Ashen Hand.

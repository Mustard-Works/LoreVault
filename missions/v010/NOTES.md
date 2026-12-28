---
mission: OPR.99.0.1
name: v010
created: "2026-12-28"
---

# Notes - v010

Context and observations that help the mission but do not change its `SPEC.md` contract or its
`PROGRESS.md` acceptance checklist belong here. `hyper_lore.py note --mission <dir>` appends them.

## Notes

- 2026-12-28 - mission scaffolded.
- 2026-12-28 [field-note] (agent:hyper-execute, slice OPR.99.0.1.1) Ledger did not exist at slice 01; ran hyper_ledger init, then ensure-node for System node lorevault (src/lorevault/**) so package_scaffold could be member_of it; ensure-node skipped src/lorevault/__init__.py as owned by lorevault. Lease run: first pytest attempt exit 75 (host busy), retry job=check rc=0. anchors: none
- 2026-12-28 [field-note] (agent:hyper-execute, slice OPR.99.0.1.2) hyper_readme.py check exits 3 (unknown: CHANGELOG has no released version) in the pre-release shape; the slice premise of exit 0 cannot hold until slice 06 dates 0.1.0. A scratch copy with a dated heading and v0.1.0 moved to Built passes (exit 0), so the slice-06 flip is clean. anchors: none
- 2026-12-28 [field-note] (agent:hyper-execute, slice OPR.99.0.1.3) PyYAML builds the Reader (and raises ReaderError on unprintable characters) inside the loader constructor, so StrictLoader(text) must sit inside the try that wraps YAMLError; SchemaError subclasses ValueError, so a broad ValueError handler would re-wrap it. anchors: none
- 2026-12-28 [field-note] (agent:hyper-execute, slice OPR.99.0.1.4) ensure-node vault_compiler left depends_on empty (the slice frontmatter depends_on names a slice id, not node vault_schema); no ruff in .venv or on PATH, so the pre-commit lint is skipped and format was kept by hand. anchors: none
- 2026-12-28 [field-note] (agent:hyper-execute, slice OPR.99.0.1.5) hyper_data.py validate needs allow_overlap: true on the sample_vault SOURCES entry (tests/fixtures is under data.paths); ensure-node skipped the glob touch, set with --files as a comma list. hacf-host.py job run --job <name> --rig <rig> -- <argv> is the lease runner. anchors: none
- 2026-12-28 [field-note] (agent:hyper-execute, slice OPR.99.0.1.6) release_docs node touches docs/schema.md and the two fixture files, which vault_schema and vault_compiler own; ensure-node skipped them, so the updater also marked those two nodes dirty. hyper_data.py release-lines prints nothing for an all-own SOURCES.yml, so Data licence holds one sentence. anchors: none

## Lore capture

- replans: 4
- replan commits: dc1e344 (slice 02 oracle to the pre-release exit, R23); 4a5bbc0 (slice 04 owns the undecodable-bytes test, R24); 371ad90 (slice 06 placeholder grep scoped to product files); f9e6762 (slice 06 folds TJ's answers: faction renamed to the Ashen Hand, privacy scan allows the accepted handle form, R25-R27)
- stories: STORY-0001, STORY-0002, STORY-0003, STORY-0004

<!-- BEGIN HACF MANAGED BLOCK: hacf -->
# Claude Code Integration Guide

> **HACF as a Toolchain:** This project uses the Hypergraph Agentic Coding Framework
> (HACF) as its development toolchain. The skills in `.agents/skills/`, the scripts
> in `.agents/scripts/`, and the schemas in `.agents/schemas/` are development tools —
> they are **not** subjects of this project's plans, PRDs, or architecture docs.
> When you create SuperPRDs, MiniPRDs, or architecture nodes, you are documenting
> **this project**, not the HACF framework itself.

> **For Human Developers:** See HACF's README (<https://github.com/tjmustard/Hypergraph-Agentic-Coding-Framework#readme>) for the complete usage guide, available slash
> commands, and setup instructions.

---

## For Claude Code: System Mandates

Read `AGENTS.md` for the full framework system mandates that apply to all IDEs. Its first line is
the trailhead: start at `lore/MAP.md`, then `SPEC.md`, then the active mission under `missions/`.
AGENTS.md also lists the lore nodes that bind you and the stated limits of the agent firewall.

**Claude Code-specific overrides and additions:**

### v0.6.0 Notes
- Run every framework script with `python3`, never a bare `python`.
- Lore approvals (`/hyper-lore-approve`, `/hyper-audit` Phase 3.5) need the **default or
  acceptEdits** permission mode; in bypassPermissions, dontAsk or plan the gate hook denies them
  (switch with Shift+Tab and retry).

### Tool Names
When skills say "read/write/run/edit a file," use these Claude Code tools:

| Action | Tool |
|---|---|
| Read a file | **Read** tool |
| Write a file | **Write** tool |
| Edit a file | **Edit** tool |
| Run a shell command | **Bash** tool |
| Ask the user a question | **AskUserQuestion** tool |
| Search file patterns | **Glob** tool |
| Search file contents | **Grep** tool |

### Skill Invocation
Skills are available as slash commands in `.claude/commands/`. Each command is a thin bridge
that reads its corresponding `.agents/skills/hyper-<name>/SKILL.md`. When the user invokes a command,
the skill file provides the full instructions.

### Task Tracking
For any task involving 3 or more steps, use the built-in task tools **before** starting work:
- **TaskCreate** — create tasks with clear subjects
- **TaskUpdate** — mark `in_progress` when starting, `completed` when done
- **TaskList** — check overall progress

### Context Window Management
When a skill instructs you to "open a new context window": **complete the current agent turn**,
then inform the user to start a new conversation thread for the next phase. This prevents
cross-contamination between adversarial agents (the Red Team must not see the Architect's
conversation history).

### Safe Sandboxing & Automation
When instructed to write experimental code, test tools, or execute destructive scripts, you must **always checkout a branch prefixed with `research/` or `swimlane/`**.

These prefixes act as an automatic local sandbox. They are intercepted by a repository `pre-push` hook, physically preventing you from accidentally pushing unstable code or broken logic to the remote server. Never execute large automated changes directly on `main` or a feature branch.

---

## Schema Definitions

See `AGENTS.md` → "Schema Definitions" for SuperPRD, MiniPRD, and architecture.yml schemas.
These are the templates to use when creating specifications for **this project**.
<!-- END HACF MANAGED BLOCK: hacf -->

# LoreVault: project rules

These rules belong to the project and sit outside HACF's managed block. Each one holds until TJ says otherwise. Decisions log (off this repo): `~/.hacf/plans/lorevault/DECISIONS.md`.

- **Not HACF's lore.** LoreVault is a tabletop-RPG campaign state engine with its own "lore", "canon" and `lore-keeper` skill. HACF's `lore/`, `lore_hypergraph.yml` and `/hyper-lore-*` commands are this project's engineering decision records. Keep the two apart in names, paths and commits: product code lives under `src/lorevault/`, `skills/lore-keeper/` and `tests/`, never in HACF's `lore/`.
- **Inputs are untouchable.** `docs/handoff/` holds TJ's handoff suite: the Master Handoff, the Living Master Plan, v0.1.0 to v1.0.0, and the zip. Read it, but never edit, rename or delete it. A change to an input is TJ's, through the lead.
  - The Living Master Plan that the handoff asks the team to maintain is kept as a working copy at `docs/Living_Master_Plan.md`, started from the handoff's version. The handoff copy stays as delivered.
- **Metis is closed (hard).** No seat reads, lists, searches or copies Metis / HAKF code: `~/PROJECTS/hakf` or `github.com/tjmustard/metis-hakf` (private). That covers a search rooted at `~` or `~/PROJECTS` that could reach it, and asking another seat or tool to look. It holds unless TJ grants a specific request through the operator (TJ, 12-27, Q2 "A").
  - The handoff says the hypergraph patterns are "adapted cleanly" from it. Work only from the handoff's own text.
- **Tablehand is unread.** Don't read `github.com/Eta-Partners/tablehand` until TJ says so (licence before code). LoreVault only offers its own CLI and Python SDK for Tablehand to call.
- **Licence before code, for every dependency.** TJ's hard rule: "Don't look at any code unless the license is confirmed safe first".
  - Read only a licence until it's confirmed safe.
  - The package and its required dependency tree must be MIT, Apache-2.0 or BSD-2/3-Clause only. No copyleft: nothing GPL, AGPL or LGPL, and no ASE (Master Handoff, rule 1).
  - The runtime is the standard library plus `pyyaml>=6.0`; development adds `pytest>=8.0` (rule 2). Anything more needs a licence check and a reason.
  - Record each check (package, version, licence, how it was read) in the slice proof.
- **Denied:** the `treg` tool and skill.
- **Licence of this repository:** MIT. The holder in `LICENSE` is "Thomas J. L. Mustard Ph.D." The first mission writes it (v0.1.0). Sample campaign data in fixtures is the team's own invention. Adding anyone else's setting or data is TJ's call.
- **Remote.** `origin` is a PUBLIC GitHub repository, https://github.com/Mustard-Works/LoreVault, in the Mustard Works organization. Every push is public.
  - Standing go (TJ, 12-27, Q4 "A"): push each version once its release gate passes (tests, the licence check, the privacy scan). Nothing is pushed before that.
  - The kit's pre-push hook and the data guard (`SOURCES.yml`) stay on.
- **Compute.** CPU only, and every test run goes through the host's heavy-job queue (lease).
- **Portability.** Linux and macOS. Put no home paths, hostnames or machine-specific setup in tracked files. `lorevault.db` is a gitignored build output (Master Handoff, rule 3).
- **Priority.** Last on the host, after OTSLib (TJ, 12-27, Q3 "A"). The full order is kept off this public repo. Its stop line is 80% weekly; TJ raised it to 90% until Sat 01-02 6 PM PST.
- **Commit footer:** the two lines HACF's commit-msg hook checks, as in every HACF project:
  - `Agentic-Assistant: OpenRig (Claude Code harness) · model <model-id>`
  - `Agentic-Framework: HACF v<version> (OpenRig)`

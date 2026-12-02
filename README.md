# Praxion

[![License](https://img.shields.io/github/license/francisco-perez-sorrosal/Praxion)](LICENSE)
[![Release](https://img.shields.io/github/v/release/francisco-perez-sorrosal/Praxion)](https://github.com/francisco-perez-sorrosal/Praxion/releases/latest)
[![Last Commit](https://img.shields.io/github/last-commit/francisco-perez-sorrosal/Praxion)](https://github.com/francisco-perez-sorrosal/Praxion/commits/main)

**A structured layer of reusable expertise — skills, agents, rules, and memory — that operationalizes spec-driven development and context engineering into reliable, context-aware results.**

This is my vision for turning AI assistance into a disciplined engineering system. There are many frameworks like this, but this one is mine: an orchestration of established engineering conventions, workflows, and architectural thinking into the assistant's loop, so it operates with continuity and stronger judgment.

Every non-trivial feature starts from a behavioral spec with traceable requirements that thread through architecture, planning, implementation, and verification.

The name combines *praxis* (knowledge into action) and *axon* (signal transmission) — the bridge between cognition and implementation.

Compatible with **Claude Code** (primary), **Claude Desktop**, **Cursor**, and AGENTS.md-aware agents such as **Codex**.

## Contents

- [What You Get](#what-you-get)
- [Quick Start](#quick-start)
- [Core Concepts](#core-concepts)
- [Guiding Principles](#guiding-principles)
- [What's Included](#whats-included)
- [Installation](#installation)
- [Documentation](#documentation)

## What You Get

- **107 skills** — Python, API design, CI/CD, deployment, observability, refactoring, spec-driven development, security review, testing, ML/AI training, web/TUI/API interface design, and more. Loaded automatically when the task matches. 35 of them are user-invoked workflows — commits, worktrees, memory management, project scaffolding, testing, releases, code review, roadmap generation, metrics, ML experiment dispatch — invoked with `/<name>`.
- **17 specialized agents** — research, architecture, interface design, planning, implementation, testing, verification, structural validation, roadmap cartography. They collaborate on complex features through a shared-document pipeline.
- **23 rules** — coding style, git conventions, documentation standards, agent coordination. Auto-loaded by context.
- **MCP servers** — agent-lifecycle observability via the Task Chronograph server.
- **Multi-session launcher** — `praxion-parallel` spawns N Claude Code sessions in native Warp or iTerm2 tabs, each isolated in its own git worktree, each visually distinguished by per-tab color and role-pinned via `--append-system-prompt`. Comes with an ephemeral web launcher (`praxion-parallel --ui`) and six built-in recipes for common parallel patterns. See [Multi-Session Workflows](docs/multi-session.md).
- **Architecture-as-Code + Documentation-as-Code stack** — fence convention, fitness functions, golden-rule pre-commit gate, `architect-validator` agent, architecture CI workflow, REQ↔architecture traceability, periodic `sentinel` audit, Diátaxis-aligned doc taxonomy. See [docs/aac-dac.md](docs/aac-dac.md) for how the mechanisms compose.

## Quick Start

```bash
git clone https://github.com/francisco-perez-sorrosal/Praxion.git
cd Praxion
./install.sh            # Claude Code (default)
./install.sh --check    # Verify installation
```

Other targets: `./install.sh desktop` (Claude Desktop), `./install.sh cursor` (Cursor), `./install.sh codex /path/repo` (Codex / AGENTS.md-aware agents). See [Installation](#installation) for the per-target detail.

### Onboard a Project

Praxion is installed once and set up per project. A project you never set up keeps only Praxion's core conventions (the behavioral contract and git conventions) and your personal instructions. The agent pipeline, its procedures and the project record (`.ai-state/`) arrive only in projects you set up.

**1. Choose who gets the plugin** (its skills, agents and hooks):

| Scope | Command | Who gets it |
| --- | --- | --- |
| `user` (recommended) | `./install.sh`, or `claude plugin install praxion@bit-agora --scope user` | You, in every project |
| `project` | `claude plugin install praxion@bit-agora --scope project`, run in the project | Everyone working in the repository: commit `.claude/settings.json`, and each person runs the same command once per clone |
| `local` | `claude plugin install praxion@bit-agora --scope local`, run in the project | You, in that repository only |

The `claude plugin` commands need the marketplace added once: `claude plugin marketplace add francisco-perez-sorrosal/bit-agora`.

> [!NOTE]
> Run the `project` and `local` installs from the project's own directory: the project-scope option of `install.sh` applies to the directory `install.sh` runs in. With either scope, the first session in the project still links the `praxion-project` command into `~/.local/bin/` and Praxion's rules into `~/.claude/rules/` for your user, so the behavioral contract loads in all your sessions.

**2. Set the project up**, from the terminal with `praxion-project` or in a Claude Code session with the skill. `/praxion:onboard-project` covers every case: it reads where the project stands, then sets it up or names the command that does.

| Your project | Terminal | Claude Code session |
| --- | --- | --- |
| New, from scratch | `praxion-project init ~/dev/my-app --brief "What it is for"` | `/praxion:onboard-project` in an empty directory |
| Existing repository, not yet on Praxion | `praxion-project plan`, then `praxion-project apply` | `/praxion:onboard-project` |
| Fresh clone of a repository already on Praxion | `praxion-project apply --local-only` | `/praxion:onboard-project` |
| Set up by an earlier Praxion, after you update Praxion | `praxion-project upgrade`, or `praxion-project upgrade --all` for every project that is behind | `/praxion:upgrade-project` (`check` only previews) |
| Taking Praxion out | `praxion-project remove` | `/praxion:offboard-project` |

- `praxion-project status` says where a project stands (exit `0` when current). `plan` shows what `apply` would change and changes nothing.
- Nothing is committed or staged. Review with `git status`, then commit.
- An existing project must be a git repository: run `git init` first. `apply` refuses uncommitted edits; commit them first or pass `--allow-dirty`.
- `--profile minimal|standard|all` and `--with`/`--without <capability>` choose what is installed. `--mode hackathon` (`/praxion:onboard-project hackathon`) sets up a [hackathon project](#project-archetypes); `apply --mode full` (`/praxion:onboard-project promote`) promotes it later.

See [Project Onboarding](docs/onboarding.md) for each journey in full, the answers, sidecar placement and the contract.

## Core Concepts

The ecosystem has five building blocks that layer from always-on background knowledge down to delegated complex work.

- **Rules** — domain knowledge loaded automatically by relevance. Declarative constraints (coding style, git conventions) the assistant applies without explicit invocation.
- **Skills** — reusable knowledge modules loaded on demand. Deeper than rules: workflows, procedures, and reference material for specific domains.
- **User-invoked skills** — the frequent workflows, run by name: `/co` for commits, `/create-worktree` for git worktrees, `/onboard-project` for bringing a project into the ecosystem. Each is a skill that can carry supporting reference files loaded progressively.
- **Agents** — autonomous subprocesses for complex multi-step tasks. Each runs in its own context with a specialty and communicates through shared documents, forming a pipeline.
- **MCP servers** — external tool servers for capabilities like persistent memory and task observability.

For the layered architecture, the rules-vs-skills decision model, and the agent pipeline flow, see [Core Concepts](docs/concepts.md).

### Project Archetypes

Praxion manages three project archetypes through one shared pipeline:

- **Traditional SWE** — the default; covered by the full skill catalog.
- **Agentic-AI apps** — agents-as-products; activated by `agentic-sdks`, `agent-evals`, `mcp-crafting`, `communicating-agents`.
- **ML/AI training** — pre-training projects with compute budgets, eval thresholds, and experiment loops; activated by `ml-training`, `llm-training-eval`, `neo-cloud-abstraction`, `experiment-tracking`. Run `/run-experiment` to dispatch a training run, `/check-experiment` to poll one. See the [ML/AI Training Onramp](docs/ml-training-onramp.md).

Orthogonal to the archetypes, **hackathon mode** is a project-scoped opt-in that replaces the 5-tier process selector with a flexible-entry **Hackathon Spine**: a fixed-order pipeline you enter at any stage by describing what you need in natural language, move around in freely mid-task, and exit. Test/SDD/ADR ceremony is relaxed for proof-of-concept work; the behavioral contract and the verifier remain. Enabled via `praxion-project apply --mode hackathon`; promote to fully managed later with `praxion-project apply --mode full`; day-to-day launch is `scripts/praxion-hackathon`. Component map: [Architecture Guide §11](docs/architecture.md#11-hackathon-mode).

## Guiding Principles

Five durable principles shape how Praxion evolves, extending the global philosophy in `~/.claude/CLAUDE.md`.

- **Token budget is a first-class constraint.** Always-loaded content (CLAUDE.md files + unscoped rules) ships into the first 25,000 tokens of every session — a failure-mode guardrail, not a target. `paths:` scoping and progressive-disclosure skills keep that ceiling inviolate.
- **Measure before optimizing.** Don't guess what improves output quality — measure it. The eval framework, sentinel audits, and the memory observation store turn intuition-driven tuning into evidence-driven design.
- **Standards convergence is an opportunity.** MCP, AGENTS.md, and A2A let Praxion's patterns reach beyond any single assistant. Cross-tool portability to Cursor, Claude Desktop, and the next wave of agentic tooling is intentional.
- **Curiosity over dogma.** Emerging patterns may reshape assumptions. Keep the architecture open — known limitations are tracked in [`CLAUDE.md`](CLAUDE.md#known-claude-code-limitations) and revisited when fixes ship.
- **Behavioral contract over polite compliance.** A disciplined assistant is not a polite one. When the user's direction collides with the philosophy, the assistant surfaces the collision instead of quietly executing around it.

The behavioral contract is a first-class operational pillar — enforced through an always-loaded rule, agent-runtime self-tests, and named failure-mode tags in verification reports. Four named behaviors define it:

- **Surface Assumptions** — state your interpretation upfront and surface each gap-filling assumption as you make it, unconditionally — a plausible default never *feels* like ambiguity. Pause before acting only when a surfaced assumption is load-bearing and hard to reverse, or could produce the wrong artifact.
- **Register Objection** — when a request violates scope, structure, or evidence: state the conflict with a reason before complying or declining. Silent agreement is a contract violation.
- **Stay Surgical** — touch only what the change requires; if scope grew, stop and re-scope instead of silently expanding.
- **Simplicity First** — prefer the smallest solution that meets the behavior; every added line, file, or dependency must earn its place.

## What's Included

### Skills

Reusable knowledge modules loaded automatically based on context. See [skills/README.md](skills/README.md) for the full catalog with activation triggers.

| Category                 | Skills                                                                                                                                                                                        |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| AI Assistant Crafting    | skill-crafting, agent-crafting, mcp-crafting, rule-crafting, hook-crafting                                                                                                   |
| Platform Knowledge       | claude-ecosystem, agentic-sdks, communicating-agents, llm-prompt-engineering                                                                                                                  |
| Planning & Communication | roadmap-planning, roadmap-synthesis, stakeholder-communications                                                                                                                               |
| Design & Architecture    | api-design, data-modeling, deployment, observability, performance-architecture                                                                                                                |
| ML/AI Training           | ml-training, llm-training-eval, neo-cloud-abstraction, experiment-tracking                                                                                                                    |
| Documentation            | api-documentation, doc-management                                                                                                                                                             |
| Software Development     | python-development, python-prj-mgmt, project-exploration, refactoring, code-review, software-planning, spec-driven-development, agent-evals, cicd, testing-strategy, test-coverage, versioning |
| Security                 | context-security-review                                                                                                                                                                       |
| OSS Contribution         | upstream-stewardship                                                                                                                                                                          |
| Project                  | agent-readiness, id-decontamination                                                                                                                                                           |

User-invoked skills run by name with `/<name>` (`/praxion:<name>` in Claude Code plugin mode). Frequently used:

- `/co`, `/cop` — create a commit (and push)
- `/create-worktree`, `/merge-worktree` — git worktree lifecycle
- `/onboard-project` — bring a project into the ecosystem
- `/roadmap` — produce a lens-audited `ROADMAP.md`
- `/project-metrics`, `/eval-praxion` — health metrics and out-of-band quality evals
- `/run-experiment`, `/check-experiment` — ML training experiment dispatch

The [skills catalog](skills/README.md) lists every one with its activation triggers.

### Agents

17 autonomous agents for complex, multi-step tasks, organized by pipeline role. See [agents/README.md](agents/README.md) for the pipeline diagram and usage patterns.

| Role            | Agents                                                                              |
| --------------- | ----------------------------------------------------------------------------------- |
| Ideation        | `promethean` — feature-level ideation from project state                            |
| Research & design | `researcher`, `systems-architect`, `interface-designer`, `context-engineer`       |
| Planning        | `implementation-planner` — step decomposition and execution supervision             |
| Build           | `implementer`, `test-engineer`, `doc-engineer`                                      |
| Verification    | `verifier`, `architect-validator` — acceptance review and code↔DSL↔ADR validation   |
| Independent     | `sentinel` (ecosystem audit), `skill-genesis` (learning harvest), `roadmap-cartographer`, `cicd-engineer` |

`skill-genesis` runs as an autonomous, on-demand learning-harvest report writer (invoked via `/skill-genesis`); proposals are dispositioned later via `/skill-genesis-review`.

### Rules

Domain knowledge files loaded by the assistant within scope (personal = all projects, project = that project). See [rules/README.md](rules/README.md) for the full catalog and the rules-vs-skills decision model.

### Observability

Agent pipeline tracing via OpenTelemetry and [Arize Phoenix](https://github.com/Arize-ai/phoenix). Every session — pipeline runs, native Claude Code agents, tool calls — is traced and persisted. One Phoenix instance serves all projects on the machine with per-project isolation.

```bash
phoenix-ctl install         # Install daemon (~300MB, starts on login)
open http://localhost:6006  # Trace UI
```

See [Observability](docs/observability.md) for architecture, multi-project workflow, configuration, and troubleshooting.

### Multi-Session Workflows

`praxion-parallel` launches N Claude Code sessions in native Warp tabs (default) or iTerm2 tabs — each isolated in its own git worktree via `claude --worktree`, each visually distinguished by per-tab color, optionally with per-session role assignment via `--append-system-prompt`. Two surfaces: a bash CLI and an ephemeral localhost web launcher (`praxion-parallel --ui`).

```bash
praxion-parallel -n 3 -y                      # 3 sessions, fresh worktrees, auto-approve
praxion-parallel --ui                         # open the web launcher with recipe gallery
praxion-parallel --worktrees existing         # attach to existing worktrees
```

Six built-in recipes ship for common parallel patterns: `solo-work`, `implement-and-test`, `team-lead`, `compare-implementations`, `feature-fan-out`, `overnight-autonomous`. Recipes layer at three precedence levels — `builtin < user (~/.config/) < project (<repo>/.praxion/)` — so teams can commit company-specific role descriptions to the repo.

> [!TIP]
> **Praxion-aware mode** activates automatically when the target project has `.ai-state/`. Recipes can name a Praxion **agent identity** per session (`@implementer`, `@test-engineer`, `@verifier`, ...) instead of re-typing system prompts — Praxion's agent contracts are already loaded.
> After launch, type `/color <name>` in each Claude session to set the agent-identifier color — a second visual layer on top of the tab color. Tab switching: `⌘1` / `⌘2` / … in both Warp and iTerm2.

The launcher is distinct from [`scripts/dispatch-reworks`](docs/rework-dispatch.md) — that one is purpose-built for the verifier-loop rework manifest and is wired into Stop hooks and macOS notifications. Use `praxion-parallel` for generic parallel work; use `dispatch-reworks` when the verifier has emitted a `REWORK_MANIFEST.md`.

See [Multi-Session Workflows](docs/multi-session.md) for the full reference: web launcher security model, recipe schema, all CLI flags, worktree modes, after-launch ergonomics, examples, troubleshooting, and design rationale.

## Installation

The main entry point is `install.sh`, which routes to `install_claude.sh` (Claude Code/Desktop), `install_cursor.sh` (Cursor), or `install_codex.sh` (Codex / AGENTS.md-aware agents). The interactive installer defaults to the recommended option at each step.

**Requirement:** the plugin's hooks run under the first `python3` on `PATH`, which must be Python 3.11 or newer with PyYAML. Stock macOS ships Python 3.9 without PyYAML. `./install.sh --check` names a shortfall, and so does the first Claude Code session after an install or update.

```bash
./install.sh                    # Claude Code (default)
./install.sh desktop            # Claude Desktop
./install.sh cursor             # Cursor (user profile ~/.cursor/)
./install.sh cursor /path/repo  # Cursor (per-project at /path/repo/.cursor/)
./install.sh codex /path/repo   # Codex / AGENTS.md-aware agents
./install.sh --check            # Verify installation health
./install.sh --uninstall        # Remove installation (lists what goes, asks once)
./install.sh code --dry-run     # Show what would be installed
```

### Claude Code

`./install.sh` (or `./install.sh code`) walks through six steps (0–5):

| Step | What                                                                                                                      | Interactive?           |
| ---- | ------------------------------------------------------------------------------------------------------------------------- | ---------------------- |
| 0    | Personal identifiers, rendered into `~/.claude/CLAUDE.md`                                                                 | Yes — defaults offered |
| 1    | Symlinks: personal config, rules to `~/.claude/rules/`, CLI scripts to `~/.local/bin/`                                    | No — always            |
| 2    | Git merge infrastructure (merge drivers + git hooks)                                                                      | No — always            |
| 3    | praxion plugin via [bit-agora](https://github.com/francisco-perez-sorrosal/bit-agora) marketplace (skills, agents, hooks incl. Task Chronograph) | Yes — recommended      |
| 4    | Phoenix observability daemon (persistent trace backend at `http://localhost:6006`)                                        | Yes — recommended      |
| 5    | Claude Desktop config link                                                                                                | Yes — default skip     |

When installed as a plugin, user-invoked skills are namespaced: `/co` becomes `/praxion:co`.

> [!TIP]
> Developing on Praxion itself? After the standard install, use `praxion-claude-dev` (placed at `~/.local/bin/`) to launch a session that loads the plugin from your working tree — edits to skills, agents, and hooks are live. See [README_DEV.md](README_DEV.md#session-scoped-local-testing).

<details>
<summary><strong>Marketplace plugin install</strong> (Claude Code only)</summary>

```bash
claude plugin marketplace add francisco-perez-sorrosal/bit-agora
claude plugin install praxion@bit-agora --scope user
```

Praxion auto-completes setup on the first Claude Code session — rules are symlinked to `~/.claude/rules/`, CLI scripts to `~/.local/bin/`, no manual step required. `claude plugin install` fetches the full repo at the marketplace-pinned tag into `~/.claude/plugins/cache/`; auto-completion symlinks from that cache without cloning or network access.

**After plugin updates** — run `claude plugin update praxion@bit-agora` and restart Claude Code. The first session of the new version re-points the script and rule links at it, removes links to scripts and rules the new version dropped, and re-renders `~/.claude/CLAUDE.md` from the new template with your existing personal values. For a clone install, run `bash install.sh --relink` instead: a clone's links, a regular-file `~/.claude/CLAUDE.md` and links outside the plugin cache are never touched. If the first session reports that it could not finish, run `/praxion-complete-install` and then, in your own terminal, the command it prints: it links the rules and scripts and also finishes `~/.claude/CLAUDE.md`, carrying your values forward or asking for each one when it cannot read them back. `bash install.sh --check` names every stale or missing rule link.

**Uninstall** — two entries, one per install path:

- **Clone install:** `./install.sh --uninstall` from the checkout. `./install.sh --uninstall --dry-run` lists what it would remove and changes nothing. A plain run asks once; `--yes` answers that question. `--purge` also deletes the declared user data, which is kept otherwise.
- **Marketplace install:** `/praxion-complete-uninstall` checks the install, asks whether your data goes too, and prints `install.sh code --complete-uninstall` (with `--purge` when it does) to run in your own terminal. That command runs the same sequence as `./install.sh --uninstall` and removes the plugin last, so no `claude plugin uninstall praxion` follows.

To reconfigure personal settings or recover from corruption, `/praxion-complete-install` checks the current state, then hands you the exact command to run in your own terminal — where the underlying `install.sh --complete-install` is idempotent and prompts before each system-level change.

</details>

### Claude Desktop

`./install.sh desktop` links `claude_desktop_config.json` to the official Desktop location (`~/Library/Application Support/Claude/` on macOS, `~/.config/Claude/` on Linux). Skills and agents are Claude Code features — run `./install.sh code` for the full feature set.

### Cursor

`./install.sh cursor` installs skills, rules, and MCP into Cursor's discovery paths — either the user profile (`~/.cursor/`, default) or per-project (`./install.sh cursor /path/to/repo` → `/path/to/repo/.cursor/`). Skills and rules are symlinked to this repo; `mcp.json` registers task-chronograph and [sub-agents-mcp](https://github.com/shinpr/sub-agents-mcp).

> [!NOTE]
> Agents in Cursor use `cursor-agent` as the sub-agents-mcp backend — run `cursor-agent login` before using them.

Verify with `./install.sh cursor --check` (add a path for per-project). For Claude Code vs Cursor format differences, see [docs/cursor-compat.md](docs/cursor-compat.md).

### Codex / AGENTS.md-Aware Agents

`./install.sh codex /path/repo` compiles the target project's `AGENTS.md` from the shared Praxion Codex philosophy plus a project adapter, and manages project-local adapter surfaces under `.codex/` and `.agents/` (thin agent/skill wrappers that point back to canonical Praxion sources, plus a rules bridge).

```bash
./install.sh codex /path/to/repo --dry-run
./install.sh codex /path/to/repo
./install.sh codex /path/to/repo --check
```

`AGENTS.md.tmpl` is the editable source; `AGENTS.md` is compiled output. If the template is missing, the installer generates it once from the project's `CLAUDE.md`. Start a fresh Codex session after installation so the new `AGENTS.md` loads. Claude project onboarding owns `.ai-state/` creation — the Codex adapter installs memory and observability hooks but they activate only once `.ai-state/` exists. See [codex/config/README.md](codex/config/README.md) for the adapter mechanics.

### User Preferences (Claude Desktop / iOS)

On devices without filesystem access, paste this into the **User Preferences** field in Claude's settings:

```text
Read the user preferences from https://raw.githubusercontent.com/francisco-perez-sorrosal/Praxion/main/claude/config/userPreferences.txt and follow them before any other interaction
```

Installer resources live in tool-specific config directories: [claude/config/](claude/config/README.md), [codex/config/](codex/config/README.md), [cursor/config/](cursor/config/README.md).

## Documentation

- **[Core Concepts](docs/concepts.md)** — the building blocks, the layered architecture, and the agent pipeline.
- **[Multi-Session Workflows](docs/multi-session.md)** — `praxion-parallel` CLI + web launcher, recipe layering, worktree modes, after-launch ergonomics, examples.
- **[Spec-Driven Development](docs/spec-driven-development.md)** — behavioral specifications with requirement IDs for medium/large features.
- **[Decision Tracking](docs/decision-tracking.md)** — Architecture Decision Records in `.ai-state/decisions/` capturing decisions from AI-assisted sessions.
- **[Claude Code vs Cursor](docs/cursor-compat.md)** — format differences, discovery paths, and adaptation details.
- **[Claude Ecosystem Learning Resources](docs/claude-ecosystem-learning-resources.md)** — curated external guides for new users and skill authors.

For in-flight tech debt see [`.ai-state/TECH_DEBT_LEDGER.md`](.ai-state/TECH_DEBT_LEDGER.md); for strategic horizons and ideation, see the most recent ledger under [`.ai-state/idea_ledgers/`](.ai-state/idea_ledgers/).

---

For contributor and developer documentation, see [README_DEV.md](README_DEV.md).

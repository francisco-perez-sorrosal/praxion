---
diataxis: reference
audience: developer
---

# Praxion docs

Long-form documentation for humans navigating the project.

For agent-facing baseline (build/test/lint, conventions, agent reading order), see [`../CLAUDE.md`](../CLAUDE.md). For first-contact narrative and install, see [`../README.md`](../README.md).

The docs below are organized by [Diátaxis](https://diataxis.fr) quadrant — pick the section that matches what you're trying to do, not just the topic.

## Tutorials — learning by doing

Step-by-step walkthroughs to build skill. Read these front-to-back; expect to type along.

- [Getting started](getting-started.md) — first-time setup; build a small URL shortener through the full pipeline
- [ML training onramp](ml-training-onramp.md) — Praxion conventions for ML/AI training projects (`program.md`, GPU budget, experiment tracking)

## How-to guides — achieving a specific goal

Focused recipes assuming familiarity. Skim for the step you need.

- [Project onboarding](onboarding.md) — bring a project into the Praxion ecosystem with `praxion-project` (`init` for an empty directory, `apply` for an existing repo, `--mode hackathon` for a proof of concept; `/onboard-project` asks the questions)
- [Cursor compatibility](cursor-compat.md) — set up Praxion for Cursor in addition to Claude Code
- [Observability](observability.md) — wire up Phoenix telemetry for a managed project
- [Harvesting Learnings with Skill-Genesis](skill-genesis.md) — run `/skill-genesis` to autonomously harvest patterns, disposition proposals via `/skill-genesis-review`
- [Switch a role to its kernel](lean-spawn-how-to.md) — regenerate the role kernels, put a role on trial, flip it with its evidence, read a `kernel_injected` row, run the liveness check

## Reference — information lookup

Authoritative tables and schemas. Look up, don't read sequentially.

- [Architecture](architecture.md) — code-verified Praxion architecture (paths, components, dependencies)
- [Context economy](context-economy.md) — measured baseline, the orchestrator-context-at-spawn target, the
  phase-boundary handoff as its means, and the operator's own compaction controls
- [Architecture diagrams](architecture-diagrams.md) — LikeC4 view catalog and regen workflow
- [Spec-driven development](spec-driven-development.md) — REQ ID conventions, traceability protocol, sentinel checks
- [Rules Taxonomy](rules-taxonomy.md) — rule categories (core, hook-deliver, path-scoped), per-project disable list reaching both delivery channels, token accounting
- [Metrics schema](metrics/README.md) — `/project-metrics` JSON output schema and field reference
- [Known Claude Code limitations](claude-code-limitations.md) — tracked Claude Code bugs/constraints, workarounds, and their upstream issues + `td-NNN` rows
- [Multi-session](multi-session.md) — running parallel Claude Code sessions on worktrees with the `praxion-parallel` launcher
- [Rework dispatch](rework-dispatch.md) — verifier rework worktrees, `REWORK_MANIFEST.md`, and `/resume-rework`
- [Obsidian integration](obsidian-integration.md) — vault policy, `obsidian` CLI allowlist, and link-safety pins

## Concepts — mental models (the why)

Discursive explanations of design decisions and ideas. Read for understanding, not action.

- [Concepts overview](concepts.md) — pipeline, learning loop, ecosystem-as-philosophy mapping
- [Lean spawn: role kernels and the adoption ledger](lean-spawn-kernels.md) — what a kernel is, how it is generated from the audience manifest, how a role is switched, what the spawn hook delivers, and why the fallback stays
- [Decision tracking](decision-tracking.md) — ADR conventions, lifecycle, supersession, finalize protocol
- [Architecture-as-Code (AaC) and Documentation-as-Code (DaC)](aac-dac.md) — the toolchain and rationale for the LikeC4 + Diátaxis approach
- [Claude ecosystem learning resources](claude-ecosystem-learning-resources.md) — curated external links for Claude API/SDK/Code
- [Context-engineering comparison study (2026-05-12)](context-prj-comparison-2026-05-12/README.md) — four "Karpathy-inspired CLAUDE.md" projects vs. Praxion; the adoptable-ideas roadmap (P1–P6 completed 2026-05-12) is preserved as study material at [`07-praxion-roadmap.md`](context-prj-comparison-2026-05-12/07-praxion-roadmap.md)
- [Agent Readiness](agent-readiness.md) — how the Factory-comparable 8-pillar × 5-level score plus the native Pillar 9 sub-score is computed by `/project-metrics` and read on the dashboard
- [Praxion as a personal software factory (2026-09-02)](independent-analysis/personal-software-factory-analysis.md) — landscape comparison, SDLC/software-factory coverage map, integration seams, and the decision-grade sidecar-placement design for using Praxion privately on team repositories
- [Praxion process economy (2026-09-07)](independent-analysis/process-economy-roadmap.md) — the cost side of the factory comparison: context, ceremony, artifacts and machinery measured against the 2026 agentic-pipeline practice canon and the evidence, with a simplification-first roadmap (instruments → mechanical cuts → structural economies → compete items) and the decisions left to the user
- [Skill selection and code mode (2026-09-23)](independent-analysis/skill-selection-code-mode-research.md) — Cloudflare Code Mode, Anthropic tool search and programmatic tool calling, and the retrieval/context-rot literature mapped onto Praxion's measured selection surface (listing + preload), with a ranked opportunity list from instruments to a catalog MCP server and a code-mode CLI
- [Jev and typed decisions (2026-09-23)](independent-analysis/jev-typed-decisions-research.md) — TypeSafe's Jev System-One model: API, independent evidence, a `fast-jev-compaction` teardown, Praxion's typed-decision sites, and ranked integrations from offline replays to confidence-gated routing
- [Startup context diet (2026-10-11)](independent-analysis/startup-context-diet-research.md) — where the ~86K-token session start goes (measured by ablation), what the research and the harness allow, and the "scope, then push" design for shrinking resident context in Praxion and managed projects without losing guidance
- [Subagent alignment map (2026-10-11)](independent-analysis/subagent-alignment-map.md) — draft, per agent: the part of the Praxion process each subagent must receive, its sources, today's gaps, and the generated role-kernel design that would deliver it
- [Multidisciplinary identities — evidence dossier](multidisciplinary-identities-evidence.md) — the research base for adding disciplinary consulting identities (statistician, performance, reliability, formalist) to the pipeline: societies-of-thought evidence, the persona paradox, multi-agent failure data, measured token constraints, and the dialogue protocol

## Diagrams

Diagram source files (Mermaid, LikeC4, D2) and rendered SVGs live under per-diagram subdirectories. See [`diagrams/README.md`](diagrams/README.md) for the convention and view catalog. Source-of-truth files are under `<doc-dir>/diagrams/<name>/src/`; rendered output sits in `<doc-dir>/diagrams/<name>/rendered/` and is what markdown embeds. The convention is codified in [`../rules/writing/diagram-conventions.md`](../rules/writing/diagram-conventions.md).

## Adding a new doc

1. Choose the Diátaxis quadrant (compass: action vs cognition × acquisition vs application — see <https://diataxis.fr/compass/>).
2. Add `diataxis:` and `audience:` YAML frontmatter at the top of the file.
3. Link it from this index under the matching quadrant.
4. If you add diagrams, follow [`diagrams/README.md`](diagrams/README.md) — source files in `diagrams/<name>/src/`, rendered in `diagrams/<name>/rendered/`.

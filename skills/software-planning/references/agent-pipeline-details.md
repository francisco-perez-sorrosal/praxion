# Agent Pipeline Details

Detailed tables and specifications for the SWE agent coordination pipeline. This reference supplements the always-loaded [coordination protocol rule](../../../rules/swe/swe-agent-coordination-protocol.md) with information agents load on demand. Back to [SKILL.md](../SKILL.md).

## Boundary Discipline

| Agent | Does | Does NOT |
|-------|------|----------|
| Promethean | Ideates through dialog, writes proposals | Research, design |
| Researcher | Presents options with trade-offs | Recommend |
| Architect | Designs structure, makes decisions | Plan steps |
| Planner | Decomposes and supervises | Redesign |
| Context Engineer | Manages information architecture, implements context artifacts, shadows research/architecture stages with `CONTEXT_REVIEW.md` | Implement features |
| Implementer | Implements steps, makes tests pass, fixes broken pre-existing tests | Plan, skip, reorder steps |
| Test-Engineer | Designs behavioral tests from acceptance criteria, writes test suites before the paired implementer (RED first) | Write production code, modify plans |
| Verifier | Identifies issues, recommends actions | Fix issues |
| Doc-engineer | Proactively maintains project documentation at pipeline checkpoints and in parallel execution during implementation | Manage context artifacts |
| Sentinel | Diagnoses and reports across ecosystem | Fix artifacts |
| Skill-Genesis | Triages learnings into artifact proposals, delegates creation | Ideate features, audit ecosystem, create artifacts |
| CI/CD Engineer | Designs and writes CI/CD pipelines, optimizes and debugs workflows | Modify application code, manage infrastructure |

When an agent encounters work outside its boundary, it flags the need and recommends invoking the appropriate agent.

## Agent Selection Criteria

| Situation | Use |
|-----------|-----|
| Multi-source research, architecture 3+ components, large feature decomposition | Agent |
| Ecosystem audit or 3+ context artifacts | `context-engineer` or `sentinel` |
| Complex test design, test suite refactoring, testing infrastructure setup | `test-engineer` |
| Designing the outer-loop acceptance tests from the spec, before any design exists (Standard/Full) | `test-engineer` in `Mode: acceptance-design` — stage detail: [`coordination-details.md § Acceptance-Design Stage`](coordination-details.md#acceptance-design-stage) |
| Post-implementation quality review | `verifier` |
| Documentation scope assessment, post-implementation doc updates, cross-reference fixes | `doc-engineer` |
| Feature-level ideation from project state | `promethean` |
| On-demand learning harvest (`/skill-genesis`) or disposition pending proposals (`/skill-genesis-review`); user-invoked only, never pipeline-spawned | `skill-genesis` (autonomous report writer) + `/skill-genesis-review` skill |

## Parallel Execution

Launch independent agents concurrently whenever possible.

| Parallelize | Do Not Parallelize |
|-------------|--------------------|
| Multiple independent research questions | One agent's output feeds the next (pipeline dependency) |
| Separate codebase areas needing analysis | Two agents analyzing and modifying the same files |
| Context audit alongside development planning | |
| Doc-engineer alongside implementer or verifier | |
| Implementer + test-engineer on paired steps (disjoint: production vs test files) | Implementer + test-engineer modifying the same files |
| Implementer + test-engineer + doc-engineer on triple steps (disjoint: production / test / doc files) | Doc-engineer modifying files that overlap with production or test code |
| N same-type agents on disjoint work units (see Intra-Stage Parallelism) | Same-type agents whose file sets overlap |
| Context-engineer alongside researcher or systems-architect | |

**One committer at a time.** Commit only when nothing else is writing the tree: no subagent running and no detached test suite. Pre-commit stashes the unstaged changes, runs its hooks and re-applies the patch; a concurrent writer (the observation hook re-dirties the tree at every tool boundary) makes the re-apply fail and the rollback reverts every uncommitted edit, the agents' included. Serialize committing agents, run read-only agents (light reviews) in parallel, stage by pathspec, and run `git status` after a failed attempt (the index still holds the first attempt's files). If the tree was wiped, the diff survives at the `~/.cache/pre-commit/patch<epoch>-<pid>` path the hook prints: `git apply --check` it, excluding files an agent has since re-edited.

## Intra-Stage Parallelism

Multiple instances of the same agent type can run concurrently on disjoint work units within a single pipeline stage. Distinct from cross-agent parallelism above. Limit to 2-3 concurrent agents.

**Direct-supervised** (any Bg Safe agent):

1. Main agent identifies N independent work units with disjoint file sets
2. Spawns N instances in the pipeline worktree (no `isolation: "worktree"` — all agents share the same worktree), each scoped to its target via the task prompt. Parallel document safety is handled by fragment files
3. Each instance reports independently
4. Main agent reviews all outputs for coherence

**Planner-supervised** (implementer/test-engineer under implementation-planner):

1. Planner prepares `WIP.md` in parallel mode with per-step assignees and file lists
2. Main agent spawns N implementer or test-engineer agents in the pipeline worktree, each assigned one step. Each writes to fragment files (`WIP_<agent-type>.md`, etc.) to avoid document collisions
3. Each agent updates only its own step status in `WIP.md`
4. After all report back, planner runs coherence review (re-reads modified files, verifies integration, merges learnings)

**Conflict avoidance:** Before spawning parallel instances, verify file disjointness across all work units. If an agent needs a file outside its declared set, it stops and reports `[CONFLICT]`.

## Pipeline Worktree Lifecycle

Standard and Full tier pipelines operate inside a dedicated worktree created by the main agent at pipeline start. This provides **single-level isolation**:

1. **Pipeline-level** — `EnterWorktree` switches the main agent's session into a worktree, isolating the entire pipeline (`.ai-work/`, `.ai-state/`, code) from other concurrent Claude Code sessions on the same repo
2. All subagents work directly in this pipeline worktree — **no additional `isolation: "worktree"` on the Agent tool**. Parallel document safety is handled by fragment files (`WIP_<agent-type>.md`, etc.) and file disjointness enforcement by the planner

### Entry

Immediately after tier selection and task slug generation:

1. Main agent calls `EnterWorktree` with `name: "<task-slug>"`
2. The session's working directory switches to `.claude/worktrees/<task-slug>/`
3. A new branch is created, but not necessarily from local HEAD: `EnterWorktree` follows the `worktree.baseRef` setting, whose default branches from the origin default branch, so unpushed local commits are missing. Run `git log --oneline -1` and fast-forward (`git merge <default-branch> --ff-only`) before spawning any agent. When `EnterWorktree` refuses to create from a session whose cwd is pinned, create the worktree with `git worktree add -b <branch> .claude/worktrees/<task-slug> <default-branch>` and give every spawned agent the absolute worktree path in its prompt (both behaviours observed in 2026, not re-probed since)
4. All subsequent agent spawns, file reads/writes, and `.ai-work/<task-slug>/` operations happen inside this worktree
5. Run `shared_state.py reference <task-slug>` (`python3 scripts/shared_state.py` in the Praxion checkout): it records the state every checkout and session on the machine shares (the git directory's hooks and configuration, the Praxion home, three Claude files), which the step-loop driver, the commit gate and the exit compare against. At **Standard and Full**, the intake asks one more question, whether Praxion may put its own unattended writes to that state back once, without asking: ask it in the same `AskUserQuestion` call as the intake questions, and make the call whether or not there are others (alone when there are none). Record a yes with `shared_state.py authorise <task-slug>`, which takes the reference first when none exists; the answer covers this pipeline only. State the added wait as an assumption. Without a yes, a disturbance stops the pipeline and asks.

In a managed project Praxion installs no test environment. A test's child process must be given the test's scratch environment, and the shared-state check is what catches a test that reaches the real machine.

All agents — research-only, sequential, and parallel — run inside the pipeline worktree. No agent uses `isolation: "worktree"` on the Agent tool.

### During Execution

- **Sequential agents** (single implementer, single test-engineer, researcher, architect, planner): run directly in the pipeline worktree
- **Parallel agents** (implementer + test-engineer + doc-engineer in a batch): run in the same pipeline worktree. Document safety is handled by fragment files (`WIP_<agent-type>.md`, `LEARNINGS_<agent-type>.md`). File collision safety is handled by the planner's file disjointness checks
- **Spawned agents may resolve a different cwd** than the worktree, so a "file missing" claim can come from reading the main checkout (observed 2026-05-07: an implementer saw no ADR drafts that were on disk). Brief each agent to run `pwd` and `git status --short` first and to use absolute paths, and verify any "missing file" claim with an independent `ls` or `git status` before accepting it
- **`.ai-state/` writes** (ADRs, calibration log, spec archival): happen in the pipeline worktree, committed there. Git merge handles them when the pipeline branch is merged back

### Exit

When the pipeline completes (verifier done, or all steps marked complete):

1. **Verify all `.ai-state/` artifacts are committed** — run `git status` in the worktree and confirm no untracked or modified files under `.ai-state/` (ADRs, specs, calibration log, sentinel reports). Commit any stragglers before exiting
2. **End-of-feature archival** — if the planner performed spec archival or learnings merge, confirm those files are committed
2.5. **Follow-up pass** — for each `open` item in `.ai-work/<task-slug>/FOLLOW_UPS.md`, the orchestrator closes it in one of three ways, and no verifier spawn follows:
   - write a failing test, fix the item in its own conventional-typed commit (`fix:`, `refactor:` and so on), run `python3 scripts/resolve_test_scope.py | sh -e`, and mark the line `fixed <sha>`;
   - when the item turns out not to be small, file a ledger row whose `notes` give the reason and mark the line `ledgered td-NNN`;
   - mark the line `dropped <reason>`.

   The orchestrator alone writes these three transitions. A follow-up that would change the feature's behaviour was never small. A fix that touches a footprint path gets a new `final` reading of the affected rows. The closing digest names each item and its outcome.
3. Commit all remaining changes in the pipeline worktree branch
3.5. **Collect the suite at depth 1** — run `check_shallow_collection.py --ref <branch>` once per test pocket (`--cwd <pocket>` and the pocket's own collection command after `--`). CI usually clones at depth 1, so a test that reads git history while it is collected passes every local run and fails the whole suite there. A failure is a merge blocker: freeze what the test reads as a committed fixture, as the acceptance-design procedure requires, and re-run. `/merge-worktree` repeats the check at merge time
3.6. **Compare the shared state** — run `shared_state.py check <task-slug> --at exit`. It never restores. A difference that no open disturbance covers stops the exit as one the per-step checks missed: report it, and accept it or repair it by hand. A clean exit closes the reference. The calibration row takes the counts line and every `restored` line the read-only `shared_state.py status <task-slug>` prints, read when the row is written
4. Call `ExitWorktree` with `action: "keep"` — preserves the worktree and branch on disk
5. Report to the user:
   - Branch name (e.g., `pipeline/<task-slug>`)
   - Summary of `.ai-state/` artifacts created (ADR count, spec archived, calibration entry)
   - Any merge notes (e.g., "created ADR 005 — check for sequence number collision if other pipelines also created ADRs")
6. User reviews and merges at their discretion (via `/merge-worktree`, `git merge`, or PR), then runs the [Post-Merge Verification Checklist](#post-merge-verification-checklist)

If the pipeline is abandoned:

1. Call `ExitWorktree` with `action: "remove"` (confirm with user if uncommitted changes exist)
2. Note: `.ai-state/` changes on the abandoned branch are lost unless the user explicitly cherry-picks them

### Multi-Instance Guidance

When running multiple Claude Code sessions concurrently on the same repository:

- Each session that starts a Standard/Full pipeline enters its own worktree via `EnterWorktree`
- Worktree names are unique (derived from task slugs), so sessions never collide
- `.ai-work/` is gitignored — each worktree has its own independent copy, no cross-session bleed. The session scratchpad is not: two pipelines in one session share it, so name scratch files with the task slug (a shared `baseline_root.log` once gave one pipeline's baseline the other branch's tests) and check that every test a baseline lists exists on the branch before gating on it
- `.ai-state/` is committed per-branch — git merge reconciles at merge time (see [.ai-state/ Reconciliation](#ai-state-reconciliation-for-worktree-merges) below)
- The `praxion-parallel` script (`scripts/praxion-parallel`) can launch N parallel Claude Code sessions in Warp or iTerm2 — one tab per worktree — with per-tab color for visual separation. Use `--worktrees existing` to attach to the current worktree set without creating new ones.

### When Not to Isolate

- **Direct and Lightweight tiers**: low collision risk, few files, short duration — work directly in the current checkout
- **Spike tier**: read-only exploration, no file modifications — no isolation needed
- **Sentinel runs**: read-only audits — run from any checkout without isolation

### Do NOT Use `isolation: "worktree"` on the Agent Tool

Never pass `isolation: "worktree"` when spawning subagents. It creates additional git worktrees with opaque names (`agent-<hex-id>`) that nest inside the pipeline worktree, confusing the user and fragmenting work across multiple directories. Known Claude Code issues: nested worktree creation ([#27881](https://github.com/anthropics/claude-code/issues/27881)), silent ignore for team agents ([#33045](https://github.com/anthropics/claude-code/issues/33045)).

Instead, all agents share the pipeline worktree created by `EnterWorktree`. Parallel document safety uses fragment files. Parallel file safety uses planner-enforced disjointness. The one sanctioned alternative is [lanes](#lanes-one-scratch-worktree-per-parallel-step), worktrees the orchestrator makes itself.

### Lanes: One Scratch Worktree per Parallel Step

An option for a parallel group whose steps have disjoint `Files:` but would disturb each other in one tree (each runs gates, formatters or measurements there). The default stays the shared pipeline worktree; choose lanes when that interference is expected, and say so at the planning checkpoint.

1. **Make the lanes with git, never with `isolation: "worktree"`.** One scratch worktree per step, its branch cut from the pipeline branch: `git worktree add <dir> -b <lane> <pipeline-branch>`, or `git -C <idle scratch worktree> switch -C <lane> <pipeline-branch>`.
2. **Write one brief file in the pipeline directory** that every lane implementer reads: its step, its worktree, that it commits there, and that it runs only its step's `Check:`. A lane that runs the wider gates or a measurement loads the machine and can turn another run's gate red (seen 2026-11-12).
3. **Review each lane's commits and cherry-pick them onto the pipeline branch in plan order,** then re-run each step's `Check:` on the branch.
4. **Run one integration run (the derived scope) on the branch per wave, before the forced reviews.** Cross-step regressions show there, not in the lanes.

Lanes run outside the step-loop driver, so its gate, its commits and its iteration count do not apply: the orchestrator does that bookkeeping itself (the `WIP.md` ticks, the `TEST_RESULTS.md` blocks, the commits by name). `spawn_count.py` charges each lane implementer as a spawn where the driver would have counted an iteration, so the tally reads high: one Full pipeline read 35 of 32 with lanes and 16 as the driver counts (seen 2026-11-13). Record both figures in the calibration row. A plan's "must not run together" notes concern a shared tree and do not bind lanes.

## Multi-Perspective Analysis

For high-risk decisions, use parallel agents with distinct lenses: **correctness** (requirements satisfied?), **security** (vulnerabilities introduced?), **performance** (bottlenecks?), **maintainability** (evolvable?). Reserve for decisions with significant blast radius; most tasks need only the standard pipeline.

**Lens independence is mandatory.** Parallel lens agents MUST NOT reference sibling lens outputs during the collection pass — reconciliation happens only at the aggregator layer. Sharing intermediate findings during collection collapses output diversity (correlation-collapse: up to 17.2× reduction in effective variance). The fragment-file pattern is the mechanical enforcement surface: each lens agent writes to `<artifact>_<lens>.md`; the aggregator reads all fragments and writes the consolidated artifact. See [`../../multi-perspective-analysis/references/lens-independence.md`](../../multi-perspective-analysis/references/lens-independence.md) for the full isolate/reconcile/gate rationale.

For high-stakes activations requiring heterogeneous model assignment (Haiku-proposer / Opus-aggregator recipe) or cross-model adversarial challenge (Tier-B), load the [`multi-perspective-analysis` skill](../../multi-perspective-analysis/SKILL.md) for activation criteria and cost guidance.

## Context-Engineer Pipeline Engagement

| Stage | Role | Trigger |
|-------|------|---------|
| Research | Domain expertise on context artifacts; evaluates findings through artifact placement lens. **Shadowing:** runs in parallel with researcher, writes `## Research Stage Review` in `CONTEXT_REVIEW.md` | Research involves context engineering topics; task creates/modifies/restructures context artifacts |
| Architecture | Artifact type selection, token budget, progressive disclosure constraints. **Shadowing:** runs in parallel with architect, reads research-stage review, appends `## Architecture Stage Review` to `CONTEXT_REVIEW.md` | Architecture affects context artifacts or introduces new conventions |
| Planning | Reviews step ordering for artifact dependencies, validates crafting spec compliance. Reads full `CONTEXT_REVIEW.md` | Plan creates, modifies, or restructures context artifacts |
| Execution | Executes artifact steps using crafting skills; planner supervises | Large-scope context work (3+ artifacts, restructuring) |
| Verification | N/A (verifier checks code, not context artifacts) | Verifier finds planned context updates were skipped --> routes to context-engineer |

**Scale:** Single artifact --> context-engineer directly. 3+ artifacts or restructuring --> full pipeline under planner supervision.

**Shadowing activation:** Conditional — only when the task involves context artifacts. Pure application code does not trigger shadowing. `CONTEXT_REVIEW.md` is cumulative (stage-delimited sections) and single-writer (context-engineer only).

## Doc-Engineer Pipeline Engagement

| Stage | Role | Trigger |
|-------|------|---------|
| Planning | Assess existing documentation in the affected area; flag docs that will need updates | Plan touches area with README, catalog, or architecture docs |
| Execution | **Parallel mode:** runs concurrently with implementer + test-engineer on planner-assigned doc steps, updating documentation files (disjoint file sets). Writes to fragment files (`WIP_doc-engineer.md`, etc.) | Planner assigns a doc step to the parallel group (files added/removed/renamed, new APIs, module structure changes) |
| Implementation (checkpoints) | Update affected READMEs, catalogs, changelogs after code changes | Implementation adds, removes, or renames files; new public APIs or interfaces (when no parallel doc step was assigned) |
| Refactoring | Sync documentation with structural changes | Refactoring moves, renames, or reorganizes modules or directories |
| Verification | N/A (verifier checks code) | Verifier finds documentation updates were planned but not executed --> routes to doc-engineer |

**Timing:** In parallel execution mode, runs as part of the implementation batch (up to 3 concurrent agents per group). At pipeline checkpoints, runs in background parallel with other agents when its work is independent. Post-implementation documentation updates can run alongside the verifier.

## Interaction Reporting

When the Task Chronograph MCP server is registered, call `report_interaction(source, target, summary, interaction_type)` at these moments:

| Moment | source | target | interaction_type |
|--------|--------|--------|-----------------|
| Receiving user query | `"user"` | `"main_agent"` | `"query"` |
| Delegating to agent | `"main_agent"` | `"{agent_type}"` | `"delegation"` |
| Receiving agent result | `"{agent_type}"` | `"main_agent"` | `"result"` |
| Making pipeline decision | `"main_agent"` | `"main_agent"` | `"decision"` |
| Responding to user | `"main_agent"` | `"user"` | `"response"` |

## Agent Return Contract

A subagent's full output lives in its `.ai-work/<task-slug>/` artifact. Its **return message to the orchestrator is a pointer, not a payload** — a terse executive summary plus the artifact path, never a reproduction of the artifact body.

**Why it matters.** The orchestrator's context window is the scarcest shared resource in a fan-out pipeline: one orchestrator accumulates *every* subagent's return, permanently, for the life of the session. A pipeline that spawns 9–29 agents (the observed mean–max) and echoes full reports back fills the window in a few steps. Returning a pointer keeps the orchestrator lean and defers detail to on-demand reads — progressive disclosure applied to inter-agent communication.

**Return-message template (target ≤ ~15 lines):**

1. **Outcome** — one line (verdict / goal met / what was produced)
2. **Key points** — top 3–5 findings or decisions, one line each
3. **Follow-ups** — anything the orchestrator must act on or decide
4. **Artifact** — the `.ai-work/<task-slug>/<NAME>.md` path for full detail

**Do not** paste tables, code blocks, full file contents, or long enumerations into the return message — write them to the artifact and cite the path. If the orchestrator needs a detail, it reads the artifact.

**Orchestrator reciprocal.** When delegating, ask for the artifact + a summary — never instruct an agent to "return X in full" or "paste the complete report." Read an artifact only when a decision depends on its detail. This is the `Return contract` row in the coordination protocol's pipeline rules, and the reciprocal of the delegation-deliverables rule in the philosophy.

**Reach.** Praxion-native (`praxion:*`) agents carry a conformant `## Output` block in their definition (concise summary + pointer to the artifact), and every definition carries the same **Return contract** paragraph, byte-identical and enforced present by `scripts/check_agent_shared_blocks.py`: the ~15-line cap (or the agent's tighter one), one terminal marker, and the duty to stop or await background jobs and bound every watcher before the final message (that block is the obligation's home; this page restates nothing). Host-native agents (`Explore`, `Plan`, `general-purpose`) receive the contract via the `inject_subagent_context.py` spawn preamble, since they have no definition block and do not load the always-on rules.

### Completion handshake (truncation detection)

The contract above tells the orchestrator *how* to read a return; this clause tells it *when to distrust one*. A subagent can be hard-truncated at its context ceiling **mid-work** — code half-written, or written but its `WIP.md` checkbox never flipped — after which the harness returns only the partial text the agent last produced. Because every status signal (`WIP.md`, the terminal marker) is authored by the agent itself, "agent died" and "status not written" are perfectly correlated: a return arriving is **not** proof the step finished.

**The gate.** Before advancing the pipeline past any subagent, the orchestrator confirms a *completion handshake*. Both checks apply to every Praxion-native agent: each definition's Return contract requires a terminal marker, from step executors (`implementer`, `test-engineer`, `implementation-planner`) and report producers (`researcher`, `verifier`, `sentinel`, …) alike. Host-native agents (`Explore`, `Plan`, `general-purpose`) state no marker and are governed by check 2 alone.

1. **Terminal marker present** — the return carries one of the agent's recognized terminal markers (`[COMPLETE]` / `[BLOCKED]` / `[CONFLICT]` / `[PARTIAL]`). A return that ends mid-sentence with no marker is the signature of a hard cut.
2. **Durable artifact agrees** — for a claimed `[COMPLETE]`, the step's `WIP.md` checkbox is flipped (`- [x]` / `[COMPLETE]`). For a report-producing agent (verifier, researcher, systems-architect, implementation-planner, sentinel) the durable artifact is its report, written within its first few calls with `[PARTIAL]` on the title and unmarked last: a title still carrying the marker contradicts a finished return, an absent report means the agent never started, and the report's `[pending]` sections name the remainder to resume. A marker that contradicts the artifact is as suspect as a missing one.

If **either** check fails, treat the return as a **suspected truncation** — do **not** advance, and do **not** blindly re-spawn the step from scratch (that redoes completed work and can clobber it).

**What to do on a suspected truncation.** Recovery correctness must rest only on signals the dying agent did not author — the codebase + `git diff` + the test suite (ground truth), never the checkboxes:

- Re-derive how far the step actually got from ground truth: were the files in the step's `Files` set written? Do the step's tests pass? Is the diff coherent and self-consistent?
- If the work is verifiably complete, **complete the bookkeeping the agent never reached** — flip the `WIP.md` checkbox — and advance. This is "mark the broken step complete," but *earned by verification*, not assumed.
- If the work is partial, re-spawn the step's agent scoped to the **unfinished remainder only**, citing what ground truth shows already done so it does not repeat it.
- If ground truth is ambiguous, surface the suspected truncation to the user rather than guessing.
- After a turn-cap stop, if the work is on disk and the scoped tests pass, commit it yourself by explicit pathspec (and only while no other agent has uncommitted edits in the tree), flip the box and note "committed by the orchestrator". For a small remainder, resume the same agent (`SendMessage`) while its context is below about 250k tokens; above that, spawn fresh with a one-line ground-truth state. A resume can get far fewer turns than a fresh spawn (one resume of a capped agent got twelve tool calls before it stopped again; whether the cap counts the turns already spent was not verified), so a remainder of more than a few calls goes to a fresh agent over that smaller scope.
- Stopping a capped agent's leftover background runs wakes the agent, and the wake is a heavy, charged resume that may keep editing. Expect it, start no run of your own until its closing return arrives, then re-derive from the tree.

The Tier-2 localization hint is the harness write-ahead log `.ai-state/observations.jsonl` — `agent_start` / `tool_use` (with `file_paths`, `outcome`) / `agent_stop` rows that the `capture_session.py` + `capture_observations.py` hooks append durably and independently of the agent's cooperation (so they survive a hard cut mid-work). It tells you *which agent stopped* and *where it last wrote* — an accelerator, never the arbiter. Two facts bound that hint (observed 2026-06-22, not re-probed): `SubagentStop` fires on every stop, so a closed `agent_stop` row is a detection signal ("done running"), never proof of completion; and `PreCompact` fires only on main-session compaction, never when a subagent reaches its ceiling, so a `PIPELINE_STATE.md` snapshot is no recovery input. The chronograph's `get_pipeline_status` is a weaker hint of the same kind. The handshake never depends on any of them: a dropped WAL line costs localization precision, never a verdict.

**Mechanism.** The handshake is operationalized by `scripts/reconcile_pipeline_state.py <slug>` — a side-effect-free reader that classifies every `WIP.md` step against Tier-1 (git + tests) with the WAL as the localization hint, emitting per-step verdicts: `verified-complete` / `mismatch` (a false `[COMPLETE]` claim) / `partial@<point>` / `in-flight` / `unknown` / `pending` / `blocked` (a step tagged `mutation: on` with no usable reading; reported, never auto-marked or auto-resumed) / `attempts-exhausted` (a step that used its fresh attempts without verified completion; surfaced to a human with its replan request, never resumed or marked automatically). Each verdict also names what decided it in `decided_by` (`check`, `fallback` or `none`). Ground truth — not the checkbox — drives `verified-complete`, so a step whose files are all changed but still shows `- [ ]` is caught as a needs-mark completion (the died-before-checkbox case). When correlation is ambiguous (no declared `Files:`, dropped WAL lines, conflicting workstream claims), it degrades to `unknown` and surfaces to the user — it never guesses a `verified-complete`. The `/resume-pipeline <slug>` skill drives the reader and acts on the verdicts (auto-mark verified-complete, auto-resume partial scoped to the unfinished remainder, surface unknown, blocked and attempts-exhausted), recording every automatic action in five audit surfaces — `.ai-work/<slug>/RECOVERY_LOG.md`, a `WIP.md` `[AUTO-RECOVERED <ts>]` annotation, a `LEARNINGS.md ### Recovery Events` entry, a real-time user notice, and a synthetic `recovery` event in `observations.jsonl` — so recovery is never silent. The cap on fresh attempts is stated once, in **Attempt cap** below.

**Attempt cap.** A step gets at most two fresh attempts. A fresh agent start is an attempt; a resumed agent continues its current attempt and adds none. When the second attempt has returned or stopped without verified completion, mark the step `[BLOCKED]` with a replan request that says what stopped each attempt and send it to the planner or the user; no third fresh attempt starts until the plan is revised or the user directs otherwise. The reason: two attempts that do not converge mean the step is mis-sized or mis-specified, and a third patch is where unreviewed fixes shipped defects. Inside the loop the step-loop driver writes the `Attempts:` line ahead, commits a verified step and records the return; outside the loop the orchestrator does and writes `count=<n+1>` on the step's `Attempts:` line in `WIP.md` before it spawns, then after each implementer return records the attempt with `python3 scripts/iteration_ledger.py append <slug> --step <id> --attempt <n> --agent-id <id> --stop-reason <completed|turn-cap|blocked|no-marker> (--commit <sha> | --no-commit)`, which derives the verdict and the `Result:` line itself.

**Golden bad-case (this gate must flag it).** A subagent returns text ending `"…all tests green, now let me update WIP.md"` with **no** terminal marker, while the step's `WIP.md` entry is still `- [ ] … [IN-PROGRESS]`. The orchestrator must classify this as a suspected truncation, re-derive completion from the codebase/tests, and — finding the work done — flip the checkbox itself; it must never advance on the strength of the prose alone.

## Semantic Document Reconciliation

When concurrent agents write to fragment files (`WIP_<agent>.md`, `LEARNINGS_<agent>.md`), the supervising agent (implementation-planner) merges fragments into canonical documents after all agents in a batch complete. All fragment files and canonical documents live inside the task-scoped directory (`.ai-work/<task-slug>/`). Each document type has its own schema and merge semantics -- naive concatenation produces structurally invalid documents.

**Note:** `CONTEXT_REVIEW.md` is not subject to fragment patterns — it is single-writer (context-engineer only) with cumulative stage-delimited sections. No reconciliation needed.

### WIP.md Reconciliation

**Schema:**

```
## Current Batch
Mode: parallel
Steps: N, M
Status: in-progress

### Step N -- [Description]
- Assignee: [agent-type]
- Status: [IN-PROGRESS|COMPLETE|BLOCKED|CONFLICT]
- Files: [file list]

## Progress
- [x] Step 1: ...
- [~] Step N: ... <- parallel batch
- [ ] Step K: ...
```

**Fragment structure:** Each `WIP_<agent>.md` (e.g., `.ai-work/<task-slug>/WIP_implementer.md`, `WIP_test-engineer.md`, `WIP_doc-engineer.md`) contains a single `### Step N` section with an updated `Status` field. No batch header, no progress checklist, no blockers section.

**Merge procedure:**

1. Read each `WIP_<agent>.md` from `.ai-work/<task-slug>/`. Extract the step number (from `### Step N`) and the new `Status` value.
2. In canonical `.ai-work/<task-slug>/WIP.md`, locate `### Step N` under `## Current Batch`. Update the `Status` field.
3. In `## Progress`, update the step marker: `[~]` becomes `[x]` if `COMPLETE`, stays `[~]` if `IN-PROGRESS`, becomes `[!]` if `BLOCKED` or `CONFLICT`.
4. If all batch steps show `COMPLETE`: set batch `Status: complete`, update `## Next Action`.
5. If any step shows `BLOCKED`/`CONFLICT`: add the blocker to `## Blockers`.
6. Delete fragment files after successful update. A fragment merge never touches an `Attempts:` line; the orchestrator or the driver writes it.

**Post-merge invariants:** Exactly one `### Step N` per step (no duplicates). Every step in `Steps:` has a section. Progress checklist has one entry per plan step. Statuses from closed set. Batch `Status` is `complete` iff all steps are `COMPLETE`.

### LEARNINGS.md Reconciliation

**Schema:** Five fixed topic sections (`## Gotchas`, `## Patterns That Worked`, `## Decisions Made`, `## Edge Cases`, `## Technical Debt`). Entries are bullet points with `**[agent-name]**` attribution.

**Fragment structure:** Each `LEARNINGS_<agent>.md` (in `.ai-work/<task-slug>/`) contains only the topic sections the agent has entries for, with entries under `##` headings matching canonical section names.

**Merge procedure:**

1. Read each `LEARNINGS_<agent>.md` from `.ai-work/<task-slug>/`. For each `## [Topic]` section, extract bullet-point entries.
2. In canonical `.ai-work/<task-slug>/LEARNINGS.md`, locate the matching `## [Topic]` section. Append entries at the end.
3. If a fragment contains an unrecognized `## [Topic]` header: create a `## Uncategorized` section and place entries there.
4. Entry order within a section reflects merge order (no re-sorting -- entries are unordered within topics).
5. Delete fragment files after successful merge.

**Deduplication:** Do not deduplicate by content. Different agents may report similar learnings from different perspectives -- both are valuable. Flag suspicious near-duplicates for human review during end-of-feature learnings merge.

**Post-merge invariants:** Every entry has `**[agent-name]**` attribution. Every entry under a topic section. No duplicate `## [Topic]` headers. File header present exactly once.

### TEST_RESULTS.md Reconciliation

**Schema:** Step-scoped sections with `## Step N` headers, each following the fixed shape below. Written by the implementer (Post-implementation updates: write test results) or test-engineer (Phase 4 step 6).

```markdown
## Step N — <one-line description>
Command: `<runner> pytest <scope> -q --tb=short -rf`
Result: pass=<n> fail=<n> skip=<n> [pending=<n>]
Duration: <s>s
Selection: derived files=<n> | widened reason=<r> | override <full|paths> reason="<text>"   # optional
Audit: missed=<n> flaky=<n>                                                                  # optional, integration checkpoints only
Mutation: survivors=<n> mutants=<m> [inconclusive=<n>] targets=[<a.py>, …] (<fn>: <k>, …[, +<j> more])
Mutation: unavailable reason=<code> (<detail>)          # the two Mutation: shapes -- exactly one, never both
```

Green (`fail=0`, no `error=`>0, and `pass=` above zero): nothing after the lines above — no notes field, no coverage summary (coverage lives in `coverage.xml`, not the section) — **except the optional `Selection:`/`Audit:`/`Mutation:` lines**, the fields a green section may still carry. `Mutation:` appears only on a step tagged `mutation: on` (see [`decomposition-guide.md § Step Risk Tagging`](decomposition-guide.md#step-risk-tagging)), copied **verbatim** from the runner's own stdout — never re-rendered by the writing agent — in one of the two shapes above: a `survivors=` reading or an `unavailable reason=` refusal. A refusal never flips the section red (the tests passed), but on a tagged step every refusal except `not-flat-layout`, and a missing or unreadable line, blocks the step: the recovery reconciler reads it as `blocked`, and the step does not complete until a later run of the sensor yields a `survivors=` reading or the `not-flat-layout` refusal. The reconciler reads only the step's latest green run for the line, so an attempt that changes nothing must still re-run the `Check:` and the sensor on the unchanged code and record both as a genuine new run section (never copy an old line into a new block), then add a `**Revision**` note to the step's plan block, which opens a new attempt series; otherwise a fully green step reads `blocked` and then `attempts-exhausted`. Each optional line is additive-only (appended after `Duration:`, never reordering or renaming existing fields) and hard-capped so it can never push a green section over the shape checker's byte ceiling. Red: same header lines, then `Log: .ai-work/<task-slug>/logs/step-<N>.log` and one `### Failures` block per failing test (test id, message, short traceback). The `Selection:` and `Audit:` lines are optional and backward-compatible — omit when not applicable; include `Selection:` when the resolver ran and `Audit:` at integration checkpoints so the audit's `missed`/`flaky` counts are visible for the verifier's closure check.

**Reading contract** (one shared parser serves the shape checker and the pipeline reconciler, so the two cannot read the same line differently):

- **Blocks.** Only a `## Step <id>` heading opens a step block; `<id>` may carry a letter suffix (`1b`, `12c`). Sub-headings (`### Failures`, `### Lint / format`) stay inside their step's block. A level-2 heading that is not a step heading (`## Notes`, `## Command`) closes the open block, and the lines under it feed no step's result, so a sub-section inside a step must be level 3 or deeper; the shape checker names such a heading (`non-step-heading`). Every section here is read as a plan step, so results of work outside the plan (a probe, a measurement run) go in a file of their own, not in this one. A heading-only anchor (no `Result:` line) produces no finding.
- **`Result:` keys.** `pass=`, `fail=`, `skip=`, optional `error=`. `pass=0` is **never green** — an all-zero line above a `### Failures` block is a collection error, not a pass. A `Result:` line without `key=<n>` counts (`Result: 23 passed`) is malformed and never green.
- **`preexisting=<n>`** records baseline failures still red: `fail=` counts only non-baseline failures, `preexisting=` never changes the status, and it may exceed `fail=`. Each pre-existing failure still needs its own disposition (fix or a tech-debt row).
- **`pending=<n>`** counts failing tests whose owning step — the one whose `Read-only:` field lists them — has not run yet: outer-loop tests (`tests/acceptance/`, `tests/e2e/`), and a red unit-test node a later step fixes. `fail=` excludes them, so an intermediate run reports honestly instead of looking broken; `pending=` never changes the status and the implementer never "fixes" a pending test. Ticking the owning step in `WIP.md` makes its nodes due, and from then on every gate reads them as `fail`, so leave a step whose nodes await a user decision or outside input unticked: the loop stops there as not-driven, which is the honest state. It must read `pending=0` at the final integration checkpoint (verifier check). The parser ignores the key as an additive unknown (see `scripts/_step_schema.py`), so no code change carries it. The `Read-only:` schema: [`document-templates.md`](document-templates.md).
- **`Result: none`** declares a block that ran no tests (a measurement or review step); it is never green, and an oversized one is reported as `no-run-over-ceiling`.
- **Per-step status.** Each step is judged by its own latest run, never by the file's last line. An own red run is cleared by any green run recorded later in document order (the RED→GREEN pair a test-first step and its partner leave behind); a later malformed or `Result: none` line never clears it. A step with no run of its own falls back to the file's latest run. Declared limits: an unrelated later green also clears an earlier red; a RED test-authoring step recorded after its GREEN partner (step N+1 behind step N) stays red until that test step records its own green run, so the test-engineer re-runs and records its tests once the partner lands; and text before the first step heading is not read.

**Fragment naming:** `TEST_RESULTS_implementer.md` and `TEST_RESULTS_test-engineer.md` in `.ai-work/<task-slug>/`. **Canonical-writer rule:** when the implementer and test-engineer run as a paired step (BDD/TDD execution), the test-engineer is the canonical writer — the implementer skips its own write; otherwise the implementer writes when the step runs tests.

**Merge semantics:** Concatenate fragments by step number in ascending order. No dedup — each test run is independent evidence and multiple runs per step are additive, not conflicting; after merge, delete the fragment files. **Post-merge invariants:** every `## Step N` present at most once per writer, all failure blocks preserved, no re-sorting within a step (ordering inside a step reflects test-run order).

### .ai-state/ Reconciliation for Worktree Merges

`.ai-state/` is committed to git, so its contents survive worktree merges via normal git merge semantics. Most artifacts avoid conflicts by design, but concurrent pipelines can produce overlapping writes. The table below covers every `.ai-state/` artifact:

| Artifact | Conflict risk | Reconciliation |
|----------|--------------|----------------|
| `observations.jsonl` | Medium — append-only JSONL, git usually auto-merges but can conflict at insertion point | Run `python scripts/reconcile_ai_state.py`. Concat both, dedup by `(timestamp, session_id, event_type, tool_name)`, sort by timestamp |
| `decisions/<NNN>-<slug>.md` | Low — unique sequence numbers, but two worktrees may pick the same NNN | Run `python scripts/reconcile_ai_state.py`. Auto-detects duplicate NNN prefixes, renumbers the later ADR, updates its `id` field |
| `decisions/DECISIONS_INDEX.md` | Medium — both worktrees regenerate the full index | Run `python scripts/reconcile_ai_state.py`. Always regenerated from ADR files — never merge textually |
| `calibration_log.md` | Low — append-only | Keep both entries in timestamp order. Git usually auto-merges concurrent appends. If conflict, concatenate and re-sort by timestamp |
| `sentinel_reports/SENTINEL_LOG.md` | Medium — append-only index referencing report files | After merge: (1) keep both entries, (2) re-sort all rows by timestamp, (3) verify every `Report File` cell points to an existing `sentinel_reports/SENTINEL_REPORT_*.md` — delete orphan rows, add missing rows for reports present on disk but absent from the log |
| `sentinel_reports/SENTINEL_REPORT_*.md` | None — timestamped filenames are unique | Git merge handles distinct file additions natively |
| `metrics_reports/METRICS_REPORT_*.{md,json}` | None — timestamped filenames are unique | Git merge handles distinct file additions natively |
| `metrics_reports/METRICS_LOG.md` | Medium — append-only aggregate-row table | After merge: keep both entries, re-sort by timestamp, verify every `report_file` link target exists as a sibling under `metrics_reports/` |
| `idea_ledgers/IDEA_LEDGER_*.md` | Medium — each promethean run carries forward previous entries | If two worktrees both run promethean, the later ledger may miss the earlier's new entries. Create a reconciled ledger with suffix `_reconciled` containing the union of both |
| `specs/SPEC_*.md` | None — unique feature-name + date filenames | Git merge handles distinct file additions natively |
| `SYSTEM_DEPLOYMENT.md` | Low — single evolving file, section ownership prevents concurrent edits | Standard git merge. If conflict, later worktree's version wins for architect-owned sections; review implementer/cicd-owned sections manually |
| `DESIGN.md` | Low — single evolving file, section ownership prevents concurrent edits | Standard git merge. If conflict, later worktree's version wins for architect-owned sections; review implementer-owned sections manually |
| `docs/architecture.md` | Low — developer-facing, derived from `.ai-state/DESIGN.md` | Standard git merge. Developer doc is regenerable from architect doc + filesystem verification. If conflict, prefer later version (freshest data) and re-verify paths against disk |

**Automated reconciliation:** Three layers of protection:
1. **Git merge drivers** (`.gitattributes`) — the single semantic driver `observations-jsonl` reconciles `.ai-state/observations.jsonl` automatically during `git merge`. Registered by `install.sh` (and the `core` capability of `/onboard-project`). A retired `memory-json` driver, if present from an older onboard (before the in-house memory subsystem was removed), is removed on re-onboard/upgrade — see the onboard cross-version cleanup.
2. **Post-merge hook** (`.git/hooks/post-merge`) — runs ADR renumbering + index regeneration after every merge that touches `.ai-state/`.
3. **`/merge-worktree` skill** — manual fallback that calls `python scripts/reconcile_ai_state.py` for full reconciliation.

**GitHub PR caveat:** Merge drivers and post-merge hooks only run locally. For PRs that touch `.ai-state/`, use regular merge (not squash). Squash merge overwrites the target branch's `.ai-state/` with the source branch's version, losing any changes made on the target since the branch diverged. If squash is required, rebase locally first so the branch has the target's latest `.ai-state/`.

**General principle:** timestamped or uniquely-named files merge cleanly. Append-only logs need chronological ordering. Generated indexes should be regenerated from source files rather than merged textually. JSON files require semantic merge — never rely on git's line-based merge for structured data.

### Non-.ai-state/ Artifacts with Special Merge Concerns

Beyond `.ai-state/`, pipelines modify project files that are committed to git. Most merge via standard git semantics, but these require extra attention:

| Artifact | Who modifies | Conflict risk | Reconciliation |
|----------|-------------|--------------|----------------|
| `.claude-plugin/plugin.json` | context-engineer (registers new skills/agents) | High — JSON doesn't merge well with line-based git merge; concurrent additions break syntax | After merge, validate JSON syntax (`python -m json.tool plugin.json`). If both branches added entries to the same array, manually combine. Re-validate against plugin schema |
| `CLAUDE.md` (project root) | context-engineer, promethean (Structure section) | Medium — multiple sections may be edited concurrently | Merge by section. If conflict in Structure section, regenerate from filesystem scan rather than merging textually |
| `README.md` / architecture docs | doc-engineer | Low — typically different sections per pipeline | Standard git merge. If both pipelines modified the same section, prefer the later change and verify coherence |
| `.github/workflows/*.yml` | cicd-engineer | Medium — YAML indentation-sensitive; concurrent edits to the same workflow file break syntax | After merge, validate YAML syntax. If both branches modified the same workflow, verify step ordering and job dependencies |

### Post-Merge Verification Checklist

After merging a pipeline worktree branch back into the target branch, run this checklist to confirm nothing was lost:

1. **`.ai-state/` referential integrity**
   - Every `sentinel_reports/SENTINEL_LOG.md` row points to an existing `sentinel_reports/SENTINEL_REPORT_*.md` file
   - Every ADR `id` field matches its filename number — no duplicate NNNs
   - `DECISIONS_INDEX.md` lists every ADR file in `decisions/` (regenerate if needed)
2. **Registered artifacts** — if context-engineer added skills/agents, verify they appear in `.claude-plugin/plugin.json` and the referenced files exist
3. **Append-only logs** — `calibration_log.md`, `sentinel_reports/SENTINEL_LOG.md`, and `metrics_reports/METRICS_LOG.md` entries are in chronological order
4. **Spec archival** — if the pipeline completed a feature, verify `SPEC_<name>_*.md` exists in `.ai-state/specs/` and cross-references the correct ADR files
5. **No orphan ADRs** — every ADR with `supersedes` has the corresponding old ADR marked `superseded_by` and status `superseded`
6. **JSON/YAML validity** — `plugin.json` parses cleanly; workflow files pass syntax check
7. **Full suite after the last merge of parallel rework** — parallel rows written against one base can conflict only once merged (a canary against another row's early return). Run the full suite after the last merge and again on the target branch: its interpreter environment and its gitignored `.ai-work/` differ from the worktree's, and two tests passed in the worktree and failed there

### Post-Worktree .ai-work/ State Reconciliation

`.ai-work/` is gitignored, so git merge does not touch it. After merging a worktree branch, the main worktree's `.ai-work/` may contain stale state.

**Reconciliation procedure:**

1. Check if `.ai-work/<task-slug>/WIP.md` exists in the main worktree.
2. Compare the `## Progress` checklist against git log: check if commits for "completed" steps exist on the current branch.
3. Update steps whose implementation is visible in git history but marked incomplete: set status to `[COMPLETE]`, marker to `[x]`.
4. Incorporate `LEARNINGS.md` entries from the merged worktree using the topic-section merge protocol above.

This is a safety net -- normal reconciliation happens before worktree merge during the planner's batch supervision.

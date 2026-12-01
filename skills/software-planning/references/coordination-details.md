# Coordination Details

Procedural depth for the SWE agent coordination protocol. Loaded on demand by agents executing the procedures below; the always-loaded rules in `rules/swe/` carry the decision-scaffolding summaries and link here when step-by-step detail is needed.

See also: [../SKILL.md](../SKILL.md) | [agent-pipeline-details.md](agent-pipeline-details.md)

<a id="delegation-checklists"></a>
## Delegation Checklists

When delegating to an agent, the main agent **must** include these deliverables in the prompt. The subagent's system prompt contains full instructions, but the main agent's prompt determines priority and scope.

This is the **authoritative source of truth** for per-agent delegation deliverables. This section is the single copy — the condensed pipeline-deliverables block that once mirrored it in `claude/config/CLAUDE.md` (and the sentinel `EC06` check that kept the two in sync) was retired; the always-loaded CLAUDE.md now points here instead.

**systems-architect** — always include in prompt:
- "Produce `SYSTEMS_PLAN.md` at `.ai-work/<task-slug>/`"
- "Create ADRs in `.ai-state/decisions/`, categorized by the `architectural` test in `rules/swe/adr-conventions.md` — not by how significant the trade-off felt"
- "Create or update `.ai-state/DESIGN.md` (architect-facing design target)"
- "Create or update `docs/architecture.md` (developer-facing navigation guide, Built components only)"
- If deployment is in scope: "Create or update `.ai-state/SYSTEM_DEPLOYMENT.md`"
- If pre-refactor sub-pipeline outcome (Phase 2.5 emits `emit-PRE_REFACTOR_PLAN`): "Create or update `.ai-work/<task-slug>/PRE_REFACTOR_PLAN.md`"
- If `Mode: spec` (Standard/Full spec phase): "Write only the spec sections of `SYSTEMS_PLAN.md` — requirement text free of design vocabulary — and run `extract_spec.py <task-slug>` until it exits 0; do not touch `.ai-state/DESIGN.md`, `docs/architecture.md` or ADR drafts". Round-0 Spec Questions are answered by a `Mode: spec` resume before design ("amend requirement text only, rerun `extract_spec.py`"). On the later `Mode: feature` resume: "Read `ACCEPTANCE_TESTS.md`; answer only Spec Questions raised late by amending requirement text" ([procedure](#acceptance-design-stage))

**implementation-planner** — always include in prompt:
- "Produce `IMPLEMENTATION_PLAN.md`, `WIP.md`, and `LEARNINGS.md` at `.ai-work/<task-slug>/`"
- "Read the `SYSTEMS_PLAN.md` at `.ai-work/<task-slug>/` for input"
- "If step decomposition reveals structural gaps not captured in the systems plan: update `.ai-state/DESIGN.md` and `docs/architecture.md` before implementation begins"
- If `SYSTEMS_PLAN.md` carries a `## Behavioral Specification` (Standard/Full): "Initialize `.ai-work/<task-slug>/traceability.yml`; give every step that implements or tests a REQ an explicit owner for its `implementation:` and `tests:` arrays (the implementer by default, the test-engineer only on an optional paired step); seed each REQ's `acceptance:` array from `ACCEPTANCE_TESTS.md § Scenarios`; add a reconciliation step that merges any `traceability_*.yml` fragments into the single file (per-REQ union of every list-valued key) before the verifier runs — the verifier FAILs on a missing merged file or on a REQ whose `tests:` and `acceptance:` arrays are both empty"
- If `ACCEPTANCE_TESTS.md` exists: "Read it with `SYSTEMS_PLAN.md`; put a driver-binding step before any production step for each unbound Boundary Assumption; name each implementer step's outer-loop targets in its `**Read-only**:` field, each scenario node in exactly one step; block on a `withheld` scenario" ([procedure](#acceptance-design-stage))

**implementer** — always include in prompt:
- "Execute step N from `WIP.md` at `.ai-work/<task-slug>/`"
- "Update `WIP.md` with completion status"
- "If structural changes: update `.ai-state/DESIGN.md` and `docs/architecture.md` (Post-implementation updates)"
- "If the step runs tests: write `TEST_RESULTS.md` at `.ai-work/<task-slug>/` per the canonical schema in [agent-pipeline-details.md](agent-pipeline-details.md)"
- "Write the step's unit and internal-integration tests; run the outer-loop tests named in its `**Read-only**:` field and edit none — on a mismatch with the spec, stop `[BLOCKED]` with a Spec Question; a `contract:` entry there is used as pinned, never edited"
- Size the prompt at two steps or fewer and forbid exploratory reads beyond the named files: a step of typical size (edit, scoped tests, registration) costs 30–45 turns, so derive the spawn count in a plan from steps ÷ 2, not from role count
- Order the work author → mechanical registration → ONE targeted test run → report, so a turn-cap stop leaves a committable state; on a cap stop re-derive completion from git and the working tree before resuming or re-spawning
- When the step changes a function that other tests replace with a stand-in, tell the implementer to run the whole pocket it touches instead of the one targeted run, in the foreground and finished before it returns (never one left running in the background): a step that added an argument to such a call passed its own check and broke 56 tests in the gate
- For a refactor held to a size ceiling, give the cohesion split in the brief, not the ceiling alone: a fixer told to stay under a ceiling cuts text to do it (one shortened two docstrings and a refusal message to hold a file at 800 lines). Read a refactor's diff for removed prose, and split the module instead
- Word a fixer's brief for the whole behavior, not "only X": a fixer told that a grader fails an item on pytest's exit code 1 made every other exit code an error, and the forced review caught it. Keep `review: force` on grader and gate steps
- For a tagged step (its heading carries `[Phase: Refactoring]`), put the step's heading verbatim in the prompt's own words, outside code spans, fenced blocks and quotes: the delivery of the refactoring skill to the implementer or the test-engineer keys on that marker

**test-engineer** — always include in prompt:
- Paired mode (optional test step or driver-binding step): "Execute step N from `WIP.md` at `.ai-work/<task-slug>/`; design tests from the acceptance criteria in `SYSTEMS_PLAN.md`; report RED; a driver-binding step edits driver files only"
- A tagged step: carry its heading as the implementer's tagged-step bullet above
- `Mode: acceptance-design` (Standard/Full): the prompt carries **only** the task slug, the Base commit sha and the path of `SPEC_EXTRACT.md` — never `SYSTEMS_PLAN.md`, the brief or any design path. "Produce `ACCEPTANCE_TESTS.md` at `.ai-work/<task-slug>/` and RED tests under `tests/acceptance/` and `tests/e2e/`; read only the allowed input classes; do not commit". Spawn with `model: opus`; a Spec-Question resume names the regenerated extract and the open question ids ([procedure](#acceptance-design-stage))

**verifier** — always include in prompt:
- "Produce `VERIFICATION_REPORT.md` at `.ai-work/<task-slug>/`"
- "Verify against acceptance criteria in the `SYSTEMS_PLAN.md`"
- "Check `.ai-state/DESIGN.md` design coherence (Phase 8) and `docs/architecture.md` code accuracy (Phase 9)"
- "Read `TEST_RESULTS.md` at `.ai-work/<task-slug>/` for test outcomes (missing file → WARN, not FAIL)"
- If `ACCEPTANCE_TESTS.md` exists (Standard/Full): "Run the Acceptance Independence checks — declared sources against the allowed input classes, extract freshness, commit order, `acceptance:` coverage" ([procedure](#acceptance-design-stage))
- "State `Base commit: <sha>`" — the pipeline's base; Phase 3b reads it when `ACCEPTANCE_TESTS.md` records none (a skipped-acceptance run), and without it the footprint criteria go ungraded
- "Write each section of `VERIFICATION_REPORT.md` right after its check (one section per turn: fill, then run the next check), and mark a check you did not reach `[not reached]` by name, never `[pending]`": a skeleton alone guarantees headings, not content. Keep the brief's check list to what the light reviews and the integration checkpoint did not already cover, citing their results as inputs. On a cap stop, read the report on disk first, then resume the same agent with the fill-first order
- When the verifier measures token budgets, pass `--repo-root <worktree>` to `measure_token_budget.py` so it reads the pipeline's checkout, not the main one

<a id="pipeline-worktree-lifecycle"></a>
## Agent Roster

Relocated here from the always-loaded coordination rule: a pure inventory is read when
choosing an agent, not on every spawn, and every always-loaded token is paid again by
each subagent the pipeline spawns. The rule keeps the one datum that governs a decision
without a lookup — background-safety.

Path prefix signals lifecycle: `.ai-work/<slug>/` ephemeral, `.ai-state/` permanent
(committed). Rows reading → point to [Delegation Checklists](#delegation-checklists).

| Agent | Output | Bg Safe |
|-------|--------|---------|
| `promethean` | `.ai-work/<slug>/IDEA_PROPOSAL.md`, `.ai-state/idea_ledgers/IDEA_LEDGER_*.md` | No |
| `researcher` | `.ai-work/<slug>/RESEARCH_FINDINGS.md` | Yes |
| `systems-architect` | → Delegation Checklists | Yes |
| `implementation-planner` | → Delegation Checklists | Yes |
| `context-engineer` | Audit report + artifact changes, `.ai-work/<slug>/CONTEXT_REVIEW.md` (shadowing) | Yes |
| `implementer` | → Delegation Checklists | Yes |
| `test-engineer` | Test code + `.ai-work/<slug>/WIP.md` update + `.ai-work/<slug>/TEST_RESULTS.md` (canonical when paired); in acceptance-design mode `.ai-work/<slug>/ACCEPTANCE_TESTS.md` + outer-loop tests | Yes |
| `verifier` | → Delegation Checklists | Yes |
| `doc-engineer` | Doc report or file fixes | Yes |
| `sentinel` | `.ai-state/sentinel_reports/SENTINEL_REPORT_*.md`, `.ai-state/sentinel_reports/SENTINEL_LOG.md` | Yes |
| `architect-validator` | `.ai-work/<task-slug>/ARCHITECTURE_VALIDATION.md`, `.ai-state/TECH_DEBT_LEDGER.md` rows on FAIL | Yes |
| `skill-genesis` | `.ai-state/skill_genesis_reports/SKILL_GENESIS_REPORT_*.md`, `.ai-state/skill_genesis_reports/SKILL_GENESIS_LOG.md` | Yes |
| `cicd-engineer` | Workflow files + pipeline config | Yes |
| `roadmap-cartographer` | `ROADMAP.md` at project root, `.ai-work/<slug>/ROADMAP_DRAFT.md`, `.ai-work/<slug>/AUDIT_<lens>.md` fragments | No |
| `interface-designer` | `.ai-work/<slug>/INTERFACE_DESIGN.md` + ADR fragments in `.ai-state/decisions/drafts/` | Yes |
| `agentic-transactions-architect` | `.ai-work/<slug>/TRANSACTIONS_DESIGN.md` + ADR fragments in `.ai-state/decisions/drafts/` | Yes |
| `discipline-consultant` | `.ai-work/<slug>/CONSULT_<discipline>.md`; convener appends `.ai-state/CONSULT_LEDGER.md` rows | Yes |

## Pipeline Worktree Lifecycle

The pipeline worktree lifecycle — entry, during-execution rules, exit procedure, multi-instance guidance, when not to isolate, and the "Do NOT use `isolation: \"worktree\"`" constraint — is fully specified in [agent-pipeline-details.md#pipeline-worktree-lifecycle](agent-pipeline-details.md#pipeline-worktree-lifecycle).

**Native isolation (harness-enforced).** The harness itself refuses `Write`/`Edit`/`NotebookEdit` — including through a symlink whose realpath leaves the worktree — that targets outside the session worktree; this needs no hook and cannot be turned off. The one gap it leaves: a Bash-path write (heredoc, script, `sh -c`) into the main checkout from a worktree session is not blocked mechanically. The compensating control is procedural for the checkout's files (pathspec-scoped commits, merge gates verified from the main checkout, `git status` re-derivation before any resume) and a hook-backed comparison for the state checkouts share ([entry](agent-pipeline-details.md#entry)).

**Follow-up pass at the exit.** Before the final commit the orchestrator closes every `open` line of `.ai-work/<task-slug>/FOLLOW_UPS.md` as `fixed <sha>`, `ledgered td-NNN` or `dropped <reason>`; the steps are in [agent-pipeline-details.md#exit](agent-pipeline-details.md#exit).

**Key constraint for callers**: Standard/Full tiers use `EnterWorktree`/`ExitWorktree` directly from the main agent; never pass `isolation: "worktree"` to the Agent tool (see the nested-worktree limitation in the linked section).

## Task Slug Propagation

Every pipeline run operates within `.ai-work/<task-slug>/`. The task slug is the thread that ties a pipeline's entire working state together — from the main agent's first `EnterWorktree` call through every subagent delegation to the final verifier report.

### Generation

The task slug is generated by the **main agent** at pipeline start, derived from the task description:

- **Kebab-case**, 2–4 words (e.g., `auth-flow`, `payment-api`, `user-onboarding`).
- Derived from the core behavior being implemented, not from implementation details.
- Shortest unambiguous label — `retry-logic`, not `add-exponential-backoff-retry-to-api-client`.
- When a pipeline has a single clear feature name, use it; when scope is broad, use the most specific shared concept.
- For Standard/Full tiers, the slug also names the worktree (`EnterWorktree` with `name: "<task-slug>"`). See [Pipeline Worktree Lifecycle](#pipeline-worktree-lifecycle).

### Propagation in Prompts

- Every subagent prompt **must** include `Task slug: <slug>` as a dedicated line, typically near the top of the prompt alongside the step or deliverable.
- Every agent uses the slug for **all** `.ai-work/` reads and writes throughout the pipeline: `.ai-work/<task-slug>/SYSTEMS_PLAN.md`, `.ai-work/<task-slug>/WIP.md`, etc.
- The slug is inherited by downstream agents — it never changes mid-pipeline.
- When spawning multiple instances of the same agent type (intra-stage parallelism), every instance receives the same task slug — they share a task-scoped directory and use fragment files (see [Parallel Execution Fragment Files](#parallel-execution-fragment-files)) to avoid collisions.

### Collision Avoidance

Task slugs isolate a pipeline's entire working state from other pipelines. When multiple pipelines run concurrently (multiple Claude Code sessions, multiple worktrees), each slug keeps the pipelines' `.ai-work/` directories disjoint. Combined with worktree isolation for `.ai-state/` writes, the slug prevents both in-flight collisions (via distinct directories) and at-merge collisions (via git branch reconciliation).

<a id="bdd-tdd-execution"></a>
## BDD/TDD Execution

Tests run in two loops. The **outer loop** — tests above the unit level (acceptance, boundary integration, end-to-end) — is designed from the spec alone, before the design and the plan exist, and is **read-only for the implementer** ([Acceptance-Design Stage](#acceptance-design-stage)). The **inner loop** — unit and internal-integration tests — is written by the implementer, test first, inside each step. Tests encode **what** the system should do, not **how** it does it.

### Outer Loop

The acceptance designer's tests are committed RED before any production change. Each implementer step names the outer-loop nodes it must turn green in a `**Read-only**:` field; the implementer runs them and edits no file under `tests/acceptance/` or `tests/e2e/`. A node whose owning step has not run yet is reported as `pending=<n>`, never as a failure; `pending` is zero at the final integration checkpoint.

### Inner Loop

Within each step the implementer writes a failing unit test, then the code that passes it, and records the `tests:` traceability entries. No test-engineer is spawned for this by default.

### Paired Step Pattern (optional)

Pair a test-engineer step ahead of an implementer step when the step carries risky logic, needs property or contract tests, or needs a driver bound to a real interface (driver files only). For each paired behavior:

1. **Test step** (test-engineer): design behavioral tests from the acceptance criterion. Tests must fail before the implementation exists.
2. **Implementation step** (implementer): write the production code that makes the tests pass.
3. **Integration checkpoint** (implementer): run the full test suite (new tests + pre-existing tests) and apply the Fix Cycle.

The test step completes before the implementation step starts. Running them concurrently lets the implementer finish before any RED exists, so the tests never prove they can fail; and two agents that read the spec at the same time can agree on the same misreading. The integration checkpoint depends on both paired steps completing.

### Fix Cycle

When tests fail at an integration checkpoint:

1. Run the full test suite. Classify failures: outer-loop (under `tests/acceptance/` or `tests/e2e/`), new inner-loop tests (implementation gap), and pre-existing tests (regression introduced by the change).
2. For new-test failures: the implementer updates production code until the tests pass. A test-engineer never modifies tests to accommodate buggy production code.
3. For pre-existing-test failures (boy scout rule): the implementer fixes the pre-existing tests that the change broke, even if the tests predate the step. This excludes the outer loop, which the implementer never edits, and excludes `pending` outer-loop nodes, which are not failures. Leaving broken tests in the suite is never acceptable.
4. For an outer-loop failure that production code cannot satisfy without contradicting the spec: stop and route it as a Spec Question ([late path](#spec-question-routing)). Never edit, skip, xfail or weaken the test or its driver.
5. Iterate at most three times. If the suite is still red after the third fix iteration, stop and report `[BLOCKED]` with the failing set and what each iteration changed; the planner decides between a replan and a Spec Question. Past that point repeated fixing is where fixes start shipping defects of their own. Any other test that genuinely cannot be satisfied without changing the test escalates to the planner — do not silently weaken it.

### When to Pair

Skip the paired test step for obvious wiring or configuration with no logic, framework-provided functionality, and code deleted later in the same plan. The inner-loop test the implementer writes still applies wherever the step carries logic.

Cross-reference: the `software-planning` skill's "Testing in Plan Steps (BDD/TDD)" section covers the decision framework for when to pair tests with implementation.

<a id="acceptance-design-stage"></a>
## Acceptance-Design Stage

At Standard and Full tier the outer loop is designed by the test-engineer in `Mode: acceptance-design`, between the architect's spec phase and its design phase. This section is the **authoritative** procedure and the authoritative input sets; `agents/test-engineer.md` carries the operational copy and `agents/verifier.md` names the input classes only.

### Stage Order

1. **Spec phase.** `systems-architect` in `Mode: spec` writes `## Goal`, `## Acceptance Criteria` and `## Behavioral Specification` (with `### Observable Surface`) into `SYSTEMS_PLAN.md`; every other required heading reads `[pending: design phase]`. It runs `extract_spec.py <slug>` until exit 0, which writes `.ai-work/<task-slug>/SPEC_EXTRACT.md`.
2. **Gate.** The orchestrator runs `extract_spec.py <slug> --check` (exit 0 required) and records `HEAD` as the **Base commit**. Nothing tracked may change before this point: the researcher and the spec-mode architect write only under `.ai-work/`, so no design text exists anywhere the designer could read.
3. **Acceptance design.** `test-engineer` in `Mode: acceptance-design`, spawned at `opus`, writes `ACCEPTANCE_TESTS.md` and RED tests under `tests/acceptance/` and `tests/e2e/` (drivers under a `drivers/` directory inside them).
4. **AD commit.** The orchestrator commits the outer-loop files and any outer-loop fixture allowlist entry the test-engineer wrote, test-only, by explicit pathspec, then collects the suite at depth 1 ([Git History at Collection](#git-history-at-collection)). When the designer returns, the orchestrator runs the `Run:` pocket itself, and the node ids it reports go into `traceability.yml` from the orchestrator, never from the designer, who may not read that file.
5. **Spec-Question round.** At most one, only when `## Spec Questions` is non-empty ([routing](#spec-question-routing)).
6. **Design phase.** `systems-architect` resumes in `Mode: feature` (Phases 2–10) and reads `ACCEPTANCE_TESTS.md`: each Boundary Assumption is a consumer-driven contract that the design satisfies or challenges in `## Architecture`. The interface-designer and context-engineer architecture-stage shadows run as usual.
7. **Planning and execution.** The planner reads `SYSTEMS_PLAN.md` and `ACCEPTANCE_TESTS.md`. Driver-binding steps (test-engineer, driver files only) precede any production step when a Boundary Assumption is unbound. Implementer steps follow, then the verifier.

**After the design commit.** A design target written into a cell, table or file that a standing test reads can turn that test red (a design row marked built, for one). Run the acceptance directory after the design commit and before planning, and correct the text that reads wrong, not the test.

**A kit that validates a closed set.** An acceptance kit that validates a closed set of the product's values (outcomes, exit codes) is bound to the base's surface. When the design adds a value, bind the kit to it in a driver-binding step before the step that introduces the value.

### Allowed and Forbidden Inputs

Closed classes, so the Sources Read audit is a set-membership check.

| Class | Allowed input |
|---|---|
| A1 spec | `.ai-work/<task-slug>/SPEC_EXTRACT.md`, the only spec input. It embeds the Key Signals, so `TASK_BRIEF.md` is not needed |
| A2 public contract | `### Public Contract` subsections of `.ai-work/<task-slug>/INTERFACE_DESIGN.md`, when present |
| A3 base commit | Repository files as of the Base commit: public entry points (CLI usage, command docs, routes, public API signatures, file-format docs, and a module's top docstring or `--help` output, including the module under test's; never the bodies of its functions), existing tests, manifests and runner config, the scanner allowlist file (`.gitleaks.toml`, read only to place an outer-loop fixture allowlist entry and listed under Sources Read with that reason), archived specs under `.ai-state/specs/`. Read with `git show <base>:<path>`, or from the working tree when `git diff --quiet <base> -- <path>` holds |
| A4 procedure and harness context | The stage procedure and the designer's own agent definition; content the harness injects unasked (skill bodies, path-scoped rules that load on a read); the output format of the tool that writes the designer's inputs (`extract_spec.py`'s usage and digest line); and the names of environment and disable variables a test harness must set to isolate the system under test. Never an oracle source |

**Forbidden** — everything else, named explicitly so the audit is mechanical:

- in `.ai-work/<task-slug>/`: `TASK_BRIEF.md` (it carries scope and design hints), `SYSTEMS_PLAN.md`, `SPEC_DELTA.md`, `RESEARCH_FINDINGS.md`, `IMPLEMENTATION_PLAN.md`, `WIP.md`, `LEARNINGS.md`, `CONTEXT_REVIEW.md`, `TRANSACTIONS_DESIGN.md`, `CONSULT_*.md`, `PRE_REFACTOR_PLAN.md`, `traceability.yml`, and `INTERFACE_DESIGN.md` outside `### Public Contract`;
- `.ai-state/decisions/drafts/`;
- any working-tree file that differs from the Base commit.

**Existing outer-loop tests on the changed surface.** Before designing, search the Base commit for tests that exercise a name under the spec's `### Observable Surface`, directly or through a driver: `git grep -l <name> <base> -- tests/acceptance tests/e2e`, once per name. Search also the path of each file the spec says changes: a guard that freezes a file's text (the moved-not-cut guard reads a restated paragraph as a cut) names no Observable Surface name, only the file, and counts as a hit. List each hit under Sources Read; when nothing matches, list one `existing tests` line naming the searched names. Do not edit a hit. Raise each one whose assertion the spec contradicts as a Spec Question at round 0, naming the test node and the requirement that changes it; [routing](#spec-question-routing) answers it with the spec as written, so the old contract is amended before the first production step instead of blocking an implementer step on the late path. **Running a Base-commit entry point** (its `--help`, or the base's code over a fixture), only while `git diff --quiet <base>` holds, is an A3 read: it reads output, never function bodies, and is listed with its command. Its output may supply the expected value of a guard whose requirement says the behavior stays unchanged, never of a red scenario; the requirement stays the oracle's authority.

Oracles come from the spec, never from reading an existing implementation: an oracle read from code copies the code's actual behavior. The orchestrator is bound by the same classes: oracle text it writes into a brief or tightens in a scenario comes only from the public output of the command for that scenario, or is derived from the spec as a non-vacuity check, never copied from a function body. **Paired sites:** this section is authoritative; `agents/test-engineer.md` carries the operational copy (agents must be self-contained); `agents/verifier.md` carries the class names only. A note at each site names the other two.

**Footprint criteria.** The routing unit is the footprint row (`FC-NN` in `### Footprint Criteria`, or a declared footprint in `### Footprints Not Measured`; see `skills/spec-driven-development/references/footprint-criteria.md`). It has no REQ id, so its `## Not Black-Box Testable` entry reads `- **FC-NN** — footprint bound → measurement step, then verifier` (a declared footprint: `- **<footprint>** — declared not measured → verifier`, with no measurement step), never a test pinned to a dated baseline: a pinned baseline fails the next legitimate growth, and the suite's own elapsed time cannot be a test inside that suite. A REQ with drivable behavior keeps its scenario (consistent with the Coverage rule below); the entry names only the footprint bound as the undrivable part, and a REQ that is only a footprint bound still gets its own `**REQ-NN**` entry. Bad-case: a scenario asserting `prompt line count == 398`. **Paired sites:** `agents/verifier.md` Phase 3b judges the measurement and `agents/test-engineer.md` carries the operational routing line.

### Sources Read Audit

`ACCEPTANCE_TESTS.md` lists every input under `## Sources Read` (the extract with its digest, plus each A2, A3 or A4 source with the reason it was read; injected A4 content is listed once, by name). The verifier fails the audit when the list is empty, lacks the extract, names anything outside A1–A4, or shows an oracle traced to an A4 source or to a function body of the code under test.

**Coverage.** Every requirement lands in `## Scenarios` or `## Not Black-Box Testable`. It may appear in both only when the Not Black-Box Testable entry names the specific part of the requirement no scenario can drive.

### Git History at Collection

Outer-loop tests read no git history while they are collected. No parametrize list, module constant or other import-time value is computed from a commit other than the checked-out one (`git diff`, `git log`, `git show <base>:<path>`, `HEAD~N`). CI usually clones at depth 1, where such a read raises during collection, before any skip applies, and fails the whole suite while every local run in a full clone passes. A scenario that needs a before-state freezes it as a committed fixture that records the base commit it was taken from. A test that must read the base at run time (run its code, `git show` it) skips, with a reason naming the missing commit, when that commit is absent; such a guard does not run in a CI that clones at depth 1, so use it only when no fixture can hold the before-state. After the AD commit the orchestrator runs `check_shallow_collection.py` for each pocket the scenarios live in; a collection failure goes back to the designer as a resume carrying the printed errors, before the Spec-Question round. **Paired site:** `agents/test-engineer.md` carries the operational line.

### Path Classes and the First Production Commit

A function of the path and, for the *outer-loop fixture allowlist* class alone, of the commit's whole change to it; the first match wins, so every path lands in exactly one class:

1. *outer-loop driver*: under `tests/acceptance/` or `tests/e2e/`, inside a `drivers/` directory
2. *outer-loop scenario*: any other path under `tests/acceptance/` or `tests/e2e/`
3. *inner-loop test*: test-shaped names only: `test_*.py`, `*_test.*`, `*.test.{ts,js,tsx,jsx}`, `*.spec.{ts,js,tsx,jsx}`, `*_spec.rb`, and any file with a `tests/`, `test/`, `spec/` or `__tests__/` directory segment at any depth. A glob without a slash matches the basename; one with a slash matches the path. These are narrower than the load-time globs of `rules/swe/testing-conventions.md` on purpose: `scripts/extract_spec.py` is production. In Praxion, `claude/project-baseline/tests/` is shipped product and belongs to *production*, not here
4. *outer-loop fixture allowlist*: `.gitleaks.toml`, only in a commit whose whole change to that file (its full diff, each added line placed in the file as of that commit with `git show <sha>:.gitleaks.toml`) removes or changes no line other than a comment and adds only comments and entries of the `[allowlist]` `paths` array, each a regex beginning `^tests/acceptance/` or `^tests/e2e/`, with no alternation and no wildcard reaching beyond them; any other change to that file (a removed or changed line, `useDefault`, a rule, a looser or unanchored entry) is *production*. It counts as test-only. A project with another scanner names that scanner's allowlist file here
5. *state/doc*: `.ai-state/**`, `docs/**`
6. *production*: everything else — in Praxion this includes agent, skill and rule Markdown, because they are the product

The **first production commit** is the earliest commit in `<Base commit>..HEAD` touching a production path. The AD commit must be strictly earlier; afterwards any change to an outer-loop file (scenario or driver), or an allowlist entry, belongs to a commit tied to an answered Spec Question (`Resolved in:` sha) or to a planned driver-binding step, and an outer-loop file that first appears after the first production commit is such a change. The Base commit is the one the orchestrator recorded at the Gate.

### Spec-Question Routing

- **Round 0 (before design).** The orchestrator reads `## Spec Questions` after the acceptance-design return. An intent question goes to the user; a specification question (ambiguous requirement wording) goes to the architect (resume, `Mode: spec`), which answers by amending requirement text only — never design text — and reruns `extract_spec.py`. The test-engineer resumes, re-reads the extract, turns `withheld` scenarios into executable ones and sets the question's `Resolution:`. The orchestrator commits, still before any production commit. A question that names an existing outer-loop test the spec contradicts is answered by the spec as written, not by the architect: the test-engineer's resume amends or retires that test and sets `Resolution:`, unless the question shows the requirement text itself is wrong, which routes as a specification question.
- **One round.** A question still open afterwards, or a new one the second pass raises, is escalated to the user at the architecture phase-transition checkpoint; the provisional scenario stands unless the user overrides it. There is no second automatic round.
- **Late path (implementation time).** An implementer whose due outer-loop test cannot pass without contradicting the spec reports `[BLOCKED]` with the Spec Question (test node, requirement, conflict) in its return and under `WIP.md § Blockers`. Routing is as in round 0 except that the architect answers from its `Mode: feature` resume, whose context is likely heavy, so expect a charged resume. The test-engineer resume records the question as raised by the implementer and fixes the scenario or confirms it; the orchestrator commits and records the commit sha as `Resolved in:`. A mismatch that is really a *design* change (a renamed flag, say) is not a Spec Question: the planner adds a driver-binding step.
- **Rulings on a review escalation.** Before ruling on a light-review escalation or a reviewer's "needs a spec call", quote the governing REQ or AC line in the decision you record. No covering requirement means a Spec Question for the architect, not an orchestrator ruling; and never call an edge unreachable without tracing every path into it.
- **A ruling the code contradicts.** A ruling written into the spec before the code exists can be wrong. The implementer's counter-example against the acceptance kit is the check; the spec is corrected to the rule as built, through a Spec Question. A step block is never edited for it: not while its request is out (the record is refused), not after its step completed (its digest keys the attempt series).
- **Orchestrator-made amendments.** When the orchestrator itself changes an outer-loop scenario, driver, fixture allowlist entry or the spec digest after the first production commit (repairing a driver, amending a frozen guard, fixing one in passing), it appends the answered Spec Question to `ACCEPTANCE_TESTS.md` in the same sitting, raised by the orchestrator, and fills `Resolved in:` as soon as that commit exists; when requirement text moved, it reruns `extract_spec.py --check`. A `CHECKPOINT_DIGEST.md` line is not the record: the verifier's commit-order check reads only answered questions. A commit-time check refusing such a change without a matching question would make this a guarantee; none is built.

### Tiers

| Tier | Behavior |
|---|---|
| Direct, Spike | None added. A bug fix still writes its failing regression test first |
| Lightweight | Temporal-only: the orchestrator commits failing tests before any code — no stage, no `ACCEPTANCE_TESTS.md`. See `tier-templates.md § Lightweight Snippet` |
| Standard, Full | The full stage. A pipeline that started before the stage existed records the skipped form with the reason "predates the acceptance-design stage"; without that artifact the verifier fails it. Skippable only through the **skipped form** of `ACCEPTANCE_TESTS.md` (`**Stage:** skipped — <specific reason>`, all five sections kept), e.g. every deliverable is a Markdown prompt with no drivable boundary. A generic reason is a verifier WARN. The orchestrator may write the skipped form itself without spawning — the schema binds the path, not the author |

### Spawn Accounting, Routing and Commits

- **Count, don't credit.** The acceptance designer is a charged spawn under the unchanged budgets ([Spawn Budget](#spawn-budget)). The offset is structural: unit tests moved to the implementer, so a plan no longer spends one test-engineer spawn per behavioral step.
- **Resumes.** The architect's spec-to-design resume and Spec-Question resumes are free while the resumed context is below the heavy-context threshold, and are reported with their context size. A lost resume that forces a fresh `Mode: feature` spawn is charged.
- **Routing.** Every acceptance-design spawn, resumes included, passes `model: opus` per spawn ([model routing policy](../../agent-crafting/references/model-routing-policy.md)); the agent's frontmatter tier is only the floor.
- **Commit ownership.** The agents never commit. The orchestrator commits the outer-loop files and any outer-loop fixture allowlist entry by explicit pathspec in a test-only commit whose subject says so. A project whose pre-commit hook runs the test suite must exempt `tests/acceptance/` and `tests/e2e/` from it (their tests are RED by design); bypassing the hook with `--no-verify` is never silent — say so at the next checkpoint.

## Batched Improvement Execution

When a list of improvements is presented (from sentinel reports, code reviews, analysis, or user requests), the main agent must evaluate their independence and execute them within the tier's [spawn budget](#spawn-budget):

1. **Classify** each improvement's file set — identify which improvements touch disjoint files and can run concurrently vs. which overlap and must be sequenced.
2. **Spawn** an `implementer` per independent improvement, who owns its unit tests; pair a `test-engineer` first only when the [optional pairing](#paired-step-pattern-optional) criteria hold. Independent spawns may overlap (2-3 at most) only when their file sets are disjoint and each commits by pathspec; within a pair the BDD/TDD cycle holds — tests RED first, then production code, then the new tests until green.
3. **Sequence** dependent improvements — when two improvements touch overlapping files, the second pair waits for the first to complete.
4. **Full suite gate** — after all improvements have completed and their individual tests pass, run the full project test suite once. Fix any regressions before considering the batch done.

<a id="spawn-budget"></a>
## Spawn Budget

The Standard/Full envelope has two halves: the [artifact floor](artifact-inventory.md#per-tier-artifact-floor) (what the run must produce) and the spawn budget (how many agent contexts it may open). The floor lives in `scripts/artifact_registry.py`; the budget lives here.

| Tier | Budget | Counts as a spawn |
|------|--------|-------------------|
| Standard | ≤ 16 | every first start of an agent in this slug, plus every resume into an agent already holding ≥ 250k tokens of context |
| Full | ≤ 32 | same |

A resume into a small context is free under the count, but it is not free: it is reported separately with its context size, because resumes are where a capped count hides its real cost.

Inside the loop the step-loop driver's spawns count as iterations, bounded by the plan-derived iteration budget that the driver reports; the counter lists them under `iterations`, apart from `charged`.
That budget is each driven step's attempt cap, plus the review cycle (the review, the revision it asks for and the second review: three iterations) of each step the light-review trigger marks. So only a plan revision, which opens a fresh series, can spend it.
Quality bounds the loop: after the attempt cap, surface the step to a person and never grind.
Cost is observed and recorded per pipeline, never capped in dollars.

The [acceptance-design stage](#acceptance-design-stage) is a charged first start under the unchanged budgets, and so is a fresh `Mode: feature` architect spawn forced by a lost resume.

### Reading the count

Before each spawn, run `spawn_count.py --slug <slug> --budget <n>` from the pipeline's checkout (add `--json` for a machine-readable tally). It reads that checkout's observations log, and loop agents appear under `iterations`. Sessions working from any subdirectory of the checkout are recorded there too. The per-step cap on fresh attempts is a separate limit, stated once in [`agent-pipeline-details.md § Completion handshake`](agent-pipeline-details.md#completion-handshake-truncation-detection).

**Which pipeline a spawn counts toward.** A spawn counts toward the `Task slug:` its prompt states (the first one), whatever the worktree is named. So keep `Task slug: <slug>` in every spawn prompt. A spawn that states no slug counts toward the checkout's directory name only when an interactive session recorded it in the pipeline's own checkout: the one the tally runs from, when that checkout is named after the slug, and every checkout so named when the tally runs from elsewhere. A slug-less spawn from a headless session (a measurement or probe run inside the worktree) is left out: listed under `left_out` with its reason, charged to no slug, and never holding the verdict. A spawn whose session kind is unknown keeps the directory-name rule. The slug comes from the recorded `Agent` result, else from the agent's own transcript prompt (not read under `--no-context`). A resume counts wherever its spawn counts, whatever the resume message says. Rows recorded before slug attribution existed keep counting toward their directory name.

**Spawns and resumes.** A first start of an `agent_id` is a spawn; any later start of the same `agent_id` is a resume.

**Unattributed spawns.** A spawn whose prompt cannot be read yet is listed under `unattributed` and counted in no slug's `spawns`. The key appears only when some spawn in the log is unattributed; a left-out spawn is never unattributed. Every such spawn could still belong to this slug, so it keeps the verdict at `indeterminate` until the budget would hold with all of them charged.

**Exit codes and the record.**
- `0`: counted (within budget, or indeterminate).
- `1`: over budget.
- `2`: count withheld, because there is no readable log in this checkout, the slug is not seen yet, or the root is a plugin-cache path. A slug is seen once a spawn states it or a row is recorded under that directory name.

A withheld count is not a zero; keep a manual tally until the log appears. Record the final tally in the pipeline's calibration row.

### When the next spawn would exceed the budget

Stop at the checkpoint and pick one:

1. **Re-tier** Standard → Full (user-confirmed) when the remaining work is genuinely Full-shaped — cross-cutting, or more behaviours than planned.
2. **Split** — land and commit the completed work; the remainder becomes a new slug with its own plan and budget. Put the new `Task slug: <new-slug>` in every spawn prompt from then on. The split's spawns then count toward the new slug, even in the parent's worktree, and the parent's count stops growing. Its own worktree (`git worktree add .claude/worktrees/<new-slug> -b worktree-<new-slug> <parent-branch>`, entered with `EnterWorktree(path=…)`) is still the cleaner isolation, but no longer a counting requirement. Until the split's first spawn is recorded, its slug reads `slug-unseen`.

A split that moves steps to the follow-up also moves their acceptance criteria. In the same session, add a "Deferred acceptance criteria" note to `SYSTEMS_PLAN.md § Spec Notes` naming every AC and REQ moved and the follow-up slug, and move any footprint criterion whose instrument moved out to `### Footprints Not Measured` before the final measurement. Put the ratification to the user explicitly at the checkpoint, apart from the budget question: a deferral recorded only in ephemeral notes is invisible to the verifier's rubric, which reads FAIL against the spec as scoped until the user ratifies the cut. Re-declare `Files:` for any moved step whose declared files later work touched, or the reconciler reads that step `partial` or `in-flight`.

Cheaper moves that the orchestrator can make without spawning — authoring a mechanical step itself, dropping a shadow whose output is already fixed — are legitimate before either option, provided the step is still reviewed.

Never meet the budget by:

- **unpairing a step that owns an external side effect** (paid API calls, a shipped hook, a published artifact) — the rework it causes lands exactly on the unpaired path;
- **skipping the verifier**;
- resuming an exhausted agent to avoid the count — past the heavy-context threshold the resume is counted anyway.

## Context-Engineer Shadowing

When work involves context artifacts (skills, rules, agents, CLAUDE.md files), the context-engineer runs in parallel with the researcher (research-stage shadow) and/or systems-architect (architecture-stage shadow), appending stage-delimited sections to a cumulative `CONTEXT_REVIEW.md`.

### Activation

Shadowing is **conditional** — it activates only when the task creates, modifies, or restructures context artifacts. For pure application code, no shadowing occurs.

Signals that shadowing is needed:
- The task will add, move, rename, or delete a skill, rule, or agent.
- The task touches CLAUDE.md files, plugin.json, or the always-loaded token budget.
- The research stage surfaces findings about context artifacts (placement, scope, token cost).
- The architect's plan introduces new context conventions or cross-artifact dependencies.

### Research-Stage Shadow

- Runs in parallel with the researcher.
- Writes a `## Research Stage Review` section to `.ai-work/<task-slug>/CONTEXT_REVIEW.md`.
- Evaluates research findings through the context-artifact lens: placement (rule vs skill vs CLAUDE.md), token budget implications, progressive disclosure opportunities.

### Architecture-Stage Shadow

- Runs in parallel with the systems-architect.
- Reads the research-stage review section first.
- Appends a `## Architecture Stage Review` section to the same `CONTEXT_REVIEW.md`.
- Focuses on artifact-type selection, token budget feasibility, and progressive disclosure constraints introduced by the architect's design.

### Cumulative Document

`CONTEXT_REVIEW.md` is single-writer (context-engineer only) and cumulative — each stage appends a new `## [Stage] Stage Review` section. It is not subject to fragment file patterns (see [Parallel Execution Fragment Files](#parallel-execution-fragment-files)). The architect reads the research-stage section; the planner reads the full document to decide how to sequence context-artifact work in the plan.

### Scope

- **Small-scope** (single artifact): context-engineer directly at any pipeline stage. No shadowing required.
- **Large-scope** (3+ artifacts or restructuring): full pipeline under planner supervision with shadowing active.
- Independent standalone audits: context-engineer runs without a pipeline, producing an audit report directly.

For the full context-engineer engagement table (stage → role → trigger), see [agent-pipeline-details.md#context-engineer-pipeline-engagement](agent-pipeline-details.md#context-engineer-pipeline-engagement).

## Interface-Designer Shadowing & the Architecture-Challenge Loop

When work involves a **substantial interface surface** (new web UI, new TUI, CLI-output pass, new or changed API, MCP tool surface, A2A contract design), the interface-designer runs in parallel with the researcher and systems-architect, producing cumulative `INTERFACE_DESIGN.md` that flows forward to the planner.

### Activation

Shadowing is **conditional** — it activates only when the task has a substantial interface surface in scope. A one-line log-statement change does not activate it; a new dashboard page, a new API endpoint, or a new MCP tool surface does.

### Research-Stage Shadow

- Runs in parallel with the researcher.
- Inventories existing interface surfaces in the affected area: components, CSS tokens, CLI output patterns, API endpoints, tool schemas.
- Writes the `## Research Stage` section of `.ai-work/<task-slug>/INTERFACE_DESIGN.md` (scope + inventory + canon notes + recommendations for architect).

### Architecture-Stage Shadow

- Runs in parallel with the systems-architect.
- Reads the research-stage section first.
- Decides the interface-layer technology (UI framework, API paradigm, error format, pagination, tool decomposition) and sketches the designs.
- Writes the `## Architecture Stage` section + the `## Architecture Challenges` section of `INTERFACE_DESIGN.md`.
- Creates ADR fragments in `.ai-state/decisions/drafts/` for load-bearing interface decisions.

### The `## Architecture Challenges` Channel

When an architectural decision constrains a materially-better interface design (e.g., the architect picked REST but a streaming/GraphQL surface would serve the consumer far better; a service boundary forces an N+1-prone API shape; a multi-page flow conflicts with a single-canvas interaction model), the interface-designer **must** write the challenge into `INTERFACE_DESIGN.md`'s `## Architecture Challenges` section:

- **Contested architectural decision** — which decision in `SYSTEMS_PLAN.md` this contests
- **Proposed alternative** — the better design and the architectural change it requires
- **Quality rationale** — why the alternative serves the consumer materially better (canon principle, perception threshold, ergonomics argument)
- **Blast-radius assessment** — what changes if the alternative is adopted (modules, topology, scope)
- **Recommendation** — adopt / adopt-with-modification / escalate-to-user

For the interface-designer, silence in the face of a known-better design is a behavioral-contract violation, not optional politeness.

### The Orchestrator-Mediated Loop-Back

This is the **one** loop-back in an otherwise forward-only model. It runs *between* pipeline stages via the main agent (orchestrator) — not as concurrent-agent messaging — so the no-thrash forward-only model is preserved.

**Protocol:**
1. The orchestrator reads `## Architecture Challenges` after the interface-designer completes its architecture-stage pass.
2. A **substantive challenge** — one with a quality rationale, a blast-radius assessment, and a contested decision genuinely inside the architect's partition — is routed back to `systems-architect` for re-evaluation **before the implementation plan is finalized**.
3. A non-substantive "challenge" (no quality rationale, no blast-radius, or contesting something inside the designer's own partition) may be declined by the orchestrator without routing.
4. The architect re-evaluates: engage with the alternative and its quality rationale, then **accept or reject with a reason** — it may not dismiss the challenge.
5. **One re-evaluation round**, then converge or escalate: if architect and designer cannot converge, the orchestrator escalates to the user with **both positions stated** (designer's challenge + architect's rejection reason). The user resolves it.
6. The interface-designer does not get the last word and does not block the pipeline waiting for resolution.
7. **Durable disposition record.** Because `INTERFACE_DESIGN.md` / `TRANSACTIONS_DESIGN.md` are ephemeral (deleted with `.ai-work/<task-slug>/` at cleanup), the disposition of every non-empty `## Architecture Challenges` entry — `adopted` / `adopted-with-modification` / `rejected (reason)` / `escalated-to-user (outcome)` — is recorded in a **durable** artifact so the rationale survives cleanup: an adopted challenge by the architect folding it into `SYSTEMS_PLAN.md`; a rejected or escalated one by a one-line note in `SYSTEMS_PLAN.md § Architecture` (or `LEARNINGS.md` when it surfaced a reusable pattern). A populated `## Architecture Challenges` with no recorded disposition is a behavioral-contract violation, the same class as a silent accept/reject. The same record requirement applies to the agentic-transactions-architect's `TRANSACTIONS_DESIGN.md` challenge channel.

This shape is structurally identical to the existing verifier-FAIL-loops-to-implementer pattern — no new coordination primitive.

### Information Flow

Information flows **forward only between concurrent agents**: the architect reads the `## Research Stage` section of `INTERFACE_DESIGN.md` when scoping the interface's role; the interface-designer and architect do not message each other while running concurrently. The planner reads the full `INTERFACE_DESIGN.md` when sequencing steps. The implementer builds the sketched designs (with the four interface-design skills injected). The verifier checks against `INTERFACE_DESIGN.md` and each in-scope skill's `design-review-checklist.md`.

### Scope and Document Lifecycle

`INTERFACE_DESIGN.md` is single-writer (interface-designer only) and cumulative per pipeline run. It is ephemeral — deleted with `.ai-work/<task-slug>/` after the pipeline completes. It is not subject to fragment file patterns.

## Agentic-Transactions-Architect Shadowing & Challenge Loop

Structurally identical to [Interface-Designer Shadowing & the Architecture-Challenge Loop](#interface-designer-shadowing--the-architecture-challenge-loop) above, with `TRANSACTIONS_DESIGN.md` in place of `INTERFACE_DESIGN.md` and a domain-specific activation signal — no new coordination primitive.

### Activation

Shadowing is **conditional** — it activates when the task involves agentic payments or agentic trading: a payment mandate, settlement finality, brokerage order execution, or HITL spend-gating. It runs in parallel with the researcher (research-stage shadow) and systems-architect (architecture-stage shadow), producing `.ai-work/<task-slug>/TRANSACTIONS_DESIGN.md`.

### Everything else is shared

The research/architecture-stage shadow structure, the `## Architecture Challenges` channel, the orchestrator-mediated loop-back protocol (one re-evaluation round, escalate on non-convergence), and the durable-disposition-record requirement are identical to the interface-designer's above — that section's [durable disposition record](#interface-designer-shadowing--the-architecture-challenge-loop) point already names `TRANSACTIONS_DESIGN.md`'s challenge channel explicitly.

## Discipline-Consultant Dialogue Protocol

The discipline-consultant (`agents/discipline-consultant.md`) runs an isolate → challenge → disposition → reconcile protocol once spawned against a specific discipline via a `Discipline: <name>` directive. This section is the canonical procedural reference the consultant's own Round 0–3 summary points at.

### Convening

Convening is **gated, never unconditional** — a registry trigger predicate must match a load-bearing specialist claim, or a pipeline agent must nominate the discipline citing the signal and the decision at stake (`skills/multi-perspective-analysis/references/discipline-registry.md`). The registry row's `attaches-to` column decides which stage the consultant convenes at — **research as well as architecture**. Attaching at research is deliberate: it catches an unsound imported claim before a research wave is spent relaying it, the cheapest point in the pipeline to catch one. Concurrency is capped at 2-3 consultants, one discipline each.

### Before Round 0 — The Convener Seals Its Prior List

The convener — never the consultant — writes this, **after deciding to convene and before spawning**. That order is load-bearing: a convener that ran the lens pass first and only then decided whether to convene would systematically skip the consults where the lens had already found everything, which are precisely the observations the series most needs.

Having decided, the convener loads the matched registry row's `binds-to` skill(s) through the `Skill` tool and works that row's `challenge-obligations` against the draft — the consultant's own Round-1 checklist, run by one party instead of two. Whatever the pass surfaces is appended to `.ai-state/CONSULT_PRIORS.md § Sealed Priors`, one row per concern, on the same `(task-slug, discipline, stage)` triple the ledger and the cost series use, and the file is committed before the spawn. **An empty result is expressible and informative**: a single row whose `prior-id` is `NONE` and whose concern cell states what was run and what it found is a valid seal. An omitted seal is not.

The comparison group this establishes is deliberate. It is *not* what the convener happened to believe — it is what the convener produces **having read the discipline's own skill**, which is the counterfactual the lens-versus-consultant criterion is about. A list of un-primed intuitions understates the lens arm and inflates the consultant's apparent novelty, which is the direction that flatters the mechanism.

The convener may act on what the pass surfaces — fixing the draft before spawning is the point of running a lens at all, and a fixed defect can no longer be raised, so it correctly counts for neither party. What the convener may **not** do is edit sealed rows afterwards: the file is append-only, and a revision is a visible edit in git history.

### Round 0 — Isolation

The consultant reads the same source materials the authoring agents read, with **no access to their draft**. **The draft is whatever the convening stage is producing; everything upstream of it is a source** — convened at research the draft is `RESEARCH_FINDINGS.md` (sources: task brief, codebase, the researcher's external sources); at architecture it is `SYSTEMS_PLAN.md` (sources add `RESEARCH_FINDINGS.md`); at planning it is `IMPLEMENTATION_PLAN.md` (sources add `SYSTEMS_PLAN.md`). A **sibling `CONSULT_*.md` is off-limits at every stage**. Reading a fixed list rather than the stage-relative one inverts the rule at the research seam, where research findings are the draft and not a source. Sharing the draft at this stage produces **correlation collapse** — the consultant's view anchors on the draft's framing, and the pipeline pays N× the spawn cost for one correlated opinion instead of an independent one. `## Independent Reading` plus an explicit `## Sources Read` list make the isolation checkable from the artifact itself, not merely asserted. **`.ai-state/CONSULT_PRIORS.md` is off-limits too** — it is the convener's own pre-registered list of concerns about the draft the consultant must not see.

### Round 1 — Challenge

The consultant reads the draft and appends `## Challenges`, one `### CH-NN` entry per challenge. **Every entry carries a falsifiable claim and the decision it would change.** A challenge that changes no decision is dropped before it is written — this is the filter against decorative expertise: a discipline offering only observations with nothing at stake is padding the artifact, not exercising standing to object. `## Not Challenged` records what was checked and found sound, so silence is distinguishable from endorsement.

### Round 2 — Disposition

The convener — never the consultant — adjudicates **each challenge individually**, one of `switch-now` / `defer-with-rationale` / `dismiss-with-rationale` (see [disposition-vocabulary.md](disposition-vocabulary.md) — cite the definitions, never redefine the terms). **Never a blended narrative**: a summary verdict spanning several challenges hides which specific claim was actually answered, and an un-adjudicated challenge can disappear inside an averaged paragraph. Disposition and rationale are recorded per-entry, in place, in the same `CONSULT_<discipline>.md` fragment.

**The convener also appends one row to `.ai-state/CONSULT_COSTS.md` for the consult as a whole**, at this same moment — the aggregate subagent token count the harness surfaced at the consult's completion, its model tier and its difficulty class. Ledger rows are per challenge; the cost row is per consult, which is why it lives in a sibling file rather than a twelfth ledger column. Omitting it fails `fitness/tests/test_discipline_registry_invariants.py`, which names the missing `(task-slug, discipline, stage)` triple. Schema: `.ai-state/CONSULT_COSTS.md § Column Definitions`.

**Classification is blind, not the convener's own judgement.** The convener builds a **blind packet** — the sealed prior concerns with their `prior-id`s (no disposition, rationale, or classification), plus, per challenge, its id, claim, decision-at-stake and its full text **with the `Disposition:` and `Rationale:` lines removed** (they are filled before the packet is built). Check every passed field before spawning: a free-text field (e.g. a `decision-at-stake` phrased as a supersession note) can itself disclose a disposition, as td-081 `CH-05` did, so any such field is excluded or flagged rather than passed through. It spawns **one `general-purpose` agent at `opus`**, instructed not to read `.ai-state/CONSULT_*.md` or the consult fragment, to classify each challenge as `novel` or `matched` (+ `prior-id`) against that packet alone, and records the reader's call **verbatim** — one `.ai-state/CONSULT_PRIORS.md § Challenge Classification` row per challenge, carrying the matched row's `prior-id` and the consultant's `**Round-0 HEAD:**` sha as the seal witness. The convener never overrides the reader's call and records no view of its own: the reader's call is the record. A convener that cannot spawn (a pipeline agent without the Agent tool) hands the packet to the orchestrator, which spawns the reader and returns its calls. Which regime produced a row (convener vs. blind reader) is inferred later from its `timestamp` against `.ai-state/CONSULT_PRIORS.md`'s `**Blind classification begins**:` header, never stored per-row. This is the set difference the lens-versus-consultant question needs; without it the question is answered from memory, by the party with an interest in the answer. Omitting it fails `fitness/tests/test_discipline_registry_invariants.py`, which names the unclassified challenge. Schema: `.ai-state/CONSULT_PRIORS.md § Column Definitions`.

### Durable Disposition Homes

Beyond the per-consult `.ai-state/CONSULT_COSTS.md` row and the per-challenge `.ai-state/CONSULT_PRIORS.md` classification (both § Round 2 above), the convener appends one `.ai-state/CONSULT_LEDGER.md` row **per challenge** — the fragment keeps the adjudication next to the claim it answers (sentinel P07 checks this), the ledger is the durable counter.

Every disposition needs a durable home beyond the ephemeral `CONSULT_<discipline>.md` fragment (deleted with `.ai-work/<task-slug>/` at cleanup):

- `switch-now` → becomes an ADR
- `defer-with-rationale` carrying residual risk → becomes a `.ai-state/TECH_DEBT_LEDGER.md` row
- `dismiss-with-rationale` worth remembering → becomes a `wontfix` tombstone

A challenge whose reasoning lives only in the ephemeral fragment is lost at cleanup, and a later agent re-derives the constraint from scratch.

### Round 3 — Reconcile, Then Stop

At most **one** orchestrator-mediated loop-back round per task per discipline, reusing the interface-designer's architecture-challenge loop-back shape verbatim (see § Interface-Designer Shadowing & the Architecture-Challenge Loop above) — only the section name differs (`## Challenges` vs. `## Architecture Challenges`). The orchestrator routes back to the convener; the consultant and convener never message each other directly. Reconciliation is owned by **one party** — the convener — never negotiated between the consultant and convener as peers; the consultant does not get a rebuttal round. Non-convergence after the one loop-back escalates to the user with both positions stated, exactly as the interface-designer loop escalates.

### Termination

A consult is judged complete on **dispositions recorded**, not on the absence of visible disagreement. A consult with zero challenges is not automatically done — it is done only when `## Not Challenged` is populated and every `## Challenges` entry (if any) carries a disposition. A quiet consult with an empty `## Sources Read` or a missing `## Not Challenged` is incomplete, not agreeable.

### `CONSULT_<discipline>.md` Template

```markdown
# Consult — <discipline> (<task-slug>)
**Discipline:** <name>  **Convened by:** <agent|/consult>  **Model:** <alias>  **Round reached:** 0|1|2
## Independent Reading          <!-- Round 0; written with NO access to the draft -->
## Sources Read                 <!-- explicit list; makes isolation checkable -->
## Challenges                   <!-- Round 1; one ### per challenge -->
### CH-01 — <one-line falsifiable claim>
- **Decision it would change:** …
- **Test that would settle it:** …
- **Confidence:** high|med|low — basis
- **Disposition:** switch-now | defer-with-rationale | dismiss-with-rationale   <!-- Round 2, by convener -->
- **Rationale:** …
## Not Challenged                <!-- explicit: what was checked and found sound -->
```

`## Challenges` is deliberately named differently from `## Architecture Challenges` so sentinel P07's existing grep stays unambiguous across artifact types; P07's scope extends to `CONSULT_*.md` with this heading.

<a id="pre-refactor-sub-pipeline--the-verifier-vs-loopback-decision"></a>
## Pre-Refactor Sub-Pipeline & the Verifier-vs-Loopback Decision

When the systems-architect's Phase 2.5 (Pre-Refactor Assessment) emits the outcome `emit-PRE_REFACTOR_PLAN`, it writes `.ai-work/<task-slug>/PRE_REFACTOR_PLAN.md` and the orchestrator routes the work through a **mini-pipeline** before resuming the parent feature plan. This loop is structurally a third feedback mechanism alongside the verifier rework loop and the interface-designer challenge loop — same artifact-presence trigger pattern, same Conversation-Checkpoint surface, same one-pass recursion bound.

### Activation

Triggered when `.ai-work/<task-slug>/PRE_REFACTOR_PLAN.md` exists at the architect's turn-end. The orchestrator detects it the same way it detects `REWORK_MANIFEST.md` (rework loop) and `INTERFACE_DESIGN.md § Architecture Challenges` (interface-designer challenge): a single file-presence + structured-content check. No additional plumbing.

### Same-Worktree Topology

The mini-pipeline runs **inside the parent task's worktree** — no `EnterWorktree` call, no fresh branch. Rationale: the refactor is *for* the parent feature; isolating it across worktrees would duplicate `.ai-state/` reconciliation work for no benefit. The boundary the mini-pipeline preserves is *behavioral*, enforced by characterization tests, not *spatial*, enforced by git tree separation. The verifier rework loop differs (it does spawn a worktree per row) because its work is post-merge cleanup, not in-flight refactor.

### Architect-Side Authoring Procedure

The procedure the systems-architect follows to decide among, and populate, Phase 2.5's four labeled outcomes (`no-refactor` / `fold-into-Prerequisites` / `emit-PRE_REFACTOR_PLAN` / `rescope-and-restart` — the entry test and skip conditions stay resident in `agents/systems-architect.md § Phase 2.5`).

**Classifier (magnitude × independence).** From Phase 2's structural inventory and the feature scope, score the candidate refactor on two axes:

- **Magnitude**: file count + step count + behavioral-preservation risk. Low (≤3 files, single commit, mechanical) → bias toward `fold-into-Prerequisites`. High (4+ files, multi-step, behavioral-preservation contract needed) → bias toward `emit-PRE_REFACTOR_PLAN`.
- **Independence**: can the refactor land cleanly without the feature, with its own characterization tests and verifier-checkable acceptance? High → `emit-PRE_REFACTOR_PLAN` is the right shape. Low (the refactor only makes sense as part of the feature work) → `fold-into-Prerequisites`.

If the candidate refactor is large AND the feature itself feels wrong against the architecture (e.g., the feature wants behavior the architecture has no seam for, and there is no clean refactor that opens one), the answer is `rescope-and-restart` — do not torture a `PRE_REFACTOR_PLAN.md` into existence to disguise an architectural mismatch.

**Tech-debt ledger filter (consumer-only).** Read `.ai-state/TECH_DEBT_LEDGER.md` if it exists. Filter by `location` overlapping the documented refactor scope AND `owner-role ∈ {systems-architect, implementation-planner}` AND `status: open`. When the outcome is `emit-PRE_REFACTOR_PLAN`, flip each matching row's `status` in place `open → in-flight` AT plan-write time (do not wait for the mini-pipeline to start), update its `last-seen` to today's ISO date, append `// in-flight via pre-refactor sub-pipeline <task-slug>` to its `notes`, and LIST the row in `PRE_REFACTOR_PLAN.md § Affected td-NNN rows`. The architect REMAINS a tech-debt-ledger CONSUMER, not a writer — only in-place `status` updates are permitted; never create a new `td-NNN` row from Phase 2.5. Newly-surfaced refactor-worthy debt that has no matching ledger row gets documented in `SYSTEMS_PLAN.md § Codebase Readiness` (existing behavior) and waits for the next verifier or sentinel pass to land it as a row. The four-writer policy in [`tech-debt-ledger.md`](tech-debt-ledger.md) is preserved unchanged. (Resolution lifecycle, `in-flight → resolved`, is covered in § Tech-Debt Ledger Lifecycle below.)

**`PRE_REFACTOR_PLAN.md` 8-section schema** (when `emit-PRE_REFACTOR_PLAN`; required as top-level `##` headings in this fixed order — sentinel `PR01` validates presence and order):

1. **`## Goal`** — one-sentence statement of the refactor's behavior-preserving outcome
2. **`## Behavior Preservation Contract`** — enumerate the behaviors that MUST be preserved across the refactor. Each behavior is the seed of a characterization test the test-engineer writes in the mini-pipeline's first step. Sparse contract → thin safety net → sentinel `PR01`'s substance-over-structure clause flags an empty contract as FAIL.
3. **`## Acceptance Criteria`** — observable, verifier-checkable conditions for the refactor's completion. The verifier sources these instead of `SYSTEMS_PLAN.md § Acceptance Criteria` when invoked in pre-refactor mode.
4. **`## Scope`** — `### In scope` and `### Out of scope` subsections enumerating files / modules / interfaces this refactor touches and the adjacent concerns explicitly excluded. Optional `### Steps` bullets under Scope may hint decomposition for the planner; there is no separate top-level `## Steps` section.
5. **`## Affected td-NNN rows`** — table listing each `td-NNN` row flipped `open → in-flight` at plan-write time (required top-level section even when none apply — state explicitly, e.g. `_No matching open rows._`)
6. **`## Verifier Bypass Criteria`** — a fenced ` ```yaml ... ``` ` block; entries are objects with `id`, `description`, `check` (human-auditable string). Logical AND: all criteria must hold for the orchestrator to recommend bypass. Empty list means "no bypass — always run verifier".
7. **`## Loop-Back Conditions`** — a fenced ` ```yaml ... ``` ` block; entries are objects with `id`, `description`, `check`. Logical OR: any condition true triggers loop-back-to-architect. Empty list means "no loop-back path; verifier always runs".
8. **`## Resolved Tech Debt`** — populated at mini-pipeline completion by the orchestrator (or by the architect on re-entry); restates which `td-NNN` rows transitioned from `in-flight → resolved` with commit refs; becomes input to `scripts/finalize_tech_debt_ledger.py` at merge

Sections 1–7 are populated when the architect writes the artifact; section 8 is populated later.

**Cross-reference (HOW vs WHEN/WHAT).** This phase decides WHEN a pre-refactor sub-pipeline fires and WHAT scope it covers; the HOW of refactoring (incremental, behavior-preserving, characterization-tests-first, post-restructuring re-wiring verification) lives in [`skills/refactoring/SKILL.md`](../../refactoring/SKILL.md). The planner decomposes from `PRE_REFACTOR_PLAN.md § Scope` and `§ Behavior Preservation Contract` and tags steps with `[Phase: Refactoring]` so the refactoring skill's verification checklist flows in unchanged.

### Orchestrator's Mechanical Evaluation

When `PRE_REFACTOR_PLAN.md` is present, the orchestrator reads two structured YAML blocks from the plan:

- `## Verifier Bypass Criteria` — conditions under which the user may accept the refactor without a formal verifier pass (e.g., "all characterization tests pass" + "no new public APIs introduced" + "blast radius ≤ N files"). Each criterion is mechanically evaluable.
- `## Loop-Back Conditions` — conditions under which the orchestrator must route back to the architect rather than forward to the verifier (e.g., "characterization tests revealed a behavior the SYSTEMS_PLAN doesn't account for" + "refactor scope grew beyond Phase 2.5 magnitude estimate"). Each condition is mechanically evaluable.

The parser at `scripts/parse_pre_refactor_yaml.py` (which raises `PreRefactorYamlError` on malformed input — see its accompanying pytest module for the canary contract) handles the mechanical evaluation; the orchestrator surfaces one of three recommendations at the pre-verification Conversation Checkpoint:

1. **`proceed-to-verifier`** — neither bypass nor loop-back triggered; pipeline continues normally.
2. **`bypass-verifier-with-user-ack`** — all bypass criteria met; recommend bypass but require explicit user acknowledgement.
3. **`loop-back-to-architect`** — at least one loop-back condition met; recommend re-entry into the architect in `post-refactor-adaptation` mode.

The recommendation is *advisory* — the user retains final say in every case.

**Presentation.** Surface the three options via `AskUserQuestion` (one option per recommendation) rather than as plain prose. Set each option's `preview` to the mechanical evaluation detail behind it — the bypass criteria that matched, or the loop-back condition that triggered — and order the orchestrator's recommended option first. This gives the user a side-by-side comparison instead of a paragraph to parse before deciding.

### Recursion Bound

The architect's re-entry runs in `post-refactor-adaptation` mode, which is **forbidden from re-running Phase 2.5**. This single contractual restriction (documented in the architect agent's Phase 1 mode-detection and Phase 2.5 mode-gate) bounds the loop at one pass. There is no machinery for arbitrary recursion; the bound is structural.

### Mini-Pipeline Step Conventions

When the orchestrator dispatches the mini-pipeline:

- Steps reuse the existing `[Phase: Refactoring]` tag — **no new tag invented**. The planner-driven `[Phase: Refactoring]` and architect-driven `emit-PRE_REFACTOR_PLAN` are two entry points to the same tag and the same `skills/refactoring/SKILL.md` workflow.
- The first non-trivial step is a `test-engineer`-assigned characterization-tests-first step, sourced from `PRE_REFACTOR_PLAN.md § Behavior Preservation Contract`. Characterization-first is a hard contract — refactoring without first capturing the pre-refactor behavior is forbidden.
- Subsequent steps follow the standard paired BDD/TDD execution pattern.
- Every dispatch, the characterization-tests-first step included, carries its step's heading with the marker; the presence of `PRE_REFACTOR_PLAN.md` alone does not mark a delegation.

### Tech-Debt Ledger Lifecycle

The architect's Phase 2.5 flips matching `td-NNN` rows from `open → in-flight` *at plan-write time* (consumer-only privilege — the four-writer policy is preserved; no writer-set expansion). Upon mini-pipeline completion (verifier PASS, or user accepts a verifier-bypass), the orchestrator (or the re-entered architect in `post-refactor-adaptation` mode) flips the same rows `in-flight → resolved`, populating `resolved-by`. The `scripts/finalize_tech_debt_ledger.py` migration at post-merge moves them to `TECH_DEBT_RESOLVED.md` per the standard lifecycle.

### Conversation Checkpoint Surface

The orchestrator's `verifier-vs-loopback recommendation` is a **named variant** of the pre-verification Conversation Checkpoint (see [Conversation Checkpoints](#conversation-checkpoints) below). The digest carries the mechanical evaluation result plus the criteria that triggered it — the user can override the recommendation in either direction.

### Forward-Only Information Flow

Like the interface-designer challenge loop, this is a single orchestrator-mediated loop-back, not a concurrent-agent messaging primitive. The pre-refactor artifact flows forward (architect → orchestrator → mini-pipeline → verifier-or-loopback); the one loop-back goes through the orchestrator at a checkpoint. The verifier rework loop, the interface-designer challenge loop, and the pre-refactor sub-pipeline loop are the **three structural loop-back patterns** in the otherwise forward-only model — same shape, three contexts.

<a id="conversation-checkpoints"></a>
## Conversation Checkpoints

Operational depth for the **Conversation Checkpoints** summarized in `rules/swe/swe-agent-coordination-protocol.md`. These are the human-in-the-loop half of the Conversation discipline; the agent-side half (`Surface Assumptions`) is in the behavioral contract. The orchestrator owns and runs them — they fire at the seams between subagent spawns, where the orchestrator session is interactive.

### Where the pauses fire

- **Phase boundaries** — `research → architecture`, `architecture → planning`, `planning → implementation`. A wrong assumption is cheapest to unwind at a phase boundary; `/handoff` captures the outgoing window's mechanical state (§0 Preflight, §1 State, §2 Next action, §7 Start here) at each of these seams, leaving the orchestrator's own digest to supply the judgement sections (§3 Decisions & assumptions, §4 Operating constraints from the user, §5 Corrections in force, §6 Do not re-inherit).
- **Load-bearing steps** — a step that took an assumption which is load-bearing and hard to reverse pauses on completion, even mid-phase.
- **Not** intra-phase agent handoffs — `implementer ∥ test-engineer` and `doc-engineer` parallel work are tight loops working as designed; pausing there interrupts them for no gain.

Per-step assumptions are logged quietly in `LEARNINGS.md` (the `## Assumptions & Constraints Taken` section); the *loud pause* is reserved for the points above, so each pause stays meaningful (anti-pause-fatigue).

### The digest

At each pause the orchestrator presents a **curated executive digest** — not a raw dump. It carries only: critical assumptions taken, load-bearing constraints, decisions made, and deviations from the plan. A digest that lists everything gets rubber-stamped; curation is what keeps the pause an inspection rather than a formality.

Digests are **incremental** — each surfaces the delta since the last checkpoint, never a cumulative re-list of assumptions already dispositioned upstream.

Digest shape:

```markdown
## Checkpoint Digest — <phase boundary | pre-verification>

### Critical assumptions taken (delta since last checkpoint)
- **[agent]** <assumption> — load-bearing: <yes/no>; self-challenge: <result>

### Load-bearing constraints
- <constraint, and why it matters>

### Decisions & deviations from the plan
- <decision or deviation>

### To revisit (pre-verification only)
- <load-bearing assumptions offered for multi-select acknowledgement>

### Spec Drift
<!-- Omit this subsection entirely when detect_drift returns no findings — no noise on clean pipelines. -->
- [<severity>] <req>: <rationale> — pointer: <pointer>
```

**Spec Drift rendering protocol (pre-verification only):**

At the pre-verification checkpoint the orchestrator calls:

```python
from scripts.spec_drift import detect_drift
findings = detect_drift(
    scope="in-flight:<task-slug>",
    repo_root=<repo_root>,
    base_sha=<sha_from_TEST_BASELINE_md>,   # falls back to HEAD~1 when absent
)
```

If `findings` is non-empty, render a `### Spec Drift` subsection in the digest with one bullet per finding:

```
[<severity>] <req>: <rationale> — pointer: <pointer>
```

If `findings` is empty, **omit the `### Spec Drift` subsection entirely** — no entry, no heading, no placeholder. Absence of the subsection is the signal for a clean pipeline. This conditional rendering is load-bearing: adding a blank or always-present subsection defeats the noise-reduction goal.

The subsection is **advisory only and never blocks**. The user proceeds to verification or rolls back; the orchestrator does not gate on drift findings.

### The pre-verification checkpoint

Before the orchestrator invokes the `verifier`, it presents the curated digest of the whole pipeline run plus an **acknowledgement of the load-bearing residue** — the load-bearing assumptions not already dispositioned at an earlier checkpoint. The acknowledgement is a single `AskUserQuestion` call with `multiSelect: true` ("which of these do you want to revisit before verification?"), one option per residue item, not one dialog per assumption — the user inspects every major item but in one interaction. Set each option's `preview` to the assumption text, why it's load-bearing, and its self-challenge result from `LEARNINGS.md`, so the user compares all residue items side-by-side instead of re-reading the digest prose. `/handoff` captures the outgoing window's mechanical state (§0 Preflight, §1 State, §2 Next action, §7 Start here) ahead of this pause; the orchestrator's own digest above supplies the judgement sections (§3 Decisions & assumptions, §4 Operating constraints from the user, §5 Corrections in force, §6 Do not re-inherit) the residue acknowledgement draws on.

The user then either:

- **proceeds** to verification, or
- **rolls back** — the orchestrator re-invokes a specific upstream agent (`systems-architect` for a design fix, `implementation-planner` for a plan fix, `implementer` + `test-engineer` for an implementation fix) per what needs modifying. This runs with the pipeline still in flight — it is **not** a rework worktree and **not** the verifier rework loop.

Two rollback paths bracket the verifier by design: the pre-verification checkpoint (user-driven, before verification) and the verifier rework loop (verifier-driven, after — the automated backstop for whatever the user did not catch). The pre-verification checkpoint catches what the verifier structurally cannot: the verifier checks the build against the plan's acceptance criteria, so a plan that drifted from intent passes verification; only a human intent-level inspect catches plan-level drift.

**Two things go stale after the last code commit.** Decision drafts and the design target describe the build as of the commit they were written at, and every late fix moves it: re-read both after the last code commit, before the digest. And a checkpoint on one operating system is not CI: before the head is called verified it runs on Linux (a container run, if the user allows Docker) or its CI is read after the merge, and the verification report says which (a fixture holding a macOS-resolved `/private/var/...` path passed locally and failed on Linux CI).

**In-place rework rounds are bounded.** After a verifier FAIL the orchestrator may fix in place and re-verify at most twice. A fix made for a verifier's finding needs a verifier too: re-verify the fixed head with a fresh verifier run, never on the fixer's own check, since fixes carry a worse defect rate than features and no one else reviews the orchestrator's own. A third FAIL on the same pipeline routes through `REWORK_MANIFEST.md` to rework worktrees, where the architect looks first: two in-place rounds that did not converge mean the defect is structural rather than local, and a third patch in the same window is where the orchestrator's own unreviewed fixes have shipped defects.

### The pre-mortem gate (planning → implementation boundary)

The **pre-mortem gate** is a named Conversation Checkpoint variant that fires at the `planning → implementation` boundary, always-on for Standard and Full tiers. It is the failure-imagination complement to the pre-verification checkpoint's residue-acknowledgement.

**Prompt template** (the orchestrator poses this to the user after the plan is reviewed and before spawning the first implementer step):

> *Assume this shipped and caused an incident — why?*

The user's responses are failure modes. They are not bugs in the plan; they are plausible failure futures the plan does not yet guard against. Recording them forces the implementation phase to carry those risks explicitly.

**Recording location**: `WIP.md` under a `## Pre-Mortem` section (add it after the `## Blockers` section). Each failure mode is one bullet: `- [failure-mode description] — mitigation: [what the plan does or should do]`. If a failure mode has no current mitigation, flag it as an open risk for the implementer.

**Gate pass condition**: the orchestrator may proceed to implementation when either (a) the user confirms no failure modes surfaced, or (b) all surfaced failure modes have been recorded in `WIP.md` and either mitigated in the plan or explicitly accepted as known risks.

**Relationship to pre-verification checkpoint**: the pre-mortem gate runs before implementation (looking forward at risk); the pre-verification checkpoint runs before verification (looking backward at residue). They are complementary checkpoints at opposite seams of the implementation phase. See the parent rule `rules/swe/swe-agent-coordination-protocol.md § Conversation Checkpoints` for the named-variant definition.

### Tier scaling

Direct and Lightweight tiers have no phases. The discipline collapses to the intake `Surface Assumptions` ritual plus a **pre-commit digest** — the existing commit-approval gate, enriched with the assumptions and constraints taken so the user is aware before approving the commit. With no task directory, the session's task list holds the follow-ups; the same follow-up flow runs before the close, and the closing digest names each outcome.

### Automated mode

Interactive (pauses on) is the default. When the user **explicitly** requests an automated run, the pauses are suppressed — but assumption capture and digest composition are **retained**: the digest is written as a post-hoc record for review instead of presented as a live pause. The loop degrades to a record; it is not deleted. Automated and Ralph-lite are execution modes orthogonal to the Direct/Lightweight/Standard/Full tier.

## Doc-Engineer Parallel Execution

When the planner assigns a doc step to a parallel group, the doc-engineer runs concurrently with the implementer and test-engineer on **disjoint file sets**: documentation files (READMEs, catalogs, architecture guides) vs production code vs test code.

### Parallel Group Composition

- A parallel group can have up to three concurrent agents: implementer + test-engineer + doc-engineer.
- All three write to fragment files (`WIP_<agent-type>.md`, `LEARNINGS_<agent-type>.md`) to avoid document collisions.
- File disjointness is verified by the planner before spawning: the doc-engineer's declared files must not overlap with the implementer's or test-engineer's.

### When a Doc Step Is Assigned

The planner assigns a doc step to a parallel group only when the group's work produces a documentation impact:

- Files are added, removed, or renamed (README or catalog entries need updating).
- New public APIs or interfaces are introduced (reference docs need updating).
- Module structure changes (architecture guide needs updating).
- Cross-cutting conventions change (CLAUDE.md or rule updates may be required — though these typically route through the context-engineer, not the doc-engineer).

Doc steps are **not** assigned 1:1 with every implementation step. Most implementation steps do not warrant a parallel doc step.

### Checkpoint Mode vs Parallel Mode

The doc-engineer operates in two modes:

- **Checkpoint mode**: runs after planning, after implementation, after refactoring — when the planner did not assign a parallel doc step. This is the default for most pipelines.
- **Parallel mode**: runs concurrently with the implementer and test-engineer inside an implementation batch, as described above.

Both modes are compatible — a pipeline may use checkpoint mode for most steps and parallel mode for a single high-impact step that adds new modules and public APIs.

For the full doc-engineer engagement table (stage → role → trigger), see [agent-pipeline-details.md#doc-engineer-pipeline-engagement](agent-pipeline-details.md#doc-engineer-pipeline-engagement).

<a id="parallel-execution-fragments"></a>
## Parallel Execution Fragment Files

When agents run concurrently within a pipeline (e.g., independent test/implementation pairs overlapping on disjoint file sets, or a batched-improvement group -- within one pair the test step always runs first), each concurrent agent writes to a scoped fragment file instead of the canonical document. All fragments live in the same task-scoped directory as the canonical.

### Canonical vs Fragment Pattern

| Canonical | Fragment Pattern | Example (in `.ai-work/auth-flow/`) |
|-----------|-----------------|---------|
| `WIP.md` | `WIP_<agent-type>.md` | `WIP_implementer.md`, `WIP_test-engineer.md`, `WIP_doc-engineer.md` |
| `LEARNINGS.md` | `LEARNINGS_<agent-type>.md` | `LEARNINGS_implementer.md`, `LEARNINGS_doc-engineer.md` |

Agent types use the names from the coordination protocol (`implementer`, `test-engineer`, `doc-engineer`, `cicd-engineer`, etc.).

**Same-role collision.** Two concurrent spawns of one role would write the same fragment name. Give the second a distinct suffix (`TEST_RESULTS_implementer_b.md`) and fold each fragment as its spawn returns.

### Single-Writer Documents

Single-writer documents are **not** subject to fragment patterns — they live directly in `.ai-work/<task-slug>/` and are written by exactly one agent type:

- `SYSTEMS_PLAN.md` (systems-architect)
- `IMPLEMENTATION_PLAN.md` (implementation-planner)
- `CONTEXT_REVIEW.md` (context-engineer only; cumulative with stage-delimited sections — see [Context-Engineer Shadowing](#context-engineer-shadowing))
- `VERIFICATION_REPORT.md` (verifier)
- `RESEARCH_FINDINGS.md` (researcher)

### Merger Responsibility

The supervising agent merges fragment files into canonical documents within the same task-scoped directory after all concurrent agents complete:

- **Planner-supervised batches** (paired implementer + test-engineer steps, batched improvements): the implementation-planner merges the fragments at the end of the batch.
- **Main-agent-supervised direct spawns** (e.g., intra-stage parallel researchers or context-engineers): the main agent merges at batch end.

Fragment files are deleted after a successful merge. For the full per-document-type merge schemas and invariants (WIP, LEARNINGS reconciliation), see [agent-pipeline-details.md#semantic-document-reconciliation](agent-pipeline-details.md#semantic-document-reconciliation). That reference covers:

- `WIP.md` schema, fragment structure, and merge procedure (including batch status and progress checklist updates).
- `LEARNINGS.md` topic-section merge with attribution preservation and deduplication policy.
- Post-merge invariants for each document type.

## Coordination Pipeline Diagram

This is the canonical ASCII depiction of the Praxion agent coordination pipeline. Extracted from the `swe-agent-coordination-protocol` rule to reduce always-loaded context while keeping the diagram on-demand for readers who want it.

```text
promethean --> researcher ---------> systems-architect --> test-engineer ------> systems-architect --> implementation-planner --+--> implementer    --+--> verifier
              + context-engineer     + context-engineer    (acceptance-design)   + context-engineer    |                        |                     |
                (shadow)               (shadow)            opus, RED tests       + interface-designer  |                       +--> test-engineer  --+
                                     [Mode: spec]                                [Mode: feature]       |                        |
                                                                                                       |                       +--> doc-engineer   --+
                                                                                                       |                            (when assigned)
                                                                                                       |
                                                                                                       +--> [Phase 2.5 emits PRE_REFACTOR_PLAN.md]
                                                                                                            |  same-worktree mini-pipeline:
                                                                                                            +--> test-engineer (characterization-first) --> implementer --> orchestrator-mediated verifier-vs-loopback
                                                                                                                                                                             (one-pass; re-entry via post-refactor-adaptation mode)
                                                                                                                 sentinel (independent audit)
```

**Reading the diagram:**

- Left-to-right arrows are pipeline handoffs via shared documents in `.ai-work/<task-slug>/`
- `+ context-engineer (shadow)` indicates the context-engineer runs in parallel with that stage, appending to `CONTEXT_REVIEW.md`
- The first `systems-architect` is the **spec phase** (`Mode: spec`), the `test-engineer` after it is **acceptance design** (`Mode: acceptance-design`, `opus`), and the second `systems-architect` is the **design phase** (`Mode: feature`, a resume of the first). No design text exists while acceptance design runs; see [Acceptance-Design Stage](#acceptance-design-stage). Skipped at Direct, Lightweight and Spike tiers, and through the skipped form of `ACCEPTANCE_TESTS.md` when the stage does not apply
- `sentinel (independent audit)` is not part of the pipeline chain — it is a standalone read-only auditor invokable at any time
- The parallel-implementer / test-engineer / doc-engineer group operates on disjoint file sets per BDD/TDD execution rules
- The pre-refactor sub-pipeline branch (rooted at the architect's Phase 2.5) runs in the same worktree and rejoins the main flow at the verifier-or-loopback decision; deep-dive in [Pre-Refactor Sub-Pipeline & the Verifier-vs-Loopback Decision](#pre-refactor-sub-pipeline--the-verifier-vs-loopback-decision)

## Pipeline Completion Checklist

After the verifier reports and before cleaning up `.ai-work/<task-slug>/`:

1. Merge `LEARNINGS.md` into permanent locations (CLAUDE.md, ADRs, memory) per the [End of Feature workflow](document-templates.md#end-of-feature).
2. Append a calibration row to `.ai-state/calibration_log.md` (all tiers — keeps CA01/CA02 analysis unbiased; required per `rules/swe/swe-agent-coordination-protocol.md § Process Calibration`).
3. Verify `check_calibration_coverage.py` exits 0 (or append a calibration row to `.ai-state/calibration_log.md` if under-covered).
4. Delete `.ai-work/<task-slug>/` once all durable state has reached its permanent home.

# Feature Decomposition Guide

Techniques for breaking down complex features into incremental steps, handling unknowns, and avoiding common planning mistakes. Reference material for the [Software Planning](../SKILL.md) skill.

## Breaking Down Complex Features

### Start with the Goal

**Bad**: "Improve user authentication"
**Good**: "Add OAuth2 login alongside existing email/password authentication"

### Identify Acceptance Criteria

What does "done" look like?

- [ ] Users can log in with Google OAuth2
- [ ] Existing email/password login still works
- [ ] User accounts are linked correctly
- [ ] Error states are handled gracefully

### Decompose into Steps

Ask: "What's the smallest change that moves toward the goal?"

Before listing feature steps, check for **phase signals** -- does the current codebase need preparatory work (refactoring, migration, etc.) before the feature can be built cleanly? If yes, prepend a [phase delegation](../SKILL.md#phase-delegations) to the step list.

**Example breakdown:**

1. Add OAuth2 library dependency
2. Create OAuth2 configuration module
3. Implement OAuth2 callback handler
4. Add user account linking logic
5. Update login UI to show OAuth2 option
6. Add error handling for OAuth2 failures
7. Test integration with Google OAuth2

Each step is one commit, leaves system working.

When a step changes or repurposes a key a script emits, or relocates a named section, enumerate its consumers with a grep that has **no include filter**, across `skills/ agents/ rules/ docs/` and `scripts/ codex/ hooks/ fitness/`. Skills and agents read JSON payloads by key name in prose, and no test executes them; code that parses by document shape (a table found after a heading) never mentions the anchor you search for, so grep for the parsing helpers too. Give a new meaning a new key rather than reusing an old name, and when an agent is told to use a tool, its `tools:` frontmatter is part of the consumer set.

When a step gives a shared resolver or helper a new consumer, grep every call site of that resolver first. A caller that already holds the value the resolver would work out (the step-loop driver's base ref, for one) must pass it to every consumer it calls; a consumer left to derive its own can disagree with its caller.

In a step's `Files:` name each path, or a whole tree by its bare directory path (`docs/diagrams`, no trailing slash, no `*`). The step-loop driver commits literal paths, so a glob there stops the loop with `files-glob` rather than matching anything.

### Validate Step Size

For each step, ask:

- Can I describe this in one sentence? (yes)
- Can I do this in one session? (yes)
- Will the system still work after? (yes)
- Is it obvious when I'm done? (yes)

If any answer is "no", break it down further.

### Shared Contracts Before Parallel Lanes

Disjoint files are not disjoint knowledge. When steps that will run in parallel depend on one shared contract (a regex, a row schema, an enum, a file format, a flag set), each lane otherwise encodes its own reading of it, and the disagreement surfaces only at the integration checkpoint.

Give the contract its own step, ordered before the split: it defines the contract once (a constant, a type or a schema file) and pins it with unit tests that fail on any other reading. Each lane then lists it in its `**Read-only**:` field as `contract: <path>::<symbol>, pinned by <test node>`, and uses it, runs those tests and never edits it.

**Golden bad-case** (the planner must flag it): two steps in one `[parallel-group]` whose `Implementation` fields each describe the same pattern, schema or format, for example both "parse the task slug from the prompt", with no earlier step that owns it.

## Handling Unknowns

### Spike Steps

For exploratory work, add spike steps:

```markdown
### Step 2: Spike - Investigate OAuth2 library options

**Implementation**: Research and test 2-3 OAuth2 libraries
**Done when**: Decision made and documented in LEARNINGS.md
**Timebox**: 1 hour max
```

**Spike characteristics:**

- Timeboxed exploration
- May not result in production code
- Must produce a decision
- Document findings in LEARNINGS.md

After a spike, update the plan: document findings in LEARNINGS.md, propose plan changes, get approval, then continue.

<a id="step-risk-tagging"></a>
## Step Risk Tagging

The planner annotates steps with risk signals so the plan alone decides which steps an intra-step pair-review covers. This annotation is part of step decomposition (Phase 3–4 of the implementation-planner process).

### `tier: H` — High-complexity step

Add `tier: H` to a step when the change is cross-cutting, high-complexity, or architecturally load-bearing:

| Signal | Example |
|--------|---------|
| Touches 4+ files across package boundaries | Core abstraction shared by many consumers |
| Refactors or replaces a central interface | Auth session handler, configuration loader |
| Architect flagged the step as high-risk in `SYSTEMS_PLAN.md § Risk Assessment` | Migration, permission model change |
| Implementer was routed to `tier: H` override in `agent-model-routing.md` | Cross-codebase refactor |

```markdown
### Step N: [Cross-cutting refactor description]

tier: H
**Implementation**: ...
**Files**: ...
**Done when**: ...
```

The `tier: H` annotation is already used by `agent-model-routing.md` to route the implementer to `opus`. The intra-step pair-review feature additionally reviews every step carrying this tag, unless it carries `review: off`.

### `review: force` and `review: off`

Planner annotations — `review: off` wins over `tier: H`; mark `review: force` on every step an Uncertainty Flag below 7 or a one-way door bears on:

```markdown
**review**: force   # review this step
**review**: off     # do not review this step, even with `tier: H`
```

When to use `force`: the planner judges the step risky independent of signals (e.g., a simple-looking step that changes a critical invariant).

When to use `off`: the planner judges the step safe despite signals (e.g., a `tier: H` step whose diff is mechanical and already verified by a paired test).

Full procedure and composition table: [`intra-step-review.md`](intra-step-review.md).

### `mutation: on` / `mutation: off` — per-step mutation sensor

Leave `mutation: off`, with the reason in the step, when the step's test file starts real subprocesses in its tests: mutmut runs that file once per mutant and exhausts the process table (`os.fork` fails with errno 35), so the sensor cannot finish and the step blocks; its forced review reads the change instead (observed 2026-11-18).

Add `mutation: on` to a step when its production change is exactly the shape a passing-but-empty test would hide: any RISKY step (`tier: H`, one-way-door, or `review: force`), plus any step whose `Files:` wrap a function that performs a world read — a subprocess call, a git operation, a filesystem read, a network call, an environment-variable read, or a clock read. These are the functions where a test can assert the right shape on a stubbed return and still pass with the real read silently deleted; the sensor exists to catch exactly that gap.

```markdown
### Step N: [description]

**Implementation**: ...
**Files**: ...
mutation: on
**Done when**: ...
```

Precedence mirrors `review: force`/`review: off` exactly: the planner field decides, and — unlike `review:` — no other input triggers it in this tag's first version, so an absent field always means off. The tag costs nothing when absent: no invocation, no line, no reader action. When present, the step's canonical `TEST_RESULTS.md` writer runs `scripts/mutation_sensor.py` against the step's targets and tests and copies its stdout `Mutation:` line verbatim into the step's section (see [`agent-pipeline-details.md § TEST_RESULTS.md Reconciliation`](agent-pipeline-details.md#test_resultsmd-reconciliation) for the line's two shapes and placement). A tagged step completes only on a `survivors=` reading or the declared `not-flat-layout` refusal: a missing or unreadable `Mutation:` line, or any other refusal, blocks the step until the sensor is restored and re-run, or the plan drops the tag with a recorded reason. A src-layout pocket such as `eval/` always hits `not-flat-layout`, so on a step whose files live there either keep the tag and copy the refusal line exactly, parenthesised detail included (a refusal without its detail reads as unreadable and blocks the attempt), or drop the tag with the reason. A hook script whose tests run it as a subprocess from another working directory refuses `run-failed` the same way, so tag the in-process logic the hook calls, not the hook (the sensor's docstring gives the reason). State a survivor criterion as an argument per survivor (equivalent mutant or environment-dependent), never as an integer: the count depends on the filesystem (7 on case-insensitive APFS, 3 on a case-sensitive one). "Equivalent by reading the code" does not hold for a function that reads the world: its behavior depends on what the read returns, which the source does not show. Keep the sensor's mutant list for the step and judge each survivor in such a function one by one, by a test through the real read or a written argument that names it.

**Reversal trigger**: if two consecutive Standard/Full pipelines complete with zero steps tagged `mutation: on`, convert the tag to automatic detection (mirroring `tier: H`'s detection table) rather than leaving it a planner-only opt-in the ecosystem never exercises.

| Value | Effect |
|-------|--------|
| `mutation: on` | Canonical writer runs the sensor and copies its line into `TEST_RESULTS.md`; the step completes only on a `survivors=` reading or the `not-flat-layout` refusal, otherwise it is blocked |
| `mutation: off` | Equivalent to omitting the field — no invocation |
| *(omit field)* | No invocation, no line — the default |

## Anti-Patterns

**Don't:** Commit without approval -- always wait for explicit "yes" before committing

**Don't:** Let steps span multiple commits -- break down further until one step = one commit

**Don't:** Use vague "done when" criteria -- "when it works" is not specific enough. Be concrete: "When users can log in with Google and existing tests pass"

**Don't:** Let WIP.md become stale -- update immediately when reality changes

**Don't:** Wait until end to capture learnings -- add to LEARNINGS.md as discoveries occur

**Don't:** Change plans silently -- all plan changes require discussion and approval

**Don't:** Keep planning docs after feature complete -- delete them; knowledge is now in permanent locations

**Don't:** Skip tests for complex logic -- critical and complex components need tests; don't defer testing indefinitely

**Don't:** Build every piece and wire none -- at the planning checkpoint ask of each built piece what calls it on the path the user will run. A plan once built every piece of a paid run and wired none; a second architect found it twenty-two steps in, and it cost a re-tier

**Don't:** Size a step's reach from the plan's own list of standing tests -- the whole suite says what a step re-pins, and one plan's list fell short in five of eight steps. Search for what it missed, by kind: unit tests that pin the defect being repaired; a byte-pinned prompt fixture; a table that must hold a case for every member of a union; a test stand-in that lacks a field the new code reads; a guide that must name every module of a glob. For a step that moves shipped text or a frozen digest, apply the change on a scratch copy and run the whole acceptance directory and the derived scope before the plan names the files and tests the step touches: one plan counted two digests to re-pin and the applied move turned twenty-seven acceptance tests red. A step block may also tell the implementer to search first and stop at once on a pinned test outside its files, which makes a miss cheap, but one implementer saw the file and built anyway: the planner's search is the fix that holds

**Don't:** Plan a live run of a hook- or configuration-writing verb (`praxion-project apply|upgrade|remove`, `install.sh`, the hook installer) in the pipeline's worktree: its git directory is shared. Use a throwaway clone with its own git directory under a scratch `HOME`

**Don't:** Leave a new module's or a new closed-set member's registration sites out of the step that adds it -- the guide that names every module, the import allowlist, the test that counts the set's members and the table that lists them all move with the addition, so they belong in that step's `Files:`. One plan that added a module and a stop cause left four such sites out; the implementer had to edit them to turn the gate green, and the step-loop driver, which commits only declared paths, left them uncommitted for the orchestrator to commit by hand

## Claude Code Usage

When using this skill with Claude Code specifically:

- The **development crew** (`researcher` -> `systems-architect` -> `implementation-planner`) splits the planning workflow into focused phases. The `implementation-planner` agent uses this skill directly -- it owns step decomposition, document creation (`IMPLEMENTATION_PLAN.md`, `WIP.md`, `LEARNINGS.md`), and execution supervision.
- The **`researcher` agent** gathers codebase and external information into `RESEARCH_FINDINGS.md`.
- The **`systems-architect` agent** produces `SYSTEMS_PLAN.md` (Goal, Criteria, Architecture, Risks).
- The **`implementation-planner` agent** produces `IMPLEMENTATION_PLAN.md` with incremental steps and maintains `WIP.md` and `LEARNINGS.md`.
- For **manual planning** without agents, use `Write` and `Edit` tools to create and maintain IMPLEMENTATION_PLAN.md, WIP.md, and LEARNINGS.md directly.
- For simple multi-step tasks that don't warrant three-document planning, use `TaskCreate`/`TaskUpdate`/`TaskList` to track micro-tasks within a session.
- Both approaches can coexist: task tools track current session's micro-tasks while IMPLEMENTATION_PLAN.md tracks overall feature steps.

| Use the agent crew when: | Use manual planning when: | Use Task Tools when: |
|--------------------------|---------------------------|----------------------|
| New feature or architectural change | Iterative plan refinement | Single-session task |
| Need codebase analysis first | Plan already exists | Simple checklist |
| Starting from scratch | Adjusting existing steps | Independent tasks |
| Complex scope requiring risk assessment | User wants direct control | Clear requirements |
| Trade-off analysis needed | Minor plan adjustments | No plan needed |
| Supervising execution against a plan | -- | -- |

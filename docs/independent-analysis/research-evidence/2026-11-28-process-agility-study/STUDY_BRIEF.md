# Process-agility study — shared brief for study agents
Sanitized extract of the study prompt (sections 1, 2, 4, 5, 8, 9, verbatim). Section 6 (the prior orchestrator's hypotheses) is **deliberately withheld** from every study agent to keep the evidence and the lenses independent: do not look for it, and do not open `tmp/process-agility-study-prompt.md`. Sections 3, 7 and 10 concern orchestration and are handled by the orchestrator.
## 1. What I want, in my words

> "we've made this effort to implement a better onboarding system and for a task like this, that is relatively not very
> complicated, a process of 95 steps was designed. [...] I find the process very 'conservative' and not very agile
> (although maybe I'm wrong). [...] check if we already have some lightweight option that we could have used by being
> more explicit or, if not, we can make the process more agile. also I'd like you to review if in the processes that
> involve specs with acceptance criteria, there's a way of creating the acceptance criteria test in parallel with the
> implementation design and the implementation, if the last common point was the system architect."

> "by agile I mean mostly the amount of ceremony and artifacts, which translates in more steps and interruptions and
> wall-clock time to a merge. but maybe this is how it has to be for a large scope if we want to achieve the best quality
> [...] but you tell me if you can see some improvement in the process without reducing the final quality"

> "I don't want to give up anything that compromises the quality or lowers the process to a point that gets corrupted. I
> just want to have the best compromise to improve the performance"

> "don't worry about the tokens or resource limitation for having the best study"

So the question is not "how do we cut steps". It is: where did the ceremony go, what did each part buy in quality, and
which changes keep or raise the final quality while cutting steps, interruptions and wall-clock to a merge. If the
evidence says the process was proportionate for that scope, say so plainly and give me the marginal gains. I do not want
a redesign for its own sake.

## 2. Non-negotiables

- Read `~/.claude/projects/-Users-fperez-dev-praxion/memory/user_standing_policy.md` first; it governs this session.
- **Quality is the constraint, not a variable.** Every proposal names the quality mechanisms it touches and shows, with
  evidence, that detection power is kept or moved earlier. A proposal that trades detection for speed is rejected, or
  reported as such and never ranked as a recommendation.
- `dec-378`: a simplification needs a measured cost and an executable guard. And never cut to hit a number: a trim is a
  move (memory `feedback_no_reduction_for_its_own_sake.md`).
- Do not re-litigate a settled decision without new evidence. For each governing ADR, read its Considered Options,
  Disconfirmation and reversal trigger, and argue with this study's evidence against them.
- This session **studies and proposes; it implements nothing.** It changes no rule, agent, skill, script, hook or
  workflow. Its outputs are the ones in §7.
- Safety: no writing verb (`praxion-project apply|upgrade|remove`, `install.sh`, `install_git_hooks.py`) against a real
  checkout or home. No billed run (eval sessions, any `claude` command, `measure_startup_payload.py`,
  `check_agent_routing.py`) without a run card and my go at that moment.
- Transcripts are large and may hold sensitive text. Process them with scripts that extract structured fields
  (timestamps, tool names, agent ids, durations, token usage, exit codes, commit hashes). Never print raw message bodies
  wholesale, and never print a credential.
- **n = 1.** project-lifecycle is one pipeline. Before generalising, set it against the prior Standard/Full pipelines
  since `dec-409` (calibration-log rows, archived specs, their transcripts). Load `applied-statistics` before claiming
  an effect.

## 4. The evidence that exists

The pipeline's `.ai-work/project-lifecycle/` was deleted at close-out on 2026-11-28. What survives:

- **Session transcript:** `~/.claude/projects/-Users-fperez-dev-praxion/8ada7759-4206-4364-8749-49b97baa0db0.jsonl`
  (44 MB, 2026-11-24T06:05Z to 2026-11-28T21:58Z, eight compactions; it covers the pipeline from the review onward).
  Beside it, `8ada7759-4206-4364-8749-49b97baa0db0/subagents/` holds this session's 410 agent transcripts, and
  `tool-results/` holds large tool outputs. The plan, WIP and step texts can be rebuilt from the Reads and spawn
  prompts in them.
- **Git:**
  - Pre-loop phases: `239ef4e6` (review calibration, 11-24 08:20 local), `a48500d2` (acceptance tests, 18:57),
    `85412b78` (Spec Question answers), `c2d37f10` (consult priors), `bd83d983` (design decisions, 19:28),
    `e2d0d8ab` (plan component list, 20:47; the step loop's base).
  - Loop: `e2d0d8ab..0d9ebe73^1`, 186 commits from 11-24 21:19 to 11-28 10:49. Trailers: `Step N of project-lifecycle,
    attempt k`, `Result: pass=… by=step-loop`, `Step-Loop-Request:`.
  - Merge and finalize: `0d9ebe73` (merge), `a2b98133` (finalize).
  - Post-merge CI fixes: `388e5a41`, `7d9eb7df`, `7d6b9180`.
  - Release: `v0.70.0` (`51436416`).
- **Persistent records:**
  - `.ai-state/specs/SPEC_project-lifecycle_2026-11-28.md`: 40 REQs, FC-01..08, SQ-01..35, traceability matrix,
    lessons.
  - The 2026-11-28 project-lifecycle row and the release-gate row in `.ai-state/calibration_log.md`.
  - Decisions `dec-527`..`dec-536`; ledger rows `td-696`..`td-712`.
  - `.ai-state/observations.jsonl` (local raw log; about 680 lines name project-lifecycle) and
    `observations_summary.jsonl`.
- **CI runs:**
  - 46180927417: red, a fixture commit was gated on a runner with no plugin registry.
  - 46183385687 and 46185997502: shard overruns.
  - 46189133371: green.
  - None on the branch before the merge, because the branch was never pushed.
- **Memory:** `project_lifecycle_pipeline.md`, holding the orchestrator's lessons and incidents.
- **The process itself:**
  - Protocol: `rules/swe/swe-agent-coordination-protocol.md`.
  - `skills/software-planning/references/`: `coordination-details.md`, especially the Acceptance-Design Stage;
    `tier-templates.md`, `artifact-inventory.md`, `agent-pipeline-details.md`, `intra-step-review.md`,
    `tech-debt-ledger.md`.
  - Step loop: `skills/step-loop/SKILL.md`, `scripts/step_loop.py`, `scripts/spawn_count.py`,
    `scripts/resolve_test_scope.py`.
  - Methodology: `skills/spec-driven-development/`, `skills/testing-strategy/`,
    `claude/canonical-blocks/hackathon-mode.md`; the agent definitions in `agents/`.
- **Governing decisions** (read their Considered Options and Disconfirmation):
  - Acceptance design: `dec-409` places it between the spec and design phases. It weighed "parallel with design after a
    spec freeze" and set falsifiers and a reversal trigger. Its parent is `dec-408`.
  - Simplification bar: `dec-378`.
  - Spawn and iteration budgets: `dec-394`, `dec-412`, `dec-413`, `dec-429`.
  - Step loop, gates and checkpoints: `dec-427`, `dec-428`, `dec-432`, `dec-434`, `dec-437`, `dec-467`, `dec-475`,
    `dec-509`, `dec-517`, `dec-523`.
  - Light review: `dec-430`. Follow-ups: `dec-511`. Handoff: `dec-387`, `dec-464`. Integration checkpoint: `dec-084`.
  - Hackathon mode: `dec-189`, `dec-190`, `dec-341`. Tier vs execution mode: `dec-262`. Intake: `dec-235`, `dec-249`.
  - Find the rest by tag in `.ai-state/decisions/DECISIONS_INDEX.md`: process-economy, step-loop, acceptance, tier.
- **Prior programme:** the process-economy programme report, linked from memory
  `reference_process_economy_programme_report.md` (read it with the Artifact tool), and the `LEARNINGS.md` files of
  earlier process pipelines under `.ai-work/_harvest*/` (step-loop-driver, per-step-gate, lean-spawn-pilot,
  acceptance-independence, process-economy-*). Do not re-propose what they rejected without new evidence.

## 5. Method

### Phase 1: the evidence base

One agent, scripted. It writes `EVIDENCE.md` plus machine-readable tables under `.ai-work/process-agility-study/`.

1. **Phases.** Intake and review, research, spec, acceptance design, the Spec Question round, consult, design, planning,
   pre-mortem, the step loop (per milestone), checkpoints, verification, rework, close-out, merge, post-merge CI,
   release. For each phase give the wall-clock, split into agent-active time, test and gate run time, time waiting on
   me, and idle time (nights, gaps).
2. **Steps.** For each step: attempts, gate duration and its test pockets, outcome, stop causes (`gate-running`,
   `not-driven`, `human-verdict`, conflict, blocked), review cycles, lines and files changed.
3. **Counts.**
   - Spawns, charged and as loop iterations.
   - Tokens per agent role, where the transcripts carry usage.
   - Compactions.
   - My touchpoints: each question asked, each message of mine that decided something, and each stop that waited on
     me. Classify each as a decision of substance or a process-induced stop.
4. **Artifacts.** Every pipeline artifact produced: count, size and writes. Was each one read later, by whom, and did
   that reading change an outcome?
5. **Quality map.** For every defect or deviation caught, record:
   - the mechanism that caught it: step gate, light review, acceptance test, checkpoint, verifier, rework, CI, or me;
   - the step that introduced it and the step that caught it.

   Then record every escape: the post-merge CI failures, and ledger rows filed after the merge.
6. **Incidents.** The environment-safety incidents and what each cost: shared hooks rewritten, sidecars in the real
   home, host tools reached.
7. **Baseline.** The same headline metrics for the prior Standard/Full pipelines since `dec-409`: steps per REQ,
   iterations per step, spawns against budget, Spec Questions, rework rows, wall-clock. They show whether
   project-lifecycle is typical or an outlier.

Every number carries how it was computed, so the report can be audited.

### Phase 2: independent lenses

Run the lenses in parallel. Each reads `EVIDENCE.md` and the process definitions, and **never another lens's output nor
§6.** Load `multi-perspective-analysis` for independence and calibrated confidence, and `evidence-appraisal` for any
imported claim.

- **Flow lens.**
  - A value-stream map of the pipeline, and the constraint on it (theory of constraints).
  - Batch size and queueing at gates (Reinertsen's product-development flow).
  - Small batches and frequent integration: the DORA research says smaller batches improve stability and speed
    together; appraise that claim before leaning on it.
- **Verification-economics lens.**
  - What each verification mechanism costs and what it catches; step granularity and where gates sit.
  - Acceptance-test architecture: the four-layer model, specification by example, and `dec-409` with the parallel
    question.
  - CI on the branch; the suite's cost (whole-suite-in-a-test tests, shard balance, `td-712`); hermetic test
    environments.
- **Process-governance lens.**
  - Tier and scope: was Full right, should the scope have been sliced into releasable increments, and is a
    "large scope, light ceremony" configuration missing?
  - The lighter paths that already exist: tier override, the hackathon spine (can one task use it in Praxion's own
    checkout?), Ralph-lite, automated mode, documented stage skips.
  - Record ceremony: what could be generated, validated at write time, merged, or dropped as unconsumed.
  - My touchpoints.

Each lens answers the questions in §9 that fall in its area and writes proposals in the §8 template.

### Phase 3: synthesis and adversarial review

Reconcile the lenses into one ranked list, done by the orchestrator or one synthesis agent. Then a separate adversary,
verifier-style or a `discipline-consultant`, attacks the top proposals: "assume we adopted this and quality dropped six
months later — how?" Keep only the proposals that survive, recording each attack and its answer. Compare with §6 only at
this point.

### Phase 4: the acceptance-design question, decided on evidence

1. Evaluate `dec-409`'s falsifiers on project-lifecycle and the prior pipelines.
   - Design-originated spec churn that was not raised as Spec Questions. Note that SQ-27..35 were recorded after the
     fact, at the verifier's finding.
   - Spec-to-design resumes that were heavy or had to be replaced.
2. Compare these options, each by its measured effect on the critical path and on interface-mismatch rework:
   - (a) keep `dec-409`'s order;
   - (b) run in parallel after a spec freeze, the option `dec-409` rejected;
   - (c) a split stage. First a short acceptance-contract pass (Boundary Assumptions and the scenario list) that the
     design consumes. Then test authoring runs in parallel with design, planning and implementation, in its own
     worktree (one committing agent at a time), and joins at the driver-binding steps of each milestone;
   - (d) anything better the lenses find.
3. Recommend one, with an ADR draft that affirms, amends or supersedes `dec-409`.

## 8. Proposal template

- **Problem:** with its measured cost from Phase 1, in hours, iterations, interruptions or artifacts.
- **Change:** concretely, and which rule, agent, skill, script or ADR it touches.
- **Expected saving:** a range, and how it was computed.
- **Quality:** the mechanisms touched, evidence that detection is kept or moved earlier, and any residual risk.
- **Executable guard** (`dec-378`) and a reversal trigger.
- **Interactions:** the ADRs it amends or supersedes, and its effect on always-loaded tokens. If it touches
  always-loaded content, measure with `scripts/measure_token_budget.py`.
- **Size and tier** of the change, with a calibrated confidence.

## 9. Questions the study must answer

1. Where did the time go? Give the critical path by mechanism, split into machine time, waiting on me, and idle.
2. What did each quality mechanism catch, and what escaped?
3. Was the tier right for that scope, and should the scope have been sliced? Was a lighter configuration available by
   saying so explicitly? If not, what is missing?
4. Could fewer, larger steps or gates at milestones keep detection power?
5. Acceptance design: the `dec-409` falsifiers, and options (a) to (d) of Phase 4.
6. Which artifacts and records were consumed and changed an outcome? Which could be generated or validated when
   written, rather than repaired later?
7. Which of my touchpoints could be batched or pre-authorized without lowering my control?
8. What did post-merge discoveries and sandbox incidents cost? Which prevention works: CI on the branch, a hermetic test
   environment by default?
9. How much does the suite cost each gate and each CI run, and what lowers that without lowering detection?
10. **The verdict:** did it have to be that way? Answer plainly.

---
diataxis: explanation
audience: developer
---

# Process-agility study: was project-lifecycle's ceremony proportionate?

**Status:** study complete; 8 proposals adopted (5 as changes, 3 as spikes) and 1 deferred ([§15](#15-your-decisions)). The
follow-up pipelines are queued in [§12](#12-implementation-roadmap). Published page: [Process Agility Study](https://claude.ai/artifact/2DfBvyC3drXtYzHJrHkKTg) (private).
**Date:** 2026-11-28 (UTC 2026-11-29). **Tier:** Spike, main checkout, slug `process-agility-study`. Nothing was
implemented: no rule, agent, skill, script, hook or workflow changed.
**Subject:** the `project-lifecycle` pipeline (v0.70.0): 40 REQs, 95 plan steps, 186 loop commits, about 4.5 days.
**Evidence:** [`research-evidence/2026-11-28-process-agility-study/`](research-evidence/2026-11-28-process-agility-study/)
holds the merged evidence base, the three lens reports, the synthesis, both adversarial reviews and the ADR drafts.
Every number below cites its section there. The scripts that produced them are listed in [§17](#17-evidence-and-reproduction).

## 1. Verdict

**The ceremony had to be roughly that way. The wall-clock did not.**

- **No ceremony was shown removable without losing detection.** The pre-loop stages (spec, acceptance design,
  Spec-Question round, design, planning) cost 3.6 h of machine time in a 110.6 h pipeline. Acceptance design and its
  question round took 23 minutes. Per-step verification caught a lot: the light review found 61 issues, 22 of them
  product bugs and two of them data-loss paths (Step 42's `--without`, Step 86's `--purge`). 12 Spec Questions were
  answered before any code, and the outer-loop tests stopped 17 more issues during the loop.
- **The time went to waiting and to an unsafe environment, not to ceremony.** 56.6 h of the 110.6 h ended in your
  answer. 29.3 h of that was two "restore the shared hooks?" questions. Both came from a live `apply` in the linked
  worktree rewriting the main checkout's `.git/hooks`. On this pipeline, preventing those two stops would have saved
  about **15–22 h**, not 29.3 h: the next stop that had to stay with you (a paid-run card) fell inside the same
  absence on 11-26, which was Thanksgiving Day. The post-merge CI loop cost up to 1.4 h more and turned main red.
- **Four exceptions to "it paid for itself":**
  1. **The design phase's one silent settlement.** Design resolved a requirement tension without raising it
     (SQ-33). The final verifier caught it about 70 steps and 2.9 days later, which produced the 7.2 h overnight
     removal-decision wait.
  2. **The out-of-loop commit path.** 18 commits after the verifier, and the rework and stand-in commits, ran
     without the step gate. That is where the in-pipeline breakages and the late records came from.
  3. **Three important functional defects shipped as known debt:** `td-697`, `td-702` and `td-707`.
  4. **The step count is an outlier even for the size of the scope:** 2.38 steps per REQ against a prior median of
     1.05, +2.6 log-SD above the size trend. Steps were large per line changed (reviewed steps had a median of 757
     lines). The evidence shows neither that the count bought detection nor that it cost detection.
- **What it means for the process:**
  - Make the environment safe by construction (S1).
  - Integrate on the branch (S2).
  - Write records through their tools at the moment they are made (S4).
  - Keep acceptance design where it is, amending how `dec-409` measures itself (S5).
  - Measure before trimming gate cost (S6, S8).
  - Slicing a scope this large into several merges is the right question. As drafted it would turn main red, so it
    goes back in as a spike (S3).

## 2. The question and the method

You asked whether a relatively uncomplicated change needed 95 steps. Where did the ceremony go, what did each part
buy in quality, and which changes cut steps, interruptions and wall-clock to a merge without lowering quality? Quality
was the constraint, not a variable.

| Phase | What ran | Agents (model) | Output |
|---|---|---|---|
| 1 Evidence | Three scripted collectors on disjoint scopes: timeline and flow (E1); quality map, artifacts and suite cost (E2); baseline of 42 prior Standard/Full pipelines since `dec-409` (E3). The orchestrator merged them, spot-checked and corrected them (Part O), and replayed each step's derived test scope (O.2) | 3 researchers (sonnet, policy default) | `EVIDENCE.md` + tables |
| 2 Lenses | Flow (value stream, constraints, batch economics), verification economics, process governance. Run in parallel and isolated: each read only the evidence and the process definitions, never a sibling lens or the prior orchestrator's hypotheses | 3 researchers (opus) | `LENS_*.md` |
| 3 Synthesis and attack | The orchestrator reconciled the lenses into a ranked list (S1–S9). Two independent adversaries attacked it: a quality-and-control pre-mortem, and a numbers-and-inference audit that reproduced the load-bearing figures | orchestrator (opus); 2 verifiers (opus) | `SYNTHESIS.md`, `ADVERSARY_*.md` |
| 4 dec-409 | Falsifiers evaluated on project-lifecycle (PL) and the cohort; options (a)–(e) compared | within phases 2–3 | [§7](#7-acceptance-design-and-dec-409) |

Eight agents ran, within your cap of about 12. No billed run, no `claude` command, no writing verb and no test-suite
run took place. The prior orchestrator's ten hypotheses were withheld from every agent and compared only at synthesis
([§14](#14-the-prior-hypotheses-against-the-findings)).

**Statistical stance.** n = 1 pipeline, against a 42-pipeline observational cohort with process drift: budgets doubled
on 10-01, the loop driver arrived on 10-05, per-step gates on 11-21. PL was also selected for study because it felt
heavy. Every figure is descriptive. Savings are bounds or ranges with stated assumptions, never effect claims.

## 3. Where the time went

Wall-clock ran from the first prompt (11-23 22:36 PST) to the release (11-28 13:12 PST): **110.6 h**. The path was
strictly serial: one request in flight, test pockets run in order, every stop halts the loop. So the critical path is
the wall-clock.

| Mechanism | Hours | Share | Source |
|---|---|---|---|
| Tests and gates (step-loop `record`/`next` calls 26.3 h) | 29.1 | 26% | E1 A §1.2 |
| Agent work (implementers, verifiers, designers; non-test) | ≈ 16.4 | 15% | LENS_flow §1.2 |
| Orchestrator's own work outside gates | ≈ 8.1 | 7% | remainder |
| **Machine time** | **53.6** | **48%** | |
| Waiting: two incident-restore confirmations (I1 5.7 h, I2 23.6 h) | 29.3 | 27% | LENS_flow F2 |
| Waiting: decisions of substance (spec questions 9.5 h; removal behaviour 7.2 h) | 16.7 | 15% | |
| Waiting: the intake night (scope widened to uninstall) and review decisions | 9.3 | 8% | |
| Waiting: policy stops (merge-and-release go, run cards), short waits, one unexplained gap | 1.7 | 2% | |
| **Ended by your answer** | **57.0** | **52%** | |

| Stage | Wall h | Machine h | of which tests and gates h |
|---|---|---|---|
| Pre-loop: intake → plan (phases 01–11) | 22.7 | 3.6 | 0.9 |
| Loop: M0–M5, 77 driven steps | 74.0 | 44.0 | 26.6 |
| Post-loop: verify → release | 13.9 | 6.0 | 1.6 |

**Reading the waits.**
- E1's primary boundary classes 55.7 h of the gaps as idle (you were away: nights, a holiday, other sessions) and
  only 1.3 h as waiting. The table above cuts the same hours by what the pipeline was waiting for.
- A removed wait saves time only up to the next stop that must stay with you. That is why the two restores are worth
  **15–22 h** on PL and not 29.3 h (ADVERSARY_numbers R3, I1).
- You answered the seven `AskUserQuestion` calls in 0.5–17 min when present, and in 5.7–23.6 h when the question came
  after you had left.

**Inside the loop.**
- The gate was 66.6% of the agent-plus-gate cycle.
- A real gate run took at least ≈ 6.3–7 min, whatever the change. Three unrelated two-file steps each selected the
  same 192 root test files.
- About 120 gate runs put 12.5–14.5 h of the 25.7 h into that per-run floor (ADVERSARY_numbers R5–R6). The floor
  includes the driver's commit hooks, which the transcripts cannot split out.

**Against the cohort** (E3; descriptive):

| Metric | Priors: median (range) | PL | PL's rank |
|---|---|---|---|
| Plan steps | 18 (5–49) | 95 | largest |
| Steps per REQ | 1.05 (0.40–3.06) | 2.38 | 36 of 40 |
| Iterations per step | 1.24 (0.04–2.97) | 1.75 | 25 of 30 |
| Charged spawns / budget in force | 0.59 (0.19–1.12) | 1.34 (43 of 32) | largest |
| Spec Questions | 4 (0–32) | 35 | largest |
| Wall start → merge (h) | 12.6 (0.7–287) | 98.6 | 41 of 43 |
| CI on the branch before merge | 0 of 42 | no | — |

PL's post-merge outcomes are right-censored. The cohort was collected 3.4 h after PL's merge, against 72 h for every
prior, so "typical on outcomes" is a lower-bound reading.

## 4. What each mechanism caught, and what escaped

| Mechanism | Cost on the critical path | Caught | Would a later mechanism have caught it? |
|---|---|---|---|
| Per-step gate (check + derived scope) | 23.0 h of implement records | 4 retried steps; 14 outer-loop reds (7 oracle defects, 6 guard conflicts, 1 product bug); Step 71's gate caught Step 69's out-of-loop break | Partly, later and with blurred attribution. Removing it is what `td-705` and Step 69 show: 9 failures found by hand; 3 re-pin spawns |
| Light review (38 rounds, 23 steps) | ≈ 5.6 h incl. 2.8 h of revision re-gates | 61 findings: 22 product bugs, 13 test defects, 2 spec gaps, 6 doc, 18 quality rule; 2 data-loss shapes | **No** for the product bugs: every one had passed a green gate. The cheapest product-bug detector, ≈ 0.26 h per bug |
| Acceptance design + SQ round | 23 min, serial | 5 Spec Questions before code; Boundary Assumption BA-02 → SQ-12 and the driver-binding Steps 1–3 | No (spec-level) |
| Planning | 0.84 h | 6 Spec Questions (2 frozen-test conflicts with REQ-40) | No |
| Whole-suite checkpoint | 33 min | 2 red of 22,878 (log templates deleted by out-of-loop rework commits) | No (those commits had no gate) |
| Final verifier + re-verification | 0.61 h (+ rework) | 1 FAIL (SQ-33), 6 WARN, size findings, 7 record gaps; residual SQ-35 | No: no test encodes a requirement tension nobody wrote down |
| CI (post-merge only) | ≤ 1.4 h saved if moved before merge | ESC-1 (fixture commit gated on a runner with no plugin registry; introduced Step 53, found 57 h later); ESC-2 (shard overruns) | ESC-1 would have gone red at Step 53's gate under a hermetic HOME; ESC-2 is CI-only |
| The orchestrator by hand | ≈ 30 h of incident wall | I1/I2 shared hooks rewritten; I3 23 sidecars in the real `~/.praxion`; I4 host `brew`, `npm`, `launchctl` reached | **None** of the mechanisms can see these: no test fails when a test writes the real home |

**Escapes.**
- Every recorded escape is an environment or suite-cost escape: ESC-1, ESC-2, `td-711`, I1–I4.
- No post-merge functional escape was observed, but the observation window was the same day.
- Three important functional defects shipped as known debt, all from the post-verifier follow-up batch:
  - `td-697`: the shipped `/upgrade-project` skill points at `plan --diff`, which is not yet available.
  - `td-702`: two hook templates are missing from the contract digest.
  - `td-707`: uninstall cannot restore `~/.claude/settings.json` or `~/.claude/CLAUDE.md`.

**Where breakages came from (ADVERSARY_quality X1).** Every in-pipeline breakage a step gate did not catch came from
commits made outside the step-loop `record` path:
- the out-of-loop Step 69;
- the rework commits that the checkpoint caught;
- the host-safety stand-in commits, which carry no step trailer;
- the 18 commits after the Step 95 verifier.

## 5. Tier, slicing and the lighter paths

- **Full was the right tier** on every signal: 40 REQs, 412 files, cross-cutting, destructive operations on user
  projects and the machine.
- **The scope should probably have been sliced.** Its REQs fall into four groups that could ship one after another:
  - (a) contract, status, onboard and upgrade;
  - (b) removal and offboarding;
  - (c) registry and machine uninstall;
  - (d) Praxion's own checkout.

  Nothing in the process asks "one merge or several?". Splitting exists only as a response to a spawn-budget
  overrun.
- **No lighter path that keeps quality was available by saying so.**
  - Automated mode was the one real option, and you used it (11-24 20:57).
  - The hackathon spine is project-wide: a settings change on your ask-first list, which would also switch the two
    concurrent sessions. It drops acceptance design, the source of SQ-01..29.
  - Ralph-lite is for one pytest-checkable behaviour.
  - A Standard override would only have forced the split question at Step 1, through the budget.
- **What is missing is a planned slicing decision, not a lighter tier.** As drafted it does not survive ([§11](#11-proposals),
  S3), so it returns as a spike.

## 6. Steps, gates and the suite

- **Fewer, larger steps, or gates only at milestones,** trade detection for speed, and all three lenses rejected them
  independently.
  - Reviewed steps were already large (median 757 lines).
  - A milestone gate would put several reds into one checkpoint. Step 51's cross-file red, for example, would move to
    Step 59 with 9 candidate steps.
  - That is `dec-523`'s own falsifier condition.
- **What keeps detection while lowering cost:**
  - an *added* asynchronous milestone check (branch CI, S2);
  - selection precision under the open-event audit (S6);
  - overlapping the gate with agent work (S8);
  - merging small unreviewed steps (S9, near-zero value).
- **Suite cost.**
  - Per gate: a median of ≈ 9.4 min per implement record. The derived scope was a median of 346 test files, about a
    third of the corpus. In the test-selection reference's own units (root pocket) that is 38.9%, above its 25%
    trigger.
  - Path-literal edges make up 59% of selections. Doc-touching steps select 561 files against 284 for the others.
  - Per CI run: 11.9 min wall and 70.4 root job-minutes when green. Shards range 6.2–11.3 min because placement is
    blind to duration (`td-712`).
- **The derived scope is not what the commit trailers say.** The `Result: pass=…` trailer on a step commit is the
  step's own `**Check**:` run (median 29.5 tests), not the derived scope (`scripts/_step_loop_gate.py:279`; EVIDENCE
  O.1).

## 7. Acceptance design and dec-409

**The falsifiers.**
- **(i) Design-originated spec churn not raised as a Spec Question: not met.**
  - PL: 0 design-phase REQ edits; every one of the 5 post-acceptance amendments carries an SQ id.
  - Cohort: 16 of 20 digests are unchanged; the two transcript-visible edits carried SQ ids.
  - Its spirit is challenged once: SQ-33 was a silent settlement with no REQ edit.
- **(ii) Heavy or replaced spec-to-design resume: fired by the reversal trigger's letter.**
  - The cohort shows four consecutive heavy resumes (HHHH, 10-29 to 11-01), and PL ran at 275–286k.
  - The 250k line sits at the median of the sized resumes, so two consecutive heavy resumes appear by chance with
    probability ≈ 0.94. "Fired" says little about the barrier.
  - It does say something about **cost**: dec-409 counted the resume as light and free, and at ≥ 250k it is charged.
  - Whether moving acceptance design would remove the heaviness or relocate it is undetermined. On PL the spec phase
    ended at 237k, and the acceptance-design increment (+35–41k) is what crossed the line.
- **(iii) Sources Read pointing at design text: not met.** One unverified `TASK_BRIEF` entry exists in a prior; PL's
  possible 78-line overread of `INTERFACE_DESIGN.md` is unresolved.

**The options, by measured effect.**

| Option | Critical-path effect | Interface-mismatch rework | Independence |
|---|---|---|---|
| (a) keep the order | 23 min serial, 0.4% of wall | 24 post-design outer-loop SQs; most trace to over-strict oracles and existing guards discovered late, not to the stage's position | by construction |
| (b) parallel after a spec freeze | saves ≤ 23 min | raises it: design proceeds without the Boundary Assumptions | contract + audit |
| (c) split stage: contract pass, then parallel authoring in its own worktree | saves ≈ 10–15 min | neutral to negative | weaker; a second commit lane on the shared `.git` (the I1/I2 mechanism); the first-production-commit rule must be amended |
| (d) keep (a), plan-time guard-conflict sweep, restate (ii) | ≈ 0 | moves the plan-predictable guard conflicts (≤ 6 of 9) from in-loop stops to one planning batch | unchanged |
| (e) keep (a); when the spec-end context is ≥ 250k, run design as a fresh `Mode: feature` spawn | ≈ 0 | unchanged | unchanged; the path `dec-409` Decision 6 already allows |

**Verdict: amend `dec-409`, do not reverse it.**
- Keep the order.
- Record falsifier (ii)'s cost leg as fired and accepted under the quality constraint.
- Add an observable harm leg: design-phase `[MISSING-OBJECTION]` FAILs, archived with their context size.
- Make (e) the remedy the reversal trigger pilots.
- Run a per-step guard sweep over marked guards.

The split stage (c) keeps the contract lever, but its gain is bounded by acceptance design's 23 minutes, and its
costs fall on independence and the shared `.git`. The ADR draft is `S5` in the drafts folder.

## 8. Records and artifacts

- **Consumed, and changed an outcome:**
  - the Boundary Assumptions in `ACCEPTANCE_TESTS.md`;
  - `SYSTEMS_PLAN.md` and `RESEARCH_FINDINGS.md`, where the binding step found the stampless-release conflict;
  - the driver's `PROMPT_*.md` (170 reads), `HANDOFF.md`, `VERIFICATION_REPORT.md`, the SQ record and
    `INTERFACE_DESIGN.md`.
- **Repaired or written after the fact.** This is where record ceremony actually cost something, and each item can
  move to write time:
  - SQ-27..32 were recorded a median of 358 min after their amending commits, all in one write prompted by the
    verifier. SQ-07 was never written.
  - `traceability.yml` needed two charged repair spawns.
  - The calibration row was written without its Retrospective enum, and the validator passes it. `spawn_count.py`
    prints 209 instead of 43–44 once close-out deletes the iteration ledger.
  - About 15 plan-amendment slips: dropped `**Implementation**:` markers, substring Files matches, nine hand commits
    of leftovers.
  - **154 follow-ups** were triaged in one end batch (76 fixed, 43 dropped, 35 ledgered). A scratch script rewrote
    them into the parser's grammar after the cleanup gate refused them (EVIDENCE O.5).
- **Nothing can be dropped on this evidence.** No low-read artifact (`CONTEXT_REVIEW.md`, `CONSULT_COSTS.md`,
  `LEARNINGS.md`) has a guard that would catch its loss (`dec-378`).

## 9. Your touchpoints

There were 17 touchpoints in the pipeline:
- **Stay with you, unchanged:**
  - 8 decisions of substance;
  - 3 ask-first items (two run cards, the merge-and-release go);
  - 1 plan go with a rebase instruction.
- **Pre-authorizable:** the two restore stops (29.3 h of gap, 52% of touchpoint wait). You gave exactly that
  pre-approval at I2. Offered once in the intake batch, scoped to the git common directory and `~/.praxion`,
  hash-pinned, logged, and stopping again on a second occurrence, it keeps your control (S1).
- **Optional intake sub-question:** automated mode (≤ 0.25 h).

## 10. Post-merge discoveries and incidents

- **Post-merge:** 1.6 h of machine time, three red or cancelled CI runs, main red, two fix commits and `td-712`.
- **Incidents:** about 30 h of wall, nearly all of it waiting.
- **The two preventions catch disjoint classes, and both are needed:**
  - a hermetic test environment by default, plus a mechanical shared-state check at every agent return and commit,
    covers the incident class and ESC-1;
  - CI on the branch covers the runner-only class (ESC-2).

## 11. Proposals

Survivors of both attacks, ranked. Every one keeps or moves detection earlier on the cited evidence and carries an
executable guard (`dec-378`). None touches always-loaded content (20,185 of 25,000 tokens, `measure_token_budget.py`,
2026-11-28). The full text, with every attack and its answer, is in `SYNTHESIS.md` and `ADVERSARY_*.md`. Each has an
ADR draft.

### S1 — Environment safety by construction [Standard; confidence high on direction]
- **Problem.** I1/I2 cost 29.3 h of gap (15–22 h realisable on PL). I3/I4 reached the real home and host tools. ESC-1
  and `td-711` were hermeticity escapes. The orchestrator checked hooks and home by hand at least 13 times.
- **Change.**
  - (a) A root, autouse test environment: HOME, XDG, `GIT_CONFIG_GLOBAL` and `PRAXION_*` under a temp dir, with
    `CLAUDE*`/`GIT_*` scrubbed (as the gate probes already do). A stand-in `bin/` refuses `brew`, `npm`, `launchctl`,
    `pipx` and `uv tool`. There is an audited opt-out marker.
  - (b) A shared-state digest of the git common dir's `hooks/` and `config`, `~/.praxion`, and named `~/.claude`
    files. It runs at every agent return and before every commit (driver and orchestrator alike), and once at exit
    against the intake snapshot. The comparison happens before the gate and the commit, and a difference refuses the
    commit.
  - (c) A byte-exact restore of the git common dir and `~/.praxion` only, under a scoped authorisation you grant once
    in the intake batch. It applies only when the post-image is Praxion-composed bytes, every restore is logged, and a
    second disturbance in one pipeline stops for a root-cause step. `~/.claude` files are never auto-restored.
  - (d) Live probes of hook-writing verbs run only in a throwaway clone.
- **Quality.** Detection moves from the orchestrator's manual look to a mechanical check at the step. ESC-1's fixture
  goes red at its own step.
- **Guard.**
  - A per-pocket canary in which home and XDG resolve under the temp dir and the stand-ins refuse.
  - ESC-1's fixture as a golden red case.
  - A gate scenario that writes a fixture common dir and must end `environment-disturbed`.
  - An opt-out count check.
- **Reversal.**
  - A fixture-on/off replay shows the gate slowed by more than 10%. A field trigger at that size is undetectable at
    the cohort's run counts.
  - More than one false `environment-disturbed` stop per pipeline.
  - An exit-snapshot mismatch the per-gate digests missed.

### S2 — CI on the branch at milestone boundaries, by dispatch only [Lightweight–Standard; med-high]
- **Problem.** 0 of 43 pipelines ran CI on their branch. ESC-1 surfaced 57 h after its step and ESC-2 13–17 h after
  its; main went red.
- **Change.**
  - At each milestone end, push the pipeline branch under a scoped authorisation from you: that branch only, never
    main, never a merge.
  - Run `test.yml` by **`workflow_dispatch`** at the pushed head. Adding that trigger is the one workflow change.
  - **No PR, draft or not, before the merge decision.** On this repository a PR arms CI Autofix's live
    `pr_checks: fix-commit` surface (an ungated second committer whose green run would satisfy the guard). It also
    starts PR-triggered LLM reviews with a metered `ANTHROPIC_API_KEY` fallback: spend without a run card.
  - In managed projects, refuse a push that would start a billed or writing workflow, and treat a private repo's
    Actions minutes as spend.
- **Saving.** ≤ 1.4 h on PL. ESC-1 ≈ 53 h earlier. ≈ 77 job-min per run.
- **Guard.** A merge-time check: a green `Test` dispatch run (attempt 1, or a reported re-run) at the branch head,
  with `origin/main` unmoved since. Pinned by tests over recorded JSON.
- **Reversal.** Over three pipelines, branch CI catches nothing and stops spuriously more than once. Then fall back to
  one pre-merge run.

### S4 — Records written through their tools, validated when written [Standard; high for (a), (c)]
- (a) **Spec Questions bound per commit.**
  - An outer-loop file changed after the first production commit needs a `Spec-Question: SQ-NN` trailer naming a
    fresh answered SQ.
  - A commit hook in the pipeline worktree enforces it, so it covers every commit path; the driver is one caller.
    The hooks directory is shared across worktrees, so the follow-up must design a per-worktree hook
    (`extensions.worktreeConfig`) or a dispatching hook.
  - Planning-time SQs are `anticipated` and re-confirmed by the commit that makes the change.
  - Record latency: a median of 358 min → 0.
- (b) **Follow-up states written only through `_follow_ups.py`.** `fixed <sha>` must resolve to a branch commit,
  `ledgered td-NNN` must exist, and `dropped` needs a real reason. The open count surfaces at each milestone. This
  improves the grammar and the honesty of the record; it claims no new detection.
- (c) **Close-out records generated and checked.**
  - The `spawn_count.py --json` tally goes into the calibration row before the iteration ledger is deleted.
  - The Retrospective enum is checked against the verifier's `## Calibration Verdict`, and cleanup blocks on a
    mismatch.
  - A post-verifier Full overrun, where no re-tier or split branch applies, is reported at the next touchpoint of any
    kind. This narrows `dec-412`.
- (d) **Plan amendments validated.** The `**Implementation**:` marker must be kept, literal Files entries matched
  exactly (globs stay globs), and undeclared changed paths listed.
- (e) **Gate telemetry archived before deletion:** per-run duration, pockets and red node ids. Without it, S6 and S8
  can never be measured after the fact. Added at synthesis; additive only.
- **Guards.** Golden good and bad cases per check. The verifier's commit-order check stays as defence in depth.

### S5 — `dec-409` amended: order kept, cost leg accepted, harm leg observable, option (e) as remedy [Lightweight; medium]
- See [§7](#7-acceptance-design-and-dec-409).
- The guard-conflict sweep runs **per step** over **marked** pin/frozen guards whose pinned path is in the step's
  Files. The union-of-Files form widens to all 281 outer-loop files.
- The re-pin itself stays a test-only commit by the test-engineer or orchestrator, so implementers never edit
  outer-loop tests. The saving is a batched *question*, not fewer in-loop commits.
- Reversal is normalised per planned step and pooled over at least 5 pipelines. The baseline is 9, of which ≤ 6 are
  plan-predictable.
- The ADR draft supersedes `dec-409`'s Disconfirmation (ii) and its reversal remedy in part.

### S6 — Gate selection precision, measured first [Spike → Standard; medium]
- Measure with `measure_selection_size.py` in the reference's own units on at least two windows.
- Only if the 25% trigger fires, restrict **propagated** path-literal edges, never direct holders. Product Markdown
  (`skills/`, `agents/`, `rules/`, `claude/`, `commands/`), fixtures and copy/clone tests stay excluded: 23% of the
  "doc-only" selections point at product Markdown.
- The remedy is accepted only if `check_gates_bite.py` stays green and its copy-note count is reported before and
  after, because the audit cannot see clone tests.
- **Saving.** 0 to ≈ 7–10 h per pipeline of this size, unmeasured; five 3–9 min sub-suite tests may dominate.

### S7 — Duration-aware shards, closing `td-712` [Lightweight; high on neutrality]
- Longest-first placement from a committed durations file, with CRC-32 as the fallback.
- **Guard.** The existing exactly-one-shard property test, run with a durations file and two hash seeds, plus a
  predicted-max-load ≤ 0.8 × timeout test.
- **Saving.** ≤ 1.24 min per green run, plus preventing overruns (two in PL).

### S8 — Overlap the next agent with the current gate: replay first [Spike; low on realised saving]
- Replay a harvested plan, measuring wall-clock, CPU contention and review ordering. Only unreviewed steps overlap
  unless measured otherwise.
- **Bound on PL:** ≤ 6.6 h with one agent per gate, ≤ 10.8 h with agents chained under one gate.
- Proceed only if the replay saves ≥ 15% of the serial cycle, and only after S1(b) covers the snapshot worktree.
- If it proceeds, it gets its own ADR rather than an edited `dec-517` falsifier.

### S9 — Merge small adjacent unreviewed steps [Lightweight; value near zero]
- On PL this would have saved −0.5 to +1.3 h: the 7 pairs were picked with hindsight, and 5 of the 11 pairs a planner
  could have seen later retried or stopped.
- Merged steps would carry `merged-from:` and be re-tagged for review. The proposed reversal trigger is a coin flip.
- **Recommendation:** defer. Revisit only if S8's replay shows the per-run floor dominating.

### Did not survive as ranked

**S3 — staged merges, as drafted.** It fails for three reasons:
- RED scenarios of later slices would land on main and turn main CI red, since the driver's `pending` reading does not
  apply in CI.
- Each slice's close-out would delete the acceptance artifacts the next slice's verifier needs for the independence
  audit.
- ADR finalisation would run ahead of the build.

The direction stands. It returns as a **spike** to design three things: deferred RED nodes on main (for example a
committed strict-xfail list that must be empty at the final slice), acceptance artifacts carried across slice slugs,
and per-slice ADR finalisation. **Measured stake:** time to first merge on PL of ≈ 51–57 h, or ≈ 82 h depending on
your presence, against 108 h (the M0–M2 ↔ REQ-group mapping is unverified).

**S10 — one enforcement point for every commit path** (raised by the quality adversary; not itself attacked).
X1 shows that checks wired only into the step loop miss the paths where PL's late defects came from. S1(b) and S4(a)
both move their checks into a pipeline-worktree commit hook. A derived-scope run for out-of-loop commits that touch
code would close the rest, and `dec-511`'s own reversal trigger is near-met. Its cost is unmeasured: 94 commits
without a trailer at up to 8 min each. It goes to the roadmap as part of FP-3's design, not as a ranked proposal.

## 12. Implementation roadmap

| Order | Follow-up pipeline | Proposals | Tier and size | Executable guard |
|---|---|---|---|---|
| 1 | `environment-safety` | S1 (a–d) | Standard; ≈ 6–10 files (root conftest, stand-in bin, digest module, driver call sites, orchestrator procedure, canaries) | per-pocket canary; ESC-1 golden red; `environment-disturbed` scenario; opt-out count |
| 2 | `shard-durations` | S7 | Lightweight; `tests/support/pytest_shard.py`, durations file, tests (`cicd-engineer`) | exactly-one-shard property with durations and two seeds; max-load ≤ 0.8 × timeout |
| 3 | `branch-ci-dispatch` | S2 | Lightweight–Standard; `test.yml` `workflow_dispatch`, merge guard script, exit procedure text | merge-time `gh` check pinned on recorded JSON |
| 4 | `records-at-write-time` | S4 (a–e), S10 design | Standard; per-worktree commit hook, `_follow_ups.py` verb, `clean_work_safety.py`, calibration enum check, amend validator, telemetry archive, `dec-412` narrowing | golden cases per check; verifier commit-order check kept |
| 5 | `acceptance-design-amendment` | S5 | Lightweight; ADR, `coordination-details.md` text, guard markers, per-step sweep, archived contract tags | plan check for the sweep line; per-step guard-conflict count |
| 6 | `gate-precision` | S6 | Spike, then Standard if the trigger fires | `check_gates_bite.py` green with copy-note count; `measure_selection_size.py --compare-ref` |
| 7 | `staged-merge-spike` | S3 | Spike | the spike's output is the mechanism and its own guard |
| 8 | `loop-overlap-replay` | S8 (after 1) | Spike, then Full if ≥ 15% | the replay report; exit check "no unsettled candidate" |
| — | S9 | — | deferred | — |

Order 1 removes the largest wait and is a prerequisite for 4 and 8. Orders 2 and 3 are small and independent: 3 is
safer after 2 because shards stop overrunning. Order 4 builds the commit hook that 1(b) and S10 also need. Orders
5–8 can run in any order after that.

## 13. Considered and rejected

Detection trades, reported and not ranked:
- milestone-only or k-step gates;
- fewer, larger reviewed steps;
- thinning light review;
- replacing the local checkpoint with branch CI;
- a sampled or risk-ranked per-step scope.

Rejected on other grounds:
- **`dec-409` (b) and (c):** ≤ 23 min saved, at a cost to independence.
- **Reversing `dec-409` by its trigger's letter.**
- **A per-task hackathon spine:** project-wide, ask-first, drops acceptance design.
- **A "large scope, light ceremony" tier:** no evidence base, and it would have removed the catches that found
  data-loss paths.
- **Parallel implementers:** prior rejection, no new evidence.
- **Auto-answering decisions of substance, and pre-authorising spend, merge or release.**
- **Raising the Full budget.**
- **Merging `WIP.md` into the plan:** `dec-395`.
- **Dropping low-read artifacts:** no guard.
- **Concurrent gate pockets alone:** seconds of gain.
- **A draft PR as the branch-CI route:** CI Autofix and paid reviewers.

## 14. The prior hypotheses against the findings

The closing orchestrator's ten hypotheses were withheld from every agent and compared only after the synthesis was
written.

| Prior | Finding | Status |
|---|---|---|
| H1 the loop, not the stage order, is the critical path | Pre-loop 3.6 h machine; acceptance design 23 min | **Confirmed** |
| H2 cheap per-step checks plus the full scope at milestones | All three lenses reject milestone-only gates as a detection trade. The gain survives as precision (S6), overlap (S8) and small merges (S9) | **Disconfirmed as stated** |
| H3 no scope checkpoint; slice into increments | Confirmed as a gap. As drafted it would turn main red, so it becomes a spike | **Confirmed; harder than assumed** |
| H4 CI on the branch gains quality and speed | 0 of 43 pipelines; ESC-1 ≈ 53 h earlier; ≤ 1.4 h. A draft PR is the wrong route | **Confirmed, with a route correction** |
| H5 record ceremony (154 follow-ups, late SQs) | Confirmed, including the 154-item grammar rewrite. The consumption audit finds nothing droppable | **Confirmed** |
| H6 environment hazards; hermetic by default | The largest lever: 15–22 h on PL | **Confirmed** |
| H7 the suite taxes every gate | Gate is 54% of machine time; ≈ 7 min floor per run; selection above its own trigger. Test vs production lines 1.28:1 gross (not 1.5) | **Confirmed; ratio corrected** |
| H8 budget overrun without consequence | Crossed at 07:54Z on 11-28; no stop; no rule branch applies | **Confirmed** |
| H9 the split stage keeps the contract lever | Bound confirmed (≤ 23 min); the costs outweigh it | **Recommendation rejected** |
| H10 some touchpoints pre-authorisable | The two restores, yes. Go-aheads and run cards stay | **Confirmed, narrowly** |

The study found six things the priors did not:
- the light review is the cheapest product-bug detector;
- `dec-409`'s trigger fires by chance at its threshold, but its cost leg is real;
- a draft PR would arm CI Autofix and paid reviews;
- the out-of-loop commit path is where breakages came from;
- three important defects shipped as known debt;
- your answers came in minutes when present and hours when not, which bounds every wait saving.

## 15. Your decisions

Recorded at the study checkpoint on 2026-11-28, in three grouped questions. Each answer is also written into its ADR
draft's `## User disposition`.

| Proposal | Your answer | Next |
|---|---|---|
| S1 Environment safety by construction | Adopt | follow-up 1, `environment-safety`; the intake restore authorisation stays yours to grant per pipeline |
| S7 Duration-aware shards | Adopt | follow-up 2, `shard-durations` |
| S2 Branch CI by dispatch at milestones | Adopt | follow-up 3, `branch-ci-dispatch`; the scoped branch-push authorisation is yours to grant when it ships |
| S4 Records written through their tools | Adopt | follow-up 4, `records-at-write-time` (also designs S10) |
| S5 `dec-409` amended, order kept | Adopt amendment | follow-up 5, `acceptance-design-amendment` |
| S6 Gate selection precision | Adopt as spike | follow-up 6, `gate-precision` |
| S3 Staged merges | Adopt the spike | follow-up 7, `staged-merge-spike` |
| S8 Overlap agent with gate | Adopt the replay spike | follow-up 8, `loop-overlap-replay`, after follow-up 1 |
| S9 Merge small unreviewed steps | Defer | revisit only if S8's replay shows the gate floor dominating |

**Placement.**
- The report and the full evidence folder are committed here, as earlier studies were.
- The ADR drafts stay beside the study in `adr-drafts/`, not in `.ai-state/decisions/drafts/`, so no on-main finalize
  accepts them before their pipelines run.

## 16. Lessons from the study itself

1. **A removed wait saves time only up to the next stop that must stay.** Bound every wait-removal saving by the
   user's presence at that stop.
2. **Name what an instrument measures.** The commit's `Result:` line is the step's check, not its gate. Two
   collectors read it as gate scope.
3. **Close-out deletes the evidence a process study needs:** the gate logs, per-pocket timings and the iteration
   ledger. S4(e) archives a compact summary.
4. **Read a record's state transitions, not just its access counts.** All three lenses missed the 154-follow-up
   batch, because the artifact table counted reads and writes but not contents.
5. **Isolated lenses converged on the main levers** (environment, branch CI). The two adversaries found fatal flaws no
   lens saw: the PR route, staged merges on main, per-file SQ binding. Separate attackers with different mandates
   earned their cost.
6. **Proposed ADR drafts do not belong in `.ai-state/decisions/drafts/` on main.** Any commit there runs
   `finalize_adrs.py --all`, which promotes them and flips `proposed` to `accepted`. They stay beside this report
   until their pipelines take them.

## 17. Evidence and reproduction

- `research-evidence/2026-11-28-process-agility-study/`:
  - `EVIDENCE.md`: Parts O, A, B and C, with every definition and script name.
  - `LENS_flow.md`, `LENS_verification.md`, `LENS_governance.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`,
    `ADVERSARY_numbers.md`.
  - `tables/` (CSV/TSV) and `adr-drafts/`.
- ADR drafts, all `status: proposed`. When its pipeline takes the decision, it moves the draft into its worktree's
  `.ai-state/decisions/drafts/`:

  | Proposal | Draft id | File (in `adr-drafts/`) |
  |---|---|---|
  | S1 | `dec-draft-cd5d9333` | `20261129-0102-fperezsorrosal-main-environment-safety-by-construction.md` |
  | S2 | `dec-draft-864c8ff1` | `20261129-0102-fperezsorrosal-main-branch-ci-by-dispatch-at-milestones.md` |
  | S3 | `dec-draft-403e84dc` | `20261129-0102-fperezsorrosal-main-staged-merge-spike.md` |
  | S4 | `dec-draft-6f094bd1` | `20261129-0102-fperezsorrosal-main-records-written-through-their-tools.md` |
  | S5 | `dec-draft-e4d0e188` | `20261129-0102-fperezsorrosal-main-acceptance-design-order-kept-with-amende.md` |
  | S6 | `dec-draft-ef5b8da8` | `20261129-0102-fperezsorrosal-main-gate-selection-precision-measured-first.md` |
  | S7 | `dec-draft-119e50c5` | `20261129-0102-fperezsorrosal-main-duration-aware-shard-placement.md` |
  | S8 | `dec-draft-13fb22ec` | `20261129-0102-fperezsorrosal-main-loop-overlap-replay-spike.md` |
  | S9 | `dec-draft-316cd763` | `20261129-0102-fperezsorrosal-main-merge-small-adjacent-unreviewed-steps.md` |
- Scripts ran locally from `tmp/process-agility-study/scripts/` (e1, e2, e3, orch, lens-*, adversary-*). They read
  this machine's session transcripts, so they are not committed. Each table names its producing script, and
  `EVIDENCE.md` gives the run order.
- Sources: the session transcript `8ada7759` and its 205 subagent transcripts; git `e2d0d8ab..0d9ebe73^1` and the
  post-merge range; CI runs 46180927417, 46183385687, 46185997502 and 46189133371; the archived spec
  `SPEC_project-lifecycle_2026-11-28.md`; `calibration_log.md`; ADRs `dec-084` … `dec-536`; ledger rows
  `td-696`..`td-712`.

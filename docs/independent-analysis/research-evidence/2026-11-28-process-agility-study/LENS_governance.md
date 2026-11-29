# Lens: Process Governance — project-lifecycle

**Completed phases**: scoping, evidence reading, own measurements (G1, G2), findings, answers, proposals, rejections, gaps
**Lens isolation**: written from `STUDY_BRIEF.md`, `EVIDENCE.md`, `tables/`, the process definitions, the governing ADRs, the user's standing policy and the prior programme. No sibling `LENS_*.md`, `SYNTHESIS*`, `ADVERSARY*` file or `tmp/process-agility-study-prompt.md` was read. I also left the memory file `project_process_agility_study.md` unopened, because it may hold the withheld §6.

## 0. Interpretation and assumptions

- **Goal.** Judge whether the tier, the scope shape, the records and the user touchpoints were proportionate for project-lifecycle (PL). Find changes that cut steps, interruptions or wall-clock to a merge while keeping or moving earlier every detection mechanism.
- **Assumption A1.** "Lighter path available by saying so" means a path the current rules let the user invoke with one sentence, without changing any rule, setting or environment.
- **Assumption A2.** A touchpoint is "batchable or pre-authorisable without lowering control" only when the user's standing policy allows it as written, or the user has already shown the same choice. "Every spend line needs its run card and my go at that moment" and "before anything on the ask-first list, stop and ask, even after a general go-ahead" are read literally.
- **Assumption A3.** The flow and verification lenses own the costs of hermetic environments, CI on the branch, gate cost and step granularity. I touch those only where a governance rule decides them.
- **Statistics.** n = 1 pipeline against a descriptive cohort of 42 (EVIDENCE C §5). Every number below is a raw count, a median or a range. No effect is claimed. Where a magnitude is extrapolated, the extrapolation is marked.
- **My scripts.** Both are under `tmp/process-agility-study/scripts/lens-governance/`:
  - `g1_charged_timeline.py`: when the charged-spawn count crossed the budget.
  - `g2_touchpoints.py`: the disposition of each touchpoint.

## 1. Findings: tier and scope

**F1.1 — Full was the right tier by every rule signal.** [certainty: high — the tier table plus EVIDENCE C §2]
- PL had 40 REQs, 412 files and was cross-cutting. The table's Full row starts at 9+ files and 5+ behaviours.
- PL ranks second of 22 Full pipelines on REQs (C §2 summary).
- No lower tier fits. Standard caps at 4–8 files and 2–4 behaviours, and the tier selector stops at the first match.

**F1.2 — The scope was not sized as one release; it grew at intake and was never re-sliced.**
- At intake, two touchpoints of substance added scope (A §4):
  - 11-24 06:52 local: "add uninstall (project and machine) to the effort".
  - 08:29 local: "also adapt the praxion-claude-dev command".
- The archived spec's REQs form four groups. Each could be delivered on its own after the first:
  - (a) contract, status, onboard and upgrade: REQ-01..20, 37, 40;
  - (b) project removal and offboarding: REQ-21..26;
  - (c) registry and machine uninstall: REQ-27..33;
  - (d) Praxion's own checkout on the contract: REQ-34..39.
  - Source: `.ai-state/specs/SPEC_project-lifecycle_2026-11-28.md`, REQ headings.
- Many of the late or costly events sit outside group (a):
  - incidents I3 and I4, the host-tool hazards (REQ-21 and REQ-29..32);
  - the removal decision D1/D2, `dec-536` (REQ-21..23);
  - the purge data-loss finding at Step 86;
  - ESC-2, which came from installer selection growth at Steps 85–90 (B §1.3).
- PL is an outlier for its size: 95 plan steps against a prior maximum of 49, +2.6 log-SD above the size trend, outside the band (C §2). Its outcomes were typical: 3 post-merge fix commits against a median of 3, and a first-pass FAIL like 11 of 34 priors (C §5).

**F1.3 — The process has no point that asks "one merge or several?".**
- Splitting a scope exists only as a response to a budget overrun (`coordination-details.md § When the next spawn would exceed the budget`, option 2).
- The tier selector, the calibration procedure, `goal-disambiguation` and the planner's decomposition contract have no slicing or releasable-increment criterion. My grep for slice, split, increment, releasable and milestone found milestones only as supervision checkpoints (`agents/implementation-planner.md:260`).
- So the slicing decision could not be made "at the right moment", the planning→implementation gate, unless someone thought of it unprompted. [certainty: high — absence verified by grep over the five homes]

**F1.4 — The step loop was a single 3.5-day phase.**
- dec-387's handoffs fire at phase boundaries, and the loop has none inside it.
- Three of the four compactions were automatic, at about 967k tokens, mid-loop (A §3.4). The orchestrator's context peaked at 966,696 tokens (A §3.3).
- Whether this cost quality is not measurable here (see §11). It is relevant because milestone merges (P1) would create real phase boundaries.

**F1.5 — "Large scope, light ceremony" is missing, but PL is not a case for it.**
- The cohort holds no such configuration: every prior Standard/Full pipeline ran the full stage sequence (C §4).
- PL's risk profile argues for its ceremony:
  - 61 light-review findings, two of them data-loss shapes: Step 42 `--without` and Step 86 `--purge` (B §1.2);
  - 17 outer-loop catches, including a production bug (SQ-23);
  - 12 Spec Questions found before code;
  - four environment-safety incidents (A §5).
- [certainty: med — whether such a configuration would suit other scopes has no evidence base; see §11]

## 2. Findings: lighter paths that already exist

Each path was checked against the rules as written (A1):

| Path | Available to PL by saying so? | What it would have done | Source |
|---|---|---|---|
| Tier override (user override always wins) | Yes, to Standard | Drops context-engineer shadowing (one spawn; `CONTEXT_REVIEW.md` read twice, by the planner) and spec archival. Acceptance design and traceability stay, since SDD is active. The budget falls to 16, which G1 shows was reached by about 05:00Z on 11-25, before the loop. So a Standard override forces the re-tier/split question at Step 1. It is a slicing prompt by accident, not a lighter path | protocol tier table; `artifact-inventory.md § Per-tier floor`; G1 |
| Hackathon spine | **No.** It is project-wide, through `PRAXION_HACKATHON_MODE=1` in `.claude/settings.json` plus a CLAUDE.md block. Changing settings is on the ask-first list. The block offers only the reverse escape ("to run a single task at full 5-tier ceremony, say so"). Two other sessions ran in the same checkout at the same time (A §0.1), and all of them would have switched | Turns off SDD ceremony, drops the acceptance-design stage and calls the test-engineer only on request. That loses the source of SQ-01..12 and the outer-loop catches SQ-13..29 | `hackathon-mode.md:3-4,52,113-146`; `dec-189` |
| Ralph-lite | No. It is a Lightweight execution mode for one pytest-checkable behaviour, "not for Standard and Full step loops" | — | `tier-templates.md § Ralph-lite` |
| Automated mode | **Yes, and it was used.** At 11-24 20:57 local the user said "drive it automated to the end". After that no phase or checkpoint pause reached the user. All six later touchpoints were ask-first items, two incident restores, or a decision of substance | Already in effect | A §4; `coordination-details.md § Automated mode` |
| Documented stage skips | No. The acceptance-design skipped form needs a scope with no drivable boundary; PL had a CLI. Skipping the researcher needs codebase context to suffice; it ran for 7 minutes | — | `coordination-details.md § Tiers` (AD) |
| Split | Yes, but only through a budget overrun, and that came at the rework stage (F5.1) | — | `coordination-details.md § Spawn Budget` |

**Reading.** The only real lightening available by saying so, automated mode, was used, and earlier than most pipelines use it. Nothing else could have been invoked by one sentence without trading detection. What is missing is not a lighter tier. It is a planned slicing decision (F1.3). [certainty: high — each row is checked against the rule text]

## 3. Findings: record ceremony (Q6)

Classification of every artifact and record in B §2. "Changed an outcome" uses B §2's cited instances; read counts come from `e2_artifact_access.tsv`.

**Consumed, and changed an outcome. Keep as is.**
- `ACCEPTANCE_TESTS.md` Boundary Assumptions: BA-02 led to REQ-10 being amended (SQ-12) and to the driver-binding Steps 1–3.
- `SYSTEMS_PLAN.md` and `RESEARCH_FINDINGS.md`: the binding test-engineer found the stampless-release conflict in them.
- `PROMPT_<request>.md`: 170 reads; it is the spawn contract itself.
- `HANDOFF.md`: 15 reads across compactions.
- `VERIFICATION_REPORT.md`: led to the rework rows and to `dec-535`.
- The SQ record: it is the verifier's commit-order input.
- `INTERFACE_DESIGN.md`: 73 implementer reads.

**Consumed mechanically, so low read counts mislead.**
- `FOLLOW_UPS.md` has 9 reads against 37 writes. Its consumer is the cleanup gate (`dec-511`), not an agent. Keep.
- `PIPELINE_STATE.md` is written by a hook at no agent cost. Keep.

**Low consumption with no evidence of an outcome. Not proposable under dec-378.**
- `CONTEXT_REVIEW.md`: 27.7k chars, read twice by the planner.
- `CONSULT_COSTS.md`: 4 reads.
- `LEARNINGS.md`: 226 implementer reads, outcome unknown.
- None has a guard that would catch a loss, so none passes dec-378. Listed under §11.

**Repaired or written after the fact. These are the record-ceremony cost that can be moved to write time.**

| Record | What happened | Cost | Write-time remedy |
|---|---|---|---|
| Spec Questions SQ-27..32 | Recorded 208–807 minutes (median 358) after their amending commits, in one write prompted by the verifier. SQ-34 was 17 minutes late and SQ-33 was left `pending`. SQ-07 was never written (B §2) | Part of the verifier's first-pass findings; a records residual group at re-verification (B §1.2) | The rule itself names the missing guarantee: "A commit-time check refusing such a change without a matching question would make this a guarantee; none is built" (`coordination-details.md § Spec-Question Routing`). → **P2** |
| `traceability.yml` | 166 implementer writes, then two charged planner spawns to repair it: "Step 93: reconcile traceability fragments" and "Rework 5b: re-point stale traceability" (G1 rows 31 and 38; B §2) | 2 of 44 charged spawns | Derive it at archive time from step commits and the plan's REQ tags → **P7** (low confidence) |
| Calibration row | No Retrospective enum word (C §6). Written by the orchestrator, although the procedure has the verifier write the verdict at Standard/Full (`calibration-procedure.md:121`). `check_state_ledgers.py --json` raises no calibration finding today (my run, exit 0): it checks field count and pipes only. The spawn tally had to be reconstructed, because `spawn_count.py` prints 209 once the iteration ledger is deleted (O.3), and 6 of 27 cohort hand tallies are off by 1–3 (C §5) | The calibration instrument loses fidelity, the very path by which dec-378 lets the log earn guard status | Generate the tally from the tool before deletion and validate the enum when the row is written → **P4** |
| Plan amendments | The `**Implementation**:` marker was dropped on Steps 41 and 76. A substring match on Files skipped `install.sh`. Leftovers were committed by hand nine times. New directories were left untracked (A §5 I7; memory file) | About 15 orchestrator slips (B §1.2, as reported) | A validated amend path → **P6** |
| Ledger and consult validators | Scratch repair scripts (`consult_ledgers.py`, `consult_classification.py`, `fix_fc456_rows.py`) and commit `a8d918c3` fixed records after the validators refused them (B §2) | Small; not measured | Write through a schema-aware helper. Folded into P4's principle, not ranked separately |

**F3.1 — The pattern.** Every repaired record is caught today by a reader that comes later: the verifier, a validator run, the close-out or the study. The repair cost lands at the end, the costliest point. That is when the orchestrator's context is heaviest and the user is being asked for the merge go. [certainty: high — all five rows are documented in B §2]

## 4. Findings: user touchpoints (Q7)

G2 gives a governance disposition for each of the 17 pipeline touchpoints, using `e1_touchpoints.csv` and its wait-before minutes:

| Disposition | n | Wait (min) | Rows |
|---|---|---|---|
| Must stay: intent, scope, spec and removal decisions | 8 | 1,575 | intake ×5, spec questions (573), removal D1/D2 (434), automated-mode choice |
| Must stay: ask-first items (spend run cards ×2, merge and release go) | 3 | 60 | run cards 0.5 and 17 min; merge/release 42.8 min |
| Must stay: plan go with a rebase instruction | 1 | 6 | 11-24 19:58 |
| Information requests and one correction | 3 | 6 | — |
| **Pre-authorisable or preventable: environment restores** | **2** | **1,759 (29.3 h)** | I1 (341.7 min), I2 (1,417.2 min) |

**F4.1 — The restore questions are the single largest controllable wait, and the pipeline sat idle through both.**
- The two restore questions take 1,759 of 3,406 touchpoint-wait minutes, 52%.
- During I1, "the pipeline did nothing meanwhile" (A §5). During I2, phase 16 shows 23.62 h idle (A §1.3).
- The stop itself was correct. A linked worktree shares `.git/hooks`, so carrying on committing would have run the rewritten hooks.
- At I2 the user chose "restore, and pre-approve future restores". After that no question of the kind recurs (A §5 I2). That is the user's revealed preference: a restore to a known-good state, reported afterwards, did not lower their control. [certainty: high — the user's own words, from the transcript paraphrase]
- **Batching gain.** The pre-approval could have been offered in the intake `AskUserQuestion` batch at 11-24 08:22. That batch carried four sub-questions and was answered in 5.7 minutes. Offering it there would have removed both stops, and it adds no new touchpoint. → **P3**

**F4.2 — The decisions of substance cannot be batched without losing control.** They can only be moved earlier.
- The removal decision (434 minutes, asked at 01:14 local) arose from a tension the design settled silently. It was caught by the Step 95 verifier, 2.9 days and about 70 steps after the design commit (B §1.2).
- The user was present at the post-design hold (11-24 19:28–20:57 local). Had the tension been detected at design, the same decision would have fallen into a window when the user was there.
- That is a detection-latency question for the verification lens, not a touchpoint rule.

**F4.3 — The spend and merge touchpoints must stay as they are.**
- The policy forbids conditional pre-authorisation of merge, release or spend ("every spend line needs its run card and my go at that moment"). Their waits total 60 minutes.
- Marginal gain: the final run card (11-27 22:51 local) and the removal-decision question (01:14) were 2.4 h apart. Co-scheduling run cards with a pending question saves at most about 17 minutes. Not ranked.

**F4.4 — Automated mode could have been offered at intake.**
- After the user chose it at 20:57 local, 0.23 h of post-design and go-ahead holds had already been spent (phases 08 and 11, wait columns).
- Marginal: at most 0.25 h and 1–2 touchpoints. It could be one optional sub-question in the intake batch, alongside P3. Not ranked separately.

## 5. Findings: spawn and iteration budgets

**F5.1 — The Full budget was crossed at the rework, with no stop and no question to the user.**
- G1 orders the 36 non-iteration spawns and the 8 heavy resumes. The heavy resumes are placed approximately in their 02:35–07:25Z window on 11-25.
- The count reaches 32 with the Step 95 verifier (11-28 07:17Z). It crosses at spawn 33, "Held-surface acceptance scenarios (SQ-33)", at 07:54Z, and ends at 44 with the spec-archive spawn.
- No touchpoint mentions the budget (A §4). The calibration row records the overrun afterwards: "43 charged of 32 (over: the post-loop fixes, rework and close-out were spawned outside the loop)".
- The rule says "an overrun stops for a re-tier or a split" (`dec-412`). At Full after the verifier, none of its branches fits:
  - no tier exists above Full;
  - splitting a rework into a new slug only moves the count;
  - skipping the verifier is forbidden.
- The other overrun in the cohort, `step-loop-driver` (36 of 32), was authorised by the user (C §2).
- So in 2 of 43 pipelines the brake did not brake. In one of them it did not even surface. [certainty: high for the event; med for the general reading — n = 2 overruns]

**F5.2 — The loop's iteration budget never bound.**
- The driver reported 165 used of 202 (A §2.3). The calibration row says "165 of 223", an unexplained discrepancy (see §10).
- No `budget-exhausted` stop occurred, and every step finished within its attempt cap: 73 on attempt 1, 4 on attempt 2 (A §2.1).
- dec-429's design held: the loop's consumption stayed apart from the charged budget, so planning-agent spawns were not crowded out.

**F5.3 — Charged spawns before the loop were modest, and resumes carried the weight.**
- 16 of the 44 charged spawns came before the loop, 8 of them heavy resumes of the architect, the interface designer and the planner (all ≥ 250k; A §3.3).
- The 9.6 h idle before the spec resume expired the cache (B §3.2). Heavy resumes are exactly the cost dec-394 meant to make visible, and they were made visible.

**F5.4 — Since close-out, the tool and the record disagree.**
- `spawn_count.py` prints 209 today, because close-out deleted `ITERATION_LEDGER.jsonl`. The row's 43 or 44 comes from reconstruction (O.3).
- The budget's own evidence base, which dec-412 says the budget is recalibrated from, cannot be regenerated after close-out. → **P4**

## 6. Answers to §9

**Q3 — Was the tier right? Should the scope have been sliced? Was a lighter configuration available?**

- **Tier.** Full was right (F1.1). [certainty: high — every rule signal; calibration verdict "Full was right"; outcomes typical of the cohort]
- **Slicing.** Yes, it should probably have been sliced into two to four merges along the REQ groups (F1.2).
  - Slicing does not lighten ceremony per slice. Each slice keeps acceptance design, the loop gates, light review and a verifier.
  - It would most likely have moved detection earlier:
    - a verifier and a CI run on main per merge, where PL had one verifier at Step 95 and CI only after the single merge;
    - ESC-1 came in at Step 53 and was caught 57 h later in CI (B §1.3).
  - It would also have shortened the time to the first merge.
  - The trade-off: more merge go touchpoints, each about 43 minutes in PL, plus one verifier pass (about 0.6 h, phase 18) and one CI read (about 12 minutes) per slice. That would be partly offset by smaller per-slice rework.
  - [certainty: med on direction — detection earlier through mechanisms already defined; low on magnitude — the milestone-to-REQ mapping is not in the evidence]
- **The right moment.** The planning→implementation gate, the pre-mortem gate. That is the first point where step count and file sets are known, and it is already a touchpoint.
- **Lighter configuration.** Only automated mode, which was used, and a Standard override, which would merely have forced the split question. No lighter path that keeps quality was available by saying so (§2).
- **What is missing.** A planned slicing decision (P1). A per-task hackathon spine would trade detection and is rejected (§9).

**Q6 — Which artifacts changed an outcome, and which could be generated or validated when written?**

- See §3. The consumed-and-changed set is the acceptance artifacts, the plan, the prompts, the handoff, the verification report and the SQ record.
- Records repaired after the fact:
  - SQ-27..32, SQ-34 and SQ-07, which a commit-time check could guarantee (P2);
  - traceability, which could be generated (P7);
  - the calibration tally and enum, which could be generated and validated (P4);
  - plan amendments, which could be validated (P6).
- Nothing can be dropped on this evidence: no unconsumed artifact has a guard (dec-378).
- [certainty: high for the repaired list; low for any drop]

**Q7 — Which touchpoints could be batched or pre-authorised without lowering control?**

- Two environment-restore stops (29.3 h, 52% of touchpoint wait). The pre-authorisation can be offered at intake, pinned to hashes and reported afterwards (P3). The user already made exactly this choice at I2.
- The automated-mode choice, as an optional intake sub-question (≤ 0.25 h).
- Everything else must stay: 8 decisions of substance and 3 ask-first items.
- The removal decision can only be moved earlier, through detection at design.
- [certainty: high that P3 keeps control (revealed preference); med on the saving (prevention may remove the incidents first)]

**Q10 — The verdict.** See §7.

**Touching Q1 and Q8 from this vantage.**
- Of the 110.6 h wall, 55.7 h was idle (A §1.2).
- The governance-controllable part of the idle time is the 29.3 h of restore waits. The rest is nights and the user's absence, which I see no reason to treat as process cost.
- Prevention of the incidents belongs to the verification lens, which owns hermetic environments. P3 is the governance complement for when prevention fails.

## 7. Proportionality verdict

**Ceremony: mostly yes, it had to be that way. Wall-clock: no.**
- The Full tier and the per-step ceremony were proportionate to a scope that could delete user data and reach the host, and they paid for themselves:
  - 61 light-review findings, including two data-loss shapes;
  - 17 outer-loop catches;
  - 12 Spec Questions found before code.
- About half of the 110 h was idle. The largest controllable block of it, 29.3 h, was two incident-restore questions, not ceremony.
- What was not proportionate:
  - **Scope.** It shipped as one merge of 95 steps, never sliced, because no point in the process asks the question.
  - **Records.** Five records were repaired after the fact, at the most expensive moment.
  - **Budget.** The spawn budget silently became a record at Full after the verifier.
- **Marginal gains without lowering quality:**
  - a planned slicing decision (P1);
  - a commit-time Spec-Question guarantee (P2);
  - a hash-pinned restore pre-authorisation offered at intake (P3);
  - close-out records generated by tools (P4).
- [certainty: med — n = 1; the outcome comparison with 42 priors is descriptive only]

## 8. Proposals (ranked, §8 template)

### P1 — Planned slicing decision at the pre-mortem gate (milestone merges using the existing split procedure)

- **Problem.**
  - Scope:
    - one merge after 95 steps and 98.6 h from spec to merge (C §2), against a Full median of 18.6 h;
    - a single verifier at Step 95, which caught the design-originated SQ-33 after about 70 steps and 2.9 days;
    - CI after the single merge, which caught ESC-1 after 42 steps and 57 h.
  - Process:
    - one 3.5-day loop phase with no handoff boundary and three automatic compactions at about 967k (F1.4);
    - split reachable only through a budget overrun (F1.3).
- **Change.**
  - The implementation-planner gains a decomposition rule. When the plan exceeds a size threshold, it names candidate merge points at milestone ends where `main` stays coherent (for PL, REQ-14 "no flag day" makes this plausible), each with the REQs and ACs it closes. A proposed threshold is more than 2× the Full plan-step median (about 42 steps) or REQ groups with disjoint file sets.
  - At the pre-mortem gate, an existing touchpoint, the orchestrator offers "single merge" or "staged merges" as one sub-question.
  - Staged merges reuse `coordination-details.md § When the next spawn would exceed the budget`, option 2 (split):
    - deferred-AC note in `SYSTEMS_PLAN.md § Spec Notes`;
    - a new slug per slice;
    - a verifier per slice;
    - the merge go (ask-first) per slice, and a CI read after each merge.
  - Spec, acceptance design and interface design still run once for the whole scope, so interface churn across slices is avoided.
  - Files touched: `agents/implementation-planner.md` (decomposition contract), `coordination-details.md § Spawn Budget` (the split trigger generalised from "overrun" to "overrun or planned"), and the plan validator if one exists.
- **Expected saving.**
  - Time to first merge in PL: from about 108 h (T0 to the 18:51Z merge) to perhaps 45–60 h, if M0–M2 had formed slice (a). This is an extrapolation from the phase table (M2 ended near 11-26 08:24Z, about 50 h after T0); the milestone-to-REQ mapping is unverified.
  - Total wall: roughly neutral, between −5 h and +3 h. It adds about 1 h of verifier and CI per extra slice and one merge touchpoint each, against smaller per-slice rework and earlier escape detection.
  - Agility gain as the user defined it ("wall-clock to a merge"): yes, for the first merge.
- **Quality.**
  - Touches the verifier, CI on main, light review (unchanged) and acceptance design (unchanged, done once).
  - Detection moves earlier: one or two extra verifier passes and CI runs at intermediate points. SQ-33 (REQ-02, slice a) would have faced a verifier at the end of slice (a) instead of Step 95.
  - Residual risk 1: a partial feature merged to main. Mitigated by the coherence requirement at a merge point, with the verifier grading each slice against its own ACs.
  - Residual risk 2: cross-slice interface regressions. Mitigated by the whole-scope acceptance kit staying in `tests/acceptance`, so later slices run earlier slices' scenarios.
- **Executable guard (dec-378) and reversal trigger.**
  - Guard: a plan check that fails when a plan over the threshold has no `Merge points:` line (either `single — <reason>` or a list). Golden cases: a 95-step plan with the line passes; one without it fails.
  - Reversal trigger: across the next three plans over the threshold that choose staged merges, revert if interface-mismatch rework per slice exceeds that of single-merge pipelines of similar size. Rework here means SQs raised after the first production commit plus `[BLOCKED]` stops per REQ, cohort medians from C §2. Also revert if any staged merge leaves `main` red for a reason the slice's verifier passed.
- **Interactions.**
  - Extends dec-394 and dec-412: split becomes a planned option, and the budget numbers are unchanged.
  - Each slice gets its own derived iteration budget under dec-429.
  - dec-409 is untouched: acceptance design runs once.
  - dec-387: each slice boundary becomes a phase boundary where `/handoff` fires.
  - Always-loaded tokens: 0, since the content goes to the planner agent and a reference. Baseline 20,185 of 25,000 (measured today). If a one-line pointer were added to the protocol's tier block, measure it first.
- **Size and tier.** A Standard-tier change (1 agent, 1 reference, 1 check). Confidence: med on direction, low on magnitude.

### P2 — Commit-time Spec-Question record check (the guarantee the rule says is missing)

- **Problem.**
  - SQ-27..32 were recorded 208–807 minutes late (median 358), all in one write at the verifier's finding. SQ-34 was 17 minutes late, SQ-33 stayed `pending`, and SQ-07 was never written (B §2).
  - The verifier's first-pass findings included "7 outer-loop commits after the first production commit with no SQ" plus a records residual at re-verification (B §1.2).
  - The rule text concedes the gap (`coordination-details.md § Spec-Question Routing`, last bullet).
- **Change.**
  - A stdlib script, e.g. `scripts/check_outer_loop_commit.py`. It reuses the path classes and the first-production-commit definition already written for the verifier's commit-order check (`agents/verifier.md`, check 4).
  - The orchestrator runs it on its own test-only commits and the driver at `record`. It refuses a commit that changes an outer-loop file after the first production commit unless one of two things is true:
    - the same commit's `ACCEPTANCE_TESTS.md` carries an answered SQ naming that file;
    - the step is a planned driver-binding step.
  - `Resolved in:` is filled by a follow-up amend check.
- **Expected saving.**
  - Record latency falls from a median of 358 minutes to 0.
  - It removes the verifier's process FAIL class and the records residual group, which is one of the two re-verification groups in PL.
  - About 0.1–0.5 h of rework and one re-verification cause (estimate from B §1.2).
- **Quality.**
  - Touches the SQ record and the verifier's commit-order check. The check stays, as defence in depth.
  - Detection moves from Step 95 to commit time.
  - Residual risk: false refusals while repairing a driver. Mitigated because the refusal message names the SQ to append.
- **Guard and reversal trigger.**
  - Guard: the verifier's existing golden bad and good cases become the script's tests.
  - Reversal trigger: if the check produces more than 2 false refusals per pipeline over the next three Standard/Full pipelines, or if the verifier still finds unrecorded outer-loop amendments (the check is leaky), redesign it.
- **Interactions.**
  - Implements what the dec-409 acceptance stage's rules already require; no ADR is superseded.
  - It generalises to managed projects (any project with `tests/acceptance`).
  - Always-loaded tokens: 0.
- **Size and tier.** Lightweight to Standard. Confidence: high that detection moves earlier (mechanical, and the rule's own words); med on the saving.

### P3 — Hash-pinned environment snapshot at intake, plus an optional restore pre-authorisation in the intake batch

- **Problem.**
  - Two restore questions cost 1,759 minutes (29.3 h) and two touchpoints, with the pipeline idle throughout (F4.1).
  - The orchestrator made at least ten manual `ls`/`shasum` checks of the main checkout's hooks and three `~/.praxion` checks after I1 (A §5).
- **Change.**
  1. A read-only script snapshots the environment the scope can reach. For PL that is `.git/hooks/*` hashes, the `merge.*` keys in `.git/config` and the existence of `~/.praxion`. It runs at the Intake Clarity Gate when the scope includes writers of hooks, git config, the installer or the home.
  2. The same script, in `--verify` mode, replaces the orchestrator's manual checks after each return. This moves detection from manual to mechanical.
  3. One optional sub-question in the intake `AskUserQuestion` batch: "If the pipeline changes these, may I restore this exact snapshot and tell you afterwards?" The ask-first list is unchanged for anything outside the snapshot.
  - Files touched: `goal-disambiguation` skill (one sub-question pattern) and one script. The user's standing policy stays theirs to amend; this proposal does not touch it.
- **Expected saving.** Up to 29.3 h wall and 2 touchpoints in PL. This is an upper bound: prevention, from the verification lens's hermetic-environment work, may remove the incidents altogether.
- **Quality.**
  - No detection mechanism is weakened. Incident detection becomes scripted after every return instead of by hand.
  - Residual risk: restoring masks a recurring cause. Mitigation: every restore is logged as an incident in `LEARNINGS.md` and the calibration row. A second restore in a pipeline stops for a root-cause step, which matches what happened after I2: prompts forbade writing verbs.
- **Guard and reversal trigger.**
  - Guard: tests of `--verify` on a fixture checkout with a tampered hook (bad case) and an untouched one (good case). Restores verify hashes after writing.
  - Reversal trigger: any restore that reaches a path outside the snapshot, or a user statement that a restore surprised them.
- **Interactions.**
  - dec-235 and dec-249: one more sub-question in an existing batch, no new gate.
  - The standing policy's "touching my environment" item stays ask-first. The pre-authorisation is the user's own opt-in, the same one they gave at I2.
  - Always-loaded tokens: 0. Generalises to managed projects whose pipelines touch installers or hooks.
- **Size and tier.** Lightweight. Confidence: high that control is kept (revealed preference); med on the saving.

### P4 — Close-out records generated by tools and validated when written (spawn tally, calibration enum, budget overrun surfaced)

- **Problem.**
  - The tally was reconstructed: the tool prints 209 against a true 43–44 (O.3), and 6 of 27 cohort hand tallies are off (C §5).
  - The PL calibration row has no Retrospective enum word and was written by the agent that chose the tier. The validator passes it (§3).
  - The Full budget was crossed at 07:54Z on 11-28 with no stop and no question, and was recorded only afterwards (F5.1).
- **Change.**
  1. Before the `.ai-work/` deletion step of the Pipeline Completion Checklist, run `spawn_count.py --slug <slug> --json` and write its `charged` and `iterations` figures verbatim into the tally cell of the calibration row. `clean_work_safety.py` blocks deletion until the row exists with that figure.
  2. `check_state_ledgers.py` validates that, for calibration rows dated after a cutover, the first token of Retrospective is in the enum. The enum is read mechanically, so this is a correctness invariant, not a style limit (memory `feedback_soft_limits_never_block`).
  3. In `coordination-details.md § Spawn Budget`: an overrun after the verifier at Full, where no re-tier or split branch applies, is reported in the next ask-first touchpoint (the merge go), not silently recorded. That batches it and adds no new interruption.
- **Expected saving.** Removes the reconstruction work this study and every cohort study needs (E3 rebuilt the WAL counts for all driver-era rows). PL itself saves little. The calibration instrument gains variance and fidelity, which is the path dec-378 names for the log to become a guard.
- **Quality.** Touches the calibration log and the budget. Detection is improved: an unflagged overrun now reaches the user at an existing touchpoint. No residual quality risk.
- **Guard and reversal trigger.**
  - Guard: validator golden cases (a row without the enum fails after the cutover) and a cleanup-gate test.
  - Reversal trigger: if the enum check refuses more than one legitimate row per month (prose verdicts with good reason), make it advisory.
- **Interactions.**
  - Narrows dec-412's "an overrun stops for a re-tier or a split" for the case where neither applies. New evidence for that: F5.1, a case dec-412's Considered Options did not foresee, since its options only weighed the numbers.
  - dec-429: the tally is read while the ledger still exists.
  - Always-loaded tokens: 0.
- **Size and tier.** Lightweight. Confidence: high for (1) and (2); med for (3), since it rests on 2 overruns in 43 pipelines.

### P5 — (merged into P4 (3); no separate proposal)

### P6 — Validated plan amendments (marker preservation, exact Files membership, undeclared-path report)

- **Problem.** About 15 orchestrator slips (B §1.2, as reported):
  - marker dropped on Steps 41 and 76;
  - substring Files match;
  - nine hand commits of leftovers;
  - new directories left untracked.
- **Change.** A small amend helper, or a check run by `next`, that refuses a step block without its `**Implementation**:` marker and matches Files by exact backtick entry. The `record` envelope lists untracked or changed paths under declared directories that the commit left out.
- **Expected saving.** About 15 manual slips, and the hand commits they caused. The time cost was not measured (B: "as reported").
- **Quality.** The gate and reconciler are unchanged. Undeclared paths are detected at record time instead of by `git status` habit.
- **Guard and reversal trigger.**
  - Guard: golden cases for each slip shape.
  - Reversal trigger: if the check refuses an amendment the driver would otherwise process correctly.
- **Interactions.** dec-427, dec-428 and the driver's step schema. This overlaps the flow and verification lenses and should be reconciled with them at synthesis. Always-loaded tokens: 0.
- **Size and tier.** Lightweight. Confidence: med (the slip counts are self-reported).

### P7 — Traceability derived at archive time, hand entries kept as overrides

- **Problem.** 166 implementer writes to `traceability.yml`, plus two charged planner spawns to reconcile and re-point it (§3).
- **Change.** At archive, derive REQ→test nodes from the plan's per-step REQ tags joined with the test nodes each step's trailer-carrying commits added. Hand entries override the derived ones. REQ ids stay out of code, as `id-citation-discipline.md` requires.
- **Expected saving.** Up to 2 charged spawns and most implementer write turns, if derivation reaches parity.
- **Quality.** The verifier's coverage checks are unchanged. Risk: steps that touch several REQs map too broadly.
- **Guard and reversal trigger.** A parity test of the derived matrix against PL's archived matrix (791 inner-loop and 131 outer-loop nodes) before adoption. Reverse if parity is below 95%.
- **Size and tier.** Standard. Confidence: low (feasibility not probed).

## 9. Considered and rejected (reported, never ranked)

- **Per-task hackathon spine inside Praxion's checkout, or a reverse escape ("run this one task light").** It trades detection. The spine turns off SDD, drops acceptance design and calls the test-engineer only on request (`hackathon-mode.md:113-146`), which loses the sources of SQ-01..29. Turning the mode on means editing settings, which is on the ask-first list, and it is project-wide: two concurrent sessions would have switched. dec-189's v3 option shows a fixed pipeline is not adaptive. Nothing here argues for the spine on a destructive-operations scope.
- **Ralph-lite for PL.** Out of its contract (one behaviour, Lightweight).
- **Tier override to Standard as a lightening.** It saves one spawn (the context engineer) and forces the split question at Step 1 through the budget. It is the slicing decision by accident; P1 asks the question directly.
- **"Large scope, light ceremony" tier.** No cohort case exists to calibrate it (C §4). Applied to PL it would have removed light review or outer-loop catches that found data-loss shapes. Parked as an evidence gap.
- **Conditional pre-authorisation of merge, release or spend.** It contradicts the standing policy as written and lowers control.
- **Raising the Full budget to fit PL.** A counting move with no quality gain; dec-412 already warns the brake is weak.
- **Merging `WIP.md` into the plan.** dec-395 declined this on measured criteria, and there is no new evidence.
- **Dropping `CONTEXT_REVIEW.md`, `LEARNINGS.md`, `CONSULT_COSTS.md` or `FOLLOW_UPS.md` for low read counts.** No guard exists (dec-378). `FOLLOW_UPS.md` is consumed by the cleanup gate. `LEARNINGS.md`'s effect is unmeasured.
- **Suppressing the restore stop without the user's opt-in.** It lowers control. P3 keeps the opt-in.

## 10. Divergence map

| Claim | Source A | Source B | Reading |
|---|---|---|---|
| Iteration budget | Driver: "used 165, budget 202" (A §2.3; tier 2, tool output) | Calibration row: "165 loop iterations of 223" (tier 3, orchestrator prose) | Unreconciled. Possibly a budget recomputed after a replan. [certainty: low — no ledger survives] |
| Charged spawns | E1: 44 | E3: 43 (reconstruction) | Agree within 1 (O.3). I use 44 for the G1 timeline. |
| Compactions | Brief: eight | Transcript: 4 (A §3.4) | The transcript wins (tier 1 artifact). |
| Calibration verdict author | `calibration-procedure.md:121`: the verifier writes it at Standard/Full | PL row: Source `orchestrator`, no enum | A compliance divergence, not an evidence conflict. P4 addresses it. |
| Removal decision as a "decision of substance" | E1's classification | This lens: substance, but late-detected | Both hold. It stays with the user, and its timing is a detection issue. |

## 11. Evidence gaps that block a conclusion

- **The milestone-to-REQ mapping** is not in the evidence, so P1's time-to-first-merge figure is an extrapolation.
- **Outcome effect of `LEARNINGS.md`, `CONTEXT_REVIEW.md` and `CONSULT_*.md`**: no evidence either way. No drop is possible.
- **Quality effect of mid-loop automatic compactions** (three at about 967k). No defect was attributed to a compaction. The standing policy's "session context under 250k (median) at a spawn" was not measured for the orchestrator, only its daily maximum.
- **Whether the orchestrator read the budget at the crossing**: the exit code of `spawn_count.py` around 07:54Z on 11-28 was not extracted.
- **A planner spawn estimate at the pre-mortem gate** (dec-394 clause 3): whether one was stated is not recoverable, since `WIP.md` was deleted.
- **Cohort slicing counterfactual**: no prior pipeline was staged, so P1's reversal trigger has no baseline for staged pipelines yet.
- **User time in the two concurrent sessions** (A §0.1) confounds every waiting figure.

## Sources

- `.ai-work/process-agility-study/STUDY_BRIEF.md` §1, §2, §5, §8, §9.
- `.ai-work/process-agility-study/EVIDENCE.md` Parts O, A (§1–§5), B (§1–§3), C (§1–§5); `tables/e1_agents.csv`, `e1_touchpoints.csv`, `e2_artifact_access.tsv`, `e3_lighter_configs.csv`.
- `tmp/process-agility-study/scripts/lens-governance/g1_charged_timeline.py`, `g2_touchpoints.py` (this lens).
- `rules/swe/swe-agent-coordination-protocol.md`; `skills/software-planning/references/coordination-details.md` (§ Tiers, § Spec-Question Routing, § Spawn Budget, § Conversation Checkpoints, § Automated mode, § Pipeline Completion Checklist); `tier-templates.md`; `artifact-inventory.md`; `skills/spec-driven-development/references/calibration-procedure.md`; `claude/canonical-blocks/hackathon-mode.md`; `agents/implementation-planner.md`; `agents/verifier.md`; `rules/swe/id-citation-discipline.md`.
- ADRs: dec-378, dec-394, dec-395, dec-412, dec-413, dec-429, dec-387, dec-464, dec-511, dec-189, dec-262, dec-341, dec-235 and dec-249 (titles).
- `~/.claude/projects/-Users-fperez-dev-praxion/memory/user_standing_policy.md`, `project_lifecycle_pipeline.md`, `feedback_no_reduction_for_its_own_sake.md`, `feedback_soft_limits_never_block.md`.
- `.ai-state/calibration_log.md` (PL row); `.ai-state/specs/SPEC_project-lifecycle_2026-11-28.md` (REQ headings).
- `tmp/process-agility-study/prior-programme-report-summary.md`; `docs/independent-analysis/process-economy-roadmap.md`; `.ai-work/_harvest*/` LEARNINGS (grep).
- Commands run, all read-only: `python3 scripts/measure_token_budget.py` (20,185 / 25,000) and `python3 scripts/check_state_ledgers.py --json` (no calibration findings).

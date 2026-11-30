# Flow Lens: process-agility-study

**Completed phases**: 0 scoping, 1 value-stream map, 2 batch and queueing (F7 included), 3 DORA appraisal, 4 answers, 5 verdict, 6 proposals, 7 rejected, 8 gaps

Lens: flow (value stream, theory of constraints, Reinertsen batch and queue economics, DORA small batches). Independent: I read no other lens output, no synthesis or adversary file, and not the withheld prompt. Method files read: `calibrated-confidence.md`, `evidence-appraisal/SKILL.md`, `applied-statistics/SKILL.md` (n = 1 pipeline against a 42-pipeline observational cohort, so I make no effect claims; the cohort numbers are descriptive).

New computations for this lens live in `tmp/process-agility-study/scripts/lens-flow/`:
- `flow_metrics.py`, with output in `flow_metrics.out.json`. It computes F1 to F6: the stage roll-up, the human-queue causes, the record time by request kind, the per-step cycle and gate floor, the overlap bound, and the cohort rank correlations.
- `batch_union.py`, with output in `batch_union.out.json`. It computes F7, the derived scope over the union of k consecutive steps.

All other numbers cite EVIDENCE.md.

## 0. Interpretation and assumptions

- **Interpretation.** I map where the 110.6 h from first prompt to release went and name the constraint. I appraise the small-batch claim, answer Q1, Q4 (flow side), Q8 (flow cost) and Q10, and propose only changes that keep detection or move it earlier.
- **A1: critical path ≈ wall-clock.** The pipeline ran strictly serially, so the critical path is the wall-clock. Four mechanisms make it serial:
  - the loop keeps one request in flight (`skills/step-loop/SKILL.md`, rule "Keep one request in flight");
  - the gate runs its pockets one after another (`scripts/_step_loop_io.py` `run_in_order`; also `_harvest/per-step-gate/LEARNINGS.md`: "root 824.7 s, then eval 544.1 s");
  - every `needs-human` stop halts the loop (SKILL.md exit-2 row);
  - the whole-suite checkpoint ran after the last step (EVIDENCE A §2.3).

  So nothing ran beside anything else on the pipeline's path, and the critical path is the sum of its parts. [certainty: high — driver code and the one-request rule, plus E1's union arithmetic leaves 0 s of (b) outside (a)]
- **A2: a gap ended by the user's answer is queue time in front of the human**, whether the user was asleep, at work or in another session. E1's 60-min boundary puts 98% of those hours in "idle" (A §1.4). For flow purposes I re-cut them by *what the item was waiting for* (F2). E1's (c)/(d) figures stay valid as stated.
- **A3: subagent reasoning time ≈ 18.02 h − 1.65 h of subagent pytest and checks**, which is 16.4 h (A §1.2). Unions overlap slightly, so the orchestrator's own non-gate time (8.1 h) is a remainder, ±0.5 h.
- **A4: F7 inherits O1's approximation**: the resolver runs at today's tree, not at the step's commit (O.2).
- **Objection registered:** the brief asks for "the constraint". The evidence shows two constraints at two levels, one over wall-clock and one over machine time. Collapsing them into one would misdirect the proposals, so I report both.

## 1. Value-stream map and constraint

### 1.1 Stages (F1, from `e1_phases.csv`; EVIDENCE A §1.3)

| Stage | Wall h | Machine (a) h | of which test/gate (b) h | Waiting on user (c, ≤60 min) h | Idle (d) h | Main content |
|---|---|---|---|---|---|---|
| A. Pre-loop: intake → plan, phases 01–11 | 22.72 | 3.60 | 0.93 | 0.33 | 18.78 | spec 12.8 min, AD 16.5 min, design 10.6 min, plan 78.5 min of machine time (B §3.4); two long user waits |
| B. Loop M0–M5, phases 12–17 | 73.97 | 43.97 | 26.60 | 0.25 | 29.75 | 77 driven steps; I1/I2 restore waits (5.7 h, 23.6 h) sit inside M2 and M4 |
| C. Post-loop: verify → release, phases 18–25 | 13.91 | 5.99 | 1.56 | 0.71 | 7.20 | verifier 0.61 h, rework, checkpoint 1.53 h, post-merge CI 1.60 h; removal-decisions wait 7.2 h |
| **Total** | **110.59** | **53.57** | **29.11** | **1.29** | **55.73** | |

**Reading.** The design ceremony the user perceives as heavy cost little flow time. Pre-loop machine time was 3.6 h (3.3% of wall), and acceptance design start to plan commit took 127.9 min (B §3.4). Spec and design stages are not the constraint. [certainty: high — event-bounded phases, E1 and E2 agree]

### 1.2 Critical path by mechanism (Q1; F2 and A §1.2)

| Mechanism on the path | Hours | Share of wall | Source |
|---|---|---|---|
| **Human queue, process-induced by incidents**: I1 and I2 restore questions (shared hooks rewritten by a live `apply` in the linked worktree) | **29.32** | 26.5% | F2; A §5 I1, I2 |
| Human queue, decisions of substance in the pipeline: spec questions 9.46 h; removal behaviour at rework 7.20 h, a late discovery | 16.66 | 15.1% | F2; A §4 |
| Human queue, pre-pipeline intake: the night after the review 8.04 h (scope widened to uninstall); review decisions 1.29 h | 9.33 | 8.4% | F2 |
| Human queue, policy stops and short waits: merge-and-release go 0.71 h; paid-run card 0.25 h; user-ended waits under 15 min 0.33 h (56.59 − 56.26) | 1.29 | 1.2% | F2; A §1.2, §4 |
| Unexplained gap | 0.43 | 0.4% | A §1.3 |
| **Test and gate runs** (step-loop driver `record`/`next` calls 26.34 h, of which `record` 25.66 h; the rest are subagent pytest and checks) | **29.11** | 26.3% | A §1.2 |
| Subagent reasoning (implementers, verifiers, designers; non-test) | ≈16.4 | 14.8% | A §1.2, A3 |
| Orchestrator's own work outside gates (relay, plan amendments, incident handling, rework, merge) | ≈8.1 | 7.3% | remainder |

The table sums to 110.6 h. Split three ways as the brief asks:
- **machine time** 53.6 h (48%: 29.1 h tests and gates, 24.5 h agents);
- **waiting on the user** 56.6 h (51%), of which 29.3 h waited on two questions whose only safe answer was "restore". The user then pre-approved restores: after I2 no such question recurs (A §5);
- **truly idle** 0.4 h.

**Against the cohort.** PL's subagent-active share of wall was 0.18, against a prior median of 0.30, and its wall minus gaps over 2 h ranks 42 of 43 (C §2 summary). So PL waited proportionally more than its peers. The cohort has no cause split for its waits, so I cannot say whether incident queues recur (§8 gap). [certainty: med — the cohort metric excludes orchestrator and gate time (C §1), so the shares compare like with like only for subagents]

### 1.3 Inside the loop: the per-step cycle (F3, F4)

- Over the 77 driven steps, gate (`record`) time was 25.66 h and labelled agent time 12.84 h. **The gate is 66.6% of the serial agent-plus-gate cycle.** [certainty: high — driver call durations]
- **Review records run no gate.** The 37 review `record` calls took 0.05 h in total (median 4.2 s). Implement records took 22.83 h over 250 calls, and revise records 2.78 h over 25 calls. Light review is almost free on the flow: 4 s of record time plus 2.40 h of verifier agents, for 61 findings (B §1.2). [certainty: high]
- **The gate has a fixed floor.** On the 32 steps with a single iteration, gate time was min 18 s, Q1 418 s, median 440 s, Q3 664 s. Gate time barely tracks the change:
  - Spearman rho = 0.21 against lines changed;
  - rho = 0.54 per iteration against derived-scope test files;
  - rho = 0.71 against iterations, since each implement or revise record runs a gate.

  One cause, reproduced read-only: three unrelated two-file steps (14, 24, 45) each select **the same 192 root test files**. For step 14 the root-pocket selections (counted with overlap) were 142 via import, 123 declared, 74 path-literal and 1 self, against `scripts/_contract_blocks.py`. The whole-repo scanners (`**`, `**/*.py` entries in `tests/declared-deps.toml`) and the broad import fan-in of `scripts/` add to every step's run. With about 97 gate runs (81 implement attempts and 16 revisions), the floor alone is ≈97 × 418 s ≈ 11.3 h of the 25.66 h. **The gate behaves as a per-step transaction cost, not as a cost proportional to the change.** [certainty: med — the floor also includes the driver's commit and commit hooks, which the transcript cannot split from the test run (A §1.1, §6.1); the 192-file reproduction is at today's tree (A4)]
- Light-review feedback is fast: median 0.45 h from attempt start to verdict (B §1.1). The in-loop feedback loops are short. The long loops are the ones that leave the machine: the user, CI on Linux, and the verifier at the end.

### 1.4 The constraint (theory of constraints)

**Over wall-clock, the constraint is the queue in front of the one human.** It holds 56.6 h (51%), and nothing else runs while it waits (A1). Its composition matters more than its size:
- **52% of it (29.3 h) was not a decision.** It was an environment-repair confirmation the process itself created (I1, I2).
- 29% (16.7 h) was genuine decisions of substance. One of them (removal behaviour, 7.2 h) arrived at rework, overnight, because the discrepancy surfaced only at the end-of-loop verifier.
- The human was also shared: two other sessions ran in the same window (A §0.1), a confound for every wait figure.

[certainty: high on the hours; med on "only safe answer" — the user's own later pre-approval is the evidence, A §5 I2]

**Over machine time, the constraint is the step gate.** It holds 54% of active time and 66.6% of the loop's serial cycle, with a fixed ≈7-min floor per run and pockets run in order.

Applying the five focusing steps:
1. **Identify.** Done above.
2. **Exploit the human constraint.** Never spend the human on a question with one safe answer, and ask while the human is present. The arrival times show the effect: the AskUserQuestion calls made while the user was active were answered in 0.5–17 min, and those made after the user left took 5.7–23.6 h (A §4). [certainty: med — n = 7 questions, and presence is inferred from message timing]
3. **Subordinate.** Steps that do not need the human's answer should not stop for it. That held for I1/I2 only after repair, since a disturbed hook set affects every later commit.
4. **Elevate.** Prevent the incidents (hermetic probes). Move discovery of substance decisions earlier, while the human is present, rather than at the end of the loop.
5. **For the gate.** Exploit it by overlapping it with agent work (F5) instead of shrinking what it runs. Elevate it through selection precision, which is the verification-economics lens's ground. The flow lens notes only that the floor is a per-step transaction cost.

## 2. Batch size, queueing and WIP (Reinertsen)

### 2.1 Batches

- **Step batch.** There were 95 plan steps (77 driven). Median churn per driven step was 512 lines, and 50 of 77 steps exceeded 400 lines. **All 23 light-reviewed steps exceeded 400 lines (median 757).** Source: `e1_steps.csv`, computed in this lens. By code-review size norms these are already large batches. [certainty: med — the 200–400 LOC review-effectiveness range is a tier-3 industry study (SmartBear/Cisco), cited as context, not as a guard]
- **Integration batch.** There was one integration with the real environment (main, Linux CI, a runner with no plugin registry) after 98.6 h: 186 loop commits, 417 files, +43,923/−13,667 (B §4). **CI never ran on the branch** in PL or in 43 of 43 cohort pipelines (O.3; C §1). By DORA's own definition, a batch is not complete until it is integrated and feedback has begun, and more than a week is too big. PL was one four-day batch, made of 92 locally gated sub-commits.
- **Checkpoint batch.** Widened pockets wait for one end-of-loop checkpoint (dec-523). In PL it took 33 min and came back red: 2 tests out of 22,878 (A §2.3; B §1.2).

### 2.2 Queues and WIP

- Loop WIP is 1 by rule, so no queue forms in front of the gate. The gate's cost is paid instead as **idle agent capacity**: while the gate runs, no agent works, and while an agent works, no gate runs. That is the serial coupling F5 prices.
- The queue in front of the human held at most one item at a time, but each item blocked the whole pipeline. A single-server queue at high utilisation with a blocking discipline is Reinertsen's worst case: queue time dominates cycle time, as it did here (51%). [certainty: med — the queueing model is a qualitative fit (tier 3 framework), not fitted]

### 2.3 Cost of delay and the serial loop (F5)

- If the next step's agent could run while this step's gate runs, the hideable time is at most Σ min(gate_N, agent_N+1) = **9.86 h**, or 25.6% of the 38.5 h serial agent-plus-gate cycle.
- This is an **upper bound**. It ignores:
  - dependency stalls;
  - CPU contention between the gate's `-n auto` xdist workers and an agent's own test runs (706 subagent pytest calls, 1.54 h; A §1.2);
  - rework when a gate turns red behind the speculative step. That rate is about 7 of ≈97 gate runs: 4 retried attempts and 3 revisions that failed (A §2.1, §2.3).

  [certainty: med on the bound (arithmetic on recorded durations); low on what an implementation would realise]

### 2.4 Larger batches at the gate: what the scope union says (F7)

F7 (`batch_union.py`) re-runs the resolver over the union of the changed files of k consecutive driven steps, within each milestone, at today's tree (A4):

| Gate per | Gate runs (windows) | Test-file selections, summed | vs per step | Windows widened |
|---|---|---|---|---|
| step (k = 1; O1) | 77 | 27,815 | — | 3 |
| 2 steps | 40 | 15,447 | −44% | 3 |
| 4 steps | 22 | 9,407 | −66% | 3 |
| milestone | 6 | 3,417 | −88% | 1 |

Widened pockets list no files, so all rows under-count full-pocket runs equally.

**Reading.** Consecutive steps select heavily overlapping scopes, the constant floor set of §1.3, so per-step gating re-runs the same tests many times. Translated into time only through the floor: 37 fewer runs at k = 2 save ≈37 × 418 s ≈ 4.3 h, and k = 4 saves ≈6.4 h of the 25.66 h.

[certainty: low on hours — the floor includes commit hooks, which batching would not remove if steps still commit one by one. Med on the overlap itself.]

This is the transaction-cost side of Reinertsen's U-curve. The holding-cost side is detection latency and attribution, which §7 weighs. Because batching the gate moves detection later, it is reported as a trade, not ranked.

## 3. Appraisal of imported claims

| Claim | Source and tier | What was measured, by what design, on what population | How far it transfers to an agent pipeline merging into one repository | Weight I put on it |
|---|---|---|---|---|
| "Smaller batches improve speed and stability together" | DORA research programme and *Accelerate* (Forsgren, Humble, Kim 2018); tier 2–3. Primary 2024 PDF not readable by the fetch tool (size limit); the capability page was read | **Measured:** self-reported survey responses from practitioners. They covered delivery performance (deployment frequency, lead time, change failure rate, time to restore) and self-rated capabilities, "working in small batches" among them. **Design:** repeated cross-sectional surveys; latent constructs and path analysis. DORA itself speaks of "predictive pathways", i.e. association, not causation (dora.dev/research, fetched 2026-11-28). **Population:** self-selected respondents from human teams deploying services to production | **The mechanism transfers. The effect size does not.** What transfers is that feedback from the real integration environment arrives only when you integrate, so a smaller integration batch shortens the loop from defect to signal. PL shows this directly: ESC-1 was introduced at Step 53 and caught 57 h and 42 steps later, on the first CI run (B §1.3). What does not transfer: the cross-organisation correlation of speed and stability, production deployment as the unit, and human review queues. DORA defines small as "into trunk at least once per day" (capability page). PL's locally gated step commits are small in size but are not integrations | I use the mechanism, supported by PL's own escape data. I use no effect size. [certainty: med — design-limited (observational, self-report) and indirect (population)] |
| DORA 2024: rising AI adoption is associated with −1.5% throughput and −7.2% stability, and the authors suspect larger batches | DORA 2024, via the Google Cloud announcement and secondary write-ups (InfoQ, DX); tier 2 for the figures, tier 3–4 for the batch-size reading | Survey association per 25% rise in adoption. The batch-size link is the authors' and commentators' hypothesis, not a measured mediator | By analogy only: agents generate large changes cheaply, and PL's steps are large (§2.1) | Context, not load-bearing. [certainty: low — hypothesis plus secondary sources] |
| Reinertsen, *Principles of Product Development Flow* (2009): batch-size U-curve (transaction vs holding cost); queues dominate cycle time; cost of delay | Practitioner synthesis of queueing theory; tier 3 | Analytic models and case reasoning, not an empirical trial | It is a framework for reading our own measurements: a fixed gate floor is a transaction cost, defect-signal delay is a holding cost. I draw no number from it | Lens only. [certainty: med as a framework] |
| Goldratt, theory of constraints (identify, exploit, subordinate, elevate) | Tier 3 management framework | No empirical design | It organises §1.4. The constraint is identified from our own hours, not from the theory | Lens only |
| Our own cohort: does size go with post-merge fixes? (F6) | This study's E3 table; descriptive | Spearman over priors: rho(lines, post-merge fix commits) = 0.52 (n = 30); rho(plan steps, fixes) = 0.14 (n = 40); rho(wall, fixes) = 0.07 (n = 40); rho(lines, failed main test runs) = 0.19 (n = 30) | It cannot support an effect claim. The fix rule counts fixes that touch the pipeline's files, so more lines and files raise the count mechanically. Time trend and scope kind also confound it (C §5) | None beyond "not inconsistent". [certainty: low — confounded, partly mechanical] |

## 4. Answers to the §9 questions in this lens

### Q1: Where did the time go?

See §1.2. Of the 110.6 h:
- 53.6 h was machine time: 29.1 h tests and gates, 16.4 h agent reasoning, 8.1 h orchestrator;
- 56.6 h was waiting on the user;
- 0.4 h was unexplained.

The waiting splits into 29.3 h on incident-restore confirmations, 16.7 h on decisions of substance, 9.3 h on pre-pipeline intake and 1.3 h on policy stops and short waits. Because the path was strictly serial (A1), every hour is on the critical path.

The single largest cause is an environment defect: a live `apply` in a linked worktree rewrote the main checkout's shared `.git/hooks`. Its two occurrences, and the wait for confirmation each time, account for 26.5% of the wall.

The largest machine-time cause is the per-step gate, whose cost is mostly a fixed floor of ≈7 min per run, repeated about 97 times.

[certainty: high for the decomposition; med for the subagent and orchestrator split (A3)]

### Q4 (flow side): Could fewer, larger steps, or gates at milestones, keep detection power?

**Short answer.** Larger *gates*, as replacements, would save real time: F7 puts it at −44% of selections at k = 2 and −88% per milestone, about 4–6 h. But they would move every gate-caught defect later, so they do not keep detection as the brief defines it. Larger *steps* also enlarge the review batch. The one milestone-level gate that keeps or improves detection is an **additional, asynchronous** one, branch CI (P2). The one way to cut gate cost on the critical path without moving detection is to overlap it (P3).

- **Fewer, larger steps would cut the transaction cost** (gate floor, spawn start, relay). In return they would enlarge an already large review batch: every reviewed step is above 400 lines. They would also coarsen the attempt cap and blur attribution. Light review is the in-loop mechanism that caught the most (61 findings, including the two data-loss shapes at Steps 42 and 86; B §1.2), and its input is the step diff. Growing that input is a detection risk for which the evidence offers no guard. **So "fewer, larger steps" is a detection trade. I report it in §7 and do not rank it.** [certainty: med — the review-size effect is imported (tier 3); PL's reviews were not measured against size]
- **Gates at milestones that add detection, without moving any of it later, do keep detection power.** The milestone boundary is the right place for the integration feedback the step gate cannot give: Linux, no plugin registry, shard timing. Running that check asynchronously in CI keeps it off the local critical path (P2). Milestone gates as a *replacement* for per-step gates are a trade (F7, §7). [certainty: med]

### Q8 (flow cost): post-merge discoveries and incidents

| Item | Flow cost | Detection latency | What would have caught it earlier | Source |
|---|---|---|---|---|
| ESC-1 (fixture commit gated with no registry) | 1 fix commit plus 1 extra CI run, inside phase 24 (1.60 h machine); main went red | introduced Step 53, caught 57 h and 42 steps later | branch CI on any push after Step 53, for example at the end of M3 (≈53 h earlier) | B §1.3; A §1.3 |
| ESC-2 (shard overruns) | 2 fix commits, 3 CI runs of 15.3 + 15.3 + 11.9 min, run one after another because each waited on a fix; `td-712` | introduced Steps 85–90, caught 13–17 h later | branch CI at the end of M5, before the verifier | B §1.3, §4 |
| I1 + I2 (shared hooks rewritten) | **29.3 h of waiting** plus ≈30 min of restore and verification; 40 orchestrator calls; 2 touchpoints; ≥10 manual `ls`/`shasum` guard checks afterwards | found after the fact by the orchestrator's manual post-return check | a mechanical check of shared state at every gate (P1) and probes in throwaway clones (prevention) | A §5 |
| I3 (23 sidecars in the real `~/.praxion`) | 0.22 h | found after three manual checks | the same shared-state check, with `~/.praxion` in its watched set (P1) | A §5 |
| I4 (installer reaching host `brew`/`npm`/`launchctl`) | 3.65 h window of stand-in commits running alongside M5 work (not all on the path) | first trace 11-28 01:44Z | a hermetic test environment by default (verification lens) | A §5 |
| I6 (out-of-loop Step 69 broke 5 frozen baselines) | 3 test-engineer spawns (≈12 min) | caught at Step 71's gate | the not-driven rule already prescribes a derived-scope run for out-of-loop steps (SKILL.md exit-2 row); a check that it ran is missing | A §5 |

**Which prevention works, on the flow side.** Branch CI makes the integration batch smaller without touching the local loop: it runs on another machine at the same time as the loop. It would have caught both CI escapes before merge, and main would not have gone red. [certainty: med-high for ESC-1, since the failure is deterministic on a no-registry runner (B §1.3 memory note: an empty scratch HOME reproduces it); med for ESC-2, since shard timing at milestone heads is not certain to reproduce]

Hermetic-by-default would have prevented I3 and I4. A shared-state check at the gate turns I1 and I2 from day-long queues into immediate, mechanical stops with a pre-authorised restore. The incidents cost about 10x more flow time (29.3 h) than the post-merge escapes (≈2 h), so on flow the incident class is the larger lever. [certainty: high on the hours]

### Q10, from the flow vantage: did it have to be that way?

See §5.

## 5. Proportionality verdict (flow)

**No, not all of it. About a quarter to a third of the wall-clock did not have to happen. The rest was roughly proportionate to the plan as drawn and to a serial loop.**

- **Did not have to happen.** The 29.3 h spent waiting to confirm two environment repairs, with any further hours their prevention would have removed. The post-merge CI loop (≈1.6 h machine, 3 red runs, red main). Part of the 7.2 h overnight wait on removal decisions, which arrived late because the discrepancy surfaced only at the end-of-loop verifier. None of these bought quality: they are the price of an environment escape and a late integration, not of ceremony.
- **Proportionate, given the plan.** About 44 h of machine time in the loop: 77 driven steps × (≈10 min agent + ≈20 min gate), serial by design. The gate's cost is a fixed floor per run, so the hours track the step count rather than the change size. Whether 95 steps was the right count is the governance and verification lenses' question. On flow alone, the step count is the multiplier and the gate floor is the unit cost.
- **Not the problem.** The spec → acceptance design → design → plan ceremony took 3.6 h of machine time, and light review took 4 s of record time per round. The ceremony the user perceives did not drive wall-clock. Waiting and the gate did.

[certainty: med — n = 1; the "quarter to a third" is 29.3–31 h of 110.6 h, and its counterfactual assumes the loop would have run on through the I2 night, which the automated-mode instruction of 11-24 20:57 local (A §4) supports]

## 6. Proposals (ranked; §8 template)

### P1: A shared-state check at every gate, with a scoped, pre-authorised byte-exact restore, and live probes in throwaway clones

- **Problem.**
  - Two live `apply` runs inside the linked worktree rewrote the shared `.git/hooks` and `.git/config` of the main checkout, which git shares across worktrees. Waiting to confirm the repairs took 5.69 h + 23.62 h = **29.32 h** (F2; A §5 I1, I2): 26.5% of wall, the largest single block on the critical path.
  - The defects were found only by the orchestrator's manual `ls -la .git/hooks`. It then made ≥10 such checks by hand and three `~/.praxion` checks; I3 was found by the same manual practice.
  - Native worktree isolation does not cover the git common directory, by git's design. dec-379 names the Bash-path gap and leaves it to procedure.
- **Change.**
  - (a) `scripts/_step_loop_record_gate.py`/`_step_loop_io.py`: before and after each gate run, `record` takes a digest of a declared watched set. The default set is the git common dir's `hooks/` and `config`, plus `$HOME/.praxion` and `$XDG_CONFIG_HOME`/`~/.config` entries the project declares. On a difference, `record` stops with a new cause, `environment-disturbed`, naming the paths and keeping the pre-image bytes under `gate/<request>/`.
  - (b) A restore verb or stop recovery in `skills/step-loop/references/stop-recoveries.md` puts back the pre-image byte for byte and re-verifies by digest. It runs unattended only under a **scoped standing authorisation** the user grants once, at the pre-mortem gate. "Touching my environment" is on the user's ask-first list (standing policy), and the user gave exactly this pre-approval after I2.
  - (c) Plans run live probes of verbs that write hooks or config in a throwaway clone, never in the pipeline worktree. Step 94 already used throwaway clones; I1 and I2 came from probes that did not.
- **Expected saving.** 23.6–29.3 h on PL. The low end assumes the first occurrence still asks, because no authorisation had been granted yet; the high end assumes it was granted at the pre-mortem gate. Computed from F2. Across the cohort the recurrence is unknown (§8), so the expected saving for a typical pipeline may be near zero. The proposal is cheap insurance against a rare, very costly queue.
- **Quality.** It touches the step gate and environment safety. Detection moves **earlier**: from the orchestrator's ad hoc after-return check to a mechanical check at every gate, and it extends to I3's class (`~/.praxion` writes), which the manual practice found late. Nothing is removed.
  - Residual risk 1: a concurrent user session legitimately edits a watched file. Two other sessions ran in PL's window (A §0.1). An unattended restore would then revert the user's edit. Mitigation: restore unattended only when the post-image matches what a Praxion verb writes (its own composed hook bytes or markers); otherwise stop and ask.
  - Residual risk 2: digesting `$HOME` paths must never print their contents.
- **Executable guard (dec-378) and reversal trigger.**
  - *Guard:* a canary test in which a gate's run writes a fixture's shared `hooks/` must end `environment-disturbed`. An inverse test: a clean run passes. Optionally a fourth `check_gates_bite.py` probe.
  - *Reversal trigger:* over two pipelines, more than one false stop (a digest change from a legitimate concurrent edit), or a missed disturbance found by hand. Then narrow the watched set, or fall back to stop-and-ask with no unattended restore.
- **Interactions.**
  - dec-432 §5: an additive stop cause.
  - dec-468: consistent (a stop commits nothing).
  - dec-517: no new lifecycle state; a stop is an existing outcome.
  - dec-379: the Bash-path gap it names. I1 and I2 do not meet its falsifier literally: no commit landed on the wrong tree, and the deleted guard, which matched command text against the main checkout's path, would not have refused an `apply` that resolves the git common dir. They do show a class the ADR did not weigh, and the architect should consider it. [certainty: med]
  - The user's ask-first policy: needs the user's scoped authorisation; not decidable by an agent.
  - **Always-loaded tokens: 0.** Driver code, the step-loop skill and its reference are not always-loaded.
  - It generalises to managed projects: any pipeline that exercises hooks or config in a linked worktree shares the hazard.
- **Size, tier and confidence.** Standard (one driver module, one stop, one reference, canaries). [certainty: high that it would have removed I2's 23.6 h; med on the cohort-wide value]

### P2: Asynchronous branch CI at milestone boundaries, read as a stop before merge

- **Problem.**
  - The only integration with the real environment happened after 98.6 h (O.3; C §1; 43 of 43 pipelines never ran branch CI).
  - Two escapes, ESC-1 (57 h latency) and ESC-2, turned main red. Repairing them took 1.60 h of machine time and 3 failed CI runs one after another, plus `td-712` (B §1.3, §4).
  - The pre-verification checkpoint text already warns that "a checkpoint on one operating system is not CI" and allows "its CI is read after the merge" (coordination-details § pre-verification checkpoint).
- **Change.**
  - After each milestone's last driven step, the orchestrator pushes the pipeline branch, under a **scoped standing authorisation** for that branch only, never main and never a merge. It then starts CI, by a draft PR or a `workflow_dispatch` trigger added to `.github/workflows/test.yml`, which today triggers only on push and PR to main.
  - The orchestrator does not wait. At each later stop or `record` it reads the run with `gh run view`. A red result becomes a stop (`branch-ci-red`), handled like `checkpoint-red`.
  - The exit procedure (`agent-pipeline-details.md § Exit`) requires a green branch run at the head being merged. The coordination-details sentence changes from "or its CI is read after the merge" to "before".
- **Expected saving.**
  - Wall-clock: ≈1–2 h on PL (phase 24 machine time 1.60 h and the post-merge red-main loop, minus fix time moved before merge).
  - Local critical path while CI is green: 0, since it runs on another machine at the same time as the loop.
  - Main is never red from the pipeline. On PL that is 3 failed main runs avoided.
  - Cost: about 6 runs of ≈77 job-min each (the green run: 70.4 root shards + 5.3 eval + 1.0 dashboard + 0.3 chronograph; B §4), which dec-084 already judges not binding at Praxion's scale.
- **Quality.** It touches CI and the integration checkpoint. Detection moves **earlier** for the class only CI sees (OS, missing registry, shard timing): ESC-1 by about 53 h, at M3 end. It is **added**, never a substitute: the local whole-suite checkpoint (dec-084), which caught 2 reds, stays.
  - Residual risk: flaky CI would cause spurious stops. The push is outward-facing and needs the user's authorisation.
- **Executable guard and reversal trigger.**
  - *Guard:* the exit check refuses a merge without a green branch run whose head SHA equals the merge head, a mechanical `gh` query.
  - *Reversal trigger:* over three pipelines, branch CI catches nothing the local gates missed and causes more than one spurious stop. Then fall back to a single pre-merge push (still before merge).
- **Interactions.**
  - dec-084: consistent; adds a full-suite run.
  - dec-024: CI triggers; a `.github` change.
  - Coordination-details § pre-verification checkpoint: one sentence.
  - `agent-pipeline-details.md` § Exit: one step.
  - The user's policy: pushing is ask-first, so the authorisation is the user's to give.
  - **Always-loaded tokens: 0** (references and a workflow file only; the always-loaded protocol rule is not touched).
  - Managed projects: generalises, since most carry PR-triggered CI and Praxion's `ci` capability installs it.
- **Size, tier and confidence.** Standard. [certainty: med-high on ESC-1's earlier catch; med on the overall value]

### P3: Overlap the next step's agent with the current step's gate (pipelined loop), measured first on a replay

- **Problem.** The serial cycle couples 25.66 h of gate time with 12.84 h of agent time. The gate's floor is fixed per run (F4). With WIP = 1, the agent capacity sits idle during every gate and the gate sits idle during every agent turn.
- **Change.**
  1. `record` runs the step's `Check:`, which takes seconds.
  2. It commits the step as a *candidate*: the trailer marks the derived scope as pending.
  3. It starts the derived-scope runs detached in a **snapshot worktree** at that commit (`git worktree add --detach`), not in the shared tree.
  4. It issues the next request at once.
  5. The next `record` first settles the previous candidate's gate. If red, it stops (`gate-red-behind`), keeps the in-flight step's edits uncommitted, as for `[CONFLICT]`, and routes to the existing attempt and revision path.

  The rule "keep one request in flight" stays true of *agent* requests; it becomes one agent request plus at most one gate run outstanding.
- **Expected saving.** At most 9.86 h on PL, 25.6% of the serial cycle (F5). A realistic range is 4–8 h, after discounting for CPU contention between xdist pockets and agents' own test runs, and for red-behind rework: ≈7 of ≈97 gate runs × one step's agent time (≈5 min), which is negligible. For a median Full prior with 29.5 iterations (C §2), proportionally ≈1–2 h.
- **Quality.** It touches the step gate and attribution. Detection is **kept**: the same derived scope runs on the same commit. It arguably improves, because the snapshot worktree removes the race between an agent's edits and the gate's test reads in the shared tree.
  - Changed: "each step's commit is verified when made" becomes "verified before the next step's commit". A red gate is still attributed to exactly one step.
  - Residual risk: candidate commits on the branch must never reach a merge unverified. The exit check must require every candidate settled.
- **Executable guard and reversal trigger.**
  - *Guard:* measure first. Replay on a harvested plan (the `step-loop-driver` harvest carries a replay harness and `replay_report.json`), measuring wall-clock and the CPU-contention penalty. Add a driver test: a candidate whose gate turns red stops the next `record` and leaves no commit for the next step. Add an exit check: no unsettled candidate.
  - *Reversal trigger:* the replay saves less than 15% of the cycle, or any pipeline merges a candidate whose gate never settled.
- **Interactions.** It amends:
  - `skills/step-loop/SKILL.md`: the one-request rule and the `record` semantics;
  - dec-432 Decision 2: the order "gate, then commit". Its Considered Options weighed who drives the crank (Python driver, headless, Workflow, prose), not whether gate and agent overlap. Its Disconfirmation (cap-outs, absorbed steps, orchestrator context) is untouched;
  - dec-517: the request lifecycle. Its falsifier, "two outstanding requests", must be restated as two outstanding agent requests;
  - dec-467: detached, re-attachable runs, reused as they are.

  **Always-loaded tokens: 0.** It generalises to managed projects with slow suites.
- **Size, tier and confidence.** Full. [certainty: med on the bound; low on the realised saving until the replay is run]

## 7. Considered and rejected

| Idea | Why not ranked | Class |
|---|---|---|
| Fewer, larger steps, e.g. merging adjacent pairs | Cuts the per-step transaction cost (gate floor ≈7 min, spawn start, relay), but every reviewed step is already above 400 lines (median 757). Light review, the most productive in-loop detector (61 findings), takes the step diff as input. Larger diffs lower review detection per line (tier-3 evidence) and coarsen the attempt cap and attribution | **Detection trade: reported, not ranked** |
| A rolling k-step gate, or deferring the broad scope (path-literal, declared scanners) to a milestone checkpoint | Saves gate executions (F7), but moves every gate-caught defect up to k−1 steps later and blurs attribution. That is dec-523's own falsifier concern: red checkpoints naming several steps. The surviving evidence cannot say which selection source caught the in-loop reds; gate logs were deleted (A §6.1) | **Detection trade: reported, not ranked** |
| Replacing the local whole-suite checkpoint with branch CI | dec-084's floor against false negatives. The local checkpoint caught 2 reds (B §1.2) | **Detection trade: rejected** |
| Dropping or thinning light review for speed | It costs 4 s of record time per round and 2.40 h of verifier agents in total (F3; A §3.2), for 61 findings, including two data-loss shapes | Detection trade with negligible flow gain: rejected |
| Running gate pockets at the same time instead of in order | For a typical small step only the root pocket and a 2-file eval selection run (reproduced for steps 14, 24, 45), so overlap gains seconds. The root pocket already uses `-n auto` | No detection change; rejected on value |
| Parallel implementers on disjoint file sets | The prior programme's principle "intelligence in parallel, actions in sequence" (roadmap P2.3 and principle 6; "no evidence of payoff"). PL brings no new evidence on parallel writers, and the user's policy is one committing agent at a time | Not re-proposed (prior rejection, no new evidence) |
| Auto-answering decisions of substance, or running automated mode through them | Would cut the 16.7 h of substance waits by taking control from the user | Trades control; rejected |
| Batching or pre-authorising run cards | The standing policy requires a card and a go at that moment for every spend; the waits were 0.25 h and 0.5 min | Policy; out of scope |

## 8. Evidence gaps that block a conclusion

1. **Gate time split.** A `record` call includes the driver's commit and its commit hooks. The ≈7-min floor's split between tests and hooks is not recoverable (A §1.1, §6.1). This blocks a precise per-step cost model, and P3's realised saving.
2. **Which selection source caught each in-loop red?** Gate logs were deleted. This blocks any evidence-based deferral of the broad scope (§7, row 2).
3. **Recurrence of incident queues in the cohort.** E3 has no cause split of waits (C §6). This blocks P1's expected value beyond PL.
4. **User presence.** Waits are measured in this session only, and two concurrent sessions confound them (A §0.1, §6.6). Answer time as a function of the time asked rests on n = 7.
5. **CPU contention** between gate pockets and agents' own test runs is unmeasured. It bounds P3.
6. **Whether ESC-2 would reproduce at a milestone head.** Shard timing depends on the suite at that head, so P2's catch of ESC-2 is med confidence.
7. **Review effectiveness against step size in Praxion's own data** was not measured. The Q4 trade rests on an imported tier-3 range.

## Sources

- EVIDENCE.md Parts O, A, B, C, and the tables cited above (`e1_phases.csv`, `e1_gaps.csv`, `e1_steps.csv`, `e1_driver_calls.csv`, `o1_scope_replay.csv`, `e3_baseline.csv`).
- Process: `skills/step-loop/SKILL.md`; `scripts/_step_loop_io.py` (`run_in_order`, `run_scope`); `skills/software-planning/references/coordination-details.md` (spawn budget, checkpoints, pre-verification); `tests/declared-deps.toml`; `.github/workflows/test.yml` (triggers).
- ADRs read: dec-084, dec-378, dec-379, dec-394, dec-427, dec-429 (title), dec-432, dec-434, dec-467, dec-517, dec-523 (Decision, Considered Options, Disconfirmation). The others listed in the brief were scanned by title and summary in `DECISIONS_INDEX.md` only.
- Prior programme: `tmp/process-agility-study/prior-programme-report-summary.md`; `docs/independent-analysis/process-economy-roadmap.md` (P2.3, principle 6, D6); `_harvest/step-loop-driver/LEARNINGS.md`, `_harvest/per-step-gate/LEARNINGS.md`, `_harvest-diet/lean-spawn-pilot/LEARNINGS.md`.
- [DORA: Working in small batches](https://dora.dev/capabilities/working-in-small-batches/), fetched 2026-11-28: the definition of small (trunk at least daily; more than a week is too big) and the evidence it cites.
- [DORA research programme](https://dora.dev/research/), fetched 2026-11-28: "predictive pathways"; no causal claim.
- [Google Cloud: announcing the 2024 DORA report](https://cloud.google.com/blog/products/devops-sre/announcing-the-2024-dora-report) and [InfoQ on the 2024 DORA report](https://www.infoq.com/news/2024/11/2024-dora-report/), search 2026-11-28: the −1.5% and −7.2% figures and the batch-size hypothesis (secondary).
- [2024 DORA report PDF](https://services.google.com/fh/files/misc/2024_final_dora_report.pdf): not readable (fetch size limit); figures taken from the sources above.
- Forsgren, Humble, Kim, *Accelerate* (2018); Reinertsen, *The Principles of Product Development Flow* (2009); Goldratt, *The Goal*: cited from knowledge, not fetched (tier 3 frameworks).

# Verification-Economics Lens: process-agility-study

**Completed phases**: all (scoping, cost/catch table, §9 answers, v04 split, Phase 4, proposals, rejected, gaps)

## 0. Scope and assumptions

**Interpretation.** For each verification mechanism, what it cost (machine hours, critical-path hours, human waits) and what it caught that no later mechanism would also have caught. From that: whether coarser steps or milestone-level gates keep detection, which Phase 4 option to take, and what the suite and CI cost. I read only STUDY_BRIEF, EVIDENCE (Parts O, A, B, C), the tables, the process definitions, the ADRs and the harvests. I did not read any other lens, any synthesis or adversary file, or the withheld prompt.

**Assumptions, each stated where it carries weight.**
- A1. A "catch" is a defect or inconsistency that a mechanism turned into a stop, a red run, a finding or a decision. A test-maintenance item (an over-strict oracle, a frozen guard needing a re-pin) counts as a catch of an inconsistency, not of a product bug. Each row says which kind.
- A2. All gate time is on the critical path. The driver keeps one request in flight and the orchestrator blocks inside `record` (EVIDENCE A §1.2, A §1.3 note).
- A3. The commit and its hooks sit inside the `record` span and cannot be separated (A §1.1, O.2). Every "gate hour" below is therefore an upper bound on test time.
- A4. Per-gate failing nodes are mostly lost: the wrapper digested them. Only one red derived-scope reading survives in the digests (step 51; my script `v03_digest_lines.py`). Most "what the scope caught beyond the check" claims are therefore inferences from natural experiments (td-705, Step 69). They are flagged where used.
- A5. n = 1 pipeline with a 42-pipeline descriptive baseline (C §5). No inferential claim is made. Ranks and medians only (`applied-statistics`: design before inference).

Scripts written for this lens live in `tmp/process-agility-study/scripts/lens-verification/`:
- `v02`/`v03`: red-gate evidence in the digests;
- `v04`: the selection-source split per step;
- `v05`: mechanism costs from the tables;
- `v06`: gate size vs step size, and step-merge candidates.

## 1. Mechanism cost/catch table

Costs come from the Phase-1 tables unless marked v0N. "CP" means on the critical path.

| Mechanism | Cost | Caught (kind) | Latency | Would a later mechanism have caught it? | Cost per catch |
|---|---|---|---|---|---|
| **Step gate: Check + derived scope** (77 driven steps) | 23.01 h over 112 implement-record spans, plus 2.80 h re-gating 16 revisions (v05 over `e2_gate_spans.tsv`); the driver-call union is 26.34 h (A §1.2). All CP (A2). Median 9.4 min per implement gate (v05) | 4 steps red at attempt 1 and retried (5, 12, 51, 65; A §2.1). **Step 51**: the Check passed 33, the derived scope ran 15,231 with 2 failures in `scripts/test__project_clone.py`, a file outside the Check, with HOME/registry placement as the cause (v03). Outer-loop reds at the gate or through the implementer's `[BLOCKED]`: SQ-13..26, 14 items (7 oracle defects, 6 guard conflicts, 1 product bug SQ-23; B §1.2). SQ-27..29: Step 71's gate caught Step 69's out-of-loop break of 5 frozen baselines (A §5 I6) | 0 steps (same step), except SQ-27..29 at 2 steps | Partly. A whole-suite checkpoint would catch the same regressions later, with blurred attribution (§2 Q4). **Natural experiment**: when td-705 removed Step 76's per-step scope, 9 failures had to be found by hand (B ORC-misc) | ~1.2-1.4 h of CP per catch over ~19-22 test-caught items. Confirmed product-bug catches: 2 (step 51, SQ-23), so ~13 h per confirmed product bug [certainty: low — most per-gate reds are not recoverable, A4] |
| **Light review** (23 steps, 38 rounds) | 121 min reviewer active, 49 min revision active, 2.80 h revision re-gates: about **5.6 h** CP in total (v05) | 61 findings in 17 `revise` rounds: PB 22, TD 13, SG 2, DOC 6, QR 18 (B §1.2, a judgement classification). Two data-loss shapes: Step 42 F1, Step 86 F1. 16 of 23 reviewed steps were revised (70%; `e2_light_reviews.tsv`) | 0 steps, median 0.45 h (B §1.1) | **No, for the PB findings.** A review runs only after a green gate, so all 22 PB findings passed the Check and the derived scope. The Step 95 verifier reads the whole change at a later point. It found QR-class items on code no review read (4 files past 800 lines, B §1.2 V-95-a), but nothing shows it would find a diff-local data-loss path | ~0.25 h per PB finding, ~0.09 h per finding. The cheapest detector of product bugs in the pipeline |
| **Outer-loop acceptance design** (AD + SQ round + binding + re-pins) | AD 16.5 min and SQ round 6.6 min, serial, CP (B §3.4). Binding Steps 1-3 ran in a 2 h 52 min window (B §3.4). 6 post-AD test-engineer spawns, ~12 min active for 3 of them (A §5 I6). 20 outer-loop amendment commits (SQ-13..32). 5 `[BLOCKED]` stops | Before code: SQ-01..05 (3 spec gaps, 2 existing-guard conflicts). At binding: SQ-12, an interface mismatch. In the loop: the 14 SQ-13..26 above, of which 1 is a product bug. The design consumed the Boundary Assumptions (B §2, read #2) | 0 for round 0; SQ-13..26 spread over steps 11-77 | Round-0 and binding catches: no, they are spec-level. The 7 oracle defects are test-maintenance cost the stage *created* | Design: 23 min CP for 6 pre-code catches. The in-loop amendment cost is not separable in hours (gap) |
| **Checkpoint** (whole root pocket, once, at the end) | 33 min (`next` 17:02:56Z to `checkpoint-red` 17:35:48Z, A §2.3), plus remediation | CP-1: 2 red of 22,878 (log templates deleted by rework commits outside the loop; B §1.2) | Hours | No. The rework commits had no per-step gate | ~0.6 h per catch |
| **Verifier, Step 95 + re-verification** | 0.61 h (A phase 18). Rework ~1.95 h active (phases 19-20), 8.6 h wall including a 7.2 h wait on the user (A §1.3) | 1 FAIL (SQ-33: the design settled a REQ tension silently, `[MISSING-OBJECTION]`), 6 WARN, 5 size/shape, 7 record gaps, 1 security WARN. Re-verification: SQ-35, a residual product bug (B §1.2) | **~70 steps, ~2.9 days** for SQ-33 (B §1.2) | No. No test encodes a requirement tension that nobody wrote down | ~0.2 h of machine time per finding. The cost is latency, not hours |
| **CI** (post-merge only) | 3 failed or cancelled runs × 15.3 min, plus a green 11.9 min run (B §4). Phase 24 1.6 h CP to release (A §1.3) | ESC-1: hermeticity, the fixture commit refused on a runner with no registry. ESC-2: duration-blind shard overrun (B §1.3) | ESC-1 **~57 h / 42 steps**; ESC-2 13-17 h | ESC-1: yes, at Step 53's gate, *if* the gate ran in an empty HOME (the memory note says that reproduces both failures; B §1.3). ESC-2: only CI sees it | ~0.8 h per catch, but post-merge and on the release path |
| **Orchestrator own checks + user** | I1 6.06 h and I2 23.81 h wall, 29.3 h of it waiting on restore answers. I3 0.22 h. I4: a 3.65 h window (A §5). At least 10 manual hook-hash checks and 3 `~/.praxion` checks (A §5) | Escapes of the *test environment*: shared hooks rewritten twice, 23 sidecars in the real home, host `brew`/`npm`/`launchctl` reached (stand-ins SQ-30..32) | Minutes to days | None of the mechanisms above can see these: no test fails when a test writes the real home | Dominated by human wait. The **most expensive verification cost of the pipeline in wall-clock** |
| **Planning / pre-mortem** | Planning 0.67 h + 0.17 h (A §1.3) | SQ-06..11 (2 frozen-test conflicts with REQ-40, 4 footprint/spec gaps); BASE-1 | Before code | No | ~0.14 h per catch |

**Headline.** The light review is the cheapest product-bug detector: about 0.25 h of critical path per bug, every one of them past a green gate. The per-step gate is the most expensive mechanism in absolute terms, at ~23-26 h of critical path (≈ 48% of the 53.6 h agent-active, A §1.2). It mostly catches test/spec inconsistencies. Its product-bug yield beyond the Check is thinly evidenced: the one recovered reading (step 51) came through the step's own changed test (`self`), not breadth. Yet the two natural experiments show what removing it costs. 28.5% of its selections come from doc/state path-literal edges with no recovered catch (§2a). The most expensive *escape class* is test-environment hermeticity: ~30 h of wall, 3 stand-ins, 1 post-merge CI red.

## 2. Answers to the §9 questions

### Q2. What did each mechanism catch, and what escaped?

See §1. What escaped:
- **ESC-1** (hermeticity). Introduced at Step 53, found by CI after the merge.
- **ESC-2** (suite cost). Found by CI after the merge.
- **ESC-3 / td-711** (hermeticity, cause unverified). Found by the orchestrator.
- **I1-I4** (environment safety). Found by the orchestrator, not by any mechanism.

Every escape is an environment or suite-cost escape. **No functional escape is recorded post-merge** (B §1.3). Post-merge fix commits were 3, against a prior median of 3 (C §2) [certainty: med — the escape ledger is the orchestrator's own, filed at close; the 15 known-open rows td-696..710 are debt, not escapes].

The late functional catch is SQ-33. It was found only by the verifier, ~70 steps after its introduction in the design phase.

### Q4. Could fewer, larger steps, or gates at milestones, keep detection power?

**Milestone-only gates: no.** They keep detection *power* for regressions that persist to the milestone, because the union scope contains each step's scope. But they move detection later and blur attribution:
- At Step 51 the cross-file failure would surface at M3's end (Step 59), with 9 candidate steps.
- The two natural experiments show the cost of losing the per-step scope. td-705 left 9 failures to be found by hand. Step 69 ran outside the loop and cost 3 re-pin spawns plus an unrecorded-SQ chain.
- About 18 red gate events over 77 steps (4 retries + 14 outer-loop) means several reds per milestone. That is the condition `dec-523`'s own falsifier names: checkpoints naming ≥ 3 waiting steps, where the person cannot tell which step broke the pocket.

Verdict: this moves detection later, so it is reported in §6, not ranked [certainty: med — red events per milestone are inferred from retries and SQ timing, A4].

**Fewer, larger steps: a marginal yes.** Gate time tracks files changed (ρ = 0.65), not lines (ρ = 0.11) (v06). The gate's fixed cost per step is therefore the lever. Merging adjacent driven steps that would keep every mechanism intact, meaning:
- same milestone;
- neither step reviewed;
- both passed at attempt 1;
- no stop;
- combined size ≤ 600 lines;

yields **7 pairs, ≤ 1.43 h** of gate time saved (≤ 0.51 h at 400 lines, ≤ 1.65 h at 900; v06). Detection is kept: the union scope runs at the merged step, and review force is untouched. This is a small gain [certainty: med — upper bound computed as the smaller gate of each pair; the union scope may be larger].

**A cheaper gate at the same granularity** would mean narrowing the derived scope's path-literal breadth. See Q9 and P4.

### Q5. Acceptance design: dec-409's falsifiers and Phase 4

See §3.

### Q8. What did post-merge discoveries and sandbox incidents cost, and which prevention works?

Costs:
- **Post-merge.** 1.6 h on the release path. 3 CI runs wasted, ~46 min of wall. 2 fix commits plus `td-712` (A §1.3, B §1.3).
- **Incidents.** ~30 h of wall, mostly waits on the two restore questions (A §5). The orchestrator also hand-checked hooks at least 10 times and the home 3 times.

**Prevention, by escape:**
- **A hermetic test environment by default** prevents or detects at the step: ESC-1 (an empty HOME reproduces it), ESC-3, I3 (the sidecars), I4 (host tools, through PATH stand-ins). A mechanical detector of writes to the shared git directory at each `record` catches I1/I2 at the step instead of at the orchestrator's next manual look. Today, 67 test files set HOME themselves and no session-wide default exists (`conftest.py`, `scripts/conftest.py`; my grep). [certainty: high — every listed escape names HOME, XDG, PATH or the shared `.git` as its cause]
- **CI on the branch** catches ESC-2, which only CI sees, and ESC-1 as a second line. `test.yml` already runs on `pull_request` to main (`.github/workflows/test.yml:7-11`), so this needs a push and a draft PR per milestone, not a new workflow. It is the only prevention for ESC-2-type escapes. For ESC-1 it is later than the hermetic gate. 43 of 43 pipelines skipped it (C §1) [certainty: high on cohort fact; med on catch timing — the M3/M5 boundaries are my assumed trigger points].

Both are needed. They catch disjoint classes.

### Q9. What does the suite cost per gate and per CI run, and what lowers it without lowering detection?

**Per gate.** Median 9.4 min per implement record and 7.2 min per revision re-gate (v05). The median derived scope is 346 test files, about a third of ~1,003 (O.2). Step 51's scope ran 15,231 tests (v03), about two thirds of the root suite's 22,918.

**Selection source.** Path-literal makes up 59% of selections (O.2). Steps touching docs/state select a median of 561.5 files against 284 (O.2). The test-selection reference carries a standing risk trigger: "restrict production path-literal edges if the median selection exceeds 25% of the corpus" (`skills/testing-strategy/references/test-selection.md:161`). **On O1's approximation it fires again: 346/1,003 ≈ 34%.** v04 (§2a): 28.5% of all gate selections are path-literal reached only through doc/state paths. The one surviving red came through `self`.

**Per CI run.** The green run took 11.9 min wall and 70.4 root job-minutes. Shards ranged 6.2-11.3 min, so the hash spread the work badly (B §4). Three earlier runs died at the 15-min limit.

**What lowers cost without lowering detection:**
- P3: duration-aware shard placement (`td-712`). Every test still lands in exactly one shard.
- P4: path-literal precision under the existing open-event audit `check_gates_bite.py`, which detects any test reading a file its selection no longer links.
- P5: concurrent pocket runs. The same tests run, so detection is identical.
- Merging small adjacent steps (Q4).

What would lower cost *and* detection, and is rejected: milestone-only gates, dropping path-literal edges wholesale, a sampled scope (§6).

**Whole-suite-in-a-test tests.** Five such tests take 3-9 min each (`td-712`). They are not mapped to files (B gaps), so whether they double-run within one gate is unknown (§7).

### Q10. Verdict, from this vantage

See §4.

## 2a. Selection-source split (v04)

`v04_scope_sources.py` replays O1 at today's tree, so the same approximation applies. It totals 27,815 (pocket, test-file) selections over 77 steps, which matches O.2.

| Split | Sum of selections | Share | Median per step |
|---|---|---|---|
| first source = path-literal | 16,276 | 58.5% | 85 |
| path-literal, every `because` a doc/state path (`.ai-state/**`, `docs/**`, `*.md`) | **7,926** | **28.5%** | 0 (concentrated in the 18 doc-touching steps) |
| any other first source (import, declared, self, layout) | 11,539 | 41.5% | 160 |
| outer-loop tests (`tests/acceptance`, `tests/e2e`) | 10,480 | 37.7% | 136 |
| of which via path-literal | 6,608 | 23.8% | 50 |

Reading:
- The resolver's `via` names only the **first** source that connects a test (`test-selection.md:161`). "Path-literal" is therefore an upper bound on selections that *only* path-literal makes.
- **The only red derived-scope reading that survives (step 51) came through `self`.** `scripts/test__project_clone.py` was in the step's own changed files but not in its Check. Catching it needs no breadth, just "run the tests the step changed".
- The breadth that path-literal adds has no recovered catch in this pipeline. That is absence of evidence, not evidence of absence (A4).

[certainty: med — counts direct; the attribution of catches is limited by A4 and first-source `via`]

## 3. dec-409 falsifier verdict and Phase 4 recommendation

### Falsifiers

**(i) Design-originated REQ churn not raised as SQ.** **Not met** in project-lifecycle (PL):
- 0 design-phase REQ edits;
- 5 post-AD amendments, all carrying an SQ id (B §3.1).

Not met in the cohort either: 16 of 20 digests are unchanged, and both transcript-visible edits carried SQ ids (C §3).

But the spirit of (i) is **partly challenged** by a failure its letter does not count. SQ-33: the design *settled* a REQ tension silently, with no REQ edit, and only the verifier saw it ~70 steps later. [certainty: med — one instance; SQ-27..35 recorded late cannot be classified as design-originated vs spec gap from structured data, C §3]

**(ii) The resume is heavy or replaced "in most runs".**
- Sized: 8 of 19 heavy (42%), so "most" is not met among sized runs (C §3).
- **But the reversal trigger is worded per pipeline, not "most runs"**: "two consecutive Standard/Full pipelines hit either falsifier condition (… a heavy or failed spec-to-design resume)" (dec-409 Disconfirmation).
- The cohort sequence holds **HHHH**: adr-move-readiness 280,529; apply-rule-moves 286,390; model-routing-move 251,734; eval-kit-repairs 314,836 (C §3). These are four consecutive heavy resumes, 2026-10-29 to 11-01.
- If a fresh design spawn counts as "failed", FFF (10-05 to 10-08) and F,H (selection-audit-verdict, then PL) also fire.

**By its own letter, the reversal trigger fired at least once and was not acted on.** [certainty: high on the reading of the data; med on the "F counts as failed" reading, which C §3 says is undecidable]

**(iii) Sources Read pointing at design text.** Not met. The only entries are A2 Public Contract plus one unverified `TASK_BRIEF` entry (step-loop-driver). PL's possible ~78-line overread of `INTERFACE_DESIGN.md` is unresolved (B §3.3, C §3).

**Why firing does not mean reversing.** The heaviness comes from the **spec phase's own context**: 237,345 tokens at spec end, *before* acceptance design (B §3.2). The trigger's remedy is to move AD after the whole architect spawn. That removes the resume hop, but not the context mass, which the runner-up carries straight into design. It also re-opens the leak dec-409 closed: on the main pass the barrier becomes contract-only. No resume failed or truncated in PL (1M window, B §3.2). The cohort's fresh spawns record no lost resume (C §3).

So the trigger's proxy (≥ 250k) no longer tracks the harm it stood for: a charged spawn, and context rot at a 200k-era window.

**Verdict.** Falsifier (i) is not met. Falsifier (ii) fired on the trigger's letter, but **its remedy does not address its cause**. Falsifier (iii) is not met.

### Phase 4 options

Measured critical-path effect and interface-mismatch rework:

| Option | Critical-path effect (measured) | Interface-mismatch rework effect | Detection / isolation |
|---|---|---|---|
| (a) keep the order | Baseline: AD 16.5 min + SQ 6.6 min = **23 min serial**, 0.4% of the 98.6 h wall (B §3.4, C §2) | 24 post-design outer-loop SQs (SQ-12..35), 5 BLOCKED, 6 post-AD TE spawns (B §3.4). By source: 7 over-strict oracles, ~11 existing-guard conflicts (SQ-17,21,22,24-29), 3 host-safety stand-ins, 1 binding mismatch, 1 product bug, record items | Barrier by construction; Boundary Assumptions shape the design (B §2 read #2) |
| (b) parallel after a spec freeze | Saves **≤ 23 min** | Raises it. The design proceeds without the Boundary Assumptions (dec-409 Con). The one binding mismatch class (SQ-12) moves to binding with no design-time challenge. Oracle defects unchanged (same spec-only input) | The barrier becomes contract + audit |
| (c) split stage (contract pass, then parallel authoring in its own worktree, joined per milestone) | Saves ~10-15 min (authoring minus a short contract pass) [certainty: low — the contract pass is not measured]. Adds per-milestone join stops | Neutral to negative: the BAs still shape the design. Scenario authoring after design exists invites design reads (forbidden only by audit), and the first-production-commit rule (`coordination-details.md:226`) must be amended so outer-loop files can land after production commits | Weaker independence. A second worktree and commit lane, which is where the PL incidents happened (shared `.git`) |
| **(d) keep (a), amend: plan-time guard-conflict sweep + restated falsifier (ii)** | ≈ 0 on the stage. Moves ~11 guard conflicts from in-loop stops to one planning batch [certainty: med — SQ-06/07 show planning already found 2 such by hand] | Lowers the largest in-loop rework class. Leaves oracle defects (7) to the existing late path | Unchanged barrier. Detection moved **earlier** (gate → planning) |

**Recommendation: (d).** The ADR draft is under §5 P6.
- (b) and (c) can save at most ~23 min, 0.4% of wall, while weakening a guarantee that dec-409's evidence (Cleanroom, AgentCoder, Konstantinou) put in place.
- None of the measured interface-mismatch rework traces to the stage's *position*. It traces to over-strict oracles (an authoring quality issue, the same in every position) and to existing guards discovered late (a discovery-timing issue that planning can fix).

**Four-layer model.** Test cases, DSL, protocol drivers, SUT, after Farley and Humble. This is a practitioner reference (tier 3, design vocabulary, not evidence). PL's acceptance layer has 126 driver files against 261 entries in `tests/acceptance/` (my count). Drivers changed in 9 files, 809 lines over the pipeline (git). The driver layer absorbed little of the mismatch: 1 driver defect (SQ-14) and 1 binding (SQ-12). Most amendments were scenario or oracle edits. That is consistent with oracles pinned below the DSL level (over-specified outputs), which a binding step cannot absorb. [certainty: low — I did not read scenario code; layering inferred from counts and SQ kinds]

## 4. Proportionality verdict

**Mostly proportionate on verification, not on its environment and its suite cost.**
- The mechanisms that caught product bugs (the light review, the verifier, the per-step gate) each caught things no later mechanism would have caught at the same point. Removing or deferring any of them moves detection later. The two natural experiments in this pipeline (td-705, Step 69) show what that costs.
- The ceremony that did *not* pay: the ~30 h of wall lost to a test environment that was not hermetic by default, a post-merge CI phase that branch CI would have turned into a pre-merge one, and a duration-blind shard layout.
- The other cost that could fall without loss: the gate's breadth from path-literal edges, which the project's own selection trigger says is too broad again.
- Acceptance design's position cost 23 min. It did not have to change.

So: the verification *design* had to be that way. The verification *environment* did not.

## 5. Proposals (ranked)

Ranked by detection gained or kept, then by measured saving. None of them touches always-loaded content. The budget stands at 20,185 / 25,000 tokens (`measure_token_budget.py`, 2026-11-28), so P1-P7 have 0 token effect unless stated otherwise.

### P1. A hermetic test environment by default, and a shared-git write detector at every `record` [certainty: high]

- **Problem.** Test and journey runs reached the real environment, and nothing failed when they did.
  - ESC-1 surfaced post-merge, 57 h and 42 steps after it was introduced (B §1.3); ESC-3/td-711 was still open at merge.
  - I1/I2 rewrote the shared `.git` hooks twice: 29.9 h of wall, 29.3 h of it waiting on restore answers (A §5).
  - I3 left 23 sidecars in the real `~/.praxion`. I4 reached a real `brew uninstall`. Three stand-ins followed (SQ-30..32).
  - The orchestrator hand-checked hooks and home at least 13 times (A §5).
  - 67 test files set HOME one by one, and no session-wide default exists (my grep of `conftest.py`, `scripts/conftest.py`).
- **Change.**
  - (a) A root `conftest` plugin, autouse and session-scoped, points `HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_STATE_HOME`, `GIT_CONFIG_GLOBAL` and `PRAXION_*` roots under a per-session temp dir. It prepends a stand-in `bin/` that refuses `brew`, `npm`, `launchctl`, `pipx` and `uv tool`. Cache variables (`UV_CACHE_DIR`, `XDG_CACHE_HOME`) stay real, so caches do not go cold. A test that needs the real environment opts out by marker, and the marker is audited.
  - (b) The step-loop gate (`scripts/_step_loop_record_gate.py`) digests `$(git rev-parse --git-common-dir)/{hooks,config}` and the real `~/.praxion` listing before and after the agent's attempt and the gate. Any change is red with cause `environment-touched`.
  - (b) is driver-level, so it reaches managed projects unchanged. (a) is per project. Praxion's shipped `claude/project-baseline/tests/` could carry the same plugin as a template, which is a separate decision for the owners of the onboarding contract.
- **Expected saving.**
  - The 1.6 h post-merge phase, minus what branch CI (P2) would still find.
  - Most of the ~30 h of incident wall, if (b) turns each incident into a stop at the step rather than a later manual find. The wait on the user's restore answer remains unless restores are pre-authorized, a Q7 topic for the governance lens.
  - The 13+ manual checks.
  - Range: 2-30 h of wall per pipeline of this kind. Computed from A §5 and A §1.3, phase 24.
- **Quality.**
  - Touches the step gate and the test environment.
  - Detection moves **earlier**: ESC-1 reproduces under an empty HOME (memory note in B §1.3), so Step 53's own gate would have gone red. I1/I2 become red at the record of Steps 44 and 65 instead of at the orchestrator's next look.
  - Residual risk 1: tests that silently relied on the real HOME go red once. That is a one-time discovery cost, and every such red is a hermeticity defect today.
  - Residual risk 2: the opt-out marker becomes a loophole. The audit below guards it.
- **Executable guard (dec-378).**
  - A canary test per pocket asserts that `Path.home()` and the XDG roots resolve under the session temp dir, and that the stand-ins refuse.
  - The gate's environment digest is itself pinned by a scenario that writes to a fake common dir and expects red.
  - An opt-out count check fails when markers grow past a committed number.
- **Reversal trigger.** Gate wall time per step rises by more than 10% over two pipelines (cold caches, or the stand-ins slowing tests), or more than 5 legitimate opt-outs accumulate. Then make the default opt-in per pocket.
- **Interactions.** No ADR is superseded. It extends the test-environment conventions and `dec-467`'s gate block with one more red cause. 0 always-loaded tokens.
- **Size and tier.** Standard: two components touched, plus a canary.

### P2. CI on the branch at each milestone boundary, asynchronous, and a green branch run before merge [certainty: high on detection; med on cost]

- **Problem.**
  - 43 of 43 pipelines merged without one CI run on the branch (C §1).
  - PL's ESC-1 and ESC-2 were found only after the merge: 3 runs of 15.3 min, 2 fix commits and `td-712` sat on the release path (B §1.3, B §4).
  - Only CI sees ESC-2-class escapes (runner-only conditions, shard limits).
- **Change.**
  - At each milestone boundary the orchestrator pushes the branch and opens or updates a draft PR. `test.yml` already triggers on `pull_request` to main (`.github/workflows/test.yml:7-11`), so no workflow change is needed. The loop continues while CI runs.
  - The merge step requires a green run on a branch head no older than the last milestone.
  - Procedure text goes in the step-loop skill or `coordination-details.md` (checkpoints). If the user's standing policy gates pushes, the push needs the go-ahead batched once at plan approval.
- **Expected saving.**
  - The post-merge phase (1.6 h, A §1.3) shrinks to whatever branch CI leaves.
  - ESC-1 would have been caught at the M3 boundary (Step 59) instead of after Step 95. That is ~36 steps earlier even without P1.
  - The cost is ~12 min of wall per run off the critical path, and ~77 job-min per run (B §4 green run). Six milestones means ~7.7 job-hours.
- **Quality.**
  - Touches CI. Detection moves earlier for every runner-only class. Nothing is removed.
  - Residual risk: a red branch run arrives mid-milestone. Attribution is to the milestone's steps, not to one step, which is still far better than post-merge.
- **Executable guard.** A merge-time check (`gh run list --branch <b> --json conclusion,headSha`) refuses a merge without a green run on a head at or after the last milestone commit. Its pass and refuse are pinned by a test over recorded JSON.
- **Reversal trigger.** Over three pipelines, branch CI catches nothing that local gates did not, and post-merge red stays at its prior median of 1 run (C §2). Then fall back to one branch run before merge.
- **Interactions.** No ADR is superseded. It touches the merge procedure (the `/merge-worktree` procedure text). It generalizes to managed projects, whose CI templates exist under the shipped baseline. 0 always-loaded tokens.
- **Size and tier.** Lightweight to Standard.

### P3. Duration-aware shard placement (`td-712`) [certainty: high on detection-neutrality; med on saving]

- **Problem.**
  - CRC-32 placement ignores duration (`tests/support/pytest_shard.py`). Two runs overran the 15-min limit (B §4).
  - The green 7-shard run spans 6.2-11.3 min per shard, so the 11.9 min wall is set by imbalance: the mean is 70.4/7 ≈ 10.1 min (B §4).
  - The seven-shard fix "is luck" (`td-712`).
- **Change.**
  - Assign tests longest-first to the least-loaded shard (LPT) from a committed durations file, refreshed from the junit artifacts `test.yml` already uploads. Tests absent from the file fall back to CRC-32.
  - The `cicd-engineer` owns it. Either keep it in-house, about 30 lines in `pytest_shard.py`, or adopt `pytest-split`, whose latest version is 0.11.0 (`pip index versions`, 2026-11-28).
- **Expected saving.**
  - About 1-1.5 min of wall per green run (11.9 → ~10.5 min).
  - Overrun prevention: each overrun cost 15.3 min, a fix commit and a release delay. This pipeline had two.
  - It may also allow fewer shards.
- **Quality.**
  - Touches CI. Detection is unchanged: the invariant "every collected test in exactly one shard" is kept. A stale file only degrades balance, never coverage.
- **Executable guard.**
  - The existing exactly-one-shard property test.
  - A new test asserts that the predicted maximum shard load is ≤ 0.8 × `timeout-minutes` from the committed durations.
- **Reversal trigger.** A green run's slowest shard exceeds 1.3 × the mean shard twice in a row.
- **Interactions.** Closes `td-712`. 0 always-loaded tokens.
- **Size.** Lightweight.

### P4. Re-measure the selection trigger on PL's change sets and, if it fires, restrict production path-literal edges under the open-event audit [certainty: med]

- **Problem.**
  - The per-step gate costs ~23 h of critical path (v05).
  - The median scope is ~34% of test files (O.2). The reference's own trigger is 25% (`test-selection.md:161`).
  - Path-literal makes up 59% of selections (O.2). Doc/state steps select 561.5 files against 284 (O.2). v04 splits this further (§2a).
- **Change.**
  - Run `measure_selection_size.py` over the PL change sets, at more than one window as the reference itself warns.
  - If the trigger fires, apply the reference's prescribed remedy: restrict *production* path-literal propagation. For example, a production module naming `docs/**` or `.ai-state/**` connects only to test holders that themselves read that path.
  - Accept the narrowing only if `check_gates_bite.py` stays green.
- **Expected saving.** 0-6.5 h of gate time per pipeline of this size. The upper bound is the 28.5% of selections that are doc/state-only path-literal (v04 §2a) × the ~23 h of implement gates (v05). It assumes gate time scales with selection size, which is not measured (gate time correlates with files changed, ρ = 0.65, v06).
- **Quality.**
  - Touches the step gate's scope. Detection is kept *by the audit*: `check_gates_bite.py` traces open events and fails when a test reads a file its selection does not link. That is exactly the under-selection a narrowing could cause.
  - Residual risk: the audit does not trace reads made from copies of the checkout (`test-selection.md`, "set aside, not audited").
- **Executable guard.**
  - `check_gates_bite.py` green before and after.
  - `measure_selection_size.py --compare-ref` before/after on two windows.
- **Reversal trigger.** Any later red at a checkpoint or in CI that the narrowed scope would have selected under the old edges, which the audit's verdict file can show.
- **Interactions.** This is within the existing selection contract. The reference already authorizes this remedy, so no ADR is superseded. 0 always-loaded tokens.
- **Size.** Standard.

### P5. Run a gate's pockets concurrently, after a timing measurement [certainty: low on saving; high on detection-neutrality]

- **Problem.**
  - The gate runs pockets one after another. PL selected 4 pockets per step (O.2).
  - A prior measurement had root at 824.7 s, then eval at 544.1 s (`_harvest/per-step-gate/LEARNINGS.md:39`).
  - Per-pocket times at PL's gates did not survive (A §6).
- **Change.** Start all selected pocket runs at once in `_step_loop_pocket_runs.py`, each keeping its own bound and log. First measure serial against concurrent on a scratch clone. CPU contention with root's `-n auto` caps the gain.
- **Expected saving.** Between 0 and the non-root pockets' share of each gate. Unknown until measured.
- **Quality.**
  - Detection is identical: the same invocations and the same reading.
  - Residual risk: cross-pocket shared state, which **depends on P1** landing first.
- **Executable guard.** A fixture gate proves the `Result:` lines are identical under serial and concurrent runs.
- **Reversal trigger.** Any flake that reproduces only under concurrency.
- **Interactions.** Narrows a behavior `dec-467` left implicit, with its bounds unchanged. 0 always-loaded tokens.
- **Size.** Standard.

### P6. dec-409 option (d): affirm the order, add a plan-time guard-conflict sweep, restate falsifier (ii) [certainty: med]

- **Problem.**
  - About 11 existing-guard conflicts surfaced as in-loop stops or late re-pins (SQ-17, 21, 22, 24-29), spread over the loop (B §1.2). Each cost an orchestrator amendment commit and an SQ record. SQ-27..29 were recorded 208-807 min late (B §2).
  - Separately, dec-409's reversal trigger fired by its letter (HHHH, C §3), yet its prescribed remedy would not address the cause: spec-phase context mass (B §3.2).
- **Change.**
  - (1) At planning, run `resolve_test_scope.py --changed <union of every step's Files> --json` and keep only selections under `tests/acceptance`, `tests/e2e` and frozen-guard tests. The planner raises each guard that a step's change contradicts as a Spec Question in one batch, before the go-ahead. This generalizes the SQ-06/07 that planning already found by hand.
  - (2) Partially supersede dec-409's Disconfirmation (ii) and reversal trigger. The ADR draft is below.
- **Expected saving.** Up to ~11 in-loop stops or amendments moved into one planning batch. Hours are not separable (gap). Fewer interruptions in the loop.
- **Quality.**
  - Touches acceptance design, planning and the step gate. Detection moves **earlier**, from the gate to planning. Nothing is removed: the gate still catches what the sweep misses.
  - Residual risk: a plan's `**Files**:` under-declares (10 undeclared-file stops in PL, B §1.2), so the sweep misses those steps' guards. The gate remains the backstop.
- **Executable guard.** Count the in-loop SQs of kind "existing-guard conflict" per pipeline. The verifier's commit-order check already lists them. A planning check fails when the sweep was not run, i.e. the plan lacks a sweep line.
- **Reversal trigger.** Over two pipelines, in-loop guard-conflict SQs do not fall below 50% of PL's ~11 per comparable size.
- **Interactions.** dec-409 is amended in part: its Disconfirmation is narrowed, and its Decision is untouched. 0 always-loaded tokens.
- **Size.** Lightweight (procedure + planner text).

**ADR draft (fragment, for the architect to author under `.ai-state/decisions/drafts/`):**

> **Title:** Acceptance design keeps its place between the spec and design phases; the resume falsifier measures harm, not size; planning sweeps existing guards
> **category:** behavioral · **supersedes_in_part:** dec-409 (Disconfirmation (ii) and Reversal trigger only) · **re_affirms:** dec-408
> **Context.** dec-409's reversal trigger counts a spec-to-design resume at or above 250k tokens. The cohort shows four consecutive heavy resumes (2026-10-29..11-01) and PL at 275,382 (C §3). The heaviness is already present at the spec phase's end, before acceptance design (PL: 237,345, B §3.2). The trigger's remedy, moving acceptance design after the whole architect spawn, removes the hop but not the mass, and it gives up the by-construction barrier on the main pass. No resume failed or truncated (1M window). Falsifier (i) was not met in PL or in any readable prior (B §3.1, C §3). The measured critical-path cost of the stage's position is 23 minutes of a 98.6 h pipeline (B §3.4). The largest in-loop rework class is existing-guard conflicts discovered at step gates.
> **Decision.** (1) The stage order stands. (2) Falsifier (ii) becomes: the design phase, after a resume, produces a `[MISSING-OBJECTION]`-class verifier finding traceable to lost spec context, or a resume fails or truncates, in two consecutive Standard/Full pipelines. The 250k figure remains a spawn-charging rule only. (3) At planning, the planner sweeps existing outer-loop and frozen-guard tests selected by the plan's union of Files and raises each contradicted guard as a Spec Question before the go-ahead.
> **Considered Options.** (a) Keep everything (rejected: leaves a trigger that has fired with no action, which erodes the ADR system's credibility). (b) Parallel after a spec freeze (rejected: saves at most 23 min; the design loses the Boundary Assumptions; reconciliation while both sides move). (c) A split stage with parallel authoring in its own worktree (rejected: saves ~10-15 min; needs an amended first-production-commit rule and a second commit lane; weaker barrier). (d) Reverse per dec-409's trigger (rejected: the remedy does not reach the cause).
> **Disconfirmation.** Falsifier: SQ-33-class silent settlements (a design decision on a REQ tension with no objection or SQ) recur in two consecutive pipelines. That would mean the boundary does not make the design surface tensions, and the stage should add a design-to-tests challenge read of scenario oracles. Steelmanned runner-up: option (c), if a future pipeline's acceptance design exceeds ~2 h of serial time. Reversal trigger: the stage's serial time exceeds 5% of agent-active time in two consecutive pipelines. Then pilot (c).

### P7. The planner merges small adjacent unreviewed steps that share a milestone [certainty: med; small]

- **Problem.**
  - Gate time follows files changed (ρ = 0.65), not lines (ρ = 0.11) (v06).
  - Each driven step pays a near-fixed gate (median 9.4 min) and a spawn.
  - Steps per REQ were 2.38 against a prior median of 1.05 (C §2).
- **Change.** In the implementation-planner's sizing guidance, adjacent steps merge when all of these hold:
  - same milestone;
  - no `review: force` or `tier: H`;
  - no one-way door;
  - expected combined change ≤ ~600 lines.
- **Expected saving.** On PL, 7 such pairs: ≤ 1.43 h of gate time (v06), plus 7 implementer iterations (median 258.5 s each, A §3.2), so ≤ ~1.9 h in total.
- **Quality.**
  - Touches the step gate and the light review. The union scope still runs at the merged step, and review force is untouched, because only unreviewed steps merge.
  - Residual risk: coarser attribution over two steps, and a bigger diff under the attempt cap of 2.
- **Executable guard.** `_plan_steps.py` validation flags a merged step that carries review force, which must not happen.
- **Reversal trigger.** The attempt-2 rate on merged steps exceeds that on unmerged steps over two pipelines.
- **Interactions.** No ADR touched. 0 always-loaded tokens.
- **Size.** Lightweight.

## 6. Considered and rejected (not ranked)

- **Gates only at milestone boundaries, with the Check alone per step.** This **trades detection for speed**: detection moves from the step to the milestone, and attribution blurs. Step 51's cross-file red, td-705's 9 hand-found failures and Step 69's broken baselines are this pipeline's own evidence (§2 Q4). Reported, not ranked.
- **Dropping path-literal edges wholesale, or a sampled or risk-ranked per-step subset** (predictive selection). This trades detection. No local evidence supports it, and external reports of predictive selection are tier 3 for this setting. Rejected; P4's audited restriction is the guarded alternative.
- **Option (b) parallel and option (c) split stage.** See §3: ≤ 23 min saved at a cost to independence.
- **Reversing dec-409 by its own trigger.** Its letter is met, but its remedy does not address the cause (§3).
- **Fewer light reviews, or narrower review force.** It is the cheapest product-bug detector (0.25 h per PB) with 70% yield on reviewed steps. Cutting it trades detection.
- **Overlapping the light review with the gate.** Detection-neutral, but it saves at most ~2 h (121 min of reviewer time, v05). It needs two outstanding requests per step, against `dec-517`'s single-outstanding-request lifecycle. Deferred for the complexity, not rejected for quality.
- **Widening light-review coverage to more steps.** It may raise quality, but its yield on the 54 unreviewed steps is unknown (no counterfactual). It is a cost increase with no evidence. Listed as a gap.
- **Removing the five whole-suite-in-a-test tests.** They are unmapped (B gaps), so I cannot show they duplicate what the gate or CI already run. Not proposed.

## 7. Evidence gaps that block a conclusion

1. **Per-gate failing nodes** are lost (A §6.1). Only step 51 survives (v03). This blocks a measured answer to "does breadth beyond the Check buy detection". The conclusion rests on two natural experiments.
2. **Gate time split** into tests, commit and hooks (A §1.1). Every gate saving above is therefore an upper bound.
3. **Per-pocket gate durations** (A §6.1). These block P5's estimate.
4. **The five heavy whole-suite tests**, not mapped to files (B gaps). Whether they double-run inside one gate is unknown.
5. **O1/v04 run at today's tree**, not each step's (O.2). Early steps over-count.
6. **SQ-27..35 classification** as design-originated or spec-gap (C §3). This limits the falsifier (i) spirit reading.
7. **Whether a fresh design spawn is a "failed" resume** (C §3).
8. **No counterfactual for unreviewed steps.** The review's marginal yield beyond its trigger is unknown.
9. **Branch-CI billing** (Actions minutes) and the user's push policy (P2) are not checked.
10. **How over-strict the oracles were.** I did not read scenario code, so the four-layer inference is low certainty.

## Sources

Internal (read 2026-11-28):
- `STUDY_BRIEF.md`; `EVIDENCE.md` Parts O, A, B, C; tables `e1_steps.csv`, `e1_driver_calls.csv`, `e2_quality_map.tsv`, `e2_light_reviews.tsv`, `e2_light_review_fix_cost.tsv`, `e2_gate_spans.tsv`, `e2_ci_runs.tsv`, `o1_scope_replay.csv`, `e3_dec409_falsifiers.csv`.
- Cache `tmp/process-agility-study/cache/e2_loopcalls.json` (machine lines only).
- ADRs dec-084, 378, 408 (via dec-409), 409, 427, 430, 467, 475, 509, 511, 517, 523; ledger `td-705`, `td-711`, `td-712`.
- `coordination-details.md` §§ BDD/TDD, Acceptance-Design Stage; `scripts/_step_loop_gate.py`, `_step_loop_pocket_runs.py`, `_step_loop_record_gate.py`, `resolve_test_scope.py`; `skills/testing-strategy/references/test-selection.md`.
- `.github/workflows/test.yml`; `tests/support/pytest_shard.py`; `conftest.py`, `scripts/conftest.py`; `pyproject.toml` (xdist `-n auto`).
- `_harvest/acceptance-independence`, `_harvest/per-step-gate` and `_harvest/step-loop-driver` `LEARNINGS.md`; `prior-programme-report-summary.md`.

External:
- `pytest-split` latest version 0.11.0, from `pip index versions` against PyPI, 2026-11-28 (tier 2 registry).
- Four-layer acceptance-test model (Farley; Humble & Farley, *Continuous Delivery*, 2010): tier 3 practitioner reference, used as vocabulary only, not as evidence.

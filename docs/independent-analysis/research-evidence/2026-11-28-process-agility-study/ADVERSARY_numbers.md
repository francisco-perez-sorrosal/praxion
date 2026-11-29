# ADVERSARY B — numbers, inference and generalization

Task slug: `process-agility-study`. Target: `SYNTHESIS.md` (§4 Q1, §5 S1–S9, §6, S5 falsifier reading).
Read: SYNTHESIS, STUDY_BRIEF §1–2, EVIDENCE (Part O first, then A–C), tables/, the e1/e2/e3/orch/lens scripts, LENS_*.md,
`dec-409` Disconfirmation, `skills/testing-strategy/references/test-selection.md` (selection-size history).
Not read: `ADVERSARY_quality.md`, `tmp/process-agility-study-prompt.md`.
Scripts (all read-only over tables and transcripts; structured fields only, no message bodies):
`tmp/process-agility-study/scripts/adversary-numbers/a01`…`a11` (named per row below).

**Completed phases**: reproduction, inference attacks, imported claims, thresholds, verdicts, open questions

**Assumptions I worked under (surfaced).**
- A "gate run" is the chain of `record` calls on one implement/revise request until the driver stops returning
  `gate-running`. Its duration is the sum of the call durations (a01). The 8-minute polls make this accurate to
  about one poll.
- A user wait can only be removed if the user would have been available at the *next* blocking stop. I treat the
  observed long waits as exogenous absences. Evidence: no human message in any of the three concurrent sessions
  inside any wait of 5 h or more (a04). 2026-11-26, the day of the 23.6-h I2 wait, is US Thanksgiving, and the
  session's clock is PST.
- When the synthesis states a range without a computation path, I treat it as asserted rather than wrong, and mark
  it so.

## 1. Reproduction table

| # | Claim (where) | Stated | Recomputed | Method | Verdict |
|---|---|---|---|---|---|
| R1 | Four-way split (§4 Q1) | machine 53.6 / waiting 56.6 / unexplained 0.4 of 110.6 h | 53.57 / 56.59 / 0.43 of 110.59 h. Machine = (b) 29.11 + subagent non-test 16.36 + orchestrator/bg non-test 8.10. Waiting = 29.32 + 16.66 + 9.33 + 1.29 (0.96 policy + 0.33 short waits) | E1 §1.2; `lens-flow/flow_metrics.py` F1/F2 re-run | **Reproduces.** One label is wrong: E1's own primary boundary puts 55.73 h in *idle*, not "waiting on the user". The synthesis uses E1's `tau = inf` variant without saying so, and every later saving inherits the assumption that the waits were process-caused rather than absence-caused (I1) |
| R2 | Stage roll-up (§4 Q1) | pre-loop 22.7/3.6, loop 74.0/44.0, post 13.9/6.0 | 22.72/3.60, 73.97/43.97, 13.91/5.99 | phase table sums | Reproduces |
| R3 | Restore wait (S1, §6, Q7) | 29.3 h | 341.7 + 1,417.2 min = 29.32 h of gap. The *realised* saving on PL from removing both stops is 21.9 h under absence models P1/P2, and the same 21.9 h whichever stop is removed. About 7 h of that comes from the removal-decision question moving out of a night, not from S1's mechanism. The direct part is ≈ 14.7 h | `a05_restore_counterfactual.py` (fixed machine segments, the next must-stay stop answered when the user returns) | **Gap reproduces; the saving does not.** 29.3 h is the sum of gaps (model P0). The next must-stay stop (run card 2, ask-first) lands inside the same 11-26 absence (I2) |
| R4 | S1 low end "23.6 h if the first occurrence still asks" | 23.6 h | 21.9 h (P1/P2); 23.6 h only under P0 | a05 | Restate: the low end is not "I1 still asks". Under absence it makes no difference whether I1 asks |
| R5 | Gate floor (C8, F4) | ≈ 7 min per run | real gate runs: min 375 s, Q1 420 s, median 477 s, p90 1,371 s (n = 132 decided runs, 120 of them ≥ 300 s; the shortest are blocked/conflict stops that ran no tests) | `a01_gate_runs.py` | Reproduces as a **per-run minimum of ≈ 6.3–7 min**. It includes the driver's commit hooks (O.2), so it is not a test cost |
| R6 | Floor share (C8, LENS_flow §2) | ≈ 97 runs × 7 min ≈ 11.3 h of 25.66 h | 120 real runs × 375 s = 12.5 h; Σ min(run, 420 s) = 14.5 h (49–57% of 25.6 h) | a01 | **Run count does not reproduce** (≈ 120, not 97). The share is *larger*, which strengthens C8 and weakens S6 (R10) |
| R7 | Overlap bound (S8, D3) | ≤ 9.86 h, realistic 4–8 h | Flow's F5 pairs whole-step totals across steps. Rebuilt on runs whose outcome a speculative agent could survive (89 of 132; red→retry and stop runs excluded): ≤ 6.64 h with one agent per gate (17.2% of the 38.5 h cycle); ≤ 10.75 h with agents chained under one gate (27.9%) | `a07_overlap_admissible.py` (a01/a02 helpers; a first pass mis-attributed retry agents and is superseded) | **Holds as an upper bound** (bracketed 6.6–10.8 h). "Realistic 4–8 h" has no computation path: no contention was measured, and its top exceeds the strict bound |
| R8 | Concurrency confound on gates | not addressed | the parallel session 7bd48323 ran 0.31 h of test commands in total, overlapping 4 of 125 PL gate runs (median 610 s vs 527 s alone) | `a08_concurrency.py` | Confound **checked and dismissed** for gate time |
| R9 | Selection 34%, trigger "fires" (C8, S6) | median 346 test files ≈ 34%; the reference's 25% trigger fires | 346 / ≈ 1,003 mixes pockets. In the reference's units (root pocket, narrow runs, root corpus), PL's step change sets read a median of 342 of 879 root test files = **38.9%** (74 narrow runs; 3 widened). The reference's history: fired on 2026-09-29 (36%), remedied on 10-02, 22%/10% after | `a03_root_share.py` | **Reproduces, and is higher in the reference's units.** Caveats: one window rich in doc/state changes; today's tree (O.2); step unions, not commits. The reference itself warns one window is weak |
| R10 | S6 saving | 0–6.5 h (upper bound) | the pooled 28.5% × 23 h = 6.55 h. Per step (each step's own doc-only share × its gate) = 9.79 h; minus a 375 s per-run floor = 7.05 h. 17 steps carry the share, with 12.3 h of gate | `a11_s6_bound_and_sum.py` | **Not an upper bound under its own assumption.** Doc-touching steps have the longer gates. The proportionality itself is unmeasured: td-712 names five 3–9 min sub-suite tests that dominate gate time and are invisible to file counts |
| R11 | S9 saving | 7 pairs, ≤ 1.43 h gate + 7 × 258.5 s implementer = ≤ 1.9 h | v06 reproduces 7 pairs / 1.43 h (0.51 h at 400 lines, 1.65 h at 900). The pairs are chosen on outcomes known only afterwards (attempt 1, no stop). Ex ante: 11 pairs, 5 of which later had a retry or stop. Net −0.48 h if a red merged pair re-runs its larger gate; +1.30 h if it only forfeits its saving. The 0.50 h of implementer time is moved, not removed | `lens-verification/v06_merge_candidates.py` re-run; `a10_s9_exante.py` | **Restate**: ≈ −0.5 to +1.3 h on PL |
| R12 | AD position cost (C1, Q5, S5) | 23 min, 0.4% of wall | 16.5 + 6.6 = 23.1 min (E2 §3.4); E1 phases 04+05 = 0.39 h. 23.1 / 5,916 min = 0.39% of 98.6 h | arithmetic | Reproduces (an upper bound on what (b)/(c) could save) |
| R13 | HHHH (C10, S5) | four consecutive heavy resumes | adr-move-readiness 280,529; apply-rule-moves 286,390; model-routing-move 251,734 (+0.7% over the line); eval-kit-repairs 314,836, consecutive 10-29..11-01 in calibration order | `e3_dec409_falsifiers.csv`; `a06_falsifier_chance.py` | Reproduces. A ±1% band still leaves a consecutive pair. But the trigger fires by chance: see I6 |
| R14 | Time to first merge (S3, §6) | 108 h → 45–60 h | 108.2 h reproduces (T0 → 18:51Z). M2 ends 49.8 h after T0. A slice close-out (verifier, checkpoint, merge ≥ ≈ 1.5 h) puts the merge go at ≈ 03:00 local 11-26: answered ≈ 56 h if the user acts before leaving that morning, ≈ 82 h if it falls into the 11-26 absence. Reaching 45 h also needs S1 (minus 5.7 h for I1) | phase table + a05's absence windows | **Restate**: ≈ 51–57 h, or ≈ 82 h, depending on presence; 45 h needs S1 as well. The milestone-to-REQ mapping is unverified, and §6 drops that caveat |
| R15 | S3 total wall "−5 to +3 h" | −5 to +3 h | no computation path in LENS_governance (it lists +1 h per slice against unquantified rework and detection gains) | — | **Unsupported** (asserted range) |
| R16 | ESC-1 latency (S2) | 57 h; ≈ 53 h earlier | Step 53 at 10:11Z 11-26 → CI 19:36Z 11-28 = 57.4 h. A branch CI at M3's end (14:34Z 11-26) plus ≈ 15 min catches it ≈ 52.8 h earlier | git/E2 times | Reproduces, if the branch is pushed at M3's end and the run is read at the next stop |
| R17 | S2 saving "≈ 1–2 h wall" | 1–2 h | the post-merge phase is 1.6 h in total (3 fixes, 4 runs). Under S2 the fix work moves before the merge, and a merge-head CI run (≈ 12–15 min) enters the critical path of *every* pipeline | E1 phase 24; E2 §4 | **Restate**: ≤ ≈ 1.4 h on PL; the upper end of 2 h exceeds the whole phase. Cost ≈ 77 job-min per run reproduces (70.4 + 5.3 + 1.0 + 0.3) |
| R18 | S7 "≈ 1–1.5 min per green run" | 1–1.5 min | max shard 11.3 min against a mean of 70.4/7 = 10.06 min: perfect LPT saves ≤ 1.24 min | e2_ci_runs | Holds as an upper bound |
| R19 | Light review ≈ 0.25 h CP per product bug (C2) | 0.25 h | (review 121.2 + revision 49.0 min + revise gates 2.80 h) / 22 PB = 0.256 h | `lens-verification/v05_costs.py` re-run | Reproduces. The 22 PB is E2's judgment classification |
| R20 | "≈ 11" in-loop guard conflicts (S5 reversal baseline) | ≈ 11 (SQ-17, 21, 22, 24–29) | the listed IDs are 9 (6 in-loop + 3 re-pins). SQ-02/03 (AD round) and SQ-06/07 (planning) were not in-loop | `e2_quality_map.tsv` rows 19–23 | Minor: the baseline is 9, so 50% = 4.5 |
| R21 | "No functional escape"; PL "typical on outcomes" (§6, Q2, Part C §5) | 0 functional escapes; 3 post-merge fixes = median 3 | the cohort's `gh` cache was written at 22:17Z 11-28, 3.4 h after the 18:51Z merge. PL's "72-h" window was ≈ 5% observed, while every prior had all 72 h | file mtimes; E3 definitions | **Right-censored.** "Typical on outcomes" and "no functional escape" are lower-bound readings over hours, not a comparison |

### 1a. Selection share in the reference's units
`a03_root_share.py` (same change sets and same today's-tree approximation as O1):
- Pocket corpora: root 879, eval 117, dashboard_app 66, task-chronograph-mcp 7.
- Root pocket: 77 steps, median 341 selected, 3 widened to full. Over the 74 narrow runs, the median is 342 = 38.9%
  of the root corpus.
- The other pockets select medians of 0–4.

So the trigger condition reads above 25% in the reference's own units, not only in O1's mixed ones. This holds on one
window that is atypically doc/state-heavy (O.2: 18 of 77 steps), at today's tree. The second window that S6's step 1
prescribes is still needed before applying the remedy.

## 2. Inference attacks

**I1 — Waits are presence-confounded, so they are not additive savings [weakening].** "Every hour is on the
critical path" is true of the serial loop. It does not follow that an hour of waiting removed is an hour saved.
- Removing a stop saves at most the machine work until the next must-stay stop, if the user's absence is
  exogenous. a04 found no human message in any of the three sessions during I1, I2, the spec wait or the removal
  wait. 11-26 is Thanksgiving.
- Under that model the two restores together save 21.9 h, not 29.3 h (R3). The saving does not depend on which
  restore goes, and about 7 h of it is a re-timing luck effect.
- The synthesis's figures (29.3 h, "about 30 h avoidable", "52% of touchpoint wait") are all model P0: the user
  would have answered the run card at 17:35 local on Thanksgiving Day.
- The lens text half-concedes this ("assumes the loop would have run on through the I2 night"). It does not
  address the next must-stay stop.
- The synthesis applies the presence effect itself in D4 (answers in 0.5–17 min while present, 5.7–23.6 h after
  the user left) to choose *where* to offer the authorisation. It does not apply it to *how much* the
  authorisation saves.

**I2 — §6 pools a sum of gaps with a moved cost [weakening].** "About 30 h … avoidable" = 29.3 h of restore gap +
1.6 h of post-merge CI loop.
- The first term is P0 (I1).
- The second is mostly *moved*, not removed: the three fixes are still written, and a merge-head CI run joins every
  pipeline's critical path (R17).
- Corrected: ≈ 15–22 h of PL's wall would have been saved by S1, plus ≤ ≈ 1.4 h by S2. "About 30 h" is the
  ceiling, reached only if the user had been present at the next stop.

**I3 — §6's "≈ 5–15 h of machine time recoverable" has no lower bound above zero, and its parts are not additive
[weakening].**
- S6's lower bound is 0, and its ceiling is not a ceiling (R10). S9 can be negative ex ante (R11). S8's "realistic"
  range is unmeasured (R7).
- The three interact. S6 shortens the gates S8 would hide behind: the strict overlap falls from 6.64 h to 6.04 h
  after S6's per-step cut (a11). S9 removes gate runs S8 would overlap.
- S8 saves wall-clock, not machine time (the work is the same and is co-scheduled).
- Defensible: "0 to ≈ 17 h of wall-clock under unmeasured proportionality and contention assumptions; each must be
  measured". The "5" has no computation path.

**I4 — The gate "floor" is a per-run minimum that conflates three costs [weakening for S6/S8 sizing].**
- The 375–420 s per-run minimum includes the driver's commit and its hooks (O.2), a near-constant root selection
  (flow: the same 192 root files for unrelated steps), and the test time proper. The study cannot split them.
- So the same seconds are counted as "fixed transaction cost" (C8, argued against batching), as "selection breadth"
  (S6) and as "hideable" (S8).
- Gate-per-iteration vs selected files has ρ = 0.54 and gate vs files changed ρ = 0.65 (descriptive, 77 steps). The
  floor is therefore not fixed in the sense that S6 can ignore it, nor variable in the sense that S6 can claim all
  of it.

**I5 — The selection reading is right in substance but rests on one atypical window [minor].**
- O1 mixes pockets and replays at today's tree. Re-read in the reference's units (root pocket, narrow runs, root
  corpus), it gives 38.9% (§1a). The "34%" understates the trigger reading, and "the trigger fires" holds on this
  approximation.
- Two limits remain:
  - The window is one pipeline's step unions, with 18 of 77 steps doc/state-touching (those select 561.5 against 284
    files). The reference reads 24% and 34% on the same tree for different windows.
  - The trigger already fired, was remedied and cleared in early October. Re-firing is a regression signal, worth
    stating as such.
- S6's step 1 (measure on ≥ 2 windows) is the correct next move.

**I6 — dec-409's reversal trigger has no error model, so "fired by its letter" carries almost no information
[weakening for S5's framing; it supports S5's restatement].**
- The 250k line sits at the sized median (246,113; 5 of 19 within ±10% of the line). The heavy rate is 8/18 = 44%.
- With independent pipelines, a run of two consecutive heavy resumes appears in 18 sized pipelines with probability
  0.94. For the next two pipelines alone it is 0.20 (heavy only), or 0.40 if fresh spawns count (a06).
- The *falsifier* (ii) ("in most runs") and the *reversal trigger* ("two consecutive") differ:
  - Heavy-only, the falsifier is **not** met (8/19 = 42%).
  - Counting fresh spawns as failed resumes, it is met (17/27 = 63%).
  - 21 of 40 pipelines are unsized.
- The synthesis conflates the two ("(ii) fired by its letter"). The four HHHH pipelines are one 4-day cluster of
  three "move" scopes (adr-move-readiness, apply-rule-moves, model-routing-move) plus eval-kit-repairs. Scope kind
  is a common cause, so the run is not four independent readings.

**I7 — "Its remedy does not reach its cause" rests on n = 1, and that one reading cuts the other way [weakening].**
- The cause claim is one measurement: PL's spec-phase context of 237,345 (E2 §3.2). No pre-AD context exists for
  any cohort pipeline.
- In that pipeline, the context sat under the line at the spec end and at the first resume (237k, 245k). The AD +
  SQ round added ≈ 35–41k, which is what crossed 250k (280,772, then 286,176).
- So on PL the *increment the remedy would move* is the part that crossed the line. Whether moving it removes the
  heaviness or relocates it to a later, larger resume is undecidable from this evidence.
- S5's recommendation (keep the order) may still be right on the barrier argument. Its numerical support here is
  neutral, not confirming.

**I8 — Selection of PL for study, and process drift in the cohort [weakening for every "cohort-typical" or "outlier"
statement].**
- E3 already states this. The synthesis then uses the cohort in a way E3 does not license:
  - "0 of 43 ran CI on the branch" is a census and holds.
  - "Cohort recurrence unknown" (S1) is honest.
  - "Main went red" is motivated as PL-specific, but 28 of 42 priors had a failed main `Test` run within 72 h
    (a09, any cause). That is a base rate supporting S2, though not as a PL anomaly.
- "Typical on outcomes" is right-censored (R21).
- Simpson-type exposure: the per-REQ and per-step comparisons pool Standard and Full across a period in which
  budgets doubled (10-01), the driver arrived (10-05) and per-step gates arrived (11-21). PL is the only pipeline
  fully under per-step gates. Any PL-vs-prior rate on gates or iterations compares regimes, not pipelines.

**I9 — Hindsight selection in S9 and in the restore pre-authorization [weakening].**
- S9 is computed on pairs that passed at attempt 1 with no stop (R11).
- S1(c)'s "the user made exactly that choice at I2" is a choice made after one incident had already cost 5.7 h. At
  intake, before any incident, the take-up is unknown. The saving assumes the authorization is granted.

**I10 — "Step count tracked scope size" (§6) holds by one size measure and fails by the other [minor].**
- By loop-commit lines, it holds: PL ran 1.75 steps per kLOC against a prior median of 7.1, with only 2 of 30
  priors lower (`a12_steps_vs_size.py`).
- By REQs, it fails. PL ran 2.38 steps per REQ (36th of 40). E3's scale-adjusted view puts PL's plan steps outside
  the size band (+2.6 log-SD; 28 predicted at 40 REQs).
- §6 should name the measure: "steps were large per line changed, numerous per requirement".

## 3. Imported claims

| Claim | Where used | Evidence licenses | Verdict |
|---|---|---|---|
| DORA "small batches improve speed and stability" | C6 (one merge of 95 steps), S2/S3 motivation | Survey associations ("predictive pathways", no causal claim; LENS_flow §3 says so). The 2024 figures are secondary-sourced, and the batch-size link is the authors' hypothesis | Used as direction only in the lens. The synthesis's "DORA mechanism, transfers; effect size does not" (C6) is the right limit. **No number in S2/S3 rests on it**: holds |
| Reinertsen U-curve and queueing | the floor as transaction cost (C8); "queue time dominates" | A tier-3 framework for reading the study's own measurements. The lens labels it "qualitative fit, not fitted" | Holds as framing. "Queue time dominates cycle time (51%)" is E1's `tau = inf` split relabelled (R1); the queue was the user's absence, not utilisation (I1). The Reinertsen *mechanism* (high utilisation at a single server) is not what the data show: the queue held at most one item and was idle for most of each wait |
| 200–400 LOC review range (SmartBear/Cisco) | D1, §6 ("reviewed steps already large, median 757"), the rejection of larger reviewed steps | One vendor study of human reviewers at one company (tier 3). It measures inspection rate and size for *human* attention. The light reviewer is an LLM, whose size limits are a context and attention-budget question with no measured curve here | **Outruns its evidence where it is load-bearing.** It is fine as context. The detection trade of larger reviewed steps (C3) is supported by the study's own attribution evidence (V §Q4: reds per milestone, td-705), not by this range, and should rest on that alone |
| dec-409's evidence (Cleanroom, AgentCoder, Konstantinou) | Q5 option (b)/(c) rejection | not appraised here (barrier quality is adversary A's ground) | Not attacked; numbers only: R12 holds |

## 4. Thresholds and reversal triggers

None of the numeric thresholds is derived from an error model. Where I could check observability against the sizes the
cohort actually produces (a09: 22 Standard/Full pipelines a month, 11.6 Full; Full plan-step median 21):

| Proposal | Threshold / trigger | Derived? | Observable with the next pipelines? | Severity |
|---|---|---|---|---|
| S1 | gate time per step +10% over two pipelines | asserted | **No.** Per-run log-SD is 0.51. Against PL's 125 runs, the minimum detectable shift (α .05, power .8) is +41% / +29% / +25% with 20 / 40 / 60 new runs. Between-pipeline scope differences add variance that this ignores. A measured A/B of the autouse fixture over replayed change sets would detect 10% | weakening |
| S1 | > 5 opt-outs; > 1 false `environment-disturbed` per pipeline | asserted | Countable, so observable. The false-stop base rate is unknown (PL: 2 true disturbances in 95 steps) | minor |
| S2 | three pipelines with nothing caught and > 1 spurious stop | asserted | Yes. 28 of 42 priors had a failed main `Test` run within 72 h (any cause), so "nothing caught over three" has P ≈ 0.04 if S2 works. The AND with spurious stops makes reversal rare | holds |
| S3 | plan > 2 × Full median (42 steps) | anchored to the cohort median, not to an error model | 2 of 40 priors exceed it in 57 days (≈ 1 a month). "Three staged plans" therefore needs ≈ 3+ months *and* "staged" chosen each time | minor (slow, not broken) |
| S3 | per-slice interface rework exceeds "single-merge pipelines of similar size" | — | **No comparator**: 1 prior is at ≥ half PL's size | weakening |
| S4 | > 2 false refusals per pipeline over three; enum > 1 legit refusal a month | asserted | Countable. Fine as policy | minor |
| S5 | in-loop guard-conflict SQs not below 50% of PL's ≈ 11 at comparable size over two pipelines | asserted; the baseline is 9, not 11 (R20) | **No**: "comparable size" means ≥ ≈ 48 steps, which 1 of 40 priors meets. At typical size the expected count is ≈ 9 × 18/95 ≈ 1.7, where Poisson noise swamps a 50% reduction. Normalise per planned step and pool over ≥ 5 pipelines | weakening |
| S5 | the restated falsifier (ii) and the new SQ-33-class falsifier: "two consecutive pipelines" | same structure as the trigger that fires by chance | Base rates unknown. Without them, "two consecutive" is the error-model-free shape that I6 shows fires 94% of the time at a 44% rate. Each needs its base rate stated first | weakening |
| S6 | trigger 25% median share | the reference's own | Must be read in the reference's units (R9), on ≥ 2 windows | holds as a procedure |
| S8 | replay saves ≥ 15% of the serial cycle | asserted | Yes: a controlled replay is the right design. The bar (5.8 h) sits between the strict (6.6 h) and chained (10.8 h) bounds, so the strict design passes only if contention and red-behind cost < 13% of the hideable time | holds |
| S9 | ≤ 600 lines; attempt-2 rate merged > unmerged over two pipelines | the line cap is a v06 sensitivity point (400/600/900) | **No**: with no true effect the trigger fires 37–49% of the time (2–7 merged steps against 30–70 unmerged at p = 0.21). A coin-flip reversal | weakening |

## 5. Per-proposal verdicts on the numbers

| Proposal | Verdict | Corrected statement |
|---|---|---|
| S1 | **restate** | "On PL, removing both restore stops would have saved ≈ 15–22 h of wall-clock, not 29.3 h. The next must-stay stop (run card 2) fell inside the same 11-26 absence. 29.3 h is the ceiling if the user is present at that stop. Whether one or both restores are pre-authorised makes no difference on PL. Cohort recurrence is unknown." The +10% reversal trigger is unobservable (§4); replace it with a fixture-on/off replay |
| S2 | **restate** | "≤ ≈ 1.4 h wall on PL (the post-merge phase is 1.6 h; the fixes move before the merge, and a merge-head CI run joins every pipeline's critical path); ESC-1 ≈ 53 h earlier; ≈ 77 job-min per run." The detection claim holds |
| S3 | **restate** (first-merge figure); **unsupported** (total wall) | "Time to first merge ≈ 51–57 h if slice (a)'s merge go is answered the next morning, ≈ 82 h if it falls into the 11-26 absence; 45 h needs S1 too; the milestone-to-REQ mapping is unverified." The "−5 to +3 h total wall" has no computation path. Its reversal trigger has no comparator |
| S4 | **holds** (no savings figure claimed; the 358-min median is reproduced in E2) | the "0" latency is by construction |
| S5 | **holds** for the 23 min; **restate** the falsifier reading (see §6) | baseline 9 in-loop guard conflicts, not 11; normalise the reversal per step and pool over ≥ 5 pipelines |
| S6 | **restate** | "0 to ≈ 7–10 h, *if* gate time scaled with selected-file count, which is unmeasured and doubtful given five 3–9-min sub-suite tests (td-712). The 6.5 h pooled figure is not an upper bound. The 25% trigger reads 38.9% in the reference's own units on PL's change sets (one doc-heavy window; §1a)." |
| S7 | **holds-as-upper-bound** | ≤ 1.24 min per green run (perfect balance); overrun prevention is the real gain |
| S8 | **holds-as-upper-bound** (bound); **unsupported** (realistic range) | "≤ 6.6 h with one agent per gate, ≤ 10.8 h with agents chained under one gate (PL, excluding red and stopped gates); realistic value unmeasured: that is what the replay is for." Drop "4–8 h" |
| S9 | **restate** | "On PL ≈ −0.5 to +1.3 h. The 7 pairs were chosen with hindsight: of the 11 pairs a planner could see, 5 later retried or stopped. The 0.5 h of implementer time is moved, not saved." The reversal trigger is a coin flip |

## 6. §6 verdict and S5's falsifier reading

**§6 — restate.**
- "The ceremony had to be roughly that way" is not a numbers claim (adversary A's ground). Its counts reproduce:
  61 findings, 12 pre-code SQs, 17 outer-loop catches.
- Four figures need correcting:
  1. "About 30 h … avoidable" → **"≈ 15–22 h would have been saved on PL by S1, ≤ ≈ 1.4 h by S2; 30 h is the
     ceiling only if the user had been present at the next stop"** (I1, I2).
  2. "≈ 5–15 h of machine time plausibly recoverable" → **"0 to ≈ 17 h of wall-clock, non-additive,
     unmeasured"** (I3). The lower 5 has no derivation, and S8 saves wall, not machine time.
  3. "Slicing would roughly halve the time to the first merge" → carry the unverified-mapping caveat and the
     51–82 h range (R14).
  4. "No functional escape" → **"none in the ≈ 3 h observed after the merge"** (R21).
- "Step count tracked scope size" → name the measure (I10).

**S5's falsifier reading — restate.**
- (i) "not met" holds on E2's digest method for PL, where all 5 post-AD amendment events carry SQ numbers. It is
  unmeasurable for 20 of 40 cohort pipelines.
- (ii) The *reversal trigger*'s letter fired (HHHH; R13). The *falsifier* as written ("in most runs") is met only if
  fresh spawns count as failed resumes (63%), and not if heavy resumes alone count (42%).
- Under the observed base rate, the letter fires by chance with P ≈ 0.94 over the sized sequence (I6). "Fired" is
  therefore not evidence against the barrier. That supports restating it as a harm measure, which is S5's own move.
- "Its remedy does not reach its cause" rests on one pipeline's context readings. Those show the AD/SQ increment
  (+35–41k) is the part that crossed 250k (I7), so the claim should read "undetermined".
- (iii) "not met" holds, with E2's unresolved A2 over-read noted.
- Recommended text: "(ii)'s trigger fired by its letter; its threshold sits at the median of the sized resumes, so
  the letter fires by chance; no harm was observed (no failed or truncated resume in the 19 sized runs); whether
  moving acceptance design would remove or relocate heavy resumes is undetermined (n = 1 pre-AD reading)."

## 7. What cannot be settled from this evidence

- **The realised saving of any wait removal** depends on when the user would have been present. The transcripts
  show only when they answered. 15–22 h assumes exogenous absences; 29.3 h assumes presence.
- **How gate time splits** into commit hooks, the constant root selection and test time proper (O.2). It decides
  S6's real size and how much of S8 survives S6.
- **Whether gate time scales with selected-file count.** A handful of multi-minute sub-suite tests (td-712) can
  dominate. Only a timed per-test replay settles S6.
- **CPU contention under S8**, measurable only by the proposed replay.
- **The cohort's recurrence of I1/I2-class incidents** (S1's expected value for a typical pipeline): no cohort
  transcript split exists (E3 §6).
- **Post-merge outcomes of PL** within the 72-h window used for the priors: not yet elapsed at collection.
- **dec-409 (ii)'s cause**: there is no pre-AD context reading for any cohort pipeline, and no record of why 9
  priors used fresh design spawns.
- **Whether M0–M2 form a coherent slice** (S3's first-merge figure).

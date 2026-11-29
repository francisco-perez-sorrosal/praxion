# SYNTHESIS — process-agility study (Phase 3, orchestrator)

Task slug: `process-agility-study`. Aggregator: the orchestrator (never a lens). Inputs: `EVIDENCE.md` (Parts O, A,
B, C; O.5 added at synthesis), `LENS_flow.md`, `LENS_verification.md`, `LENS_governance.md`. The three lenses ran
in parallel and in isolation: each states that it read no sibling lens, no synthesis and not the withheld prompt
(LENS_flow §0, LENS_verification §0, LENS_governance header). The prior orchestrator's hypotheses (the prompt's §6)
are compared only in §9 below, after the reconciliation was written.

Notation: `F-Pn` = flow lens proposal n, `V-Pn` = verification lens, `G-Pn` = governance lens. Confidence uses
`skills/multi-perspective-analysis/references/calibrated-confidence.md` (high > 80%, medium 40–80%, low < 40%).

## 1. Convergence map (independent agreement)

| # | Claim | Flow | Verification | Governance | Reading |
|---|---|---|---|---|---|
| C1 | The design ceremony (spec → acceptance design → SQ round → design → plan) is not where the time went: 3.6 h of machine time pre-loop; AD 16.5 min + SQ 6.6 min serial | §1.1 "not the constraint" | §3: stage position costs 23 min, 0.4% of wall | §2: no lighter path keeps quality | Convergent, high |
| C2 | The per-step verification design is proportionate: light review is the cheapest product-bug detector (≈0.25 h CP per bug; 61 findings, two data-loss shapes); per-step gates catch what milestone gates would catch later and with blurred attribution | §5, §7 | §1, §4 | §7 | Convergent, high |
| C3 | Milestone-only or k-step gates, and fewer-larger reviewed steps, **trade detection for speed** | §7 rows 1–2 | §6 row 1 | §9 (implicit, "ceremony paid for itself") | Convergent rejection |
| C4 | The single largest avoidable block of wall-clock is the environment-safety class: 29.3 h of waiting on two "restore the shared hooks?" questions (I1, I2), plus I3 (sidecars), I4 (host tools), ESC-1 (registry-less runner), ESC-3 | F-P1 | V-P1 | G-P3 | Convergent, high. Three independent remedies that compose: prevent (hermetic), detect (gate digest), pre-authorize (restore) |
| C5 | CI never ran on the branch (0 of 43 pipelines); runner-only escapes (ESC-1, ESC-2) surfaced post-merge and turned main red | F-P2 | V-P2 | G-P1 (CI per slice) | Convergent, high |
| C6 | Integration batch = one 98.6 h merge of 95 steps; nothing in the process asks "one merge or several?" | §2.1 (DORA mechanism, transfers; effect size does not) | — | F1.3, G-P1 | Two lenses; medium |
| C7 | Records repaired or written after the fact (SQ-27..32 median 358 min late; traceability repaired by 2 charged spawns; calibration row without enum, validator passes; ~15 plan-amendment slips; + O.5: 154 follow-ups rewritten into the grammar at close-out) | — | §3 (SQ-27..29 late) | §3, G-P2, G-P4, G-P6, G-P7 | One lens owns it; O.5 strengthens it |
| C8 | The per-step gate is a fixed transaction cost (≈7 min floor per run; ≈97 runs ≈ 11.3 h of the 25.66 h), and its selection is broad (median 346 test files ≈ 34%; path-literal 59%; doc/state-only path-literal 28.5%; the reference's own 25% trigger fires) | §1.3 (192 identical root files for three unrelated two-file steps) | §2a, V-P4 | — | Two lenses, different angles; medium |
| C9 | The Full spawn budget was crossed (43–44 of 32) at the rework with no stop and no question; at Full after the verifier no branch of the overrun rule applies | — | — | F5.1, G-P4(3) | One lens; high on the event |
| C10 | dec-409: falsifier (i) not met; (iii) not met; (ii) fired by its letter (HHHH in the cohort, PL 275–286k) but its remedy does not reach its cause (spec-phase context 237k before AD) and would weaken the barrier | §1.1 (AD not the constraint) | §3, V-P6 (option d) | — | One lens decides; flow consistent |

## 2. Divergences and how they are reconciled

| # | Divergence | Reconciliation |
|---|---|---|
| D1 | **Fewer, larger steps.** Flow rejects them (every reviewed step is already > 400 lines, median 757; light review takes the diff as input). Verification proposes merging small adjacent steps (V-P7). | Compatible. V-P7 merges only *unreviewed*, attempt-1, same-milestone pairs ≤ 600 lines, so the review input is untouched; flow's rejection concerns reviewed steps. Kept as a small proposal (S9). |
| D2 | **Concurrent gate pockets.** V-P5 (low confidence, measure first) vs flow §7 ("for a typical small step only root and a 2-file eval selection run; gains seconds"). | Flow reproduced the pocket mix for steps 14, 24, 45; verification had no per-pocket timings. Folded into S8's replay measurement; not ranked on its own. |
| D3 | **Pipelined loop** (F-P3: overlap the next agent with the current gate in a snapshot worktree, ≤ 9.86 h bound, 4–8 h realistic). Verification deferred a narrower overlap (review with gate) "for complexity, not quality". Governance silent. | Not contested on quality, but it adds a second linked worktree — the very mechanism (shared `.git`) behind I1/I2. Ranked low, conditional on S1 and a replay measurement (S8). |
| D4 | **Restore pre-authorization: when to offer it.** Flow: at the pre-mortem gate. Governance: in the intake `AskUserQuestion` batch (answered in 5.7 min, user present). | Intake, because the user is demonstrably present then (flow's own observation: questions asked while present were answered in 0.5–17 min, after the user left 5.7–23.6 h), and the scope's reach (hooks, installer, home) is known at intake. |
| D5 | **`FOLLOW_UPS.md`.** Governance: "consumed mechanically by the cleanup gate; keep". O.5 (added after the lenses): 154 open items triaged in one end batch and rewritten into the grammar by a scratch script. | Both hold: the record is consumed (keep it), but its states were not written through the grammar module. Folded into S4(b). |

## 3. Blind spots surfaced at synthesis (no lens ranked them)

- **B1 — the follow-ups batch** (O.5). Handled in S4(b).
- **B2 — late decisions of substance.** SQ-33 (the design settled a REQ tension silently) was caught by the verifier
  ≈ 70 steps and 2.9 days after the design commit, and it produced the 7.2 h overnight removal-decision wait. Flow
  (§1.4 "ask while the human is present") and governance (F4.2) both name it and both hand it to the other side;
  verification's ADR draft adds an SQ-33-class falsifier but no remedy. The design phase already carries the
  behavioral contract's Register Objection and the verifier's `[MISSING-OBJECTION]` tag. No lens gathered evidence
  for a remedy; recorded as an open question for the dec-409 amendment (S5's falsifier), not as a proposal.
- **B3 — orchestrator context.** Three automatic compactions at ≈ 967k mid-loop (A §3.4). No defect was attributed to
  them (governance §11). Slicing (S3) would create real phase boundaries; no separate proposal.

## 4. Answers to the §9 questions

**Q1 — Where did the time go?** Wall 110.6 h (first prompt → release; A §1.2). The path was strictly serial (one
request in flight, pockets in order, every stop halts the loop), so the critical path is the wall-clock (flow A1).
- Machine 53.6 h: tests and gates 29.1 h (driver `record`/`next` 26.3 h), agent reasoning ≈ 16.4 h, orchestrator
  ≈ 8.1 h.
- Waiting on the user 56.6 h: incident-restore confirmations 29.3 h, decisions of substance 16.7 h (spec questions
  9.5 h, removal behaviour 7.2 h), pre-pipeline intake night 9.3 h, policy stops 1.3 h.
- Unexplained 0.4 h.
- By stage: pre-loop 22.7 h wall / 3.6 h machine; loop 74.0 h / 44.0 h; post-loop 13.9 h / 6.0 h (LENS_flow §1.1).

**Q2 — What did each mechanism catch, and what escaped?** (LENS_verification §1.) Light review 61 findings (PB 22,
two data-loss shapes); step gate 4 retried steps + 14 outer-loop reds + SQ-27..29; acceptance design/planning 12 SQs
before code; checkpoint 2 reds; verifier 1 FAIL (SQ-33) + residual SQ-35; CI 2 runner-only escapes. Every recorded
escape is an environment or suite-cost escape (ESC-1..4, I1–I4); no functional escape is recorded post-merge.

**Q3 — Tier, slicing, lighter configuration.** Full was right on every signal. The scope should probably have been
sliced into 2–4 merges along its REQ groups (governance F1.2). The only lightening available by saying so was
automated mode, and it was used; the hackathon spine is project-wide (a settings change, ask-first) and drops
acceptance design, so it trades detection. What is missing is not a lighter tier but a planned slicing decision.

**Q4 — Fewer, larger steps or milestone gates?** Milestone-only or k-step gates and larger reviewed steps trade
detection (C3) and are not recommended. What keeps detection while lowering cost: an *added* asynchronous milestone
gate (branch CI, S2), selection precision under the open-event audit (S6), merging small unreviewed adjacent steps
(S9), and overlapping the gate with agent work (S8, measure first).

**Q5 — dec-409.** Falsifier (i) not met; (iii) not met; (ii) fired by its letter but its remedy does not reach its
cause. Options: (a) costs 23 min serial (0.4% of wall); (b) saves ≤ 23 min and loses the Boundary-Assumption lever;
(c) saves ≈ 10–15 min, weakens independence and adds a second commit lane on the shared `.git`; **(d) keep the order,
add a plan-time guard-conflict sweep, restate falsifier (ii) as a harm measure → recommended** (S5).

**Q6 — Records consumed; generated or validated at write time.** Consumed and outcome-changing: Boundary Assumptions,
`SYSTEMS_PLAN.md`/`RESEARCH_FINDINGS.md`, `PROMPT_*.md`, `HANDOFF.md`, `VERIFICATION_REPORT.md`, the SQ record,
`INTERFACE_DESIGN.md`. Repaired after the fact: late SQs, traceability, calibration row, plan amendments, follow-ups
(O.5). None of the low-read artifacts can be dropped: none has a guard (dec-378).

**Q7 — Touchpoints.** 17 in the pipeline: 8 decisions of substance and 3 ask-first items stay. The two restore stops
(29.3 h, 52% of touchpoint wait) are pre-authorizable at intake with a scoped, hash-pinned restore (the user made
exactly that choice at I2). Automated mode can be an optional intake sub-question (≤ 0.25 h).

**Q8 — Post-merge discoveries and incidents.** Post-merge: 1.6 h machine, 3 red/cancelled CI runs, main red.
Incidents: ≈ 30 h wall (29.3 h waiting). Prevention: hermetic-by-default tests plus a mechanical shared-state check
at the gate (incident class) and branch CI (runner-only class) — disjoint classes, both needed.

**Q9 — Suite cost.** Per gate: median ≈ 9.4 min per implement record (V v05), ≈ 7 min floor per run (F F4); median
derived scope 346 test files (≈ 34%). Per CI run: 11.9 min wall / 70.4 root job-min green, shards 6.2–11.3 min
(hash-placed, duration-blind). Lowering without losing detection: S6 (selection precision under audit), S7
(duration-aware shards), S8 (overlap), S9 (small merges).

**Q10 — The verdict.** See §6.

## 5. Ranked proposals (survivors of reconciliation; the adversaries attack these)

Each keeps or raises detection by the evidence cited; each has a dec-378 guard. None touches always-loaded content
(measured baseline 20,185 / 25,000 tokens, `measure_token_budget.py`, 2026-11-28, by two lenses).

### S1 — Environment safety by construction (merges V-P1, F-P1, G-P3) [high]
- **Problem.** I1/I2 29.3 h of waiting + ≈ 0.5 h restore work; I3 23 sidecars in the real home; I4 host `brew`,
  `npm`, `launchctl` reached; ESC-1 (57 h latency) and ESC-3 hermeticity escapes; ≥ 13 manual hook/home checks
  (A §5, B §1.3). 67 test files set HOME one by one; no session-wide default (V §Q8).
- **Change.** (a) A root, autouse, session-scoped test environment: HOME, XDG_*, `GIT_CONFIG_GLOBAL`, `PRAXION_*`
  under a temp dir; a stand-in `bin/` refusing `brew`/`npm`/`launchctl`/`pipx`/`uv tool`; caches stay real; an
  audited opt-out marker. (b) The step-loop `record` digests a watched set (git common dir `hooks/` and `config`,
  `~/.praxion`, project-declared paths) before and after the attempt and the gate; a difference stops with
  `environment-disturbed`, keeping the pre-image. (c) A byte-exact restore of that pre-image runs unattended only
  under a scoped authorization the user grants once in the intake batch, and only when the post-image matches bytes a
  Praxion verb writes; otherwise stop and ask. (d) Plans run live probes of hook/config-writing verbs only in a
  throwaway clone.
- **Saving.** 23.6–29.3 h on PL (low end if the first occurrence still asks); cohort recurrence unknown.
- **Quality.** Detection moves earlier (manual → mechanical at every gate; ESC-1 reproduces under an empty HOME, so
  Step 53's gate would have gone red).
- **Guard.** Per-pocket canary (home/XDG resolve under the session temp dir; stand-ins refuse); a gate scenario that
  writes a fixture common dir must end `environment-disturbed`; an opt-out count check.
- **Reversal.** Gate time per step +10% over two pipelines, or > 5 legitimate opt-outs; > 1 false
  `environment-disturbed` stop per pipeline, or a disturbance found by hand.
- **Interactions.** Additive stop cause (dec-432 §5, dec-467 gate block); dec-379's Bash-path gap. Needs the user's
  scoped authorization for (c). Generalizes (driver-level (b)); (a) ships to managed projects only by a separate
  baseline decision. Size: Standard (could split a/b).

### S2 — Branch CI at milestone boundaries, asynchronous, green before merge (merges F-P2, V-P2) [med-high]
- **Problem.** 0 of 43 pipelines ran CI on their branch; ESC-1 surfaced 57 h after its step, ESC-2 13–17 h; 3
  red/cancelled runs on the release path; main went red.
- **Change.** At each milestone end the orchestrator pushes the pipeline branch (scoped standing authorization: that
  branch only, never main, never a merge) and opens or updates a draft PR (`test.yml` already triggers on
  `pull_request` to main) or dispatches CI; it reads the run at later stops; red → `branch-ci-red` stop; the exit
  procedure refuses a merge without a green run at the merge head.
- **Saving.** ≈ 1–2 h wall on PL; main never red from a pipeline; ESC-1 ≈ 53 h earlier. Cost ≈ 77 job-min per run.
- **Quality.** Added, not substituted: the local whole-suite checkpoint (dec-084) stays.
- **Guard.** A merge-time `gh run list` check, pinned by tests over recorded JSON.
- **Reversal.** Over three pipelines branch CI catches nothing local gates missed and causes > 1 spurious stop →
  fall back to one pre-merge run (still before merge).
- **Interactions.** Pushing is ask-first: adoption is the user's scoped authorization. Size: Lightweight–Standard.

### S3 — A planned slicing decision at the pre-mortem gate (G-P1; flow C6) [medium on direction, low on magnitude]
- **Problem.** One merge after 95 steps; one verifier at Step 95 (SQ-33 caught ≈ 70 steps late); CI after the
  single merge; a 3.5-day loop phase with no handoff boundary; splitting reachable only through a budget overrun.
- **Change.** Above a plan-size threshold (e.g. > 2× the Full plan-step median, or REQ groups with disjoint files)
  the planner names candidate merge points at milestone ends where main stays coherent, each with the REQs/ACs it
  closes; the orchestrator offers "single" or "staged" as one sub-question at the pre-mortem gate; staged merges
  reuse the existing split procedure (new slug per slice, verifier per slice, merge go per slice). Spec, acceptance
  design and interface design run once for the whole scope.
- **Saving.** Time to first merge on PL perhaps 108 h → 45–60 h (extrapolation; the milestone-to-REQ mapping is
  unverified); total wall roughly neutral (−5 to +3 h).
- **Quality.** Verifier and CI per slice move detection earlier. Risks: partial features on main; cross-slice
  interface regressions (the whole-scope acceptance kit stays in `tests/acceptance`).
- **Guard.** A plan check: a plan above the threshold must carry a `Merge points:` line (`single — <reason>` or a
  list).
- **Reversal.** Over three staged plans, per-slice interface-mismatch rework exceeds single-merge pipelines of similar
  size, or a staged merge leaves main red for a reason the slice's verifier passed. Size: Standard.

### S4 — Records written through their tools and validated when written (G-P2, G-P4, G-P6; O.5) [high for a, c; medium for b, d]
- **(a)** A commit-time Spec-Question check: refuse a commit that changes an outer-loop file after the first
  production commit unless the same commit's `ACCEPTANCE_TESTS.md` carries an answered SQ naming it (or the step is a
  planned driver-binding step). The rule itself says this guarantee is missing (`coordination-details.md § Spec-Question
  Routing`). Moves SQ record latency from a median 358 min to 0 and removes the verifier's records-residual class.
- **(b)** Follow-up final states written only through `_follow_ups.py` (a close/transition verb), never by hand or
  scratch script; the open count surfaced at each milestone boundary. No change to dec-511's timing (the follow-up
  pass stays after the feature's last commit and the verifier). Removes the O.5 grammar rewrite.
- **(c)** Close-out: write `spawn_count.py --json` figures into the calibration row before the iteration ledger is
  deleted (`clean_work_safety.py` blocks deletion until it is); validate the Retrospective enum on rows after a
  cutover; report a post-verifier Full overrun, where no re-tier/split branch applies, at the next ask-first
  touchpoint (the merge go) instead of recording it silently.
- **(d)** Validated plan amendments: refuse a step block without its `**Implementation**:` marker; exact backtick
  Files membership; list untracked or changed paths under declared directories left out of the commit.
- **Guards.** Golden good/bad cases per check; the verifier's commit-order check stays as defence in depth.
- **Reversal.** > 2 false refusals per pipeline over three pipelines (a); the enum check refuses > 1 legitimate row a
  month (c); an amendment the driver would have processed correctly is refused (d). Size: Lightweight each.
- Traceability derivation (G-P7, low confidence, feasibility not probed) is deferred to a parity spike, not ranked.

### S5 — dec-409: affirm the order; plan-time guard-conflict sweep; restate falsifier (ii) (V-P6) [medium]
- **Problem.** ≈ 11 existing-guard conflicts surfaced as in-loop stops or late re-pins (SQ-17, 21, 22, 24–29); the
  reversal trigger fired by letter with no action, and its remedy would not reach its cause.
- **Change.** (1) Order stands. (2) At planning, run `resolve_test_scope.py --changed <union of Files> --json`, keep
  outer-loop and frozen-guard selections, and raise each contradicted guard as an SQ in one batch before the
  go-ahead. (3) Falsifier (ii) becomes a harm measure (a resume fails or truncates, or a `[MISSING-OBJECTION]`-class
  verifier finding traceable to lost spec context, in two consecutive pipelines); 250k stays a spawn-charging rule.
  (4) Add an SQ-33-class falsifier (silent design settlement of a REQ tension recurring in two consecutive
  pipelines).
- **Quality.** Guard conflicts move from the gate to planning; the gate stays as backstop. Barrier unchanged.
- **Guard.** A planning check fails when the plan lacks the sweep line; per-pipeline count of in-loop
  guard-conflict SQs. **Reversal.** In-loop guard-conflict SQs do not fall below 50% of PL's ≈ 11 at comparable size
  over two pipelines. Size: Lightweight. ADR: supersedes dec-409 in part (Disconfirmation only), re-affirms dec-408.

### S6 — Gate selection precision under the open-event audit (V-P4; flow C8) [medium]
- **Change.** Measure with `measure_selection_size.py` over PL's change sets at more than one window; if the
  reference's 25% trigger fires (O1 approximation reads ≈ 34%), apply its prescribed remedy — restrict production
  path-literal propagation — accepted only if `check_gates_bite.py` stays green. Flow's observation (192 identical
  root files for unrelated two-file steps; import fan-in and `**` declared scanners) is an input to the measurement.
- **Saving.** 0–6.5 h per pipeline of this size (upper bound). **Guard.** `check_gates_bite.py` before/after;
  `measure_selection_size.py --compare-ref`. **Reversal.** A later checkpoint/CI red the old edges would have
  selected. Size: Standard. Within the existing selection contract (no ADR superseded).

### S7 — Duration-aware shard placement, closing td-712 (V-P3) [high on neutrality, medium on saving]
- LPT assignment from a committed durations file refreshed from the junit artifacts; unknown tests fall back to
  CRC-32. Guard: the exactly-one-shard property test plus a predicted-max-load ≤ 0.8 × timeout test. Saves ≈ 1–1.5
  min per green run and prevents overruns (two in PL). Lightweight, cicd-engineer.

### S8 — Overlap the next agent with the current gate, after a replay measurement (F-P3; D2, D3) [low on realized saving]
- A spike first: replay a harvested plan (`step-loop-driver` harvest has a replay harness) measuring wall and CPU
  contention, including concurrent pockets (V-P5). Only if the replay saves ≥ 15% of the serial cycle does a Full
  change follow (one agent request plus at most one gate run outstanding; candidate commits; snapshot worktree;
  `gate-red-behind` stop), and **only after S1(b)** guards the shared `.git`. Bound ≤ 9.86 h on PL, realistic 4–8 h.
  Amends dec-432 Decision 2 and dec-517's lifecycle falsifier.

### S9 — Merge small adjacent unreviewed steps at planning (V-P7; D1) [medium, small]
- Same milestone, no `review: force`/`tier: H`, no one-way door, both expected attempt-1, combined ≤ ≈ 600 lines.
  PL: 7 pairs, ≤ 1.9 h. Guard: plan validation flags a merged step carrying review force. Reversal: attempt-2 rate on
  merged steps exceeds unmerged over two pipelines. Lightweight.

## 6. Proportionality verdict (synthesis)

**The ceremony had to be roughly that way; the wall-clock did not.** For a scope that rewrote four subsystems and
can delete user data and reach the host, the Full tier, the pre-loop stages (3.6 h of machine time) and the per-step
verification (light review, gates, acceptance tests) were proportionate, and they paid for themselves: 61 review
findings including two data-loss shapes, 12 Spec Questions before code, 17 outer-loop catches, no functional escape.
About 30 h of the 110.6 h (the two restore waits and the post-merge CI loop) bought no quality and was avoidable by
making the environment safe by construction and integrating on the branch — changes that raise detection. A further
≈ 5–15 h of machine time is plausibly recoverable from gate precision, small-step merges and overlap, each to be
measured first. Slicing would roughly halve the time to the first merge without lowering ceremony per slice. The 95
steps themselves were not over-fragmentation: reviewed steps were already large (median 757 lines); step count
tracked scope size.

## 7. Considered and rejected (not ranked)

Milestone-only or k-step gates; fewer, larger reviewed steps; thinning light review; replacing the local checkpoint
with branch CI; dec-409 options (b) and (c); reversing dec-409 by its trigger's letter; a per-task hackathon spine;
a "large scope, light ceremony" tier (no evidence base; would have removed the catches that found data-loss shapes);
parallel implementers (prior rejection, no new evidence); auto-answering decisions of substance; pre-authorizing
spend, merge or release; raising the Full budget; merging `WIP.md` into the plan (dec-395); dropping low-read
artifacts (no guard); concurrent pockets on their own (flow: seconds of gain); traceability derivation before a
parity spike.

## 8. For the adversaries

Attack S1–S9 (and the verdict) on: (1) "assume adopted, quality dropped six months later — how?"; (2) whether each
detection claim is actually evidenced; (3) whether each guard is executable and would fire; (4) the quantitative
claims, savings ranges and n = 1 / n = 42 generalizations; (5) conflicts with the user's standing policy, settled
ADRs and managed projects.

## 9. Comparison with the prior orchestrator's hypotheses (done only after §1–§8 were written)

| Prior | What the lenses found on their own | Status |
|---|---|---|
| H1 the loop, not the stage order, was the critical path | C1: pre-loop 3.6 h machine; AD 23 min = 0.4% of wall; loop 74 h wall / 44 h machine | **Confirmed** |
| H2 cheap per-step checks + full scope at milestones | C3: all three lenses reject milestone-only gates as a detection trade; the gain survives in other forms (S6 precision, S8 overlap, S9 small merges) | **Disconfirmed as stated; reshaped** |
| H3 no scope checkpoint; slice into increments | G F1.3/G-P1; flow C6 | **Confirmed** (magnitude low confidence) |
| H4 CI on the branch gains quality and speed | C5 (F-P2, V-P2); cohort-wide 0 of 43 | **Confirmed** |
| H5 record ceremony (154 follow-ups; late SQs; validate at write time; audit consumption) | C7 (G-P2/P4/P6); O.5 confirms the 154 follow-ups and their grammar rewrite; consumption audit: no droppable artifact under dec-378 | **Confirmed** (the drop half finds nothing droppable) |
| H6 environment hazards; hermetic by default with a guard | C4, the largest avoidable block | **Confirmed, and larger than any other lever** |
| H7 the suite is a tax on every gate | C8 (gate 54% of machine time; fixed floor; broad selection); tests/prod lines 1.28:1 gross in the loop (not 1.5) | **Confirmed in substance; ratio corrected** |
| H8 spawn budget overrun without consequence | C9 (crossed at 07:54Z on 11-28; no stop; no rule branch applies) | **Confirmed** |
| H9 the split stage keeps the contract lever, gain bounded by AD time | V §3: gain ≤ 23 min (bounded as H9 said), at a cost to independence and a second commit lane | **Bound confirmed; recommendation rejected** |
| H10 some touchpoints pre-authorizable or batchable | Q7: the two restores (29.3 h) yes; go-aheads and run cards stay (policy) | **Confirmed, narrowly** |

What the lenses found that the priors did not: light review as the cheapest product-bug detector; dec-409's trigger
having fired by its letter in the cohort (HHHH) with a remedy that misses the cause; a plan-time guard-conflict sweep;
the gate's fixed floor and the reference's own selection trigger firing; the pipelined-loop bound; answer latency
by user presence (0.5–17 min vs 5.7–23.6 h).

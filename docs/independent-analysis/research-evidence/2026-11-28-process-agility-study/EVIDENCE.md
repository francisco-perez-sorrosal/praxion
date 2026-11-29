# EVIDENCE — process-agility study (Phase 1, merged)

**What this is.** The merged evidence base for the process-agility study (task slug `process-agility-study`, Spike).
Three collectors ran in parallel on disjoint scopes and wrote fragments that are reproduced verbatim below; the
orchestrator merged them, reconciled the overlaps, spot-checked numbers against git and the scripts, and added one
measurement (O1). No collector saw the prior orchestrator's hypotheses.

| Part | Collector | Scope | Scripts | Tables |
|---|---|---|---|---|
| A | E1 (researcher, sonnet) | phase timeline and four-way wall-clock split, per-step table, spawns/tokens/compactions, user touchpoints, incidents | `tmp/process-agility-study/scripts/e1/` | `tables/e1_*.csv` |
| B | E2 (researcher, sonnet) | quality map and escapes, artifacts and records, dec-409 falsifiers (this pipeline), suite and CI cost | `tmp/process-agility-study/scripts/e2/` | `tables/e2_*.tsv` |
| C | E3 (researcher, sonnet) | baseline: 42 prior Standard/Full pipelines since dec-409, dec-409 falsifiers across the cohort, lighter configurations | `tmp/process-agility-study/scripts/e3/` | `tables/e3_*.csv` |
| O | orchestrator | corrections, reconciliation, O1 derived-scope replay | `tmp/process-agility-study/scripts/orch/` | `tables/o1_scope_replay.csv` |

## O. Orchestrator corrections, reconciliation and additions (read first)

### O.1 Correction — the `Result:` trailer is the step's `**Check**:` run, not the derived scope

E1 §2 ("Tests counted", median 27) and E2 §4 ("Derived-scope size", median 29.5) both read the `Result: pass=…`
trailer on the step's commit. Per `scripts/_step_loop_gate.py:279` (`gate_result_lines`), when both runs are green the
deciding (last) line is the **check's** line, and the commit carries one `Result:` line. So those figures measure the
step's own `**Check**:` command, not the gate's derived scope. Verified: `git log e2d0d8ab..0d9ebe73^1` has 92 such
trailers, median `pass=` 29.5, max 168 (orchestrator re-count). The derived-scope size is measured instead by O1.

### O.2 Addition — O1: derived-scope replay (approximation)

`tmp/process-agility-study/scripts/orch/o1_scope_replay.py` re-ran `scripts/resolve_test_scope.py --changed <files>
--json` for each of the 77 loop-driven steps, with `<files>` = the union of paths in that step's trailer-carrying
commits. **Approximation:** it runs at today's tree (main after the merge), not at the step's commit, so early steps may
over-count (tests added later can select them). Results (`tables/o1_scope_replay.csv`):

| Quantity (n = 77 steps) | Median | p90 | Max | Sum |
|---|---|---|---|---|
| changed paths per step | 5 | 14 | 41 | 514 |
| derived-scope test files per step | **346** | 624 | 775 | 27,815 |
| pockets selected per step | 4 | 4 | 4 | |

- For scale: the repository holds about 1,003 test files (`git ls-files` matching `test_*.py` / `*_test.py`); the
  root suite collects 22,918 tests (E2 §4, from CI). A median step's derived scope is therefore about a third of the
  test files.
- Selection source over all 27,815 (pocket, test-file) selections: path-literal 16,276 (59%), declared 5,727, import
  5,562, self 170, layout 80. Three steps widened (`decision: widened`).
- The 18 steps whose changed set included `.ai-state/**`, `docs/**` or `*.md` selected a median 561.5 test files
  against 284 for the other 59.
- Together with E1 §2.1 (gate seconds per in-loop step, median 861 s, range 18–4,534 s) and E1 §1.2 (driver `record`
  and `next` calls 26.34 h of the 29.11 h test-and-gate time), this is the gate's cost picture. Gate time per step
  includes the driver's commit and commit hooks (E1 §1.1); the split is not recoverable.

### O.3 Reconciliation of overlapping figures

| Quantity | E1 | E2 | E3 | Reading |
|---|---|---|---|---|
| Wall-clock | 110.59 h (first human prompt 11-24T06:36Z → release 21:12Z 11-28) | — | 98.6 h (first `project-lifecycle` spawn 16:45Z 11-24 → finalize) | Different start/end definitions; both stated. E3's figure is comparable across the cohort |
| Subagent-active time | 18.02 h (transcript segments) | — | 17.9 h (WAL union) | Agree |
| Agent-active incl. orchestrator and gates | 53.57 h | — | not produced for the cohort | E1 only |
| Loop iterations | 165 (driver's own counter; 182 request ids) | — | 166 (WAL spawn summaries) | Agree within 1 |
| Charged spawns (excluding loop iterations) | 44 (36 non-iteration + 8 heavy resumes) | — | 43 (reconstruction) vs Full budget 32 | Agree within 1; `spawn_count.py` prints 209 today because the iteration ledger was deleted at close-out (`td-433`) |
| Light reviews / revisions | 38 / 16 | 38 rounds, 17 `revise`, 61 findings / 16 revision spawns | — | Agree |
| Gate time | 26.34 h union of driver calls | 25.9 h sum of record-call spans | — | Agree within the poll granularity |
| Architect spec→design resume | heavy resumes 275,382 / 284,606 / 355,176 (spawn_count) | 286,176 (first usage after the `Mode: feature` resume) | 275,382 | Different measurement points; every reading is ≥ 250k |
| Compactions | 4 `compact_boundary` records in the transcript | — | — | The brief's "eight compactions" is not borne out by the transcript; E1's 4 stands |
| CI on the branch before merge | — | none | none in 43 of 43 pipelines | Systemic, not specific to this pipeline |

### O.4 Spot checks performed by the orchestrator

- 186 commits in `e2d0d8ab..0d9ebe73^1` (git); 92 carry a `Step N of project-lifecycle` trailer (git). Both match E1/E2.
- Trailer `pass=` median 29.5, max 168, n = 92 (git; see O.1).
- E2's light-review, SQ and CI figures and E3's cohort definitions were read in full; no inconsistency found beyond
  O.1. Judgment calls the collectors flagged (defect kind, touchpoint class, phase boundaries) are left as flagged.

### O.5 Addition at synthesis — the follow-ups record at close-out (orchestrator, after the lenses ran)

Not covered by E2's artifact table (whose `FOLLOW_UPS.md` row shows 2 Write-tool and 44 shell writes, last Write 283
chars). Scripts `tmp/process-agility-study/scripts/orch/o2_followups_count.py` and `o3_followups_context.py`
(structured extraction; ≤ 240-char redacted context) over the main transcript:
- 11-28T08:36:57Z (rework A): the orchestrator plans a "triage of 150 open follow-ups".
- 11-28T19:24:37Z: `clean_work_safety.py` BLOCKs cleanup: "FOLLOW_UPS.md has 154 open follow-up(s)".
- 11-28T19:25:47Z: a scratchpad script `close_records.py` writes the final states ("follow-ups closed: 151").
- 11-28T19:27:05Z: "All 154 follow-ups now read as closed in the record's own grammar: 76 fixed, 43 dropped with a
  reason, 35 ledgered, and none open."
Reading: the record (dec-511) accumulated 154 open items over the pipeline; they were triaged in one end-of-pipeline
batch, and their states were then rewritten into the parser's grammar by a hand-written script at close-out, after
the gate refused them. This was added after the lenses ran, so no lens saw it.

---

# Part A — E1: timeline, steps, counts, touchpoints, incidents


**Study**: process-agility (Spike; measures, does not judge or propose). **Collector**: E1 (flow). E2 (quality map, artifacts, dec-409 falsifiers, suite and CI cost) and E3 (baseline of prior pipelines) are out of scope here.
**Pipeline measured**: `project-lifecycle` (worktree `onboarding-review`, WAL slugs `onboarding-review` then `project-lifecycle`), n = 1.
**Reproduce**: every number below comes from a script in `tmp/process-agility-study/scripts/e1/` (run order in section 0.4); tables are in `.ai-work/process-agility-study/tables/e1_*.csv`.
**Statistics**: the `applied-statistics` skill is not loadable by this agent (no Skill tool). The report therefore gives raw values, medians and ranges only and makes no inferential claim.

## 0. Sessions counted, window, method

### 0.1 Sessions

| Session | Counted? | Why |
|---|---|---|
| `8ada7759-4206-4364-8749-49b97baa0db0` (main checkout, then worktree `onboarding-review`; 2026-11-24T06:05:13Z to 11-28T21:59:45Z) | **Yes, the only orchestrator session** | The first human prompt of the pipeline (the onboarding review) is record 15 of this file, 2026-11-24T06:36:54Z (= 11-23 22:36 local). The scan of every transcript in the project directories (`scan_sessions.py`, raw string counts of the two slugs) found no session that ended before this one started that mentions either slug. |
| its `subagents/` directory: 205 agents (410 files = `.jsonl` + `.meta.json`) | **Yes** | 201 are attributed to `project-lifecycle` by `spawn_count.py`, 4 to `onboarding-review` (1 researcher, 3 claude-code-guide). 201 + 4 = 205. |
| `a2f744d0-...` (11-25T05:06:34Z to :38Z) and `a88edee2-...` (11-28T07:08:45Z to :50Z), under the worktree project dir | **Not counted in time or tokens**; noted | 4-second sessions that begin seconds after the two approved run cards (askuser answers at 05:06:27Z and 07:08:34Z); they are the headless billed readings of `measure_startup_payload.py`. Their tokens are not in any figure below. |
| `555c0c2f-...` (main checkout, 11-24T05:27Z to 11-25T02:50Z) and `7bd48323-...` (worktree `shipped-template-liveness`, 11-25T02:46Z to 11-28T22:10Z) | **Not counted**; concurrency noted | Two other sessions ran in the same window. `555c0c2f` mentions `onboarding-review` in 6 `user`-type records (tool results) from 11-24T06Z to 11-25T02Z and never as a spawn slug; `7bd48323` is a parallel pipeline whose worktree appears in `spawn_count.py`'s sources. Neither was analysed beyond those counts. Any time the user spent there is invisible here; it is a confound for every "waiting on the user" figure. |
| Older sessions of 11-11 to 11-24 (`96dcecee`, `26028ea8`, `fb34a181`, `e713f4f3`, ...) | No | Other work; zero mentions of the two slugs. |

### 0.2 Window and timezone

- T0 = 2026-11-24T06:36:54.505Z (first human prompt). T1 = 2026-11-28T21:12:10Z (`gh release view v0.70.0` answers in the transcript; the release commit `51436416` is 21:11:39Z). **Wall = 110.59 h** (4 d 14 h 35 m); local 11-23 22:36 to 11-28 13:12.
- Local time = UTC-8 (PST; DST ended 2026-11-01, so no shift in the window). Git author dates are local -0800; both are shown where it matters.
- After T1 the session continues (log commit `c0a099d3` at 21:13Z, the study prompts at 21:41Z): outside the pipeline.

### 0.3 What the transcript carries (and what it does not)

Records read: `user`, `assistant` (with `usage`, `requestId`), `system` (`stop_hook_summary`, `turn_duration`, `compact_boundary`), `attachment` (`queued_command`), `queue-operation`; tool calls pair `tool_use` to `tool_result` by id with timestamps. Subagent transcripts carry timestamps on every record. Not carried: user permission rejections and interrupts (only mentioned inside a compaction summary), the step-loop driver's raw envelopes (the orchestrator's `loop.py` wrapper printed a digest), the gate's pockets, `ITERATION_LEDGER.jsonl`, `PROMPT_*.md`, `HANDOFF.md`, `TEST_RESULTS.md` (all deleted with `.ai-work/` at close-out). The scratchpad of the session (`/private/tmp/claude-501/.../scratchpad`) survives but holds only the orchestrator's own scripts and logs.

### 0.4 Scripts (run in this order)

`scan_sessions.py` (session scan), `extract_main.py` (events and usage from the main transcript), `extract_sub.py` (205 subagents: segments, usage, Bash intervals), `extract_driver.py` (every step-loop driver call and its outcome), `build_steps.py` (per-step table, git numstat and trailers), `accounting.py` (the four-way split), `phases.py` (per phase and sensitivity), `counts.py`, `touchpoints.py`, `summary.py` (aggregates quoted below), `render_md.py` (tables in this file). The `spawn_count.py --slug project-lifecycle --json --verbose` output is saved as `spawn_count_pl.json` there.

## 1. Phase timeline and the four-way wall-clock split

### 1.1 Definitions (precise)

All intervals are UTC epoch seconds, unioned (no double counting).

- **Orchestrator active**: a state machine over the main transcript. A turn opens at the first `user` or `assistant` record after a `stop_hook_summary` (or at session start) and closes at the next `stop_hook_summary`. The idle compaction record of 11-24T07:44Z, which opens no turn, is skipped. From the turn the pending spans of `AskUserQuestion` (tool_use to tool_result) are subtracted: those are the user's time.
- **Subagent active**: each subagent transcript is split into segments at every non-tool-result `user` record (a spawn prompt or a `SendMessage` resume); inside a segment all time between the first and last record counts as active; the gap between segments does not (a resumed agent that sat for 9 h is not "active" for 9 h).
- **Background shells**: a `Bash` call with `run_in_background` counts from its `tool_use` to the matching task-notification.
- **(a) agent-active** = union of the three sets above, plus inter-turn latency gaps of 60 s or less (they sum to under one minute here).
- **(b) test and gate run time** = union of `Bash` tool-call durations (`tool_use` to `tool_result`; main and subagent transcripts) whose command matches `pytest | resolve_test_scope | step_loop.py | loop.py (the orchestrator's driver wrapper) | check_*.py | vitest | sync_canonical_blocks.py --check | measure_token_budget | generate_kernels.py --check`. It is intersected with (a): **(b) is a subset of (a) by construction** (0 s of it fell outside (a)). The step-loop `record` call includes the gate's test runs and also the driver's commit (with its commit hooks) and recording; the transcript cannot split these.
- **Gaps** = the complement of (a) inside [T0, T1]: 217 gaps. A gap is *ended by* a human message or an `AskUserQuestion` answer (13 gaps) or by something else (204 gaps, all under 60 s except one of 25.9 min).
- **(c)/(d) boundary (primary)**: a gap ended by a human message or an answer is **(c) waiting on the user** if it is 60 min or shorter, else **(d) idle** (the user was away). Any other gap longer than 60 s is (d). Section 1.4 shows how the split moves with the threshold and with the 00:00 to 07:00 local night.

### 1.2 Totals

| | hours | share of wall | how |
|---|---|---|---|
| Wall T0 to T1 | **110.59** | 100% | |
| (a) agent-active | **53.57** | 48.4% | `accounting.py` |
| of which orchestrator turns only / subagents only / both / background shells | 32.16 / 17.18 / 0.83 / 3.40 | | `phases.py` tail |
| (b) test and gate run time (subset of a) | **29.11** | 26.3% (54.3% of a) | of which the step-loop driver calls (`record` + `next`) 26.34 h (union), subagent `pytest` 1.54 h (706 calls), subagent `check_*.py` 0.11 h |
| (c) waiting on the user (gap at most 60 min) | **1.29** | 1.2% | primary boundary |
| (d) idle (longer gaps, and the unexplained 25.9-min gap) | **55.73** | 50.4% | primary boundary |
| gaps in total | 57.02 | 51.6% | 56.59 h end in a human message or answer, 0.43 h end otherwise |

Additional intervals for scale: subagent transcripts total 18.02 h of active time (implementers 12.44 h over 138 agents, verifiers 2.40 h over 40), against 32.16 h of orchestrator-only time, most of it spent inside blocking `step_loop.py record` calls (the orchestrator waits while the gate runs; the loop keeps one request in flight).

### 1.3 Phases

Boundaries come from events, not from labels: a commit (acceptance tests `a48500d2` 11-25T02:57:06Z; Spec Question answers `85412b78` 03:02:21Z; design decisions `bd83d983` 03:28:32Z; plan `e2d0d8ab` 04:47:03Z; merge `0d9ebe73` 18:51Z; finalize `a2b98133` 19:22:56Z; release `51436416` 21:11:39Z), a spawn (the first spawn of the architect, test-engineer, planner, verifier; the first spawn of the first step of each milestone), or a message (the user's go-ahead at 03:58:38Z and 04:57:46Z, 11-28T18:34:29Z). Milestone ranges were recovered from plan text read in the transcripts: M0 steps 1-7, M1 8-33, M2 34-50, M3 51-59, M4 60-81, M5 82-95 (one reading of the plan said M1 8-34 and M2 35-50; step 34 is the doubtful one). Research is not a phase of its own: the single researcher ran 06:39:56Z to 06:47:08Z inside phase 01. No separate pre-mortem agent exists; the transcript shows the orchestrator reading the pre-mortem section of `coordination-details.md` at 04:42:09Z in the middle of phase 10, and whether a formal pre-mortem pass ran is not determinable from the transcript. "Verification" is the Step 95 verifier; the "checkpoint" is the whole-suite run of the deferred pockets.

| Phase (UTC boundaries in CSV) | Start (local) | Wall h | (a) agent-active h | (b) test/gate h (in a) | (c) wait on user h | (d) idle h | User-stop gaps starting |
|---|---|---|---|---|---|---|---|
| 01 intake and review (research nested: 06:39:56-06:47:08) | 11-23 22:36 | 10.04 | 0.61 | 0.08 | 0.1 | 9.33 | 3 |
| 02 intake gate (goal disambiguation + TASK_BRIEF) | 11-24 08:39 | 0.1 | 0.1 | 0.09 | 0.0 | 0.0 | 0 |
| 03 spec (architect + interface shadow) | 11-24 08:45 | 9.9 | 0.44 | 0.24 | 0.0 | 9.45 | 1 |
| 04 acceptance design | 11-24 18:39 | 0.3 | 0.3 | 0.0 | 0.0 | 0.0 | 0 |
| 05 Spec Question round | 11-24 18:57 | 0.09 | 0.09 | 0.01 | 0.0 | 0.0 | 0 |
| 06 consult (context shadow + data-structure consult) | 11-24 19:02 | 0.36 | 0.36 | 0.0 | 0.0 | 0.0 | 0 |
| 07 design (architect resume, decisions commit) | 11-24 19:24 | 0.07 | 0.07 | 0.06 | 0.0 | 0.0 | 0 |
| 08 post-design hold (acceptance/e2e run, wait for go) | 11-24 19:28 | 0.5 | 0.4 | 0.39 | 0.1 | 0.0 | 1 |
| 09 planning (implementation-planner) | 11-24 19:58 | 0.67 | 0.67 | 0.04 | 0.0 | 0.0 | 0 |
| 10 plan integration and pre-mortem (orchestrator) | 11-24 20:38 | 0.17 | 0.17 | 0.0 | 0.0 | 0.0 | 0 |
| 11 go-ahead wait and loop set-up (steps 1-4 outside loop) | 11-24 20:48 | 0.52 | 0.39 | 0.02 | 0.13 | 0.0 | 3 |
| 12 loop M0 (steps 5-7) | 11-24 21:19 | 0.71 | 0.71 | 0.56 | 0.0 | 0.0 | 0 |
| 13 loop M1 (steps 8-33) | 11-24 22:02 | 12.39 | 11.96 | 6.79 | 0.0 | 0.43 | 0 |
| 14 loop M2 (steps 34-50) | 11-25 10:25 | 13.99 | 8.29 | 4.67 | 0.0 | 5.7 | 1 |
| 15 loop M3 (steps 51-59) | 11-26 00:24 | 6.17 | 6.17 | 4.22 | 0.0 | 0.0 | 0 |
| 16 loop M4 (steps 60-81) | 11-26 06:34 | 34.85 | 11.23 | 7.51 | 0.0 | 23.62 | 1 |
| 17 loop M5 (steps 82-94) | 11-27 17:25 | 5.86 | 5.61 | 2.85 | 0.25 | 0.0 | 1 |
| 18 verification (step 95 verifier) | 11-27 23:17 | 0.61 | 0.61 | 0.34 | 0.0 | 0.0 | 0 |
| 19 rework A (rows 1-5, triage, user decisions wait) | 11-27 23:54 | 8.59 | 1.39 | 0.32 | 0.0 | 7.2 | 1 |
| 20 rework B (removal decisions, small fixes) | 11-28 08:29 | 0.56 | 0.56 | 0.1 | 0.0 | 0.0 | 0 |
| 21 checkpoint (whole suite) and remediation | 11-28 09:02 | 1.53 | 0.81 | 0.5 | 0.71 | 0.0 | 1 |
| 22 close-out (spec archive) | 11-28 10:34 | 0.25 | 0.25 | 0.03 | 0.0 | 0.0 | 0 |
| 23 merge (merge main, finalize, exit worktree) | 11-28 10:49 | 0.55 | 0.55 | 0.01 | 0.0 | 0.0 | 0 |
| 24 post-merge CI (3 fixes, 2 shard overruns) | 11-28 11:22 | 1.6 | 1.6 | 0.26 | 0.0 | 0.0 | 0 |
| 25 release (v0.70.0) | 11-28 12:58 | 0.22 | 0.22 | 0.0 | 0.0 | 0.0 | 0 |
| TOTAL | 11-23 22:36 | 110.59 | 53.57 | 29.11 | 1.29 | 55.73 | 13 |


Reading notes: "User-stop gaps starting" counts gaps (a) to (d) combined that end in a human message or an answer and that start inside the phase. In phase 03 the architect finished its first segment at 16:58:11Z and the orchestrator asked the user at 16:58:57Z; the answer came at 02:32:20Z (9.6 h, 08:58 to 18:32 local); the spec was completed in the next 5 minutes. In phase 16 the 23.6-h answer to the second hook-rewrite question sits inside M4 (11-26T16:34Z to 11-27T16:11Z); in phase 14 the 5.7-h wait is the first hook-rewrite question; in phase 19 the 7.2-h gap is the removal-decisions question (night 01:14 to 08:28 local); in phase 01 the 8.0-h gap is the night between the review deliverable (06:49:43Z) and the next message (14:52:07Z, 06:52 local).

The longest gaps (60 s or more are in `e1_gaps.csv`; top 14 here):

| Gap start (UTC) | Start (local) | Minutes | Ended by | Min in 00:00-07:00 local |
|---|---|---|---|---|
| 11-26T16:34:36Z | 11-26 08:34 | 1417.2 | askuser-answer | 420 |
| 11-24T17:05:04Z | 11-24 09:05 | 567.3 | askuser-answer | 0 |
| 11-24T06:49:43Z | 11-23 22:49 | 482.4 | human-message | 412 |
| 11-28T09:16:58Z | 11-28 01:16 | 431.9 | askuser-answer | 343 |
| 11-26T00:02:40Z | 11-25 16:02 | 341.7 | askuser-answer | 0 |
| 11-24T15:00:29Z | 11-24 07:00 | 77.4 | human-message | 0 |
| 11-28T17:51:41Z | 11-28 09:51 | 42.8 | human-message | 0 |
| 11-25T16:24:39Z | 11-25 08:24 | 25.9 | other | 0 |
| 11-28T06:53:30Z | 11-27 22:53 | 15.1 | askuser-answer | 0 |
| 11-25T03:52:39Z | 11-24 19:52 | 6.0 | human-message | 0 |
| 11-24T16:22:45Z | 11-24 08:22 | 5.7 | askuser-answer | 0 |
| 11-25T04:48:41Z | 11-24 20:48 | 4.7 | human-message | 0 |
| 11-25T04:55:55Z | 11-24 20:55 | 1.9 | human-message | 0 |
| 11-25T04:54:02Z | 11-24 20:54 | 1.1 | human-message | 0 |


### 1.4 Sensitivity of (c)/(d) to the boundary

| Threshold tau (min) / variant | (a) h | (b) h | (c) h | (d) h |
|---|---|---|---|---|
| 15 | 53.57 | 29.11 | 0.32 | 56.69 |
| 30 | 53.57 | 29.11 | 0.57 | 56.44 |
| 60 | 53.57 | 29.11 | 1.29 | 55.73 |
| 120 | 53.57 | 29.11 | 2.58 | 54.44 |
| 240 | 53.57 | 29.11 | 2.58 | 54.44 |
| 600 | 53.57 | 29.11 | 32.97 | 24.05 |
| inf | 53.57 | 29.11 | 56.59 | 0.43 |
| night-split,60 | 53.57 | 29.11 | 1.29 | 55.73 |
| night-split,240 | 53.57 | 29.11 | 2.58 | 54.44 |
| night-split,inf | 53.57 | 29.11 | 37.0 | 20.02 |


How to read it: (a) and (b) do not move. With the primary 60-min boundary 98% of the 56.6 h of user-ended gaps fall in (d), because the answers arrived after 5.7 h, 9.6 h, 7.2 h, 23.6 h and the night. With "no boundary" everything user-ended is (c) (56.59 h). The night variant removes the 00:00 to 07:00 local part of every user-ended gap (to (d)) and leaves the rest in (c): 37.00 h (c) and 20.02 h (d) (the (d) here includes the 0.43 h unexplained gap). The gap lengths do not support any threshold between 60 min and 5.7 h: no user-ended gap is between 77.4 min and 341.7 min, so every threshold from 120 to 240 min gives the same split (2.58 h in (c)).

## 2. Per-step table (95 steps)

How each column was computed: **Step, M, title**: for loop-driven steps the subject of the step's first loop commit (the driver builds it from the plan's step title, so it is the plan title without the type prefix); for the other steps the first plan heading found in tool results, prefixed `(plan title)`, which can be an imperfect match; milestone from the ranges above. **In loop**: the step has at least one commit with the driver's trailer `Step N of project-lifecycle`. **Attempts**: highest `attempt k` in those trailers. **Loop iterations**: distinct driver request ids `sN-...` (implement, review, revise) seen in the driver's output for the step; the driver's own final count was 165 of 202 used (see 3.1). **Gate s**: sum of the durations of the `record` calls for the step's requests (includes `gate-running` re-calls and the driver's commit; see 1.1). **Tests counted**: `pass+fail+skip+pending` in the `Result:` trailer of the step's last loop commit (the only per-gate scope measure the evidence holds). **Light reviews/revisions**: verifier agents named `Step N light review` / implementer agents named `Step N revision`. **Stop causes**: driver `needs-human` stops returned by a `record` call for the step's requests (a stop returned by a `next` call is not attributable to a step and is in 2.3). **Lines +/- (files)**: `git show --numstat` summed over the commits carrying `Step-Loop-Request: sN-*` (revision commits included; the 94 orchestrator commits without a trailer are not attributed). **Agent model**: the models of the step's labelled agents. Pocket names and per-gate scope are not recoverable (0.3). 18 steps have no loop commit: steps 1-4 (before the loop), 60, 63, 69, 70, 75, 78, 79, 81, 87, 91, 92, 93, 94, 95; of these, 69, 70, 75, 78, 79, 87, 91, 93 and 95 show a step-labelled agent outside the loop (`doc-engineer` x6, `test-engineer`, `implementation-planner`, `verifier`); steps 1-3 were run by `test-engineer` under the description "Bind BA-02" and step 4 by the orchestrator (not matched by step label); 60, 63, 81, 92 and 94 have neither a labelled agent nor a loop commit (orchestrator work or an agent labelled otherwise, e.g. "REQ-22: remove the Codex and Cursor rows" at 11-28T06:29Z).

| Step | M | Title (truncated) | In loop | Attempts | Loop iter. | Gate s (record calls) | Tests counted | Light reviews/revisions | Stop causes at record | Lines +/- (files), loop commits | Agent model | Outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | M0 | (plan title) Bind BA-02 (1 of 3): past-release | no | - | - | - | - | 0/0 | - | - | - | no step agent/commit (orchestrator or unlabelled) |
| 2 | M0 | (plan title) Bind BA-02 (2 of 3): the no-stamp | no | - | - | - | - | 0/0 | - | - | - | no step agent/commit (orchestrator or unlabelled) |
| 3 | M0 | (plan title) Bind BA-02 (3 of 3): implement `p | no | - | - | - | - | 0/0 | - | - | - | no step agent/commit (orchestrator or unlabelled) |
| 4 | M0 | (plan title) Baseline measurement for FC-01, F | no | - | - | - | - | 0/0 | - | - | - | no step agent/commit (orchestrator or unlabelled) |
| 5 | M0 | Extract the exit-code contract from the sideca | yes | 2 | 2 | 851 | 115 | 0/0 | - | +123/-34 (3f) | haiku | gate pass |
| 6 | M0 | Split hook composition out of `scripts/install | yes | 1 | 1 | 559 | 63 | 0/0 | - | +167/-63 (3f) | sonnet | gate pass |
| 7 | M0 | Extract the uninstall functions from `install_ | yes | 1 | 1 | 449 | 40 | 0/0 | - | +171/-151 (2f) | sonnet | gate pass |
| 8 | M1 | Define the surface values: `SurfaceSpec`, its  | yes | 1 | 4 | 852 | 114 | 2/1 | - | +834/-6 (4f) | opus+sonnet | gate pass |
| 9 | M1 | Define `Answers` with the mode x placement leg | yes | 1 | 4 | 809 | 38 | 2/1 | - | +514/-20 (4f) | opus+sonnet | gate pass |
| 10 | M1 | Define the v2 stamp: parse, render, evolution  | yes | 1 | 3 | 824 | 44 | 1/1 | revision-failed | +676/-0 (2f) | opus+sonnet | gate pass |
| 11 | M1 | Move the core file templates out of skill pros | yes | 1 | 3 | 1707 | 21 | 0/0 | - | +270/-0 (13f) | sonnet | gate pass |
| 12 | M1 | Declare the core file surfaces: record skeleto | yes | 2 | 2 | 830 | 14 | 0/0 | - | +407/-0 (2f) | sonnet | gate pass |
| 13 | M1 | Declare the local machinery rows and the runti | yes | 1 | 3 | 861 | 35 | 2/1 | revision-failed | +487/-0 (4f) | sonnet | gate pass |
| 14 | M1 | Declare the `CLAUDE.md` managed-block rows fro | yes | 1 | 1 | 418 | 15 | 0/0 | - | +295/-0 (2f) | sonnet | gate pass |
| 15 | M1 | Assemble the contract: aggregate, profiles, di | yes | 1 | 1 | 957 | 19 | 0/0 | - | +478/-17 (10f) | sonnet | gate pass |
| 16 | M1 | Gather the repository once into an immutable ` | yes | 1 | 1 | 375 | 117 | 0/0 | - | +1583/-0 (3f) | sonnet | gate pass |
| 17 | M1 | Classify each surface into its state: the base | yes | 1 | 4 | 863 | 96 | 2/1 | - | +809/-14 (4f) | opus+sonnet | gate pass |
| 18 | M1 | Build the deterministic `Plan`: actions, order | yes | 1 | 4 | 796 | 65 | 2/1 | - | +1344/-13 (4f) | opus+sonnet | gate pass |
| 19 | M1 | Render the tool's text and JSON from a plan or | yes | 1 | 1 | 404 | 30 | 0/0 | - | +1341/-0 (2f) | sonnet | gate pass |
| 20 | M1 | Add the `praxion-project` entry with `status`  | yes | 1 | 3 | 870 | 33 | 0/0 | - | +2219/-307 (11f) | sonnet | gate pass |
| 21 | M1 | Compose the pre-commit hook whole from the ans | yes | 1 | 1 | 567 | 42 | 0/0 | - | +152/-5 (2f) | sonnet | gate pass |
| 22 | M1 | Make the hook writer take the full block list  | yes | 1 | 5 | 1758 | 63 | 2/1 | blocked-marker | +947/-409 (13f) | sonnet | gate pass |
| 23 | M1 | Apply the committed-file actions of a plan ato | yes | 1 | 1 | 420 | 23 | 0/0 | - | +742/-0 (2f) | sonnet | gate pass |
| 24 | M1 | Apply the local-machinery actions through the  | yes | 1 | 1 | 418 | 12 | 0/0 | - | +259/-0 (2f) | sonnet | gate pass |
| 25 | M1 | Wire `apply` into the CLI with the default ans | yes | 1 | 1 | 1004 | 65 | 0/0 | - | +476/-50 (6f) | sonnet | gate pass |
| 26 | M1 | Adopt existing repositories: every file the us | yes | 1 | 1 | 432 | 33 | 0/0 | - | +122/-4 (2f) | sonnet | gate pass |
| 27 | M1 | Adopt existing repositories: pre-existing hook | yes | 1 | 2 | 537 | 90 | 0/0 | conflict-marker | +140/-8 (7f) | sonnet | gate pass |
| 28 | M1 | Add `upgrade`, the ahead refusal and the per-s | yes | 1 | 2 | 820 | 25 | 0/0 | blocked-marker | +447/-40 (5f) | sonnet | gate pass |
| 29 | M1 | Give a fresh clone only its local machinery | yes | 1 | 1 | 409 | 7 | 0/0 | - | +322/-185 (3f) | sonnet | gate pass |
| 30 | M1 | Add the `arch` capability and keep its commit  | yes | 1 | 2 | 1236 | 17 | 0/0 | conflict-marker | +402/-16 (10f) | sonnet | gate pass |
| 31 | M1 | Generate the contract history from the release | yes | 1 | 1 | 668 | 9 | 0/0 | - | +1175/-14 (6f) | sonnet | gate pass |
| 32 | M1 | Migrate a v1 stamp or a v0 record by evidence | yes | 1 | 4 | 836 | 103 | 2/1 | - | +488/-25 (4f) | opus+sonnet | gate pass |
| 33 | M1 | Upgrade a past-release project to equal a fres | yes | 1 | 5 | 3830 | 25 | 1/0 | blocked-marker | +760/-52 (22f) | opus+sonnet | gate pass |
| 34 | M2 | Declare the `tests` capability rows | yes | 1 | 2 | 992 | 9 | 0/0 | conflict-marker | +200/-1 (4f) | sonnet | gate pass |
| 35 | M2 | Add `init` for a brand-new project | yes | 1 | 1 | 404 | 29 | 0/0 | - | +477/-14 (3f) | sonnet | gate pass |
| 36 | M2 | Declare the `quality` capability rows | yes | 1 | 1 | 618 | 17 | 0/0 | - | +274/-1 (5f) | sonnet | gate pass |
| 37 | M2 | Declare the `ci` capability rows with the hub  | yes | 1 | 4 | 1254 | 21 | 2/1 | - | +1252/-53 (20f) | opus+sonnet | gate pass |
| 38 | M2 | Declare the `aac` capability rows | yes | 1 | 1 | 664 | 31 | 0/0 | - | +652/-6 (6f) | sonnet | gate pass |
| 39 | M2 | Declare the `ml` capability rows | yes | 1 | 2 | 1302 | 14 | 0/0 | conflict-marker | +339/-17 (7f) | sonnet | gate pass |
| 40 | M2 | Declare the `obsidian` and `observability` cap | yes | 1 | 1 | 605 | 15 | 0/0 | - | +401/-4 (8f) | sonnet | gate pass |
| 41 | M2 | Declare the Codex and Cursor project rows as ` | yes | 1 | 2 | 598 | 7 | 1/0 | - | +593/-79 (17f) | opus+sonnet | gate pass |
| 42 | M2 | Keep hackathon mode through every verb and pro | yes | 1 | 4 | 1167 | 14 | 2/1 | - | +668/-38 (19f) | opus+sonnet | gate pass |
| 43 | M2 | Delegate sidecar placement to `praxion-sidecar | yes | 1 | 5 | 1477 | 39 | 2/1 | review-revised-twice | +1338/-133 (17f) | opus+sonnet | gate pass |
| 44 | M2 | Add the plugin-source profile and manage Praxi | yes | 1 | 4 | 1263 | 10 | 1/0 | conflict-marker,conflict-marker | +571/-60 (17f) | opus+sonnet | gate pass |
| 45 | M2 | Run the checkout's own copy of the command whe | yes | 1 | 1 | 416 | 7 | 0/0 | - | +82/-1 (2f) | haiku | gate pass |
| 46 | M2 | Make `praxion-claude-dev` load the checkout it | yes | 1 | 1 | 416 | 8 | 0/0 | - | +178/-5 (2f) | haiku | gate pass |
| 47 | M2 | Set up Praxion's own checkout through `praxion | yes | 1 | 4 | 2296 | 49 | 1/0 | - | +423/-111 (7f) | opus+sonnet | gate pass |
| 48 | M2 | Check Praxion's committed surfaces in CI on ev | yes | 1 | 1 | 1371 | 4 | 0/0 | - | +65/-0 (2f) | haiku | gate pass |
| 49 | M2 | Fail the suite when a contract literal is copi | yes | 1 | 1 | 428 | 10 | 0/0 | - | +325/-0 (1f) | sonnet | gate pass |
| 50 | M2 | Pin the entry points an older project's hooks  | yes | 1 | 3 | 833 | 12 | 0/0 | - | +187/-3 (2f) | sonnet | gate pass |
| 51 | M3 | Keep the machine's registry of managed project | yes | 2 | 4 | 3390 | 33 | 0/0 | human-verdict | +502/-5 (7f) | sonnet | gate pass |
| 52 | M3 | Add `list`, `--behind` and `--scan` | yes | 1 | 1 | 427 | 36 | 0/0 | - | +888/-32 (4f) | sonnet | gate pass |
| 53 | M3 | Upgrade every registered project in one comman | yes | 1 | 1 | 1101 | 13 | 0/0 | - | +1052/-534 (6f) | sonnet | gate pass |
| 54 | M3 | Remove the committed surfaces Praxion added an | yes | 1 | 6 | 2624 | 32 | 2/1 | - | +980/-34 (9f) | sonnet | gate pass |
| 55 | M3 | Remove the hooks and git settings and restore  | yes | 1 | 6 | 3995 | 71 | 2/1 | - | +797/-225 (20f) | sonnet | gate pass |
| 56 | M3 | Archive the record to git history, guard the u | yes | 1 | 4 | 881 | 62 | 2/1 | - | +976/-147 (6f) | sonnet | gate pass |
| 57 | M3 | List what a removal leaves for the person to d | yes | 1 | 3 | 878 | 7 | 0/0 | - | +342/-14 (5f) | haiku | gate pass |
| 58 | M3 | Bring back a removed record from git history o | yes | 1 | 1 | 426 | 12 | 0/0 | - | +239/-7 (3f) | sonnet | gate pass |
| 59 | M3 | Return every entry state to where it started a | yes | 1 | 2 | 863 | 22 | 0/0 | blocked-marker,not-driven | +388/-33 (6f) | sonnet | gate pass |
| 60 | M4 | (plan title) Verify the Claude Code hook and s | no | - | - | - | - | 0/0 | - | - | - | no step agent/commit (orchestrator or unlabelled) |
| 61 | M4 | Register the gated session-start check and its | yes | 1 | 2 | 1737 | 56 | 1/0 | - | +535/-2 (7f) | sonnet | gate pass |
| 62 | M4 | Print the one user line and the one model line | yes | 1 | 4 | 2222 | 88 | 1/0 | conflict-marker,blocked-marker,not-driven | +721/-48 (11f) | sonnet | gate pass |
| 63 | M4 | (plan title) Final readings for FC-04, FC-05,  | no | - | - | - | - | 0/0 | - | - | - | no step agent/commit (orchestrator or unlabelled) |
| 64 | M4 | Migrate the consumer-layout harness from skill | yes | 1 | 1 | 425 | 123 | 0/0 | - | +325/-589 (2f) | sonnet | gate pass |
| 65 | M4 | Migrate the first group of onboarding command  | yes | 2 | 2 | 943 | 36 | 0/0 | - | +274/-606 (5f) | sonnet | gate pass |
| 66 | M4 | Migrate the second group of onboarding command | yes | 1 | 3 | 930 | 65 | 0/0 | - | +521/-755 (6f) | sonnet | gate pass |
| 67 | M4 | Migrate the third group of onboarding command  | yes | 1 | 3 | 901 | 54 | 0/0 | - | +594/-921 (5f) | sonnet | gate pass |
| 68 | M4 | Migrate the remaining tests that cite onboardi | yes | 1 | 1 | 18 | 152 | 0/0 | not-driven | +117/-209 (8f) | sonnet | gate pass |
| 69 | M4 | (plan title) Scrub the onboarding phase citati | no | - | - | - | - | 0/0 | - | - | haiku | outside-loop agent |
| 70 | M4 | (plan title) Re-pin the export guard for the e | no | - | - | - | - | 0/0 | - | - | opus | outside-loop agent |
| 71 | M4 | Land the block edits, the contract version, th | yes | 1 | 3 | 2881 | 168 | 0/0 | - | +96/-416 (16f) | sonnet | gate pass |
| 72 | M4 | Thin `/onboard-project` to the judgment layer | yes | 1 | 3 | 2463 | 19 | 0/0 | - | +358/-171 (8f) | sonnet | gate pass |
| 73 | M4 | Rewrite `/upgrade-project` as the per-surface  | yes | 1 | 3 | 2508 | 18 | 0/0 | - | +181/-149 (5f) | sonnet | gate pass |
| 74 | M4 | Add `/offboard-project` | yes | 1 | 3 | 3329 | 14 | 0/0 | not-driven | +159/-1 (6f) | sonnet | gate pass |
| 75 | M4 | (plan title) Rewrite the onboarding guide arou | no | - | - | - | - | 0/0 | - | - | haiku | outside-loop agent |
| 76 | M4 | Delete the retired terminal command, its place | yes | 1 | 1 | 26 | 47 | 0/0 | - | +585/-6299 (34f) | sonnet | gate pass |
| 77 | M4 | Delete the block-refresh skill, the demonstrat | yes | 1 | 3 | 4534 | 161 | 0/0 | not-driven | +2/-2024 (10f) | sonnet | gate pass |
| 78 | M4 | (plan title) Update the scripts and skills cat | no | - | - | - | - | 0/0 | - | - | haiku | outside-loop agent |
| 79 | M4 | (plan title) doc-engineer, onboarding paragrap | no | - | - | - | - | 0/0 | - | - | haiku | outside-loop agent |
| 80 | M4 | Scrub the last retired names and pin shipped-p | yes | 1 | 3 | 2477 | 84 | 0/0 | not-driven | +230/-114 (41f) | sonnet | gate pass |
| 81 | M4 | (plan title) Check the always-loaded budget be | no | - | - | - | - | 0/0 | - | - | - | no step agent/commit (orchestrator or unlabelled) |
| 82 | M5 | Back up every file the machine install replace | yes | 1 | 1 | 516 | 21 | 0/0 | - | +171/-2 (2f) | sonnet | gate pass |
| 83 | M5 | Filter the machine uninstall by ownership and  | yes | 1 | 3 | 1415 | 16 | 1/0 | conflict-marker | +528/-66 (4f) | sonnet | gate pass |
| 84 | M5 | List registered projects and remove only this  | yes | 1 | 1 | 832 | 10 | 0/0 | - | +264/-0 (2f) | sonnet | gate pass |
| 85 | M5 | Remove the plugin last and stop, naming the pa | yes | 1 | 4 | 2910 | 15 | 2/1 | - | +520/-216 (10f) | sonnet | gate pass |
| 86 | M5 | Leave the home as it was: `--yes`, `--purge`,  | yes | 1 | 4 | 1921 | 26 | 2/1 | not-driven | +684/-73 (8f) | sonnet | gate pass |
| 87 | M5 | (plan title) Rewrite the install and uninstall | no | - | - | - | - | 0/0 | - | - | haiku | outside-loop agent |
| 88 | M5 | Sweep the retired terminal command's link on a | yes | 1 | 1 | 527 | 21 | 0/0 | - | +115/-18 (2f) | haiku | gate pass |
| 89 | M5 | Point the marketplace uninstall at the same se | yes | 1 | 1 | 2124 | 27 | 0/0 | - | +44/-99 (6f) | sonnet | gate pass |
| 90 | M5 | Uninstall the Cursor and Claude Desktop target | yes | 1 | 1 | 676 | 19 | 0/0 | not-driven | +465/-28 (4f) | sonnet | gate pass |
| 91 | M5 | (plan title) Reconcile the architecture docume | no | - | - | - | - | 0/0 | - | - | haiku | outside-loop agent |
| 92 | M5 | (plan title) Final measurement for FC-01, FC-0 | no | - | - | - | - | 0/0 | - | - | - | no step agent/commit (orchestrator or unlabelled) |
| 93 | M5 | (plan title) Reconcile the traceability fragme | no | - | - | - | - | 0/0 | - | - | sonnet | outside-loop agent |
| 94 | M5 | (plan title) Run the live journeys on throwawa | no | - | - | - | - | 0/0 | - | - | - | no step agent/commit (orchestrator or unlabelled) |
| 95 | M5 | (plan title) Verify the whole change against t | no | - | - | - | - | 0/0 | - | - | opus | outside-loop agent |


### 2.1 Aggregates (script `summary.py`)

| Quantity | Value |
|---|---|
| Steps / in loop / outside loop | 95 / 77 / 18 |
| Attempts of in-loop steps | 73 steps on attempt 1, 4 steps on attempt 2 |
| Loop iterations per in-loop step | median 2, range 1-6 (n = 77); sum 182 distinct request ids |
| Light reviews | 38 verifier agents on 23 steps (15 steps with 2 reviews, 8 with 1); 72 steps with none |
| Revisions | 16 implementer revision agents on 16 steps |
| Driver `record` calls | 314 calls, 25.66 h in total (median 416 s, range 0.3 to 509 s); 112 of them are `gate-running` re-calls (median 484.8 s each, the driver's 480-s wait bound), 4 more on `next`; 230 calls took 60 s or more |
| Gate seconds per in-loop step | median 861 s, range 18 to 4,534 s (n = 77) |
| Tests counted per step's last gate | median 27, range 4 to 168 (n = 77) |
| Lines in loop commits with a request trailer | +39,828 / -15,796 over 564 file touches; per step added: median 447, range 2 to 2,219 |
| All 186 commits in `e2d0d8ab..0d9ebe73^1` | +49,680 / -19,424 over 949 file touches; 92 carry the driver trailers, 94 do not (+9,852 added, 385 file touches; subjects: test 34, fix 27, docs 14, chore 12, feat 6, refactor 1) |
| Agent model per step | sonnet only 59 steps, opus+sonnet 13, haiku only 12, opus only 2, none 9 |

### 2.2 By milestone

| M | Steps | In loop | Iterations | Gate record h | Subagent active h | Lines added (loop commits) | Wall h of the phase (1.3) |
|---|---|---|---|---|---|---|---|
| M0 | 7 | 3 | 4 | 0.52 | 0.14 | 461 | 0.71 (steps 5-7) |
| M1 | 26 | 26 | 61 | 6.53 | 4.61 | 17,689 | 12.39 |
| M2 | 17 | 17 | 38 | 4.47 | 3.05 | 8,025 | 13.99 |
| M3 | 9 | 9 | 28 | 4.05 | 1.79 | 6,164 | 6.17 |
| M4 | 22 | 14 | 35 | 7.05 | 2.11 | 4,698 | 34.85 (of which 23.6 h waiting on one answer) |
| M5 | 14 | 8 | 16 | 3.03 | 1.78 | 2,791 | 5.86 |

M0 has 3 loop-driven steps in the "In loop" count (steps 5-7) and its wall figure covers only those; steps 1-4 ran in phase 11. Subagent active h sums the segments of the agents whose description names the step.

### 2.3 Driver stops and retries (all 396 driver calls, `e1_driver_calls.csv`)

- Calls: `rec` 278, `record` 36, `next` 73, `status` 7, other 2.
- Outcomes returned: `spawn` 199, `needs-human` 37, `withdrawn` 3, `error: gate-running` 116 (not a stop: re-run at once), `error: usage` 1.
- The 37 `needs-human` stops by cause: `not-driven` 13, `conflict-marker` 9, `blocked-marker` 5, `human-verdict` 4, `revision-failed` 3, `files-glob` 1, `review-revised-twice` 1, `checkpoint-red` 1 (at the end). By the verb that returned them: `record` 25, `next` 12.
- No `budget-exhausted` outcome and no `checkpoint-due` stop appears. The driver's last reported use is 165 of 202 iterations.
- The final whole-suite checkpoint ran only after all steps, rework and the removal decisions: `next` at 11-28T17:02:56Z returned `gate-running` four times (about 8 min each) and `checkpoint-red` at 17:35:48Z (33 min).
- Observation, not a judgement: the 37 stops were handled in the orchestrator session; the user's 17 touchpoints (section 4) are not located at them, except that the first hook-rewrite question (00:02:40Z on 11-26) followed a `review-revised-twice` stop (11-25T23:36Z) and two `conflict-marker` stops (23:42Z and 00:00Z) whose step the wrapper output does not show.

## 3. Counts

### 3.1 Spawns and iterations

Source: `spawn_count.py --slug project-lifecycle --json --verbose` (read-only) and the transcripts (`e1_agents.csv`, one row per agent).

| Quantity | Value | How |
|---|---|---|
| Agent tool calls in the session | 205 | transcript (`run_in_background` is set explicitly on 10 of them; the driver's spawn requests do not set it) |
| Spawns attributed to `project-lifecycle` | 201 | `spawn_count.py` |
| Resumes of those | 15 (7 light, 8 heavy), 7 distinct agents | `spawn_count.py`; heavy = context of at least 250,000 tokens at resume |
| Charged (the tool's figure) | **209** | 201 + 8 heavy resumes |
| Loop iterations (agents recorded under a driver request) | **165** (128 implementer, 37 verifier); the driver itself printed `used 165, budget 202` | `extract_driver.py`; 182 distinct request ids were issued, 17 never recorded an agent (3 `--not-started` withdrawals; the remaining 14 were not classified) |
| Non-iteration spawns | 36 (implementer 10, test-engineer 7, doc-engineer 6, implementation-planner 5, verifier 3, and 1 each of systems-architect, interface-designer, context-engineer, discipline-consultant, general-purpose) | 201 - 165 |
| Charged excluding iterations | 44 | 36 + 8 heavy resumes |
| Spawns of `onboarding-review` | 4 (researcher 1, claude-code-guide 3) | `spawn_count.py --slug onboarding-review` |

Why 209 is not "iterations subtracted": `spawn_count.py` subtracts the agents recorded in `ITERATION_LEDGER.jsonl`; the ledger was deleted at close-out, so the tool lists every loop agent as charged and has no `iterations` key. The orchestrator ran `spawn_count.py --budget 32` during the pipeline (18 of 32 reported at Step 30 per the memory file).

By role and model (205 agents; model read from the `usage`-bearing records):

| Role | Sonnet 5.5 | Opus 5.5 | Haiku 5.5 | Total |
|---|---|---|---|---|
| implementer | 104 | 26 | 8 | 138 |
| verifier | 38 | 2 | 0 | 40 |
| test-engineer | 4 | 3 | 0 | 7 |
| doc-engineer | 0 | 0 | 6 | 6 |
| implementation-planner | 5 | 0 | 0 | 5 |
| claude-code-guide | 0 | 0 | 3 | 3 |
| researcher, context-engineer | 2 | 0 | 0 | 2 |
| systems-architect, interface-designer, discipline-consultant, general-purpose | 0 | 4 | 0 | 4 |

The orchestrator ran on Opus 5.5 throughout.

### 3.2 Tokens per role (transcript `usage`, kept separate)

Computed per distinct `requestId` (one API call), taking the record with the largest `output_tokens` (a call is split over several records that repeat the usage). Cache read is the re-read of the context on every call, not unique tokens. Totals: **subagents** 7,281 requests, input 15,164, cache creation 38,379,736, cache read 1,100,159,752, output 7,032,471; **orchestrator** 2,125 requests, input 4,778, cache creation 5,868,707, cache read 1,183,822,360, output 1,386,474. The two headless run-card sessions and the other concurrent sessions are not included. The WAL `agent_stop` rows carry their own token fields (`tokens_in`, `cache_read`, ...); the cross-check against them was not done in this pass.

| Role | Model | Agents | API requests | Input | Cache creation | Cache read | Output | Active s | Max context |
|---|---|---|---|---|---|---|---|---|---|
| claude-code-guide | haiku-5-5 | 3 | 18 | 36 | 324800 | 1418242 | 15280 | 143 | 119226 |
| context-engineer | sonnet-5-5 | 1 | 24 | 52 | 191875 | 2953402 | 40959 | 333 | 191877 |
| discipline-consultant | opus-5-5 | 1 | 30 | 64 | 182362 | 3192189 | 38309 | 465 | 182364 |
| doc-engineer | haiku-5-5 | 6 | 176 | 352 | 757394 | 16706542 | 200684 | 1131 | 172329 |
| general-purpose | opus-5-5 | 1 | 2 | 4 | 68810 | 52803 | 3158 | 36 | 68812 |
| implementation-planner | sonnet-5-5 | 5 | 347 | 712 | 1941719 | 80865237 | 482465 | 4345 | 505842 |
| implementer | haiku-5-5 | 8 | 270 | 540 | 1264136 | 35915980 | 247570 | 1528 | 263324 |
| implementer | opus-5-5 | 26 | 1205 | 2478 | 4606427 | 183654179 | 903318 | 11963 | 285479 |
| implementer | sonnet-5-5 | 104 | 3952 | 8234 | 17855332 | 592818658 | 3308007 | 31275 | 358337 |
| interface-designer | opus-5-5 | 1 | 73 | 162 | 1479921 | 19189170 | 171475 | 1803 | 422455 |
| orchestrator | opus-5-5 | 1 | 2125 | 4778 | 5868707 | 1183822360 | 1386474 | 0 | 966696 |
| researcher | sonnet-5-5 | 1 | 63 | 132 | 256277 | 10912709 | 52800 | 431 | 256279 |
| systems-architect | opus-5-5 | 1 | 68 | 150 | 1253649 | 15456331 | 153411 | 1620 | 379721 |
| test-engineer | opus-5-5 | 3 | 128 | 264 | 475323 | 16883959 | 159031 | 1867 | 257839 |
| test-engineer | sonnet-5-5 | 4 | 181 | 376 | 875859 | 23561096 | 148657 | 1563 | 238287 |
| verifier | opus-5-5 | 2 | 130 | 270 | 556520 | 25583136 | 121784 | 1401 | 317458 |
| verifier | sonnet-5-5 | 38 | 614 | 1338 | 6289332 | 70996119 | 985563 | 7250 | 223533 |


Agent durations (union of segments): implementers 138 agents, median 258.5 s, range 23 to 1,122 s, total 12.44 h, median output 29,236 tokens; verifiers 40 agents, median 188 s, range 69 to 902 s, total 2.40 h, median output 25,999 tokens.

### 3.3 Context size

- At spawn (first request, input + cache creation + cache read): median 33,415 tokens, range 29,526 to 86,230 (205 agents).
- Largest context of any subagent: 505,842 tokens (the implementation-planner, after resumes). Contexts at the 15 resumes (from `spawn_count.py`): 204,171 to 491,816; the 8 heavy ones are architect 275,382 / 284,606 / 355,176, interface-designer 314,369 / 347,834 / 395,271, planner 459,115 / 491,816 (all on 11-25 between 02:35Z and 07:25Z).
- Orchestrator context, maximum per UTC day: 11-24 407,224; 11-25 965,074; 11-26 842,584; 11-27 966,551; 11-28 966,696 tokens.

### 3.4 Compactions

The transcript holds **4** `compact_boundary` records (4 compaction summaries), not the eight the study brief states; the other four are not in this file or in any subagent transcript (no `compact_boundary` there). Gap to resolve upstream.

| When (UTC) | Local | Trigger | Context before | Context after | Note |
|---|---|---|---|---|---|
| 11-24T07:44:03Z | 11-23 23:44 | auto, idle (message "compacted while idle, before the prompt cache expired") | 262,775 | not recorded | no turn follows it; the next human message is 14:52Z |
| 11-25T14:28:23Z | 11-25 06:28 | auto | 966,942 | 58,284 | cumulative dropped 1,139,069 |
| 11-27T20:23:16Z | 11-27 12:23 | auto | 967,507 | 59,777 | cumulative dropped 2,046,799 |
| 11-28T20:38:09Z | 11-28 12:38 | auto | 968,786 | 55,263 | cumulative dropped 2,960,322; during post-merge CI |

## 4. User touchpoints

Rule used: a real user message is a `user` record with `origin.kind = human` (10 typed, 1 queued and delivered as a user record), or a `queued_command` attachment whose prompt is not a task notification (1); task notifications (241), tool results (2,358), hooks, compaction summaries and skill-expansion records are excluded. `AskUserQuestion` calls (7, with 16 sub-questions) are counted once each, at the question; the answer time is the end of the wait. **Wait before**: for a message, the length of the nothing-running gap that it ended (0 when the machine was still busy); for an `AskUserQuestion`, question to answer. Paraphrases are mine, 100 characters or less; no message body is reproduced. Classes: decision of substance (changed what was built or a policy), process-induced stop (go, continue, restore, nudge, routine approval, run card), correction of an agent error, information request, other. Classification is a judgement; the borderline cases are listed under the table.

| Local time | Phase | Kind | Wait before (min) | Class | Paraphrase (<=100 chars) |
|---|---|---|---|---|---|
| 11-23 22:36 | 01 intake and review (research nested: 0 | message | 0.0 | decision of substance | Review the onboarding for new, existing and older projects; keep shell scripts? |
| 11-23 22:38 | 01 intake and review (research nested: 0 | message (queued) | 0.0 | correction of an agent error | Do it in a separate branch/worktree (after a rejected scan of other projects) |
| 11-24 06:52 | 01 intake and review (research nested: 0 | message | 482.4 | decision of substance | Add uninstall (project and machine) to the effort; plan it |
| 11-24 08:17 | 01 intake and review (research nested: 0 | message | 77.4 | decision of substance | Answers to the review decisions 1-4 (option A, names, demo dropped) |
| 11-24 08:22 | 01 intake and review (research nested: 0 | AskUserQuestion x4 | 5.7 | decision of substance | Fresh clones, entry point, monorepos, live runs (answered 5.7 min later) |
| 11-24 08:29 | 01 intake and review (research nested: 0 | message (queued) | 0.0 | decision of substance | Also adapt the praxion-claude-dev command to the new onboarding |
| 11-24 08:58 | 03 spec (architect + interface shadow) | AskUserQuestion x4 | 573.4 | decision of substance | Uninstall names, nudge audience, registry, paid reads (answered 9.6 h later) |
| 11-24 19:58 | 09 planning (implementation-planner) | message | 6.0 | process-induced stop | Rebase on main (v0.69.0), go ahead, continue the pipeline |
| 11-24 20:53 | 11 go-ahead wait and loop set-up (steps  | message | 4.7 | information request | What is next; will the implementation be fast? |
| 11-24 20:55 | 11 go-ahead wait and loop set-up (steps  | message | 1.1 | information request | Can it run in parallel? |
| 11-24 20:57 | 11 go-ahead wait and loop set-up (steps  | message | 1.9 | decision of substance | Drive it automated to the end; run the whole suite only when strictly needed |
| 11-24 21:05 | 11 go-ahead wait and loop set-up (steps  | AskUserQuestion x1 | 0.5 | process-induced stop | Run card for the FC-07 baseline reading (paid run), go (answered 0.5 min later) |
| 11-25 16:02 | 14 loop M2 (steps 34-50) | AskUserQuestion x1 | 341.7 | process-induced stop | Step 44 live apply rewrote shared hooks: restore? (answered 5.7 h later) |
| 11-26 08:34 | 16 loop M4 (steps 60-81) | AskUserQuestion x1 | 1417.2 | process-induced stop | Step 65 repeat: restore and pre-approve future restores (answered 23.6 h later) |
| 11-27 22:51 | 17 loop M5 (steps 82-94) | AskUserQuestion x2 | 17.0 | process-induced stop | Run card: FC-07 final reading and live journeys, go (answered 17 min later) |
| 11-28 01:14 | 19 rework A (rows 1-5, triage, user deci | AskUserQuestion x3 | 434.4 | decision of substance | Removal behaviour: ignored logs, sidecar edits, held places (answered 7.2 h later) |
| 11-28 10:34 | 22 close-out (spec archive) | message | 42.8 | process-induced stop | Go with all proposals, drive to the end and make a release |
| 11-28 13:41 | after release (study) | message | 0.0 | other (study request, after the release) | Process-agility study request |
| 11-28 13:54 | after release (study) | message | 0.0 | other (study request, after the release) | Answers to the study scoping questions |


Totals for the pipeline (17 touchpoints; the 2 study messages after the release are excluded):

| Class | Count | Wait before, summed (min) | of which longest |
|---|---|---|---|
| decision of substance | 8 | 1,575 | 573 (spec-phase question) |
| process-induced stop | 6 | 1,825 | 1,417 (second hook-rewrite question) |
| information request | 2 | 6 | 5 |
| correction of an agent error | 1 | 0 | |

Observations: the 17 touchpoints are 10 messages and 7 `AskUserQuestion` calls. Four of the six process-induced stops are an incident restore (2) or a billed-run card (2); the other two are the user's go-aheads (03:58Z and 18:34Z). The two restore questions carry 1,759 of the 1,825 minutes (29.3 h). The 16 sub-questions inside the 7 `AskUserQuestion` calls are not counted separately. Borderline classifications: the 03:58Z message (a rebase instruction and a go-ahead; counted process-induced), the 18:34Z message (a go-ahead that also authorises the release; process-induced because the standing policy requires asking before merge and release), the 04:55Z "can it run in parallel?" (information request; it may have steered the plan). The message that told the orchestrator to work in a separate worktree followed a tool call the user rejected (not in the transcript, see 0.3).

## 5. Incidents (environment safety and others found)

"Window" counts are for the stated interval, not attributable cost: the orchestrator tool calls and spawns in a window include unrelated work. "Detected" is the first transcript trace, not necessarily the real detection.

| # | Incident | Detected | How detected | Resolved | Cost (wall, calls, user, steps) |
|---|---|---|---|---|---|
| I1 | A live `praxion-project apply` run inside the worktree (Step 44 revision 2) rewrote the main checkout's finalize hooks and merge driver; a linked worktree shares `.git/hooks` and `.git/config` | 11-25T23:50:28Z (15:50 local) | orchestrator's post-return `ls -la .git/hooks` plus `head` of the hooks | question asked 00:02:40Z; user answered 05:44:24Z; restore script 05:44:47Z; hook state re-checked 05:54:01Z | 6.06 h wall to verified restore, of which 5.70 h waiting for the answer (the pipeline did nothing meanwhile: the answer gap is 341.7 min); 22 orchestrator calls, 1 spawn in the window; 1 user touchpoint; steps re-run: not determinable here (rework attribution belongs to E2) |
| I2 | The same fault repeated (Step 65: a probe lost its working-directory argument and ran `apply` in the worktree; the question text says 08:29 local) | 11-26T16:34:26Z (08:34 local) | same `ls -la .git/hooks` plus `shasum` check | asked 16:34:36Z; user answered 11-27T16:11:46Z ("restore, and pre-approve"); restore 16:12:10Z; verified 16:22:50Z | 23.81 h wall, of which 23.61 h waiting on the answer (spanning a night); 18 calls, 1 spawn in the window; 1 user touchpoint. After I1 the orchestrator made at least ten further `ls`/`shasum` guard checks of the main checkout's hooks (11-26T05:54Z to 11-28T17:50Z; counted from command text) and three `~/.praxion` existence checks (11-26T08:24Z, 08:30Z, 08:50Z). The pre-approval removed later questions of this kind (none appears after I2) |
| I3 | Test subprocesses wrote 23 sidecars into the real `~/.praxion/sidecars` (a subprocess inherited the real environment) | 11-26T11:32:33Z (`ls ~/.praxion`, `find -newer`) after three checks that found it absent (08:24Z to 08:50Z) | orchestrator's post-return `~/.praxion` check | sidecars moved to the session scratchpad 11:44:00Z to 11:45:43Z; the code fix was part of the pipeline (date 11-26 per the memory file) | 0.22 h from detection to the move; 21 calls, 1 spawn in the window; no user touchpoint |
| I4 | `install.sh --uninstall` in an e2e journey reached a real `brew uninstall scc` on the host PATH; later the machine-uninstall tests were found to reach `npm`, `launchctl` (a real Phoenix agent) and the real config directory | first trace 11-28T01:44:50Z (grep of brew/uv/npm calls in the installer, 17:44 local on 11-27); the memory file dates the hazard 2026-11-27 | not stated in the transcript | stand-in commits: brew `1328a945` 01:45:57Z; brew in legacy cleanup `7632841e` 02:48:46Z; npm `764882ef` 03:24:07Z; XDG config `8f4f3e9d` 04:05:44Z; launchctl `64d93ad0` 05:23:33Z | 3.65 h from first trace to last stand-in commit; the window holds 127 orchestrator calls and 14 spawns of ordinary M5 work; no user touchpoint. Whether the real `scc` was removed from the host is not determinable from the transcript |
| I5 | Release-gate failures after the merge (CI red on the fixture commit without a plugin registry; two root-shard overruns) | 11-28T19:23:31Z first `gh run list` after finalize | CI | `388e5a41` 19:51:28Z; `7d9eb7df` 20:21:29Z; `7d6b9180` 20:58:07Z; green run confirmed by 20:58:23Z | 1.59 h wall (phase 24); 103 orchestrator calls, 0 spawns; no user touchpoint. Quality classification of these escapes belongs to E2 |
| I6 | A step run outside the loop (Step 69) broke five frozen-baseline scenarios that surfaced only at Step 71's gate; Step 75 broke pin-upgrade scenarios | at the later gate (per the memory file) | a later step's gate | `test-engineer` re-pins: 11-27T17:29Z (Step 70), 18:03Z (Step 69 baselines), 21:21Z (pin-upgrade scenarios) | 3 test-engineer spawns (4:20 min, 3:21 min, 4:29 min active); the memory file's lesson is that a step outside the loop gets no gate |
| I7 | Plan amendment errors: replacing instead of extending the `**Implementation**:` marker dropped the label on Steps 41 and 76; a substring match skipped `install.sh` inside `lib/uninstall.sh`; undeclared new directories left untracked after a record | not dated in the transcript | orchestrator inspection (`git status` after each record) | by hand | not measurable from E1 data; listed because the memory file names them |

Also in the loop (not incidents of the environment, counted in 2.3): 9 `conflict-marker` and 5 `blocked-marker` stops, resolved by the orchestrator by widening a step's `**Files**:` or amending the outer-loop test.

## 6. Known gaps and uncertainty

1. **Pockets and scope per gate** are not recoverable: the driver's envelope was digested by the orchestrator's wrapper, the gate directories were deleted. Only the passing gate's `pass+fail+skip+pending` is available (trailer), and gate time includes the commit and recording.
2. **Loop iterations**: the iteration ledger is gone; 165 comes from the driver's own counter and the agents recorded in `rec` calls; 182 distinct request ids were issued, and 14 of the 17 without a recorded agent are unexplained.
3. **Compactions**: 4 in the transcript, 8 in the brief.
4. **Time accounting**: subagent time inside a segment counts as active even while an agent waits on a model or tool; background `Bash` calls inside subagents are not timed (their result returns at once); (b) cannot isolate the gate from the commit hook inside a `record` call; the 25.9-min gap at 11-25T16:24:39Z (08:24 local) has no explanation in the transcript and is in (d).
5. **Phase boundaries** are judgemental (1.3); no pre-mortem boundary is certain; research is nested, not separate.
6. **User time** is the user's time in this session only; a concurrent pipeline session (`7bd48323`) and another session (`555c0c2f`) were running, and the user's presence there is not measured. Rejected tool calls and interrupts are not in the transcript. "Wait before" for an `AskUserQuestion` is question to answer, which overlaps agent-active time when agents were still running.
7. **Tokens**: no cost computed; the two headless run-card sessions and other sessions are excluded; the WAL cross-check was not run.
8. **Per-step lines and files** cover commits with a `Step-Loop-Request` trailer only; 94 orchestrator commits (+9,852 lines) are not attributed to steps.
9. **Incident windows** are not attributable costs; rework caused by incidents (steps re-run) is E2's.
10. Distributional summaries are raw (median and range); no significance is claimed (n = 1).

## 7. Files

- Report: `.ai-work/process-agility-study/EVIDENCE_flow.md`.
- Tables: `.ai-work/process-agility-study/tables/` `e1_phases.csv`, `e1_wallclock_sensitivity.csv`, `e1_gaps.csv`, `e1_steps.csv`, `e1_commits_loop.csv`, `e1_driver_calls.csv`, `e1_agents.csv`, `e1_tokens_by_role.csv`, `e1_touchpoints.csv`.
- Scripts and intermediates: `tmp/process-agility-study/scripts/e1/` (intermediates in `out/`).

---

# Part B — E2: quality map, artifacts, dec-409 falsifiers, suite and CI cost


**Scope**: Phase 1 collector E2 (Spike study, measures only, no judgment of the process).
**Join key**: git trailer `Step N of project-lifecycle, attempt k`; request ids `sN-[pK-]aK-{implement|revise-rK|review-rK}`.
**Times**: UTC unless marked PST (commits are `-0800`). Transcript main session `8ada7759`, 205 subagent transcripts (the 410 files are 205 jsonl plus 205 meta). The pipeline's whole history sits in this one session (earlier session ids hold no pipeline events).
**Scripts**: `tmp/process-agility-study/scripts/e2/s01..s16*.py`. Caches in `tmp/process-agility-study/cache/`. Tables: `.ai-work/process-agility-study/tables/e2_*.tsv`.
**Statistics note** (`applied-statistics`): n = 1 pipeline. Only descriptive medians and p90 (linear interpolation), no inference, no effect claims. Every count states its definition.

Tables: `e2_commits.tsv` (211 commits, numstat classified), `e2_light_reviews.tsv`, `e2_light_review_fix_cost.tsv`, `e2_quality_map.tsv` (39 register rows), `e2_sq_times.tsv`, `e2_artifact_access.tsv`, `e2_gate_spans.tsv`, `e2_ci_runs.tsv`.

---
## 1. Quality map

### 1.1 Method and honesty bounds
- Register = `e2_quality_map.tsv`. Light-review rows are one row per revise round (17 rounds, 61 findings). Spec Questions are grouped. Escapes are individual rows.
- The `kind` split of the 61 light-review findings is **my judgment** from the findings' text (PB production bug, TD test defect or gap, SG spec/contract gap, DOC doc/comment, QR quality-rule: size, format, DRY, dead code): PB 22, TD 13, SG 2, DOC 6, QR 18.
- Per-finding detection latency in hours exists only for light reviews (median 0.45 h, max 1.03 h from the implementer attempt's start to the verdict; steps = 0). For SQ items latency in steps is approximate, in hours not measured.
- Orchestrator-made defects and the incidents come from the closing orchestrator's memory file and the spec's Lessons. I did **not** re-derive their counts (marked "as reported").

### 1.2 Defects caught during the pipeline, by mechanism
| Mechanism | Caught items | Detail (definition) | Layer of catching test | Test pre-existed the step? |
|---|---|---|---|---|
| Light review (verifier, `Mode: light-review`) | 17 of 38 rounds returned `revise`, 61 findings (8 FAIL, 53 WARN by regex on the final message) | PB 22, TD 13, SG 2, DOC 6, QR 18. All in the step's own diff by the reviewer's input contract. 16 revision spawns, 14 revision commits carrying the trailer, 2,518 lines added+deleted in those commits. Two reviews caught real data-loss shapes: Step 42 F1 (`--without` deletes a user's own line), Step 86 F1 (`--purge` could `rm -rf` outside the home through `XDG_CONFIG_HOME`). | none (reads the diff; tests not run) | n/a |
| Acceptance design (round 0) | 5 SQ (SQ-01..05) | wording/contract gaps and existing-guard conflicts (SQ-02, SQ-03), found before any code | outer-loop, designed | written in the stage |
| Planning (planner + orchestrator) | 6 SQ (SQ-06..11) | 2 existing frozen tests conflicting with REQ-40, 4 footprint/spec amendments | n/a | n/a |
| Driver-binding step (Steps 1-3) | 1 SQ (SQ-12) | AD contract vs design mismatch on the stampless project | outer-loop driver | no |
| Outer-loop test at the step gate or `[BLOCKED]`/`[CONFLICT]` marker | 14 in-loop SQ (SQ-13..26) + 3 re-pins (SQ-27..29) | test/oracle defects 7, existing-guard conflicts 6+3, production bug 1 (SQ-23, plan and writer disagreed on dangling hook links) | outer-loop acceptance or base guards | yes (written before the step) |
| Orchestrator's own check / user policy | 3 host-safety stand-ins (SQ-30..32: `brew`, `npm`, `launchctl`/`XDG_CONFIG_HOME`) + incidents (2 live applies rewrote the main checkout's shared hooks, 23 sidecars in the real `~/.praxion`, installer `.venv` deletion hazard) + about 15 orchestrator slips (marker dropped Steps 41 and 76; substring Files match; leftovers committed by hand 9 times; Step 69 reword broke 5 frozen baselines, caught at Step 71's gate) | as reported in memory file | n/a | n/a |
| Step-loop driver stops | 10 undeclared-file stops (9 `conflict-marker`, 1 `files-glob`) = plan gaps; 5 `blocked-marker` (Steps 22, 28, 33, 59, 62); 3 `revision-failed`; 1 `review-revised-twice`; 4 `human-verdict` (attribution of doc steps whose files were declared earlier); 13 `not-driven` (routine hand-off to a non-implementer, not defects); 1 `checkpoint-red` | counted from `stop: {"cause"}` in `loop.py` results (37 stops, `s10_stops.py`) | n/a | n/a |
| Verifier, Step 95 (a67767, 07:17-07:32Z 11-28) | 1 FAIL (REQ-02, design settled the REQ-01/02/07/09 tension silently, `[MISSING-OBJECTION]`, became SQ-33/`dec-535`), 6 WARN, 4 files past 800 lines + one 55-line function, 7 outer-loop commits after the first production commit with no SQ (SQ-27..32 among them), 1 security WARN (allowed-tools scope), 5 rework rows | spec Verification section | n/a | n/a |
| Re-verification (a38630) | 2 residual groups: code (hook slot and no-decision places still read `current`, became SQ-35 / `08602e68`), records (SQ-33 `Resolved in: pending`, SQ-34 missing for `da49faa3`, SQ-33 sources line named probes outside the allowed inputs) | spec Verification section | n/a | n/a |
| Checkpoint (root pocket, `3e83a40e`) | 1: 2 red of 22,878 (two zero-byte log templates deleted as unread), fixed by `81c9b8df` | | inner-loop contract test | yes |
| CI | 3 failing/overrunning runs, all post-merge (see 1.3) | | inner-loop | yes |
| The user | decisions that changed outcomes: ratified `dec-535` (held place) and decided `dec-536` (removal deletes ignored logs; REQ-23 read literally refused most removals); approved hook restores | spec Key Decisions | n/a | n/a |

Surfaced outside the step's declared files: every outer-loop catch (SQ-13..29) fails in `tests/acceptance` or `tests/e2e`, which no implementer step declares; light-review findings are inside the diff by construction.

Detection latency for the late catches: SQ-33 (introduced in the design commit `bd83d983`, 11-25 03:28Z) caught 11-28 07:17-07:32Z: about 2.9 days and about 70 steps. SQ-27..32: amending commit to record 208-807 min (median 358 min, n=6).

### 1.3 Escapes (post-merge; merge `0d9ebe73` 2026-11-28 10:51 PST)
| Id | What | Introduced | Caught | Mechanism that should have caught it, and why it did not | Fix cost |
|---|---|---|---|---|---|
| ESC-1 | `scripts/test__project_upgrade_all.py`: the fixture's commit ran the installed commit gate; on a runner with no plugin registry it refuses (2 failing tests, run 46180927417 shard 1: 1 failed, 5686 passed in 764 s) | Step 53 (`1061e278`, 11-26 02:11 PST) | CI 11-28 19:36Z, about 57 h and 42 steps later | the step gate and checkpoints ran on the developer machine, which has a registry; the branch never ran CI. Memory note: an empty scratch HOME reproduces both failures | `388e5a41` (+11/-1), 1 extra CI run |
| ESC-2 | root suite shards overran the 15-min `timeout-minutes` twice (runs 46183385687, four shards, shard 3 cancelled at 15.3 min; 46185997502, five shards, shard 3 cancelled at 15.3 min with all five whole-suite tests hashed into it) | installer selection grew 41 to 55 files (Steps 85-90) | CI, about 13-17 h later | no suite-duration measure existed in the step gate or spec (FC-08 bounds selection share, and the spec states the suite's own elapsed time cannot be a test inside it); CI never ran on the branch | `7d9eb7df` (+4/-1), `7d6b9180` (+11/-4), `td-712`, 3 CI runs of about 15.3 + 15.3 + 11.9 min |
| ESC-3 | `td-711`: in a scratch-HOME test, the removal's leftover line printed `rm -rf` with the real home's `~/.praxion` path (cause unverified) | steps 43-56 | orchestrator at close, filed after merge (`d6906b5e`) | a hermetic-HOME fixture rule; not a mechanical check | ledger row |
| ESC-4 | `td-712` placement by recorded duration (the structural cause of ESC-2) | | | | ledger row |

Post-merge commits in the range `a2b98133..51436416`: 5 (`388e5a41`, `d6906b5e`, `7d9eb7df`, `7d6b9180`, release bump `51436416`): +11 test lines, +151 production lines (mostly the release text).
Known-open at merge (not escapes): 15 ledger rows `td-696..710` filed pre-merge at `4c49ab5d` (3 `important`: td-697, td-702, td-707).

---
## 2. Artifacts and records

Method (`s14_artifacts.py`): every Write/Edit/Read tool call and every Bash command naming the artifact, across main plus 205 subagent transcripts. `write_tool`/`read_tool` are exact tool-call counts. `shell_write` is a regex heuristic (redirect, `sed -i`, `tee`, `write_text`, `git add/commit`) and over-counts; `shell_read` is any other mention and over-counts. Final sizes are unavailable (`.ai-work/` deleted): only the last `Write` size is shown. Full table: `e2_artifact_access.tsv`.

| Artifact | Write tool / shell | Read tool / shell | Writers (top) | Readers (top) | Last Write size |
|---|---|---|---|---|---|
| SYSTEMS_PLAN.md | 11 / 40 | 17 / 149 | architect 20, main 15, implementer 8 | implementer 84, main 26, verifier 16, planner 13 | 32,651 chars (first write; spec archive final 188,659 bytes, 537 lines) |
| IMPLEMENTATION_PLAN.md | 4 / 93 | 2 / 278 | main 67, implementer 14, planner 8 | implementer 154, main 73, verifier 33 | n/a |
| WIP.md | 41 / 210 | 7 / 255 | implementer 222 | implementer 229 | n/a |
| LEARNINGS.md | 38 / 138 | 21 / 228 | implementer 154 | implementer 226 | 8,842 |
| TEST_RESULTS.md | 23 / 208 | 19 / 212 | implementer 201 | implementer 199 | 779 |
| traceability.yml | 39 / 143 | 11 / 237 | implementer 166 | implementer 218 | n/a |
| ACCEPTANCE_TESTS.md | 13 / 31 | 8 / 70 | main 31, test-engineer 4 | implementer 21, main 20, test-engineer 14, planner 10 | 48,457 |
| SPEC_EXTRACT.md | 0 / 8 | 1 / 39 | tool-generated | implementer 20, verifier 9, test-engineer 8 | n/a |
| INTERFACE_DESIGN.md | 52 / 12 | 15 / 117 | interface-designer 51 | implementer 73, verifier 15 | 76,732 (1,012 lines) |
| PROMPT_<request>.md (driver) | 0 / 2 | 170 / 9 | driver | implementer 128, verifier 50 | n/a |
| LIGHT_REVIEW_step-N.md | 74 / 27 | 24 / 29 | verifier 98 | verifier 30, implementer 20 | 3,143 |
| FOLLOW_UPS.md | 2 / 44 | 3 / 24 | main 37 | main 9, verifier 8 | 283 |
| HANDOFF.md | 0 / 10 | 1 / 19 | main 6, planner 3 | main 8, planner 7 | n/a |
| RESEARCH_FINDINGS.md | 2 / 1 | 2 / 10 | researcher 3 | main 4, discipline-consultant 2, test-engineer 2 | 27,331 |
| CONTEXT_REVIEW.md | 1 / 1 | 1 / 1 | context-engineer, interface-designer | planner 2 | 27,753 |
| TASK_BRIEF.md | 1 / 1 | 1 / 12 | main | verifier 4, implementer 3, consultant 2 | 8,307 |
| VERIFICATION_REPORT.md | 3 / 4 | 1 / 12 | verifier 7 | implementer 5, main 3, planner 3 | 22,031 |
| CONSULT_*.md | 3 / 9 | 1 / 22 | main 4, consultant 3 | implementer 12, main 8 | 8,646 |
| ADR drafts | 8 / 13 | 1 / 21 | main 9, interface-designer 6 | main 10, implementer 4 | 3,380 |
| `.ai-state/DESIGN.md` | 4 / 52 | 1 / 76 | implementer 30, main 13 | implementer 39, verifier 19, doc-engineer 11 | n/a |
| `docs/architecture.md` | 3 / 64 | 0 / 93 | implementer 38, main 14 | implementer 52, verifier 17, doc-engineer 14 | n/a |
| PIPELINE_STATE.md | 0 / 0 | 0 / 2 | none | main 2 | n/a |

Persistent records written (git): ADRs `dec-527..536`, 10 files, 35,221 bytes total (2.8-4.4 KB each; finalized by `a2b98133`, 16 files, +156/-63); 17 ledger rows `td-696..712` (15 pre-merge, 2 post-merge); 2 calibration rows 2026-11-28; the spec archive (188,659 bytes); `.ai-state/DESIGN.md` and `docs/architecture.md` edited by implementers (30 and 38 shell-writes by the heuristic).

Reads that demonstrably changed an outcome (each cited; judgment on "changed"):
1. Binding test-engineer a2e260 read `SYSTEMS_PLAN.md` BA-02 and `RESEARCH_FINDINGS.md` (11-25 05:05-05:15Z) and found the stampless-release conflict: REQ-10 amended, SQ-12 (`829dd294`).
2. The architect's design resume read `ACCEPTANCE_TESTS.md` Boundary Assumptions (03:03:32-36Z); the planner read it 10 times and planned the driver-binding Steps 1-3 for BA-02 (judgment: plan structure follows).
3. The verifier read the SQ record and commit order and produced the unrecorded-amendment finding that led to SQ-27..32 being written.
4. `PROMPT_<request>.md` was read at the start of 178 spawns (128 implementer, 50 verifier): the spawn contract itself.
5. `HANDOFF.md`, written 04:59Z, read 8 times by main and 7 by the planner (across compactions).
Read little or never by another role (reads from the counts above): `FOLLOW_UPS.md` (37 main shell-writes against 9 reads), `CONTEXT_REVIEW.md` (read by the planner twice), `PIPELINE_STATE.md` (2), `CONSULT_COSTS.md` (4 main). No evidence was gathered on whether `LEARNINGS.md` (226 implementer reads) changed any outcome.

Records repaired or written after the fact:
- SQ-27..32 recorded 208-807 min after their amending commits, in one Write at 07:34Z 11-28 (verifier's finding). SQ-33 recorded `pending`, SQ-34 recorded 17 min after its commit (`da49faa3`), SQ-35 on time. SQ-07 never written to `ACCEPTANCE_TESTS.md` (plan only; the verifier noted it).
- SQ decision vs record (`e2_sq_times.tsv`, record = first Write/Edit/Bash naming SQ-NN with `ACCEPTANCE_TESTS`): SQ-01..05 recorded 02:55Z before the answers commit 03:02Z; SQ-06..11 recorded at planning 04:20-05:07Z; SQ-12..26 recorded within -7 to +9 min of the amending commit; SQ-27..32 late as above; SQ-33 recorded 30 min before its commit; SQ-35 on time (0 min).
- Traceability re-pointed at rework (planner spawns "Step 93: reconcile traceability fragments" and "Rework 5b: re-point stale traceability"; result 791 of 791 inner-loop and 131 of 131 outer-loop nodes).
- Scratchpad repair scripts written to satisfy validators: `consult_ledgers.py`, `consult_classification.py`, `fix_fc456_rows.py`; commit `a8d918c3` ("Match the calibration skeleton to the ledger schema") fixed the calibration skeleton before the loop.
- Plan amendments dropped the `**Implementation**:` marker on Steps 41 and 76 (memory file).

---
## 3. dec-409 falsifier evidence (this pipeline)

### 3.1 Falsifier A: REQ/AC amendments after acceptance design (`a48500d2`, 02:57:06Z 11-25)
Method: SPEC_EXTRACT body digest printed by `extract_spec.py` (`e2_events.jsonl`, grep `sha256:`), plus Edit/Write calls on `SYSTEMS_PLAN.md`.
| Time (UTC 11-25) | Digest | By | What | Raised as SQ before? |
|---|---|---|---|---|
| 02:37 (before AD) | f25c2d | architect resume (2.6 min) | user answers; "uncommitted" to "unstaged" in REQ-24 | n/a (pre-AD) |
| 02:58:35-55 (after AD commit) | 0c40ff | architect, 5 Edits | round-0 SQ answers (REQ-05, REQ-18 wording) | yes, SQ-01, SQ-05 raised by the designer |
| 03:03-03:27 (design phase and loop-back) | **0c40ff unchanged** | architect | no REQ/AC text edit | n/a |
| 04:40:52-04:41:07 | 38ff97 | orchestrator, 3 Edits | REQ-07 default answers (A1), FC-08 row, instrument command | SQ-08, SQ-09 (planner raised; recorded at planning) |
| 04:46:19 | e7e7a9 | orchestrator | spawn-count footprint declared not measured | SQ-10, recorded 13 s after the edit |
| 05:07:15 | ee27fb | orchestrator, `sed` | FC-07 command adds `--session-oauth-token-file` | SQ-11, recorded 05:07:35Z |
| 05:14:38 | 7a5b1b | orchestrator, Edit | REQ-10 stampless wording ("not recorded") | SQ-12, recorded 05:14:50Z, after the Edit by 12 s |
After 05:14:41Z the digest never changed (verifier 11-28 07:22Z and archive 18:42Z both report 7a5b1b).
**Reading**: 5 post-AD amendment events, 0 by the design phase; every one carries an SQ number, 3 of the 5 (SQ-10, 11, 12) recorded seconds after the edit rather than before. Design-originated conflicts surfaced later without REQ edits: SQ-12 (binding step) and SQ-33/35 (verifier; REQ text not reworded, narrowed by `dec-535`; `dec-536` states REQ-21..23 are not reworded). By this count, falsifier A (design phase amends REQ text for reasons not raised as SQ) is **not met** in this pipeline; the design-originated churn showed up as outer-loop amendments instead (3.4).

### 3.2 Falsifier B: spec-to-design architect resume
Method: first assistant `usage` row after each resume message in agent `aaa95e` (input + cache_read + cache_creation tokens).
- Spec phase end (16:57:53Z 11-24): 237,345 tokens in context (before any design work).
- Resume 1, spec amend (02:34:55Z, after a 9.6 h idle, cache expired): 245,410.
- Resume 2, round-0 SQ (02:58:16Z): 280,772.
- **Resume 3, `Mode: feature` design phase (03:03:15Z): 286,176**, above the 250k line by 36k (14%).
- Resume 4, loop-back (03:24:04Z, cache rebuilt): 357,774.
- Same agent id throughout; never replaced by a fresh spawn. Model window 1M (no failure or truncation seen).
**Reading**: the spec-to-design resume landed at 286k (>= 250k) in this one run and was not replaced. dec-409 needs "most runs", so n=1 cannot meet the reversal trigger; only this pipeline's reading is given. The prior Standard/Full pipelines belong to E3.

### 3.3 Falsifier C: `## Sources Read` pointing at design text
- AD (a23426) list: extract (`sha256:25ff1663ef66`), `INTERFACE_DESIGN.md § Public Contract`, base-commit tests and entry points, A4 injected rules. No entry names `SYSTEMS_PLAN` Architecture, `DESIGN.md`, `docs/architecture.md` or ADR drafts. Tool-call audit (`s11`/forbidden-name regex on a23426): only `INTERFACE_DESIGN.md` reads.
- Possible overread, unresolved: AD ran `sed -n 106,700p` and `sed -n 701,1012p` on `INTERFACE_DESIGN.md`. In the final file, `### Public Contract` ends near line 934, and lines 935-1012 hold "Wire-shape notes", "ADR candidates", "Architecture Challenges C1-C5" and "Self-review". I could not verify what the file held at 02:39Z (the second read's result is 22,304 chars, which suggests the full range existed). So the A2 read may have exceeded `### Public Contract` by up to about 78 lines of the interface-designer's design-adjacent text; the Sources Read line declares only the Public Contract.
- Later test-engineer spawns (modes other than acceptance-design): a2e260 (binding) read `SYSTEMS_PLAN.md`, `IMPLEMENTATION_PLAN.md`, `RESEARCH_FINDINGS.md`, `traceability.yml` (allowed by its mode); a1e024 (held-surface re-spec, SQ-33) read `INTERFACE_DESIGN.md` outside the Public Contract grep (verifier: SQ-33 sources line named probes outside the allowed inputs).

### 3.4 Durations and interface-mismatch rework
Definitions: wall-clock = timestamp to timestamp; agent-active = first to last event of the agent in the phase window. Idle waits are E1's.
| Phase | Wall-clock | Agent-active |
|---|---|---|
| Spec (architect spawn 16:45:11Z 11-24 to digest-clean 16:58:01Z) | 12.8 min | 13.0 min |
| Idle between spec and resume (user answers, review) | 576.7 min | 0 |
| Pre-AD spec resume | 2.6 min | 2.6 min |
| Acceptance design (02:39:12Z to ACCEPTANCE_TESTS write 02:55:45Z; AD commit 02:57:06Z) | 16.5 min (17.9 to commit) | 16.5 min (test-engineer window to 03:01Z: 22 min incl. SQ resume) |
| SQ round (AD return 02:55:45Z to answers commit `85412b78` 03:02:21Z) | 6.6 min | architect 0.7 min plus designer resume |
| Consult (priors commit `c2d37f10` 03:13:41Z; consultant 03:14 to 03:21; blind classify 03:23-03:24) | about 10 min | about 8 min |
| Design (resume 03:03:15Z to 03:11:08Z, loop-back 03:24:04Z to 03:27Z; design commit `bd83d983` 03:28:32Z) | 25.3 min from AD commit's answers commit | 7.9 + 2.7 min |
| Planning (planner spawn 04:03Z, first plan write 04:20:23Z, SQ rulings 04:38-04:41Z, amendment resume 04:42-04:45Z, component-list commit `e2d0d8ab` 04:47:03Z) | 78.5 min from design commit | planner about 42 min |
AD start to plan commit: 127.9 min (02:39:12 to 04:47:03Z).

Interface-mismatch rework after design (design commit 03:28Z): 24 outer-loop SQ entries (SQ-12..35); 5 `[BLOCKED]` stops inside the loop (Steps 22, 28, 33, 59, 62); 6 test-engineer spawns after AD (a2e260 binding Steps 1-3, Step 70 re-pin, re-pin of baselines Step 69 moved, re-point pin-upgrade scenarios, re-point legacy cleanup suite, held-surface scenarios) from 7 test-engineer agents total. Driver-binding step attempts: Steps 1-3 one spawn with one resume (2 h 52 min window incl. the SQ-13 resume). Outer-loop lines: +2,222 pre-loop, +1,975/-242 in the loop.

---
## 4. Suite and CI cost

**Test counts** (`pytest --collect-only` not usable here: the default `python3` fails on `tomllib`, so counts come from the green CI run 46189133371 shard summaries): root suite 22,918 collected = 22,567 passed + 350 skipped + 1 xfailed (7 shards); `eval` 4,813; `task-chronograph-mcp` 288 (+4 deselected); dashboard 896 (spec). Verifier's counts: 1,062 lifecycle unit tests, 275 acceptance-class nodes, 791 inner-loop + 131 outer-loop traceability nodes.

**Lines** (`s04_commits.py`; classes: outer_test = `tests/acceptance|e2e`; inner_test = other test-shaped paths; state_doc = `.ai-state`, `docs`; prod_prose = other `.md`; prod_code = rest; `claude/project-baseline/tests/` counted as product):
| Range | outer test | inner test | prod code | prod prose | state/doc |
|---|---|---|---|---|---|
| pre-loop (10 commits) | +2,222/-37 | +254/-9 | +38/-14 | +12/-10 | +415/-5 |
| loop `e2d0d8ab..0d9ebe73^1` (186 commits) | +1,975/-242 | +25,355/-8,786 | +20,871/-7,230 | +436/-2,782 | +1,043/-384 |
Loop: test lines added 27,330 vs production added 21,307 (code 20,871 + prose 436): 1.28:1 (1.31:1 against code only). Whole branch `git diff --shortstat e2d0d8ab 0d9ebe73^1`: 417 files, +43,923/-13,667.

**Gates (derived scope)**. Method (`s13_gates.py`): for each request, span = first `loop.py rec` call to last result; "gate-running" polls are the driver's own bounded waits (about 8 min apiece), so spans are accurate to about one poll. Test counts = `Result: pass=N fail=F skip=S` trailer on the step's commit.
- 165 request records; 65 needed at least one `gate-running` poll. Span over all 165: median 7.2 min, p90 21.6, max 38.7, sum 25.9 h. Over the 65 polled: median 15.8, p90 29.1, sum 18.8 h. (Includes light-review and revise records; the longest, Steps 77, 89, 74, 80 at 33-39 min, are the heaviest derived scopes.)
- Derived-scope size, 92 passing step commits with a trailer: median 29.5 tests, p90 95.9, max 168, total 3,930 test executions; 0 trailers show a failure (failing attempts never reach a trailer).
- Gate duration is not recorded per step by the driver in any artifact that survived; the spans above are a proxy, flagged.
- Whole-suite checkpoint at `3e83a40e`: 22,876 green, 2 red (spec). The driver defers full-suite steps to the checkpoint; a step editing `tests/declared-deps.toml` widens its gate to the full suite (`td-705`).

**Tests that run whole sub-suites inside a test**: `td-712` names five, 3-9 min apiece: the eval suite, the installer tests (twice), the verifier-ledger-cli kit fixtures, the lean adherence sessions. I did not map them to file paths (gap). CI evidence: `eval` job 4,813 tests in 294.8 s; `tests/test_uninstall_*.py` use `timeout=300` subprocess runs; the kit test hit its 300 s timeout in one shard, likely by waiting on the eval-suite test (td-712).

**CI runs** (`gh run view --json jobs`, `e2_ci_runs.tsv`; branch never ran CI before the merge):
| Run | Head | Result | Wall | Shards (min) | Cause |
|---|---|---|---|---|---|
| 46180927417 | `a2b98133` | failure | 15.3 | 1 failed 13.6; 2 and 3 cancelled at 15.2/15.3 (timeout inferred); 4 passed 11.6 | `test__project_upgrade_all` commit gate, no registry (ESC-1); plus two shards at the limit |
| 46183385687 | `d6906b5e` | cancelled | 15.3 | 4 shards: 14.3, 13.6, cancelled 15.3, 12.6 | shard 3 overrun (ESC-2) |
| 46185997502 | `7d9eb7df` | cancelled | 15.3 | 5 shards: 12.0, 10.4, cancelled 15.3, 11.2, 7.0 | all five heavy tests in shard 3 |
| 46189133371 | `7d6b9180` | success | 11.9 | 7 shards: 8.5, 10.7, 6.2, 11.3, 10.5, 6.8, 6.2; coverage floor 0.5 | none |
Green run totals: root shards sum 70.4 job-min (pytest 362-665 s per shard), eval 5.3, dashboard 1.0, chronograph 0.3. The three failed runs cost about 15.3 + 15.3 + 15.3 min wall and about 19 root-shard-hours of cancelled/failed job time is not computed (not all job times were summed). `td-712` (open, `cicd-engineer`): placement is the CRC-32 of the node id, blind to duration; remedy named: pytest-split durations file or longest-first assignment; installer selection grew 41 to 55 files; four shards overran, five put all five heavy tests into shard 3 (cut at 48%), seven gives one per shard "which is luck".

---
## Gaps and judgment calls
- Judgment: kind classification of the 61 light-review findings and of the SQ groups (basis: finding text, spec ruling text). Counts of orchestrator slips and incidents are as reported in the memory file and spec Lessons, not re-derived.
- Gate wall-clock is a proxy (record-call span, poll granularity about 8 min); no per-step test-pocket duration survived. Shards 2 and 3 of run 46180927417 reading "cancelled at 15.2-15.3 min" as the 15-min timeout is inferred from duration, not from their logs. The second failing test of that run was not read.
- Light-review FAIL/WARN counts are a regex over the final message (some reviews use a prose format); finding totals per round were hand-checked to 61.
- Per-SQ detection hours were not computed except record lag; the "caught at step" for SQ-13..26 is approximate. Revision commits for Steps 10 and 13 carry no matching trailer (hand recovery), so their fix cost reads 0 lines.
- The A2 overread in 3.3 is unresolved: the file's content at 02:39Z is not recoverable.
- `python3 -m pytest --collect-only` was not run (the default interpreter lacks `tomllib`); counts come from CI logs.
- The 5 heavy whole-suite tests are named from td-712, not mapped to files. Artifact final sizes are lost with `.ai-work/`.
- Phase-time splits into waiting-on-user and idle belong to E1; touchpoints, token counts and incident costs are not collected here.

---

# Part C — E3: baseline of prior Standard/Full pipelines since dec-409


**Role**: Phase 1 collector E3 (Spike study; measures, does not judge or propose). **Date**: 2026-11-28.
**Machine tables** (`.ai-work/process-agility-study/tables/`): `e3_cohort.csv`, `e3_baseline.csv` (one row per pipeline, 43 rows, 56 columns), `e3_baseline_table.md` (the table in section 2), `e3_summary.csv` (min/quartiles/median/max by group and PL rank), `e3_scale_adjusted.csv`, `e3_dec409_falsifiers.csv`, `e3_arch_post_acceptance_edits.csv`, `e3_sources_read_transcripts.csv`, `e3_lighter_configs.csv`.
**Scripts** (`tmp/process-agility-study/scripts/e3/`, run in this order): `cohort.py`, `collect_git.py`, `collect_docs.py`, `merge_ts.py`, `wal_times.py`, `wal_iter.py`, `assemble.py`, `stats.py`, `stats2.py`, `falsifiers.py`, `arch_edits.py`, `sources_read.py`, `lighter.py`; `spawn_count.py --slug <slug> --json` (read-only) cached under `spawn_json/`; `gh run list` cached in `gh_runs.json`.

## 1. Cohort and definitions

**Cohort.** Rows of `.ai-state/calibration_log.md` dated on or after 2026-09-28 whose Actual Tier cell starts with Standard or Full (`cohort.py`): **42 prior pipelines (22 Full, 20 Standard by final tier; `wal-retention` is counted Full, re-tiered from Standard at its Step 8 rework) plus project-lifecycle (PL), 43 rows**. No pipeline was in flight at the time of collection. Slugs, in calibration-log order:
`test-refresh-core, test-refresh-rework, acceptance-independence, selection-gaps-dogfood, wal-slug-attribution, quant-acceptance-criteria, gate-liveness-prod, dashboard-overview, wal-retention, merge-triggers, step-schema, step-loop-driver, step-loop-dogfood, ralph-lite, likec4-diagram-craft, commands-to-skills, adherence-eval, lean-spawn-pilot, lean-spawn-continuation, loop-gate-hardening, loop-gate-followups, gate-repairs, main-session-adherence, adr-move-readiness, apply-rule-moves, model-routing-move, eval-kit-repairs, routing-facts, project-gating, lean-writers, audience-split, install-refresh, hook-report-channel, hand-path-instructions, process-principles, memory-to-artifacts, refactoring-delivery, handoff-lessons, driver-repairs, liveness-eval-rows, per-step-gate, selection-audit-verdict`, then `project-lifecycle`.
Cross-checks: every slug has WAL spawns (`spawn_count.py`) and a merge marker; 39 have a spec or spec extract with REQ headings; 11 prior pipelines had Recommended Tier different from Actual Tier (re-tiers). Pipelines before the stage existed: `test-refresh-core` and `test-refresh-rework` merged 2026-09-28 08:51 PT, hours before the stage's code (commits `e63ed622`..`6c08b2ca`, 22:52-00:00 PT the same day); `acceptance-independence` is the pipeline that built it.

**Definitions (identical for every row, PL included).**

| Metric | Definition and source |
|---|---|
| tier | Actual Tier cell, first word (calibration log). |
| REQs | unique `### REQ-NN` headings in `.ai-state/specs/SPEC_<slug>_*.md`; fallback `SPEC_EXTRACT.md` / `SYSTEMS_PLAN.md` in `.ai-work/_harvest*/<slug>/`. Blank where neither exists (`test-refresh-*`, `handoff-lessons`). |
| plan steps | unique `### Step N` headings in the harvested `IMPLEMENTATION_PLAN.md` (23 pipelines); else the calibration row's stated count (1: `lean-spawn-continuation`, 49); else the highest step number named in Agent spawn summaries in the WAL (a lower bound). Column `plan_steps_src` says which. PL: 95 (highest step in WAL spawn summaries; matches the 95 steps in the brief). |
| steps per REQ | plan steps / REQs. |
| loop iterations | WAL `Agent` spawn rows of the slug whose summary starts `Step N attempt`, `Step N light review` or `Step N revision` (dec-429: one driver request that started an agent). Cross-check against the harvested `ITERATION_LEDGER.jsonl` where it exists: 10 of 11 pipelines agree exactly or within 1 (ralph-lite 68=68, refactoring-delivery 86=86, driver-repairs 37=37, liveness-eval-rows 31=31, per-step-gate 11=11, selection-audit-verdict 21=21, process-principles 20=20; commands-to-skills 25 vs 24; memory-to-artifacts ran its steps in lanes outside the driver: 1). Blank before the driver (2026-10-05). |
| iterations per step | loop iterations / plan steps. |
| spawns | distinct agent ids attributed to the slug by `spawn_count.py --json` (`wal_spawns`). |
| charged spawns | dec-394/412/413/429 rule: first start of an agent that is not a loop iteration, plus every resume into a context of 250k tokens or more. Source order: (a) the calibration row's hand tally where it states one (27 rows; `charged_src`), else (b) WAL reconstruction = spawns minus loop-iteration agents plus heavy resumes of the rest (driver-era pipelines), else (c) `spawn_count.py` as printed (pre-driver, where it needs no ledger). `spawn_count.py` run today over-counts the driver era because the iteration ledgers were deleted at close-out (td-433): e.g. PL prints 209. |
| budget in force | by calibration date and final tier: 2026-09-28 to 09-30 Standard 8 / Full 16 (dec-394); from 2026-10-01 Standard 16 / Full 32 (dec-412); dec-413 (attribution by prompt slug, 10-01) and dec-429 (iterations are budgeted apart from charged spawns, from 10-05) change what is counted, not the cap. |
| Spec Questions | unique `| SQ-NN |` rows in the archived spec's table; where the spec uses prose (`ralph-lite`, `commands-to-skills`, `step-loop-dogfood`) or a `Spec Question Answers` section (`process-principles`), unique `SQ-NN` ids in that section; else ids in harvested plan, tests and learnings. Blank for 4 pipelines. |
| rework rows | (a) rows in the harvested `REWORK_MANIFEST.md` (10 pipelines have one; blank means none harvested, not zero); (b) ledger rows (`TECH_DEBT_LEDGER.md` + `TECH_DEBT_RESOLVED.md`) whose text names the slug, split by the `source` column (verifier vs other); (c) `rework-*` calibration rows dated on or after 2026-09-28: **none exist** (the rework worktree rows in the log are dated 09-26/27, belong to `wal-modes-core`, which is outside the cohort). |
| start | earliest of (first spawn attributed to the slug, first WAL row whose `project` equals the slug); `start_utc`. This is the architect's spec-phase spawn, not intake: the Intake Clarity Gate and any earlier dialogue are not in the WAL. For `main-session-adherence` and `lean-spawn-continuation` the spec phase ran on 2026-10-17 and the pipeline resumed 10-28 and 10-19 (hence the long walls). PL starts at its first `project-lifecycle` spawn (2026-11-24 16:45 UTC); the preceding review ran under slug `onboarding-review` from 06:39 UTC the same day and is **not** counted here. |
| merge | commit time of the first-add of the finalized ADRs whose `branch:` frontmatter names the slug (`merge_ts.py`; `finalize_adrs.py` promotes drafts at merge-to-main). Exceptions: `test-refresh-rework` (merge commit `51db1ee6`), `adr-move-readiness` (`6c5c2b56`), `handoff-lessons` (last lessons commit `863bc681`), `ralph-lite` (last loop commit; no merge marker found), PL (finalize commit `a2b98133` 11:22 PT; the merge commit `0d9ebe73` is 10:51). `merge_src` names the source per row. |
| wall h | merge - start. `idle_gap_h` = sum of gaps over 2 h between consecutive WAL rows of the slug (rows of its agents, rows tagged with its slug, rows from the checkout named for it). `wall_ex_idle_h` = wall - idle. |
| agent-active h | union of [agent_start, agent_stop] intervals of the slug's subagents (WAL). It excludes the orchestrator's own work, test and gate run time, and waiting; it is therefore a lower bound on machine time. The split into waiting-on-user vs gate run time needs transcripts and is **not** produced for the cohort (see gaps). |
| lines | loop commits only: commits on `main` whose message carries `Step N of <slug>`; lines = added + deleted, summed per commit, bucketed by path (test = `tests/`, `fixtures/`, `test_*`, `*_test.py`, `*.test.ts*`, `conftest.py`; prod = other code and config; prod_md = Markdown outside `.ai-state/`; state = `.ai-state/`). Only 30 of 42 priors have such commits (the others pre-date the trailer or were hand-driven), so the line columns are blank for 12 priors. |
| CI before merge | `gh run list --limit 1000` (2026-08-16 to 2026-11-28) shows only `main` and `dependabot/*` head branches; `gh pr list` shows 3 PRs since 2026-09-27, all dependabot. **No pipeline in the cohort ran CI on its branch before merge (43 of 43)**; the first CI run of each was on `main`. |
| post-merge fix commits | commits on `main` in the 72 h after merge whose subject type is `fix`, `revert` or `ci` (strict) or also `test` (wide), and that touch a file the pipeline touched (loop commits plus its ADRs' `affected_files`) or name the slug. PL's three (`388e5a41` `test:`, `7d9eb7df` `ci:`, `7d6b9180` `ci:`) are all within 2 h 40 min of the finalize commit; the strict rule finds 2, the wide rule 3. Also `main_test_fail_72h_any_cause`: failed `Test` push runs on `main` in the 72 h, any cause. |
| verdict, Retrospective | final verifier verdict = first line under `## Verdict` of the harvested `VERIFICATION_REPORT.md` (34 priors have one; `first_pass_fail` is a regex heuristic on that line); Retrospective enum = first word of the calibration Retrospective cell (`liveness-eval-rows` and PL write prose with no enum word). |

## 2. Headline metrics, one row per pipeline

Abbreviations: st/REQ steps per REQ; it/st iterations per step; chg charged spawns; bud budget; wall-idle = wall minus gaps over 2 h; fix72 = wide post-merge fix rule; blank/`-` = not computable (reason in section 6). Full values and sources: `tables/e3_baseline.csv`.

| slug | date | tier | REQ | steps | st/REQ | iter | it/st | chg | bud | SQ | wall h | wall-idle h | agent h | prod ln | test ln | fix72 | retro |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| test-refresh-core | 2026-09-28 | Full | - | 15 | - | - | - | 16 | 16 | - | 10.2 | 3.6 | 8.7 | - | - | 7 | correct |
| test-refresh-rework | 2026-09-28 | Standard | - | - | - | - | - | 4 | 8 | - | 0.7 | 0.7 | 0.5 | - | - | - | correct |
| acceptance-independence | 2026-09-29 | Full | 19 | 16 | 0.84 | - | - | 16 | 16 | - | 9.7 | 9.7 | 1.1 | - | - | 3 | correct |
| selection-gaps-dogfood | 2026-09-30 | Standard | 10 | 8 | 0.8 | - | - | 7 | 8 | 2 | 36.2 | 2.9 | 1.6 | - | - | 0 | correct |
| wal-slug-attribution | 2026-10-01 | Standard | 10 | 10 | 1.0 | - | - | 12 | 16 | 2 | 2.6 | 2.6 | 2.9 | - | - | 2 | correct |
| quant-acceptance-criteria | 2026-10-01 | Standard | 6 | 17 | 2.83 | - | - | 15 | 16 | 1 | 2.5 | 2.5 | 2.0 | - | - | 1 | under-calibrat |
| gate-liveness-prod | 2026-10-02 | Standard | 11 | 27 | 2.45 | - | - | 16 | 16 | 5 | 31.9 | 9.3 | 4.1 | - | - | 8 | under-calibrat |
| dashboard-overview | 2026-10-03 | Standard | 11 | 14 | 1.27 | - | - | 16 | 16 | 7 | 2.4 | 2.4 | 2.0 | - | - | 0 | under-calibrat |
| wal-retention | 2026-10-03 | Full | 30 | 15 | 0.5 | - | - | 20 | 32 | 3 | 8.3 | 5.0 | 3.6 | - | - | 5 | under-calibrat |
| merge-triggers | 2026-10-03 | Standard | 19 | 8 | 0.42 | 1 | 0.12 | 16 | 16 | 0 | 2.9 | 2.9 | 2.2 | - | - | 1 | correct |
| step-schema | 2026-10-04 | Full | 13 | 21 | 1.62 | - | - | 17 | 32 | 3 | 12.2 | 3.9 | 2.5 | 524 | 598 | 3 | under-calibrat |
| step-loop-driver | 2026-10-05 | Full | 38 | 34 | 0.89 | - | - | 36 | 32 | 5 | 10.2 | 10.2 | 5.3 | - | - | 1 | under-calibrat |
| step-loop-dogfood | 2026-10-08 | Full | 12 | 15 | 1.25 | 8 | 0.53 | 12 | 32 | 3 | 3.7 | 3.7 | 2.2 | 435 | 458 | 2 | correct |
| ralph-lite | 2026-10-08 | Standard | 27 | 43 | 1.59 | 68 | 1.58 | 9 | 16 | 6 | 12.9 | 12.9 | 9.5 | 3769 | 8839 | 4 | under-calibrat |
| likec4-diagram-craft | 2026-10-04 | Full | 17 | 30 | 1.76 | - | - | 32 | 32 | 6 | 145.4 | 139.5 | 11.2 | 2307 | 1873 | 6 | correct |
| commands-to-skills | 2026-10-11 | Full | 24 | 21 | 0.88 | 25 | 1.19 | 15 | 32 | 11 | 11.6 | 11.6 | 5.7 | 2452 | 938 | 9 | correct |
| adherence-eval | 2026-10-12 | Full | 26 | 17 | 0.65 | 26 | 1.53 | 11 | 32 | 2 | 8.7 | 8.7 | 5.7 | 8887 | 8125 | 6 | under-calibrat |
| lean-spawn-pilot | 2026-10-16 | Full | 23 | 35 | 1.52 | 30 | 0.86 | 26 | 32 | 1 | 75.4 | 30.2 | 12.0 | 2138 | 2321 | 2 | under-calibrat |
| lean-spawn-continuation | 2026-10-19 | Full | 16 | 49 | 3.06 | 51 | 1.04 | 31 | 32 | 0 | 70.1 | 31.6 | 15.3 | 3428 | 2888 | 1 | correct |
| loop-gate-hardening | 2026-10-20 | Full | 17 | 14 | 0.82 | 15 | 1.07 | 17 | 32 | 0 | 24.4 | 14.7 | 3.7 | 412 | 797 | 1 | under-calibrat |
| loop-gate-followups | 2026-10-22 | Full | 21 | 24 | 1.14 | 30 | 1.25 | 27 | 32 | 3 | 14.6 | 14.6 | 5.5 | 749 | 1371 | 0 | correct |
| gate-repairs | 2026-10-27 | Full | 13 | 9 | 0.69 | 18 | 2.0 | 13 | 32 | 1 | 11.7 | 11.7 | 5.4 | 424 | 744 | 0 | under-calibrat |
| main-session-adherence | 2026-10-28 | Full | 14 | 34 | 2.43 | 42 | 1.24 | 22 | 32 | 5 | 287.1 | 21.1 | 9.6 | 7739 | 7017 | 7 | correct |
| adr-move-readiness | 2026-10-29 | Full | 11 | 21 | 1.91 | 25 | 1.19 | 19 | 32 | 8 | 22.6 | 11.6 | 3.4 | 1668 | 1550 | 1 | correct |
| apply-rule-moves | 2026-10-31 | Full | 22 | 19 | 0.86 | 38 | 2.0 | 12 | 32 | 5 | 12.0 | 12.0 | 4.7 | 1951 | 3200 | 3 | correct |
| model-routing-move | 2026-11-01 | Standard | 15 | 17 | 1.13 | 18 | 1.06 | 9 | 16 | 2 | 8.2 | 8.2 | 2.3 | 651 | 1059 | 5 | correct |
| eval-kit-repairs | 2026-11-01 | Standard | 21 | 22 | 1.05 | 30 | 1.36 | 8 | 16 | 1 | 12.9 | 12.9 | 5.0 | 1238 | 1858 | 3 | under-calibrat |
| routing-facts | 2026-11-02 | Standard | 15 | 10 | 0.67 | 19 | 1.9 | 10 | 16 | 7 | 9.3 | 9.3 | 3.4 | 381 | 407 | 0 | correct |
| project-gating | 2026-11-05 | Full | 14 | 18 | 1.29 | 31 | 1.72 | 19 | 32 | 14 | 56.3 | 16.8 | 10.0 | 2039 | 2582 | 2 | correct |
| lean-writers | 2026-11-07 | Full | 11 | 24 | 2.18 | 29 | 1.21 | 10 | 32 | 4 | 32.7 | 24.5 | 5.1 | 1079 | 1308 | 3 | under-calibrat |
| audience-split | 2026-11-09 | Standard | 12 | 8 | 0.67 | 13 | 1.62 | 12 | 16 | 4 | 10.9 | 10.9 | 4.2 | 712 | 899 | 5 | correct |
| install-refresh | 2026-11-10 | Standard | 25 | 10 | 0.4 | 21 | 2.1 | 7 | 16 | 6 | 16.4 | 16.4 | 4.2 | 1876 | 3277 | 7 | correct |
| hook-report-channel | 2026-11-11 | Standard | 5 | 5 | 1.0 | 6 | 1.2 | 3 | 16 | 2 | 9.8 | 9.8 | 1.8 | 189 | 3232 | 5 | correct |
| hand-path-instructions | 2026-11-11 | Standard | 17 | 10 | 0.59 | 15 | 1.5 | 12 | 16 | 4 | 8.4 | 8.4 | 3.1 | 652 | 1629 | 7 | correct |
| process-principles | 2026-11-12 | Standard | 12 | 18 | 1.5 | 20 | 1.11 | 14 | 16 | 32 | 24.1 | 11.7 | 3.2 | 386 | 341 | 3 | correct |
| memory-to-artifacts | 2026-11-13 | Full | 23 | 24 | 1.04 | 1 | 0.04 | 16 | 32 | 5 | 42.1 | 17.7 | 4.4 | 15 | 0 | 1 | correct |
| refactoring-delivery | 2026-11-15 | Full | 23 | 29 | 1.26 | 86 | 2.97 | 22 | 32 | 6 | 39.0 | 39.0 | 11.9 | 4376 | 10601 | 5 | under-calibrat |
| handoff-lessons | 2026-11-15 | Standard | - | - | - | - | - | 4 | 16 | - | 0.8 | 0.8 | 0.3 | - | - | - | correct |
| driver-repairs | 2026-11-17 | Full | 43 | 29 | 0.67 | 37 | 1.28 | 19 | 32 | 11 | 37.3 | 37.3 | 8.2 | 1819 | 3339 | 9 | correct |
| liveness-eval-rows | 2026-11-19 | Standard | 17 | 22 | 1.29 | 31 | 1.41 | 8 | 16 | 13 | 33.2 | 19.4 | 4.3 | 1196 | 1902 | 5 | prose: The mea |
| per-step-gate | 2026-11-21 | Standard | 19 | 10 | 0.53 | 11 | 1.1 | 8 | 16 | 3 | 25.1 | 12.4 | 2.6 | 825 | 1121 | 3 | correct |
| selection-audit-verdict | 2026-11-24 | Standard | 14 | 22 | 1.57 | 21 | 0.95 | 8 | 16 | 7 | 46.4 | 25.9 | 3.9 | 287 | 1119 | 0 | correct |
| project-lifecycle | 2026-11-28 | Full | 40 | 95 | 2.38 | 166 | 1.75 | 43 | 32 | 35 | 98.6 | 52.2 | 17.9 | 25654 | 28774 | 3 | prose: Full wa |


### Summary (priors only; PL set against them)

Descriptive statistics from `tables/e3_summary.csv` (`stats.py`). n is the number of priors with a value; "PL rank" is PL's position if inserted among them, ascending (rank n+1 = larger than every prior).

| Metric | n | Min | Q1 | Median | Q3 | Max | PL | PL rank |
|---|---|---|---|---|---|---|---|---|
| REQs | 39 | 5 | 12 | 17 | 22.5 | 43 | 40 | 39 of 40 (only `driver-repairs`, 43, is larger) |
| plan steps | 40 | 5 | 13 | 18 | 24 | 49 | 95 | 41 of 41 (1.9x the largest prior) |
| steps per REQ | 39 | 0.40 | 0.74 | 1.05 | 1.54 | 3.06 | 2.38 | 36 of 40 (4 priors higher: 3.06, 2.83, 2.45, 2.43) |
| loop iterations | 29 | 1 | 15 | 25 | 31 | 86 | 166 | 30 of 30 (1.9x the largest, `refactoring-delivery`) |
| iterations per step | 29 | 0.04 | 1.07 | 1.24 | 1.58 | 2.97 | 1.75 | 25 of 30 (5 priors higher) |
| spawns (WAL agents) | 42 | 3 | 17 | 27.5 | 38 | 109 | 201 | 43 of 43 |
| charged spawns | 42 | 3 | 9.25 | 14.5 | 18.5 | 36 | 43 | 43 of 43 |
| charged / budget in force | 42 | 0.19 | 0.50 | 0.59 | 0.87 | 1.12 | 1.34 | 43 of 43 |
| Spec Questions | 38 | 0 | 2 | 4 | 6 | 32 | 35 | 39 of 39 |
| wall h (start to merge) | 42 | 0.7 | 8.9 | 12.6 | 33.1 | 287.1 | 98.6 | 41 of 43 (2 priors longer: 287.1, 145.4) |
| wall minus gaps over 2 h (h) | 42 | 0.7 | 5.8 | 11.6 | 16.7 | 139.5 | 52.2 | 42 of 43 |
| agent-active h (subagent union) | 42 | 0.3 | 2.5 | 4.2 | 5.7 | 15.3 | 17.9 | 43 of 43 |
| agent-active share of wall | 42 | 0.03 | 0.15 | 0.30 | 0.48 | 1.13 (artifact, see gaps) | 0.18 | 16 of 43 |
| loop commits | 30 | 1 | 6 | 13.5 | 16 | 50 | 92 | 31 of 31 |
| prod lines (loop commits) | 30 | 15 | 457 | 1,138 | 2,113 | 8,887 | 25,654 | 31 of 31 |
| test lines (loop commits) | 30 | 0 | 909 | 1,590 | 3,122 | 10,601 | 28,774 | 31 of 31 |
| post-merge fix commits, 72 h (wide, on pipeline files) | 40 | 0 | - | 3 | - | 9 | 3 | 18 of 41 |
| failed `Test` runs on main, 72 h, any cause | 42 | 0 | 0 | 1 | 1 | 4 | 1 | 15 of 43 |
| ledger rows naming the slug, source verifier | 42 | 0 | - | 4 | - | 28 | 0 (PL's 18 rows naming it, `td-696`..`td-712` and others, were filed by the orchestrator at close) | - |

Full-tier priors only (n up to 22; `e3_summary.csv`, group `Full`): REQs median 19 (IQR 14-23); plan steps median 21 (16-29), PL 95; loop iterations median 29.5 (23-37), PL 166; charged median 18 (15-22), max 36, PL 43; Spec Questions median 4.5 (2.75-6), max 14, PL 35; wall median 18.6 h (10.6-41.3), PL 98.6; agent-active median 5.5 h (3.9-9.4), PL 17.9. PL is the largest of the 23 on plan steps, iterations, charged spawns, Spec Questions and agent-active hours, third-longest on wall (21 of 23).

Other counts. Charged over the budget in force: 2 of 43 rows, `step-loop-driver` (36 of 32, user-authorised) and PL (43 of 32 by the reconstruction; 209 as `spawn_count.py` prints it today). Calibration verdicts of the priors: 27 `correct`, 14 `under-calibrated` (a re-tier upward or a budget breach), 0 `over-calibrated`, 1 prose. Verifier first-pass FAIL on 11 of the 34 priors with a report (heuristic); final verdict starts `**FAIL**` on 8 (`selection-gaps-dogfood`, `gate-liveness-prod`, `wal-retention`, `merge-triggers`, `likec4-diagram-craft`, `loop-gate-followups`, `memory-to-artifacts`, `liveness-eval-rows`; several of these were later cleared by a rework round, so this is the report's headline, not the merged state). PL: first pass FAIL (REQ-02, a held place never stopping a project reading current; plus process findings), then a second pass, and the spec records that "the report's last reading is FAIL, narrowed; the fixes named after it were not re-read by a verifier".

### Scale-adjusted view (does size alone explain PL?)

`stats2.py`, `tables/e3_scale_adjusted.csv`: log-log least squares of each metric on REQs over the priors, evaluated at PL's 40 REQs; band = prediction at plus or minus 1.96 residual SD (parameter uncertainty ignored, so the band is too narrow).

| Metric | n | Spearman rho vs REQs | Slope | Predicted at 40 REQs | PL | PL in log-SD of residual | Approx. band |
|---|---|---|---|---|---|---|---|
| plan steps | 39 | 0.37 | 0.52 | 28 | 95 | +2.6 | 11-70 (PL outside) |
| loop iterations | 29 | 0.35 | 0.54 | 30 | 166 | +1.7 | 4.5-206 (inside) |
| charged spawns | 39 | 0.24 | 0.43 | 20 | 43 | +1.6 | 8-50 (inside) |
| spawns | 39 | 0.49 | 0.74 | 55 | 201 | +2.1 | 17-181 (PL outside) |
| wall minus idle h | 39 | 0.38 | 0.72 | 22 | 52 | +1.1 | 4.6-103 (inside) |
| agent-active h | 39 | 0.51 | 0.64 | 7.5 | 17.9 | +1.6 | 2.6-22 (inside) |

REQs explain little of the variation (rho 0.24-0.51; slopes below 1, so cost per REQ falls with REQ count in the priors, which PL does not follow).

## 3. dec-409 falsifiers

dec-409 (2026-09-28) names two falsifiers and a conditional claim: (i) the design phase amends REQ text after acceptance design for reasons not raised as Spec Questions; (ii) the spec-to-design resume lands at or above 250k tokens or has to be replaced by a fresh spawn in most runs; (iii) the barrier-by-construction claim is false if a main-pass `## Sources Read` entry points at design text. Reversal trigger: two consecutive Standard/Full pipelines hit (i) or (ii). Data: `tables/e3_dec409_falsifiers.csv`, `e3_arch_post_acceptance_edits.csv`, `e3_sources_read_transcripts.csv`.

**Which pipelines ran the stage.** 40 of 43 (39 priors plus PL): evidence is a WAL spawn summary `Acceptance design` or a harvested `ACCEPTANCE_TESTS.md`. Not run: `test-refresh-core`, `test-refresh-rework` (before the stage existed) and `handoff-lessons` (15 prose files, no behaviour, 3 spawns). `acceptance-independence` (the pipeline that built the stage) carries an `ACCEPTANCE_TESTS.md` but has no digest or resume evidence.

**(ii) Resume size and replacement.** The spec-to-design resume is the first resume of the spec-phase `systems-architect` after the acceptance designer's spawn; context size comes from the resuming agent's own subagent transcript, so it exists only where that transcript survives (transcripts start 2026-10-10).
- Sized for 19 pipelines (18 priors plus PL): median 246,113 tokens (min 158,587 `install-refresh`, max 333,888 `lean-spawn-pilot`). At or above 250k (counted as heavy and charged): 8 of 19, namely `lean-spawn-pilot` 333,888, `adr-move-readiness` 280,529, `apply-rule-moves` 286,390, `model-routing-move` 251,734, `eval-kit-repairs` 314,836, `memory-to-artifacts` 315,091, `per-step-gate` 260,388 and **PL 275,382** (4 resumes in total on PL's architect: 243,378 light before the acceptance spawn, then 275,382, 284,606 and 355,176, all heavy). Light: 11, including `gate-repairs` 246,113 and `selection-audit-verdict` 248,536 just under the line.
- Unsized (transcript gone or architect spawns not attributed): 21 pipelines.
- Replaced by a fresh design-phase architect spawn (summary `Design phase` or `Design A/B`): 9 priors, `merge-triggers`, `step-loop-driver`, `step-loop-dogfood`, `ralph-lite`, `commands-to-skills`, `lean-writers`, `driver-repairs`, `liveness-eval-rows`, `selection-audit-verdict` (of the 39 priors that ran the stage; PL: resumed, not replaced). The artifacts I could read (harvest `LEARNINGS.md`) do not say whether the resume was lost or the fresh spawn was chosen; only `merge-triggers` records a related event (the design spawn hit its 80-turn cap).
- Raw sequence in calibration-log order (H = resume at or above 250k, F = fresh design spawn, L = light resume, ? = no evidence, - = no stage): `--???????F?FFF?FLH???LLHHHHLLFLL?LLHL-FFHFH`, the last `H` being PL. Consecutive runs of two or more H/F readings: `step-loop-driver, step-loop-dogfood, ralph-lite` (F F F); `adr-move-readiness, apply-rule-moves, model-routing-move, eval-kit-repairs` (H H H H); `driver-repairs, liveness-eval-rows` (F F); the last pair `selection-audit-verdict`, PL (F, H). Whether a fresh spawn counts as a "failed" resume under dec-409's wording is not decidable from these artifacts; the readings are given, not interpreted.

**(i) Spec churn after acceptance design.** Two methods, neither complete.
- Digest method (`falsifiers.py`; needs the harvested `SYSTEMS_PLAN.md`; 20 pipelines): the `**Spec digest:**` in the final `ACCEPTANCE_TESTS.md` header equals a fresh `extract_spec.py` digest of the harvested plan for 16 pipelines (no change to Key Signals, Acceptance Criteria or Behavioral Specification after the last re-read) and differs for 4: `dashboard-overview` (the only difference is a new `Footprints Not Measured` table; no REQ/AC ids), `likec4-diagram-craft`, `memory-to-artifacts`, `selection-audit-verdict` (the acceptance-time text is not retained, so the change cannot be diffed or tied to Spec Questions). 20 pipelines have no harvested plan: no evidence.
- Transcript method (`arch_edits.py`; the architect's own Edit calls to `SYSTEMS_PLAN.md`/`TASK_BRIEF.md` after the acceptance designer's spawn; 20 pipelines have transcripts): 2 pipelines show edits that replace text carrying REQ/AC statements, `routing-facts` (4 edits, REQ-01..06, 08, 11) and `process-principles` (1 edit, REQ-05). In both the same resume wrote the matching Spec Question ids (`SQ-01`..`SQ-05` and `SQ-01`..`SQ-04`) into the new text, and the later design-phase edits touch no REQ text: amendments raised as Spec Questions. The scan matches REQ/AC headings and rows only, so prose-form amendments would be missed.
- PL: the architect's heavy resume at 02:58 UTC edited REQ-18 and REQ-19 text (2 edits carrying those ids; the acceptance Spec Questions SQ-01 and SQ-20 name REQ-18/19), consistent with Spec Question answers but not confirmable from structured fields. The spec records **9 Spec Questions (SQ-27..SQ-35, 26 percent of 35) written after the fact, at the verifier's finding**: SQ-27..29 REQ-40 (re-pinned frozen exports), SQ-30..32 REQ-29/30/32 (test-environment boundaries), SQ-33 and SQ-35 REQ-01/02/07/09 (the held-place rule, which the verifier's first-pass FAIL was about), SQ-34 REQ-07/13. Whether each was design-originated or spec-gap cannot be classified from the surviving structured data. No prior spec carries a comparable block marked as recorded late (regex over the Spec Questions tables), but the prose-form rounds of 3 priors (`step-loop-dogfood`, `ralph-lite`, `commands-to-skills`) are not machine-readable that way.

**(iii) `## Sources Read` entries pointing at design text.** `ACCEPTANCE_TESTS.md` Sources Read read for 35 of the 40 pipelines (21 from harvest, 20 from the acceptance designer's own transcript writes, 6 in both); 5 have no evidence (transcript gone, no harvest). Entries naming design-document tokens (`DESIGN.md`, `docs/architecture.md`, `SYSTEMS_PLAN`, `INTERFACE_DESIGN`, `TASK_BRIEF`, ADR drafts): present in 12 pipelines, almost all marked `@<base commit>` (reads of the base-commit repository, which dec-409 allows) or false matches (`task_brief` as a test-fixture name, `architecture` as a base file). Entries without a base marker: `INTERFACE_DESIGN.md` in `step-loop-driver`, `likec4-diagram-craft` and PL (PL's reads `§ Public Contract`, PC-0 to PC-7, which dec-409 allows as A2), and `TASK_BRIEF` in `step-loop-driver` (1 entry, not verified: dec-409 forbids it). Reading: no entry found that points at this pipeline's own design text outside the allowed Public Contract; one unverified `TASK_BRIEF` entry; 5 pipelines unreadable.

## 4. Lighter configurations since 2026-09-28

`lighter.py`, `tables/e3_lighter_configs.csv`: calibration rows dated on or after 2026-09-28 whose Actual Tier is not Standard/Full: **130 rows (Lightweight 62, Direct 62, Spike 6)** against the 43 Standard/Full rows. Files stated in the Signals cell (74 rows with a count): median 3.5, max 60; Lightweight median 5, Direct median 2.
- **Ralph-lite** (goal mode, skill shipped 2026-10-08): 4 Lightweight tasks on 2026-10-10 run as Ralph-lite goals (`td-381-require-names`, `td-386-testkit-pin`, `td-373-golden-rule-layout`, `td-383-edge-adapter-tests`), each 1 to 2 files and 1 to 2 implementer spawns, plus one Direct row (`td-378-hook-real-commit`, 2 files, 0 agents) that mentions it.
- **Hackathon mode**: no row records a task run in hackathon mode; the one match (`commands-to-skills-completion`, Direct, 4 files) mentions the word. **Automated mode**: no row names it.
- **Tier overrides**: no Standard/Full-recommended task ran lighter in the window (0 rows). The 11 recommended-vs-actual differences among the cohort are re-tiers of a Standard/Full pipeline, almost all upward (`acceptance-independence`, `step-schema`, `adherence-eval`, `lean-spawn-pilot`, `loop-gate-hardening`, `gate-repairs`, `adr-move-readiness`, `lean-writers`, `memory-to-artifacts`, `refactoring-delivery`); `dashboard-overview` went Full to Standard (`wal-retention` was re-tiered mid-run on the user's decision and its row recommended Full by signals).
- **Documented stage skips**: `temporal-only` acceptance tests on Lightweight (`adherence-eval-housekeeping`); "researcher skipped" on Standard `merge-triggers`; no acceptance-design stage on `handoff-lessons` (15 prose files, no behaviour change; whether a skipped-form `ACCEPTANCE_TESTS.md` was written is not recorded); several Lightweight-on-main rows (`td-610+td-606+td-609`, `td-613`, `td-634`, `step commits carry a conventional type`) record skipped stages in prose.
- The Standard/Full cohort itself shows no "large scope, light ceremony" configuration: every prior ran the full stage sequence; the only lighter paths used were for 1 to 5 file tasks.

## 5. Where project-lifecycle falls, and what the sample supports

**Typical or outlier?** On absolute size and effort PL is an outlier among the 43: the largest on plan steps (95 vs 49 max), loop iterations (166 vs 86), spawns (201 vs 109), charged spawns (43, the only row except `step-loop-driver` over its budget; 1.34x vs a prior maximum of 1.12x), Spec Questions (35 vs 32) and agent-active hours (17.9 vs 15.3); second of 22 Full pipelines on REQs. Scaled by REQs it is a high-end but not unique pipeline: steps per REQ 2.38 (4 priors higher, median 1.05), iterations per step 1.75 (5 priors higher, median 1.24), within or near the band the priors' size trend predicts for iterations, charged spawns, wall and agent hours, and outside it for plan steps and spawns. On outcomes it is typical: post-merge fix commits 3 (median 3), failed `Test` runs in the 72 h 1 (median 1), CI before merge none (as for all 43), verifier first-pass FAIL (11 of 34 priors), and a calibration verdict that says the tier was right with caveats (priors: 27 correct, 14 under-calibrated). Wall: 98.6 h start to merge (priors median 12.6 h; two priors longer, 287 h and 145 h, both with multi-day gaps around a parked spec phase or a multi-session loop); machine time (subagents only) was 18 percent of that wall, 34 percent of the wall left after removing gaps over 2 h, against a median share of 30 percent in the priors.

**What 42 priors can and cannot support** (`applied-statistics` skill: confounding, design vs inference):
- It is a descriptive baseline of one project's history, not a sample from a defined population. The priors are one orchestrator and one process evolving across 2026-09-28 to 2026-11-24 (budgets doubled on 10-01, the loop driver from 10-05, per-step gates 11-21): time trend, tooling and learned practice confound any comparison with the latest and largest pipeline. Scope kind (Markdown rules, scripts, a CLI product) varies and is not adjusted.
- PL was chosen for study because it was the largest and the one the user found heavy; ranking it against the others after that selection makes "outlier" a description of the choice as much as of the process. With n = 42 and weak size dependence (rho 0.24-0.51), no p-value, interval or effect claim about process behaviour is licensed; the log-log bands are a rough scale reference with unmodelled parameter error, not a test.
- Metric definitions carry error: charged spawns of the driver era are reconstructed (6 calibration hand tallies disagree by 1 to 3 with the reconstruction: `commands-to-skills`, `gate-repairs`, `apply-rule-moves`, `model-routing-move`, `eval-kit-repairs`, `hand-path-instructions`); wall start is the first spawn, not intake; idle is inferred from WAL gaps; loop-commit line counts cover about half of PL's commits (92 of 186 in `e2d0d8ab..0d9ebe73^1`; that range changes 19,545 production-code, 3,657 Markdown and 32,402 test lines net, versus the per-commit gross sums in the table).
- What the data can say: PL sits at or beyond the top of the prior range on size and effort counts and in the upper quartile on per-REQ and per-step rates; its post-merge and CI-before-merge outcomes are in line with the priors; the dec-409 falsifier readings are mixed and incomplete (section 3).

## 6. Gaps (noted rather than guessed)

- Transcripts exist only from 2026-10-10; 15 pipelines before it, and any whose session folders were not kept, have no transcript-based reading (resume sizes, Sources Read, architect edits, active-vs-waiting split).
- The split of wall-clock into waiting on the user, gate and test run time and machine time needs transcripts and was **not** produced for the cohort; only the subagent-active union and WAL-gap idle are. The subagent union excludes the orchestrator's own turns and gate time; `agent_active_share` exceeds 1 for `wal-slug-attribution` (1.13) because the start proxy lies after its first agent interval.
- Plan steps for 19 priors are a lower bound (highest step number seen in WAL summaries or trailers); REQs absent for 3; Spec Questions absent for 4 and counted from differing section forms; `process-principles` (32) and PL (35) dominate the SQ range and use different recording forms.
- Charged spawns: 27 hand tallies from the calibration row, the rest reconstructed; `memory-to-artifacts` ran lanes outside the driver, so its iteration count (1) is not comparable; `lean-spawn-pilot` uses the calibration row's "near 26" (the counter read 86 through over-attribution, td-433).
- Merge time is the ADR-finalize commit (hand overrides for 4 rows); `ralph-lite` has no merge marker, so its wall ends at the last loop commit.
- Lines changed: loop commits only, 12 priors blank; no whole-branch diff was computed for priors (no branch refs survive; commits between first and last are interleaved with other work).
- Post-merge fix and CI figures are subject-prefix and file-overlap heuristics; failed `Test` runs are any-cause on `main`.
- Rework: `REWORK_MANIFEST.md` survives for 10 priors only; rework worktree rows for the cohort do not exist in the calibration log.
- dec-409 (i): acceptance-time spec text is not retained, so a changed digest cannot be diffed; (ii): reasons for a fresh design spawn are not recorded in the harvest I read; (iii): 11 pipelines unreadable. PL's classification of SQ-27..35 as design-originated or not is left to E2 and the verifier transcript.
- The orchestrator-written PL calibration row has no Retrospective enum word; the verdict is read from its prose ("Full was right. Not right first time").

---
id: dec-draft-6f094bd1
title: "Pipeline records are written through their tools and validated when written, on every commit path"
status: proposed
category: behavioral
date: 2026-11-28
summary: "Spec Questions are bound per commit by a trailer enforced in a pipeline-worktree commit hook; follow-up states are written only through _follow_ups.py and validated; close-out writes the spawn tally before the ledger is deleted and checks the calibration enum against the verifier; post-verifier overruns are reported at the next touchpoint; plan amendments are validated; gate telemetry is archived."
tags: [records, spec-questions, follow-ups, calibration-log, spawn-budget, commit-hook, process-agility]
made_by: agent
agent_type: orchestrator
branch: main
pipeline_tier: spike
dissent: "The verifier's commit-order check already catches unrecorded amendments; a per-worktree hook is new machinery for a record-latency gain."
supersedes_in_part:
  - dec-412
---

## Context

In project-lifecycle five kinds of records were repaired or written after the fact, at the costliest moment:
SQ-27..32 recorded a median of 358 min after their amending commits (all outside the step loop); `traceability.yml`
repaired by two charged spawns; the calibration row written without its Retrospective enum (the validator passes it)
and its spawn tally reconstructed because `spawn_count.py` prints 209 once the iteration ledger is deleted; about 15
plan-amendment slips; and 154 follow-ups triaged in one end batch and rewritten into the parser's grammar by a scratch
script after the cleanup gate refused them. The Full budget was crossed at 07:54Z on 11-28 with no stop and no
question. `coordination-details.md § Spec-Question Routing` states that a commit-time check "would make this a
guarantee; none is built". `.ai-work/` is gitignored, so a commit cannot carry `ACCEPTANCE_TESTS.md`.

## Decision (proposed)

1. **Spec Questions per commit.** A commit that changes an outer-loop file after the first production commit carries a
   `Spec-Question: SQ-NN` trailer naming an answered SQ that names the file and whose `Resolved in:` is still empty; a
   post-commit step fills `Resolved in:`. A commit-msg hook in the pipeline worktree enforces it on every commit path
   (git hooks are shared across worktrees, so the hook is per-worktree via `extensions.worktreeConfig` or dispatches on
   the worktree's active slug). Planning-time SQs are `anticipated` and re-confirmed by the commit that makes the change.
2. **Follow-ups through their module.** Final states are written only by a `_follow_ups.py` verb that validates them:
   `fixed <sha>` resolves to a branch commit made after the item opened, `ledgered td-NNN` exists in the ledger, and
   `dropped` carries a real reason. The open count is surfaced at each milestone boundary. dec-511's timing is unchanged.
3. **Close-out records.** `spawn_count.py --json` figures are written into the calibration row before the iteration
   ledger is deleted (`clean_work_safety.py` blocks deletion until they are); the Retrospective enum is checked against
   the verifier's `## Calibration Verdict` and cleanup blocks on a mismatch; a post-verifier Full overrun where no
   re-tier or split branch applies is reported at the next touchpoint of any kind (or as a non-blocking notice when
   none is pending).
4. **Plan amendments.** An amendment that drops the `**Implementation**:` marker is refused; literal `**Files**:`
   entries match exactly (globs stay globs); changed or untracked paths under declared directories left out of a commit
   are listed.
5. **Gate telemetry.** Before `.ai-work/` deletion, the step loop's per-run gate duration, pockets and red node ids are
   archived into the spec archive or a metrics file.

## Prior Decision

dec-412 keeps "an overrun stops for a re-tier or a split" as the remaining brake. Clause 3 narrows it for the case
dec-412's options did not foresee: a Full overrun after the verifier, where no tier exists above Full, a split only
moves the count and the verifier cannot be skipped. There the overrun is reported at the next touchpoint instead of
recorded silently.

## Considered Options

- **Prose duties (status quo):** "record in the same sitting" is what failed.
- **Driver-wired checks only:** blind to the out-of-loop commits where every late SQ came from.
- **Chosen:** validate at write time, through the tools, on every commit path.

## Consequences

- Positive: SQ record latency falls to zero by construction; the follow-up record and the calibration instrument keep
  fidelity; the budget overrun reaches the user; future process studies can measure gates.
- Negative: false refusals while repairing a driver; the per-worktree hook is new machinery.

## Disconfirmation

- **Falsifier:** a later verifier still finds an outer-loop amendment without a bound SQ.
- **Steelmanned runner-up:** keep the verifier's commit-order check as the only detector and accept late records — no
  new hook, and the verifier already catches the class.
- **Reversal trigger:** more than two false refusals per pipeline over three pipelines (clause 1); the enum check
  refuses more than one legitimate row a month (clause 3); an amendment the driver would have processed correctly is
  refused (clause 4).

## Evidence

`docs/independent-analysis/process-agility-study.md` (§11 S4) and its evidence folder
(`EVIDENCE.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`, `ADVERSARY_numbers.md`).

## User disposition

**Adopted** by the user at the study checkpoint (2026-11-28, answer: "Adopt"). Queued as follow-up pipeline 4, `records-at-write-time` (Standard), which also designs the single commit-hook enforcement point for every commit path (S10).

## Status note

Proposed by the process-agility study (Spike, 2026-11-28). Kept beside the study, not in
`.ai-state/decisions/drafts/`: on main, any commit with a draft present runs `finalize_adrs.py --all`, which would
promote it and flip `proposed` to `accepted`. The follow-up pipeline moves it into its own worktree's `drafts/` when it
takes the decision, regenerating the fragment name for its branch.

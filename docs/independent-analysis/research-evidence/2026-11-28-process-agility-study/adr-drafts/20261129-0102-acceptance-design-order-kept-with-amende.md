---
id: dec-draft-e4d0e188
title: "Acceptance design keeps its place between the spec and design phases; its resume falsifier records a fired cost leg and gains an observable harm leg"
status: proposed
category: architectural
date: 2026-11-28
summary: "dec-409's stage order stands; falsifier (ii)'s cost leg (a charged heavy resume) is recorded as fired and accepted under the quality constraint; an observable harm leg (design-phase [MISSING-OBJECTION] FAILs archived with their context size) replaces the size proxy; a fresh design spawn at >= 250k is the remedy the reversal trigger pilots; planning sweeps marked guards per step."
tags: [acceptance-tests, dec-409, pipeline-stages, spec-questions, test-design-independence, process-agility]
made_by: agent
agent_type: orchestrator
branch: main
pipeline_tier: spike
dissent: "Moving acceptance design after the whole architect spawn would remove the heavy resume and its charged spawn outright."
supersedes_in_part:
  - dec-409
re_affirms: dec-408
---

## Context

dec-409's falsifiers on project-lifecycle (PL) and the 40 cohort pipelines that ran the stage: (i) design-originated
REQ churn not raised as an SQ — not met (PL: 0 design-phase REQ edits; 5 post-acceptance amendments, all with SQ ids;
cohort: 16 of 20 digests unchanged); (iii) Sources Read pointing at design text — not met. (ii) heavy or replaced
spec-to-design resume — the reversal trigger's letter fired (four consecutive heavy resumes, 10-29..11-01; PL 275–286k),
but the 250k line sits at the median of the sized resumes, so two consecutive heavy resumes occur by chance with
probability ≈ 0.94; no resume failed or truncated. (ii) protects a cost premise: Decision 6 counted the resume as light
and free, and at ≥ 250k it is a charged spawn. The stage's position costs 23 minutes of a 98.6 h pipeline; options (b)
and (c) save at most that, while weakening the barrier by construction and, for (c), adding a second commit lane on the
shared `.git`. The one late functional catch, SQ-33, was a silent design settlement found by the verifier ≈ 70 steps
later, in a design phase running at 286k → 357k. About 9 in-loop guard conflicts (≤ 6 plan-predictable) surfaced as
stops or late re-pins.

## Prior Decision

dec-409 (Disconfirmation (ii) and its reversal remedy only). Its Decision — the stage order, the inputs, the spawn
accounting — is unchanged.

## Decision (proposed)

1. **The order stands.** architect `Mode: spec` → test-engineer `Mode: acceptance-design` → SQ round → architect
   `Mode: feature`.
2. **Falsifier (ii)'s cost leg is recorded as fired and accepted.** A heavy resume is a charged spawn; the cost is
   accepted to keep the barrier by construction and the Boundary-Assumption lever.
3. **An observable harm leg.** Each design-phase `[MISSING-OBJECTION]` FAIL is archived in the spec's Verification
   section with the design context size at the decision (archiving the verifier's contract tags becomes a close-out
   requirement).
4. **Option (e) is the remedy.** When the spec-end context is ≥ 250k, design runs as a fresh `Mode: feature` spawn
   reading `SYSTEMS_PLAN.md` and `ACCEPTANCE_TESTS.md` (the path Decision 6 already allows).
5. **A per-step guard sweep at planning.** Pin and frozen guard tests are marked (a marker or registry). For each step,
   the planner selects the marked guards whose pinned path is in the step's Files and raises each contradicted guard as
   an `anticipated` SQ before the go-ahead. The re-pin stays a test-only commit by the test-engineer or orchestrator.

## Considered Options

- **(a) keep everything:** leaves a trigger that fired with no recorded action.
- **(b) parallel after a spec freeze:** ≤ 23 min saved; design loses the Boundary Assumptions.
- **(c) split stage, parallel authoring in its own worktree:** ≈ 10–15 min saved; weaker independence; a second commit
  lane on the shared `.git`; the first-production-commit rule must change.
- **Reverse per the trigger (acceptance design after the whole architect):** removes the resume hop and its charged
  spawn, but gives up the barrier by construction on the main pass.
- **(e) alone, without the harm leg:** fixes cost, but leaves (ii) unable to see harm.
- **Chosen:** (a) with (ii) restated, (e) as remedy and the per-step sweep.

## Consequences

- Positive: the ADR stays falsifiable on (ii); the guard-conflict questions move to one planning batch; the barrier and
  the Boundary-Assumption lever are kept.
- Negative: one charged spawn per large pipeline is accepted; guard marking is new upkeep.

## Disconfirmation

- **Falsifier:** design-phase `[MISSING-OBJECTION]` FAILs at ≥ 250k recur in two consecutive pipelines, or an audit finds
  a main-pass `## Sources Read` entry pointing at design text.
- **Steelmanned runner-up:** option (c), which keeps the contract lever and runs authoring off the critical path — worth
  piloting if acceptance design's serial time exceeds ≈ 2 h.
- **Reversal trigger:** the harm leg fires as above → pilot option (e) as the default; acceptance design's serial time
  exceeds 5% of agent-active time in two consecutive pipelines → pilot option (c). Guard-conflict reduction is read per
  planned step, pooled over at least five pipelines.

## Evidence

`docs/independent-analysis/process-agility-study.md` (§7 and §11 S5) and its evidence folder
(`EVIDENCE.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`, `ADVERSARY_numbers.md`).

## User disposition

**Adopted** by the user at the study checkpoint (2026-11-28, answer: "Adopt amendment"): the stage order is kept and dec-409's Disconfirmation (ii) and reversal remedy are amended. Queued as follow-up pipeline 5, `acceptance-design-amendment`.

## Status note

Proposed by the process-agility study (Spike, 2026-11-28). Kept beside the study, not in
`.ai-state/decisions/drafts/`: on main, any commit with a draft present runs `finalize_adrs.py --all`, which would
promote it and flip `proposed` to `accepted`. The follow-up pipeline moves it into its own worktree's `drafts/` when it
takes the decision, regenerating the fragment name for its branch.

---
id: dec-draft-316cd763
title: "The planner may merge small adjacent unreviewed steps within a milestone (deferred)"
status: proposed
category: behavioral
date: 2026-11-28
summary: "The implementation-planner may merge adjacent same-milestone steps that carry no review force, no tier H and no one-way door, combined under about 600 lines, marking them merged-from and re-evaluating review force; deferred because its measured value on project-lifecycle is -0.5 to +1.3 h."
tags: [planning, step-size, step-loop, light-review, process-agility]
made_by: agent
agent_type: orchestrator
branch: main
pipeline_tier: spike
dissent: "The merge rule is cheap to state; deferring it gives up a small but free saving."
---

## Context

Each driven step pays a gate of at least ≈ 6.3–7 min. On project-lifecycle seven adjacent pairs met a small-merge rule,
but they were picked with hindsight: of the eleven pairs a planner could have seen, five later retried or stopped, so
the saving is ≈ −0.5 to +1.3 h. Reviewed steps were already large (median 757 lines), so merging reviewed steps is a
detection trade and is excluded.

## Decision (proposed)

Deferred. If revived, the planner may merge adjacent same-milestone steps with no `review: force`, no `tier: H` and no
one-way door, combined under about 600 lines; the merged step carries `merged-from:` and the planner re-applies the
review-force rules to it, which plan validation checks.

## Considered Options

- **Never merge (status quo).** **Merge any small steps:** loses review on one-way-door unions. **Chosen:** defer.

## Consequences

- None until revived; revisit if the overlap replay (S8) shows the per-run gate floor dominating.

## Disconfirmation

- **Falsifier:** the attempt-2 rate on merged steps exceeds that on unmerged steps, pooled over enough pipelines to
  detect it (two pipelines fire by chance 37–49% of the time).
- **Steelmanned runner-up:** merge, and accept the near-zero expected value as cheap.
- **Reversal trigger:** as the falsifier.

## Evidence

`docs/independent-analysis/process-agility-study.md` (§11 S9) and its evidence folder
(`EVIDENCE.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`, `ADVERSARY_numbers.md`).

## User disposition

**Deferred** by the user at the study checkpoint (2026-11-28, answer: "Defer"). Revisit only if the S8 replay shows the per-run gate floor dominating.

## Status note

Proposed by the process-agility study (Spike, 2026-11-28). Kept beside the study, not in
`.ai-state/decisions/drafts/`: on main, any commit with a draft present runs `finalize_adrs.py --all`, which would
promote it and flip `proposed` to `accepted`. The follow-up pipeline moves it into its own worktree's `drafts/` when it
takes the decision, regenerating the fragment name for its branch.

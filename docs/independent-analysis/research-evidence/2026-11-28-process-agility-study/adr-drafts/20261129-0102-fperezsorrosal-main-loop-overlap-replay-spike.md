---
id: dec-draft-13fb22ec
title: "Measure, by replay, whether overlapping the next agent with the current gate is worth a step-loop change"
status: proposed
category: behavioral
date: 2026-11-28
summary: "A spike replays a harvested plan to measure the wall-clock saved by running the next step's agent while the current step's gate runs in a snapshot worktree, including CPU contention and review ordering; a Full change follows only if it saves at least 15% of the serial cycle, after the environment-safety digest covers the snapshot worktree."
tags: [step-loop, gate, overlap, replay, process-agility, spike]
made_by: agent
agent_type: orchestrator
branch: main
pipeline_tier: spike
dissent: "Gate precision (S6) attacks the same hours without adding concurrency to the loop."
---

## Context

The step loop keeps one request in flight, so the gate (25.7 h) and agent work (12.8 h) never overlap. On
project-lifecycle the hideable time is ≤ 6.6 h with one agent per gate and ≤ 10.8 h with agents chained under one gate
(red and stopped gates excluded); the realised value is unmeasured (CPU contention, review ordering, red-behind
rework). A snapshot worktree is a second linked worktree on the shared `.git`, the mechanism behind the pipeline's two
hook incidents.

## Decision (proposed)

Run a Spike, `loop-overlap-replay`, after the environment-safety change lands: replay a harvested plan (the
`step-loop-driver` harvest carries a replay harness) measuring wall-clock, CPU contention and review order, with only
unreviewed steps overlapping unless measured otherwise. Proceed to a Full change (one agent request plus at most one gate
run outstanding; candidate commits; a `gate-red-behind` stop; an exit check that no candidate is unsettled) only if the
replay saves at least 15% of the serial cycle. That change gets its own ADR; it does not rewrite dec-517's falsifier.

## Considered Options

- **Serial loop (status quo).**
- **Overlap review with the gate only:** saves ≤ 2 h; needs two outstanding requests per step.
- **Chosen:** measure first.

## Consequences

- No process change until the replay; the spike costs one replay run.

## Disconfirmation

- **Falsifier:** the replay saves less than 15% of the serial cycle.
- **Steelmanned runner-up:** narrow the gate first (S6), which shrinks what overlap could hide.
- **Reversal trigger (if the change ships):** any merge of a candidate whose gate never settled.

## Evidence

`docs/independent-analysis/process-agility-study.md` (§11 S8) and its evidence folder
(`EVIDENCE.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`, `ADVERSARY_numbers.md`).

## User disposition

**Adopted as a spike** by the user at the study checkpoint (2026-11-28, answer: "Adopt the replay spike"). Queued as follow-up 8, `loop-overlap-replay`, after `environment-safety`.

## Status note

Proposed by the process-agility study (Spike, 2026-11-28). Kept beside the study, not in
`.ai-state/decisions/drafts/`: on main, any commit with a draft present runs `finalize_adrs.py --all`, which would
promote it and flip `proposed` to `accepted`. The follow-up pipeline moves it into its own worktree's `drafts/` when it
takes the decision, regenerating the fragment name for its branch.

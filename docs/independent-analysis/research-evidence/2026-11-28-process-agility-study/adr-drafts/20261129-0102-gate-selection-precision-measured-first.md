---
id: dec-draft-ef5b8da8
title: "Narrow the step gate's propagated path-literal selection only after measuring the selection trigger in its own units"
status: proposed
category: behavioral
date: 2026-11-28
summary: "Measure the derived scope with measure_selection_size.py on at least two windows; only if the test-selection reference's 25% trigger fires, restrict propagated path-literal edges (never direct holders, product Markdown, fixtures or copy/clone tests), accepted only with check_gates_bite.py green and its copy-note count reported."
tags: [test-selection, step-gate, resolve-test-scope, path-literal, process-agility, suite-cost]
made_by: agent
agent_type: orchestrator
branch: main
pipeline_tier: spike
dissent: "Gate time may be dominated by a few multi-minute sub-suite tests, so narrowing file selection may save little."
---

## Context

The per-step gate is 54% of machine time in project-lifecycle. A replay of each step's derived scope at today's tree
gives a median of 346 test files (≈ a third of the corpus; 38.9% of the root corpus in the reference's own units), above
the test-selection reference's 25% trigger; path-literal edges are 59% of selections and doc-touching steps select 561
files against 284. The trigger already fired once (2026-09-29, 36%) and was remedied on 10-02. 23% of the "doc-only"
selections point at product Markdown, which ships behaviour; `check_gates_bite.py`'s selection audit cannot see tests
that copy or clone the checkout. Five 3–9 minute sub-suite tests (td-712) may dominate gate time independently of file
counts.

## Decision (proposed)

1. Measure with `measure_selection_size.py` in the reference's units on at least two windows, and time the gate per
   test on a replay.
2. Only if the trigger fires: restrict *propagated* path-literal edges (a production module naming a path → its
   importers), never direct holders; exclude `skills/`, `agents/`, `rules/`, `claude/`, `commands/`, fixtures and
   copy/clone tests from any narrowing; give clone and copy tests declared edges first.
3. Accept the narrowing only if `check_gates_bite.py` stays green and its copy-note count is reported before and after.

## Considered Options

- **Leave selection as is:** keeps detection, keeps the cost.
- **Drop path-literal edges wholesale or sample the scope:** a detection trade (rejected).
- **Chosen:** measure, then the reference's own audited remedy.

## Consequences

- Saving 0 to ≈ 7–10 h per pipeline of this size, unmeasured; it may be smaller if the sub-suite tests dominate.

## Disconfirmation

- **Falsifier:** a checkpoint or CI red that the old edges would have selected and the narrowed scope did not.
- **Steelmanned runner-up:** spend the effort on S8's overlap instead, which hides gate time without touching what runs.
- **Reversal trigger:** any such red, shown by the audit's verdict file → restore the edges.

## Evidence

`docs/independent-analysis/process-agility-study.md` (§11 S6) and its evidence folder
(`EVIDENCE.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`, `ADVERSARY_numbers.md`).

## User disposition

**Adopted as a spike** by the user at the study checkpoint (2026-11-28, answer: "Adopt as spike"). Queued as follow-up 6, `gate-precision`; a Standard change follows only if the trigger fires in its own units.

## Status note

Proposed by the process-agility study (Spike, 2026-11-28). Kept beside the study, not in
`.ai-state/decisions/drafts/`: on main, any commit with a draft present runs `finalize_adrs.py --all`, which would
promote it and flip `proposed` to `accepted`. The follow-up pipeline moves it into its own worktree's `drafts/` when it
takes the decision, regenerating the fragment name for its branch.

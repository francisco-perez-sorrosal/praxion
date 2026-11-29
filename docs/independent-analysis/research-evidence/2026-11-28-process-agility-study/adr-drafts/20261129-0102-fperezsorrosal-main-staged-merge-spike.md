---
id: dec-draft-403e84dc
title: "Run a spike to design staged merges for large scopes before offering a slicing decision at the pre-mortem gate"
status: proposed
category: behavioral
date: 2026-11-28
summary: "Large scopes (95 steps, one 98.6 h merge in project-lifecycle) lack a planned slicing decision, but staged merges as drafted would put later slices' RED acceptance scenarios on main and strip later verifiers of their acceptance inputs; a spike designs the mechanism first."
tags: [slicing, staged-merge, pre-mortem, acceptance-tests, process-agility, spike]
made_by: agent
agent_type: orchestrator
branch: main
pipeline_tier: spike
dissent: "Branch CI at milestones (S2) captures most of the early-detection gain of slicing without new machinery."
---

## Context

Project-lifecycle shipped as one merge after 95 plan steps (2.38 steps per REQ against a prior median of 1.05; +2.6
log-SD above the size trend). Its REQs fall into four groups that could ship in sequence. Nothing in the process asks
"one merge or several?"; splitting exists only as a response to a spawn-budget overrun. The drafted remedy (a planned
`Merge points:` decision at the pre-mortem gate, reusing the split procedure) fails on three counts the quality
adversary showed:

- acceptance design commits RED scenarios for all REQs; merging slice (a) puts the RED scenarios of later slices on
  main, where `test.yml` runs them (the driver's `pending` reading does not exist in CI) and CI Autofix's `main_branch`
  surface would open fix PRs against tests RED by design;
- each slice's close-out deletes `.ai-work/<slug>/`, taking `ACCEPTANCE_TESTS.md`, `SPEC_EXTRACT.md` and traceability,
  so a later slice's verifier loses its acceptance-independence inputs;
- the whole-scope ADR drafts finalise at the first slice's merge, ahead of the build.

## Decision (proposed)

Run a Spike, `staged-merge-spike`, whose deliverable is a design for: (1) deferred RED nodes on main (for example a
committed per-slice deferred-node list a root conftest marks `xfail(strict=True)`, with a check that the list is empty
at the final slice); (2) acceptance artifacts carried, digest-pinned, across slice slugs, with no deletion at a
non-final slice's close-out; (3) per-slice ADR finalisation (only a slice's own drafts ride its merge); (4) a release
stance per merge point ("no release before slice N"). Only after the spike lands is a planned slicing question offered
at the pre-mortem gate for plans above a threshold.

## Considered Options

- **Status quo:** one merge; time to first merge 108 h on PL.
- **Planned slicing as drafted:** fatal (main red; verifier inputs lost).
- **Chosen:** design the staged-merge mechanism first.

## Consequences

- Stake: on PL, time to first merge ≈ 51–57 h, or ≈ 82 h, depending on the user's presence at the first merge go,
  against 108 h; total wall unchanged or slightly higher. The milestone-to-REQ mapping is unverified.
- Each slice keeps acceptance design (once), the loop's gates, light review and a verifier; ceremony per slice does not
  fall.

## Disconfirmation

- **Falsifier:** the spike finds no deferral mechanism that keeps main green without weakening the acceptance kit.
- **Steelmanned runner-up:** keep one merge, but run branch CI at milestones (S2) — most of the early-detection gain
  without the slicing machinery.
- **Reversal trigger:** after adoption, a staged merge leaves main red for a reason the slice's verifier passed, or the
  deferred-node list is non-empty at a final slice.

## Evidence

`docs/independent-analysis/process-agility-study.md` (§11, did not survive as ranked) and its evidence folder
(`EVIDENCE.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`, `ADVERSARY_numbers.md`).

## User disposition

**Adopted as a spike** by the user at the study checkpoint (2026-11-28, answer: "Adopt the spike"). Queued as follow-up 7, `staged-merge-spike`.

## Status note

Proposed by the process-agility study (Spike, 2026-11-28). Kept beside the study, not in
`.ai-state/decisions/drafts/`: on main, any commit with a draft present runs `finalize_adrs.py --all`, which would
promote it and flip `proposed` to `accepted`. The follow-up pipeline moves it into its own worktree's `drafts/` when it
takes the decision, regenerating the fragment name for its branch.

---
id: dec-draft-864c8ff1
title: "CI runs on the pipeline branch at milestone boundaries, by workflow_dispatch only, with a green run required before merge"
status: proposed
category: behavioral
date: 2026-11-28
summary: "At each milestone end the orchestrator pushes the pipeline branch under a scoped authorisation and dispatches test.yml at that head; no PR is opened before the merge decision; the merge requires a green dispatch run at the merge head with origin/main unmoved."
tags: [ci, github-actions, branch-ci, merge-gate, process-agility, ci-autofix, cost-discipline]
made_by: agent
agent_type: orchestrator
branch: main
pipeline_tier: spike
dissent: "A single pre-merge dispatch would take most of the benefit with one push instead of six."
---

## Context

0 of 43 Standard/Full pipelines since dec-409 ran CI on their branch before merging. In project-lifecycle the only
integration with a real runner came after 98.6 h: ESC-1 (a fixture commit gated on a runner with no plugin registry,
introduced at Step 53) surfaced 57 h later and ESC-2 (shard overruns) 13–17 h later, both after the merge, turning
main red over three failed or cancelled runs. A draft PR — the obvious route — arms this repository's live CI Autofix
`pr_checks: fix-commit` surface (`.github/autofix-policy.yml`, `reusable-ci-autofix.yml`), an ungated second committer
whose green run would pass the merge guard, and starts PR-triggered LLM reviews whose fallback is the metered
`ANTHROPIC_API_KEY`: spend without a run card.

## Decision (proposed)

1. `test.yml` gains a `workflow_dispatch` trigger; this is the one workflow change.
2. At each milestone end the orchestrator pushes the pipeline branch, under a scoped standing authorisation the user
   grants for that branch only (never main, never a merge), and dispatches `test.yml` at the pushed head. The loop
   continues while CI runs; the run is read at the next stop, and red becomes a `branch-ci-red` stop.
3. **No pull request, draft or not, is opened before the merge decision.**
4. The merge requires a green `Test` dispatch run at the branch head being merged (attempt 1, or a re-run reported at
   the next touchpoint) with `origin/main` unmoved since that run; otherwise rebase and re-run.
5. In managed projects the orchestrator reads the target repository's workflow triggers first and refuses a push that
   would start a job holding a billed secret or a `contents: write` agent; a private repository's Actions minutes are
   treated as spend (a run card).

## Considered Options

- **Post-merge CI only (status quo):** runner-only escapes surface on main and on the release path.
- **Draft PR per milestone:** no workflow change, but arms CI Autofix and paid reviewers (fatal under the one-committer
  rule and the cost policy).
- **One pre-merge dispatch only:** cheapest; catches runner-only escapes before merge but not early (ESC-1 would still
  wait until the end).
- **Chosen:** milestone dispatches plus a merge guard.

## Consequences

- Positive: runner-only escapes surface before merge (ESC-1 ≈ 53 h earlier on PL); main is not turned red by a
  pipeline's own runner-only escapes; ≈ 77 job-minutes per run, free on this public repository.
- Negative: a push per milestone publishes work in progress; a merge-head run (≈ 12–15 min) joins every pipeline's
  critical path. Saving on PL ≤ ≈ 1.4 h.
- The local whole-suite checkpoint (dec-084) stays; branch CI is added, never substituted.

## Disconfirmation

- **Falsifier:** over three pipelines branch CI catches nothing the local gates missed, or a pipeline-caused red lands on
  main despite a green merge-head run.
- **Steelmanned runner-up:** a single pre-merge dispatch — one push, one run, almost all of the release-path benefit.
- **Reversal trigger:** three pipelines with no branch-CI catch and more than one spurious stop: fall back to the single
  pre-merge dispatch (still before merge).

## Evidence

`docs/independent-analysis/process-agility-study.md` (§11 S2) and its evidence folder
(`EVIDENCE.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`, `ADVERSARY_numbers.md`).

## User disposition

**Adopted** by the user at the study checkpoint (2026-11-28, answer: "Adopt"). Queued as follow-up pipeline 3, `branch-ci-dispatch`. The scoped branch-push authorisation is the user's to grant when it ships.

## Status note

Proposed by the process-agility study (Spike, 2026-11-28). Kept beside the study, not in
`.ai-state/decisions/drafts/`: on main, any commit with a draft present runs `finalize_adrs.py --all`, which would
promote it and flip `proposed` to `accepted`. The follow-up pipeline moves it into its own worktree's `drafts/` when it
takes the decision, regenerating the fragment name for its branch.

---
id: dec-draft-cd5d9333
title: "Pipeline environment safety by construction: hermetic tests, a shared-state digest at every commit path, a scoped restore"
status: proposed
category: architectural
date: 2026-11-28
summary: "Tests run in a hermetic environment by default; a digest of the git common dir, ~/.praxion and named ~/.claude files is compared at every agent return and before every commit, refusing the commit on a change; a scoped, logged, once-only byte-exact restore runs under an authorisation the user grants at intake."
tags: [environment-safety, hermetic-tests, step-loop, worktree, git-common-dir, process-agility, incident-prevention]
made_by: agent
agent_type: orchestrator
branch: main
pipeline_tier: spike
dissent: "A digest in the step-loop record path alone would have caught both of project-lifecycle's costliest incidents at a fraction of the scope."
---

## Context

In project-lifecycle, a live `praxion-project apply` inside the linked worktree rewrote the main checkout's shared
`.git/hooks` and `.git/config` twice (I1 Step 44, I2 Step 65): 29.3 h of gap waiting on two "restore?" questions,
15–22 h of it realisable as a saving on that pipeline (the next must-stay stop fell in the same absence). Test
subprocesses wrote 23 sidecars into the real `~/.praxion` (I3); installer journeys reached the host's `brew`, `npm`
and `launchctl` (I4); a fixture commit ran the commit gate on a registry-less CI runner (ESC-1, 57 h after its step)
and reproduces under an empty HOME with no `CLAUDE*`/`GIT_*` variables. No test fails when a test writes the real
home, so every one of these was found by the orchestrator's hand checks (≥ 13) or by CI after the merge. A linked
worktree shares the git common dir by git's design; dec-379 names the Bash-path gap and leaves it to procedure.

## Decision (proposed)

1. **Hermetic tests by default.** A root, autouse, session-scoped fixture points `HOME`, `XDG_*`, `GIT_CONFIG_GLOBAL`
   and `PRAXION_*` roots under a per-session temp dir and scrubs `CLAUDE*` and `GIT_*` (allow-listing what tests need,
   as `check_gates_bite.py`'s probes already do). A stand-in `bin/` on `PATH` refuses `brew`, `npm`, `launchctl`,
   `pipx` and `uv tool`. Caches stay real. A test that needs the real environment opts out by an audited marker.
2. **A shared-state digest at every commit path.** One callable digests a watched set — the git common dir's `hooks/`
   and `config`, `~/.praxion`, and the named files `~/.claude/settings.json`, the `~/.claude/CLAUDE.md` link and target
   and the plugin registry file. It runs after every agent return and before every commit (the step-loop driver is one
   caller; the orchestrator's own commits and out-of-loop steps are others), and once at the exit against the intake
   snapshot. The comparison precedes the gate and the commit; a difference refuses the commit with the stop cause
   `environment-disturbed`, keeping the pre-image.
3. **A scoped restore.** A byte-exact restore of the pre-image runs unattended only for the git common dir and
   `~/.praxion`, only under an authorisation the user grants once in the intake `AskUserQuestion` batch, and only when
   the post-image is bytes a Praxion verb composes. Every restore is logged in `LEARNINGS.md` and the calibration row.
   A second disturbance in one pipeline stops and asks, with a root-cause step. `~/.claude` files are never restored
   unattended (ask-first by policy).
4. **Live probes in throwaway clones.** Plans run live probes of hook- or config-writing verbs only in a throwaway
   clone, never in the pipeline worktree.

## Considered Options

- **Procedure only (status quo):** prompts forbid writing verbs; the orchestrator checks by hand. It failed twice in one
  pipeline and finds disturbances late.
- **Digest inside the step-loop `record` only:** catches I1/I2 (driven steps) but misses every out-of-loop commit path,
  where the pipeline's late defects came from.
- **Hermetic tests without a digest:** prevents I3/I4/ESC-1 but not an agent's or orchestrator's own live probe.
- **Chosen:** prevent (1), detect at every commit path (2), pre-authorise a narrow restore (3), keep probes out of the
  shared tree (4).

## Consequences

- Positive: detection of environment escapes moves from a manual look to a mechanical stop at the step; ESC-1's class
  goes red at its own step; the restore question disappears for the narrow, known-good case.
- Negative: tests that silently relied on the real HOME go red once; an opt-out marker can become a loophole (audited).
- Generalises to managed projects: (2) is driver- and procedure-level; (1) ships to them only by a separate baseline
  decision.

## Disconfirmation

- **Falsifier:** a disturbance of the watched set reaches a commit without an `environment-disturbed` stop, or the exit
  comparison finds a mismatch the per-commit digests missed.
- **Steelmanned runner-up:** a digest in `record` only — far simpler, and it would have caught both of PL's costliest
  incidents (Steps 44 and 65 were driven steps).
- **Reversal trigger:** a fixture-on/off replay over recorded change sets shows gate time up by more than 10% (a field
  trigger at that size is undetectable at the cohort's run counts); or more than one false `environment-disturbed` stop
  per pipeline over two pipelines; or more than five legitimate opt-outs.

## Evidence

`docs/independent-analysis/process-agility-study.md` (§11 S1) and its evidence folder
(`EVIDENCE.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`, `ADVERSARY_numbers.md`).

## User disposition

**Adopted** by the user at the study checkpoint (2026-11-28, answer: "Adopt"). Queued as follow-up pipeline 1, `environment-safety` (Standard). The intake restore authorisation stays the user's to grant in each pipeline.

## Status note

Proposed by the process-agility study (Spike, 2026-11-28). Kept beside the study, not in
`.ai-state/decisions/drafts/`: on main, any commit with a draft present runs `finalize_adrs.py --all`, which would
promote it and flip `proposed` to `accepted`. The follow-up pipeline moves it into its own worktree's `drafts/` when it
takes the decision, regenerating the fragment name for its branch.

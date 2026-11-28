---
id: dec-530
draft_id: dec-draft-d2a7ef1a
title: "A gated session-start check compares contract versions and local machinery, shows one user line and one model line, and writes nothing"
status: accepted
category: architectural
date: 2026-11-24
made_by: agent
agent_type: systems-architect
branch: worktree-onboarding-review
pipeline_tier: full
summary: "hooks/gate_project_check.sh keeps unmanaged sessions interpreter-free; hooks/project_check.py reads the stamp's contract version, one version constant and the local hook and config files, with no surface scan and no network."
tags: [hooks, session-start, nudge, contract-version, hot-path]
affected_files:
  - hooks/gate_project_check.sh
  - hooks/project_check.py
  - hooks/hooks.json
  - scripts/_contract_version.py
affected_reqs: [REQ-18, REQ-19]
---

## Context

The user wants a fresh clone missing local machinery, or a project the installed plugin would change, to say so at session start, to the user and to the model, every session until fixed; a session that needs nothing must pay nothing (footprint rows FC-04 to FC-06 bound the latency).

## Decision

A new SessionStart entry: a shell gate exits silently unless the git top-level holds the onboarding stamp (directly or through the sidecar mount), or a record directory without one (a v0 project, which is behind), and the opt-out is unset, so no interpreter starts in an unmanaged directory; a parity test holds the gate equal to the project-scope locator; then a stdlib check reads the stamp's contract version against a leaf constant and reads the hook files and git config as files, and prints a user line and a model line, or nothing. A stamp with no contract version, or no stamp, is behind. The model line offers only the slash command when the project command is not on PATH. Matchers startup, resume, clear and fork give both lines; compact gives the model line only, best effort, since re-injection after compaction is undocumented. Behind means the recorded contract is older than the current one, never a plugin version comparison. The wording, length bounds and per-source emission of the two lines are decided in `dec-534`; this record decides the check.

## Considered Options

### Fold into the existing hook-chain heal
One entry fewer; makes every session start an interpreter and couples the opt-out to an unrelated repair.

### A dedicated gated hook (chosen)
Bounded cost per path; narrow opt-out; one more entry in the hook registry.

## Consequences

Positive: zero output and zero model tokens in unmanaged and current sessions; drift becomes visible fleet-wide. Negative: the session-start judgment is coarser than status (version and local machinery only), by design.

## Disconfirmation

- **Falsifier:** a measured FC-05 reading above its limit on the measuring machine with the gate in place.
- **Steelmanned runner-up:** folding into the heal hook reuses a process already started at session start, so the marginal cost could be lower than a second interpreter.
- **Reversal trigger:** if Claude Code runs SessionStart hooks serially and the measured total grows past the FC limits, merge the check into an existing interpreter start.

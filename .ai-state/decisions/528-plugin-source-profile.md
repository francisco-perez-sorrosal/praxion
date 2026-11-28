---
id: dec-528
draft_id: dec-draft-f5cd3566
title: "Praxion's own checkout is managed by the same contract under a plugin-source profile"
status: accepted
category: architectural
date: 2026-11-24
made_by: agent
agent_type: systems-architect
branch: worktree-onboarding-review
pipeline_tier: full
summary: "Detected by .claude-plugin/plugin.json naming praxion; the pre-commit framework owns the commit gate, hooks and merge driver run the checkout's own scripts, no canonical CLAUDE.md blocks; install.sh's own-repo setup calls praxion-project apply --local-only; praxion-project and praxion-claude-dev resolve the checkout they run in first; CI checks committed surfaces."
tags: [dogfooding, plugin-source, install, dev-launcher, ci]
affected_files:
  - install_claude.sh
  - scripts/praxion-claude-dev
  - scripts/praxion-project
  - scripts/_project_contract.py
  - .github/workflows/test.yml
  - CLAUDE.md
affected_reqs: [REQ-34, REQ-35, REQ-36, REQ-37, REQ-38, REQ-39]
---

## Context

Praxion's checkout refuses self-onboarding, so the stamp, status and upgrade path have no dogfood instance; `install_claude.sh` carries a bash copy of the hook installer and merge-driver setup with its own legacy rule; the dev launcher always loads the main checkout, so a session in a worktree runs main's code.

## Decision

The contract has a `plugin-source` profile selected when the git top-level's plugin manifest names `praxion`. It overrides only what differs: the commit gate is the pre-commit framework, finalize hooks and the merge driver resolve to the checkout's own scripts, canonical instruction-file blocks are not applied, and the stamp is committed with `profile: plugin-source`. `install.sh` runs `praxion-project apply --local-only` from the checkout. `praxion-project` re-execs the checkout's own copy when run inside a different Praxion checkout; `praxion-claude-dev` loads the checkout it starts in, then an explicit override, then its own location. A CI job runs status limited to committed surfaces.

## Considered Options

### Keep the self-onboard guard and the bash copy
No change to Praxion's own tree; the contract keeps a second, untested writer and no dogfood instance.

### Plugin-source profile (chosen)
Every Praxion session exercises the shipped contract; Praxion's own ignore and attribute files become contract instances.

## Consequences

Positive: one way to set up Praxion's checkout; contract regressions fail Praxion's CI. Negative: a profile override list must stay short and explicit, or Praxion stops resembling a managed project.

## Disconfirmation

- **Falsifier:** a contract defect that a managed-project fixture shows and Praxion's own status does not, traced to a profile override, would show the profile hides what it should exercise.
- **Steelmanned runner-up:** Praxion is a plugin source, not a consumer; forcing it through the consumer contract adds overrides that are themselves untested surface.
- **Reversal trigger:** if the override list grows past five surfaces, split the profile into its own small contract rather than overriding the managed one.

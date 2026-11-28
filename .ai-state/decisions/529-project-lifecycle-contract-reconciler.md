---
id: dec-529
draft_id: dec-draft-a4e6eed6
title: "One contract table and one stdlib reconciler (praxion-project) replace the onboarding phase engine and its four writers"
status: accepted
category: architectural
date: 2026-11-24
made_by: agent
agent_type: systems-architect
branch: worktree-onboarding-review
pipeline_tier: full
summary: "The managed-project contract becomes data plus templates; praxion-project computes a deterministic plan from one snapshot and applies it; skills keep judgment only; scripts/onboard-project, onboard_placement.sh, upgrade_project_pins.sh, refresh_claude_blocks.py and /refresh-claude-blocks are removed."
tags: [onboarding, upgrade, offboarding, contract, reconciler, stamp, registry]
affected_files:
  - scripts/praxion-project
  - scripts/_project_contract.py
  - scripts/_project_plan.py
  - scripts/_project_stamp.py
  - scripts/_project_registry.py
  - claude/project-contract/templates/
  - skills/onboard-project/SKILL.md
  - skills/upgrade-project/SKILL.md
  - skills/offboard-project/SKILL.md
  - scripts/onboard-project
  - scripts/upgrade_project_pins.sh
  - scripts/refresh_claude_blocks.py
affected_reqs: [REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-15, REQ-16, REQ-17, REQ-22, REQ-23, REQ-24, REQ-27, REQ-28, REQ-37, REQ-40]
---

## Context

The onboarding review found the contract's literals copied across skill prose, bash and two Python writers; the stamp has three writers and a model executes its deterministic steps; upgrade covers eight surfaces while re-running onboarding launches a model session; status reports a project fully onboarded while its commit hook is absent. The user asked for one path for new, existing and older-Praxion projects, a removal path, and Praxion's own repository on the same contract.

## Decision

The contract is a table of surface records (path or slot, capability, scope, class, policy, version introduced) plus template files. `praxion-project` (stdlib, Python 3.9) gathers one immutable snapshot, classifies each surface (`ok`, `absent`, `stale`, `modified` with a pending or kept decision, `foreign`), builds a deterministic plan whose digest binds `--expect`, and applies it without staging or committing. The stamp (schema 2) records the answers, the contract version, the first onboarding and a per-surface hash; schema-1 stamps migrate by matching bytes against a release-derived history. A contract version advances only when rendered template bytes change, enforced by a digest test. `/onboard-project`, `/upgrade-project` and the new `/offboard-project` ask the questions and call the command. The retired writers and the block-refresh skill are removed.

## Considered Options

### Patch the phase engine
Smallest diff; keeps the root cause (copies and a model executing deterministic steps) and cannot make upgrade equal fresh testable.

### Contract as data with one reconciler (chosen)
One source of truth, offline fleet upgrade, deterministic plans; a larger first milestone and an inference-based v1 migration.

### Copier as the engine
Proven answers-file update; needs Jinja2 and PyYAML, which breaks the stock-interpreter constraint, and its three-way merge exceeds the conffile rule the project needs.

## Consequences

Positive: one writer per surface; upgrade equals fresh is a test; status cannot claim currency it did not check; a removal path exists. Negative: the onboarding skill's references shrink and their prose moves to templates; a v1 surface with unknown bytes is reported as edited until the user decides.

## Disconfirmation

- **Falsifier:** a past-release fixture whose upgrade differs from a fresh onboarding outside the edited surfaces and the stamp's first-onboarding record, with no defect in the classifier, would show the table cannot express the contract.
- **Steelmanned runner-up:** patching the engine keeps every phase's local knowledge where its author wrote it, ships sooner, and avoids a migration that infers provenance; most gaps were missing predicates, not a wrong architecture.
- **Reversal trigger:** if three or more contract surfaces need imperative logic the policy sum type cannot hold, revisit and let such surfaces own small reconcile functions behind the same snapshot and plan.

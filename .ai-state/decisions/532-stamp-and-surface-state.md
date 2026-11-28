---
id: dec-532
draft_id: dec-draft-83f92814
title: "The stamp holds one baseline per committed surface, decisions are derived, and each surface policy has its own state space"
status: accepted
category: architectural
date: 2026-11-24
summary: "Stamp schema 2 keeps one baseline hash per committed-scope surface (install and take set it, keep advances it), derives kept or pending, freezes schema and contract as top-level keys, round-trips unknown keys and refuses a higher schema; Seed, ManagedHeader and set-inclusion policies give record files, ledger headers, gitignore lines and settings entries their own state spaces."
tags: [stamp, data-structures, onboarding, upgrade, evolution]
made_by: agent
agent_type: systems-architect
branch: worktree-onboarding-review
pipeline_tier: full
affected_files:
  - scripts/_project_stamp.py
  - scripts/_project_plan.py
  - scripts/_project_contract.py
  - claude/project-contract/history.json
  - hooks/project_check.py
affected_reqs: [REQ-01, REQ-02, REQ-08, REQ-09, REQ-10, REQ-12, REQ-15, REQ-18]
---

## Context

The stamp at `.ai-state/.praxion-onboard.json` is part of the published onboarding contract: every managed project commits it and every later release reads it, so its shape is a one-way door. A data-structure consult on the first design found seven defects: a stored `kept` field made an unchanged-upstream user edit read as pending; whole-file classification made every used ledger and every user line in the gitignore block an edit, recreating the header-gated defect; one history hash per version could not recognise a parameterised render as stale; readers ignoring unknown keys let an equal-contract writer drop a newer plugin's data; a stamp without a contract version was silently not behind; and local-scope entries in the stamp would be a committed claim about per-clone hooks. This refines `dec-529` without superseding it.

## Decision

Stamp schema 2 holds `schema` and `contract` as frozen top-level keys, the answers, the first onboarding, and per committed-scope surface one baseline hash: the Praxion bytes the user's copy was last reconciled against (install and take set it to the written bytes; keep advances it to the current render). The decision is derived: live equals current is ok; live equals baseline but not current is stale; live differs from baseline equal to current is modified-kept; otherwise modified-pending. Writers round-trip unknown keys; a higher `schema` is ahead and refused with the stamp untouched; a stamp without `contract`, or none, is behind. Policies carry their own state spaces: `Seed` (presence only) for record files the pipeline appends to, `ManagedHeader` for repairable regions, set inclusion for `EnsureLines` and `JsonEntries` with foreign elements ignored. The release history (template bytes per version) is consulted only to migrate v1 and v0 projects. The smart constructor rejects a `surfaces` key outside committed scope.

## Considered Options

### Per-surface hash with a stored keep field, whole-file classification
Simple to state; produces permanent pending decisions on used projects and strands parameterised and set-valued surfaces.

### Baseline per committed surface, derived decision, per-policy state spaces (chosen)
Follows the dpkg conffile rule; exact for any parameterisation; more policy variants to implement.

## Consequences

Positive: an actively used project can be current; upgrades reach used ledgers, customised gitignore blocks and parameterised templates; mixed-version teams keep each other's stamp data. Negative: six policy variants with distinct classifiers, each needing its own tests; migration still depends on reconstructing past template bytes from release tags.

## Disconfirmation

- **Falsifier:** a surface whose baseline matches the live bytes, unchanged by the user, that the plan does not bring current after a template change, or a project with an appended ledger row that status does not report current.
- **Steelmanned runner-up:** a stored `kept` flag is explicit and readable in the stamp, and whole-file hashing is one classifier instead of six; the edge cases could be special-cased.
- **Reversal trigger:** if a seventh policy variant is needed for a surface that the six cannot express, reconsider a per-surface reconcile function behind the same baseline instead of growing the sum type.

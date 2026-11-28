---
id: dec-536
draft_id: dec-draft-8f7c6d65
title: "Project removal deletes the record's own ignored logs, and refuses while a seeded mount file holds an unsaved edit"
status: accepted
category: behavioral
date: 2026-11-28
made_by: user
agent_type: orchestrator
branch: worktree-onboarding-review
pipeline_tier: full
summary: "Removal deletes, and names, exactly the files the contract's own ignore rows name under .ai-state/ (observation logs and locks) instead of refusing on them; under sidecar placement it refuses, naming each file and the commit command, while a file Praxion seeded in the mount has uncommitted edits, so nothing is lost and the sidecar repository stays untouched."
tags: [project-lifecycle, remove, record, sidecar, data-safety]
affected_files:
  - scripts/_project_remove.py
  - scripts/_project_remove_record.py
  - scripts/_project_remove_plan.py
  - scripts/_project_sidecar.py
affected_reqs: [REQ-21, REQ-22, REQ-23]
---

## Context

`praxion-project remove` deletes a project's `.ai-state/` record only when it is fully committed, so git history keeps it (REQ-23, the user's earlier choice that git history is the archive). Built literally, that refused whenever any file in `.ai-state/` was untracked, including the observation logs and locks the contract itself tells git to ignore. Since every project accumulates those logs, most removals could only pass with the destructive `--purge`. Separately, under sidecar placement, removal committed the state mount only when it held a change that was not Praxion's own, to keep the sidecar repository untouched (REQ-21); a file Praxion seeded in the mount could then go with it while holding an edit nobody had committed.

## Decision

The user chose both on 2026-11-28. Removal deletes, with the record, exactly the files the contract's own ignore rows name under `.ai-state/`, derived from those rows and never from a pattern of its own; each is listed in the plan and in the result. Every other untracked file still refuses, as before. Under sidecar placement, removal refuses with nothing changed while a file Praxion seeded in the mount has uncommitted edits, naming each one and the sidecar's own commit command; the sidecar repository stays untouched until the person acts.

## Considered Options

### Ignored logs

- **Keep the refusal (as built).** Rejected: it teaches people to reach for `--purge`, which also deletes what they meant to keep.
- **Delete the contract-ignored files, named (chosen).** Those logs are derived and Praxion's own; the exact set derived from the contract keeps every file of the person's protected.
- **A `--keep-local-logs` flag that moves them aside.** Rejected as one more flag for a case the exact-set rule settles.

### Unsaved edits in the mount

- **Always commit the mount first.** Rejected: removal would write a commit into a repository the requirement says it leaves untouched.
- **Refuse and name the files (chosen).** Loses nothing and touches nothing, at the cost of one command in a rare case.
- **Keep as built.** Rejected: an edit could be lost.

## Consequences

Positive: an ordinary removal passes without `--purge`, and says which log files it deleted; no edit in a sidecar mount is lost. Negative: a sidecar project with an unsaved seeded file needs one commit before it can be removed.

## Disconfirmation

The log choice is wrong if a project relies on its local observation logs after removal (evidence: people restoring them, or asking for them back); the mount choice is wrong if people hit the refusal often enough that committing first would serve them better.

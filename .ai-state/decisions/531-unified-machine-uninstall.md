---
id: dec-531
draft_id: dec-draft-e8ab8141
title: "One ordered machine uninstall behind both entries: local-only removal per registered project, ownership filter, plugin last"
status: accepted
category: architectural
date: 2026-11-24
made_by: agent
agent_type: systems-architect
branch: worktree-onboarding-review
pipeline_tier: full
summary: "install.sh --uninstall and /praxion-complete-uninstall run one sequence: list and locally offboard registered projects, remove only what install put in the home, ask for shared tools, purge declared user data only with --purge, remove the plugin last."
tags: [uninstall, install, registry, home-directory]
affected_files:
  - install.sh
  - install_claude.sh
  - lib/uninstall.sh
  - install_cursor.sh
  - skills/praxion-complete-uninstall/SKILL.md
affected_reqs: [REQ-29, REQ-30, REQ-31, REQ-32]
---

## Context

Today's uninstall removes every rule link whatever its target and removes scc and the Obsidian plugin unasked; it leaves settings entries, the rendered instruction file on the marketplace path, the dashboard and launcher state behind; the marketplace uninstaller lives in the plugin cache; Cursor's uninstall prints a message; no list of managed projects exists, and removing the plugin makes every onboarded project's commit gate refuse.

## Decision

Both entries run one ordered sequence: list registered projects and what will happen to each; run `praxion-project remove --local-only` in each (hooks, merge-driver settings, sidecar links; committed state never touched); remove from the home only what install put there, by link target and recorded backup; ask separately for scc, uv, the Obsidian plugin and the plugin marketplace; with `--purge`, remove declared user data; remove the plugin last, and not at all if an earlier step failed. Install starts backing up any file it replaces. Cursor's user-profile and per-project uninstall are implemented.

## Considered Options

### Patch each path
Smaller diffs; keeps two sequences that drift and the order trap.

### One sequence, plugin last (chosen)
The order trap disappears; one test in a scratch home covers both entries.

### Full offboarding of every registered project
Rejected (accepted challenge C3): it would delete record working copies and leave team-affecting diffs as a side effect of one person's uninstall.

## Consequences

Positive: the home returns to its pre-install bytes in a sandbox; no project's commits are blocked by a missing plugin when it was registered. Negative: homes installed by older releases have no backups for files install replaced; the uninstall reports those rather than restoring them.

## Disconfirmation

- **Falsifier:** a scratch-home install then uninstall, all offers accepted, leaving any byte outside declared user data different from before.
- **Steelmanned runner-up:** each install target owning its own uninstaller is the conventional shape and keeps blast radius per target.
- **Reversal trigger:** if a target's uninstall cannot be expressed as a step of the shared sequence without target-specific branching in more than one place, give that target its own uninstaller called by the sequence.

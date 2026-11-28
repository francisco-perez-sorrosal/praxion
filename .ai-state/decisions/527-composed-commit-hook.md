---
id: dec-527
draft_id: dec-draft-771ebadb
title: "The pre-commit hook is one composed file rendered from the answers, and no local surface pins a versioned plugin path"
status: accepted
category: architectural
date: 2026-11-24
made_by: agent
agent_type: systems-architect
branch: worktree-onboarding-review
pipeline_tier: full
summary: "A generated praxion-run shim resolves the plugin at run time for finalize hooks and the merge driver; the pre-commit slot is a base template plus one marked block per chosen capability, rendered whole by the single hook writer."
tags: [git-hooks, pre-commit, merge-driver, upgrade, composition]
affected_files:
  - scripts/install_git_hooks.py
  - scripts/_hook_composition.py
  - scripts/assets/praxion-precommit-hook.sh.tmpl
  - claude/aac-templates/precommit-block-d.sh.frag
  - scripts/reconcile_aac_surfaces.py
  - scripts/upgrade_project_pins.sh
affected_reqs: [REQ-13, REQ-14, REQ-17, REQ-33]
---

## Context

The pre-commit file has two writers: the base template and the architecture-check block appended by onboarding. Reproduced: `install_git_hooks.py --install` rewrites the file to the bare template and drops that block. Finalize hooks are symlinks into the versioned plugin cache, so every plugin update leaves them stale, which is why a pins reconciler exists.

## Decision

`.git/hooks/praxion-run` is a generated shim that resolves the scripts root at run time (the repository itself when it is a Praxion checkout, else the installed plugin from the plugin registry, without `jq`) and execs the named script; finalize hooks and the merge-driver value call it. The pre-commit slot is composed: base template plus one marked block per chosen capability, rendered whole from the recorded answers by the one hook writer, which observes and chains foreign hook managers as before. The architecture-check block becomes a contract row rather than an append.

## Considered Options

### Symlinks plus a pins reconciler
Today's shape; every release stales every project and the reconciler must track the hook layout.

### Runtime shim and composed hook (chosen)
Plugin updates never stale local machinery; a capability block cannot be dropped by any code path; one exec more per hook run.

## Consequences

Positive: the pins reconciler is removed; H1 cannot recur. Negative: the shim's interface is a compatibility surface across releases, pinned by a stable-entry-points test.

## Disconfirmation

- **Falsifier:** a hook run that resolves a different plugin than the one Claude Code loads in the same session (for example under a `--plugin-dir` session) would show run-time resolution picks the wrong root.
- **Steelmanned runner-up:** symlinks are transparent to a reader and cost nothing at run time; the pins reconciler already exists and is tested.
- **Reversal trigger:** if Claude Code starts exposing a stable per-user plugin path that survives updates, a plain link to it is simpler than the shim.

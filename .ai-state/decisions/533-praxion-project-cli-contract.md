---
id: dec-533
draft_id: dec-draft-99eaf644
title: The praxion-project command's wire interface
status: accepted
category: behavioral
date: 2026-11-25
summary: "praxion-project takes flags only, exits 0/1/2/3/4, writes reports to stdout and errors and prompts to stderr, prints one JSON envelope with closed error codes for every outcome, and prints the same bytes for plan and apply --dry-run"
tags: [interface, cli, onboarding, lifecycle, json, exit-codes]
made_by: agent
agent_type: interface-designer
branch: worktree-onboarding-review
pipeline_tier: full
affected_files:
  - scripts/praxion-project
  - skills/onboard-project/SKILL.md
  - skills/upgrade-project/SKILL.md
  - skills/offboard-project/SKILL.md
---

## Context

`dec-529` decides the reconciler behind the command: the contract table, the
surface states, the deterministic plan and the digest that binds `--expect`, and applying
without staging or committing. This record covers only the interface three skills, CI and
the machine uninstaller call. Today's surfaces disagree on exit codes and give no structured
error a model can act on.

## Decision

- Verbs `init <dir>`, `status`, `plan`, `apply`, `upgrade [--all]`, `remove [--local-only|--purge]` and `list [--behind] [--scan <folder>]`, with `-C <path>` on every project verb. The command takes flags only and never asks a judgment question. Its only prompt is `remove`'s confirmation, on stderr; without a terminal, `--yes` is required, and a missing `--yes` is a usage error rather than a wait.
- Exit codes match `praxion-sidecar`: 0 done or current, 1 actionable, 2 usage, 3 refused with nothing changed, 4 environment. `upgrade --all` exits 3 when any project was refused, after continuing with the rest.
- Reports go to stdout, including actionable ones. Errors, warnings and prompts go to stderr.
- `--json` prints exactly one object for every outcome, whenever it appears in argv. The object carries `schema`, `tool`, `verb` and `outcome`, and on failure `error` with `code`, `message`, `why`, `paths`, `fix` and `alternatives`. Error codes are a closed set. Every printed command is runnable as printed and repeats a given `-C`.
- A refusal reads `Refusing to <verb>: <cause>.`, then why, then `Fix:` and `Or:` lines with exact commands, then `Nothing was changed.`
- `plan` and `apply --dry-run` print byte-identical stdout; a real run prints the same body with a different trailer.
- Scope flags: `--local-only` on apply and remove, `--committed-only` on status.

The full contract is the Public Contract in this pipeline's interface design.

## Considered Options

- **A prompting CLI** that asks for mode and capabilities in a terminal: rejected. Two places would ask the same questions, and the command would no longer be a pure function of its flags.
- **Only `plan`, or only `--dry-run`:** rejected. `plan` has no write path, so it is safe for skills and CI; `--dry-run` keeps house consistency on `remove` and `init`. Both are kept and held equal by an invariant test.
- **JSON only on success:** rejected. A skill must be able to read a refusal's cause and fix without parsing prose.

## Consequences

- Positive: one renderer for people and one envelope for programs, and every refusal names its fix.
- Negative: two spellings of one preview, held equal by a test; prompts on stderr depart from `praxion-sidecar`, which prints them on stdout.

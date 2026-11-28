---
id: dec-534
draft_id: dec-draft-9f057db0
title: The wording and bounds of the session-start project lines
status: accepted
category: behavioral
date: 2026-11-25
summary: "The session-start check's user line (systemMessage, at most 200 characters) and model line (additionalContext, at most 280) have fixed shapes naming one cause and one fix, and the session source decides which lines are emitted"
tags: [interface, hooks, session-start, wording]
made_by: agent
agent_type: interface-designer
branch: worktree-onboarding-review
pipeline_tier: full
affected_files:
  - hooks/project_check.py
---

## Context

`dec-530` decides the session-start check itself: a gated hook, the meaning of
"behind" as a contract-version comparison, the read-only probe, and silence in unmanaged and
current sessions. This record covers only what the person and the model read. Per the user,
the lines appear in every session until the cause is fixed, and the model must be able to
offer the fix.

## Decision

- **User line** (`systemMessage`, one line, at most 200 characters): `Praxion: <finding>[; <finding>]. Run <fix>[, then <fix>].`
- **Model line** (`hookSpecificOutput.additionalContext`, one line, at most 280 characters): `Praxion notice: <finding>. Offer the fix: the user types <slash command>[, or with their yes run <command>]. Do not run anything unasked.` The terminal clause appears only when `praxion-project` is on `PATH`. For a project behind the plugin, the only terminal command offered is the read-only `praxion-project plan`.
- Findings: `this clone is missing Praxion's <pieces>`, where `<pieces>` is at most two of `commit gate`, `finalize hooks`, `merge driver`, `sidecar links`, else `local setup`; and `this project's setup is contract <recorded>; current is <current>`. Fixes: `/praxion:onboard-project` for missing local machinery, `/praxion:upgrade-project` for a behind contract. Both lines are rendered from one template per finding, so they always name the same cause and fix.
- Emission by session source: `startup`, `resume`, `clear` and `fork` get both lines; `compact` gets the model line only.

## Considered Options

- **User line only:** proposed first and superseded by the user's answer, since the model could not offer the fix.
- **One text for both:** rejected. The model needs the instruction not to act unasked and the terminal form of the fix, and those do not fit in the user's 200 characters.
- **An absolute plugin path in the model line:** rejected. It does not fit in 280 characters and pins a plugin version.

## Consequences

- Positive: both readers get the same fix, and the model never runs a command that would fail or change files unasked.
- Negative: the line repeats in every session of an unfixed clone (deliberate). The length bounds need a test over the longest shapes.

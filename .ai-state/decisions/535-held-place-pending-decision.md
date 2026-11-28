---
id: dec-535
draft_id: dec-draft-edce3074
title: "A place held by the person's own file is a pending decision, and a first setup records the keep"
status: accepted
category: behavioral
date: 2026-11-28
made_by: agent
agent_type: orchestrator
branch: worktree-onboarding-review
pipeline_tier: full
summary: "A surface whose place holds a file Praxion did not write carries the same keep/take decision an edited surface does: pending until a keep is recorded, so status never reports such a project up to date; a first setup, which asks nothing, records the keep so an adopted repository ends current."
tags: [project-lifecycle, status, verdict, upgrade, adoption, user-files]
affected_files:
  - scripts/_project_surface.py
  - scripts/_project_classify.py
  - scripts/_project_plan.py
  - scripts/_project_render.py
  - skills/upgrade-project/SKILL.md
affected_reqs: [REQ-01, REQ-02, REQ-07, REQ-09]
---

## Context

The lifecycle contract classifies each surface of a managed project. One state, the place held by a file Praxion did not write (a person's own `.editorconfig` where Praxion would write one), was built as non-blocking and undecidable: status counted it as current and the plan could only leave it untouched. The verifier found this contradicts three requirements at once: REQ-01 reports a project up to date only when every surface is "current or kept", REQ-02 forbids an up-to-date report while a surface is held, and REQ-09 has the upgrade ask about each such place and record a keep. A fourth, REQ-07, has an adopted repository end with every surface current although its own files stay untouched, which reads as the opposite.

## Decision

A held place carries the decision an edited surface carries. With no recorded keep it is pending: status names it and the project reads `decision-pending`. A recorded keep (`--keep <id>`) counts it as kept until Praxion's own version of that surface changes again; `--take <id>` writes Praxion's version. A first setup (no recorded contract), which asks nothing, takes the default for each held place, keeping the person's file, and records that keep, so an adopted repository ends current. `praxion-project upgrade` leaves a held place untouched and unrecorded and reports it; `/upgrade-project` asks keep, take, show the difference or decide later. A held place with nothing to decide also never reads up to date: it counts against the verdict as an absent surface of its scope does. A hook slot holding the person's own hook is resolved by applying, which chains it behind Praxion's hook; a directory or a dangling link in a hook slot is chained the same way; the run-time shim's slot is never chained, and anything else there is held; a place Praxion cannot act on is named with the manual step that clears it. The user ratified this rule on 2026-11-28.

## Considered Options

### A held place is non-blocking (as built)

Status counts it as current and nothing offers a choice. **Rejected:** a project could report up to date while a surface Praxion relies on holds content Praxion never checked, the false all-clear REQ-02 exists to prevent, and the person is never asked about it.

### A held place always blocks until the person decides, adoption included

**Rejected:** every adopted repository with one pre-existing config file would end not current, against REQ-07, and the session-start line would ask about it in every session until someone ran an interactive skill.

### A held place is pending, and a first setup records the keep (chosen)

Reconciles all four requirements: the first setup's default answer is the person's own file, recorded as a decision, so status is honest and adoption still ends current.

## Consequences

Positive: status never reports up to date over an undecided held place; the upgrade asks once and remembers; adoption is unchanged for the person. Negative: a project set up before this rule with a held place now reads `decision-pending` until a keep is recorded once, which an upgrade names.

## Disconfirmation

This decision is wrong if people adopting Praxion into repositories routinely meant Praxion's version of a held file and the recorded keep hides that from them; evidence would be repeated `--take` runs right after a first setup, or reports that the adopted project's quality gates did not use the expected configuration.

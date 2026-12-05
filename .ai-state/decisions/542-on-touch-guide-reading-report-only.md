---
id: dec-542
draft_id: dec-draft-f336eb7c
title: The on-touch reading of directory guides lives in a sibling module of measure_token_budget.py, reports only, and its scripts-guide footprint is registered
status: accepted
category: architectural
date: 2026-12-02
summary: "New `scripts/_guide_budget.py` reads every tracked nested `CLAUDE.md` with the budget's own counter and basis. `measure_token_budget.py` prints one line per guide and adds an `on_touch` key to `--json`, outside the exit code, the ratchet and the baseline file. A prerequisite moves the T02 envelope helpers into `scripts/_token_budget_t02.py` (td-208's own remedy), so the 995-line file shrinks. `.ai-state/FOOTPRINTS.md` registers `scripts-guide-on-touch-tokens` (warn-only reach)."
tags: [token-budget, on-touch-context, directory-guide, footprint, measurement, report-only]
made_by: agent
agent_type: systems-architect
branch: worktree-scripts-guide-split
pipeline_tier: Standard
affected_files:
  - scripts/measure_token_budget.py
  - scripts/_guide_budget.py
  - scripts/_token_budget_t02.py
  - scripts/test_measure_token_budget.py
  - .ai-state/FOOTPRINTS.md
affected_reqs: [REQ-07, REQ-08, REQ-09]
retires_elements: []
supersedes: null
superseded_by: null
re_affirms: null
re_affirmed_by: null
retired_by: null
supersedes_in_part: null
superseded_in_part_by: null
dissent: null
---

## Context

Nested `CLAUDE.md` guides attach on touch, but `measure_token_budget.py` counts only the always-loaded set and `measure_startup_payload.py` stops at the first request. So the 49,183-token scripts guide grew unseen for seven months. The user asked for the reading in `measure_token_budget.py`, report-only ("soft limits never block"). That file is 995 lines, past the 800-line ceiling, and td-208 already names its remedy: extract the T02 envelope helpers.

## Decision

1. **The module.** `scripts/_guide_budget.py` (stdlib-only, 3.9-safe):
   - lists tracked files whose basename is `CLAUDE.md` below the root, with `git ls-files`;
   - reads each one into `Read(path, bytes, tokens, basis, ruler)` or `Unreadable(path, reason)`, with the token counter passed in;
   - renders text lines and the `on_touch` JSON value.
2. **The wiring.** `measure_token_budget.py` adds `on_touch` to the plain and `--model` reports and prints the lines. `--ratchet` takes no reading. The exit code stays decided by the always-loaded figure.
3. **The prerequisite.** Before that, `_t02_frozen_listing_ceiling`, `_t02_findings` and `_t02_envelope` move verbatim to `scripts/_token_budget_t02.py`. `CHECK_ID` stays a literal in the registered file and is passed in, and the moved names are re-exported.
4. **The registry row.** `.ai-state/FOOTPRINTS.md` gains `scripts-guide-on-touch-tokens` (paths `scripts/CLAUDE.md`, command `python3 scripts/measure_token_budget.py --json`). It lands in the reading's commit.

## Considered Options

### Option 1: Add the reading in place

Smallest diff, but it moves a file already 195 lines past the ceiling further past it, the failure td-208 records three times.

### Option 2: Sibling module plus T02 extraction (chosen)

The file shrinks, and the reading is testable without the API. Costs two private modules.

### Option 3: A separate command

Cleanest separation, but it splits the budget instrument the user named and adds a command to keep alive (GL04).

### Option 4: Register a general `directory-guide-tokens` footprint over `*/CLAUDE.md`

Broader, but every guide edit anywhere would draw an FP01 warning. The scripts guide is the only one that grew past 4.4K tokens.

## Consequences

- Positive:
  - The on-touch cost of every guide is visible on demand.
  - `measure_token_budget.py` shrinks.
  - A future spec that changes the scripts guide is reminded to bound it.
- Negative:
  - One `git ls-files` call and, with a key, one `count_tokens` call per guide (10 guides today) on every plain run.
  - An FP01 warning for unbounded scripts-guide changes. This is a warning, never a fail.

## Disconfirmation

- **Falsifier.**
  - A run where a guide changes an exit code, a ratchet figure or the baseline file's bytes; or
  - the reading for `scripts/CLAUDE.md` at f50b11a0 differing from the intake's 49,183 on the same ruler.
- **Steelmanned runner-up.** A separate `measure_guide_budget.py`. It keeps the gate's code untouched by a report-only feature, which is the purest reading of "never gates".
- **Reversal trigger.** If the per-run `count_tokens` calls push the commit gate or the sentinel's T02 past their time bounds, move the reading behind an explicit option.

---
id: dec-543
draft_id: dec-draft-978cb187
title: Each script's docstring is its single specification; the README dedupe is recorded statement by statement in .ai-state/scripts_catalogue_coverage.json
status: accepted
category: architectural
date: 2026-12-02
summary: "Per-script facts move from the scripts catalogue into each script's module docstring (or shell header comment). `scripts/README.md` keeps one pointer per script, text spanning several scripts, and text a file over the 800-line ceiling cannot take. Every reduced entry is split into parts with one disposition each (carried, kept or superseded) in a committed JSON record under `.ai-state/`. The record is checked at its landing commit and pins no docstring afterwards."
tags: [scripts, docstrings, single-source, catalogue, dedupe, coverage-record]
made_by: agent
agent_type: systems-architect
branch: worktree-scripts-guide-split
pipeline_tier: Standard
affected_files:
  - scripts/README.md
  - .ai-state/scripts_catalogue_coverage.json
  - tests/test_contract_literals_single_source.py
  - scripts/prune_reports.py
affected_reqs: [REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-06]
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

At f50b11a0:

- 88 of 92 catalogue entries' scripts have a docstring of at least 500 bytes, and in 77 the docstring is at least as long as the entry.
- 64% of the catalogue's code spans occur in the script's own source.
- Five entries run longer than their docstrings: `praxion-sidecar`, `check_gates_bite.py`, `check_shipped_templates.py`, `ledger_health.py` and `step_loop.py`.

Two texts describe one script and drift apart. The user chose: "Docstring is the spec". Each script's facts live only in its docstring, missing text moves there first, and the README keeps only what spans several scripts plus a pointer per script. Equivalence of two wordings is a judgement (brief: 6/10).

## Decision

1. **Moves per entry.** Each dedupe step takes a batch of entries. For each statement of an entry, the step finds the passage in the script's docstring that states it, or adds one. It reduces the README entry to a pointer: the name and the docstring's file.
2. **Coverage record.** The step appends a record to `.ai-state/scripts_catalogue_coverage.json` (schema 1):
   - The record is keyed by the base entry's head and partitions the base text into parts.
   - Each part is `carried` (file, verbatim passage, `added` or `existing`), `kept` (`spans-scripts` or `line-ceiling`, README passage) or `superseded` (file, verbatim passage stating current behaviour).
3. **Line ceiling.** No module split. A file over the 800-line ceiling gains no docstring line: its surplus is `kept`.
4. **Checks.**
   - The partition and field shape are checked at HEAD by the acceptance tests against the frozen base fixture.
   - Passage existence is checked by the step's `Check:` and by the verifier at each landing sha, never at HEAD afterwards.
   - The first five entries form a reviewed pilot.

## Considered Options

### Option 1: Committed JSON record under `.ai-state/` (chosen)

- Survives `.ai-work/` cleanup and is readable by CI.
- Exempt from the contract-literal and id-citation gates, which the quoted catalogue text (the four hook names, `td-NNN`, `§` citations) would trip anywhere under `scripts/` or `tests/`.
- Attaches on no touch.

### Option 2: Record inside each docstring

Locality, but it pins and doubles the docstring, which is exactly what the decision removes.

### Option 3: Record in `.ai-work/`

Free, but invisible to CI and deleted at cleanup, so the statement "no fact left without a named home" stops being checkable.

### Option 4: Generate the README from docstrings (declined by the user)

One source, at the cost of a generator, and README prose the user did not want machine-written.

## Consequences

- Positive:
  - One home per fact.
  - Every removal names its destination.
  - A reviewer compares quoted pairs instead of searching.
- Negative:
  - About 250 KB of history in `.ai-state/`.
  - Help text grows for the 30 scripts that print their own docstring.
  - Docstring edits select each script's tests, and resolver-family edits widen to the full suite.

## Disconfirmation

- **Falsifier.** The verifier finds a `carried` / `existing` pair whose passage does not state its part, or a statement of a base entry that is in no part.
- **Steelmanned runner-up.** Remove only exact overlap and leave the rest in the README. That avoids every equivalence judgement and every docstring edit, at the price of two drifting texts for the long entries, the ones that carry the most facts.
- **Reversal trigger.** In the pilot, the reviewer finds more than one of the five entries with a fact lost or misattributed. Then stop, revert the pilot, and fall back to exact-overlap removal.

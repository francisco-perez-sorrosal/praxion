---
id: dec-544
draft_id: dec-draft-9972843c
title: The scripts catalogue moves to scripts/README.md; scripts/CLAUDE.md keeps its conventions and a hand-kept index
status: accepted
category: architectural
date: 2026-12-02
summary: "The 92-entry scripts catalogue (47,527 of the 49,183 tokens `scripts/CLAUDE.md` attached on every touch of `scripts/`) moves byte for byte into a new `scripts/README.md`. The directory guide keeps its three conventions sections byte-identical, plus a guidance paragraph and one index line per entry (head, purpose, and a usage shape for the 34 scripts agents are shown running), bound to the README by acceptance tests both ways. The record states the 30-day baseline, the after-reading and the reversal trigger."
tags: [scripts, directory-guide, catalogue, token-budget, on-touch-context, discoverability]
made_by: agent
agent_type: systems-architect
branch: worktree-scripts-guide-split
pipeline_tier: Standard
affected_files:
  - scripts/CLAUDE.md
  - scripts/README.md
  - tests/test_contract_literals_single_source.py
  - docs/multi-session.md
  - scripts/prune_reports.py
affected_reqs: [REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06]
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

The harness attaches a nested `CLAUDE.md` to any context that reads, writes or edits a file in that directory. `scripts/CLAUDE.md` grew from 5,359 bytes (May 1) to 131,657 bytes (Dec 1). At f50b11a0 it costs 49,183 tokens on the `claude-sonnet-5-5` ruler, 47,527 of them in the `## Available Scripts` catalogue, and it reached 363 of 965 subagent spawns in 30 days (by path match; 382 of 953 by its opening sentence). That includes 173 of 264 implementer spawns in the last 14 days, despite `omitClaudeMd`. No instrument measured it. `agents/`, `skills/` and `rules/` already split a `README.md` catalogue from a small `CLAUDE.md` guide.

Discovery evidence: in 81 (by bare name) to 102 (by file name) of the 382 spawns that received the catalogue, the first run or open of a catalogued script came from a name no other input carried. What those agents then took was the name and the purpose; they opened the script for detail.

## Decision

- Move every catalogue entry, byte for byte and in base order, into `scripts/README.md`.
- In `scripts/CLAUDE.md`, keep the title, the opening line and the `## Conventions`, `## Installer Filter` and `## Wired into Managed Projects` sections byte-identical.
- Add a guidance paragraph (the catalogue is in `scripts/README.md`; grep the entry or read the script's docstring before running or changing it) and a `## Script Index`.
- Write one hand-kept line per entry: the head as the entry writes it, a purpose clause, and a usage shape (a command line) for each script that agent definitions, skills, rules or commands show being run.
- Acceptance tests bind index heads to README heads both ways.
- The contract-literal table's accepted copy of the finalize hook names follows the catalogue to the README.

## Considered Options

### Option 1: README catalogue, hand-kept index bound by tests (chosen)

Sheds about 43,500 tokens per touching context and follows the convention of the other three directories. Depth costs one deliberate read. Purposes can drift; heads cannot.

### Option 2: Index generated from docstrings

Removes purpose drift, but adds a generator, a freshness gate and a docstring first-line convention that 275 modules do not follow today. A machine-written purpose is a second summary nobody reviews.

### Option 3: Path-scoped family guides (about 15 rule files and globs)

Keeps depth arriving unasked for the touched family, but adds about 15 artifacts and their globs. It is unverified against the harness. It stays the fallback if one family suffers.

### Option 4: Keep the catalogue in the guide

Zero risk to discovery. Keeps paying 49,183 tokens per touch while the file grows about 25 KB a month.

## Consequences

- Positive:
  - The scripts guide reads an index-sized figure on touch (recorded after, FC-01; the intake draft read 5,639 tokens; the context review expected about 6,300 to 6,600 with the guidance and usage shapes; the estimate was low: measured on the `claude-sonnet-5-5` ruler it is 7,988 tokens after the move and 8,166 after the dedupe, 2026-12-04, the difference being index lines split per script name and corrected).
  - The catalogue's text is unchanged at the move.
  - The README-catalogue half matches `agents/`, `skills/` and `rules/`. The index in the guide is new to this directory: with 275 modules and no per-file frontmatter, it plays the role a skill's listing line plays.
- Negative:
  - Detail that used to arrive unasked is one grep away.
  - A README entry can be a 6 KB line, so the guidance names a grep, not a whole-file read.
  - The index is a second, short summary to keep honest.

## Disconfirmation

- **Falsifier.** After the first Standard pipeline that runs on the new guide, among spawns that received the guide:
  - more first runs of catalogued scripts end in a usage error than in the 30-day baseline window, measured the same way; or
  - a helper is re-implemented that the catalogue would have named, the failure class `_git_runner.py` once consolidated.
- **Steelmanned runner-up.** Family guides. They keep full depth on touch for exactly the family an agent works in, at about 10% of today's cost per family, and they need no extra read. The case against them is artifact count and unverified glob behaviour, not quality.
- **Reversal trigger.** Decided by the after-reading, taken over the transcripts of the first Standard or Full pipeline that runs on the new guide (primary and worktree directories, read with `context_baseline.py --include-worktrees` for the spawn set). Revert the move, or adopt family guides for the affected family, if any of these holds:
  1. Among first runs of a catalogued script whose command the spawn was not already given (by its own definition, its prompt or a usage shape on the script's index line), fewer than half were preceded by a read of the script's README entry, docstring or `--help`. First runs the spawn was given the command for are left out: the usage shapes exist so those need no read, and at the baseline only 59 of 575 first runs were a help read with the whole catalogue attached.
  2. Two or more first runs of a catalogued script ended in a usage error (an argparse `usage:` exit 2, or an unknown-option message) that the base catalogue entry's text would have prevented.
  3. A script's purpose was asked of the user or re-derived by reading its whole source, where its index line was the answer.

## The baseline and the after-reading

| | Baseline (30 days to f50b11a0, three transcript directories) | After-reading (first pipeline on the new guide) |
|---|---|---|
| Spawns receiving the guide | 363 of 965 (path match); 382 of 953 (opening sentence) | same two methods |
| Tokens per attachment | 49,183 (`claude-sonnet-5-5`) | 8,166 (`claude-sonnet-5-5`, measured 2026-12-04; 21,449 bytes) |
| First reach of a catalogued script through the guide | 81 (bare name) to 102 (file name) of 382 | same method, counting the index as the guide |
| README opens or docstring reads before first run | n/a | count and share |
| First-use usage errors of catalogued scripts | 6 of 575 first runs, in 5 of the 294 spawns that ran a catalogued script after receiving the guide (383 of 955 spawns received it), over the 30 days to 2026-12-02T07:33Z. A first run is the first command line in a spawn that starts a given catalogued script; a usage error is an output line `<script>: error:` naming an argument problem. The six: `check_id_citation_discipline.py` three times (paths given without its files option), `step_loop.py`, `check_shipped_artifact_isolation.py` and `reconcile_pipeline_state.py` once each. All six happened with the whole catalogue attached | count, by the same method |
| First runs that were a help read | 59 of the same 575 | count and share |

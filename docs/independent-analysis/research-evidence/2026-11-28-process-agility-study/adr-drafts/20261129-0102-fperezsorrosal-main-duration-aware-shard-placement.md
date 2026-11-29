---
id: dec-draft-119e50c5
title: "Place root-suite tests on CI shards by recorded duration (longest first), closing td-712"
status: proposed
category: implementation
date: 2026-11-28
summary: "Root-suite shard placement moves from the CRC-32 of the node id to longest-processing-time assignment from a committed durations file, with CRC-32 as the fallback for unknown tests; guarded by the exactly-one-shard property and a predicted-max-load test."
tags: [ci, sharding, td-712, test-suite, process-agility]
made_by: agent
agent_type: orchestrator
branch: main
pipeline_tier: spike
dissent: "Isolating the five heavy tests in their own shard would fix the overruns with less machinery."
---

## Context

CI shards are placed by the CRC-32 of the node id, blind to duration (td-712). In project-lifecycle two runs overran the
15-minute limit; five shards put all five whole-suite tests in one shard; the seven-shard fix "is luck". The green
seven-shard run spans 6.2–11.3 min per shard against a mean of 10.06.

## Decision (proposed)

Assign tests longest-first to the least-loaded shard from a committed durations file, refreshed by an ordinary reviewed
commit from the junit artifacts `test.yml` uploads; tests absent from the file fall back to CRC-32. Owner:
`cicd-engineer`, in `tests/support/pytest_shard.py` (or `pytest-split`).

## Considered Options

- **CRC-32 (status quo):** overruns as the suite grows.
- **More shards:** moves the luck, does not remove it.
- **Chosen:** duration-aware placement.

## Consequences

- ≤ 1.24 min per green run (perfect balance), and overruns prevented; detection unchanged (every test in exactly one
  shard).

## Disconfirmation

- **Falsifier:** a test runs in zero or two shards.
- **Steelmanned runner-up:** isolate the five heavy tests in a dedicated shard and keep CRC-32 for the rest.
- **Reversal trigger:** a green run's slowest shard exceeds 1.3 × the mean shard twice in a row. Guard: the
  exactly-one-shard subprocess test runs with a durations file and two `PYTHONHASHSEED` values; a predicted max shard
  load ≤ 0.8 × `timeout-minutes` test.

## Evidence

`docs/independent-analysis/process-agility-study.md` (§11 S7) and its evidence folder
(`EVIDENCE.md`, `SYNTHESIS.md`, `ADVERSARY_quality.md`, `ADVERSARY_numbers.md`).

## User disposition

**Adopted** by the user at the study checkpoint (2026-11-28, answer: "Adopt"). Queued as follow-up pipeline 2, `shard-durations` (Lightweight, cicd-engineer).

## Status note

Proposed by the process-agility study (Spike, 2026-11-28). Kept beside the study, not in
`.ai-state/decisions/drafts/`: on main, any commit with a draft present runs `finalize_adrs.py --all`, which would
promote it and flip `proposed` to `accepted`. The follow-up pipeline moves it into its own worktree's `drafts/` when it
takes the decision, regenerating the fragment name for its branch.

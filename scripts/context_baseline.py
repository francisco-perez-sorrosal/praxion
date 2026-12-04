#!/usr/bin/env python3
"""Context guard: reports orchestrator/subagent context usage against the
measured context baseline (docs/context-economy.md) (promoted from an earlier ad hoc measurement; the
durable target and methodology live in `docs/context-economy.md`).

Praxion sets no compaction threshold and reads no live utilisation (D1) --
this script is a **measurement instrument**, not an enforcement gate. It
answers "what would an operator-chosen threshold have fired on" (`--band`),
never a Praxion-shipped recommendation.

It reads the project's session and subagent transcripts and reports per-agent-type
context percentiles and per-pipeline sums for the `--project-root` given, as a table
(`--table`, the default) or as `--json`.

Two layers, mirroring `self_healing_metrics.py`'s split:

    load(project_root) -> list[dict]     all I/O -- walks the Claude Code
                                          project transcripts + the WAL
    compute(rows, band=None, ...) -> dict pure aggregation into the
                                          `ContextBaselineReport` shape

`load()` promotes a set of ad hoc scripts used for that earlier measurement --
same regexes, same percentile formula, same agent-type classification
cascade, folded into one pass per transcript file instead of the originals'
several. Their parsing logic was already correct and measured; nothing here
rewrites it.

Percentile convention: a floor-indexed pick (`sorted(xs)[min(len(xs)-1,
int(p*len(xs)))]`), NOT `statistics.median` -- the published baseline numbers
were computed with this exact formula and a guard that silently used a
different one would diverge on even-length groups.

Worktree sessions: `~/.claude/projects/<project>/` is keyed by the *current
working directory's* mangled path, so a pipeline run from a git worktree (the
Standard/Full-tier default) writes its transcripts under a sibling directory
such as `<project>--claude-worktrees-<name>/`, outside the directory a plain
`--project-root` reads. The default reading reads that one directory only and
reports what it always has; `source_root` echoes it. `--transcripts-dir DIR`
names a single directory to read instead (the one holding `<session>.jsonl`
files and `<session>/subagents/`). `--include-worktrees` reads the primary
checkout's directory and every `<project>--claude-worktrees-*` sibling in one
call, from the primary checkout or from inside a worktree (the primary comes
from `git rev-parse --git-common-dir`; see `_worktree_transcripts.py`). It counts
each session and each spawn once, primary directory first, however many
directories hold files of it, and adds `source_roots` (every directory read) and
`skipped` (`[{"dir", "reason"}]`, a directory it could not read, named on stderr
and in no figure) beside the unchanged `source_root`; it cannot be combined with
`--transcripts-dir`. Declared limits: worktrees since removed are read from the
directories they left on disk, and the legacy `.trees/` layout is not read. A
session that has left its worktree (after the merge) has its main transcript back
under the primary checkout's project directory and leaves the worktree-keyed one
empty, so a handoff that names only the worktree-keyed directory reads "no
sessions found" (observed 2026-09).

Cap-outs: the report's `cap_outs` object counts, per agent type, the spawns
that stopped at their turn cap. The harness leaves no stop marker in a
transcript or its `.meta.json` sidecar, so a spawn counts as capped when its
`requests` -- distinct API requests, the harness's own turn unit, counted by
`hooks/_agent_transcript.request_count` like the step-loop driver and the
turn-budget reminder -- reach the
`maxTurns` declared in its agent file's frontmatter (read from this checkout's
`agents/` at measure time). It is therefore always an `estimate`: a spawn that
finishes naturally on its cap-th request reads as capped, a resumed spawn counts
once at its total, and a spawn with no readable start time is read against the
current cap. A spawn made before a recorded cap change is read against the cap
it ran under (`_PRIOR_MAX_TURNS`). Agent types with no declared `maxTurns` are left out. `requests`
is not the `turns` field: one request is split across several assistant records
(thinking, then tool use), so `turns` runs well past the cap and stays as it was
because the published `turns_p50` is built on it. The worktree-sibling limit
above applies to `cap_outs` too, and a subagent transcript that cannot be read
is skipped with a named warning on stderr, so it is in no aggregate. A transcript
that reads but yields no request count (a line that does not parse, or an
assistant record with no request id) keeps its row in the peak, turn and pipeline
aggregates and is left out of `cap_outs` with a named warning: no count rather
than a guessed one. Each `cap_outs` entry holds `n` (its spawns judged), `capped`,
`rate` (`capped` over `n`), `max_turns` and `basis` (always `estimate`).

Tests are fixture-only (`scripts/test_context_baseline.py`) -- real
transcripts are never committed or read in CI; reproducing the published
baseline against a real machine's transcripts is a manual, out-of-band check.

WAL contract: a missing observation log is non-fatal -- every subagent falls
back to prompt-regex classification and the run proceeds. An *unreadable* one
(permissions, I/O error) exits 2 with a named `wal-unreadable` reason on
stderr and no report on stdout, rather than silently mislabelling the
per-agent-type percentiles this instrument publishes.

Run: `python3 scripts/context_baseline.py --project-root DIR
[--transcripts-dir DIR | --include-worktrees] [--band TOKENS] [--json] [--table]`
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

from _repo_root import git_toplevel_from_cwd
from _workflow_run import transcripts_dir as _transcripts_dir
from _worktree_transcripts import (
    CombinedReadingError,
    Corpus,
    directory_lines,
    read_combined,
    with_directories,
)

# hooks/_observation_log is a sibling package to this file's own scripts/
# directory -- both live one level under the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
from _agent_transcript import parse_transcript, request_count  # noqa: E402
from _observation_log import reader  # noqa: E402 (after sys.path injection)

# Declared turn caps live in the frontmatter of the agent files this script ships
# beside (not the measured project's: a managed project has no `agents/`).
_AGENTS_DIR = Path(__file__).resolve().parent.parent / "agents"
_FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---", re.DOTALL)
_MAX_TURNS_RE = re.compile(r"^maxTurns:\s*(\d+)\s*$", re.MULTILINE)

# A spawn is read against the cap that was declared when it ran, not the agent
# file's current one: agent type -> (first day the current cap applies, the cap
# before it). The implementer's cap was 80 until 2026-09-12 and 100 after,
# because spawns kept stopping at 80 inside their own verification pass with the
# work already on disk. Add a row here whenever an agent's `maxTurns` changes.
_PRIOR_MAX_TURNS = {"implementer": (date(2026, 9, 12), 80)}

# No harness marker exists for a turn-cap stop, so a cap-out is always inferred
# from the request count (see module docstring), never observed.
_CAP_OUT_BASIS = "estimate"

# The model's context window -- a fixed constant, never a CLI-supplied value
# (D1: Praxion ships no threshold, so there is nothing to make configurable).
_WINDOW_TOKENS = 1_000_000

# `baseline.py`'s simple "You are the X" match on the raw (un-lowered) first
# prompt, tried before the broader cascade below.
_SIMPLE_ROLE_RE = re.compile(r"You are the ([a-z-]+)")
_SLUG_RE = re.compile(r"Task slug:\s*`?([a-z0-9-]+)")

# `retype.py`'s broader classifier -- praxion:/@/"you are (the|a|an)" prefixed,
# or a bare substring hit -- tried only when the simple match above fails.
_ROLE_NAMES = (
    "systems-architect",
    "implementation-planner",
    "implementer",
    "test-engineer",
    "verifier",
    "researcher",
    "context-engineer",
    "doc-engineer",
    "sentinel",
    "discipline-consultant",
    "interface-designer",
    "promethean",
    "roadmap-cartographer",
    "skill-genesis",
    "architect-validator",
    "cicd-engineer",
)
_BROAD_ROLE_RE = re.compile(
    r"(?:you are (?:the |a |an )?|praxion:|@)`?(" + "|".join(_ROLE_NAMES) + r")"
)


class _WalUnreadableError(Exception):
    """The observation log exists but could not be read (permissions, I/O).

    Mirrors `_workflow_run.WorkflowRunError`'s shape locally rather than
    importing across script boundaries -- `context_baseline.py` and
    `workflow_run_cost.py` are independent siblings by design (see module
    docstring). Caught by `main()`, which prints a named `wal-unreadable`
    reason to stderr and exits 2. A *missing* WAL is not this error --
    `_agent_types_from_wal` still degrades to `{}` for that case, and
    `load()` proceeds with prompt-regex classification."""


# --------------------------------------------------------------------------- #
# I/O layer (the only impure functions)
# --------------------------------------------------------------------------- #
# Where a session files its subagent transcripts, relative to the project's
# transcript directory: Agent-tool spawns as siblings under `subagents/`,
# Workflow-tool spawns one level deeper under the run's own directory
# (measured live 2026-09-19, process-economy-p3-2).
SUBAGENT_TRANSCRIPT_GLOBS = (
    "*/subagents/agent-*.jsonl",
    "*/subagents/workflows/*/agent-*.jsonl",
)


def _subagent_transcript_paths(transcripts_dir: Path) -> list[Path]:
    """Every subagent transcript under the project's sessions, both spawn
    shapes, in one deterministic order. A run's `journal.jsonl` and
    `.meta.json` siblings never match: the patterns bind the `agent-` prefix."""
    return sorted(
        path for pattern in SUBAGENT_TRANSCRIPT_GLOBS for path in transcripts_dir.glob(pattern)
    )


def _agent_types_from_wal(wal_path: Path) -> dict[str, str]:
    """`agent_id -> agent_type` from `agent_start` rows in the active log
    segment (join key for subagent transcripts, which carry the id in their
    filename). A missing segment yields no rows -- every subagent falls back
    to prompt-regex classification, unchanged behaviour. An unreadable
    segment raises `_WalUnreadableError` instead: silently returning `{}`
    would relabel the per-agent-type percentiles this instrument publishes,
    exactly as if the WAL had never been written."""
    segment = reader.read_segment(wal_path)
    if segment.error not in (None, "missing"):
        raise _WalUnreadableError(f"{wal_path}: {segment.error}")
    return {
        row["agent_id"]: row.get("agent_type")
        for row in segment.rows
        if row.get("event_type") == "agent_start" and row.get("agent_id")
    }


def _frontmatter_max_turns(text: str) -> int | None:
    """The `maxTurns` declared in an agent file's leading frontmatter block,
    or `None` when there is no block or no such key."""
    block = _FRONTMATTER_RE.match(text)
    match = _MAX_TURNS_RE.search(block.group(1)) if block else None
    return int(match.group(1)) if match else None


def _declared_max_turns(agents_dir: Path, agent_type: str) -> int | None:
    """`agents/<type>.md`'s declared turn cap; `None` for a type with no agent
    file (`unknown`, `multi`, host-native agents) or no declared cap."""
    try:
        text = (agents_dir / f"{agent_type}.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return _frontmatter_max_turns(text)


def _max_turns_when_run(current: int | None, agent_type: str, started: date | None) -> int | None:
    """The turn cap in force when a spawn started: the earlier cap for a spawn
    that began before a recorded change, else `current`. `None` stays `None`
    (no declared cap), and so does a spawn with no start time."""
    prior = _PRIOR_MAX_TURNS.get(agent_type)
    if current is not None and prior and started and started < prior[0]:
        return prior[1]
    return current


def _classify_from_prompt(first_prompt: str) -> str:
    """`baseline.py`'s simple match, falling back to `retype.py`'s broader one
    -- the exact two-pass cascade the ad hoc scripts ran against a WAL-unjoined
    transcript, folded into one so `load()` reads each file once. Returns
    "unknown" (no hit) or "multi" (2+ substring hits) as their own literal
    values -- never merged into each other or silently dropped."""
    match = _SIMPLE_ROLE_RE.search(first_prompt)
    if match:
        return match.group(1)
    low = first_prompt[:1500].lower()
    match = _BROAD_ROLE_RE.search(low)
    if match:
        return match.group(1)
    hits = [name for name in _ROLE_NAMES if name in low]
    if len(hits) == 1:
        return hits[0]
    return "multi" if hits else "unknown"


def _context_tokens(usage: dict) -> int:
    return (
        usage.get("input_tokens", 0)
        + usage.get("cache_read_input_tokens", 0)
        + usage.get("cache_creation_input_tokens", 0)
    )


def _records_of(text: str):
    """Every line of `text` that parses, skipping the rest -- the tolerant pass that feeds
    peak, turns, tools and compactions. Request counting is not its job (`request_count`)."""
    for line in text.splitlines():
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue


def _message_of(record: dict) -> dict | None:
    message = record.get("message") or {}
    return message if isinstance(message, dict) else None


def _first_user_prompt(records: list[dict]) -> str:
    for record in records:
        message = _message_of(record)
        if record.get("type") == "user" and message is not None:
            text = _content_text(message.get("content"))
            if text:
                return text
    return ""


def _start_day(records: list[dict]) -> date | None:
    """The calendar day (UTC) of the first timestamped record, or `None`."""
    for record in records:
        stamp = record.get("timestamp")
        if isinstance(stamp, str):
            try:
                return date.fromisoformat(stamp[:10])
            except ValueError:
                return None
    return None


def _parse_subagent_transcript(path: Path) -> dict | None:
    """One read of a subagent transcript, two views of its text: the tolerant pass
    (peak, turns, tools, compactions) and the shared request count. Returns `None`
    when the agent never reached an assistant turn with usage and has no counted
    request (dropped, mirroring `baseline.py`'s `if turns == 0: continue`); the row's
    `requests` is `None` when the transcript yields no count."""
    text = path.read_text(encoding="utf-8")
    records = list(_records_of(text))
    compactions = sum(1 for r in records if r.get("isCompactSummary") or r.get("type") == "summary")
    turns = peak = tools = 0
    first_turn: int | None = None
    for record in records:
        message = _message_of(record)
        usage = (message or {}).get("usage")
        if record.get("type") != "assistant" or not usage:
            continue
        turns += 1
        ctx = _context_tokens(usage)
        peak = max(peak, ctx)
        if first_turn is None and usage.get("cache_creation_input_tokens") is not None:
            first_turn = ctx
        content = message.get("content")
        if isinstance(content, list):
            tools += sum(1 for b in content if isinstance(b, dict) and b.get("type") == "tool_use")

    requests = request_count(parse_transcript(text))
    if turns == 0 and not requests:
        return None
    first_prompt = _first_user_prompt(records)
    slug_match = _SLUG_RE.search(first_prompt)
    return {
        "kind": "subagent",
        "atype": _classify_from_prompt(first_prompt),
        "slug": slug_match.group(1) if slug_match else "unknown",
        "peak": peak,
        "first_turn": first_turn or 0,
        "turns": turns,
        "requests": requests,
        "max_turns": None,
        "started": _start_day(records),
        "tools": tools,
        "compactions": compactions,
        "spawns": [],
    }


def _parse_main_transcript(path: Path) -> dict | None:
    """One pass over a main-session transcript."""
    turns = peak = compactions = 0
    first_turn: int | None = None
    spawns: list[list] = []
    for record in _records_of(path.read_text(encoding="utf-8")):
        if record.get("isCompactSummary"):
            compactions += 1
        message = record.get("message") or {}
        if not isinstance(message, dict) or record.get("type") != "assistant":
            continue
        usage = message.get("usage") or {}
        if not usage:
            continue
        turns += 1
        ctx = _context_tokens(usage)
        peak = max(peak, ctx)
        if first_turn is None and usage.get("cache_creation_input_tokens") is not None:
            first_turn = ctx
        content = message.get("content")
        if isinstance(content, list):
            for block in content:
                if (
                    isinstance(block, dict)
                    and block.get("type") == "tool_use"
                    and block.get("name") == "Agent"
                ):
                    spawned_type = (block.get("input") or {}).get("subagent_type", "?")
                    spawns.append([ctx, spawned_type])

    if turns == 0:
        return None
    return {
        "kind": "main",
        "atype": None,
        "slug": None,
        "peak": peak,
        "first_turn": first_turn or 0,
        "turns": turns,
        "tools": 0,
        "compactions": compactions,
        "spawns": spawns,
    }


def _content_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


def load(
    project_root: Path, agents_dir: Path = _AGENTS_DIR, transcripts_dir: Path | None = None
) -> list[dict]:
    """Walk the project's transcripts + WAL into `compute()`'s row shape. The transcripts
    come from `transcripts_dir`, else the directory derived from `project_root`.

    Impure: the only function in this module that touches the filesystem.
    Raises `_WalUnreadableError` when the WAL exists but cannot be read --
    a missing WAL is not fatal (see `_agent_types_from_wal`), read before any
    transcript is walked so `wal-unreadable` wins over a later "no
    transcripts" report.
    """
    transcripts_dir = transcripts_dir or _transcripts_dir(project_root)
    id2type = _agent_types_from_wal(reader.log_path(project_root / ".ai-state"))

    rows: list[dict] = []
    max_turns_by_type: dict[str, int | None] = {}
    for path in _subagent_transcript_paths(transcripts_dir):
        try:
            row = _parse_subagent_transcript(path)
        except (OSError, UnicodeDecodeError) as exc:
            # Named, never silent: the spawn is absent from every aggregate.
            print(f"warning: skipping unreadable transcript {path}: {exc}", file=sys.stderr)
            continue
        if row is None:
            continue
        if row["requests"] is None:
            print(
                f"warning: no request count for transcript {path} (a line did not parse or an "
                "assistant record has no request id); left out of cap_outs",
                file=sys.stderr,
            )
        agent_id = path.name[len("agent-") : -len(".jsonl")]
        row["session"], row["agent_id"] = path.relative_to(transcripts_dir).parts[0], agent_id
        wal_type = id2type.get(agent_id)
        if wal_type:
            row["atype"] = wal_type.replace("praxion:", "")
        if row["atype"] not in max_turns_by_type:
            max_turns_by_type[row["atype"]] = _declared_max_turns(agents_dir, row["atype"])
        row["max_turns"] = _max_turns_when_run(
            max_turns_by_type[row["atype"]], row["atype"], row["started"]
        )
        rows.append(row)

    for path in sorted(transcripts_dir.glob("*.jsonl")):
        row = _parse_main_transcript(path)
        if row is not None:
            row["session"] = path.stem
            rows.append(row)

    return rows


# --------------------------------------------------------------------------- #
# pure aggregation (unit-tested against fixtures -- no filesystem, no clock)
# --------------------------------------------------------------------------- #
def _percentile(values: list[int], p: float, default: int = 0) -> int:
    """Floor-indexed pick pinned to `baseline/baseline.py`'s `q(xs, p)` --
    deliberately NOT `statistics.median`; see module docstring."""
    if not values:
        return default
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(p * len(ordered)))]


def _percentile_summary(values: list[int]) -> dict[str, int]:
    if not values:
        return {"p50": 0, "p90": 0, "max": 0}
    return {"p50": _percentile(values, 0.5), "p90": _percentile(values, 0.9), "max": max(values)}


def _aggregate_main(main_rows: list[dict]) -> dict:
    spawn_ctx: dict[str, list[int]] = defaultdict(list)
    for row in main_rows:
        for ctx, spawned_type in row["spawns"]:
            spawn_ctx[spawned_type].append(ctx)
    return {
        "peak": _percentile_summary([r["peak"] for r in main_rows]),
        "first_turn": {"p50": _percentile([r["first_turn"] for r in main_rows], 0.5)},
        "spawn_context": {
            t: {"n": len(xs), **_percentile_summary(xs)} for t, xs in spawn_ctx.items()
        },
    }


def _aggregate_by_agent_type(subagent_rows: list[dict]) -> dict:
    by_type: dict[str, list[dict]] = defaultdict(list)
    for row in subagent_rows:
        by_type[row["atype"]].append(row)

    result = {}
    for atype, group in by_type.items():
        peaks = [r["peak"] for r in group]
        result[atype] = {
            "n": len(group),
            "first_turn_p50": _percentile([r["first_turn"] for r in group], 0.5),
            "peak_p50": _percentile(peaks, 0.5),
            "peak_p90": _percentile(peaks, 0.9),
            "peak_max": max(peaks),
            "turns_p50": _percentile([r["turns"] for r in group], 0.5),
            "tools_p50": _percentile([r["tools"] for r in group], 0.5),
            "compacted": sum(1 for r in group if r["compactions"] > 0),
        }
    return result


def _aggregate_cap_outs(subagent_rows: list[dict]) -> dict:
    """Per agent type with a declared `maxTurns`: how many spawns reached the
    cap they ran under. The reported `max_turns` is the highest in the group,
    which is the current one. A spawn with no request count is not judged."""
    by_type: dict[str, list[dict]] = defaultdict(list)
    for row in subagent_rows:
        if row["max_turns"] is not None and row["requests"] is not None:
            by_type[row["atype"]].append(row)

    result = {}
    for atype, group in by_type.items():
        capped = sum(1 for r in group if r["requests"] >= r["max_turns"])
        result[atype] = {
            "n": len(group),
            "capped": capped,
            "rate": round(capped / len(group), 3),
            "max_turns": max(r["max_turns"] for r in group),
            "basis": _CAP_OUT_BASIS,
        }
    return result


def _aggregate_by_pipeline(subagent_rows: list[dict]) -> dict:
    by_slug: dict[str, list[dict]] = defaultdict(list)
    for row in subagent_rows:
        by_slug[row["slug"]].append(row)

    result = {}
    for slug, group in by_slug.items():
        peaks = [r["peak"] for r in group]
        result[slug] = {
            "agents": len(group),
            "sum_peak": sum(peaks),
            "max_peak": max(peaks),
            "over_100k": sum(1 for p in peaks if p > 100_000),
            "over_150k": sum(1 for p in peaks if p > 150_000),
        }
    return result


def _would_compact_count(peaks: list[int], threshold: int) -> dict[str, int]:
    return {"n": sum(1 for p in peaks if p > threshold), "of": len(peaks)}


def _band_counterfactual(
    threshold: int,
    main_rows: list[dict],
    subagent_rows: list[dict],
    by_agent_type: dict[str, dict],
) -> dict:
    """`--band` is an operator-supplied analysis threshold, never a value
    Praxion sets or ships (D1) -- counts what would have crossed it, nothing
    more."""
    would_compact = {"main": _would_compact_count([r["peak"] for r in main_rows], threshold)}
    for atype in by_agent_type:
        peaks = [r["peak"] for r in subagent_rows if r["atype"] == atype]
        would_compact[atype] = _would_compact_count(peaks, threshold)
    return {
        "threshold": threshold,
        "window_tokens": _WINDOW_TOKENS,
        "would_compact": would_compact,
    }


def compute(
    rows: list[dict], band: int | None = None, *, generated_at: str, source_root: str
) -> dict:
    """Aggregate `load()`'s rows into the `ContextBaselineReport` shape.

    Pure: no filesystem access, no clock read -- `generated_at` and
    `source_root` are supplied by the caller and echoed back unchanged, which
    is what makes this function fixture-testable without mocking either.
    """
    main_rows = [r for r in rows if r["kind"] == "main"]
    subagent_rows = [r for r in rows if r["kind"] == "subagent"]
    by_agent_type = _aggregate_by_agent_type(subagent_rows)

    report = {
        "generated_at": generated_at,
        "source_root": source_root,
        "sessions": len(main_rows),
        "subagents": len(subagent_rows),
        "main": _aggregate_main(main_rows),
        "by_agent_type": by_agent_type,
        "by_pipeline": _aggregate_by_pipeline(subagent_rows),
        "cap_outs": _aggregate_cap_outs(subagent_rows),
    }
    if band is not None:
        report["band"] = _band_counterfactual(band, main_rows, subagent_rows, by_agent_type)
    return report


# --------------------------------------------------------------------------- #
# rendering
# --------------------------------------------------------------------------- #
def render_table(report: dict) -> str:
    lines = [
        f"sessions={report['sessions']}  subagents={report['subagents']}  "
        f"source={report['source_root']}",
        "",
        "main peak p50/p90/max: "
        f"{report['main']['peak']['p50']:,}/{report['main']['peak']['p90']:,}/"
        f"{report['main']['peak']['max']:,}  first_turn p50={report['main']['first_turn']['p50']:,}",
        "",
        f"{'type':24} {'n':>4} {'first p50':>10} {'peak p50':>10} {'peak p90':>10} {'peak max':>10}",
    ]
    for atype, stats in sorted(report["by_agent_type"].items(), key=lambda kv: -kv[1]["n"]):
        lines.append(
            f"{atype:24} {stats['n']:>4} {stats['first_turn_p50']:>10,} "
            f"{stats['peak_p50']:>10,} {stats['peak_p90']:>10,} {stats['peak_max']:>10,}"
        )
    if "band" in report:
        band = report["band"]
        lines += ["", f"band threshold={band['threshold']:,} (window={band['window_tokens']:,}):"]
        for key, wc in band["would_compact"].items():
            lines.append(f"  {key:24} {wc['n']}/{wc['of']}")
    lines += directory_lines(report)
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# entry point
# --------------------------------------------------------------------------- #
def _load_directory(project_root: Path, directory: Path) -> list[dict]:
    """`load()` over one directory of the combined reading. `load()`'s globs swallow a
    permission error and return nothing, so an unreadable directory is made to raise here
    rather than read as empty; a directory that does not exist reads as empty."""
    if not directory.is_dir():
        return []
    os.listdir(directory)
    return load(project_root, transcripts_dir=directory)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Context guard: reports usage against the measured context baseline in docs/context-economy.md (analysis only, sets no threshold)."
    )
    parser.add_argument(
        "--project-root", default=None, help="Project root; defaults to git toplevel of CWD."
    )
    parser.add_argument(
        "--transcripts-dir",
        default=None,
        help="Directory holding the project's <session>.jsonl files and <session>/subagents/; "
        "defaults to the one derived from --project-root.",
    )
    parser.add_argument(
        "--band",
        type=int,
        default=None,
        help="Operator-supplied absolute-token threshold for a would-compact counterfactual.",
    )
    parser.add_argument(
        "--include-worktrees",
        action="store_true",
        help="Read the primary checkout's transcripts and those of every worktree of the "
        "repository in one call; incompatible with --transcripts-dir.",
    )
    parser.add_argument("--json", action="store_true", help="Emit the report as JSON.")
    parser.add_argument(
        "--table", action="store_true", help="Emit the report as a table (default)."
    )
    return parser


def _read(args: argparse.Namespace, project_root: Path) -> tuple[list[dict], Path, Corpus | None]:
    """The rows to measure, the directory they came from, and the combined corpus when the
    primary checkout and every worktree were read (`None` when one directory was)."""
    if args.include_worktrees:
        corpus = read_combined(
            project_root, _transcripts_dir, lambda d: _load_directory(project_root, d)
        )
        return corpus.rows, Path(corpus.source_root), corpus
    transcripts_dir = (
        Path(args.transcripts_dir) if args.transcripts_dir else _transcripts_dir(project_root)
    )
    return load(project_root, transcripts_dir=transcripts_dir), transcripts_dir, None


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.include_worktrees and args.transcripts_dir:
        parser.error("--include-worktrees cannot be combined with --transcripts-dir")

    project_root = (
        Path(args.project_root).resolve() if args.project_root else git_toplevel_from_cwd()
    )
    if project_root is None:
        print("error: not inside a git worktree and no --project-root given", file=sys.stderr)
        return 2

    try:
        rows, transcripts_dir, corpus = _read(args, project_root)
    except _WalUnreadableError as exc:
        print(f"error: wal-unreadable: {exc}", file=sys.stderr)
        return 2
    except CombinedReadingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    report = compute(
        rows,
        band=args.band,
        generated_at=datetime.now(timezone.utc).isoformat(),
        source_root=str(transcripts_dir),
    )
    if corpus is not None:
        for item in corpus.skipped:
            print(
                f"warning: skipping unreadable transcript directory {item.directory}: "
                f"{item.reason}",
                file=sys.stderr,
            )
        report = with_directories(report, corpus)

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=False))
    else:
        print(render_table(report))

    if not rows:
        # A silent "0 sessions" is the exact failure mode a measurement
        # instrument must not have -- most often `--project-root` names a
        # worktree checkout while the transcripts sit under the primary
        # checkout's own mangled directory (see the module docstring).
        searched = ", ".join(report.get("source_roots") or [str(transcripts_dir)])
        print(
            f"error: no session transcripts found under {searched} -- "
            "point --project-root at the checkout whose sessions you want to "
            "measure.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Per-slug spawn/resume tally with a budget verdict, read from the observations WAL.

The orchestrator consults this before each agent spawn -- a miscount is a silent budget
breach, so this never reports a false "0 spawns, within budget": an absent WAL, an
unrecognised slug, or a plugin-cache repo root all withhold (exit 2) rather than guess.

It is a stdlib-only reader of the observations log: it tallies a pipeline's spawns and
resumes against the Standard/Full spawn budget. Options: `--slug`, `--budget`, `--json`.
The orchestrator reads it before each spawn; the budget is explained in
`skills/software-planning/references/coordination-details.md § Spawn Budget`.
Tests: `scripts/test_spawn_count.py`

Functional core (`distinct_in_time_order`, `tally`, `classify_resume`, `verdict`) is pure
over already-parsed data; the WAL, transcript directory, and argv live in the I/O-shell/CLI
section below.

Counting model: a spawn is an `agent_id` first recorded by an `agent_start` row or by a
spawn-result `tool_use` row (`spawned_agent_id`, the `Agent` call's result); every later
`agent_start` for the same id is a resume (a SendMessage resume reuses the agent_id).
Other `agent_stop`/`tool_use` rows never contribute.

Attribution: each agent counts toward exactly one slug, its owner, decided by the first
rule that applies. (1) Its first `agent_start` lacks `slug_attribution` (a row written
before spawns were attributed by prompt): the row's `project`. (2) A spawn-result row
names it: that row's `task_slug` (the `Task slug:` the spawn's prompt stated) whichever checkout or
session kind spawned it; when the prompt stated none, by the spawning session's kind -- a
`headless` session's agent is left out of every slug; any other session's agent belongs to
the checkout it ran in (the row's `checkout`, else its `project`), except that a checkout
other than the root bearing the root's own name is left out too, so a stray directory named
after the pipeline never charges it. (3) At read time, its own transcript's first user
message (skipped under `--no-context`): the slug that message states, or the start row's
`project` when it states none. (4) Otherwise it is unattributed, and counts toward no slug.
A transcript is evidence only for as long as it exists; nothing is written back. A resume
follows its spawn's owner. A slug is seen when some row's `project` names it or
some agent's owner is it; a resume's message, an unattributed spawn or a left-out one makes
none seen through its owner. An agent left out is listed under the conditional `left_out` key with its
reason, checkout and project, is never pending and is never charged. A session kind is the
spawn row's `session_kind`. An unattributed spawn is listed under the conditional
`unattributed` key.

Each resume is classified against the resuming agent's own subagent transcript (globbed
on the session UUID, since this CLI is never handed the hashed project-dir name Claude
Code uses): `heavy` when the last assistant turn at/before the resume timestamp carries
`input_tokens + cache_read_input_tokens + cache_creation_input_tokens` at or above
`--heavy-context` (default 250,000), `light` below it, `unsized` when unknown.

Reach: the rows are every checkout's, not one log's -- the main working tree and every
linked worktree that still exists (`git worktree list`), each with all of its archives. A
row copied into a second log by merge-in is one event (equal field for field) and is read
once. Rows are ordered by recorded time before counting, so the first start is the spawn
whatever order the logs delivered it in; a row with no readable time keeps its read order
after the dated ones. A merged and removed worktree is reached through the main log it
was merged into.

Loop iterations: an attributed agent that the task's iteration ledger
(`.ai-work/<slug>/ITERATION_LEDGER.jsonl`, in any checkout) records under a request id is an iteration of the
step loop, not a spawn: it is listed under the conditional `iterations` key and left out of
`charged`; `spawns` still counts it. An agent the ledger has not recorded yet, a record with no
request id and a line the ledger reader rejects leave the agent charged. The ledger is read
from every checkout, so a worktree pipeline counted from the main checkout is not
over-charged.

Budget verdict: `charged` is every attributed spawn that is not an iteration (definite) plus
every heavy resume; unsized resumes, every unattributed spawn in the log and each resume of
one form the pending pool, each of which could still turn out to be charged to this slug. `within`
needs `charged + unsized + pending unattributed <= budget`; `over` is `charged > budget`;
`indeterminate` is the remainder; `no-budget` when `--budget` is omitted. Exit 0 for
within/indeterminate/no-budget, 1 for over, 2 for withheld (`wal-absent`, `slug-unseen`,
`plugin-cache-root`, `wal-unreadable`, `wal-gap`, `checkouts-unlisted`). A log that cannot
be used withholds the whole tally -- an unrelated worktree's included -- and names every
path at fault: `wal-unreadable` (a segment that cannot be read), `wal-gap` (an archive
missing between present ones, history lost) and `checkouts-unlisted` (git could not list
the checkouts). Clear it by fixing the named path or removing the stale worktree.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import namedtuple
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, Union

from _repo_root import is_plugin_cache_path, resolve_repo_root
from _script_cli import configure_logging
from iteration_ledger import read_ledger

SCRIPT_DIR = Path(__file__).resolve().parent

# hooks/_observation_log is a sibling package to this file's own scripts/
# directory -- both live one level under the repo root.
sys.path.insert(0, str(SCRIPT_DIR.parent / "hooks"))
from _hook_utils import stated_task_slug  # noqa: E402 (after sys.path injection)
from _observation_log import checkouts, reader  # noqa: E402 (after sys.path injection)

# Default resume-classification boundary (input + cache-read + cache-creation tokens).
HEAVY_CONTEXT_DEFAULT = 250_000

# Where an agent's own transcript lives under `<projects_dir>/*/<session_id>/`: directly
# under `subagents/`, or under a Workflow run's directory beneath it.
_TRANSCRIPT_LAYOUTS = ("subagents", "subagents/workflows/*")


# -- Pure core ------------------------------------------------------------------------


@dataclass(frozen=True)
class Resume:
    """One later `agent_start` row for an already-spawned agent_id.

    `session_id` defaults to "" so a Resume can be constructed without knowing about
    transcript lookup -- `tally()` fills it from the raw row; `resolve_resume_context`
    (I/O shell) is the only consumer.
    """

    at: str
    context_tokens: int | None
    session_id: str = ""


@dataclass(frozen=True)
class Owned:
    """The agent counts toward this slug."""

    slug: str


@dataclass(frozen=True)
class Unattributed:
    """No rule has attributed the agent yet: pending for every slug."""


@dataclass(frozen=True)
class LeftOut:
    """The agent belongs to no slug and is not pending; `reason` says why."""

    reason: str


Owner = Union[Owned, Unattributed, LeftOut]  # noqa: UP007 -- runtime value, 3.9 floor

UNATTRIBUTED = Unattributed()

# How the spawning session was started; the log's raw string is parsed once, at the boundary.
SessionKind = Literal["headless", "interactive", "unknown"]

HEADLESS_LEFT_OUT = "spawned by a headless session without a task slug"
STRAY_CHECKOUT_LEFT_OUT = "spawned without a task slug in another checkout bearing the root's name"


@dataclass(frozen=True)
class SpawnOrigin:
    """Where and how a spawn was made, as its result row shows it; `checkout` is None when not shown."""

    kind: SessionKind
    checkout: Path | None
    project: str


@dataclass(frozen=True)
class AgentTally:
    """One agent_id's spawn plus every later resume, in WAL order.

    `session_id` and `project` come from the spawn's first record; `checkout` is the one
    its result row names ("" when the row predates that key or no result row arrived).
    """

    agent_id: str
    agent_type: str
    spawned_at: str
    resumes: tuple[Resume, ...]
    owner: Owner = UNATTRIBUTED
    session_id: str = ""
    project: str = ""
    checkout: str = ""


@dataclass(frozen=True)
class Verdict:
    """The budget-relevant summary of a set of tallies at a given threshold/budget."""

    label: str  # "within" | "over" | "indeterminate" | "no-budget"
    spawns: int
    charged: int
    resumes_light: int
    resumes_heavy: int
    resumes_unsized: int
    budget: int | None


def distinct_in_time_order(rows: list[dict]) -> list[dict]:
    """`rows` with each event once (first read wins), oldest recorded time first.

    Two rows are one event exactly when `row_identity` agrees, so a row merge-in copied
    into a second log counts once. The sort is stable and a row with no readable time
    answers `UNTIMED`, so such rows follow the dated ones in the order they were read.
    """
    seen: set[str] = set()
    distinct = []
    for row in rows:
        identity = reader.row_identity(row)
        if identity not in seen:
            seen.add(identity)
            distinct.append(row)
    return sorted(distinct, key=reader.row_time)


def tally(rows: list[dict], root: Path | None = None) -> tuple[AgentTally, ...]:
    """Group the rows naming a spawned agent by `agent_id`, in order of first record.

    The first `agent_start` is the spawn and every later one a resume; a spawn-result
    `tool_use` row also witnesses the spawn, so an agent whose start was never delivered
    still counts once. Ignores every other row. Deliberately does not filter by slug --
    scoping to the owner is the I/O shell's job, upstream. `root` is the resolved
    repository root the tally runs from; without it no checkout is read as a stray.
    """
    order: dict[str, None] = {}
    starts: dict[str, list[dict]] = {}
    results: dict[str, dict] = {}

    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get("event_type") == "agent_start":
            agent_id = row.get("agent_id")
            if agent_id:
                order.setdefault(agent_id)
                starts.setdefault(agent_id, []).append(row)
        elif row.get("event_type") == "tool_use":
            agent_id = row.get("spawned_agent_id")
            if agent_id and isinstance(agent_id, str):
                order.setdefault(agent_id)
                results.setdefault(agent_id, row)

    return tuple(
        _agent_tally(agent_id, starts.get(agent_id, []), results.get(agent_id), root)
        for agent_id in order
    )


def _agent_tally(
    agent_id: str, starts: list[dict], result: dict | None, root: Path | None
) -> AgentTally:
    spawn_row = starts[0] if starts else (result or {})
    return AgentTally(
        agent_id=agent_id,
        agent_type=str(spawn_row.get("agent_type" if starts else "spawned_agent_type") or ""),
        spawned_at=str(spawn_row.get("timestamp") or ""),
        resumes=tuple(
            Resume(
                at=str(row.get("timestamp") or ""),
                context_tokens=None,
                session_id=str(row.get("session_id") or ""),
            )
            for row in starts[1:]
        ),
        owner=_row_owner(starts[0] if starts else None, result, root),
        session_id=str(spawn_row.get("session_id") or ""),
        project=str(spawn_row.get("project") or ""),
        checkout=_logged_checkout(result),
    )


def _logged_checkout(result: dict | None) -> str:
    """The checkout a spawn-result row names, "" when there is no such row or key."""
    checkout = (result or {}).get("checkout")
    return checkout if isinstance(checkout, str) else ""


def _row_owner(first_start: dict | None, result: dict | None, root: Path | None) -> Owner:
    """The owner the logged rows give an agent: `UNATTRIBUTED` when they give none."""
    if first_start is not None and not first_start.get("slug_attribution"):
        return _owned_by(first_start.get("project"))
    if result is None:
        return UNATTRIBUTED
    stated = result.get("task_slug")
    if stated and isinstance(stated, str):
        return Owned(stated)
    return slugless_owner(_spawn_origin(result), root)


def _owned_by(name: object) -> Owner:
    return Owned(name) if name and isinstance(name, str) else UNATTRIBUTED


def _spawn_origin(result: dict) -> SpawnOrigin:
    """Parse a spawn-result row's session kind, checkout and project; anything unreadable is absent."""
    checkout = result.get("checkout")
    project = result.get("project")
    return SpawnOrigin(
        kind=_session_kind(result.get("session_kind")),
        checkout=Path(checkout) if checkout and isinstance(checkout, str) else None,
        project=project if isinstance(project, str) else "",
    )


def _session_kind(raw: object) -> SessionKind:
    """A row's `session_kind`; anything but the two known kinds reads as `unknown`."""
    if raw == "headless":
        return "headless"
    if raw == "interactive":
        return "interactive"
    return "unknown"


def slugless_owner(origin: SpawnOrigin, root: Path | None) -> Owner:
    """The owner of a spawn whose prompt stated no slug, from how and where it was spawned.

    `root` is the resolved repository root the tally runs from; without it no checkout is
    read as a stray.
    """
    if origin.kind == "headless":
        return LeftOut(HEADLESS_LEFT_OUT)
    if origin.checkout is None:
        return _owned_by(origin.project)
    if root is not None and origin.checkout != root and origin.checkout.name == root.name:
        return LeftOut(STRAY_CHECKOUT_LEFT_OUT)
    return _owned_by(origin.checkout.name)


def seen_slugs(rows: list[dict], tallies: tuple[AgentTally, ...]) -> set[str]:
    """Every slug the log can speak for: any row's `project`, plus every agent's owner."""
    projects = {row["project"] for row in rows if isinstance(row, dict) and row.get("project")}
    return projects | {t.owner.slug for t in tallies if isinstance(t.owner, Owned)}


def classify_resume(context_tokens: int | None, threshold: int) -> str:
    """`heavy` at or above `threshold`, `light` below it, `unsized` when unknown."""
    if context_tokens is None:
        return "unsized"
    return "heavy" if context_tokens >= threshold else "light"


def verdict(
    tallies: tuple[AgentTally, ...],
    budget: int | None,
    threshold: int,
    pending_spawns: int = 0,
    iterations: frozenset[str] = frozenset(),
) -> Verdict:
    """Compute the budget verdict for `tallies` at `threshold` against `budget`.

    `pending_spawns` counts every item not yet attributed to any slug (an unattributed spawn
    and each resume of one): each could still turn out to belong to these `tallies`, so it
    holds the verdict like an unsized resume. The agents named in `iterations` are not spawns
    to charge; their heavy resumes still are.
    """
    classifications = [
        classify_resume(resume.context_tokens, threshold)
        for agent_tally in tallies
        for resume in agent_tally.resumes
    ]
    resumes_light = classifications.count("light")
    resumes_heavy = classifications.count("heavy")
    resumes_unsized = classifications.count("unsized")

    # Every attributed spawn is definite; an unsized resume or an unattributed spawn is not.
    in_loop = sum(1 for t in tallies if t.agent_id in iterations)
    charged = len(tallies) - in_loop + resumes_heavy
    if budget is None:
        label = "no-budget"
    elif charged > budget:
        label = "over"
    elif charged + resumes_unsized + pending_spawns > budget:
        label = "indeterminate"
    else:
        label = "within"

    return Verdict(
        label=label,
        spawns=len(tallies),
        charged=charged,
        resumes_light=resumes_light,
        resumes_heavy=resumes_heavy,
        resumes_unsized=resumes_unsized,
        budget=budget,
    )


# -- I/O shell ---------------------------------------------------------------------------


class _WalWithheldError(Exception):
    """The log cannot be counted completely; `faults` are `(reason, message)` pairs.

    Counting spawns over a partial log would under-report the budget, so every log
    that cannot be used is named, one pair per reason, and the caller withholds.
    """

    def __init__(self, faults: tuple[tuple[str, str], ...]) -> None:
        super().__init__("; ".join(f"{reason}: {message}" for reason, message in faults))
        self.faults = faults


# `(segments, rows, malformed, unreadable, gaps)` for one checkout's state directory:
# `rows` as stored (never upcast, which is what `row_identity` needs), `unreadable` the
# `<path>: <error>` of each segment that could not be read, `gaps` the archive paths
# missing between present ones.
_CheckoutRead = namedtuple("_CheckoutRead", ("segments", "rows", "malformed", "unreadable", "gaps"))


def _read_checkout(state_dir: Path) -> _CheckoutRead:
    """Every segment of the log in `state_dir`, archives first, with what could not be read."""
    listing = reader.segment_listing(state_dir, archives=True)
    segments, rows, unreadable, malformed = [], [], [], 0
    for path in listing.segments:
        raw = reader.read_raw_segment(path)
        if raw.error is not None:
            unreadable.append(f"{path}: {raw.error}")
            continue
        segments.append(path)
        rows.extend(row for _, row in raw.entries)
        malformed += len(raw.malformed_lines)
    return _CheckoutRead(segments, rows, malformed, unreadable, [str(p) for p in listing.missing])


def _read_wal_rows(repo_root: Path) -> tuple[list[Path], list[dict], int]:
    """Read every log of the repository: each checkout's archives, then its active log.

    Returns (segments_that_were_read, rows, rows_skipped), the rows distinct and in
    recorded-time order. A checkout with no log contributes nothing -- withholding on a
    wholly absent WAL is the caller's job. A malformed or non-dict line is skipped and
    counted, never a reason to zero the run. Anything that would make the count partial
    raises `_WalWithheldError` naming every path at fault: a segment that exists but
    cannot be read, an archive missing between present ones, or a failed listing of the
    checkouts (a failed listing is never an empty repository).
    """
    listing = checkouts.repository_checkouts(repo_root)
    if listing.error is not None:
        raise _WalWithheldError((("checkouts-unlisted", listing.error),))
    reads = [_read_checkout(checkout.state_dir) for checkout in listing.checkouts]
    unreadable = [fault for read in reads for fault in read.unreadable]
    gaps = [path for read in reads for path in read.gaps]
    faults = []
    if unreadable:
        faults.append(("wal-unreadable", "; ".join(unreadable)))
    if gaps:
        faults.append(("wal-gap", "missing archive between present ones: " + ", ".join(gaps)))
    if faults:
        raise _WalWithheldError(tuple(faults))
    rows = distinct_in_time_order([row for read in reads for row in read.rows])
    return (
        [path for read in reads for path in read.segments],
        rows,
        sum(read.malformed for read in reads),
    )


def _find_agent_transcript(projects_dir: Path, session_id: str, agent_id: str) -> Path | None:
    """The agent's own transcript, or None.

    Globs `<projects_dir>/*/<session_id>/<layout>/agent-<agent_id>.jsonl` -- the leading
    project-dir component is unknown here (only the session UUID is).
    """
    if not session_id:
        return None
    try:
        for layout in _TRANSCRIPT_LAYOUTS:
            matches = sorted(projects_dir.glob(f"*/{session_id}/{layout}/agent-{agent_id}.jsonl"))
            if matches:
                return matches[0]
    except OSError:
        return None
    return None


def _lookup_transcript_context(
    projects_dir: Path, session_id: str, agent_id: str, before_ts: str
) -> int | None:
    """Token size at the last assistant turn at/before `before_ts`, or None."""
    transcript = _find_agent_transcript(projects_dir, session_id, agent_id)
    if transcript is None:
        return None
    try:
        lines = transcript.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None

    best_ts, best_usage = "", None
    for line in lines:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        if row.get("type") != "assistant" or row.get("agentId") != agent_id:
            continue
        ts = str(row.get("timestamp") or "")
        if before_ts and ts > before_ts:
            continue
        if ts >= best_ts:
            best_ts = ts
            best_usage = row.get("message", {}).get("usage", {})
    if best_usage is None:
        return None
    return (
        int(best_usage.get("input_tokens", 0) or 0)
        + int(best_usage.get("cache_read_input_tokens", 0) or 0)
        + int(best_usage.get("cache_creation_input_tokens", 0) or 0)
    )


def resolve_resume_context(agent_tally: AgentTally, projects_dir: Path) -> AgentTally:
    """Return a new AgentTally with every Resume's context_tokens filled in."""
    resolved = tuple(
        replace(
            resume,
            context_tokens=_lookup_transcript_context(
                projects_dir, resume.session_id, agent_tally.agent_id, resume.at
            ),
        )
        for resume in agent_tally.resumes
    )
    return replace(agent_tally, resumes=resolved)


def _message_text(row: dict) -> str | None:
    """The text of a transcript `user` row: a plain string, or its text blocks joined."""
    message = row.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        blocks = [
            block["text"]
            for block in content
            if isinstance(block, dict) and isinstance(block.get("text"), str)
        ]
        return "\n".join(blocks) if blocks else None
    return None


def _first_user_text(transcript: Path) -> str | None:
    """The text of the transcript's first `user` message, or None when unreadable or not text."""
    try:
        with transcript.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(row, dict) and row.get("type") == "user":
                    return _message_text(row)
    except (OSError, UnicodeDecodeError):
        return None
    return None


def resolve_owner(agent_tally: AgentTally, projects_dir: Path) -> AgentTally:
    """Attribute an unattributed agent from its own transcript; leave an attributed one alone.

    The owner is the slug the transcript's first user message states, else the spawn's
    `project`. No readable prompt leaves the agent unattributed.
    """
    if agent_tally.owner != UNATTRIBUTED:
        return agent_tally
    transcript = _find_agent_transcript(projects_dir, agent_tally.session_id, agent_tally.agent_id)
    if transcript is None:
        return agent_tally
    prompt = _first_user_text(transcript)
    if prompt is None:
        return agent_tally
    return replace(agent_tally, owner=_owned_by(stated_task_slug(prompt) or agent_tally.project))


def _ledger_requests(roots: Iterable[Path], slug: str) -> dict[str, str]:
    """`agent_id -> request` for each record of the task's ledger that carries a request.

    The ledger lives in the checkout the pipeline runs in, which need not be the one the
    count runs from, so every checkout's ledger for the slug is read. A line the ledger
    reader rejects is a finding there and is ignored here, so its agent stays charged: the
    conservative direction.
    """
    requests: dict[str, str] = {}
    for root in roots:
        records = read_ledger(root / ".ai-work" / slug).records
        requests.update({r.agent_id: r.request for r in records if r.request is not None})
    return requests


def _source_label(path: Path, repo_root: Path) -> str:
    """`path` relative to `repo_root` when it lies under it, absolute otherwise."""
    try:
        return str(path.relative_to(repo_root))
    except ValueError:
        return str(path)


def _build_envelope(
    slug: str,
    sources: list[Path],
    repo_root: Path,
    rows_skipped: int,
    tallies: tuple[AgentTally, ...],
    result: Verdict,
    threshold: int,
    unattributed: tuple[AgentTally, ...] = (),
    iterations: dict[str, str] | None = None,
    left_out: tuple[AgentTally, ...] = (),
) -> dict:
    by_agent_type: dict[str, int] = {}
    agents: list[dict] = []
    for agent_tally in tallies:
        by_agent_type[agent_tally.agent_type] = by_agent_type.get(agent_tally.agent_type, 0) + 1
        agents.append(
            {
                "agent_id": agent_tally.agent_id,
                "agent_type": agent_tally.agent_type,
                "spawned_at": agent_tally.spawned_at,
                "resumes": [
                    {
                        "at": resume.at,
                        "context_tokens": resume.context_tokens,
                        "class": classify_resume(resume.context_tokens, threshold),
                    }
                    for resume in agent_tally.resumes
                ],
            }
        )

    envelope = {
        "slug": slug,
        "sources": [_source_label(p, repo_root) for p in sources],
        "rows_skipped": rows_skipped,
        "spawns": result.spawns,
        "resumes": {
            "light": result.resumes_light,
            "heavy": result.resumes_heavy,
            "unsized": result.resumes_unsized,
        },
        "charged": result.charged,
        "budget": result.budget,
        "verdict": result.label,
        "by_agent_type": by_agent_type,
        "agents": agents,
    }
    # Only present when non-empty, so a log of rows written before attribution reports
    # byte-for-byte what it always did.
    if unattributed:
        envelope["unattributed"] = [
            {
                "agent_id": t.agent_id,
                "agent_type": t.agent_type,
                "spawned_at": t.spawned_at,
            }
            for t in unattributed
        ]
    if left_out:  # likewise, so a log with no left-out agent reports what it always did
        envelope["left_out"] = [
            {
                "agent_id": t.agent_id,
                "agent_type": t.agent_type,
                "reason": t.owner.reason,
                "checkout": t.checkout,
                "project": t.project,
            }
            for t in left_out
            if isinstance(t.owner, LeftOut)
        ]
    if iterations:  # likewise, so a task with no loop agent reports what it always did
        envelope["iterations"] = [
            {
                "agent_id": t.agent_id,
                "agent_type": t.agent_type,
                "spawned_at": t.spawned_at,
                "request": iterations[t.agent_id],
            }
            for t in tallies
            if t.agent_id in iterations
        ]
    return envelope


def _format_human(envelope: dict) -> str:
    lines = [
        f"spawn_count: slug={envelope['slug']!r} verdict={envelope['verdict']}",
        f"  spawns={envelope['spawns']} charged={envelope['charged']} budget={envelope['budget']}",
        f"  resumes: light={envelope['resumes']['light']} "
        f"heavy={envelope['resumes']['heavy']} unsized={envelope['resumes']['unsized']}",
        f"  sources={envelope['sources']} rows_skipped={envelope['rows_skipped']}",
    ]
    if "unattributed" in envelope:
        lines.append(f"  unattributed={len(envelope['unattributed'])}")
    if "left_out" in envelope:
        lines.append(f"  left_out={len(envelope['left_out'])}")
    if "iterations" in envelope:
        lines.append(f"  iterations={len(envelope['iterations'])}")
    return "\n".join(lines)


def _fail(reason: str, message: str) -> None:
    print(f"{reason}: {message}", file=sys.stderr)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="spawn_count",
        description=(
            "Count agent spawns/resumes for a pipeline slug from the observations WAL "
            "and report a budget verdict -- consult before each spawn."
        ),
    )
    parser.add_argument(
        "--slug", required=True, help="Pipeline slug: the `Task slug:` a spawn's prompt states."
    )
    parser.add_argument("--repo-root", default=None, help="Default: discovered via git.")
    parser.add_argument("--budget", type=int, default=None, help="Spawn budget; omit to skip.")
    parser.add_argument("--heavy-context", type=int, default=HEAVY_CONTEXT_DEFAULT)
    parser.add_argument("--projects-dir", default=None, help="Default: ~/.claude/projects.")
    parser.add_argument("--no-context", action="store_true", help="Every resume reads unsized.")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args(argv)


def _projects_dir(args: argparse.Namespace) -> Path | None:
    """Where transcripts are read from; None when `--no-context` says to read none."""
    if args.no_context:
        return None
    return Path(args.projects_dir) if args.projects_dir else Path.home() / ".claude" / "projects"


def _unseen_message(slug: str, seen: set[str]) -> str:
    return (
        f"slug {slug!r} not seen in the WAL. Slugs seen: {', '.join(sorted(seen)) or '(none)'}. "
        "A slug is seen when some row's project names it or some spawn's prompt states it "
        "(`Task slug: <slug>`); a resume's message and a spawn of unknown attribution never "
        "make one seen."
    )


def _run(args: argparse.Namespace) -> int:
    repo_root = resolve_repo_root(args.repo_root, script_dir=SCRIPT_DIR)
    if is_plugin_cache_path(repo_root):
        _fail("plugin-cache-root", f"refusing to operate on a plugin-cache path: {repo_root}")
        return 2
    try:
        sources, all_rows, rows_skipped = _read_wal_rows(repo_root)
    except _WalWithheldError as exc:
        for reason, message in exc.faults:
            _fail(reason, message)
        return 2
    if not sources:
        _fail("wal-absent", f"no observation log found under {repo_root} (checked .ai-state/).")
        return 2
    all_tallies = tally(all_rows, repo_root.resolve())
    projects_dir = _projects_dir(args)
    if projects_dir is not None:
        all_tallies = tuple(resolve_owner(t, projects_dir) for t in all_tallies)
    seen = seen_slugs(all_rows, all_tallies)
    if args.slug not in seen:
        _fail("slug-unseen", _unseen_message(args.slug, seen))
        return 2

    tallies = tuple(t for t in all_tallies if t.owner == Owned(args.slug))
    unattributed = tuple(t for t in all_tallies if t.owner == UNATTRIBUTED)
    left_out = tuple(t for t in all_tallies if isinstance(t.owner, LeftOut))
    if projects_dir is not None:
        tallies = tuple(resolve_resume_context(t, projects_dir) for t in tallies)
    # Each unattributed spawn, and each resume of one, could still be charged to this slug.
    pending = sum(1 + len(t.resumes) for t in unattributed)
    checkout_roots = [c.root for c in checkouts.repository_checkouts(repo_root).checkouts]
    requests = _ledger_requests(checkout_roots, args.slug)
    in_loop = {t.agent_id: requests[t.agent_id] for t in tallies if t.agent_id in requests}
    result = verdict(tallies, args.budget, args.heavy_context, pending, frozenset(in_loop))
    envelope = _build_envelope(
        args.slug,
        sources,
        repo_root,
        rows_skipped,
        tallies,
        result,
        args.heavy_context,
        unattributed,
        in_loop,
        left_out,
    )
    print(json.dumps(envelope, indent=2) if args.json else _format_human(envelope))
    return 1 if result.label == "over" else 0


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    configure_logging(args.verbose)
    try:
        code = _run(args)
    except Exception as exc:  # noqa: BLE001 -- withhold rather than guess on any failure
        _fail("error", str(exc))
        sys.exit(2)
    sys.exit(code)


if __name__ == "__main__":
    main()

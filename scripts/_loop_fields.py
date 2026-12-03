"""The loop fields a plan step declares, and the check one of them carries.

A plan step may declare a completion check: the command that proves it, and the
counts the step's own recorded `Result:` line must show. This module owns the
grammar of that line and the judging of a check against a recorded result; it
reads text only and never runs a declared command. The fields a plan or `WIP.md` declares for
the step loop are `Check:`, `Iterations:` and `Attempts:`, one parser each.

Normative grammar of the `Check:` line -- one logical line in the step block,
at column 0 or as a list item, the label optionally bold (`**Check**:` or
`**Check:**`). A line inside a code fence is never a `Check:` line.

    Check: `<command>` expects <key><op><count> [<key><op><count> ...]

with `<key>` one of `pass fail skip pending`, `<op>` one of `=` (exactly) or
`>=` (at least), and `<count>` a decimal integer. For example:

    **Check**: `uv run pytest tests/test_widget.py -q` expects pass>=4 fail=0 pending=2

`parse_check_field` enforces every invariant: `pass` and `fail` are both
present (a run of zero tests cannot meet a check); each key appears at most
once; the command is non-empty and holds no backtick; no unknown key and no
token trails the expectations. This is stricter than the `Result:` line on
purpose: a typo in a plan must read as unreadable, never as met. A step block
holding two `Check:` lines is unreadable ("declared twice").

Only the keys a check declares are judged. `pending` is read from the raw text
of the `Result:` line, because the shared result parser does not know that key;
absent means 0.

Normative grammar of the `Iterations:` line -- one logical line in the step block,
at column 0 or as a list item, the label optionally bold and case-insensitive,
outside code fences:

    Iterations: <n>

with `<n>` a whole number of at least 1. A step that declares it is a goal step
whose budget is `<n>` iterations; a step that does not is bound by the attempt
cap. A value that is not such a number, or a step holding two `Iterations:`
lines, reads as unreadable, never as a default.

Normative grammar of the `Attempts:` line -- a self-naming sub-bullet, never a
checkbox, one line outside code fences, anywhere in `WIP.md`:

    - Attempts: Step <id> count=<n> [request=<id>] [[BLOCKED] replan: <text>]

with `<n>` a decimal integer of at least 1 and `<id>` a request id of lowercase
letters, digits and hyphens. Two lines for one step keep the highest count and
its replan text, whatever the order of the lines. A line that names its step but
breaks the grammar is unreadable for that step; a line under the label that names no step
(`step 3 count=2`, `3 count=2`) belongs to none, so it is listed apart as unnamed.

A line without `request=` always reads as an `Attempt`, so a `WIP.md` written
without the step-loop driver reads as it always did. A line naming a request the
iteration ledger has no record of is an `OutstandingAttempt`: the attempt was
started and has not ended. WIP records what was started and the ledger what
ended, so "in flight" is their difference and no flag is ever rewritten. An
outstanding attempt carries no replan text; such a line is unreadable.

Entry points: `parse_check_field` reads one `Check:` line and `parse_step_checks` the
`Check:` line of each step in a plan. The expectations of a `Check:` line may come in
any order. A `Check:` line that breaks the grammar is an `UnreadableCheck` naming why,
never a guessed check. `evaluate_check` judges a check and
returns `Met`, `Unmet` or `NoResult`. `parse_attempts` reads the `Attempts:` lines of a
`WIP.md` and `ATTEMPT_CAP` is the number of fresh attempts a step has before a person
decides; the orchestrator writes an `Attempts:` line ahead of each fresh spawn.
`latest_result` is the one reader of a step's latest `Result:` line, shared by
`evaluate_check` and the iteration ledger. Stdlib-only and 3.9-safe, read by the reconciler
and by `_step_verdict.py`.
Tests: `scripts/test_loop_fields.py`, `scripts/test_loop_attempts.py`
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Union

from _step_schema import STEP_ID_RE, Counts, NoRun, split_step_blocks

# The one-line grammar the prose sites quote; the docstring above is normative.
CHECK_GRAMMAR_LINE = "Check: `<command>` expects <key><op><count> [<key><op><count> ...]"

CHECK_KEYS = ("pass", "fail", "skip", "pending")
_REQUIRED_KEYS = ("pass", "fail")

_CHECK_LINE_RE = re.compile(r"^\s*(?:[-*+]\s+)?\*{0,2}Check\*{0,2}\s*:\s*\*{0,2}\s*(?P<value>.*)$")
_EXPECTS_RE = re.compile(r"^\s+expects(?:\s+(?P<rest>.*))?$")
_EXPECTATION_RE = re.compile(r"^(?P<key>[a-z]+)(?P<op>>=|=)(?P<count>[0-9]+)$")
_PENDING_TOKEN_RE = re.compile(r"(?:^|\s)pending=(?P<value>\S*)")
_DRIVER_RUN_RE = re.compile(r"(?:^|\s)by=step-loop(?:\s|$)")
_CODE_FENCE_RE = re.compile(r"^[ \t]{0,3}(```|~~~)")
_STEP_ID_CORE = STEP_ID_RE.pattern.strip("^$")


@dataclass(frozen=True)
class Expectation:
    """One `<key><op><count>` token; `op` is `=` or `>=`."""

    key: str
    op: str
    count: int


@dataclass(frozen=True)
class Check:
    """A readable check: the command and each expectation as distinct parts."""

    command: str
    expectations: tuple[Expectation, ...]


@dataclass(frozen=True)
class UnreadableCheck:
    """A `Check:` line that breaks the grammar, naming why and quoting the line."""

    reason: str
    line: str


CheckLine = Union[Check, UnreadableCheck]  # noqa: UP007 -- runtime value, 3.9 floor


class _UnreadableError(Exception):
    """A `Check:` line broke the grammar; the message is the reason."""


def parse_check_field(line: str) -> CheckLine | None:
    """One line -> a `Check`, an `UnreadableCheck`, or None when it is no `Check:` line."""
    match = _CHECK_LINE_RE.match(line)
    if match is None:
        return None
    try:
        command, rest = _split_command(match["value"].strip())
        return Check(command, _parse_expectations(rest))
    except _UnreadableError as unreadable:
        return UnreadableCheck(str(unreadable), line.strip())


def _split_command(value: str) -> tuple[str, str]:
    close = value.find("`", 1)
    if not value.startswith("`") or close == -1:
        raise _UnreadableError("the command must be wrapped in backticks")
    command = value[1:close].strip()
    if not command:
        raise _UnreadableError("the command is empty")
    after = value[close + 1 :]
    expects = _EXPECTS_RE.match(after)
    if expects is None:
        raise _UnreadableError(
            "the command contains a backtick" if "`" in after else "`expects` must follow it"
        )
    return command, expects["rest"] or ""


def _parse_expectations(rest: str) -> tuple[Expectation, ...]:
    seen: dict[str, Expectation] = {}
    for token in rest.split():
        match = _EXPECTATION_RE.match(token)
        if match is None:
            raise _UnreadableError(f"unreadable expectation: {token!r}")
        key = match["key"]
        if key not in CHECK_KEYS:
            raise _UnreadableError(f"unknown key: {key}")
        if key in seen:
            raise _UnreadableError(f"key declared twice: {key}")
        seen[key] = Expectation(key, match["op"], int(match["count"]))
    missing = [key for key in _REQUIRED_KEYS if key not in seen]
    if missing:
        raise _UnreadableError(f"missing required key(s): {', '.join(missing)}")
    return tuple(seen.values())


def parse_step_checks(plan_text: str) -> dict[str, CheckLine]:
    """Map each `"Step <id>"` that declares a check to it; a step with no line has no entry.

    Reads each step block of the plan outside code fences. A step holding two
    `Check:` lines reads as `UnreadableCheck("declared twice")`.
    """
    declared: dict[str, list[str]] = {}
    for block in split_step_blocks(plan_text):
        found = [line for line in _unfenced_lines(block.text) if _CHECK_LINE_RE.match(line)]
        if found and block.step is not None:
            declared.setdefault(block.step, []).extend(found)
    return {step: _read_declared(lines) for step, lines in declared.items()}


def _read_declared(lines: list[str]) -> CheckLine:
    if len(lines) > 1:
        return UnreadableCheck("declared twice", lines[0].strip())
    reading = parse_check_field(lines[0])
    assert reading is not None  # the line matched the label pattern
    return reading


def _unfenced_lines(text: str) -> list[str]:
    """The lines of `text` outside a ``` or ~~~ code fence (the fence lines excluded)."""
    kept: list[str] = []
    fence: str | None = None
    for line in text.splitlines():
        marker = _CODE_FENCE_RE.match(line)
        if marker:
            fence = None if fence == marker.group(1) else (fence or marker.group(1))
        elif fence is None:
            kept.append(line)
    return kept


@dataclass(frozen=True)
class UnmetExpectation:
    key: str
    op: str
    expected: int
    observed: int

    def render(self) -> str:
        return f"{self.key}=: expected {self.op}{self.expected}, observed {self.observed}"


@dataclass(frozen=True)
class Met:
    """Every declared expectation holds; `by_step_loop` says the driver ran the deciding line."""

    by_step_loop: bool = False


@dataclass(frozen=True)
class Unmet:
    """At least one declared expectation fails; `unmet` lists each in declared order."""

    unmet: tuple[UnmetExpectation, ...]
    by_step_loop: bool = False


@dataclass(frozen=True)
class NoResult:
    """No countable result speaks for the step; `reason` says why."""

    reason: str


CheckOutcome = Union[Met, Unmet, NoResult]  # noqa: UP007 -- runtime value, 3.9 floor


def evaluate_check(check: Check, step: str, test_results_text: str) -> CheckOutcome:
    """Judge `check` against the latest `Result:` line in `step`'s own results blocks.

    Only the step's own blocks count: a result recorded for another step, a
    file-wide fallback or no line at all is never `Met`, and neither is a latest
    line that is `Result: none`, which supersedes an earlier count line. A
    malformed line is not a result and is passed over (see `latest_result`).
    """
    label = step if step.startswith("Step") else f"Step {step}"
    latest = latest_result(label, test_results_text)
    if latest is None:
        return NoResult(f"no Result: recorded for {label}")
    counts, raw_line = latest
    if isinstance(counts, NoRun):
        return NoResult(f"the latest Result: recorded for {label} records no run")
    observed = {
        "pass": counts.passed,
        "fail": counts.failed,
        "skip": counts.skipped,
        "pending": _observed_pending(raw_line),
    }
    unmet = []
    for item in check.expectations:
        value = observed[item.key]
        if value is None:
            return NoResult(f"pending= on the Result: line recorded for {label} is not a count")
        if not (value >= item.count if item.op == ">=" else value == item.count):
            unmet.append(UnmetExpectation(item.key, item.op, item.count, value))
    by_step_loop = _DRIVER_RUN_RE.search(raw_line) is not None
    return Unmet(tuple(unmet), by_step_loop) if unmet else Met(by_step_loop)


def latest_result(label: str, results_text: str) -> tuple[Counts | NoRun, str] | None:
    """The step's own latest well-formed `Result:` line, with its text as written.

    The one reader behind the check judgment and the iteration ledger, so both
    mean the same line. It looks across all the step's blocks and takes the last
    count line or declared no-run; a malformed line is passed over, since neither
    reader can act on one.
    """
    latest: tuple[int, Counts | NoRun, str] | None = None
    for block in split_step_blocks(results_text):
        if block.step != label:
            continue
        lines = block.text.splitlines()
        for number, parsed in block.results:
            if isinstance(parsed, (Counts, NoRun)) and (latest is None or number > latest[0]):
                latest = (number, parsed, lines[number - block.first_line])
    return None if latest is None else (latest[1], latest[2])


def _observed_pending(raw_line: str) -> int | None:
    """The `pending=` count on a raw `Result:` line: 0 when absent, None when unreadable."""
    values = [match["value"] for match in _PENDING_TOKEN_RE.finditer(raw_line)]
    if not values:
        return 0
    if len(values) > 1 or not (values[0].isascii() and values[0].isdigit()):
        return None
    return int(values[0])


# Fresh attempts before a step goes to a human; the authoritative prose is the
# attempt-cap paragraph in agent-pipeline-details, section "Completion handshake".
ATTEMPT_CAP = 2


@dataclass(frozen=True)
class AttemptCap:
    """An ordinary step: bounded by `ATTEMPT_CAP` fresh attempts."""


@dataclass(frozen=True)
class GoalBudget:
    """A goal step: bounded by `iterations` iterations, or earlier by a stall."""

    iterations: int

    def __post_init__(self) -> None:
        if self.iterations < 1:
            raise ValueError(f"an iteration budget is at least 1, got {self.iterations}")


@dataclass(frozen=True)
class UnreadableIterations:
    """An `Iterations:` value that is no whole number of at least 1, as written."""

    text: str


Bound = Union[AttemptCap, GoalBudget]  # noqa: UP007 -- runtime value, 3.9 floor
BoundReading = Union[AttemptCap, GoalBudget, UnreadableIterations]  # noqa: UP007 -- ditto

# Consecutive implement records that kept no commit before a goal step is stalled.
STALL_RUN = 2

_ITERATIONS_LINE_RE = re.compile(
    r"^\s*(?:[-*+]\s+)?\*{0,2}Iterations\*{0,2}\s*:\s*\*{0,2}\s*(?P<value>.*)$", re.IGNORECASE
)
_ITERATIONS_VALUE_RE = re.compile(r"^[0-9]+$")


def parse_iterations(value: str) -> int | UnreadableIterations:
    """An `Iterations:` value -> its count, or `UnreadableIterations` quoting it."""
    text = value.strip().rstrip("*").strip()
    if _ITERATIONS_VALUE_RE.match(text) and int(text) >= 1:
        return int(text)
    return UnreadableIterations(value.strip())


def parse_step_iterations(plan_text: str) -> dict[str, int | UnreadableIterations]:
    """Map each `"Step <id>"` that declares `Iterations:` to its count; others have no entry.

    Reads each step block of the plan outside code fences. A step holding two
    `Iterations:` lines reads as unreadable.
    """
    declared: dict[str, list[str]] = {}
    for block in split_step_blocks(plan_text):
        found = [
            match["value"]
            for match in map(_ITERATIONS_LINE_RE.match, _unfenced_lines(block.text))
            if match
        ]
        if found and block.step is not None:
            declared.setdefault(block.step, []).extend(found)
    return {
        step: parse_iterations(values[0])
        if len(values) == 1
        else UnreadableIterations("; ".join(value.strip() for value in values))
        for step, values in declared.items()
    }


def request_cap(bound: Bound) -> int:
    """The highest `attempt` a request for a step with this bound may carry."""
    return bound.iterations if isinstance(bound, GoalBudget) else ATTEMPT_CAP


def is_spent(bound: Bound, implement_records: Sequence[tuple[int, str | None]]) -> bool:
    """Whether a series' implement records, as `(attempt, commit)` in ledger order, spend the bound.

    An ordinary step is spent at the attempt cap. A goal step is spent when it
    stalls: its last `STALL_RUN` records all kept no commit, so any kept
    iteration resets the run. The budget itself is the action layer's stop.
    """
    if isinstance(bound, GoalBudget):
        last = implement_records[-STALL_RUN:]
        return len(last) == STALL_RUN and all(commit is None for _, commit in last)
    return max((attempt for attempt, _ in implement_records), default=0) >= ATTEMPT_CAP


# A request id is a short, shell- and path-safe token the step-loop driver derives.
REQUEST_ID_PATTERN = "[a-z0-9][a-z0-9-]*"
REQUEST_ID_RE = re.compile(REQUEST_ID_PATTERN)

_ATTEMPTS_LABEL_RE = re.compile(
    r"^\s*[-*+]\s+\*{0,2}Attempts\*{0,2}\s*:\s*\*{0,2}\s*(?P<value>.*)$"
)
_ATTEMPTS_VALUE_RE = re.compile(
    rf"^Step\s+(?P<id>{_STEP_ID_CORE})\s+count=(?P<count>0*[1-9][0-9]*)"
    rf"(?:\s+request=(?P<request>{REQUEST_ID_PATTERN}))?"
    r"(?:\s+\[BLOCKED\]\s+replan:\s*(?P<replan>\S.*?))?\s*$"
)
_ATTEMPTS_STEP_RE = re.compile(rf"^Step\s+(?P<id>{_STEP_ID_CORE})\b")


def _require_attempt_fields(count: int, request: str | None, replan: str | None) -> None:
    """The one enforcement point for what an `Attempts:` line can say."""
    if count < 1:
        raise ValueError(f"an attempt count is at least 1, got {count}")
    if request is not None and not REQUEST_ID_RE.fullmatch(request):
        raise ValueError(f"a request id is lowercase letters, digits and hyphens, got {request!r}")
    if replan is not None and (not replan or replan != replan.strip() or "\n" in replan):
        raise ValueError(f"a replan is one non-blank line without edge spaces, got {replan!r}")


@dataclass(frozen=True)
class Attempt:
    """A started attempt that ended or was written without the driver.

    `count` is at least 1; `request` is the driver's request id when the line
    names one; `replan` is the replan request, when recorded.
    """

    count: int
    replan: str | None = None
    request: str | None = None

    def __post_init__(self) -> None:
        _require_attempt_fields(self.count, self.request, self.replan)


@dataclass(frozen=True)
class OutstandingAttempt:
    """An attempt the driver started whose request the ledger has not recorded.

    It has not ended, so there is no replan to carry: a text here is refused.
    """

    count: int
    request: str
    replan: str | None = None

    def __post_init__(self) -> None:
        _require_attempt_fields(self.count, self.request, self.replan)
        if self.replan is not None:
            raise ValueError("an outstanding attempt cannot carry a replan")


AnyAttempt = Union[Attempt, OutstandingAttempt]  # noqa: UP007 -- runtime value, 3.9 floor


@dataclass(frozen=True)
class AttemptsReading:
    """A count per readable step and a reason per broken line that names its step; a
    step in neither has no count. A broken line that names no step is kept in
    `unnamed` as the line's text, since it cannot be tied to any step."""

    counts: dict[str, AnyAttempt]
    unreadable: dict[str, str]
    unnamed: tuple[str, ...] = ()


def render_attempts_line(step_id: str, attempt: AnyAttempt) -> str:
    """The one writer-side renderer; `parse_attempts` reads back exactly what it writes."""
    if not STEP_ID_RE.fullmatch(step_id):
        raise ValueError(f"not a step id: {step_id!r}")
    line = f"- Attempts: Step {step_id} count={attempt.count}"
    if attempt.request is not None:
        line += f" request={attempt.request}"
    if attempt.replan is not None:
        line += f" [BLOCKED] replan: {attempt.replan}"
    return line


def parse_attempts(
    wip_text: str, recorded_requests: frozenset[str] = frozenset()
) -> AttemptsReading:
    """Read every `- Attempts:` line outside code fences, merging per step.

    `recorded_requests` is the set of request ids the iteration ledger holds; a line
    naming any other request reads as outstanding.
    """
    counts: dict[str, AnyAttempt] = {}
    unreadable: dict[str, str] = {}
    unnamed: list[str] = []
    labelled = (_ATTEMPTS_LABEL_RE.match(line) for line in _unfenced_lines(wip_text))
    for value in (match["value"].strip() for match in labelled if match):
        try:
            step, attempt = _read_attempt(value, recorded_requests)
            counts[step] = _higher(counts.get(step), attempt)
        except _UnreadableError as broken:
            named = _ATTEMPTS_STEP_RE.match(value)
            if named is None:
                unnamed.append(value)
            else:
                unreadable.setdefault(f"Step {named['id']}", str(broken))
    return AttemptsReading(counts, unreadable, tuple(unnamed))


def _read_attempt(value: str, recorded: frozenset[str]) -> tuple[str, AnyAttempt]:
    match = _ATTEMPTS_VALUE_RE.match(value)
    if match is None:
        raise _UnreadableError(
            "expected `Step <id> count=<n>`, a request and a replan, both optional"
        )
    count, request, replan = int(match["count"]), match["request"], match["replan"]
    if request is None or request in recorded:
        return f"Step {match['id']}", Attempt(count, replan, request)
    if replan is not None:
        raise _UnreadableError("an outstanding attempt cannot carry a replan")
    return f"Step {match['id']}", OutstandingAttempt(count, request)


def _higher(kept: AnyAttempt | None, candidate: AnyAttempt) -> AnyAttempt:
    """The highest count wins (attempts only grow, so a stale line understates), then a replan."""
    return max(
        (kept or candidate, candidate),
        key=lambda a: (a.count, a.replan is not None, a.replan or "", a.request or ""),
    )

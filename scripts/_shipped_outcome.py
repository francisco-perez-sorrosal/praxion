"""The pure core of a shipped-template run: what each result means, never how it was obtained.

The run's shell (`_shipped_run.py`) installs readers, starts processes and reads files, then hands
this module text and exit codes it already holds. Here an invocation's result becomes an `Outcome`
(`Passed`, `Failed`, `NotRun`), the canary's becomes `Rejected`, `Accepted` or `CanaryNotRun`, and
`is_green` is the one rule that turns them into a verdict. A passing run's deprecation warnings
ride along on its `Passed`, so a warning never turns a pair red. No process, file or environment
access lives in this module.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Collection, Sequence
from dataclasses import dataclass

import _shipped_inventory as inv

DEPRECATION = re.compile(r"(?i)\bdeprecat")
# `<tool> <version>[-channel] (...)`, the first line of `rustup run <active> <tool> --version`.
TOOL_VERSION_LINE = re.compile(r"^[\w.-]+ (\d\S*)")
# PEP 503: the one spelling `uv.lock` and a package's own metadata agree on.
SEPARATORS = re.compile(r"[-_.]+")


@dataclass(frozen=True)
class Passed:
    version: str
    deprecations: tuple[str, ...]  # the output's own lines, a warning and never a failure


@dataclass(frozen=True)
class Failed:
    version: str
    message: str  # the tool's own output


@dataclass(frozen=True)
class NotRun:
    reason: str  # why the tool never ran: its release could not be installed, say


Outcome = Passed | Failed | NotRun


@dataclass(frozen=True)
class Rejected:
    version: str  # of the tool that judged the canary


@dataclass(frozen=True)
class Accepted:
    version: str


@dataclass(frozen=True)
class CanaryNotRun:
    reason: str


CanaryOutcome = Rejected | Accepted | CanaryNotRun


@dataclass(frozen=True)
class Pair:
    """One shipped file's destination read by one tool, and how that read ended."""

    file: str
    tool: str
    outcome: Outcome


@dataclass(frozen=True)
class Deprecation:
    file: str
    tool: str
    version: str
    text: str


class CanaryMutantError(ValueError):
    """The rename found nothing to rename, so the canary would be the contract it mutates."""


def expand_check(argv: Sequence[str], files: Sequence[str]) -> tuple[str, ...]:
    """`argv` with the `{check}` element replaced, in place, by the files a tool is handed."""
    return tuple(
        word
        for element in argv
        for word in (files if element == inv.CHECK_PLACEHOLDER else (element,))
    )


def classify(exit_code: int, output: str, version: str) -> Passed | Failed:
    """The exit code alone decides; a passing run's output is only read for what it deprecates."""
    if exit_code != 0:
        return Failed(version, output.strip())
    return Passed(version, deprecation_lines(output))


def deprecation_lines(output: str) -> tuple[str, ...]:
    """Each line of `output` that speaks of deprecation, once, stripped, in the order it appears."""
    lines = (line.strip() for line in output.splitlines() if DEPRECATION.search(line))
    return tuple(dict.fromkeys(lines))


def deprecations_of(pairs: Sequence[Pair]) -> tuple[Deprecation, ...]:
    """Every warning a passed pair carries, kept with its file, tool and version."""
    return tuple(
        Deprecation(pair.file, pair.tool, pair.outcome.version, text)
        for pair in pairs
        if isinstance(pair.outcome, Passed)
        for text in pair.outcome.deprecations
    )


def uv_lock_version(lock_text: str, package: str) -> str | None:
    """The version `uv.lock` resolved for `package`, or None when the lock does not name it."""
    wanted = _normalized(package)
    for locked in tomllib.loads(lock_text).get("package", ()):
        if _normalized(locked.get("name", "")) == wanted:
            version = locked.get("version")
            return version if isinstance(version, str) else None
    return None


def npm_package_version(package_json_text: str) -> str | None:
    """The `version` of an installed `node_modules/<pkg>/package.json`, or None when unreadable."""
    try:
        version = json.loads(package_json_text).get("version")
    except (json.JSONDecodeError, AttributeError):
        return None
    return version if isinstance(version, str) else None


def rustup_tool_version(version_output: str) -> str | None:
    """The version on the first line of `rustup run <active> <tool> --version`, or None."""
    found = TOOL_VERSION_LINE.match(version_output.strip())
    return found.group(1) if found else None


def judge_canary(exit_code: int, version: str) -> Rejected | Accepted:
    """The tool saw a known-broken contract: a non-zero exit is the bite, a zero exit is a miss."""
    return Rejected(version) if exit_code != 0 else Accepted(version)


def canary_mutant(contract_text: str, rename: tuple[str, str]) -> str:
    """`contract_text` with the option `rename[0]` renamed to `rename[1]` where it is set.

    Only a line that sets the option is renamed; prose that mentions it is left alone. A contract
    that sets no such option raises, because a mutant equal to its source cannot be rejected.
    """
    old, new = rename
    sets_the_option = re.compile(rf"(?m)^(\s*){re.escape(old)}(\s*=)")
    mutant = sets_the_option.sub(lambda line: f"{line[1]}{new}{line[2]}", contract_text)
    if mutant == contract_text:
        raise CanaryMutantError(f"the contract sets no option named {old}, so nothing was renamed")
    return mutant


def is_green(pairs: Sequence[Pair], leftovers: Collection[object], canary: CanaryOutcome) -> bool:
    """Green only when pairs ran and all passed, nothing was left unfilled and the canary bit."""
    return (
        bool(pairs)
        and all(isinstance(pair.outcome, Passed) for pair in pairs)
        and not leftovers
        and isinstance(canary, Rejected)
    )


def _normalized(package: str) -> str:
    return SEPARATORS.sub("-", package).lower()

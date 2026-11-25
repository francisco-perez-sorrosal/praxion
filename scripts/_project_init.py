"""The parts of `praxion-project init` that are not `apply`: the directory it accepts, the
repository it makes, the questions a person at a terminal is asked and the first steps it ends on.

`init` is `apply` on a repository it has just made, so the setup itself stays in
`_project_cli`; this module owns what is new. The questions come to a person only when nothing
the command line said already settles them, and a run without a terminal takes the defaults.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from _exit_contract import EnvironmentProblem
from _git_runner import GitUnavailableError, run_git
from _project_answers import (
    DEFAULT_MODE,
    SELECTABLE_CAPABILITIES,
    AnswerFlags,
    DetectedSignals,
    default_capabilities,
)
from _project_plan import PlanRefused
from _project_surface import Capability, Mode

Ask = Callable[[str], str]  # a prompt in, the person's reply out; an empty reply takes the default

ONBOARD_SKILL = "/onboard-project"
LIST_SEPARATOR = ", "


class RepositoryNotCreated(EnvironmentProblem):
    """`git init` could not make the new directory a repository."""

    code = "git-init-failed"
    fixes: tuple[str, ...] = ()

    def __init__(self, target: Path, reason: str) -> None:
        super().__init__(f"git could not make {target} a repository: {reason}")
        self.cause = str(self)


# --- The directory: gather -> refuse -------------------------------------------------------


def refuse_unless_new(target: Path) -> None:
    """A nonexistent or empty directory is a new project; anything else is not `init`'s to take."""
    if not target.exists() or (target.is_dir() and not any(target.iterdir())):
        return
    kind = "is not a directory" if not target.is_dir() else "already holds files"
    raise PlanRefused(
        "not-a-new-directory",
        f"{target} {kind}.",
        "init starts a project in a directory with no files; it would mix Praxion's files into yours.",
        f"praxion-project -C {shlex.quote(str(target))} apply   (an existing repository)",
        f"{ONBOARD_SKILL}   (a project that needs a conversation first)",
    )


def create_repository(target: Path) -> None:
    """The directory, made if absent, and a git repository in it. Nothing is staged."""
    target.mkdir(parents=True, exist_ok=True)
    try:
        made = run_git(target, "init", "--quiet")
    except GitUnavailableError as error:
        raise RepositoryNotCreated(target, str(error)) from error
    if made.returncode != 0:
        raise RepositoryNotCreated(target, made.stderr.strip() or f"exit {made.returncode}")


# --- The questions: only what the options left open ----------------------------------------


def ask_answers(flags: AnswerFlags, signals: DetectedSignals, ask: Ask) -> AnswerFlags:
    """`flags` with the mode and the capabilities a person chose, each asked only when no option
    named it. A reply that names something unknown is asked again. Hackathon mode offers no
    optional capability, so choosing it ends the questions."""
    mode = flags.mode
    if mode is None:
        mode = _ask_names(ask, "Mode", [m.value for m in Mode], DEFAULT_MODE.value)[0]
        flags = replace(flags, mode=mode)
    if Mode(mode) is Mode.HACKATHON or _capabilities_given(flags):
        return flags
    return _ask_capabilities(flags, default_capabilities(Mode(mode), signals), ask)


def _ask_capabilities(flags: AnswerFlags, defaults: frozenset[Capability], ask: Ask) -> AnswerFlags:
    offered = [capability.value for capability in SELECTABLE_CAPABILITIES]
    preselected = [name for name in offered if Capability(name) in defaults]
    chosen = set(
        _ask_names(
            ask,
            "Capabilities (core is always on)",
            offered,
            LIST_SEPARATOR.join(preselected),
            many=True,
        )
    )
    return replace(
        flags,
        with_capabilities=tuple(sorted(chosen - set(preselected))),
        without_capabilities=tuple(sorted(set(preselected) - chosen)),
    )


def _capabilities_given(flags: AnswerFlags) -> bool:
    return bool(flags.with_capabilities or flags.without_capabilities or flags.profile)


def _ask_names(
    ask: Ask, subject: str, known: list[str], default: str, *, many: bool = False
) -> list[str]:
    """The names a person chose out of `known`, asking again until each one is known."""
    prompt = f"{subject} ({LIST_SEPARATOR.join(known)}) [{default}]: "
    while True:
        reply = ask(prompt).strip() or default
        names = [name.strip() for name in reply.split(",") if name.strip()] if many else [reply]
        unknown = [name for name in names if name not in known]
        if not unknown:
            return names
        prompt = f"Not one of {LIST_SEPARATOR.join(known)}: {LIST_SEPARATOR.join(unknown)}. {subject} [{default}]: "


# --- The end: what to do next --------------------------------------------------------------


def first_steps(directory: str) -> str:
    """The block `init` ends on, set apart by a blank line: each line a command to run there."""
    lines = (
        "First steps:",
        f"  cd {shlex.quote(directory)}",
        "  praxion-project status    check that every Praxion surface is current",
        "  git add . && git commit    keep the setup (nothing was staged)",
        "  claude    start a session and describe what you are building",
    )
    return "\n" + "\n".join(lines) + "\n"

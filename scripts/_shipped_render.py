"""Render each stack's stand-in project through onboarding itself, so the readers see its own bytes.

`render_stacks` makes, for every stack that has a run invocation, a scratch project under `scratch`
(outside the checkout), starts a repository there, writes the stand-in files and runs the tree's own
`praxion-project apply`. It then fills only the placeholders the inventory declares and scans every
file a run reader reads for one left over. A stack whose command fails is `RenderFailed` with the
command's own message, which the run reports as `not run` for each of that stack's pairs.

The environment is the one part that touches the machine: `apply` records the project in the
machine's list of managed projects under `HOME`, so `render_environment` points `HOME` and the four
`XDG_*` variables into a home the caller owns and removes. Environment, fill and scan are pure; the
two commands go through an injected `Runner`, so no process starts here. The module reads no private
module of `praxion-project`: its command line is the whole contract.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import _shipped_inventory as inv

# A run under any of these would read or speak for the machine's own assistant, project record,
# git configuration or account. A prefix, not a substring: `GITHUB_TOKEN` is not `GIT_`.
SCRUBBED_PREFIXES = ("CLAUDE", "PRAXION_", "GIT_", "ANTHROPIC_")
XDG_HOMES = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")

# Onboarding's own rule: a GitHub expression opens with a dollar sign and is never a placeholder.
PLACEHOLDER = re.compile(r"(?<!\$)\{\{[^{}]*\}\}")

GIT_INIT = ("git", "init", "-q")
APPLY_ARGUMENTS = ("apply", "--profile", "all", "--allow-dirty", "--json")


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    output: str  # stdout and stderr, as the command wrote them


Runner = Callable[[Sequence[str], Path, Mapping[str, str]], CommandResult]


@dataclass(frozen=True)
class Leftover:
    """A placeholder still in a rendered file after the fill, and where it came from."""

    destination: str
    placeholder: str  # as written, braces included
    shipped: str


@dataclass(frozen=True)
class Rendered:
    stack: str
    project: Path
    leftovers: tuple[Leftover, ...]


@dataclass(frozen=True)
class RenderFailed:
    stack: str
    message: str


Render = Rendered | RenderFailed


@dataclass(frozen=True)
class Read:
    """A file a run reader reads, by where onboarding puts it and the shipped file it comes from."""

    destination: str
    shipped: str


class _NotWrittenError(Exception):
    """Onboarding did not write a file the inventory says a reader or a fill needs."""

    def __init__(self, destination: str) -> None:
        super().__init__(f"onboarding wrote no {destination}")


def render_stacks(
    inventory: inv.Inventory,
    tree: Path,
    scratch: Path,
    env: Mapping[str, str],
    run: Runner,
) -> tuple[Render, ...]:
    """One `Render` per stack with a run invocation, in the order the inventory first names them."""
    stand_ins = {stand_in.stack: stand_in for stand_in in inventory.stand_ins}
    reads = reads_by_stack(inventory)
    stacks = dict.fromkeys(invocation.stack for invocation in inventory.invocations)
    return tuple(
        _render_stack(
            stack, stand_ins.get(stack), reads.get(stack, ()), tree, scratch / stack, env, run
        )
        for stack in stacks
    )


def scrubbed_environment(inherited: Mapping[str, str]) -> dict[str, str]:
    """`inherited` without the names under `SCRUBBED_PREFIXES`, for every process the check starts."""
    return {
        name: value for name, value in inherited.items() if not name.startswith(SCRUBBED_PREFIXES)
    }


def render_environment(inherited: Mapping[str, str], home: Path) -> dict[str, str]:
    """`inherited` without the scrubbed names, `HOME` and the four `XDG_*` variables under `home`."""
    homes = {name: str(home / name.lower()) for name in XDG_HOMES}
    return {**scrubbed_environment(inherited), "HOME": str(home), **homes}


def fill(text: str, values: tuple[tuple[str, str], ...]) -> str:
    """`text` with each declared `{{NAME}}` replaced; any other placeholder is left as written."""
    for name, value in values:
        declared = re.compile(rf"(?<!\$)\{{\{{{re.escape(name)}\}}\}}")
        text = declared.sub(value.replace("\\", r"\\"), text)
    return text


def placeholders_in(text: str) -> tuple[str, ...]:
    """Each placeholder in `text` once, in the order it first appears."""
    return tuple(dict.fromkeys(PLACEHOLDER.findall(text)))


def reads_by_stack(inventory: inv.Inventory) -> dict[str, tuple[Read, ...]]:
    """Per stack, each placed file some run reader of that stack reads, once, in entry order."""
    stack_of = {invocation.tool: invocation.stack for invocation in inventory.invocations}
    reads: dict[str, dict[Read, None]] = {}
    for entry in inventory.entries:
        if entry.placement is None:
            continue
        read = Read(entry.placement.destination, entry.shipped)
        for reader in entry.readers:
            if isinstance(reader, inv.Run):
                reads.setdefault(stack_of[reader.tool], {})[read] = None
    return {stack: tuple(found) for stack, found in reads.items()}


def _render_stack(
    stack: str,
    stand_in: inv.StandIn | None,
    reads: tuple[Read, ...],
    tree: Path,
    project: Path,
    env: Mapping[str, str],
    run: Runner,
) -> Render:
    if stand_in is None:
        return RenderFailed(stack, f"the inventory has no [stand_in.{stack}] project")
    _write_files(project, stand_in.files)
    onboard = ("python3", str(tree / "scripts" / "praxion-project"), *_apply_in(project))
    for argv in (GIT_INIT, onboard):
        done = run(argv, project, env)
        if done.returncode != 0:
            return RenderFailed(stack, done.output.strip() or f"{argv[0]} exited {done.returncode}")
    try:
        for destination, values in stand_in.fill:
            _fill_file(project, destination, values)
        return Rendered(stack, project, _leftovers(project, reads))
    except _NotWrittenError as missing:
        return RenderFailed(stack, str(missing))


def _apply_in(project: Path) -> tuple[str, ...]:
    verb, *options = APPLY_ARGUMENTS
    return (verb, "-C", str(project), *options)


def _write_files(project: Path, files: tuple[tuple[str, str], ...]) -> None:
    for name, text in files:
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _fill_file(project: Path, destination: str, values: tuple[tuple[str, str], ...]) -> None:
    (project / destination).write_text(fill(_read(project, destination), values), encoding="utf-8")


def _leftovers(project: Path, reads: tuple[Read, ...]) -> tuple[Leftover, ...]:
    return tuple(
        Leftover(read.destination, placeholder, read.shipped)
        for read in reads
        for placeholder in placeholders_in(_read(project, read.destination))
    )


def _read(project: Path, destination: str) -> str:
    path = project / destination
    if not path.is_file():
        raise _NotWrittenError(destination)
    return path.read_text(encoding="utf-8")

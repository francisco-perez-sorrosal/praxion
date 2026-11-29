"""The shell of a shipped-template run: install each reader at its latest release, then run it.

`execute` takes the inventory and the stacks' rendered projects (`_shipped_render.py`), installs
every tool the inventory runs (never a pinned one: those have no invocation), runs each tool's
commands in its project and hands the exit codes and output to the core (`_shipped_outcome.py`),
which says what they mean. A tool that cannot be installed, or whose stack was not rendered, ends
`NotRun` for every file it reads, naming the tool and the reason; nothing here raises for a
tool's fault. The canary is the Python project's import-linter command run on a copy of the
contract with one option renamed, which the tool must reject.

Every process goes through one injected `Runner`, so tests drive the shell with fakes. The runner
returns the command's `CommandResult` (a timeout comes back as a non-zero one) or raises `OSError`
when it cannot start the program: `FileNotFoundError` for one not on `PATH`.
Files are read (`uv.lock`, an installed package's `package.json`) and the canary contract is
written, in directories the caller owns.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import _shipped_inventory as inv
import _shipped_outcome as outcome
import _shipped_render as render

TIMEOUT_SECONDS = 600
CACHE_DIRECTORY = "praxion-shipped-check"
UNKNOWN_VERSION = "unknown"
CONFIG_OPTION = "--config"

# An installer must meet the live registries and the project's own tool environment, never the
# caller's: its virtual environment, its import path and any index it pins. `UV_FIND_LINKS` is
# kept, because it is how a test points a run at stand-in releases.
SCRUBBED_NAMES = frozenset({"VIRTUAL_ENV", "PYTHONPATH", "UV_PROJECT_ENVIRONMENT"})
INDEX_PINS = frozenset(
    {
        "UV_INDEX",
        "UV_DEFAULT_INDEX",
        "UV_INDEX_URL",
        "UV_EXTRA_INDEX_URL",
        "PIP_INDEX_URL",
        "PIP_EXTRA_INDEX_URL",
        "NPM_CONFIG_REGISTRY",
    }
)

# With no package, `rustup toolchain install` installs the toolchain the project's
# `rust-toolchain.toml` names.
INSTALL_COMMANDS: Mapping[str, tuple[str, ...]] = {
    "uv": ("uv", "add", "--dev"),
    "npm": ("npm", "install", "--save-dev", "--no-audit", "--no-fund"),
    "rustup": ("rustup", "toolchain", "install"),
}
# Where an install leaves the commands its tools run as; rustup's are found through `rustup run`.
TOOL_BINARIES: Mapping[str, tuple[str, ...]] = {
    "uv": (".venv", "bin"),
    "npm": ("node_modules", ".bin"),
}
ACTIVE_TOOLCHAIN = ("rustup", "show", "active-toolchain")


class Runner(Protocol):
    def __call__(
        self, argv: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: int
    ) -> render.CommandResult: ...


@dataclass(frozen=True)
class Installed:
    """A tool at the version its install left, with the project and environment it runs in."""

    project: Path
    env: Mapping[str, str]
    version: str


@dataclass(frozen=True)
class Unstarted:
    """The runner could not get a command to answer: it was not found, or it timed out."""

    message: str


Ran = render.CommandResult | Unstarted
Installation = Installed | outcome.NotRun


@dataclass(frozen=True)
class Execution:
    pairs: tuple[outcome.Pair, ...]
    versions: tuple[tuple[str, str], ...]  # (tool, version) of each tool that was installed
    canary: outcome.CanaryOutcome


def execute(
    inventory: inv.Inventory,
    renders: Sequence[render.Render],
    inherited: Mapping[str, str],
    canary_dir: Path,
    run: Runner,
) -> Execution:
    """Install and run every invocation, then the canary, and say how each pair and the canary ended."""
    rendered = {render_.stack: render_ for render_ in renders}
    cache = cache_root(inherited)
    installations = {
        invocation.tool: _install(invocation, rendered.get(invocation.stack), inherited, cache, run)
        for invocation in inventory.invocations
    }
    outcomes = {
        invocation.tool: _outcome(invocation, installations[invocation.tool], run)
        for invocation in inventory.invocations
    }
    return Execution(
        pairs=pairs_of(inventory, outcomes),
        versions=tuple(
            (tool, installed.version)
            for tool, installed in installations.items()
            if isinstance(installed, Installed)
        ),
        canary=_run_canary(inventory, installations, canary_dir, run),
    )


def pairs_of(
    inventory: inv.Inventory, outcomes: Mapping[str, outcome.Outcome]
) -> tuple[outcome.Pair, ...]:
    """One pair per placed file and run reader, each ending as its tool's invocation ended."""
    return tuple(
        outcome.Pair(entry.placement.destination, reader.tool, outcomes[reader.tool])
        for entry in inventory.entries
        if entry.placement is not None
        for reader in entry.readers
        if isinstance(reader, inv.Run)
    )


def cache_root(inherited: Mapping[str, str]) -> Path:
    """`${XDG_CACHE_HOME:-~/.cache}/praxion-shipped-check`, where the Rust toolchains are kept."""
    base = (
        inherited.get("XDG_CACHE_HOME")
        or Path(inherited.get("HOME") or "~").expanduser() / ".cache"
    )
    return Path(base) / CACHE_DIRECTORY


def install_argv(invocation: inv.Invocation) -> tuple[str, ...]:
    """The installer's command, with the invocation's bare package names so the latest is resolved."""
    return (*INSTALL_COMMANDS[invocation.installer], *invocation.packages)


def tool_environment(
    installer: str, inherited: Mapping[str, str], project: Path, cache: Path
) -> dict[str, str]:
    """`inherited` without what would steer an install, and with its tools findable where they land."""
    env = {
        name: value
        for name, value in inherited.items()
        if name.upper() not in SCRUBBED_NAMES | INDEX_PINS
    }
    if installer == "rustup":
        return {**env, "RUSTUP_HOME": str(cache / "rustup"), "CARGO_HOME": str(cache / "cargo")}
    binaries = str(project.joinpath(*TOOL_BINARIES[installer]))
    return {**env, "PATH": os.pathsep.join(filter(None, (binaries, env.get("PATH"))))}


# -- Install -------------------------------------------------------------------------------------


def _install(
    invocation: inv.Invocation,
    rendered: render.Render | None,
    inherited: Mapping[str, str],
    cache: Path,
    run: Runner,
) -> Installation:
    if not isinstance(rendered, render.Rendered):
        why = rendered.message if rendered else "it has no stand-in project"
        return outcome.NotRun(f"the {invocation.stack} project was not rendered: {why}")
    env = tool_environment(invocation.installer, inherited, rendered.project, cache)
    argv = install_argv(invocation)
    done = _call(run, argv, rendered.project, env)
    if _failed(done):
        message = _message(done) or "the installer ended with an error"
        return outcome.NotRun(f"{invocation.tool} could not be installed by {argv[0]}: {message}")
    version = _installed_version(invocation, rendered.project, env, run)
    return Installed(rendered.project, env, version or UNKNOWN_VERSION)


def _installed_version(
    invocation: inv.Invocation, project: Path, env: Mapping[str, str], run: Runner
) -> str | None:
    name = invocation.version_of or next(iter(invocation.packages), invocation.tool)
    if invocation.installer == "uv":
        return outcome.uv_lock_version(_read(project / "uv.lock"), name)
    if invocation.installer == "npm":
        return outcome.npm_package_version(_read(project / "node_modules" / name / "package.json"))
    return _rustup_version(name, project, env, run)


def _rustup_version(binary: str, project: Path, env: Mapping[str, str], run: Runner) -> str | None:
    active = _output_of(_call(run, ACTIVE_TOOLCHAIN, project, env))
    if not active:
        return None
    shown = _call(run, ("rustup", "run", active.split()[0], binary, "--version"), project, env)
    version = _output_of(shown)
    return outcome.rustup_tool_version(version) if version else None


# -- Run -----------------------------------------------------------------------------------------


def _outcome(
    invocation: inv.Invocation, installation: Installation, run: Runner
) -> outcome.Outcome:
    if isinstance(installation, outcome.NotRun):
        return installation
    warnings: list[str] = []
    for argv in invocation.commands:
        done = _call(
            run,
            outcome.expand_check(argv, invocation.check),
            installation.project,
            installation.env,
        )
        if isinstance(done, Unstarted):
            return outcome.Failed(installation.version, done.message)
        verdict = outcome.classify(done.returncode, done.output, installation.version)
        if isinstance(verdict, outcome.Failed):
            return verdict
        warnings.extend(verdict.deprecations)
    return outcome.Passed(installation.version, tuple(dict.fromkeys(warnings)))


# -- The canary ----------------------------------------------------------------------------------


def _run_canary(
    inventory: inv.Inventory,
    installations: Mapping[str, Installation],
    canary_dir: Path,
    run: Runner,
) -> outcome.CanaryOutcome:
    """The canary's invocation, with its `--config` pointed at the broken contract, must fail."""
    canary = inventory.canary
    installation = installations[canary.invocation]
    if isinstance(installation, outcome.NotRun):
        return outcome.CanaryNotRun(installation.reason)
    invocation = next(i for i in inventory.invocations if i.tool == canary.invocation)
    try:
        contract = (installation.project / canary.destination).read_text(encoding="utf-8")
        mutant = outcome.canary_mutant(contract, canary.rename)
    except (OSError, outcome.CanaryMutantError) as error:
        return outcome.CanaryNotRun(f"the canary contract could not be built: {error}")
    path = canary_dir / Path(canary.destination).name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(mutant, encoding="utf-8")
    argv = _pointed_at(invocation.commands, str(path))
    if argv is None:
        return outcome.CanaryNotRun(f"no {canary.invocation} command takes {CONFIG_OPTION}")
    done = _call(run, argv, installation.project, installation.env)
    if isinstance(done, Unstarted):
        return outcome.CanaryNotRun(done.message)
    return outcome.judge_canary(done.returncode, installation.version)


def _pointed_at(commands: Sequence[Sequence[str]], config: str) -> tuple[str, ...] | None:
    """The first command that takes `--config`, with its value replaced by `config`."""
    for argv in commands:
        if CONFIG_OPTION in argv[:-1]:
            at = argv.index(CONFIG_OPTION) + 1
            return (*argv[:at], config, *argv[at + 1 :])
    return None


# -- What a call and a read leave behind ---------------------------------------------------------


def _call(run: Runner, argv: Sequence[str], cwd: Path, env: Mapping[str, str]) -> Ran:
    try:
        return run(argv, cwd, env, TIMEOUT_SECONDS)
    except OSError as error:
        return Unstarted(f"{argv[0]}: {error}")


def _failed(done: Ran) -> bool:
    return isinstance(done, Unstarted) or done.returncode != 0


def _message(done: Ran) -> str:
    return done.message if isinstance(done, Unstarted) else done.output.strip()


def _output_of(done: Ran) -> str | None:
    """What a command that answered and succeeded printed; None when it did not."""
    return None if _failed(done) else _message(done)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""

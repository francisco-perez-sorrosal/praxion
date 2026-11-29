"""The inventory of the files onboarding ships, parsed once into a typed model.

`parse_inventory(text)` and `load_inventory(path)` are the one smart constructor: they return a
frozen `Inventory` or raise `InventoryError` naming the table and the key that broke a rule, so the
shipped-template check never re-validates what it was handed. The model, in the order the file
reads: a `schema`, the `[run.<tool>]` invocations, the `[stand_in.<stack>]` projects, the
`[canary]`, then every `[[entry]]` as the file's last tables.

This module reads no tree: whether the entries match what onboarding writes, whether a pin sits
where an entry says, and whether a stated command is present in its file are tests that read the
tree, and they live beside it. Python 3.11 or later (`tomllib`).
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, get_args

SCHEMA_VERSION = 1

Installer = Literal["uv", "npm", "rustup"]
INSTALLERS: tuple[str, ...] = get_args(Installer)

CHECK_PLACEHOLDER = "{check}"

# Named once: the retired-surface scan reads a quoted key passed as an argument as a path to
# the retired command directory.
COMMANDS_KEY = "commands"

# A run must observe the shipped file, never repair it: these modes rewrite what they read.
REWRITING_FLAGS = frozenset({"--fix", "--write", "--apply", "--unsafe-fixes"})

# A formatter's command prefix and the flag that makes it report instead of rewrite.
FORMATTER_CHECK_FLAGS: Mapping[tuple[str, ...], str] = {
    ("ruff", "format"): "--check",
    ("prettier",): "--check",
    ("cargo", "fmt"): "--check",
    ("rustfmt",): "--check",
}

MIN_REASON_WORDS = 3
PLACEHOLDER_REASON = re.compile(r"(?i)\b(?:todo|tbd|pending)\b|\{\{|<[^<>]*>|\.\.\.")
BARE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# A package is a bare name (`ruff`, `@biomejs/biome`): any specifier, extra or URL fails the match.
PACKAGE_NAME = re.compile(r"(?:@[A-Za-z0-9][A-Za-z0-9._-]*/)?[A-Za-z0-9][A-Za-z0-9._-]*")


class InventoryError(ValueError):
    """The inventory breaks a rule; the message names the table and the key."""


@dataclass(frozen=True)
class Pinned:
    """A tool whose version the shipped file pins."""

    tool: str
    pin_location: str
    pin_version: str


@dataclass(frozen=True)
class Run:
    """A tool the check installs at its latest release and runs; `[run.<tool>]` says how."""

    tool: str


@dataclass(frozen=True)
class NotRun:
    """A tool the check does not run, and the reason why not."""

    tool: str
    reason: str


Reader = Pinned | Run | NotRun


@dataclass(frozen=True)
class Placement:
    """How onboarding writes a shipped file into a project."""

    capability: str
    stacks: tuple[str, ...]
    destination: str


@dataclass(frozen=True)
class Entry:
    shipped: str
    placement: Placement | None
    readers: tuple[Reader, ...]


@dataclass(frozen=True)
class Invocation:
    """One tool's install and run, in the one project shape (`stack`) it runs in."""

    tool: str
    stack: str
    installer: Installer
    packages: tuple[str, ...]  # bare names, so the install resolves the latest release
    commands: tuple[tuple[str, ...], ...]  # argv lists; a lone `{check}` expands to `check`
    configs: tuple[str, ...]  # destinations the tool reads as configuration, never handed as files
    check: tuple[str, ...]  # destinations and stand-in paths handed to the tool as files
    stated_in: str | None  # a shipped file whose text carries the command
    version_of: str | None  # the package or binary that names the installed version


@dataclass(frozen=True)
class StandIn:
    """The project a stack is rendered into: its files, and the placeholders to fill after."""

    stack: str
    files: tuple[tuple[str, str], ...]  # (path, text)
    fill: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]  # (destination, ((NAME, value), ...))


@dataclass(frozen=True)
class Canary:
    """The known-broken contract the check must see rejected, to prove it is not vacuous."""

    destination: str
    invocation: str  # the tool whose invocation runs against the mutant
    rename: tuple[str, str]  # (old, new): the rename that makes the contract fail


@dataclass(frozen=True)
class Inventory:
    schema: int
    invocations: tuple[Invocation, ...]
    stand_ins: tuple[StandIn, ...]
    canary: Canary
    entries: tuple[Entry, ...]


def load_inventory(path: Path) -> Inventory:
    """The inventory in the file at `path`, or an `InventoryError` naming the path."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise InventoryError(f"{path}: the inventory cannot be read ({error.strerror})") from error
    return parse_inventory(text)


def parse_inventory(text: str) -> Inventory:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise InventoryError(f"the inventory is not valid TOML: {error}") from error
    _check_keys(raw, "the inventory", ("schema", "canary"), ("run", "stand_in", "entry"))
    if raw["schema"] != SCHEMA_VERSION or isinstance(raw["schema"], bool):
        raise _refusal(
            "the inventory", "schema", f"must be {SCHEMA_VERSION}, not {raw['schema']!r}"
        )
    invocations = tuple(
        _parse_invocation(tool, table) for tool, table in _subtables(raw, "run").items()
    )
    stand_ins = tuple(
        _parse_stand_in(stack, table) for stack, table in _subtables(raw, "stand_in").items()
    )
    canary = _parse_canary(raw["canary"], invocations)
    entries = _parse_entries(raw.get("entry", []), {i.tool: i for i in invocations})
    return Inventory(SCHEMA_VERSION, invocations, stand_ins, canary, entries)


# -- [run.<tool>] --------------------------------------------------------------------------------


def _parse_invocation(tool: str, raw: object) -> Invocation:
    where = f"[run.{tool}]"
    table = _table(raw, where)
    _check_keys(
        table,
        where,
        ("stack", "installer", "packages", COMMANDS_KEY),
        ("configs", "check", "stated_in", "version_of"),
    )
    installer = _text(table["installer"], where, "installer")
    if installer not in INSTALLERS:
        raise _refusal(
            where, "installer", f"must be one of {', '.join(INSTALLERS)}, not {installer!r}"
        )
    check = _texts(table.get("check", []), where, "check")
    commands = _commands(table[COMMANDS_KEY], where)
    _check_expansion(commands, check, where)
    return Invocation(
        tool=tool,
        stack=_text(table["stack"], where, "stack"),
        installer=installer,  # type: ignore[arg-type]  # narrowed by the membership test above
        packages=tuple(_package(p, where) for p in _texts(table["packages"], where, "packages")),
        commands=commands,
        configs=_texts(table.get("configs", []), where, "configs"),
        check=check,
        stated_in=_optional_text(table.get("stated_in"), where, "stated_in"),
        version_of=_optional_text(table.get("version_of"), where, "version_of"),
    )


def _package(name: str, where: str) -> str:
    if not PACKAGE_NAME.fullmatch(name):
        raise _refusal(
            where, "packages", f"{name!r} is not a bare name: a version would pin the install"
        )
    return name


def _commands(raw: object, where: str) -> tuple[tuple[str, ...], ...]:
    if not isinstance(raw, list) or not raw:
        raise _refusal(where, COMMANDS_KEY, "must be a non-empty list of argv lists")
    commands = tuple(tuple(_texts(argv, where, COMMANDS_KEY)) for argv in raw)
    for argv in commands:
        _check_command(argv, where)
    return commands


def _check_command(argv: tuple[str, ...], where: str) -> None:
    if not argv:
        raise _refusal(where, COMMANDS_KEY, "an argv list is empty")
    rewriting = sorted(REWRITING_FLAGS.intersection(arg.split("=")[0] for arg in argv))
    if rewriting:
        raise _refusal(
            where, COMMANDS_KEY, f"{' '.join(argv)!r} runs in a rewriting mode ({rewriting[0]})"
        )
    for prefix, flag in FORMATTER_CHECK_FLAGS.items():
        if argv[: len(prefix)] == prefix and flag not in argv:
            raise _refusal(where, COMMANDS_KEY, f"{' '.join(argv)!r} formats without {flag}")


def _check_expansion(
    commands: tuple[tuple[str, ...], ...], check: tuple[str, ...], where: str
) -> None:
    arguments = [arg for argv in commands for arg in argv]
    embedded = [a for a in arguments if CHECK_PLACEHOLDER in a and a != CHECK_PLACEHOLDER]
    if embedded:
        raise _refusal(
            where,
            COMMANDS_KEY,
            f"{embedded[0]!r} must hold {CHECK_PLACEHOLDER} as an element of its own",
        )
    if bool(check) != (CHECK_PLACEHOLDER in arguments):
        raise _refusal(
            where,
            "check",
            f"{CHECK_PLACEHOLDER} must be in a command exactly when check lists files",
        )


# -- [stand_in.<stack>] and [canary] -------------------------------------------------------------


def _parse_stand_in(stack: str, raw: object) -> StandIn:
    where = f"[stand_in.{stack}]"
    table = _table(raw, where)
    _check_keys(table, where, ("files",), ("fill",))
    files = _texts_by_name(table["files"], where, "files")
    if not files:
        raise _refusal(where, "files", "a stand-in project needs at least a manifest")
    fill = tuple(
        (destination, _fill_of(destination, values, where))
        for destination, values in _table(table.get("fill", {}), f"{where} fill").items()
    )
    return StandIn(stack, files, fill)


def _fill_of(destination: str, raw: object, where: str) -> tuple[tuple[str, str], ...]:
    names = _texts_by_name(raw, f"{where} fill {destination}", "fill")
    for name, _ in names:
        if not BARE_NAME.fullmatch(name):
            raise _refusal(f"{where} fill {destination}", name, "a fill key is a bare name")
    return names


def _parse_canary(raw: object, invocations: tuple[Invocation, ...]) -> Canary:
    where = "[canary]"
    table = _table(raw, where)
    _check_keys(table, where, ("destination", "invocation", "rename"))
    tool = _text(table["invocation"], where, "invocation")
    if tool not in {i.tool for i in invocations}:
        raise _refusal(where, "invocation", f"{tool!r} has no [run.{tool}] invocation")
    rename = _texts(table["rename"], where, "rename")
    if len(rename) != 2 or rename[0] == rename[1]:
        raise _refusal(where, "rename", "must be [old, new], two different names")
    return Canary(_text(table["destination"], where, "destination"), tool, (rename[0], rename[1]))


# -- [[entry]] -----------------------------------------------------------------------------------


def _parse_entries(raw: object, invocations: Mapping[str, Invocation]) -> tuple[Entry, ...]:
    if not isinstance(raw, list):
        raise _refusal("the inventory", "entry", "must be an array of [[entry]] tables")
    entries: list[Entry] = []
    for position, table in enumerate(raw, start=1):
        entry = _parse_entry(_table(table, f"[[entry]] #{position}"), position, invocations)
        if any(entry.shipped == earlier.shipped for earlier in entries):
            raise _refusal(f"[[entry]] {entry.shipped}", "shipped", "a second entry for this path")
        entries.append(entry)
    return tuple(entries)


def _parse_entry(
    table: dict[str, Any], position: int, invocations: Mapping[str, Invocation]
) -> Entry:
    shipped = _text(table.get("shipped"), f"[[entry]] #{position}", "shipped")
    where = f"[[entry]] {shipped}"
    _check_keys(table, where, ("shipped",), ("placement", "reader"))
    placement = _parse_placement(table["placement"], where) if "placement" in table else None
    readers = tuple(
        _parse_reader(r, where) for r in _list(table.get("reader", []), where, "reader")
    )
    entry = Entry(shipped, placement, readers)
    for reader in readers:
        _check_reader_fits(entry, reader, where, invocations)
    return entry


def _parse_placement(raw: object, entry_where: str) -> Placement:
    where = f"{entry_where} placement"
    table = _table(raw, where)
    _check_keys(table, where, ("capability", "stacks", "destination"))
    stacks = _texts(table["stacks"], where, "stacks")
    if not stacks:
        raise _refusal(where, "stacks", "a placement is written for at least one stack")
    return Placement(
        _text(table["capability"], where, "capability"),
        stacks,
        _text(table["destination"], where, "destination"),
    )


# What each standing needs beyond `tool` and `standing`; any other key does not belong to it.
READER_FIELDS: Mapping[str, tuple[str, ...]] = {
    "pinned": ("pin_location", "pin_version"),
    "run": (),
    "not run": ("reason",),
}


def _parse_reader(raw: object, entry_where: str) -> Reader:
    table = _table(raw, f"{entry_where} reader")
    tool = _text(table.get("tool"), f"{entry_where} reader", "tool")
    standing = table.get("standing")
    if not isinstance(standing, str) or standing not in READER_FIELDS:
        raise _refusal(
            f"{entry_where} reader {tool}", "standing", f"must be one of {', '.join(READER_FIELDS)}"
        )
    where = f"{entry_where} reader {tool} ({standing})"
    _check_keys(table, where, ("tool", "standing", *READER_FIELDS[standing]))
    if standing == "pinned":
        return Pinned(
            tool,
            _text(table["pin_location"], where, "pin_location"),
            _text(table["pin_version"], where, "pin_version"),
        )
    if standing == "run":
        return Run(tool)
    return NotRun(tool, _reason(table["reason"], where))


def _reason(raw: object, where: str) -> str:
    reason = _text(raw, where, "reason")
    if len(reason.split()) < MIN_REASON_WORDS:
        raise _refusal(where, "reason", f"needs at least {MIN_REASON_WORDS} words, not {reason!r}")
    if PLACEHOLDER_REASON.search(reason):
        raise _refusal(where, "reason", f"is a placeholder, not a reason: {reason!r}")
    return reason


def _check_reader_fits(
    entry: Entry, reader: Reader, where: str, invocations: Mapping[str, Invocation]
) -> None:
    here = f"{where} reader {reader.tool}"
    invocation = invocations.get(reader.tool)
    if entry.placement is None:
        if not isinstance(reader, NotRun):
            raise _refusal(
                here,
                "standing",
                f"a file written into no project can only be not run{_runs_in(invocation)}",
            )
        return
    if not isinstance(reader, Run):
        return
    placed = _placed_at(entry.placement)
    if invocation is None:
        raise _refusal(here, "tool", f"is run, but has no [run.{reader.tool}] invocation{placed}")
    if invocation.stack not in entry.placement.stacks:
        raise _refusal(
            here,
            "tool",
            f"runs in the {invocation.stack} project, which is not among stacks {list(entry.placement.stacks)}{placed}",
        )
    if entry.placement.destination not in (*invocation.configs, *invocation.check):
        raise _refusal(
            here,
            "tool",
            f"[run.{reader.tool}] names {entry.placement.destination} in neither configs nor check{placed}",
        )


def _placed_at(placement: Placement) -> str:
    return f" (written for stacks {list(placement.stacks)} at {placement.destination})"


def _runs_in(invocation: Invocation | None) -> str:
    """Where the run tool's own invocation reads, so the destination it was meant for shows."""
    if invocation is None:
        return ""
    return (
        f" ([run.{invocation.tool}] runs in the {invocation.stack} project and reads "
        f"configs {list(invocation.configs)} and check {list(invocation.check)})"
    )


# -- Reading a raw value as what it must be ------------------------------------------------------


def _refusal(where: str, key: str, problem: str) -> InventoryError:
    return InventoryError(f"{where}: {key} {problem}")


def _check_keys(
    table: Mapping[str, Any], where: str, required: tuple[str, ...], optional: tuple[str, ...] = ()
) -> None:
    for key in required:
        if key not in table:
            raise _refusal(where, key, "is missing")
    for key in table:
        if key not in (*required, *optional):
            raise _refusal(where, key, "is not a key this table can hold")


def _subtables(raw: Mapping[str, Any], name: str) -> dict[str, Any]:
    return _table(raw.get(name, {}), f"the inventory [{name}]")


def _table(raw: object, where: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise InventoryError(f"{where}: must be a table")
    return raw


def _list(raw: object, where: str, key: str) -> list[Any]:
    if not isinstance(raw, list):
        raise _refusal(where, key, "must be a list")
    return raw


def _text(raw: object, where: str, key: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise _refusal(where, key, "must be a non-empty string")
    return raw


def _optional_text(raw: object, where: str, key: str) -> str | None:
    return None if raw is None else _text(raw, where, key)


def _texts(raw: object, where: str, key: str) -> tuple[str, ...]:
    return tuple(_text(item, where, key) for item in _list(raw, where, key))


def _texts_by_name(raw: object, where: str, key: str) -> tuple[tuple[str, str], ...]:
    table = _table(raw, f"{where} {key}")
    return tuple((name, _text(value, f"{where} {key}", name)) for name, value in table.items())

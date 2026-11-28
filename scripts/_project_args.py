"""The arguments of `praxion-project`: every verb and option of the public contract, and which
of them may be given together.

Parsing is argparse re-pointed at the usage grammar: an error raises a `UsageProblem` carrying
its wire code, so a bad option, an illegal combination and an option the verb does not take all
leave through the one exit contract. What each option does is the verb's business; this module
only says what was asked.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from typing import NoReturn

from _exit_contract import (
    UsageError,
)
from _project_messages import SHORT_USAGE

VERBS = ("init", "status", "plan", "apply", "upgrade", "remove", "list")
DEPTH_RANGE = range(1, 9)


class UsageProblem(UsageError):  # noqa: N818 -- named for what it carries, a problem with its wire code
    """A usage error with the wire code, cause and fixes the message grammar needs."""

    def __init__(self, code: str, cause: str, *fixes: str, why: str = "") -> None:
        super().__init__(cause)
        self.code, self.cause, self.why, self.fixes = code, cause, why, fixes


# --- Arguments --------------------------------------------------------------------------------


class _Parser(argparse.ArgumentParser):
    """Argparse, with its error path re-pointed at the usage grammar: it raises instead of
    printing its own usage and exiting."""

    def error(self, message: str) -> NoReturn:
        raise UsageProblem("usage", f"{message}.", why=SHORT_USAGE)


ANSWER_FLAGS: Mapping[str, str] = {
    "mode": "--mode",
    "profile": "--profile",
    "with_ids": "--with",
    "without_ids": "--without",
    "placement": "--placement",
    "shadow": "--shadow",
    "share": "--share",
    "brief": "--brief",
}
SURFACE_FLAGS: Mapping[str, str] = {"take": "--take", "keep": "--keep"}
PROFILES = ("minimal", "standard", "all")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="praxion-project", add_help=False, allow_abbrev=False)
    verbs = parser.add_subparsers(dest="verb", required=True, parser_class=_Parser)

    def add(name: str, *, answers: bool = False, surfaces: bool = False) -> argparse.ArgumentParser:
        sub = verbs.add_parser(name, add_help=False, allow_abbrev=False)
        sub.add_argument("-C", dest="directory")
        sub.add_argument("--json", action="store_true")
        sub.add_argument("--quiet", "-q", action="store_true")
        sub.add_argument("--verbose", "-v", action="store_true")
        if answers:
            _add_answer_options(sub)
        if surfaces:
            sub.add_argument("--take", action="append", default=[])
            sub.add_argument("--keep", action="append", default=[])
        return sub

    def safety(sub: argparse.ArgumentParser, *, allow_dirty: bool = False) -> None:
        sub.add_argument("--dry-run", action="store_true")
        sub.add_argument("--expect")
        if allow_dirty:
            sub.add_argument("--allow-dirty", action="store_true")

    init = add("init", answers=True)
    init.add_argument("target")
    safety(init)
    add("status").add_argument("--committed-only", action="store_true")
    plan = add("plan", answers=True, surfaces=True)
    plan.add_argument("--local-only", action="store_true")
    plan.add_argument("--restore-record", nargs="?", const="", default=None)
    plan.add_argument("--diff")
    apply = add("apply", answers=True, surfaces=True)
    apply.add_argument("--local-only", action="store_true")
    apply.add_argument("--restore-record", nargs="?", const="", default=None)
    safety(apply, allow_dirty=True)
    upgrade = add("upgrade", answers=True, surfaces=True)
    upgrade.add_argument("--all", action="store_true")
    safety(upgrade, allow_dirty=True)
    remove = add("remove")
    remove.add_argument("--local-only", action="store_true")
    remove.add_argument("--purge", action="store_true")
    remove.add_argument("--yes", "-y", action="store_true")
    safety(remove)
    listing = add("list")
    listing.add_argument("--behind", action="store_true")
    listing.add_argument("--scan")
    listing.add_argument("--depth")
    return parser


def _add_answer_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--mode")
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--with", dest="with_ids", action="append", default=[])
    parser.add_argument("--without", dest="without_ids", action="append", default=[])
    parser.add_argument("--placement")
    parser.add_argument("--shadow", action="append", default=[])
    parser.add_argument("--share", action="append", default=[])
    parser.add_argument("--brief")


def parse_arguments(words: Sequence[str]) -> argparse.Namespace:
    args = build_parser().parse_args(list(words))
    if args.json:
        args.quiet = True  # one JSON object, and nothing else on stdout
    _refuse_illegal_options(args)
    return args


def _given(args: argparse.Namespace, flags: Mapping[str, str]) -> list[str]:
    """The options of `flags` this run was given, in the table's order."""
    return [
        flag for dest, flag in flags.items() if getattr(args, dest, None) not in (None, [], False)
    ]


def _refuse_illegal_options(args: argparse.Namespace) -> None:
    """Option legality: each violation is a usage error naming both options."""
    answers = _given(args, ANSWER_FLAGS)
    surfaces = _given(args, SURFACE_FLAGS)
    if args.verb == "upgrade":
        _refuse_answers_for_upgrade(answers)
    if getattr(args, "local_only", False):
        _refuse_pair(
            "--local-only", [*answers, *(["--purge"] if getattr(args, "purge", False) else [])]
        )
    if getattr(args, "all", False):
        taken = [
            flag
            for flag, is_given in (
                ("-C", args.directory is not None),
                *((flag, True) for flag in surfaces),
                ("--expect", args.expect is not None),
            )
            if is_given
        ]
        _refuse_pair("--all", taken)
    if args.verb == "list" and args.directory is not None:
        _refuse_pair("-C", ["list"])
    if getattr(args, "diff", None) is not None:
        _refuse_pair("--diff", _options_beside_diff(args, answers, surfaces))
    if args.verb == "list":
        _check_scan_options(args)


def _refuse_answers_for_upgrade(answers: Sequence[str]) -> None:
    kept = [flag for flag in answers if flag in ("--without", "--mode", "--profile", "--placement")]
    if kept:
        raise UsageProblem(
            "answers-not-allowed",
            f"upgrade keeps this project's answers; {kept[0]} belongs to apply.",
            f"praxion-project apply {kept[0]} …",
        )


def _refuse_pair(first: str, others: Sequence[str]) -> None:
    if others:
        raise UsageProblem("illegal-combination", f"{first} cannot be used with {others[0]}.")


def _options_beside_diff(
    args: argparse.Namespace, answers: Sequence[str], surfaces: Sequence[str]
) -> list[str]:
    scope = [flag for flag in ("--local-only",) if args.local_only]
    restore = ["--restore-record"] if args.restore_record is not None else []
    return [*answers, *surfaces, *scope, *restore]


def _check_scan_options(args: argparse.Namespace) -> None:
    if args.depth is not None and args.scan is None:
        raise UsageProblem("illegal-combination", "--depth needs --scan.")
    if args.depth is not None and not (args.depth.isdigit() and int(args.depth) in DEPTH_RANGE):
        raise UsageProblem(
            "depth-out-of-range",
            f"--depth must be a whole number from 1 to 8 (got {args.depth}).",
        )

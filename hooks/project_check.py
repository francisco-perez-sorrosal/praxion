"""The SessionStart project check: where a managed project stands against this plugin.

Started by `gate_project_check.sh` as `python3 -S project_check.py <top-level>`, only in a
repository whose git top-level holds `.ai-state/`, with the SessionStart event on stdin. A
project is behind when it has no stamp (a record directory from before stamps), a stamp with
no `schema` key (version 1: no baselines), or a stamp whose recorded contract is older than
the plugin's `CONTRACT_VERSION`, which advances exactly when what the contract renders does.
A stamp a newer plugin wrote reads as current: nothing here can bring a project backwards.

A project that is behind gets a line naming `/upgrade-project`. A project that is not behind
but whose clone lacks its local machinery (the hooks, the shim and the merge driver: files a
clone never inherits) gets a line naming `praxion-project apply`. The user sees one
`systemMessage` and the model receives one `additionalContext`; on `compact` only the model's
line is given, since the user saw the line when the conversation began.

Prints nothing when the project is current and complete, and nothing when anything fails:
stdout of a SessionStart hook is added to the model's context, so a hook with nothing true to
say says nothing. Reads files only (no git process, no network); writes nothing.

Stdlib only, Python 3.9-safe (a stock `python3`), and `-S`: its one import of Praxion is the
plugin's `_contract_version`, a leaf that imports nothing.
"""

from __future__ import annotations

import enum
import json
import re
import shutil
import sys
from pathlib import Path

STAMP_PATH = Path(".ai-state") / ".praxion-onboard.json"
PLUGIN_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
VERSION_PATTERN = re.compile(r"\d+(?:\.\d+)*")

# Checklist: `scripts/_project_stamp.py` owns the stamp's schema number and
# `scripts/_contract_machinery.py` the hook names and the merge driver's key. This check cannot
# import either (`-S`, one import of Praxion), so `test_project_check.py` holds each copy equal
# to its owner: a change there fails there.
STAMP_SCHEMA = 2
HOOK_FILES = (
    "praxion-run",
    "pre-commit",
    "post-merge",
    "post-commit",
    "post-checkout",
    "post-rewrite",
)
MERGE_DRIVER_ENTRY = ('merge "observations-jsonl"', "driver")
HOOKS_PATH_ENTRY = ("core", "hookspath")

COMMAND = "praxion-project"
COMPACT_SOURCE = "compact"
NOTICE_PREFIX = "Praxion notice:"
APPLY_WITH_COMMAND = f"`{COMMAND} apply` (or /onboard-project)"
APPLY_WITH_SKILL_ONLY = "/onboard-project"


class Standing(enum.Enum):
    CURRENT = "current"
    BEHIND = "behind"


class Fix(enum.Enum):
    """What a project needs: the plugin's newer files, or this clone's own machinery."""

    UPGRADE = "upgrade"
    APPLY = "apply"


def main(argv: list[str]) -> int:
    try:
        top_level = Path(argv[1])
        source = read_event_source(sys.stdin.read())
        fix = fix_needed(top_level)
        if fix is not None:
            print(json.dumps(announcement(fix, source, shutil.which(COMMAND) is not None)))
    except Exception:  # noqa: BLE001 -- a check that cannot read the project has nothing to say
        return 0
    return 0


def fix_needed(top_level: Path) -> Fix | None:
    """The fix a project needs, `None` when it is current and its clone is complete. A project
    behind the plugin is named first: upgrading it brings its local machinery along."""
    if standing_of(read_stamp(top_level), plugin_contract()) is Standing.BEHIND:
        return Fix.UPGRADE
    if not has_local_machinery(top_level):
        return Fix.APPLY
    return None


def announcement(fix: Fix, source: str, command_available: bool) -> dict:
    """The hook's output: a `systemMessage` of at most 200 characters for the user (none on
    `compact`) and an `additionalContext` of at most 280 for the model, naming the same fix."""
    if fix is Fix.UPGRADE:
        user_line = (
            "Praxion: this project is behind the installed plugin. "
            "Run /upgrade-project to bring it current."
        )
        model_line = (
            f"{NOTICE_PREFIX} this project is behind the installed plugin. "
            "Tell the user to run /upgrade-project to bring it current."
        )
    else:
        how = APPLY_WITH_COMMAND if command_available else APPLY_WITH_SKILL_ONLY
        user_line = (
            f"Praxion: this clone's local hooks are incomplete, so some of its checks may not run. "
            f"Run {how} to install them."
        )
        model_line = (
            f"{NOTICE_PREFIX} this clone's local Praxion hooks are incomplete. "
            f"Tell the user to run {how} to install them."
        )
    document: dict = {
        "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": model_line}
    }
    if source != COMPACT_SOURCE:
        document["systemMessage"] = user_line
    return document


def read_event_source(event_text: str) -> str:
    """The `source` of the SessionStart event: `startup`, `resume`, `clear`, `compact` or `fork`."""
    event = json.loads(event_text)
    if not isinstance(event, dict) or not isinstance(event.get("source"), str):
        raise ValueError("the event must be an object with a string `source`")
    return event["source"]


def standing_of(stamp_text: str | None, current_contract: str) -> Standing:
    """Where a project stands, from its stamp's text (`None` when there is no stamp file).

    Reads a stamp as `_project_stamp.parse_stamp` does, which `test_project_check.py` holds
    over every stamp shape: no `schema` is a legacy stamp, behind; a schema or a contract newer
    than ours is ahead, so current here.

    Raises `ValueError` for a stamp that is not a JSON object, a schema that is not a whole
    number from `STAMP_SCHEMA`, or a recorded contract that is not dotted integers: no standing
    can be told from it.
    """
    if stamp_text is None:
        return Standing.BEHIND
    document = json.loads(stamp_text)
    if not isinstance(document, dict):
        raise ValueError("the stamp must be a JSON object")
    if "schema" not in document:
        return Standing.BEHIND
    schema = document["schema"]
    if isinstance(schema, bool) or not isinstance(schema, int) or schema < STAMP_SCHEMA:
        raise ValueError(f"schema must be a whole number from {STAMP_SCHEMA}, got {schema!r}")
    recorded = version_key(document.get("contract"))
    if schema == STAMP_SCHEMA and recorded < version_key(current_contract):
        return Standing.BEHIND
    return Standing.CURRENT


def version_key(version: object) -> tuple[int, ...]:
    if not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version):
        raise ValueError(f"a contract version is dotted integers, got {version!r}")
    return tuple(int(part) for part in version.split("."))


def has_local_machinery(top_level: Path) -> bool:
    """Whether this clone holds the hook files and the merge driver `apply` installs.

    Read as files: the common git directory's `config`, and the hooks directory it names
    (`core.hooksPath`, else `hooks/`). Raises `OSError` when the repository cannot be read.
    """
    common_dir = common_git_directory(top_level)
    entries = config_entries((common_dir / "config").read_text(encoding="utf-8"))
    configured = entries.get(HOOKS_PATH_ENTRY)
    hooks_dir = top_level / Path(configured).expanduser() if configured else common_dir / "hooks"
    has_merge_driver = bool(entries.get(MERGE_DRIVER_ENTRY))
    return has_merge_driver and all((hooks_dir / name).is_file() for name in HOOK_FILES)


def common_git_directory(top_level: Path) -> Path:
    """The git directory holding the clone's config and hooks: `.git`, or, in a linked worktree
    (where `.git` is a file naming the worktree's own directory), the directory that one names
    as common."""
    dot_git = top_level / ".git"
    if dot_git.is_dir():
        return dot_git
    pointer = dot_git.read_text(encoding="utf-8").strip().removeprefix("gitdir:").strip()
    worktree_dir = top_level / pointer  # an absolute pointer replaces `top_level` in the join
    common_pointer = worktree_dir / "commondir"
    if not common_pointer.is_file():
        return worktree_dir
    return (worktree_dir / common_pointer.read_text(encoding="utf-8").strip()).resolve()


def config_entries(config_text: str) -> dict[tuple[str, str], str]:
    """The `key = value` lines of a git config file, keyed by (section header, key), both
    lower-cased, a quoted value unquoted. Only what `git config` writes is read: no includes."""
    entries: dict[tuple[str, str], str] = {}
    section = ""
    for line in (raw.strip() for raw in config_text.splitlines()):
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
        elif "=" in line and not line.startswith(("#", ";")):
            key, _, value = line.partition("=")
            entries[(section, key.strip().lower())] = value.strip().strip('"')
    return entries


def read_stamp(top_level: Path) -> str | None:
    try:
        return (top_level / STAMP_PATH).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def plugin_contract() -> str:
    sys.path.insert(0, str(PLUGIN_SCRIPTS))
    from _contract_version import CONTRACT_VERSION  # noqa: PLC0415 -- the path is set just above

    return CONTRACT_VERSION


if __name__ == "__main__":
    sys.exit(main(sys.argv))

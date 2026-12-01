"""The commit gate's judge of the shared state: a shell commit is refused after a disturbance.

`hooks/commit_gate.sh --blocking scripts/shared_state.py` starts `shared_state.py` under
`PRAXION_COMMIT_PAYLOAD=1` with a PreToolUse Bash payload on stdin, for a call that may record a
commit. `shared_state.py` hands that case to `judge_commit` here. The gate reads no part of the
payload: it judges the checkout the hook runs in (the git toplevel of the working directory), so
`git -C OTHER commit` is judged against this checkout, a declared limit shared with the other
commit gates.

The split between failing open and failing closed is the point of the module:

* Up to the decision "does this checkout hold an active reference" every failure passes the commit
  with one stderr line. A defect there must not block commits in every managed project, and most
  projects hold no reference at all.
* Once a reference is known to be active, a state the check cannot read (an entry, the common
  directory, the reference or its log) refuses like a disturbance: a check that cannot tell never
  reports clean.

A refusal is the short report on stdout, which `commit_gate.sh` replays on stderr, kept under
`REFUSAL_LINE_CAP` lines (the wrapper shows 40). It names entries, never their contents.

Failing open reaches the loading too: `shared_state.py` guards its first-party imports, so a module
that raises while they load (one missing from an install, a syntax error in a sibling) passes the
commit with one stderr line, while every other entry of that file still fails loudly.

Declared limit: a defect in `shared_state.py` itself, before that guard (a syntax error in the file,
a stdlib module that cannot import), exits 1 with a traceback, which `--blocking` turns into a
refusal; the command line, the verbs and the gate share that one file, so the gate cannot be split
from it.

Stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Optional

from _repo_root import git_toplevel_from_cwd, is_plugin_cache_path
from _shared_state import UnreadableReferenceError
from _shared_state_capture import CommonDirUnresolvedError
from _shared_state_report import CAUSE
from _shared_state_store import StoreError, active_references

EXIT_PASS = 0
EXIT_REFUSE = 1

# Below the wrapper's 40-line cap, so the hint, the report and the pointer to the rest all show.
REFUSAL_LINE_CAP = 30

# What a check on an active reference may fail with: the state or its keep cannot be read.
CANNOT_READ = (
    StoreError,
    CommonDirUnresolvedError,
    UnreadableReferenceError,
    OSError,
    ValueError,
)

# One pipeline's check: its exit code (0 clean, 1 disturbed) and the short report it printed.
CheckPipeline = Callable[[Path, str], tuple[int, str]]


def judge_commit(check: CheckPipeline) -> int:
    """Exit 0 to let the commit go on, 1 to refuse it (`--blocking` turns that into the block)."""
    try:
        root, slugs = _active_pipelines()
    except Exception as error:  # noqa: BLE001  # a defect before the decision passes, loudly
        _say(
            f"cannot tell whether this checkout holds a shared-state reference ({error}); passing."
        )
        return EXIT_PASS
    outcomes = (_check_one(check, root, slug) for slug in slugs)
    refusals = [text for text in outcomes if text is not None]
    if not refusals:
        return EXIT_PASS
    sys.stdout.write(_capped("\n".join(refusals)) + "\n")
    return EXIT_REFUSE


def _active_pipelines() -> tuple[Path, tuple[str, ...]]:
    """The checkout and the slugs of its pipelines that hold an active reference."""
    root = git_toplevel_from_cwd()
    if root is None or is_plugin_cache_path(root):
        return Path.cwd(), ()
    return root, active_references(root)


def _check_one(check: CheckPipeline, root: Path, slug: str) -> Optional[str]:  # noqa: UP045
    """The refusal text for one active pipeline, or `None` when its state matches."""
    try:
        code, text = check(root, slug)
    except CANNOT_READ as error:
        return f"{CAUSE}: the shared state of {slug} cannot be read ({error}); it is not passed."
    if code == EXIT_PASS:
        return None
    # The exit code decides, never the text: a check that refuses without a word still refuses.
    return text.rstrip("\n") or f"{CAUSE}: the check of {slug} exited {code} and printed no report."


def _capped(text: str) -> str:
    lines = text.splitlines()
    if len(lines) <= REFUSAL_LINE_CAP:
        return text
    shown = lines[: REFUSAL_LINE_CAP - 1]
    rest = len(lines) - len(shown)
    return "\n".join(
        [*shown, f"{rest} more line(s) in the disturbance report kept in the pipeline."]
    )


def _say(message: str) -> None:
    print(f"shared_state gate: {message}", file=sys.stderr)

"""Hand a `praxion-project` run to the Praxion checkout it was started in.

The command is installed from one checkout while a person may start it in another, a worktree of
Praxion itself for one. Its verbs must then read and write the checkout being worked in, so the
run goes to that checkout's own `scripts/praxion-project`. The environment marker makes the
hand-off happen once: the copy it reaches runs in place, whichever checkout it was started in.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from _git_runner import git_output
from _project_snapshot import PLUGIN_MANIFEST, _names_praxion

HANDED_OFF_MARKER = "PRAXION_PROJECT_HANDED_OFF"
TOOL_RELATIVE_PATH = Path("scripts") / "praxion-project"


def reexec_target(
    start_toplevel: Path | None, tool_checkout: Path, environ: Mapping[str, str]
) -> Path | None:
    """The command to hand the run to, or `None` to run in place. Both paths are resolved by the
    caller; the decision reads only the manifest of the start checkout, never the tool's tree."""
    if environ.get(HANDED_OFF_MARKER):
        return None
    if start_toplevel is None or start_toplevel == tool_checkout:
        return None
    if not _names_praxion(start_toplevel / PLUGIN_MANIFEST):
        return None
    return start_toplevel / TOOL_RELATIVE_PATH


def hand_off(argv: list[str], tool_path: Path) -> None:
    """Replace this process with the other checkout's command when one applies; return when the
    run stays here. `tool_path` is this running copy, resolved."""
    environ = os.environ
    target = reexec_target(_toplevel_of(Path.cwd()), tool_path.resolve().parent.parent, environ)
    if target is None or not target.is_file():
        return
    os.execve(str(target), [str(target), *argv], {**environ, HANDED_OFF_MARKER: "1"})


def _toplevel_of(start: Path) -> Path | None:
    toplevel = git_output(start, "rev-parse", "--show-toplevel")
    return None if toplevel is None else Path(toplevel).resolve()

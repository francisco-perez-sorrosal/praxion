"""The surfaces another installer owns that `praxion-project remove` takes out by running that
installer's uninstaller: which rows they are, and the run.

An `External` row that names an uninstaller (the Codex and Cursor rows) is a committed surface of
the project, so `--local-only` runs none of them. Each command is the one the contract names, run
from the plugin root with the project's directory in it, and it runs in the project root. The
uninstallers run before `remove` writes anything, so one that fails leaves the project as it was.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from _exit_contract import EXIT_OK, EnvironmentProblem
from _project_answers import Answers
from _project_contract import Contract
from _project_render import ExternalRow
from _project_report import external_rows
from _project_snapshot import ProjectSnapshot


def planned_uninstalls(
    contract: Contract, answers: Answers, snapshot: ProjectSnapshot, *, local_only: bool
) -> tuple[ExternalRow, ...]:
    """The external rows the removal takes out by their own uninstaller; none under `local_only`,
    which leaves every committed surface be."""
    if local_only:
        return ()
    return tuple(row for row in external_rows(contract, answers, snapshot) if row.uninstaller)


class UninstallFailed(EnvironmentProblem):
    """An uninstaller another installer owns did not finish. It runs before Praxion edits
    anything, so a second `remove` starts from the project as it was."""

    code = "uninstall-failed"

    def __init__(self, row: ExternalRow, reason: str) -> None:
        super().__init__(f"uninstalling {row.id} failed ({reason}).")
        self.cause = f"uninstalling {row.id} failed ({reason})."
        self.why = "Nothing of Praxion's was removed."
        self.fixes = (
            f"run it to see why: {row.uninstaller}",
            "resolve the cause, then: praxion-project remove   (it finishes the job)",
        )


def run_uninstalls(
    rows: Sequence[ExternalRow],
    root: Path,
    plugin_root: Path,
    environ: Mapping[str, str] | None,
) -> None:
    """Run each row's uninstaller in the project root, in order, stopping at the first that
    fails. Its words are the command as the contract names it, run from the plugin root, so a
    word that names a file there is read as that file."""
    for row in rows:
        words = [_in_plugin(word, plugin_root) for word in shlex.split(row.uninstaller or "")]
        try:
            done = subprocess.run(
                words,
                cwd=root,
                capture_output=True,
                text=True,
                env={**os.environ, **(environ or {})},
            )
        except OSError as error:
            raise UninstallFailed(row, error.strerror or str(error)) from error
        if done.returncode != EXIT_OK:
            raise UninstallFailed(row, _why_it_failed(done))


def _in_plugin(word: str, plugin_root: Path) -> str:
    candidate = plugin_root / word
    return str(candidate) if not Path(word).is_absolute() and candidate.is_file() else word


def _why_it_failed(done: subprocess.CompletedProcess[str]) -> str:
    said = [line.strip() for line in (done.stderr or done.stdout).splitlines() if line.strip()]
    return f"exit {done.returncode}: {said[-1]}" if said else f"exit {done.returncode}"

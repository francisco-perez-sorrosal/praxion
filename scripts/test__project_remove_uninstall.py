"""`praxion-project remove` for the surfaces another installer owns: a row that names an
uninstaller (the Codex and Cursor rows) is listed with its command by `--dry-run` and run in the
project root by a confirmed removal; a failed one stops the removal naming the row; a row with
none is left alone, and `--local-only` runs none of them.

Every run is a scratch repository under `tmp_path` with a home of its own, a `PATH` that starts
with recording stand-ins for the tools an installer could reach, and a fixture plugin root whose
`install.sh` records where and how it was called, so the real installers never run.
"""

from __future__ import annotations

import io
import json
import os
import shutil
from pathlib import Path

import pytest
from _exit_contract import EXIT_ACTIONABLE, EXIT_ENVIRONMENT, EXIT_OK, EXIT_REFUSED
from _project_cli import main

# The helpers of the committed-surfaces tests, which build the same repositories.
from test__project_remove import STATE, git, set_up, tree_of

REAL_ROOT = Path(__file__).resolve().parent.parent
OUTSIDE_CHECKOUT = {".git", ".claude", ".ai-work", ".ai-state", "install.sh", "scripts"}
STAND_IN_TOOLS = ("claude", "brew", "npm", "launchctl")
RECORDER = '#!/bin/sh\nprintf \'%s|%s\\n\' "$PWD" "$*" >> "$INSTALL_RECORD"\n'
UNINSTALLER_EXIT = "UNINSTALLER_EXIT"
FAILING_REASON = "no write access to the Codex config"


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The whole machine one run sees: the home and the config under `tmp_path`, stand-ins first
    on `PATH`, and the file the fixture installer records into."""
    home = tmp_path / "home"
    bin_dir = tmp_path / "bin"
    home.mkdir()
    bin_dir.mkdir()
    for tool in STAND_IN_TOOLS:
        (bin_dir / tool).write_text(RECORDER)
        (bin_dir / tool).chmod(0o755)
    environ = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"),
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "INSTALL_RECORD": str(tmp_path / "install-record"),
    }
    for name, value in environ.items():
        monkeypatch.setenv(name, value)
    return environ


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    """Praxion's own tree, linked, but for an `install.sh` that only records its call and exits
    with `UNINSTALLER_EXIT`; `scripts/` is a directory of its own so the tool resolves here."""
    root = tmp_path / "plugin"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    for entry in REAL_ROOT.iterdir():
        if entry.name not in OUTSIDE_CHECKOUT:
            (root / entry.name).symlink_to(entry)
    for entry in (REAL_ROOT / "scripts").iterdir():
        if entry.name != "praxion-project":
            (scripts / entry.name).symlink_to(entry)
    shutil.copy(REAL_ROOT / "scripts" / "praxion-project", scripts / "praxion-project")
    installer = root / "install.sh"
    installer.write_text(
        RECORDER + f'[ -z "${UNINSTALLER_EXIT}" ] || {{ echo "{FAILING_REASON}" >&2; '
        f'exit "${UNINSTALLER_EXIT}"; }}\n'
    )
    installer.chmod(0o755)
    return root


def calls(machine: dict[str, str]) -> list[tuple[str, str]]:
    """The (working directory, arguments) of each call the fixture installer recorded."""
    record = Path(machine["INSTALL_RECORD"])
    if not record.exists():
        return []
    return [tuple(line.split("|", 1)) for line in record.read_text().splitlines()]


def invoke(
    machine: dict[str, str], plugin: Path, repo: Path, *argv: str, **more_environ: str
) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(
        list(argv),
        tool_path=plugin / "scripts" / "praxion-project",
        cwd=repo,
        environ={**machine, **more_environ},
        stdin=io.StringIO(),
        stdout=out,
        stderr=err,
    )
    return status, out.getvalue(), err.getvalue()


def remove(
    machine: dict[str, str], plugin: Path, repo: Path, *argv: str, **more_environ: str
) -> tuple[int, str, str]:
    return invoke(machine, plugin, repo, "remove", *argv, **more_environ)


def a_project(machine: dict[str, str], *capabilities: str) -> Path:
    options = [word for name in capabilities for word in ("--with", name)]
    return set_up(Path(machine["HOME"]), *options)


def uninstall_command(repo: Path, target: str) -> str:
    return f"install.sh {target} {repo} --uninstall"


def test_a_dry_run_lists_each_uninstaller_with_its_command_and_runs_none(machine, plugin):
    repo = a_project(machine, "codex", "cursor")
    before = tree_of(repo)

    status, text, err = remove(machine, plugin, repo, "--dry-run")
    _, as_json, _ = remove(machine, plugin, repo, "--dry-run", "--json")

    assert status == EXIT_ACTIONABLE, err
    assert "Uninstalled by their own installers (2)" in text
    assert f"run: {uninstall_command(repo, 'codex')}" in text
    assert uninstall_command(repo, "cursor") in text
    listed = {row["id"]: row for row in json.loads(as_json)["uninstall"]}
    assert listed["codex"]["uninstaller"] == uninstall_command(repo, "codex")
    assert listed["cursor"]["capability"] == "cursor"
    assert calls(machine) == []
    assert tree_of(repo) == before


def test_a_confirmed_removal_runs_each_uninstaller_in_the_project_root(machine, plugin):
    repo = a_project(machine, "codex", "cursor")

    status, _, err = remove(machine, plugin, repo, "--yes")

    assert status == EXIT_OK, err
    ran = calls(machine)
    assert {where for where, _ in ran} == {str(repo.resolve())}
    assert sorted(how for _, how in ran) == [
        f"codex {repo} --uninstall",
        f"cursor {repo} --uninstall",
    ]
    assert not (repo / STATE).exists()


def test_a_failed_uninstaller_fails_the_removal_naming_the_row_and_changes_nothing(machine, plugin):
    repo = a_project(machine, "codex")
    before = tree_of(repo)

    status, out, err = remove(machine, plugin, repo, "--yes", **{UNINSTALLER_EXIT: "3"})

    assert status == EXIT_ENVIRONMENT
    assert "uninstalling codex failed" in out + err
    assert FAILING_REASON in out + err
    assert calls(machine), "the uninstaller must have been tried"
    assert tree_of(repo) == before


def test_a_removal_that_failed_on_an_uninstaller_is_finished_by_running_it_again(machine, plugin):
    repo = a_project(machine, "codex")
    remove(machine, plugin, repo, "--yes", **{UNINSTALLER_EXIT: "3"})

    status, _, err = remove(machine, plugin, repo, "--yes")

    assert status == EXIT_OK, err
    assert not (repo / STATE).exists()


def test_an_approval_of_another_plan_refuses_before_any_uninstaller_runs(machine, plugin):
    repo = a_project(machine, "codex")

    status, _, _ = remove(machine, plugin, repo, "--yes", "--expect", "sha256:not-the-plan")

    assert status == EXIT_REFUSED
    assert calls(machine) == []


def test_a_missing_installer_fails_the_removal_naming_the_row(machine, plugin):
    repo = a_project(machine, "codex")
    (plugin / "install.sh").unlink()

    status, out, err = remove(machine, plugin, repo, "--yes")

    assert status == EXIT_ENVIRONMENT
    assert "codex" in out + err
    assert (repo / STATE).is_dir()


def test_a_project_holding_only_rows_with_no_uninstaller_has_none_to_run(machine, plugin):
    repo = a_project(machine, "aac")
    _, held, _ = invoke(machine, plugin, repo, "status", "--json")
    _, planned, _ = remove(machine, plugin, repo, "--dry-run", "--json")

    status, _, err = remove(machine, plugin, repo, "--yes")

    assert {"aac-diagram-kit", "aac-architecture-workflow"} <= {
        row["id"] for row in json.loads(held)["external"]
    }
    assert "uninstall" not in json.loads(planned)
    assert status == EXIT_OK, err
    assert calls(machine) == []


def test_only_the_rows_with_an_uninstaller_run_among_several_external_rows(machine, plugin):
    repo = a_project(machine, "aac", "codex")

    status, _, err = remove(machine, plugin, repo, "--yes")

    assert status == EXIT_OK, err
    assert [how for _, how in calls(machine)] == [f"codex {repo} --uninstall"]


def test_local_only_runs_no_uninstaller_because_the_rows_are_committed(machine, plugin):
    repo = a_project(machine, "codex")
    _, as_json, _ = remove(machine, plugin, repo, "--dry-run", "--local-only", "--json")
    assert "uninstall" not in json.loads(as_json)

    status, _, err = remove(machine, plugin, repo, "--yes", "--local-only")

    assert status == EXIT_OK, err
    assert calls(machine) == []
    assert (repo / STATE).is_dir()


def test_a_project_kept_by_git_commits_nothing_when_the_uninstallers_ran(machine, plugin):
    repo = a_project(machine, "codex")
    head = git(repo, "rev-parse", "HEAD")

    status, _, err = remove(machine, plugin, repo, "--yes")

    assert status == EXIT_OK, err
    assert git(repo, "rev-parse", "HEAD") == head

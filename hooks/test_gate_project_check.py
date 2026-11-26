"""Tests for `hooks/gate_project_check.sh`, the SessionStart gate in front of the project check.

Cites: rules/swe/gate-liveness.md. The gate has a skip path (no interpreter starts, nothing is
printed) and a pass path (the check starts), and each is proven here over real repositories
built under `tmp_path`. The gate runs beside a spy `project_check.py`, so the tests see whether
the check was started without running it. A parity test holds the gate's answer equal to
`hooks/_project_scope.locate` over the same trees.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import NamedTuple

import pytest
from _project_scope import locate

HOOKS_DIR = Path(__file__).resolve().parent
GATE_NAME = "gate_project_check.sh"
STARTED = "PROJECT_CHECK_STARTED"
SPY = f"import sys\nprint('{STARTED}', sys.argv[1])\nprint(sys.stdin.read(), end='')\n"
STAMP = ".praxion-onboard.json"
OPT_OUT = "PRAXION_DISABLE_PROJECT_NUDGE"
GIT = ("git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false")


class Tree(NamedTuple):
    """A directory a session may start in, and its git top-level (`None`: no repository)."""

    cwd: Path
    top: Path | None


def _git(directory: Path, *args: str) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(
        [*GIT, "-C", str(directory), *args],
        check=True,
        capture_output=True,
        env={**env, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull},
    )


def _repository(path: Path) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q")
    return path


def _record(directory: Path, *, stamp: bool = True) -> Path:
    directory.mkdir(parents=True)
    (directory / "observations.jsonl").write_text("{}\n")
    if stamp:
        (directory / STAMP).write_text('{"schema": 2}\n')
    return directory


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    """The gate copied beside a spy check, the way the plugin lays them out."""
    hooks = tmp_path / "plugin" / "hooks"
    hooks.mkdir(parents=True)
    gate = hooks / GATE_NAME
    gate.write_text((HOOKS_DIR / GATE_NAME).read_text())
    gate.chmod(0o755)
    (hooks / "project_check.py").write_text(SPY)
    return gate


def run_gate(
    gate: Path,
    tree_cwd: Path,
    *,
    env: dict | None = None,
    event_cwd: bool = True,
    process_cwd: Path | None = None,
):
    """Run the gate with the event naming `tree_cwd`; the process starts in `process_cwd`, by
    default the same directory."""
    environment = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != OPT_OUT}
    environment.update(env or {})
    event = {"hook_event_name": "SessionStart", "source": "startup"}
    if event_cwd:
        event["cwd"] = str(tree_cwd)
    return subprocess.run(
        [str(gate)],
        input=json.dumps(event),
        cwd=process_cwd or tree_cwd,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def starts_the_check(result: subprocess.CompletedProcess) -> bool:
    return STARTED in result.stdout


def _is_silent(result: subprocess.CompletedProcess) -> bool:
    return result.returncode == 0 and result.stdout == "" and result.stderr == ""


# The trees: each name is one way a session meets a project, built under tmp_path.


def _root(tmp_path: Path) -> Tree:
    top = _repository(tmp_path / "root")
    _record(top / ".ai-state")
    return Tree(top, top)


def _subdirectory(tmp_path: Path) -> Tree:
    top = _root(tmp_path).cwd
    below = top / "src" / "pkg"
    below.mkdir(parents=True)
    return Tree(below, top)


def _linked_worktree(tmp_path: Path) -> Tree:
    top = _repository(tmp_path / "origin")
    _record(top / ".ai-state")
    _git(top, "add", ".")
    _git(top, "commit", "-q", "-m", "state")
    worktree = tmp_path / "linked"
    _git(top, "worktree", "add", "-q", str(worktree), "-b", "side")
    return Tree(worktree, worktree)


def _sidecar_mount(tmp_path: Path) -> Tree:
    top = _repository(tmp_path / "sidecar")
    _record(top / ".praxion-state" / ".ai-state")
    (top / ".ai-state").symlink_to(Path(".praxion-state") / ".ai-state")
    return Tree(top, top)


def _dangling_mount_link(tmp_path: Path) -> Tree:
    top = _repository(tmp_path / "dangling")
    (top / ".ai-state").symlink_to(Path(".praxion-state") / ".ai-state")
    return Tree(top, top)


def _record_without_stamp(tmp_path: Path) -> Tree:
    top = _repository(tmp_path / "old")
    _record(top / ".ai-state", stamp=False)
    return Tree(top, top)


def _unmanaged_repository(tmp_path: Path) -> Tree:
    top = _repository(tmp_path / "plain")
    return Tree(top, top)


def _not_a_repository(tmp_path: Path) -> Tree:
    directory = tmp_path / "loose"
    directory.mkdir()
    return Tree(directory, None)


def _nested_repository(tmp_path: Path) -> Tree:
    outer = _root(tmp_path).cwd
    inner = _repository(outer / "vendor" / "inner")
    return Tree(inner, inner)


def _nested_record_directory(tmp_path: Path) -> Tree:
    top = _repository(tmp_path / "monorepo")
    sub = top / "service"
    _record(sub / ".ai-state")
    return Tree(sub, top)


MANAGED = {
    "root": _root,
    "subdirectory": _subdirectory,
    "linked-worktree": _linked_worktree,
    "sidecar-mount": _sidecar_mount,
    "record-without-stamp": _record_without_stamp,
}
UNMANAGED = {
    "unmanaged-repository": _unmanaged_repository,
    "not-a-repository": _not_a_repository,
    "dangling-mount-link": _dangling_mount_link,
    "nested-repository": _nested_repository,
    "nested-record-directory": _nested_record_directory,
}


@pytest.mark.parametrize("build", MANAGED.values(), ids=MANAGED.keys())
def test_gate_starts_the_check_in_a_managed_project(plugin, tmp_path, build) -> None:
    tree = build(tmp_path)

    result = run_gate(plugin, tree.cwd)

    assert result.returncode == 0
    assert starts_the_check(result), result
    started_with = result.stdout.split()[1]
    assert Path(started_with).resolve() == tree.top.resolve()


@pytest.mark.parametrize("build", UNMANAGED.values(), ids=UNMANAGED.keys())
def test_gate_prints_nothing_and_starts_nothing_elsewhere(plugin, tmp_path, build) -> None:
    tree = build(tmp_path)

    result = run_gate(plugin, tree.cwd)

    assert _is_silent(result), result


@pytest.mark.parametrize(
    "build", [*MANAGED.values(), *UNMANAGED.values()], ids=[*MANAGED, *UNMANAGED]
)
def test_gate_answers_as_the_scope_locator_does_at_the_top_level(plugin, tmp_path, build) -> None:
    tree = build(tmp_path)
    served = locate(str(tree.top or tree.cwd)) is not None

    result = run_gate(plugin, tree.cwd)

    assert starts_the_check(result) == served, (served, result)


def test_gate_leaves_a_record_directory_below_the_top_level_alone(plugin, tmp_path) -> None:
    tree = _nested_record_directory(tmp_path)

    assert locate(str(tree.cwd)) is not None
    assert _is_silent(run_gate(plugin, tree.cwd))


def test_gate_passes_the_event_on_to_the_check(plugin, tmp_path) -> None:
    tree = _root(tmp_path)

    result = run_gate(plugin, tree.cwd)

    assert '"hook_event_name": "SessionStart"' in result.stdout
    assert '"source": "startup"' in result.stdout


def test_gate_falls_back_to_its_own_directory_when_the_event_names_none(plugin, tmp_path) -> None:
    tree = _root(tmp_path)

    result = run_gate(plugin, tree.cwd, event_cwd=False)

    assert starts_the_check(result)


def test_gate_reads_the_directory_the_event_names_not_its_own(plugin, tmp_path) -> None:
    managed = _root(tmp_path)
    elsewhere = _not_a_repository(tmp_path)

    result = run_gate(plugin, managed.cwd, process_cwd=elsewhere.cwd)

    assert starts_the_check(result), result
    assert Path(result.stdout.split()[1]).resolve() == managed.top.resolve()


def test_gate_stays_silent_when_the_event_names_a_directory_that_is_not_managed(
    plugin, tmp_path
) -> None:
    managed = _root(tmp_path)
    elsewhere = _not_a_repository(tmp_path)

    result = run_gate(plugin, elsewhere.cwd, process_cwd=managed.cwd)

    assert _is_silent(result), result


@pytest.mark.parametrize("value", ["1", "true", "TRUE", "Yes"])
def test_gate_is_silent_when_the_opt_out_is_set(plugin, tmp_path, value) -> None:
    tree = _root(tmp_path)

    assert _is_silent(run_gate(plugin, tree.cwd, env={OPT_OUT: value}))


@pytest.mark.parametrize("value", ["", "0", "false"])
def test_gate_runs_when_the_opt_out_is_not_truthy(plugin, tmp_path, value) -> None:
    tree = _root(tmp_path)

    assert starts_the_check(run_gate(plugin, tree.cwd, env={OPT_OUT: value}))


def test_gate_is_executable() -> None:
    assert os.access(HOOKS_DIR / GATE_NAME, os.X_OK)


def test_gate_is_registered_once_for_every_session_start() -> None:
    registered = json.loads((HOOKS_DIR / "hooks.json").read_text())["hooks"]
    placements = [
        (event, group["matcher"], hook)
        for event, groups in registered.items()
        for group in groups
        for hook in group["hooks"]
        if GATE_NAME in hook["command"]
    ]

    assert len(placements) == 1, placements
    event, matcher, hook = placements[0]
    assert (event, matcher) == ("SessionStart", "")
    assert hook["command"] == "${CLAUDE_PLUGIN_ROOT}/hooks/" + GATE_NAME
    assert hook["async"] is False
    assert registered["SessionStart"][-1]["hooks"] == [hook]

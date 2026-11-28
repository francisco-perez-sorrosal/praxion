"""`install.sh --uninstall` takes `--yes`, `--purge` and `--dry-run`, and every one honors `HOME`.

A plain uninstall lists what it would remove, read from the home just then, and asks once;
`--yes` answers that one question and never one about a shared tool. The declared user data
(sidecar repositories, the project registry, Phoenix data, launcher recipes) is listed and kept
unless `--purge` is given. `--dry-run` prints the same list and changes nothing.

Each scenario installs from a stand-in copy of the shipped tree into a scratch `HOME` under
`tmp_path` (with `CLAUDE_CONFIG_DIR`, `XDG_CONFIG_HOME` and `GIT_CONFIG_GLOBAL` inside it), with
`claude`, `brew` and `npm` stand-ins first on `PATH`, so no run reaches the real home, package
manager or plugin registry. A purge deletes user data, so every run asserts its home is under
`tmp_path` first.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc
from tests.e2e.drivers import machine_uninstall as mu

PLUGIN_REMOVAL_WORDS = ("uninstall", "remove")
OWNED_QUESTION = "Remove everything listed above?"
USER_DATA_FOLDERS = (".praxion", ".phoenix", ".config/praxion-parallel")
USER_DATA_PATHS = (
    ".praxion/sidecars/demo/notes.md",
    ".phoenix/phoenix.db",
    ".config/praxion-parallel/recipes.json",
)


@pytest.fixture
def m(tmp_path: Path) -> mu.Machine:
    machine = mu.machine(tmp_path)
    # The sandbox strips CLAUDE* variables and leaves XDG_CONFIG_HOME as the host has it.
    inside_the_home = {
        "XDG_CONFIG_HOME": str(machine.home / ".config"),
        "CLAUDE_CONFIG_DIR": str(machine.home / ".claude"),
    }
    return _confine(mu.Machine(machine.sb.with_env(**inside_the_home), machine.checkout), tmp_path)


@pytest.fixture
def installed(m) -> mu.Machine:
    result = mu.install(m)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    return m


def _confine(machine: mu.Machine, tmp_path: Path) -> mu.Machine:
    """Fails unless every location an uninstall could touch is inside `tmp_path`."""
    env = machine.sb.env
    assert machine.home.is_relative_to(tmp_path), "the run must get a scratch home"
    for variable in ("XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR", "GIT_CONFIG_GLOBAL"):
        assert Path(env[variable]).is_relative_to(machine.home), f"{variable} must be in the home"
    return machine


def _run(
    machine: mu.Machine, *args: str, stdin: str = "", env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(machine.checkout / "install.sh"), *args],
        input=stdin,
        cwd=machine.sb.scratch,
        env={**machine.sb.env, **(env or {})},
        capture_output=True,
        text=True,
        timeout=300,
    )


def _said(result: subprocess.CompletedProcess[str]) -> str:
    return result.stdout + result.stderr


def _seed_user_data(root: Path, content: str = "the person's own data\n") -> None:
    for relative in USER_DATA_PATHS:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def _seeded(content: str) -> dict[str, str]:
    return dict.fromkeys(USER_DATA_PATHS, content)


def _user_data_in(root: Path) -> dict[str, str]:
    """The seeded files that exist under `root`, by relative path, with their text."""
    return {r: (root / r).read_text() for r in USER_DATA_PATHS if (root / r).is_file()}


def _links_into_praxion(machine: mu.Machine) -> list[Path]:
    links = list((machine.home / ".claude" / "rules").rglob("*"))
    links += list((machine.home / ".local" / "bin").glob("*"))
    return [link for link in links if link.is_symlink()]


def _plugin_removals(machine: mu.Machine) -> list[str]:
    return [c for c in lc.claude_calls(machine.sb) if any(w in c for w in PLUGIN_REMOVAL_WORDS)]


# -- --yes and the one question ---------------------------------------------------------------


def test_yes_removes_what_praxion_owns_without_a_question(installed):
    assert _links_into_praxion(installed), "the install should have linked rules and scripts"

    result = _run(installed, "--uninstall", "--yes")

    assert result.returncode == 0, _said(result)[-2000:]
    assert OWNED_QUESTION not in result.stdout
    assert _links_into_praxion(installed) == []


def test_a_plain_uninstall_with_no_answer_removes_nothing_and_succeeds(installed):
    before = mu.home_state(installed)
    removals_before = len(_plugin_removals(installed))

    result = _run(installed, "--uninstall")

    assert result.returncode == 0, _said(result)[-2000:]
    assert OWNED_QUESTION in result.stdout
    assert "Nothing was removed" in result.stdout
    assert mu.home_state(installed) == before
    assert len(_plugin_removals(installed)) == removals_before


def test_a_plain_uninstall_asks_once_and_a_typed_yes_removes(installed):
    result = _run(installed, "--uninstall", stdin="y\n")

    assert result.returncode == 0, _said(result)[-2000:]
    assert result.stdout.count(OWNED_QUESTION) == 1
    assert _links_into_praxion(installed) == []


# -- --dry-run ----------------------------------------------------------------------------------


def test_a_dry_run_lists_what_it_would_remove_and_changes_nothing(installed):
    _seed_user_data(installed.home)
    before = mu.home_state(installed)
    removals_before = len(_plugin_removals(installed))

    result = _run(installed, "--uninstall", "--dry-run")

    assert result.returncode == 0, _said(result)[-2000:]
    assert "rule links in ~/.claude/rules" in result.stdout
    assert "script links in ~/.local/bin" in result.stdout
    assert str(installed.home / ".phoenix") in result.stdout
    assert mu.home_state(installed) == before
    assert len(_plugin_removals(installed)) == removals_before


def test_the_inventory_is_read_from_the_home_each_time(installed):
    first = _run(installed, "--uninstall", "--dry-run")
    _run(installed, "--uninstall", "--yes")

    second = _run(installed, "--uninstall", "--dry-run")

    assert "rule links in ~/.claude/rules" in first.stdout
    assert "rule links in ~/.claude/rules" not in second.stdout


# -- --purge ------------------------------------------------------------------------------------


def test_the_declared_user_data_is_listed_and_kept_without_a_purge(installed):
    _seed_user_data(installed.home)

    result = _run(installed, "--uninstall", "--yes")

    assert result.returncode == 0, _said(result)[-2000:]
    assert _user_data_in(installed.home) == _seeded("the person's own data\n")
    assert all(str(installed.home / folder) in result.stdout for folder in USER_DATA_FOLDERS)


def test_a_purge_deletes_the_declared_user_data(installed):
    _seed_user_data(installed.home)

    result = _run(installed, "--uninstall", "--yes", "--purge")

    assert result.returncode == 0, _said(result)[-2000:]
    assert _user_data_in(installed.home) == {}


def test_a_purge_leaves_a_neighbouring_home_and_stray_locations_untouched(installed, tmp_path):
    neighbour = tmp_path / "neighbour-home"
    _seed_user_data(neighbour, "someone else's data\n")
    _seed_user_data(installed.home)
    elsewhere = {
        "PRAXION_SIDECAR_ROOT": str(neighbour / ".praxion" / "sidecars"),
        "XDG_CONFIG_HOME": str(neighbour / ".config"),
    }
    neighbour_before = mu.home_state(
        mu.Machine(installed.sb.with_env(HOME=str(neighbour)), installed.checkout)
    )

    result = _run(installed, "--uninstall", "--yes", "--purge", env=elsewhere)

    neighbour_after = mu.home_state(
        mu.Machine(installed.sb.with_env(HOME=str(neighbour)), installed.checkout)
    )
    assert result.returncode == 0, _said(result)[-2000:]
    assert neighbour_after == neighbour_before
    assert _user_data_in(installed.home) == {}


@pytest.mark.parametrize(
    "arguments",
    [("--purge",), ("--yes",), ("cursor", "--uninstall", "--purge")],
    ids=["purge-alone", "yes-alone", "purge-for-another-target"],
)
def test_a_flag_that_has_nothing_to_widen_is_refused_before_anything_runs(installed, arguments):
    _seed_user_data(installed.home)
    before = mu.home_state(installed)

    result = _run(installed, *arguments)

    assert result.returncode != 0
    assert "--purge" in _said(result) or "--yes" in _said(result)
    assert mu.home_state(installed) == before


# -- the other targets run their parts through the same runner --------------------------------


def test_a_failed_part_of_another_target_is_named_and_stops_the_run(installed, tmp_path):
    shared_tools = tmp_path / "shared-tool-stand-ins"
    shared_tools.mkdir()
    for name, body in {
        "scc": "exit 0\n",
        "brew": 'case "$1" in list) exit 0;; *) exit 1;; esac\n',
    }.items():
        tool = shared_tools / name
        tool.write_text("#!/bin/sh\n" + body)
        tool.chmod(0o755)
    machine = _confine(
        mu.Machine(
            installed.sb.with_env(PATH=f"{shared_tools}{os.pathsep}{installed.sb.env['PATH']}"),
            installed.checkout,
        ),
        tmp_path,
    )

    result = _run(machine, "cursor", "--uninstall", "--yes", stdin="y\n")

    assert result.returncode != 0
    assert "The uninstall stopped at: scc" in _said(result)
    assert "the Python tooling" not in _said(result)

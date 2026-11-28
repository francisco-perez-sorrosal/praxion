"""`install.sh code --complete-uninstall` is the marketplace spelling of `--uninstall`.

The command `/praxion-complete-uninstall` hands over runs the one ordered sequence the clone
install's `--uninstall` runs: the same inventory, the same single question, the same `--yes` and
`--purge`, and the plugin removed last. Each scenario installs from a stand-in copy of the shipped
tree into a scratch `HOME` under `tmp_path`, with `claude`, `brew` and `npm` stand-ins first on
`PATH`, so no run reaches the real home, package manager or plugin registry. A purge deletes user
data, so every run asserts its home is under `tmp_path` first.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.e2e.drivers import machine_uninstall as mu

OWNED_QUESTION = "Remove everything listed above?"
USER_DATA_FILE = ".praxion/sidecars/demo/notes.md"


@pytest.fixture
def installed(tmp_path: Path) -> mu.Machine:
    machine = mu.machine(tmp_path)
    assert machine.home.is_relative_to(tmp_path), "the run must get a scratch home"
    result = mu.install(machine)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    return machine


def _complete_uninstall(
    machine: mu.Machine, *args: str, stdin: str = ""
) -> subprocess.CompletedProcess[str]:
    assert machine.home.is_relative_to(machine.sb.scratch), "the run must get a scratch home"
    return subprocess.run(
        ["bash", str(machine.checkout / "install.sh"), "code", "--complete-uninstall", *args],
        input=stdin,
        cwd=machine.sb.scratch,
        env=machine.sb.env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def _links_into_praxion(machine: mu.Machine) -> list[Path]:
    links = list((machine.home / ".claude" / "rules").rglob("*"))
    links += list((machine.home / ".local" / "bin").glob("*"))
    return [link for link in links if link.is_symlink()]


def _plugin_removals(machine: mu.Machine) -> list[str]:
    return mu.plugin_removal_calls(machine, since=0)


def _seed_user_data(machine: mu.Machine) -> Path:
    data = machine.home / USER_DATA_FILE
    data.parent.mkdir(parents=True, exist_ok=True)
    data.write_text("the person's own data\n")
    return data


def test_a_confirmed_run_removes_the_links_and_the_plugin_last(installed):
    assert _links_into_praxion(installed), "the install should have linked rules and scripts"

    result = _complete_uninstall(installed, "--yes")

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert _links_into_praxion(installed) == []
    assert len(_plugin_removals(installed)) >= 1
    assert mu.praxion_rule_links_when_the_plugin_was_removed(installed) == 0


def test_a_run_nobody_answers_asks_once_and_removes_nothing(installed):
    before = mu.home_state(installed)

    result = _complete_uninstall(installed)

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert result.stdout.count(OWNED_QUESTION) == 1
    assert "Nothing was removed" in result.stdout
    assert mu.home_state(installed) == before
    assert _plugin_removals(installed) == []


def test_a_dry_run_lists_what_it_would_remove_and_changes_nothing(installed):
    before = mu.home_state(installed)

    result = _complete_uninstall(installed, "--dry-run")

    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1500:]
    assert "rule links in ~/.claude/rules" in result.stdout
    assert mu.home_state(installed) == before
    assert _plugin_removals(installed) == []


def test_user_data_is_kept_without_a_purge_and_deleted_with_one(installed):
    data = _seed_user_data(installed)

    kept = _complete_uninstall(installed, "--yes")
    assert kept.returncode == 0, kept.stdout[-2000:] + kept.stderr[-1500:]
    assert data.read_text() == "the person's own data\n"

    purged = _complete_uninstall(installed, "--yes", "--purge")
    assert purged.returncode == 0, purged.stdout[-2000:] + purged.stderr[-1500:]
    assert not data.exists()


@pytest.mark.parametrize("target", ["desktop", "cursor"])
def test_another_target_refuses_the_marketplace_spelling(installed, target):
    before = mu.home_state(installed)

    result = subprocess.run(
        ["bash", str(installed.checkout / "install.sh"), target, "--complete-uninstall"],
        input="",
        cwd=installed.sb.scratch,
        env=installed.sb.env,
        capture_output=True,
        text=True,
        timeout=300,
    )

    assert result.returncode != 0
    assert "only supported with 'code'" in result.stdout + result.stderr
    assert mu.home_state(installed) == before
    assert _plugin_removals(installed) == []

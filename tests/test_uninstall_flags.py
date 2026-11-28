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
import shutil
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
    [
        ("--purge",),
        ("--yes",),
        ("cursor", "--uninstall", "--purge"),
        ("cursor", "--uninstall", "--yes"),
        ("codex", "--uninstall", "--yes"),
        ("desktop", "--uninstall", "--yes"),
    ],
    ids=[
        "purge-alone",
        "yes-alone",
        "purge-for-cursor",
        "yes-for-cursor",
        "yes-for-codex",
        "yes-for-desktop",
    ],
)
def test_a_flag_that_has_nothing_to_widen_is_refused_before_anything_runs(installed, arguments):
    _seed_user_data(installed.home)
    before = mu.home_state(installed)

    result = _run(installed, *arguments)

    assert result.returncode != 0
    assert "--purge" in _said(result) or "--yes" in _said(result)
    assert mu.home_state(installed) == before


# -- a purge never deletes outside the home --------------------------------------------------


def _outside_sentinel(tmp_path: Path, *parts: str) -> Path:
    """A file in a folder beside the home that no uninstall of the home may touch."""
    sentinel = tmp_path.joinpath("outside", *parts)
    sentinel.parent.mkdir(parents=True)
    sentinel.write_text("not the home's\n")
    return sentinel


def _purge(machine: mu.Machine, xdg_config_home: Path) -> subprocess.CompletedProcess[str]:
    return _run(
        machine, "--uninstall", "--yes", "--purge", env={"XDG_CONFIG_HOME": str(xdg_config_home)}
    )


@pytest.mark.parametrize("separator", ["\n", "\t"], ids=["newline", "tab"])
def test_a_config_folder_holding_a_line_or_field_separator_refuses_the_uninstall(
    installed, separator
):
    # The declared user data travels as tab-separated lines: a separator in the variable would
    # split the path and could purge another folder of the home, here the person's documents.
    documents = installed.home / "Documents"
    documents.mkdir()
    (documents / "letter.txt").write_text("the person's own\n")
    _seed_user_data(installed.home)
    seeded = _user_data_in(installed.home)

    result = _purge(installed, Path(f"{documents}{separator}foo"))

    assert result.returncode != 0, _said(result)[-2000:]
    assert "holds a tab or a newline, so nothing is uninstalled" in _said(result)
    assert (documents / "letter.txt").read_text() == "the person's own\n"
    assert _user_data_in(installed.home) == seeded


def test_a_config_folder_that_leaves_the_home_by_dotdot_is_named_and_kept(installed, tmp_path):
    sentinel = _outside_sentinel(tmp_path, "config", "praxion-parallel", "recipes.json")
    _seed_user_data(installed.home)
    config_folder = installed.home / ".config"
    leaving = config_folder / os.path.relpath(sentinel.parents[1], config_folder)
    assert ".." in leaving.parts
    assert leaving.resolve() == sentinel.parents[1].resolve()

    result = _purge(installed, leaving)

    assert result.returncode == 0, _said(result)[-2000:]
    assert sentinel.read_text() == "not the home's\n"
    assert f"{leaving}/praxion-parallel, outside {installed.home}, never touched" in result.stdout
    assert _user_data_in(installed.home) == {}


@pytest.mark.parametrize("link_name", ["linked-config", ".config"])
def test_a_config_folder_that_is_a_symlink_out_of_the_home_is_named_and_kept(
    installed, tmp_path, link_name
):
    sentinel = _outside_sentinel(tmp_path, "config", "praxion-parallel", "recipes.json")
    _seed_user_data(installed.home)
    link = installed.home / link_name
    shutil.rmtree(link, ignore_errors=True)
    link.symlink_to(sentinel.parents[1])

    result = _purge(installed, link)

    assert result.returncode == 0, _said(result)[-2000:]
    assert sentinel.read_text() == "not the home's\n"
    assert f"{link}/praxion-parallel, outside {installed.home}, never touched" in result.stdout


def test_a_config_folder_inside_the_home_is_purged(installed, tmp_path):
    sentinel = _outside_sentinel(tmp_path, "config", "praxion-parallel", "recipes.json")
    inside = installed.home / "custom-config"
    recipes = inside / "praxion-parallel" / "recipes.json"
    recipes.parent.mkdir(parents=True)
    recipes.write_text("recipes\n")

    result = _purge(installed, inside)

    assert result.returncode == 0, _said(result)[-2000:]
    assert not recipes.parent.exists()
    assert sentinel.read_text() == "not the home's\n"


@pytest.mark.parametrize("bad_home", ["", "/", "//", "///"], ids=["empty", "root", "two", "three"])
def test_an_uninstall_with_a_home_that_is_empty_or_the_root_is_refused_whole(
    installed, tmp_path, bad_home
):
    sentinel = _outside_sentinel(tmp_path, "sentinel.txt")
    before = mu.home_state(installed)
    removals_before = len(_plugin_removals(installed))

    preview = _run_with_bad_home(installed, tmp_path, bad_home, "--uninstall", "--dry-run")

    assert preview.returncode != 0
    assert "nothing is uninstalled" in _said(preview)
    assert "Removed, as found" not in preview.stdout
    purge = _run_with_bad_home(installed, tmp_path, bad_home, "--uninstall", "--yes", "--purge")
    assert purge.returncode != 0
    assert "nothing is uninstalled" in _said(purge)
    assert "Removed, as found" not in purge.stdout
    assert sentinel.read_text() == "not the home's\n"
    assert mu.home_state(installed) == before
    assert len(_plugin_removals(installed)) == removals_before


def test_a_preview_says_when_the_project_registry_is_not_readable(installed):
    registry = installed.home / ".praxion" / "projects.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text("{ this is not json")

    result = _run(installed, "--uninstall", "--dry-run")

    assert result.returncode == 0, _said(result)[-2000:]
    assert "registry is not readable" in result.stdout


def _run_with_bad_home(
    machine: mu.Machine, tmp_path: Path, bad_home: str, *args: str
) -> subprocess.CompletedProcess[str]:
    """Runs from the scratch folder with every other location inside the scratch home."""
    assert machine.sb.scratch.is_relative_to(tmp_path), "the run must start in a scratch folder"
    assert bad_home in ("", "/", "//", "///"), "only a home that must be refused comes here"
    return _run(_confine(machine, tmp_path), *args, env={"HOME": bad_home})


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

    result = _run(machine, "cursor", "--uninstall", stdin="y\n")

    assert result.returncode != 0
    assert "The uninstall stopped at: scc" in _said(result)
    assert "the Python tooling" not in _said(result)

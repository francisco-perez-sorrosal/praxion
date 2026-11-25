"""Unit tests for `_contract_machinery.py` -- the local machinery rows and the `praxion-run` shim.

The rows are judged against the code that already owns each name (the hook installer, the sidecar
CLI), so a drift fails here. The shim is run for real under every POSIX shell the machine has,
`/bin/dash` included: it is what git's hooks execute on a Debian-family machine.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import _contract_machinery as machinery
import _project_surface as surface
import _sidecar_init
import _sidecar_link
import install_git_hooks
import pytest
from _contract_version import CONTRACT_VERSION

PLUGIN_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "claude" / "project-contract" / "templates").is_dir()
)
SHIM = PLUGIN_ROOT / machinery.SHIM_TEMPLATE
FINALIZE_HOOK = PLUGIN_ROOT / machinery.FINALIZE_HOOK_TEMPLATE

SHELLS = [
    pytest.param(shell, id=Path(shell).name)
    for shell in ("/bin/sh", "/bin/dash")
    if Path(shell).exists()
]
PROBE = "probe.sh"
PRAXION_ENTRY = "praxion@bit-agora"
RETIRED_ENTRY = "i-am@bit-agora"
PYTHON_PROBE = "probe.py"
REFUSAL_FIX_LINES = [
    "  Fix: install the Praxion plugin (claude plugin install praxion@bit-agora --scope user), "
    "then retry.",
    "  If this project no longer uses Praxion, delete the hook or merge driver that called this.",
    "  To commit once without a commit gate: git commit --no-verify",
]


@pytest.fixture(scope="module")
def rows() -> dict[str, Any]:
    return {spec.id: spec for spec in machinery.machinery_surfaces()}


# --- the rows ------------------------------------------------------------------------------


def test_every_hook_slot_the_installer_writes_is_a_row_beside_the_shim(
    rows: dict[str, Any],
) -> None:
    slots = {
        spec.policy.name for spec in rows.values() if isinstance(spec.policy, surface.HookSlot)
    }

    assert slots == {*install_git_hooks.ALL_HOOK_NAMES, machinery.SHIM_NAME}
    assert machinery.FINALIZE_HOOK_NAMES == install_git_hooks.FINALIZE_HOOK_NAMES


def test_the_rows_are_local_machinery_with_unique_ids(rows: dict[str, Any]) -> None:
    specs = machinery.machinery_surfaces()

    assert len(rows) == len(specs)
    assert {(spec.scope, spec.klass) for spec in specs} == {
        (surface.Scope.LOCAL, surface.Klass.MACHINERY)
    }


def test_the_merge_driver_row_sets_the_installed_key_and_calls_the_shim(
    rows: dict[str, Any],
) -> None:
    policy = rows["merge-driver"].policy

    assert policy.key == _sidecar_init.OBSERVATIONS_DRIVER_KEY
    assert policy.value_template == ('"{{PRAXION_RUN}}" merge_driver_observations.py %O %A %B')


def test_the_sidecar_links_are_the_default_shadows_and_only_apply_under_sidecar(
    rows: dict[str, Any],
) -> None:
    links = {
        spec.policy.path: spec.policy.target
        for spec in rows.values()
        if isinstance(spec.policy, surface.Link)
    }
    link_placements = {
        spec.placements for spec in rows.values() if isinstance(spec.policy, surface.Link)
    }

    assert links == {
        path: _sidecar_link.shadow_target(path) for path in _sidecar_init.DEFAULT_SHADOWS
    }
    assert link_placements == {frozenset({surface.Placement.SIDECAR})}


def test_the_shim_is_new_in_its_release_and_the_hooks_changed_form_in_it(
    rows: dict[str, Any],
) -> None:
    assert (rows["hook-shim"].since, rows["hook-shim"].changed_in) == (CONTRACT_VERSION,) * 2
    assert rows["hook-post-merge"].changed_in == CONTRACT_VERSION


def test_no_local_surface_pins_a_versioned_plugin_path(rows: dict[str, Any]) -> None:
    versioned = re.compile(r"plugins/cache|/praxion/\d|\d+\.\d+\.\d+")
    texts = [
        machinery.MERGE_DRIVER_VALUE_TEMPLATE,
        SHIM.read_text(encoding="utf-8"),
        FINALIZE_HOOK.read_text(encoding="utf-8"),
        *(spec.policy.target for spec in rows.values() if isinstance(spec.policy, surface.Link)),
    ]

    assert [text for text in texts if versioned.search(text)] == []


# --- the finalize hook template --------------------------------------------------------------


@pytest.mark.parametrize("shell", SHELLS)
def test_a_finalize_hook_hands_praxion_run_its_own_name_and_git_arguments(
    tmp_path: Path, shell: str
) -> None:
    hooks_dir = tmp_path / "hooks"
    hooks_dir.mkdir()
    hook = hooks_dir / "post-checkout"
    hook.write_text(FINALIZE_HOOK.read_text(encoding="utf-8"), encoding="utf-8")
    fake_shim = hooks_dir / machinery.SHIM_NAME
    fake_shim.write_text('#!/bin/sh\necho "$PRAXION_HOOK_NAME $*"\n', encoding="utf-8")
    fake_shim.chmod(0o755)

    result = subprocess.run(
        [shell, str(hook), "old", "new", "1"], capture_output=True, text=True, check=False
    )

    assert result.stdout == "post-checkout git-finalize-hook.sh old new 1\n"


def test_the_finalize_hook_template_is_three_lines() -> None:
    assert len(FINALIZE_HOOK.read_text(encoding="utf-8").splitlines()) == 3


# --- the shim ------------------------------------------------------------------------------


def _write_probe(scripts_dir: Path, label: str) -> None:
    scripts_dir.mkdir(parents=True)
    probe = scripts_dir / PROBE
    probe.write_text(f'#!/bin/sh\necho "{label}" "$@"\n', encoding="utf-8")
    probe.chmod(0o755)


def _checkout(path: Path, label: str | None) -> Path:
    """A git repository; a Praxion checkout (with a probe script) when `label` is given."""
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    if label is not None:
        (path / ".claude-plugin").mkdir()
        (path / ".claude-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
        _write_probe(path / "scripts", label)
    return path


def _install_plugin(home: Path, plugin_dir: Path, entry: str = PRAXION_ENTRY) -> None:
    _write_probe(plugin_dir / "scripts", "plugin")
    registry = home / ".claude" / "plugins" / "installed_plugins.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(
        json.dumps({"plugins": {entry: [{"installPath": str(plugin_dir)}]}}), encoding="utf-8"
    )


def _run_shim(
    shell: str,
    cwd: Path,
    home: Path,
    *args: str,
    path: str | None = None,
    config_dir: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    ambient = {"CLAUDE_CONFIG_DIR"}
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_") and key not in ambient
    }
    env["HOME"] = str(home)
    if path is not None:
        env["PATH"] = path
    if config_dir is not None:
        env["CLAUDE_CONFIG_DIR"] = str(config_dir)
    return subprocess.run(
        [shell, str(SHIM), *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


@pytest.mark.parametrize("shell", SHELLS)
def test_in_a_praxion_checkout_the_shim_runs_the_checkouts_own_script(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "praxion", "checkout")

    result = _run_shim(shell, repo, home, PROBE, "a b", "c")

    assert (result.returncode, result.stdout) == (0, "checkout a b c\n")


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("entry", [PRAXION_ENTRY, RETIRED_ENTRY])
def test_elsewhere_the_shim_runs_the_installed_plugins_script(
    tmp_path: Path, home: Path, shell: str, entry: str
) -> None:
    repo = _checkout(tmp_path / "project", None)
    _install_plugin(home, tmp_path / "installed", entry)

    result = _run_shim(shell, repo, home, PROBE, "x")

    assert (result.returncode, result.stdout) == (0, "plugin x\n")


@pytest.mark.parametrize("shell", SHELLS)
def test_a_praxion_checkout_wins_over_the_installed_plugin(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "praxion", "checkout")
    _install_plugin(home, tmp_path / "installed")

    result = _run_shim(shell, repo, home, PROBE)

    assert result.stdout == "checkout\n"


def _write_registry(home: Path, text: str) -> None:
    registry = home / ".claude" / "plugins" / "installed_plugins.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(text, encoding="utf-8")


@pytest.fixture(
    params=["no-registry", "malformed-registry", "plugin-without-the-script"],
)
def unresolvable_home(request: pytest.FixtureRequest, tmp_path: Path, home: Path) -> Path:
    if request.param == "malformed-registry":
        _write_registry(home, "{not json")
    if request.param == "plugin-without-the-script":
        empty_plugin = tmp_path / "empty-plugin"
        (empty_plugin / "scripts").mkdir(parents=True)
        entry = {"plugins": {PRAXION_ENTRY: [{"installPath": str(empty_plugin)}]}}
        _write_registry(home, json.dumps(entry))
    return home


@pytest.mark.parametrize("shell", SHELLS)
def test_a_gate_the_shim_cannot_resolve_is_refused_with_its_cause_and_fix(
    tmp_path: Path, unresolvable_home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)

    result = _run_shim(shell, repo, unresolvable_home, "check_id_citation_discipline.py")

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.splitlines() == [
        "praxion-run: cannot run check_id_citation_discipline.py: this repository is not a "
        "Praxion checkout and no installed Praxion plugin provides "
        "scripts/check_id_citation_discipline.py "
        "(registry: ~/.claude/plugins/installed_plugins.json).",
        *REFUSAL_FIX_LINES,
    ]


@pytest.mark.parametrize("shell", SHELLS)
def test_a_finalize_hook_the_shim_cannot_resolve_warns_once_and_lets_git_go_on(
    tmp_path: Path, unresolvable_home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)

    result = _run_shim(shell, repo, unresolvable_home, "git-finalize-hook.sh")

    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr.splitlines() == [
        "praxion-run: skipped git-finalize-hook.sh: this repository is not a Praxion checkout "
        "and no installed Praxion plugin provides scripts/git-finalize-hook.sh "
        "(registry: ~/.claude/plugins/installed_plugins.json). "
        "Reinstall the Praxion plugin to restore Praxion's git hooks."
    ]


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("bad_name", ["", "../escape.sh", "scripts/probe.sh"])
def test_a_script_name_that_is_not_a_bare_file_name_is_a_usage_error(
    tmp_path: Path, home: Path, shell: str, bad_name: str
) -> None:
    repo = _checkout(tmp_path / "praxion", "checkout")

    result = _run_shim(shell, repo, home, bad_name)

    assert result.returncode == 2
    assert result.stderr.startswith("praxion-run: usage: praxion-run <script-name>")


@pytest.fixture
def path_with_only_git(tmp_path: Path) -> str:
    """A PATH holding `git` alone, so `python3` is really missing."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "git").symlink_to(shutil.which("git") or "git")
    return str(bin_dir)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_gate_run_without_python3_is_refused_naming_the_missing_interpreter(
    tmp_path: Path, home: Path, shell: str, path_with_only_git: str
) -> None:
    repo = _checkout(tmp_path / "project", None)

    result = _run_shim(
        shell, repo, home, "check_id_citation_discipline.py", path=path_with_only_git
    )

    assert result.returncode == 1
    assert result.stderr.splitlines() == [
        "praxion-run: cannot run check_id_citation_discipline.py: python3 is not on PATH, "
        "and this repository is not a Praxion checkout.",
        *REFUSAL_FIX_LINES,
    ]


@pytest.mark.parametrize("shell", SHELLS)
def test_a_finalize_hook_run_without_python3_warns_once_and_lets_git_go_on(
    tmp_path: Path, home: Path, shell: str, path_with_only_git: str
) -> None:
    repo = _checkout(tmp_path / "project", None)

    result = _run_shim(shell, repo, home, "git-finalize-hook.sh", path=path_with_only_git)

    assert result.returncode == 0
    assert result.stderr.splitlines() == [
        "praxion-run: skipped git-finalize-hook.sh: python3 is not on PATH, and this repository "
        "is not a Praxion checkout. Reinstall the Praxion plugin to restore Praxion's git hooks."
    ]


def _write_python_probe(scripts_dir: Path) -> None:
    """A Python script without the execute bit, as a checkout may keep it."""
    scripts_dir.mkdir(parents=True, exist_ok=True)
    probe = scripts_dir / PYTHON_PROBE
    probe.write_text("import sys\nprint('python', *sys.argv[1:])\n", encoding="utf-8")
    probe.chmod(0o644)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_python_script_runs_through_the_interpreter_whatever_its_mode(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "praxion", "checkout")
    _write_python_probe(repo / "scripts")

    result = _run_shim(shell, repo, home, PYTHON_PROBE, "a", "b")

    assert (result.returncode, result.stdout) == (0, "python a b\n")


@pytest.mark.parametrize("shell", SHELLS)
def test_a_python_script_in_a_checkout_without_python3_is_refused_naming_the_interpreter(
    tmp_path: Path, home: Path, shell: str, path_with_only_git: str
) -> None:
    repo = _checkout(tmp_path / "praxion", "checkout")
    _write_python_probe(repo / "scripts")

    result = _run_shim(shell, repo, home, PYTHON_PROBE, path=path_with_only_git)

    assert result.returncode == 1
    assert result.stderr.splitlines()[0] == (
        f"praxion-run: cannot run {PYTHON_PROBE}: python3 is not on PATH."
    )


# --- which registry and which install the shim reads -------------------------------------------


def _register(config_dir: Path, *installs: dict[str, str]) -> None:
    registry = config_dir / "plugins" / "installed_plugins.json"
    registry.parent.mkdir(parents=True, exist_ok=True)
    plugins = {PRAXION_ENTRY: list(installs)}
    registry.write_text(json.dumps({"plugins": plugins}), encoding="utf-8")


def _plugin_labelled(path: Path, label: str) -> str:
    """A plugin install whose probe prints `label`; its install path."""
    _write_probe(path / "scripts", label)
    return str(path)


def _user_install(path: str) -> dict[str, str]:
    return {"scope": "user", "installPath": path}


def _project_install(project: Path, path: str) -> dict[str, str]:
    return {"scope": "project", "projectPath": str(project), "installPath": path}


@pytest.mark.parametrize("shell", SHELLS)
def test_the_registry_under_claude_config_dir_is_the_one_read(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)
    config_dir = tmp_path / "config"
    _register(config_dir, _user_install(_plugin_labelled(tmp_path / "configured", "configured")))

    result = _run_shim(shell, repo, home, PROBE, config_dir=config_dir)

    assert result.stdout == "configured\n"


@pytest.mark.parametrize("shell", SHELLS)
def test_a_config_dir_without_a_registry_falls_back_to_the_home_one(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)
    _register(home / ".claude", _user_install(_plugin_labelled(tmp_path / "user", "user")))

    result = _run_shim(shell, repo, home, PROBE, config_dir=tmp_path / "empty-config")

    assert result.stdout == "user\n"


@pytest.mark.parametrize("shell", SHELLS)
def test_an_install_scoped_to_this_repository_outranks_the_user_one(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)
    user = _plugin_labelled(tmp_path / "user", "user")
    scoped = _plugin_labelled(tmp_path / "scoped", "scoped")
    _register(home / ".claude", _user_install(user), _project_install(repo, scoped))

    result = _run_shim(shell, repo, home, PROBE)

    assert result.stdout == "scoped\n"


@pytest.mark.parametrize("shell", SHELLS)
def test_an_install_scoped_to_another_repository_comes_after_the_user_one(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)
    elsewhere = _plugin_labelled(tmp_path / "elsewhere", "elsewhere")
    user = _plugin_labelled(tmp_path / "user", "user")
    other_project = _project_install(tmp_path / "other-project", elsewhere)
    _register(home / ".claude", other_project, _user_install(user))

    result = _run_shim(shell, repo, home, PROBE)

    assert result.stdout == "user\n"


@pytest.mark.parametrize("shell", SHELLS)
def test_an_install_scoped_to_another_repository_still_runs_when_it_is_the_only_one(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)
    elsewhere = _plugin_labelled(tmp_path / "elsewhere", "elsewhere")
    _register(home / ".claude", _project_install(tmp_path / "other-project", elsewhere))

    result = _run_shim(shell, repo, home, PROBE)

    assert result.stdout == "elsewhere\n"


@pytest.mark.parametrize("shell", SHELLS)
def test_the_registry_in_the_config_dir_is_read_before_the_home_one(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)
    config_dir = tmp_path / "config"
    _register(config_dir, _user_install(_plugin_labelled(tmp_path / "configured", "configured")))
    _register(home / ".claude", _project_install(repo, _plugin_labelled(tmp_path / "home", "home")))

    result = _run_shim(shell, repo, home, PROBE, config_dir=config_dir)

    assert result.stdout == "configured\n"


@pytest.mark.parametrize("shell", SHELLS)
def test_a_refusal_names_the_config_dir_registry_when_one_is_set(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)
    config_dir = tmp_path / "config"

    result = _run_shim(shell, repo, home, PROBE, config_dir=config_dir)

    assert str(config_dir / "plugins" / "installed_plugins.json") in result.stderr


@pytest.mark.parametrize("shell", SHELLS)
def test_the_merge_drivers_refusal_does_not_suggest_skipping_the_commit_gate(
    tmp_path: Path, home: Path, shell: str
) -> None:
    repo = _checkout(tmp_path / "project", None)

    result = _run_shim(shell, repo, home, "merge_driver_observations.py")

    assert result.returncode == 1
    assert "--no-verify" not in result.stderr
    assert "Fix: install the Praxion plugin" in result.stderr

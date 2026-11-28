"""`install.sh` sets Praxion's own checkout up through `praxion-project apply --local-only`.

The installer's checkout step runs the command the contract ships, so its hooks and merge
driver are what `praxion-project apply` leaves, and status reads them current. Each scenario
runs the installer's own function text under bash against a scratch Praxion-shaped checkout
under `tmp_path`, with a scratch `HOME` and a recording `pre-commit`: nothing here touches a
real checkout's `.git`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALLER = "install_claude.sh"
TOOL = "scripts/praxion-project"
# What the command reads from a checkout to set up its local machinery under the
# plugin-source profile: the manifest, the scripts, the contract and its templates (the
# language baselines under skills/*/assets among them) and the stamp.
CHECKOUT_PIECES = (
    ".claude-plugin",
    "claude",
    "lib",
    "scripts",
    INSTALLER,
    ".pre-commit-config.yaml",
    ".ai-state/.praxion-onboard.json",
)
SKILL_ASSETS = "skills/*/assets"
NOT_COPIED = shutil.ignore_patterns("__pycache__", "test_*", "project_metrics")
SETUP_FUNCTIONS = ("set_up_own_checkout", "activate_pre_commit_framework")
INSTALLER_HELPERS = 'info() { echo "info: $*"; }\nwarn() { echo "warn: $*"; }\nheader() { :; }\n'
FINALIZE_DISPATCHER = "scripts/git-finalize-hook.sh"
FINALIZE_HOOKS = ("post-merge", "post-commit", "post-checkout", "post-rewrite")
OLD_MERGE_DRIVER = "python3 scripts/merge_driver_observations.py %O %A %B"
IDENTITY = {
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}

SetUp = Callable[[Path, dict[str, str]], object]


def _ambient() -> dict[str, str]:
    kept = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GIT_", "PRAXION_")) and key != "CLAUDE_CONFIG_DIR"
    }
    return {**kept, **IDENTITY}


def _git(repo: Path, env: dict[str, str], *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], env=env, capture_output=True, text=True, check=True
    )
    return done.stdout


def _copy_in(root: Path, piece: Path) -> None:
    source, target = REPO_ROOT / piece, root / piece
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, target, ignore=NOT_COPIED)
    else:
        shutil.copy2(source, target)


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A committed Praxion-shaped checkout made of this tree's own files, built once."""
    root = tmp_path_factory.mktemp("template") / "praxion"
    assets = [path.relative_to(REPO_ROOT) for path in REPO_ROOT.glob(SKILL_ASSETS)]
    for piece in [*map(Path, CHECKOUT_PIECES), *assets]:
        _copy_in(root, piece)
    # A scratch HOME, so a global `commit.gpgsign` or `core.hooksPath` cannot reach the commit.
    env = {**_ambient(), "HOME": str(tmp_path_factory.mktemp("home"))}
    _git(root.parent, env, "init", "-q", "-b", "main", str(root))
    _git(root, env, "add", "-A")
    _git(root, env, "commit", "-q", "-m", "checkout")
    return root


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    """A scratch HOME, and a `pre-commit` on PATH that records its arguments and does nothing."""
    home = tmp_path / "home"
    stubs = tmp_path / "stubs"
    home.mkdir()
    stubs.mkdir()
    stub = stubs / "pre-commit"
    stub.write_text(f'#!/bin/sh\necho "$*" >> "{tmp_path}/pre-commit-calls.log"\n')
    stub.chmod(0o755)
    ambient = _ambient()
    return {**ambient, "HOME": str(home), "PATH": f"{stubs}{os.pathsep}{ambient['PATH']}"}


def _clone(template: Path, destination: Path, env: dict[str, str]) -> Path:
    """A fresh checkout of the template, with hooks and git config of its own."""
    _git(template.parent, env, "clone", "-q", str(template), str(destination))
    return destination


def _installer_setup_script(checkout: Path) -> str:
    text = (checkout / INSTALLER).read_text(encoding="utf-8")
    functions = [
        re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", text, re.MULTILINE | re.DOTALL).group(0)
        for name in SETUP_FUNCTIONS
    ]
    return (
        "set -eo pipefail\n"
        + INSTALLER_HELPERS
        + f'SCRIPT_DIR="{checkout}"\n'
        + "".join(functions)
        + "set_up_own_checkout\n"
    )


def run_installer_setup(checkout: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    """The installer's checkout step, started from a directory outside the checkout."""
    return subprocess.run(
        ["bash", "-c", _installer_setup_script(checkout)],
        cwd=checkout.parent,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def _tool(checkout: Path, env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["python3", TOOL, *args],
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def run_apply(checkout: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    return _tool(checkout, env, "apply")


def local_machinery(checkout: Path, env: dict[str, str]) -> dict[str, object]:
    """Every hook the checkout's hooks directory holds and every merge-driver setting."""
    hooks = checkout / ".git" / "hooks"
    files = {
        path.name: (
            f"-> {os.readlink(path)}"
            if path.is_symlink()
            else hashlib.sha256(path.read_bytes()).hexdigest(),
            os.access(path, os.X_OK),
        )
        for path in sorted(hooks.iterdir())
        if not path.name.endswith(".sample")
    }
    merge = subprocess.run(
        ["git", "-C", str(checkout), "config", "--local", "--get-regexp", r"^merge\."],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    return {"hooks": files, "merge": sorted(merge.splitlines())}


def _machinery_after(
    template: Path, tmp_path: Path, env: dict[str, str], set_up: SetUp
) -> dict[str, object]:
    """The local machinery `set_up` leaves on a fresh checkout at one fixed path."""
    checkout = _clone(template, tmp_path / "praxion", env)
    set_up(checkout, env)
    machinery = local_machinery(checkout, env)
    shutil.rmtree(checkout)
    return machinery


def _set_up_by_the_old_installer(checkout: Path, env: dict[str, str]) -> None:
    """What the installer left before it delegated: dispatcher links and a relative driver."""
    for name in FINALIZE_HOOKS:
        (checkout / ".git" / "hooks" / name).symlink_to(checkout / FINALIZE_DISPATCHER)
    _git(checkout, env, "config", "merge.observations-jsonl.name", "Observations JSONL merge")
    _git(checkout, env, "config", "merge.observations-jsonl.driver", OLD_MERGE_DRIVER)


def _upgrade_from_the_old_installer(checkout: Path, env: dict[str, str]) -> None:
    _set_up_by_the_old_installer(checkout, env)
    run_installer_setup(checkout, env)


def _drivers(machinery: dict[str, object]) -> list[str]:
    return [line for line in machinery["merge"] if ".driver " in line]


def test_the_installer_leaves_the_hooks_and_merge_driver_that_apply_leaves(
    template: Path, tmp_path: Path, env: dict[str, str]
) -> None:
    by_installer = _machinery_after(template, tmp_path, env, run_installer_setup)
    by_apply = _machinery_after(template, tmp_path, env, run_apply)

    assert by_installer == by_apply


def test_the_installer_writes_the_finalize_hooks_and_the_shim_merge_driver(
    template: Path, tmp_path: Path, env: dict[str, str]
) -> None:
    machinery = _machinery_after(template, tmp_path, env, run_installer_setup)

    assert {*FINALIZE_HOOKS, "praxion-run"} <= set(machinery["hooks"]), machinery
    assert any("praxion-run" in line for line in _drivers(machinery)), machinery


def test_after_the_installer_status_reads_every_local_surface_current(
    template: Path, tmp_path: Path, env: dict[str, str]
) -> None:
    checkout = _clone(template, tmp_path / "praxion", env)
    setup = run_installer_setup(checkout, env)

    status = _tool(checkout, env, "status", "--json")

    report = json.loads(status.stdout)
    local = {row["id"]: row["state"] for row in report["surfaces"] if row["scope"] == "local"}
    assert local, f"no local surfaces in the report\n{setup.stdout}{setup.stderr}"
    assert set(local.values()) == {"ok"}, local


def test_the_installer_still_activates_the_pre_commit_framework(
    template: Path, tmp_path: Path, env: dict[str, str]
) -> None:
    checkout = _clone(template, tmp_path / "praxion", env)

    run_installer_setup(checkout, env)

    assert (tmp_path / "pre-commit-calls.log").read_text().splitlines() == ["install"]


def test_a_checkout_the_old_installer_set_up_ends_as_a_fresh_apply_leaves_it(
    template: Path, tmp_path: Path, env: dict[str, str]
) -> None:
    upgraded = _machinery_after(template, tmp_path, env, _upgrade_from_the_old_installer)
    fresh = _machinery_after(template, tmp_path, env, run_apply)

    assert (upgraded["hooks"], _drivers(upgraded)) == (fresh["hooks"], _drivers(fresh))


def test_a_foreign_pre_commit_hook_is_backed_up_from_a_linked_worktree(
    template: Path, tmp_path: Path, env: dict[str, str]
) -> None:
    checkout = _clone(template, tmp_path / "praxion", env)
    foreign = checkout / ".git" / "hooks" / "pre-commit"
    foreign.write_text("#!/bin/sh\necho mine\n")
    foreign.chmod(0o755)
    linked = tmp_path / "linked"
    _git(checkout, env, "worktree", "add", "-q", "--detach", str(linked))

    run_installer_setup(linked, env)

    assert not foreign.exists()
    assert foreign.with_name("pre-commit.pre-praxion").read_text() == "#!/bin/sh\necho mine\n"

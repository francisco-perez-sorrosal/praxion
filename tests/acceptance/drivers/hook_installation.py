"""Driver for the surfaces that install, repair and check a project's git hooks.

Runs the existing entry points as a user or a command would, in scratch
repositories, with their own HOME, no inherited `GIT_*`, `CLAUDE*` or `PRAXION_*`
variables, and `python3` on PATH the suite's interpreter:

* the onboarding hook reconciler, `scripts/install_git_hooks.py`, in one of its
  install, heal, status and uninstall modes (plugin root: this repository);
* the project lifecycle command's `upgrade`, `status` and `plan` verbs
  (`scripts/praxion-project`), against a managed project onboarded by an earlier
  release, whose finalize hooks the verb must leave handing over to Praxion's dispatcher;
* the hook-mirror check, `scripts/check_hook_installation.py`;
* the finalize dispatcher, invoked under a name it does not serve.

A hook slot is compared across names by its shape: absent, a symlink and its
target, or a file and its body with the slot's own name masked, plus the body of
any `<name>.pre-praxion` backup beside it. Two slots treated alike have equal
shapes.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from tests.acceptance.drivers import project_lifecycle as lifecycle
from tests.acceptance.drivers.hooks import FINALIZE_HOOKS

REPO_ROOT = Path(__file__).resolve().parents[3]
RECONCILER = REPO_ROOT / "scripts" / "install_git_hooks.py"
MIRROR_CHECK = REPO_ROOT / "scripts" / "check_hook_installation.py"
DISPATCHER = REPO_ROOT / "scripts" / "git-finalize-hook.sh"
PROJECT_HOOKS = ("pre-commit", *FINALIZE_HOOKS)
EARLIER_FINALIZE_HOOKS = ("post-merge", "post-commit", "post-checkout")
EARLIER_VERSION = "0.8.0"
BACKUP_SUFFIX = ".pre-praxion"
# The run-time shim the hooks call lives beside them but is no hook slot: git never runs it.
RUNTIME_SHIM = "praxion-run"


def _env(sandbox: Path) -> dict[str, str]:
    home = sandbox / "home"
    bin_dir = sandbox / "bin"
    home.mkdir(parents=True, exist_ok=True)
    bin_dir.mkdir(parents=True, exist_ok=True)
    python3 = bin_dir / "python3"
    if not python3.exists():
        python3.symlink_to(sys.executable)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE", "PRAXION_"))}
    env.update(
        HOME=str(home),
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=str(home / ".gitconfig"),
        PATH=f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
    )
    return env


def _run(command: list[str], sandbox: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=cwd, env=_env(sandbox), capture_output=True, text=True, timeout=300
    )


def git_in(repo: Path, sandbox: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return _run(["git", *args], sandbox, repo)


def plain_repository(path: Path, sandbox: Path) -> Path:
    """An empty git repository on `main` with no hooks."""
    path.mkdir(parents=True, exist_ok=True)
    git_in(path, sandbox, "init", "-q", "-b", "main")
    hooks = path / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    for sample in hooks.glob("*.sample"):
        sample.unlink()
    return path


def reconcile(
    repo: Path, sandbox: Path, mode: str, *extra: str
) -> subprocess.CompletedProcess[str]:
    """Run the onboarding hook reconciler in `mode` (install, heal, status, uninstall)."""
    return _run(
        [sys.executable, str(RECONCILER), f"--{mode}", "--repo-root", str(repo), *extra],
        sandbox,
        REPO_ROOT,
    )


def hooks_dir_in_use(repo: Path, sandbox: Path) -> Path:
    """The directory git runs hooks from: `core.hooksPath` when set, else `.git/hooks`."""
    configured = git_in(repo, sandbox, "config", "--get", "core.hooksPath").stdout.strip()
    if not configured:
        return repo / ".git" / "hooks"
    path = Path(configured)
    return path if path.is_absolute() else repo / path


def write_hook(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


def foreign_hook_body(name: str) -> str:
    return f"#!/bin/sh\necho 'a foreign {name} hook ran'\n"


def slot_shape(hooks_dir: Path, name: str) -> tuple:
    """What occupies the slot `name`, with the name itself masked, and its backup."""
    slot = hooks_dir / name
    backup = hooks_dir / f"{name}{BACKUP_SUFFIX}"
    backup_body = (
        backup.read_text(encoding="utf-8").replace(name, "<hook>") if backup.exists() else None
    )
    if slot.is_symlink():
        return ("symlink", os.readlink(slot), backup_body)
    if slot.is_file():
        body = slot.read_text(encoding="utf-8").replace(name, "<hook>")
        return ("file", body, os.access(slot, os.X_OK), backup_body)
    return ("absent", backup_body)


def installed_hook_names(hooks_dir: Path) -> set[str]:
    """The hook slots a directory fills (samples, backups and the run-time shim excluded)."""
    return {
        entry.name
        for entry in hooks_dir.iterdir()
        if not entry.name.endswith((".sample", BACKUP_SUFFIX)) and entry.name != RUNTIME_SHIM
    }


# -- The project upgrade -----------------------------------------------------------------


def managed_project(tmp_path: Path) -> Path:
    """A project onboarded by an earlier release.

    Its three finalize hooks point at an earlier, garbage-collected plugin version,
    its `post-rewrite` slot is empty, and its manifest records the hooks an earlier
    release installed.
    """
    sandbox = tmp_path / "sandbox"
    repo = plain_repository(tmp_path / "proj", sandbox)
    (repo / ".ai-state").mkdir()
    stale = repo / "cache" / "praxion" / EARLIER_VERSION
    (stale / "scripts").mkdir(parents=True)
    for name in EARLIER_FINALIZE_HOOKS:
        (repo / ".git" / "hooks" / name).symlink_to(stale / "scripts" / "git-finalize-hook.sh")
    shutil.rmtree(stale)
    git_in(
        repo,
        sandbox,
        "config",
        "merge.observations-jsonl.driver",
        f"python3 {stale}/scripts/merge_driver_observations.py %O %A %B",
    )
    (repo / ".gitattributes").write_text(
        ".ai-state/observations.jsonl merge=observations-jsonl\n", encoding="utf-8"
    )
    manifest = {
        "plugin": "praxion@bit-agora",
        "onboarded_with_version": EARLIER_VERSION,
        "onboarded_at": "2026-01-01T00:00:00Z",
        "scope": "user",
        "artifacts": {
            "hooks": ["pre-commit", *EARLIER_FINALIZE_HOOKS],
            "merge_drivers": ["observations-jsonl"],
            "gitattributes": [".ai-state/observations.jsonl merge=observations-jsonl"],
        },
    }
    (repo / ".ai-state" / ".praxion-onboard.json").write_text(
        json.dumps(manifest) + "\n", encoding="utf-8"
    )
    return repo


def project_verb(repo: Path, verb: str, *extra: str) -> lifecycle.Result:
    """Run `praxion-project <verb>` in `repo`, from this checkout, in the repository's own sandbox.

    HOME, the git configuration, the plugin registry and the project registry all sit inside
    `<repo's parent>/sandbox`, and the `claude` on PATH is a stand-in that starts no session.
    """
    sb = lifecycle.sandbox(repo.parent)
    sb = sb.with_env(XDG_CONFIG_HOME=str(sb.home / ".config"))
    return lifecycle.praxion_project(sb, repo, verb, *extra)


def finalize_hook_form(repo: Path, name: str) -> str:
    """How a finalize slot is filled: `absent`, `link`, `praxion` or `other`.

    `praxion` is an executable file that hands over to Praxion's finalize dispatcher, directly
    or through a chaining wrapper, and pins no versioned plugin-cache path; a link, whether
    dangling or not, is `link`.
    """
    slot = repo / ".git" / "hooks" / name
    if slot.is_symlink():
        return "link"
    if not slot.is_file():
        return "absent"
    text = slot.read_text(encoding="utf-8")
    hands_over = DISPATCHER.name in text and "/cache/praxion/" not in text
    return "praxion" if hands_over and os.access(slot, os.X_OK) else "other"


def link_target(repo: Path, name: str) -> str | None:
    slot = repo / ".git" / "hooks" / name
    return os.readlink(slot) if slot.is_symlink() else None


def hooks_reported_current(repo: Path) -> set[str]:
    """The hook slots `praxion-project status` reports as current for this project."""
    surfaces = lifecycle.surface_states(project_verb(repo, "status", "--json").report)
    return {
        surface.removeprefix("hook-")
        for surface, state in surfaces.items()
        if surface.startswith("hook-") and state == "ok"
    }


def snapshot(repo: Path) -> dict[str, object]:
    """Every hook slot's shape and the manifest, to tell whether a run changed anything."""
    hooks = repo / ".git" / "hooks"
    return {
        "slots": {entry.name: slot_shape(hooks, entry.name) for entry in sorted(hooks.iterdir())},
        "manifest": (repo / ".ai-state" / ".praxion-onboard.json").read_text("utf-8"),
    }


# -- The mirror check and the dispatcher ----------------------------------------------------


def mirror_check(repo: Path, sandbox: Path) -> subprocess.CompletedProcess[str]:
    return _run(
        [sys.executable, str(MIRROR_CHECK), "--repo-root", str(repo), "--json", "--check"],
        sandbox,
        REPO_ROOT,
    )


def run_dispatcher_as(name: str, repo: Path, sandbox: Path) -> subprocess.CompletedProcess[str]:
    """Invoke the finalize dispatcher through a slot called `name`, as git would."""
    slot = repo / ".git" / "hooks" / name
    slot.symlink_to(DISPATCHER)
    return _run([str(slot)], sandbox, repo)

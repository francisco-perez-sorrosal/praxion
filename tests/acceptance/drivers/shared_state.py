"""Driver for the shared-state check, reached through the step-loop driver and the commit hooks.

A scenario names what varies: which shared entry an agent (or a step's own gate run) changes,
whether the checkout is a main checkout or a linked worktree, and whether the pipeline holds the
restore authorisation. This driver builds the rest on top of the step-loop driver
(`tests/acceptance/drivers/step_loop.py`): a scratch project whose git common directory, Praxion
home and Claude configuration directory are all the fixture's own, seeded with entries of every
watched kind, and runs the step loop and the assistant's commit hooks as the orchestrator does.

Bound here, because the base commit or the harness fixes it:

* the machine a step-loop call sees is its environment: `HOME` (so `~/.praxion` is
  `<home>/.praxion`), the Claude configuration directory (`CLAUDE_CONFIG_DIR`, `<home>/.claude`)
  and git's per-user configuration, all inside the scenario's scratch area;
* a commit through the assistant's shell is judged by every `PreToolUse` command hook that
  `hooks/hooks.json` registers for the `Bash` tool, run as the harness runs one (`/bin/sh -c`,
  the event's JSON on stdin, `${CLAUDE_PLUGIN_ROOT}` this checkout); a hook refuses by exiting 2
  or by answering `deny`/`block`. The telemetry poster is left out: it judges nothing;
* this checkout is the installed Praxion release: the fixture's plugin registry points at it;
* an earlier release's hook bytes are the commit gate v0.8.0 wrote
  (`tests/acceptance/fixtures/past_releases/no-stamp/hooks/pre-commit`).

Unbound, raising until a binding step names the interface: recording the intake's restore
authorisation, accepting a reported change, the exit comparison and the comparison on an
out-of-loop agent's return.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tests.acceptance.drivers import bash_hooks
from tests.acceptance.drivers import step_loop as sl

REPO_ROOT = Path(__file__).resolve().parents[3]
HOOKS_REGISTRY = REPO_ROOT / "hooks" / "hooks.json"
HOOK_INSTALLER = REPO_ROOT / "scripts" / "install_git_hooks.py"
EARLIER_RELEASE = REPO_ROOT / "tests" / "acceptance" / "fixtures" / "past_releases" / "no-stamp"
EARLIER_COMMIT_GATE = (EARLIER_RELEASE / "hooks" / "pre-commit").read_bytes()
PLUGIN_KEY = "praxion@bit-agora"
CAUSE = "environment-disturbed"
MERGE_DRIVER_KEY = "merge.observations-jsonl.driver"
HOOKS_PATH_KEY = "core.hooksPath"
SEEDED_HOOK = "pre-push"
SEEDED_HOOK_BODY = "#!/bin/sh\necho 'the project keeps its own pre-push hook'\n"
SEEDED_LINK = "post-merge"
SEEDED_KEY = "praxionfixture.seeded"
GATE_MARKER = "gate-ran.marker"
_TELEMETRY = "send_event.py"


def praxion_merge_driver_value() -> str:
    """A merge-driver value an earlier pin upgrade wrote: the plugin root holds the merge script."""
    return f"python3 {REPO_ROOT}/scripts/merge_driver_observations.py %O %A %B"


def merge_driver_shapes(hooks_dir: Path) -> dict[str, str]:
    """Every merge-driver value shape a Praxion release writes, for a project whose hook
    directory is `hooks_dir`."""
    return {
        "the installed release's runner in this project's hook directory": (
            f'"{hooks_dir}/praxion-run" merge_driver_observations.py %O %A %B'
        ),
        "an earlier installer's relative script": "python3 scripts/merge_driver_observations.py %O %A %B",
        "an earlier pin upgrade's plugin root": praxion_merge_driver_value(),
    }


def foreign_merge_driver_shapes(elsewhere: Path) -> dict[str, str]:
    """Values that look like Praxion's merge driver but are not a shape a release writes here."""
    return {
        "a runner in another project's hook directory": (
            f'"{elsewhere}/.git/hooks/praxion-run" merge_driver_observations.py %O %A %B'
        ),
        "a plugin root that holds no merge script": (
            f"python3 {elsewhere}/scripts/merge_driver_observations.py %O %A %B"
        ),
    }


# -- The fixture --------------------------------------------------------------------------------


@dataclass
class Watched:
    """A step-loop task whose shared state is the fixture's own."""

    task: sl.LoopTask
    main: Path  # the main checkout, which owns the git common directory
    home: Path

    @property
    def common_dir(self) -> Path:
        return self.main / ".git"

    @property
    def hooks(self) -> Path:
        return self.common_dir / "hooks"

    @property
    def claude(self) -> Path:
        return self.home / ".claude"

    @property
    def praxion_home(self) -> Path:
        return self.home / ".praxion"


def _write(path: Path, data: str | bytes, mode: int | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")
    if mode is not None:
        path.chmod(mode)
    return path


def git(watched: Watched, *args: str, cwd: Path | None = None) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=cwd or watched.task.root,
        capture_output=True,
        text=True,
        timeout=120,
        env=watched.task.env,
    )
    if done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed:\n{done.stdout}{done.stderr}")
    return done.stdout.strip()


def _seed_machine(home: Path) -> None:
    _write(home / ".gitconfig", "[commit]\n\tgpgsign = false\n")
    _write(home / ".praxion" / "projects.json", '{"projects": []}\n')
    _write(home / ".claude" / "settings.json", '{"theme": "dark"}\n')
    instructions = _write(home / "dotfiles" / "CLAUDE.md", "# My global instructions\n")
    (home / ".claude" / "CLAUDE.md").symlink_to(instructions)
    registry = {"plugins": {PLUGIN_KEY: [{"scope": "user", "installPath": str(REPO_ROOT)}]}}
    _write(home / ".claude" / "plugins" / "installed_plugins.json", json.dumps(registry) + "\n")


def _seed_common_dir(watched: Watched) -> None:
    _write(watched.hooks / SEEDED_HOOK, SEEDED_HOOK_BODY, 0o755)
    link = watched.hooks / SEEDED_LINK
    link.unlink(missing_ok=True)
    link.symlink_to(REPO_ROOT / "scripts" / "git-finalize-hook.sh")
    git(watched, "config", SEEDED_KEY, "yes", cwd=watched.main)


def watched_loop(
    tmp_path: Path,
    *steps: sl.Step,
    linked: bool = False,
    hooks_path: str | None = None,
    earlier_release_hooks: bool = False,
) -> Watched:
    """A task over `steps` (default: one step `41` whose gate leaves a marker) in a scratch
    project, run from the main checkout or, with `linked`, from a linked worktree of it.

    `hooks_path` sets `core.hooksPath` as another hook manager would (an empty string unsets the
    step-loop fixture's `/dev/null`, so the shared hooks are live); `earlier_release_hooks`
    lays the project's hooks down as Praxion v0.8.0 wrote them.
    """
    steps = steps or (sl.Step("41", check_marker=GATE_MARKER),)
    task = sl.build_loop(tmp_path, *steps)
    home = task.sandbox_home
    assert home is not None
    _seed_machine(home)
    task.env.update(
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / ".config"),
        XDG_DATA_HOME=str(home / ".local" / "share"),
        XDG_STATE_HOME=str(home / ".local" / "state"),
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=str(home / ".gitconfig"),
    )
    watched = Watched(task=task, main=task.root, home=home)
    _seed_common_dir(watched)
    if hooks_path == "":
        git(watched, "config", "--unset", HOOKS_PATH_KEY, cwd=watched.main)
    elif hooks_path is not None:
        git(watched, "config", HOOKS_PATH_KEY, hooks_path, cwd=watched.main)
    if earlier_release_hooks:
        lay_down_earlier_release_hooks(watched)
    if linked:
        worktree = tmp_path / "worktree"
        git(
            watched, "worktree", "add", "-q", "-b", "loop-worktree", str(worktree), cwd=watched.main
        )
        shutil.copytree(watched.main / ".ai-work", worktree / ".ai-work")
        task.root = worktree
    return watched


def lay_down_earlier_release_hooks(watched: Watched) -> None:
    """The project's hooks as Praxion v0.8.0 wrote them: its commit gate and finalize links."""
    for entry in sorted((EARLIER_RELEASE / "hooks").iterdir()):
        name = entry.name.removesuffix(".link")
        slot = watched.hooks / name
        slot.unlink(missing_ok=True)
        if entry.name.endswith(".link"):
            slot.symlink_to(entry.read_text().strip().replace("{{PLUGIN_ROOT}}", str(REPO_ROOT)))
        else:
            _write(slot, entry.read_bytes(), 0o755)


# -- Disturbances -------------------------------------------------------------------------------

Disturbance = Callable[[Watched], None]


def add_hook(name: str, body: str | bytes = "#!/bin/sh\nexit 0\n") -> Disturbance:
    return lambda w: _write(w.hooks / name, body, 0o755) and None


def rewrite_hook(name: str, body: str | bytes) -> Disturbance:
    return lambda w: _write(w.hooks / name, body) and None


def remove_hook(name: str) -> Disturbance:
    return lambda w: (w.hooks / name).unlink()


def hook_becomes_link(name: str) -> Disturbance:
    def disturb(w: Watched) -> None:
        target = _write(w.home / "elsewhere" / name, SEEDED_HOOK_BODY, 0o755)
        (w.hooks / name).unlink()
        (w.hooks / name).symlink_to(target)

    return disturb


def relink_hook(name: str) -> Disturbance:
    def disturb(w: Watched) -> None:
        target = _write(w.home / "elsewhere" / f"{name}.sh", "#!/bin/sh\nexit 0\n", 0o755)
        (w.hooks / name).unlink()
        (w.hooks / name).symlink_to(target)

    return disturb


def relink_to_dispatcher(name: str) -> Disturbance:
    """Fill slot `name` with a link to the finalize dispatcher, as releases before 0.70.0 did."""

    def disturb(w: Watched) -> None:
        slot = w.hooks / name
        if slot.is_symlink() or slot.exists():
            slot.unlink()
        slot.symlink_to(REPO_ROOT / "scripts" / "git-finalize-hook.sh")

    return disturb


def clear_executable_bit(name: str) -> Disturbance:
    return lambda w: (w.hooks / name).chmod(0o644)


def set_config(key: str, value: str) -> Disturbance:
    return lambda w: git(w, "config", key, value) and None


def unset_config(key: str) -> Disturbance:
    return lambda w: git(w, "config", "--unset", key) and None


def write_under_praxion_home(relative: str, text: str = '{"stray": true}\n') -> Disturbance:
    return lambda w: _write(w.praxion_home / relative, text) and None


def make_directory_under_praxion_home(relative: str) -> Disturbance:
    return lambda w: (w.praxion_home / relative).mkdir(parents=True)


def write_claude_file(relative: str, text: str) -> Disturbance:
    return lambda w: _write(w.claude / relative, text) and None


def retarget_global_instructions() -> Disturbance:
    def disturb(w: Watched) -> None:
        other = _write(w.home / "other" / "CLAUDE.md", "# Other instructions\n")
        (w.claude / "CLAUDE.md").unlink()
        (w.claude / "CLAUDE.md").symlink_to(other)

    return disturb


def rewrite_global_instructions_target(text: str) -> Disturbance:
    return lambda w: _write(w.home / "dotfiles" / "CLAUDE.md", text) and None


def git_bookkeeping() -> Disturbance:
    """What git itself records in the configuration as branches and remotes come and go."""

    def disturb(w: Watched) -> None:
        git(w, "remote", "add", "origin", "https://example.invalid/loop-widget.git")
        git(w, "config", "branch.loop-feature.remote", "origin")
        git(w, "config", "branch.loop-feature.merge", "refs/heads/loop-feature")

    return disturb


def praxion_composition_entries(watched: Watched, scratch: Path) -> dict[str, tuple]:
    """The hook entries the installed release's hook installer composes for this project,
    read from a throwaway clone of it with its own git directory and scratch home."""
    clone = scratch / "composition-clone"
    git(watched, "clone", "-q", str(watched.main), str(clone), cwd=scratch)
    done = subprocess.run(
        [
            sys.executable,
            str(HOOK_INSTALLER),
            "--install",
            "--repo-root",
            str(clone),
            "--plugin-root",
            str(REPO_ROOT),
        ],
        cwd=clone,
        capture_output=True,
        text=True,
        timeout=300,
        env=watched.task.env,
    )
    assert done.returncode == 0, (
        f"the hook installer failed in the clone:\n{done.stdout}{done.stderr}"
    )
    return hook_entries(clone / ".git" / "hooks")


def install_entries(entries: dict[str, tuple]) -> Disturbance:
    """Put `entries` (as `hook_entries` reads them) into the project's shared hook directory."""

    def disturb(w: Watched) -> None:
        for name, entry in entries.items():
            slot = w.hooks / name
            if slot.is_symlink() or slot.exists():
                slot.unlink()
            if entry[0] == "link":
                slot.symlink_to(entry[1])
            else:
                _write(slot, entry[1], 0o755 if entry[2] else 0o644)

    return disturb


def all_of(*disturbances: Disturbance) -> Disturbance:
    def disturb(w: Watched) -> None:
        for one in disturbances:
            one(w)

    return disturb


# -- Reading the shared state back ----------------------------------------------------------------


def hook_entries(hooks_dir: Path) -> dict[str, tuple]:
    """Every entry of a hook directory: a link and its target, or a file, its bytes and whether
    it is executable."""
    entries: dict[str, tuple] = {}
    for entry in sorted(hooks_dir.iterdir()):
        if entry.is_symlink():
            entries[entry.name] = ("link", os.readlink(entry))
        elif entry.is_file():
            entries[entry.name] = ("file", entry.read_bytes(), os.access(entry, os.X_OK))
    return entries


def config_entries(watched: Watched) -> list[str]:
    """The common directory's configuration, key=value per line, in file order."""
    return git(
        watched, "config", "--file", str(watched.common_dir / "config"), "--list"
    ).splitlines()


def config_value(watched: Watched, key: str) -> str | None:
    done = subprocess.run(
        ["git", "config", "--file", str(watched.common_dir / "config"), "--get", key],
        capture_output=True,
        text=True,
        timeout=60,
    )
    return done.stdout.strip() if done.returncode == 0 else None


def _tree(root: Path) -> dict[str, object]:
    """Every file and directory under `root`, a file with its bytes, a link with its target."""
    tree: dict[str, object] = {}
    for path in sorted(root.rglob("*")) if root.exists() else []:
        rel = str(path.relative_to(root))
        if path.is_symlink():
            tree[rel] = ("link", os.readlink(path))
        elif path.is_dir():
            tree[rel] = ("dir",)
        else:
            tree[rel] = ("file", path.read_bytes())
    return tree


def _claude_files(watched: Watched) -> dict[str, object]:
    instructions = watched.claude / "CLAUDE.md"
    return {
        "settings": (watched.claude / "settings.json").read_bytes(),
        "instructions": (os.readlink(instructions), instructions.read_bytes()),
        "registry": (watched.claude / "plugins" / "installed_plugins.json").read_bytes(),
    }


def shared_state(watched: Watched) -> dict[str, object]:
    """Everything the shared-state check watches, as it stands now."""
    return {
        "hooks": hook_entries(watched.hooks),
        "config": config_entries(watched),
        "praxion_home": _tree(watched.praxion_home),
        "claude": _claude_files(watched),
    }


def capturing(disturbance: Disturbance) -> tuple[Disturbance, dict[str, object]]:
    """`disturbance`, plus a record of the shared state it left, for 'restored nothing' checks."""
    left: dict[str, object] = {}

    def disturb(w: Watched) -> None:
        disturbance(w)
        left.update(shared_state(w))

    return disturb, left


# -- The step loop at its check points -----------------------------------------------------------


def attempt_disturbing(
    watched: Watched,
    disturbance: Disturbance | None,
    *,
    work: sl.Work = sl.DEFAULT_WORK,
    marker: str | None = None,
) -> sl.Envelope:
    """One driven attempt whose agent also applies `disturbance` before it returns."""
    task = watched.task
    asked = sl.next_action(task)
    if asked.outcome != "spawn" or asked.request is None:
        raise AssertionError(f"expected a spawn request, got: {asked.doc}")
    agent_id = sl.work_on(task, asked.request, work)
    if disturbance is not None:
        disturbance(watched)
    return sl.record(
        task,
        asked.request["id"],
        agent_id=agent_id,
        marker=marker if marker is not None else work.final_marker,
    )


def report_text(envelope: sl.Envelope) -> str:
    """Everything a stop said: the envelope, stderr and the handoff it names."""
    text = envelope.text()
    handoff = (envelope.stop or {}).get("handoff")
    if handoff and Path(handoff).is_file():
        text += "\n" + Path(handoff).read_text(encoding="utf-8")
    return text


def stopped_disturbed(envelope: sl.Envelope) -> bool:
    return envelope.outcome == "needs-human" and (envelope.stop or {}).get("cause") == CAUSE


def gate_ran(watched: Watched) -> bool:
    return (watched.task.root / GATE_MARKER).exists()


def uncommitted_paths(watched: Watched) -> set[str]:
    out = git(watched, "status", "--porcelain", "--untracked-files=all")
    return {line[3:] for line in out.splitlines() if line}


def existing_paths_named(text: str, under: Path) -> list[Path]:
    """Absolute paths the text names that exist under `under`."""
    found = []
    for raw in re.findall(r"(/[^\s\"'`,;()\]\[]+)", text):
        path = Path(raw.rstrip(".:"))
        if path.exists() and (path == under or under in path.resolve().parents):
            found.append(path)
    return found


# -- A commit through the assistant's shell ------------------------------------------------------


@dataclass(frozen=True)
class ShellCommit:
    refused: bool
    text: str


def _bash_pre_tool_hooks() -> list[str]:
    registry = json.loads(HOOKS_REGISTRY.read_text(encoding="utf-8"))
    groups = registry.get("hooks", registry).get("PreToolUse", [])
    commands = []
    for group in groups:
        matcher = group.get("matcher") or ""
        if not matcher or not re.fullmatch(matcher, "Bash"):
            continue
        for hook in group.get("hooks", []):
            command = hook.get("command", "")
            if hook.get("type", "command") == "command" and _TELEMETRY not in command:
                commands.append(command)
    return commands


def _refuses(done: subprocess.CompletedProcess[str]) -> bool:
    if done.returncode == 2:
        return True
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        return False
    specific = answer.get("hookSpecificOutput", {}) if isinstance(answer, dict) else {}
    return specific.get("permissionDecision") == "deny" or answer.get("decision") == "block"


def shell_commit(
    watched: Watched, command: str = "git commit -q -m 'chore: record work'"
) -> ShellCommit:
    """The commit hooks' verdict on `command`, run through the assistant's shell in the task's
    checkout."""
    root = watched.task.root
    env = {
        **watched.task.env,
        "CLAUDE_PLUGIN_ROOT": str(REPO_ROOT),
        "CLAUDE_PROJECT_DIR": str(root),
    }
    payload = bash_hooks.bash_payload(root, command)
    refused, texts = False, []
    for hook in _bash_pre_tool_hooks():
        done = subprocess.run(
            ["/bin/sh", "-c", hook],
            input=payload,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=300,
            env=env,
        )
        refused = refused or _refuses(done)
        texts.append(done.stdout + done.stderr)
    return ShellCommit(refused, "\n".join(texts))


# -- Unbound: the intake answer, acceptance, the exit and out-of-loop returns ---------------------


class UnboundDriverError(NotImplementedError):
    """A boundary the scenarios rely on that no step has bound to the designed interface yet."""


def authorise_unattended_restores(watched: Watched) -> None:
    """Record, for this pipeline, the user's intake answer authorising unattended restores of
    the git common directory."""
    raise UnboundDriverError(
        "The pipeline records the user's intake answer authorising unattended restores of the "
        "git common directory; no binding to where and how that answer is recorded exists yet."
    )


def accept_reported_change(watched: Watched, report: sl.Envelope) -> None:
    """The user accepts the change `report` named as intended."""
    raise UnboundDriverError(
        "The user accepts a reported change as intended, making it the reference for the "
        "changed entries only; no binding to how an acceptance is given exists yet."
    )


@dataclass(frozen=True)
class Comparison:
    disturbed: bool
    text: str


def exit_comparison(watched: Watched) -> Comparison:
    """The pipeline exit procedure's comparison with the intake reference, before any merge."""
    raise UnboundDriverError(
        "The exit procedure compares the watched state with the intake reference before "
        "anything is merged; no binding to the command the exit procedure runs exists yet."
    )


def out_of_loop_return(watched: Watched, agent: str) -> Comparison:
    """The comparison run when an agent started outside the step loop (named `agent`) ends."""
    raise UnboundDriverError(
        "An agent the orchestrator started outside the step loop ends and its return is "
        "compared with the reference, naming that agent; no binding to how that comparison is "
        "reached exists yet."
    )

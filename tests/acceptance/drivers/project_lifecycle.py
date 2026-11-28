"""Driver for the project lifecycle command, `praxion-project`, reached only through its command line.

Every run is hermetic: a scratch `HOME` (so the machine's project registry is the sandbox's own),
a scratch git identity, no inherited `CLAUDE*`, `PRAXION_*`, `GIT_*` or `ANTHROPIC_*` variable,
and stdin closed, so any question the command asked would find no terminal. The tool runs from
this checkout, which is therefore the installed plugin for every scenario.

Repository states are compared through `RepoState`: every file outside `.git` with its bytes or
link target, every hook in the hooks directory git uses, the repository's local git config,
`HEAD` and the staged paths. Two runs leave "the same" repository when their states are equal
once each repository's own root is replaced by a placeholder.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from tests.acceptance.drivers.kernel_sandbox import isolated_env

REPO_ROOT = Path(__file__).resolve().parents[3]
TOOL = REPO_ROOT / "scripts" / "praxion-project"
STAMP = ".ai-state/.praxion-onboard.json"
REGISTRY = ".praxion/projects.json"
EXIT_OK, EXIT_ACTIONABLE, EXIT_USAGE, EXIT_REFUSED, EXIT_ENVIRONMENT = 0, 1, 2, 3, 4
HOOK_MANAGERS = ("plain", "husky", "lefthook", "pre-commit-framework", "core.hooksPath")
# Project documents and baselines Praxion may create that then belong to the project.
ASSET_PREFIXES = ("docs/architecture.md", "fitness/", "architecture/", "CONTRIBUTING.md")
GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "Acceptance",
    "GIT_AUTHOR_EMAIL": "acceptance@example.invalid",
    "GIT_COMMITTER_NAME": "Acceptance",
    "GIT_COMMITTER_EMAIL": "acceptance@example.invalid",
}


# -- The sandbox ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Sandbox:
    scratch: Path
    env: dict

    @property
    def home(self) -> Path:
        return Path(self.env["HOME"])

    def with_env(self, **extra: str) -> Sandbox:
        return Sandbox(self.scratch, {**self.env, **extra})


def sandbox(tmp_path: Path) -> Sandbox:
    scratch = tmp_path / "sandbox"
    env = isolated_env(scratch, **GIT_IDENTITY)
    for key in GIT_IDENTITY:
        env[key] = GIT_IDENTITY[key]
    env["PATH"] = f"{_stand_in_claude(scratch)}{os.pathsep}{env['PATH']}"
    return Sandbox(scratch, env)


def _stand_in_claude(scratch: Path) -> Path:
    """A `claude` that records every call and exits 1: no command here may need a session."""
    bin_dir = scratch / "claude-bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    stand_in = bin_dir / "claude"
    stand_in.write_text(f'#!/bin/sh\necho "$@" >> "{scratch}/claude-calls.log"\nexit 1\n')
    stand_in.chmod(0o755)
    return bin_dir


def claude_calls(sb: Sandbox) -> list[str]:
    log = sb.scratch / "claude-calls.log"
    return log.read_text().splitlines() if log.exists() else []


# -- Running the command --------------------------------------------------------------------------


@dataclass(frozen=True)
class Result:
    exit_code: int
    stdout: str
    stderr: str

    @property
    def report(self) -> dict:
        """The one JSON object a `--json` run prints."""
        try:
            return json.loads(self.stdout)
        except ValueError as error:
            raise AssertionError(
                f"stdout is not one JSON object ({error}):\n{self.stdout[-1500:]}\n{self.stderr[-800:]}"
            ) from None

    def says(self, *phrases: str) -> bool:
        text = (self.stdout + self.stderr).lower()
        return all(phrase.lower() in text for phrase in phrases)

    def __str__(self) -> str:
        return f"exit {self.exit_code}\n--- stdout\n{self.stdout[-2500:]}\n--- stderr\n{self.stderr[-1500:]}"


def praxion_project(sb: Sandbox, cwd: Path, *args: str, tool: Path = TOOL) -> Result:
    assert tool.exists(), f"the project lifecycle command is not shipped at {tool}"
    proc = subprocess.run(
        [str(tool), *args],
        cwd=cwd,
        env=sb.env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=600,
    )
    return Result(proc.returncode, proc.stdout, proc.stderr)


def status(sb: Sandbox, repo: Path, *args: str) -> Result:
    return praxion_project(sb, repo, "status", "--json", *args)


def apply(sb: Sandbox, repo: Path, *args: str) -> Result:
    result = praxion_project(sb, repo, "apply", *args)
    assert result.exit_code == EXIT_OK, f"apply did not finish:\n{result}"
    return result


def remove(sb: Sandbox, repo: Path, *args: str) -> Result:
    return praxion_project(sb, repo, "remove", "--yes", *args)


def surfaces(report: dict) -> list[dict]:
    return list(report.get("surfaces", []))


def surfaces_not_current(report: dict) -> list[str]:
    return [
        f"{s.get('path')} {s.get('label', '')}: {s.get('state')}"
        for s in surfaces(report)
        if s.get("state") != "ok"
        and not (s.get("state") == "modified" and s.get("decision") == "kept")
    ]


def surface_states(report: dict) -> dict[str, str]:
    return {s["id"]: s["state"] for s in surfaces(report)}


def edit_inside_a_praxion_block(repo: Path, line: str) -> Path:
    """Add `line` under the first `## ` heading of CLAUDE.md, which is Praxion's when the user's
    own text holds no such heading, so the edit lands inside one of Praxion's blocks (rows added
    to a record file are no edit, by design)."""
    instructions = repo / "CLAUDE.md"
    lines = instructions.read_text().splitlines(keepends=True)
    heading = next(index for index, text in enumerate(lines) if text.startswith("## "))
    instructions.write_text("".join([*lines[: heading + 1], f"{line}\n", *lines[heading + 1 :]]))
    return instructions


def whole_file_surface(report: dict, repo: Path) -> Path:
    """A committed file Praxion wrote whole (not a shared file it adds lines to), as a path."""
    shared = {
        "CLAUDE.md",
        "AGENTS.md",
        ".gitignore",
        ".gitattributes",
        ".claude/settings.json",
        STAMP,
    }
    for surface in surfaces(report):
        path = Path(surface.get("path", ""))
        relative = path.relative_to(repo.resolve()).as_posix() if path.is_absolute() else str(path)
        if (
            surface.get("scope") == "committed"
            and relative not in shared
            and (repo / relative).is_file()
        ):
            return repo / relative
    raise AssertionError(f"status lists no whole committed file among {surfaces(report)[:5]}")


def contract_current(sb: Sandbox, repo: Path) -> str:
    return status(sb, repo).report["tool"]["contract"]


# -- Repositories ---------------------------------------------------------------------------------


def git(sb: Sandbox, repo: Path, *args: str, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=repo, env=sb.env, capture_output=True, text=True, timeout=120
    )
    assert not check or proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stderr}"
    return proc.stdout


def new_repository(sb: Sandbox, path: Path, files: dict[str, str] | None = None) -> Path:
    """A git repository holding `files`, committed, with no Praxion surface."""
    path.mkdir(parents=True, exist_ok=True)
    git(sb, path, "init", "-q", "-b", "main")
    for relative, text in (files or {"README.md": "# An existing project\n"}).items():
        write(path, relative, text)
    commit_all(sb, path, "chore: start")
    return path


def commit_all(sb: Sandbox, repo: Path, message: str) -> None:
    git(sb, repo, "add", "-A")
    git(sb, repo, "commit", "-q", "--no-verify", "--allow-empty", "-m", message)


def write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def clone(sb: Sandbox, source: Path, destination: Path) -> Path:
    git(sb, source.parent, "clone", "-q", str(source), str(destination))
    return destination


def porcelain(sb: Sandbox, repo: Path) -> str:
    return git(sb, repo, "status", "--porcelain", "--untracked-files=all")


# -- Hook managers --------------------------------------------------------------------------------


@dataclass(frozen=True)
class _HookManager:
    files: dict[str, str]  # what the manager adds to the repository
    hook: str  # where its pre-commit hook lives
    header: str  # the line that tells the manager's hook apart
    hooks_path: str | None  # the `core.hooksPath` it sets, if any


_HOOK_MANAGERS = {
    "plain": _HookManager({}, ".git/hooks/pre-commit", "the team's own hook", None),
    "husky": _HookManager(
        {"package.json": '{"name": "app", "devDependencies": {"husky": "^9.0.0"}}\n'},
        ".husky/pre-commit",
        "husky",
        ".husky",
    ),
    "lefthook": _HookManager(
        {"lefthook.yml": "pre-commit:\n  commands:\n    lint:\n      run: true\n"},
        ".git/hooks/pre-commit",
        "lefthook run pre-commit",
        None,
    ),
    "pre-commit-framework": _HookManager(
        {".pre-commit-config.yaml": "repos: []\n"},
        ".git/hooks/pre-commit",
        "File generated by pre-commit: https://pre-commit.com",
        None,
    ),
    "core.hooksPath": _HookManager(
        {}, "githooks/pre-commit", "hooks kept in the repository", "githooks"
    ),
}


def with_hook_manager(sb: Sandbox, repo: Path, kind: str) -> Path:
    """Give `repo` a pre-commit hook in the shape `kind` installs; return the file it marks."""
    if kind not in _HOOK_MANAGERS:
        raise ValueError(f"unknown hook manager {kind}")
    manager = _HOOK_MANAGERS[kind]
    marker = repo / ".git" / f"{kind}-hook-ran"
    for name, text in manager.files.items():
        write(repo, name, text)
    _hook(repo / manager.hook, f'#!/bin/sh\n# {manager.header}\necho ran >> "{marker}"\nexit 0\n')
    if manager.hooks_path is not None:
        git(sb, repo, "config", "core.hooksPath", manager.hooks_path)
    commit_all(sb, repo, f"chore: {kind} hooks")
    return marker


def _hook(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


def fire(sb: Sandbox, repo: Path, event: str) -> subprocess.CompletedProcess[str]:
    """Run the hooks git would run for `event`, from the hooks directory git uses."""
    return subprocess.run(
        ["git", "hook", "run", "--ignore-missing", event],
        cwd=repo,
        env=sb.env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=300,
    )


# -- Repository state -----------------------------------------------------------------------------


@dataclass(frozen=True)
class RepoState:
    files: dict[str, str]
    hooks: dict[str, str]
    config: tuple[str, ...]
    head: str
    staged: str


def repo_state(sb: Sandbox, repo: Path, *, skip: tuple[str, ...] = ()) -> RepoState:
    files = {
        key: value
        for key, value in _tree(repo, lambda p: ".git" in p.relative_to(repo).parts).items()
        if not key.startswith(skip)
    }
    hooks_dir = Path(git(sb, repo, "rev-parse", "--git-path", "hooks").strip())
    hooks_dir = hooks_dir if hooks_dir.is_absolute() else repo / hooks_dir
    hooks = _hook_texts(hooks_dir) if hooks_dir.is_dir() else {}
    config = tuple(sorted(git(sb, repo, "config", "--local", "--list").splitlines()))
    head = git(sb, repo, "rev-parse", "HEAD", check=False).strip()
    return RepoState(files, hooks, config, head, git(sb, repo, "diff", "--cached", "--name-only"))


def _hook_texts(hooks_dir: Path) -> dict[str, str]:
    """Each hook (samples aside) with its text or link target, so roots can be normalized."""
    texts = {}
    for path in sorted(hooks_dir.rglob("*")):
        key = path.relative_to(hooks_dir).as_posix()
        if path.name.endswith(".sample"):
            continue
        if path.is_symlink():
            texts[key] = "-> " + os.readlink(path)
        elif path.is_file():
            texts[key] = path.read_text(errors="replace")
    return texts


def _tree(root: Path, excluded) -> dict[str, str]:
    state = {}
    for path in sorted(root.rglob("*")):
        if excluded(path):
            continue
        key = path.relative_to(root).as_posix()
        if path.is_symlink():
            state[key] = "-> " + os.readlink(path)
        elif path.is_file():
            state[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return state


def normalized(state: RepoState, repo: Path, sb: Sandbox | None = None) -> RepoState:
    """`state` with every spelling of `repo`'s root, and of the sandbox, replaced by placeholders."""
    spellings = [(str(repo.resolve()), "<ROOT>"), (str(repo), "<ROOT>"), (repo.name, "<NAME>")]
    if sb is not None:
        spellings += [(str(sb.scratch.resolve()), "<SANDBOX>"), (str(sb.scratch), "<SANDBOX>")]

    def norm(text: str) -> str:
        for spelling, placeholder in spellings:
            text = text.replace(spelling, placeholder)
        return text

    hooks = {k: norm(v) for k, v in state.hooks.items()}
    return RepoState(state.files, hooks, tuple(norm(c) for c in state.config), "", state.staged)


# The section an onboarding model writes into CLAUDE.md; it is content, not a surface.
MODEL_WRITTEN_HEADING = "## Working in this project"


def position_free(state: RepoState, repo: Path) -> RepoState:
    """`state` with each shared file of `repo` reduced to what it holds, not where: ignore lines
    as a sorted list, settings as canonical JSON, and the instruction file as its sorted `## `
    sections, the model-written one set aside. Where Praxion's lines and blocks sit among the
    user's is the user's file, which the tools never reorder."""
    canonical = {
        ".gitignore": lambda text: "\n".join(sorted(text.splitlines())),
        ".claude/settings.json": lambda text: json.dumps(json.loads(text), sort_keys=True),
        "CLAUDE.md": _sections_by_heading,
    }
    files = dict(state.files)
    for name, reduce in canonical.items():
        if name in files and not files[name].startswith("-> "):
            text = reduce((repo / name).read_text())
            files[name] = hashlib.sha256(text.encode()).hexdigest()
    return RepoState(files, state.hooks, state.config, state.head, state.staged)


def _sections_by_heading(text: str) -> str:
    preamble, *sections = re.split(r"(?m)^(?=## )", text)
    kept = sorted(s.rstrip("\n") for s in sections if not s.startswith(MODEL_WRITTEN_HEADING))
    return "\n\n".join([preamble.rstrip("\n"), *kept])


def differences(before: RepoState, after: RepoState) -> dict[str, list[str]]:
    diff = {}
    for field in ("files", "hooks"):
        a, b = getattr(before, field), getattr(after, field)
        changed = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
        if changed:
            diff[field] = changed
    if before.config != after.config:
        diff["config"] = sorted(set(before.config) ^ set(after.config))
    for field in ("head", "staged"):
        if getattr(before, field) != getattr(after, field):
            diff[field] = [getattr(before, field), getattr(after, field)]
    return diff


def is_asset(relative: str) -> bool:
    return relative.startswith(ASSET_PREFIXES)


def asset_surface_paths(report: dict, repo: Path) -> tuple[str, ...]:
    """The repository-relative paths of the surfaces `report` classes as assets: the project
    documents and baselines a plain removal keeps."""
    paths = []
    for surface in surfaces(report):
        if surface.get("class") != "asset":
            continue
        path = Path(surface.get("path", ""))
        paths.append(
            path.relative_to(repo.resolve()).as_posix() if path.is_absolute() else str(path)
        )
    return tuple(paths)


def registered_roots(sb: Sandbox) -> list[str]:
    path = sb.home / REGISTRY
    if not path.exists():
        return []
    return [
        str(Path(entry["root"]).resolve()) for entry in json.loads(path.read_text())["projects"]
    ]


# -- A project as an earlier Praxion release left it -----------------------------------------------


@dataclass(frozen=True)
class PastProject:
    root: Path
    first_version: str | None  # what the stamp records for the first onboarding; None: no stamp
    first_time: str | None  # the time it records for it; None when the shape has no stamp


PAST_SHAPES = ("version-only stamp", "no stamp", "partial onboarding")
PAST_RELEASES = REPO_ROOT / "tests" / "acceptance" / "fixtures" / "past_releases"
PLUGIN_ROOT_PLACEHOLDER = "{{PLUGIN_ROOT}}"
# A frozen `.html` file carries this suffix on disk: the repository's authorship gate wants a
# Markdown source beside every `.html`, and a copy of what a release installed has none.
FROZEN_MARK = ".frozen"
# A hook that was a symlink is frozen as `<name>.link`, a file holding the link's target text:
# a tracked symlink to the placeholder would dangle and break tools that copy the checkout.
LINK_MARK = ".link"
PLUGIN_KEY = "praxion@bit-agora"


def past_release_project(sb: Sandbox, shape: str, destination: Path) -> PastProject:
    """A repository as an earlier Praxion release's onboarding left it, in one of `PAST_SHAPES`,
    with its hooks pointing at this checkout as the installed plugin.

    The shape is a fixture frozen by `fixtures/past_releases/build_fixtures.py`, so nothing here
    reads git history. The project's own files are committed first and the release's files second,
    the way a team's first commit precedes its onboarding; the hooks go in last so that setting
    them up fires none of them.
    """
    if shape not in PAST_SHAPES:
        raise ValueError(f"unknown past-release shape {shape!r}; the shapes are {PAST_SHAPES}")
    fixture = PAST_RELEASES / shape.replace(" ", "-")
    manifest = json.loads((fixture / "MANIFEST.json").read_text())

    new_repository(sb, destination, manifest["own_files"])
    shutil.copytree(
        fixture / "project",
        destination,
        dirs_exist_ok=True,
        symlinks=True,
        copy_function=_copy_unfrozen,
    )
    commit_all(sb, destination, f"chore: onboard with Praxion {manifest['tag']}")
    for key, value in manifest["git_config"].items():
        git(sb, destination, "config", key, _at_this_checkout(value))
    _install_frozen_hooks(fixture / "hooks", destination / ".git" / "hooks")
    _register_this_checkout_as_the_installed_plugin(sb)
    # A shape with no stamp records no first onboarding, whatever release the manifest says built it.
    has_stamp = (destination / STAMP).exists()
    first_version = manifest["first_version"] if has_stamp else None
    return PastProject(destination, first_version, manifest["first_time"])


def _copy_unfrozen(source: str, target: str) -> str:
    """Copy a frozen file back to the name the release gave it (see `FROZEN_MARK`)."""
    return shutil.copy2(source, target.removesuffix(FROZEN_MARK))


def _at_this_checkout(text: str) -> str:
    return text.replace(PLUGIN_ROOT_PLACEHOLDER, str(REPO_ROOT))


def _install_frozen_hooks(frozen: Path, hooks_dir: Path) -> None:
    for hook in sorted(frozen.iterdir()):
        installed = hooks_dir / hook.name.removesuffix(LINK_MARK)
        installed.unlink(missing_ok=True)
        if hook.name.endswith(LINK_MARK):
            installed.symlink_to(_at_this_checkout(hook.read_text().strip()))
        else:
            installed.write_text(_at_this_checkout(hook.read_text()), encoding="utf-8")
            installed.chmod(hook.stat().st_mode & 0o777)


def _register_this_checkout_as_the_installed_plugin(sb: Sandbox) -> None:
    """The earlier releases' hooks find the plugin through the machine's plugin registry."""
    registry = sb.home / ".claude" / "plugins" / "installed_plugins.json"
    if registry.exists():
        return
    registry.parent.mkdir(parents=True, exist_ok=True)
    entry = {"plugins": {PLUGIN_KEY: [{"installPath": str(REPO_ROOT)}]}}
    registry.write_text(json.dumps(entry), encoding="utf-8")


def is_tool_available(name: str) -> bool:
    return shutil.which(name) is not None

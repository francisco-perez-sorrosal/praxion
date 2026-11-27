"""The consumer layout Praxion installs, read from the project contract module.

Support module for `test_consumer_layout.py`. Nothing here asserts; it selects rows from
`scripts/_project_contract.py`, applies them to a scratch tree with the production writer, and
reads the tree back so a canary can drive the same check with a known-bad input.

**Why the contract and not a hand-written list.** A hand-written expectation is an answer key: it
passes because someone transcribed the rows correctly once, and it drifts the moment a row is
added. Selecting rows from the contract means a new surface enters the harness the moment it
enters the contract, and applying it with the production writer means the harness proves what
the writer *produces*, not what a second copy of its logic would.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from _contract_fills import filled_templates, read_template_facts  # noqa: E402
from _project_answers import Answers  # noqa: E402
from _project_apply import apply_committed  # noqa: E402
from _project_contract import Contract, load_contract  # noqa: E402
from _project_plan import Action, ActionVerb, Plan  # noqa: E402
from _project_stamp import Profile  # noqa: E402
from _project_surface import (  # noqa: E402
    Capability,
    CreateIfAbsent,
    EnsureLines,
    Fence,
    JsonEntries,
    JsonSetting,
    ManagedBlock,
    ManagedHeader,
    Mode,
    Placement,
    Scope,
    Seed,
    SurfaceSpec,
)

# A project that chose nothing beyond the always-on core, and one that chose every capability.
CORE_ANSWERS = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE}))
EVERY_CAPABILITY_ANSWERS = Answers(Mode.FULL, Placement.IN_REPO, frozenset(Capability))

STATE_DIRECTORY = ".ai-state/"
SETTINGS_PATH = ".claude/settings.json"
ALLOW_POINTER = "/permissions/allow"
DENY_POINTER = "/permissions/deny"

_FILE_POLICIES = (
    CreateIfAbsent,
    ManagedBlock,
    Seed,
    ManagedHeader,
    EnsureLines,
    JsonEntries,
    JsonSetting,
)
_RECORD_POLICIES = (Seed, ManagedHeader)


@lru_cache(maxsize=1)
def contract() -> Contract:
    """The contract of this checkout, read once: the templates it names are read with it."""
    return load_contract(REPO_ROOT)


# -- Selecting rows ----------------------------------------------------------


def committed_rows(answers: Answers) -> tuple[SurfaceSpec, ...]:
    """Rows a managed project with `answers` receives as files in its own repository."""
    return tuple(
        spec
        for spec in contract().select(answers, Profile.MANAGED)
        if spec.scope is Scope.COMMITTED and isinstance(spec.policy, _FILE_POLICIES)
    )


def row(surface_id: str) -> SurfaceSpec:
    for spec in contract().surfaces:
        if spec.id == surface_id:
            return spec
    raise KeyError(f"the contract holds no row {surface_id!r}")


def path_of(spec: SurfaceSpec) -> str:
    return spec.policy.path  # every file policy names its path


def ai_state_skeleton() -> tuple[str, ...]:
    """Consumer-relative `.ai-state/` files a core-only project is given at setup.

    The observation logs are not rows: the raw log is created by its hook on first use, which
    the semantic merge driver expects, so the skeleton must not carry it.
    """
    return tuple(
        sorted(
            path_of(spec)
            for spec in committed_rows(CORE_ANSWERS)
            if isinstance(spec.policy, _RECORD_POLICIES)
            and path_of(spec).startswith(STATE_DIRECTORY)
        )
    )


def block_rows() -> tuple[SurfaceSpec, ...]:
    """Every `CLAUDE.md` block row, whatever condition makes a project hold it."""
    return tuple(spec for spec in contract().surfaces if isinstance(spec.policy, ManagedBlock))


def allow_baseline() -> SurfaceSpec:
    return _settings_array_row(ALLOW_POINTER)


def deny_baseline() -> SurfaceSpec:
    return _settings_array_row(DENY_POINTER)


def _settings_array_row(pointer: str) -> SurfaceSpec:
    (found,) = (
        spec
        for spec in contract().surfaces
        if isinstance(spec.policy, JsonEntries)
        and spec.policy.path == SETTINGS_PATH
        and spec.policy.pointer == pointer
    )
    return found


def template_paths() -> tuple[str, ...]:
    """Plugin-side templates the contract's rows install from."""
    named = {getattr(spec.policy, "template", None) for spec in contract().surfaces}
    return tuple(sorted(path for path in named if path))


def probe_path(ignore_line: str) -> str:
    """A concrete path the ignore line must cover: wildcards filled, a directory entered."""
    path = ignore_line.replace("**/", "nested/").replace("*", "probe")
    return f"{path}probe" if path.endswith("/") else path


# -- The runner --------------------------------------------------------------


# The scratch tree must answer for itself, not for the machine running the suite. A developer
# with a merge driver or an ignore file at global scope would otherwise see a rule hold on a
# repo that was never onboarded -- a machine-dependent result from a test whose subject is a tree.
_ISOLATED_GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def _env(tree: Path) -> dict[str, str]:
    home = str(tree.parent / "home")
    return {**os.environ, **_ISOLATED_GIT_ENV, "HOME": home, "XDG_CONFIG_HOME": home}


def _git(tree: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=tree,
        check=check,
        capture_output=True,
        text=True,
        timeout=30,
        env=_env(tree),
    )


def bare_repo(root: Path) -> Path:
    """An empty git repo -- a project the instant before onboarding first runs."""
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-q")
    return root


def apply_rows(rows: tuple[SurfaceSpec, ...], tree: Path) -> tuple[str, ...]:
    """Write `rows` into `tree` with the production writer, reading templates as a run that writes
    does, with each row's placeholders filled from the project; the paths it changed, in order."""
    current = contract()
    facts = read_template_facts(tree, current.stacks, new_project=True)
    actions = tuple(
        Action(order, spec.id, ActionVerb.ADD, path_of(spec), None, None, spec.scope)
        for order, spec in enumerate(rows)
    )
    plan = Plan(actions, None, current.version, current.digest)
    return apply_committed(plan, current, tree, filled_templates(REPO_ROOT, facts))


def is_ignored(tree: Path, path: str) -> bool:
    """True when git, asked as it would be at `git add`, ignores `path` in `tree`."""
    return _git(tree, "check-ignore", "-q", "--", path, check=False).returncode == 0


def merge_driver_of(tree: Path, path: str) -> str:
    """The merge driver git resolves for `path` in `tree` (`unspecified` when none)."""
    output = _git(tree, "check-attr", "merge", "--", path).stdout
    return output.rsplit(":", 1)[1].strip()


# -- The checks themselves, as plain functions -------------------------------
#
# Each returns its findings rather than asserting, so a canary can drive the
# same function with a known-bad input and prove the check bites.


def missing_assets(paths: tuple[str, ...], plugin_root: Path) -> tuple[str, ...]:
    """Plugin-side sources the contract reads that are absent from the plugin tree.

    Self-hosting hides this: a path resolves here because this repo *is* the
    plugin, so a source removed or renamed still reads fine from a session
    running inside it, and fails only in a consumer that has no such file.
    """
    return tuple(sorted(p for p in paths if not (plugin_root / p).exists()))


def missing_skeleton_files(paths: tuple[str, ...], tree: Path) -> tuple[str, ...]:
    """Declared skeleton entries the tree does not carry."""
    return tuple(sorted(p for p in paths if not (tree / p).exists()))


def missing_lines(spec: SurfaceSpec, tree: Path) -> tuple[str, ...]:
    """Lines an `EnsureLines` row ships that its file in `tree` does not hold."""
    present = {line.strip() for line in _read(tree / path_of(spec)).splitlines()}
    return tuple(line for line in spec.policy.lines if line.strip() not in present)


def missing_entries(spec: SurfaceSpec, tree: Path) -> tuple[str, ...]:
    """Entries a `JsonEntries` row ships that the array in `tree`'s file does not hold."""
    held = _array_at(_document(tree / path_of(spec)), spec.policy.pointer)
    return tuple(entry for entry in spec.policy.entries if entry not in held)


def carries_heading(spec: SurfaceSpec, tree: Path) -> bool:
    """True when the file holds the block's heading as a line of its own, at its own level. A
    block fenced by a top-level YAML key opens with the key line, in column 0, as the policy
    bounds it."""
    policy = spec.policy
    lines = _read(tree / path_of(spec)).splitlines()
    if policy.fence is Fence.TOP_LEVEL_KEY:
        return any(line.startswith(f"{policy.fence_id}:") for line in lines)
    return policy.fence_id in lines


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _document(path: Path) -> Any:
    text = _read(path)
    return json.loads(text) if text.strip() else {}


def _array_at(document: Any, pointer: str) -> list[Any]:
    node = document
    for token in pointer.removeprefix("/").split("/"):
        node = node.get(token) if isinstance(node, dict) else None
    return node if isinstance(node, list) else []


def settings_of(tree: Path) -> dict:
    """Parse the consumer's Claude settings file."""
    return json.loads((tree / SETTINGS_PATH).read_text(encoding="utf-8"))


def seed_settings(tree: Path, content: dict) -> Path:
    """Write a starting `.claude/settings.json` for a merge round trip."""
    path = tree / SETTINGS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")
    return path

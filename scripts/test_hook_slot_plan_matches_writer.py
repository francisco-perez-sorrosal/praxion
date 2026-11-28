"""The plan and the writer judge a finalize slot's link with one judgement: for every shape a
slot can hold, what the plan says it will do to the slot is what the writer then does.

Each case builds the shape in a scratch repository under `tmp_path`, reads the slot the way the
snapshot does, plans it with the real planner, runs the real writer, and compares the verb with
what happened to the slot: replaced by Praxion's hook, chained behind it (the occupant kept as
`<name>.pre-praxion`), or left as it was. Nothing outside `tmp_path` is read or written.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import install_git_hooks as writer  # noqa: E402
from _project_answers import Answers  # noqa: E402
from _project_classify import Render  # noqa: E402
from _project_contract import Contract  # noqa: E402
from _project_plan import ActionVerb, Command, PlanOptions, build  # noqa: E402
from _project_snapshot import (  # noqa: E402
    HookDirectory,
    ProjectSnapshot,
    _read_hook_slot,
    bytes_digest,
)
from _project_stamp import NOT_RECORDED, Profile, Stamp  # noqa: E402
from _project_surface import (  # noqa: E402
    Capability,
    HookSlot,
    Klass,
    Mode,
    Placement,
    Scope,
    SurfaceSpec,
)
from _state_repo import InRepo  # noqa: E402

SLOT = "post-merge"
VERSION = "0.70.0"
DISPATCHER = writer.FINALIZE_DISPATCHER
FINALIZE_HOOK = (
    Path(__file__).resolve().parent.parent
    / "claude"
    / "project-contract"
    / "templates"
    / "hooks"
    / "finalize-hook.sh"
).read_bytes()
TEAMS_HOOK = "#!/bin/sh\necho the team's own\n"

ANSWERS = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE}))
ROW = SurfaceSpec(
    SLOT, Scope.LOCAL, Klass.MACHINERY, HookSlot(SLOT), since=VERSION, changed_in=VERSION
)
CONTRACT = Contract(VERSION, (ROW,), (), "digest")
RENDERS = {SLOT: Render(bytes_digest(FINALIZE_HOOK))}

WRITTEN = "replaced by Praxion's hook"
CHAINED = "chained behind Praxion's hook"
UNTOUCHED = "left as it was"
PLANNED_EFFECT = {
    ActionVerb.ADD: WRITTEN,
    ActionVerb.UPDATE: WRITTEN,
    ActionVerb.CHAIN: CHAINED,
    ActionVerb.UNTOUCHED: UNTOUCHED,
    None: UNTOUCHED,  # a current slot plans no action
}


def _executable(path: Path, text: str = "#!/bin/sh\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)
    return path


def _cached(version: str) -> Path:
    return Path("home/.claude/plugins/cache/owner/praxion") / version / "scripts" / DISPATCHER


SELF_HOSTED = Path("dev/praxion/scripts") / DISPATCHER
OTHER_FILE = Path("bin/lefthook")


def _link_to(target: Path, *, live: bool) -> Callable[[Path, Path], None]:
    def make(hooks: Path, world: Path) -> None:
        if live:
            _executable(world / target)
        (hooks / SLOT).symlink_to(world / target)

    return make


def _nothing(hooks: Path, world: Path) -> None:
    pass


def _teams_file(hooks: Path, world: Path) -> None:
    _executable(hooks / SLOT, TEAMS_HOOK)


def _directory(hooks: Path, world: Path) -> None:
    (hooks / SLOT).mkdir()


# Each shape a finalize slot can hold, how to build it, and what the contract says becomes of it.
SHAPES = {
    "absent": (_nothing, WRITTEN),
    "a-foreign-regular-file": (_teams_file, CHAINED),
    "a-live-link-into-the-current-cache": (_link_to(_cached(VERSION), live=True), WRITTEN),
    "a-live-link-into-an-older-cache": (_link_to(_cached("0.5.0"), live=True), WRITTEN),
    "a-dangling-link-into-a-cache": (_link_to(_cached("0.1.0"), live=False), WRITTEN),
    "a-live-self-hosted-link": (_link_to(SELF_HOSTED, live=True), WRITTEN),
    "a-dangling-self-hosted-link": (_link_to(SELF_HOSTED, live=False), WRITTEN),
    "a-live-link-to-another-file": (_link_to(OTHER_FILE, live=True), CHAINED),
    "a-dangling-link-to-another-file": (_link_to(OTHER_FILE, live=False), CHAINED),
    "a-directory": (_directory, CHAINED),
}


@pytest.fixture
def scratch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A repository and a plugin tree under `tmp_path`, with git's configuration sandboxed."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True)
    plugin = tmp_path / "plugin"
    _executable(plugin / "scripts" / DISPATCHER)
    _executable(plugin / "scripts" / "assets" / "praxion-precommit-hook.sh.tmpl")
    return repo, plugin


def _planned(repo: Path) -> ActionVerb | None:
    hooks = repo / ".git" / "hooks"
    snapshot = ProjectSnapshot(
        root=repo,
        is_praxion_checkout=False,
        placement=InRepo(repo, repo / ".ai-state", repo),
        stamp=Stamp(VERSION, Profile.MANAGED, NOT_RECORDED, ANSWERS, {}),
        surfaces={},
        hooks=HookDirectory(hooks, None, {SLOT: _read_hook_slot(hooks, SLOT)}),
        dirty_tracked_paths=frozenset(),
    )
    plan = build(Command.APPLY, snapshot, ANSWERS, CONTRACT, RENDERS, PlanOptions(local_only=True))
    return next((action.verb for action in plan.actions if action.surface_id == SLOT), None)


def _done(hooks: Path, link_before: str | None) -> str:
    if os.path.lexists(hooks / f"{SLOT}.pre-praxion"):
        return CHAINED
    link_now = os.readlink(hooks / SLOT) if (hooks / SLOT).is_symlink() else None
    return UNTOUCHED if link_now is not None and link_now == link_before else WRITTEN


@pytest.mark.parametrize("shape", SHAPES)
def test_the_plans_verdict_for_a_finalize_slot_is_what_the_writer_then_does(scratch, shape):
    repo, plugin = scratch
    hooks = repo / ".git" / "hooks"
    make, promised = SHAPES[shape]
    make(hooks, repo.parent)
    link_before = os.readlink(hooks / SLOT) if (hooks / SLOT).is_symlink() else None

    planned = PLANNED_EFFECT[_planned(repo)]
    writer.install_or_heal(
        repo, "install", plugin, writer.NO_CAPABILITY_BLOCKS, hook_names=frozenset({SLOT})
    )

    assert planned == _done(hooks, link_before) == promised

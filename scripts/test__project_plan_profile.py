"""Unit tests for the profile a plan's stamp records: the snapshot's, so a Praxion checkout is
stamped `plugin-source` whatever an earlier stamp said. Plans are built in memory; nothing here
reads a file or runs git.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from _project_answers import Answers
from _project_classify import Render
from _project_contract import Contract
from _project_plan import Command, build
from _project_snapshot import HookDirectory, Missing, ProjectSnapshot, text_digest
from _project_stamp import NOT_RECORDED, Profile, Stamp
from _project_surface import (
    Capability,
    CreateIfAbsent,
    Klass,
    Mode,
    Placement,
    Scope,
    SurfaceSpec,
)
from _state_repo import InRepo

VERSION = "0.70.0"
ROOT = Path("/project")
ANSWERS = Answers(Mode.FULL, Placement.IN_REPO, frozenset({Capability.CORE}))
RECORD = SurfaceSpec(
    id="record",
    scope=Scope.COMMITTED,
    klass=Klass.RECORD,
    policy=CreateIfAbsent(".ai-state/record.md", "t/record.md"),
    since=VERSION,
    changed_in=VERSION,
)
CONTRACT = Contract(VERSION, (RECORD,), (), "contract-digest")
RENDERS = {RECORD.id: Render(text_digest("record\n"))}


def _snapshot(*, is_praxion_checkout: bool, stamp: Stamp | None = None) -> ProjectSnapshot:
    return ProjectSnapshot(
        root=ROOT,
        is_praxion_checkout=is_praxion_checkout,
        placement=InRepo(ROOT, ROOT / ".ai-state", ROOT),
        stamp=stamp,
        surfaces={RECORD.id: Missing()},
        hooks=HookDirectory(ROOT / ".git" / "hooks", None, {}),
        dirty_tracked_paths=frozenset(),
    )


def _stamped_profile(snapshot: ProjectSnapshot) -> Profile:
    plan = build(Command.APPLY, snapshot, ANSWERS, CONTRACT, RENDERS)
    assert plan.stamp is not None
    return plan.stamp.profile


@pytest.mark.parametrize(
    ("is_praxion_checkout", "profile"),
    [(True, Profile.PLUGIN_SOURCE), (False, Profile.MANAGED)],
    ids=["praxion-checkout", "managed-project"],
)
def test_a_first_stamp_records_the_profile_of_the_checkout(is_praxion_checkout, profile):
    assert _stamped_profile(_snapshot(is_praxion_checkout=is_praxion_checkout)) is profile


def test_a_praxion_checkout_stamped_managed_is_restamped_plugin_source():
    earlier = Stamp(VERSION, Profile.MANAGED, NOT_RECORDED, ANSWERS)

    restamped = _stamped_profile(_snapshot(is_praxion_checkout=True, stamp=earlier))

    assert restamped is Profile.PLUGIN_SOURCE

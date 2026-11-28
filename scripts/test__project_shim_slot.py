"""The run-time shim `praxion-run` sits in the hooks directory, but git never runs it, so nothing
can be chained behind it: an occupant of its slot that is not Praxion's shim is a place held by the
person's own file, which the plan leaves alone and `apply` refuses to write over, naming it.

The plan cases are built from values; the `apply` cases drive the command in-process over a
throwaway repository with a home of its own under `tmp_path`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from _exit_contract import EXIT_OK, EXIT_REFUSED
from _project_plan import ActionVerb, PlanOptions
from _project_plan_testkit import SHIM, plan_of, snapshot_of, verbs
from _project_snapshot import HookSlotReading, SlotKind, text_digest

# The helpers of the committed-surfaces tests, which build the same repositories.
from test__project_remove import run, set_up

SLOT = "praxion-run"
FOREIGN_FILE = HookSlotReading(SlotKind.FILE, digest=text_digest("somebody else's script"))
A_DIRECTORY = HookSlotReading(SlotKind.OTHER)
A_LINK_TO_NOWHERE = HookSlotReading(SlotKind.OTHER, symlink_target="../gone")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


@pytest.mark.parametrize(
    "occupant",
    [FOREIGN_FILE, A_DIRECTORY, A_LINK_TO_NOWHERE],
    ids=["a-foreign-file", "a-directory", "a-link-to-nowhere"],
)
def test_an_occupant_of_the_shim_slot_that_is_not_the_shim_is_held_never_chained(occupant):
    snapshot = snapshot_of(slots={SLOT: occupant})

    plan = plan_of(snapshot, rows=(SHIM,), options=PlanOptions(local_only=True))

    assert verbs(plan) == {SHIM.id: ActionVerb.UNTOUCHED}


def an_installed_project_whose_shim_slot_holds_a_directory_and_a_hook_is_missing(home):
    repo = set_up(home)
    hooks = repo / ".git" / "hooks"
    (hooks / "post-merge").unlink()
    (hooks / SLOT).unlink()
    (hooks / SLOT).mkdir()
    return repo, hooks


def test_apply_over_a_directory_in_the_shim_slot_refuses_naming_it_with_no_traceback(home):
    repo, hooks = an_installed_project_whose_shim_slot_holds_a_directory_and_a_hook_is_missing(home)

    status, _, err = run(home, repo, "apply", "--local-only")

    assert status == EXIT_REFUSED
    assert f".git/hooks/{SLOT}" in err
    assert "move it aside, then: praxion-project apply" in err
    assert (hooks / SLOT).is_dir()
    assert not (hooks / "post-merge").exists()


def test_apply_over_a_foreign_file_in_the_shim_slot_refuses_and_leaves_the_file_as_it_was(home):
    repo = set_up(home)
    shim = repo / ".git" / "hooks" / SLOT
    shim.write_text("#!/bin/sh\necho the team's own\n")
    (repo / ".git" / "hooks" / "post-merge").unlink()

    status, _, err = run(home, repo, "apply", "--local-only")

    assert status == EXIT_REFUSED
    assert "move it aside" in err
    assert shim.read_text() == "#!/bin/sh\necho the team's own\n"


def test_once_the_occupant_is_moved_aside_apply_installs_the_shim(home):
    repo, hooks = an_installed_project_whose_shim_slot_holds_a_directory_and_a_hook_is_missing(home)
    (hooks / SLOT).rmdir()

    status, _, err = run(home, repo, "apply", "--local-only")

    assert status == EXIT_OK, err
    assert (hooks / SLOT).is_file()
    assert (hooks / "post-merge").exists()

"""Unit tests for what each command of `_project_plan.py` plans or refuses: the filters of
`--local-only` and `status`, and the refusals of an unready or a dirty project.
Plans are built from snapshot values in memory; nothing here reads a file or runs git.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from _exit_contract import EXIT_REFUSED
from _project_plan import (
    PLUGIN_UPDATE,
    ActionVerb,
    Command,
    PlanOptions,
    PlanRefused,
    status,
)
from _project_plan_testkit import (
    ANSWERS,
    BLOCK,
    EDITED,
    EVERY_ROW,
    FILE,
    FINALIZE_HOOK,
    RENDERS,
    SHIM,
    by_id,
    contract_of,
    pending_snapshot,
    plan_of,
    snapshot_of,
    stale_snapshot,
    stamp_of,
    verbs,
)
from _project_snapshot import (
    HookSlotReading,
    Missing,
    SlotKind,
)
from _project_stamp import (
    NOT_RECORDED,
    STAMP_PATH,
    Ahead,
    LegacyStamp,
)
from _project_surface import (
    Scope,
)

# --- Filters --------------------------------------------------------------------------------------


def test_local_only_plans_this_clones_machinery_and_never_the_stamp():
    snapshot = snapshot_of(
        surfaces={FILE.id: Missing()},
        slots={"praxion-run": HookSlotReading(SlotKind.ABSENT)},
        stamp=stamp_of(contract="0.66.0"),
    )
    plan = plan_of(snapshot, options=PlanOptions(local_only=True))
    assert verbs(plan) == {SHIM.id: ActionVerb.ADD}
    assert plan.stamp is None


def test_status_reports_every_state_and_committed_only_drops_the_local_ones():
    snapshot = snapshot_of(slots={"praxion-run": HookSlotReading(SlotKind.ABSENT)})
    contract = contract_of(*EVERY_ROW)
    every = status(snapshot, ANSWERS, contract, RENDERS)
    assert set(every) == {spec.id for spec in EVERY_ROW}
    committed = status(snapshot, ANSWERS, contract, RENDERS, committed_only=True)
    assert set(committed) == {spec.id for spec in EVERY_ROW if spec.scope is Scope.COMMITTED}
    assert committed[FILE.id] == every[FILE.id]


def test_status_reports_a_project_ahead_of_the_plugin_without_refusing():
    snapshot = snapshot_of(stamp=Ahead("0.99.0"))
    assert set(status(snapshot, ANSWERS, contract_of(*EVERY_ROW), RENDERS)) == {
        spec.id for spec in EVERY_ROW
    }


def test_hooks_kept_outside_the_repository_are_named_by_the_setting_as_written():
    snapshot = snapshot_of(
        slots={"praxion-run": HookSlotReading(SlotKind.ABSENT)},
        hooks_directory=Path("/shared/hooks"),
        configured_hooks="~/shared-hooks",
    )
    assert by_id(plan_of(snapshot))[SHIM.id].path == "~/shared-hooks/praxion-run"
    bare = snapshot_of(
        slots={"praxion-run": HookSlotReading(SlotKind.ABSENT)},
        hooks_directory=Path("/shared/hooks"),
    )
    assert by_id(plan_of(bare))[SHIM.id].path == "/shared/hooks/praxion-run"


# --- Refusals -------------------------------------------------------------------------------------


@pytest.mark.parametrize("command", [Command.APPLY, Command.UPGRADE])
def test_a_project_ahead_of_the_plugin_is_refused_with_the_plugin_update(command):
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot_of(stamp=Ahead("0.99.0")), command=command)
    error = refused.value
    assert error.status == EXIT_REFUSED
    assert error.code == "plugin-older"
    assert error.cause == (
        "the installed plugin is older than this project's setup (contract 0.70.0 < 0.99.0)."
    )
    assert error.why == "Changing it would undo a newer Praxion's work."
    assert error.fixes == (f"{PLUGIN_UPDATE}, then re-run: praxion-project {command.value}",)
    assert error.paths == ()


def test_an_upgrade_of_a_project_never_set_up_is_refused_and_names_the_setup():
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot_of(stamp=None), command=Command.UPGRADE)
    error = refused.value
    assert error.code == "not-set-up"
    assert error.cause == "Praxion is not set up in /project."
    assert error.why == "There is no setup here to bring current."
    assert error.fixes == ("praxion-project apply   (in a session: /praxion:onboard-project)",)


def test_a_local_only_setup_of_a_project_never_set_up_is_refused():
    with pytest.raises(PlanRefused, match="not set up"):
        plan_of(snapshot_of(stamp=None), options=PlanOptions(local_only=True))


def test_an_apply_or_an_upgrade_of_a_set_up_project_proceeds():
    assert plan_of(snapshot_of(stamp=None)).stamp is not None
    assert plan_of(snapshot_of(stamp=LegacyStamp(NOT_RECORDED)), command=Command.UPGRADE).stamp


def test_a_dirty_file_the_plan_would_change_is_refused_with_its_path():
    snapshot = stale_snapshot(FILE, BLOCK, dirty={"CONTRIBUTING.md", "CLAUDE.md", "README.md"})
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot, command=Command.UPGRADE)
    error = refused.value
    assert error.status == EXIT_REFUSED
    assert error.code == "dirty-files"
    assert error.cause == "2 file(s) it would change have uncommitted changes."
    assert error.why == "Praxion's changes would mix with yours in the same diff."
    assert error.paths == ("CLAUDE.md", "CONTRIBUTING.md")
    assert error.fixes == (
        "commit or stash them, then: praxion-project upgrade",
        "praxion-project upgrade --allow-dirty",
    )


def test_a_dirty_stamp_is_a_file_the_plan_would_change():
    snapshot = snapshot_of(stamp=stamp_of(contract="0.66.0"), dirty={STAMP_PATH})
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot)
    assert refused.value.paths == (STAMP_PATH,)


def test_dirty_files_the_plan_leaves_alone_are_no_reason_to_refuse():
    untouched = snapshot_of(dirty={"CONTRIBUTING.md", ".git/hooks/praxion-run"})
    assert plan_of(untouched).is_up_to_date
    kept = pending_snapshot(dirty={"CLAUDE.md"})
    plan = plan_of(kept, options=PlanOptions(keep=frozenset({BLOCK.id})))
    assert verbs(plan)[BLOCK.id] is ActionVerb.KEEP


def test_a_dirty_hook_in_a_tracked_hooks_directory_is_a_file_the_plan_would_change():
    snapshot = snapshot_of(
        slots={"post-merge": HookSlotReading(SlotKind.FILE, digest=EDITED)},
        hooks_directory=Path("/project/.githooks"),
        configured_hooks=".githooks",
        dirty={".githooks/post-merge"},
    )
    with pytest.raises(PlanRefused) as refused:
        plan_of(snapshot, rows=(FINALIZE_HOOK,))
    assert refused.value.code == "dirty-files"
    assert refused.value.paths == (".githooks/post-merge",)


def test_allow_dirty_plans_over_uncommitted_changes():
    snapshot = stale_snapshot(FILE, dirty={"CONTRIBUTING.md"})
    plan = plan_of(snapshot, options=PlanOptions(allow_dirty=True))
    assert verbs(plan)[FILE.id] is ActionVerb.UPDATE

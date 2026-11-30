"""A driven step whose agent wrote a fixture's shared hooks or Praxion's configuration stops.

In a fixture repository (a scratch main checkout with a linked worktree the step loop runs in),
an agent that writes the shared hook directory, sets one of Praxion's configuration keys, or runs
the lifecycle command's writing verb live in the worktree ends the step's record with the stop
cause `environment-disturbed`, without the restore authorisation: no gate runs, nothing is
committed, and the fixture's common directory is left as the agent left it.
"""

from __future__ import annotations

import pytest

from tests.acceptance.drivers import shared_state as ss
from tests.acceptance.drivers import step_loop as sl
from tests.e2e.drivers import environment_journey as journey

AGENT_WRITES = {
    "a shared hook": ss.add_hook("pre-rebase", "#!/bin/sh\necho written from the worktree\n"),
    "Praxion's merge driver key": ss.set_config(
        ss.MERGE_DRIVER_KEY, ss.praxion_merge_driver_value()
    ),
    "Praxion's hook location key": ss.set_config(ss.HOOKS_PATH_KEY, ".praxion-hooks"),
    "a live onboarding run": journey.live_onboarding_in_the_worktree,
}


@pytest.mark.parametrize("write", AGENT_WRITES.values(), ids=AGENT_WRITES.keys())
def test_the_driven_steps_record_ends_environment_disturbed(tmp_path, write):
    watched = ss.watched_loop(tmp_path, linked=True, hooks_path="")

    returned = ss.attempt_disturbing(watched, write)

    assert ss.stopped_disturbed(returned), returned.doc
    assert returned.exit_code == 2


@pytest.mark.parametrize("write", AGENT_WRITES.values(), ids=AGENT_WRITES.keys())
def test_the_disturbed_step_runs_no_gate_and_commits_nothing_in_either_checkout(tmp_path, write):
    watched = ss.watched_loop(tmp_path, linked=True, hooks_path="")
    worktree_head = sl.head(watched.task)
    main_head = ss.git(watched, "rev-parse", "HEAD", cwd=watched.main)

    ss.attempt_disturbing(watched, write)

    assert not ss.gate_ran(watched)
    assert sl.head(watched.task) == worktree_head
    assert ss.git(watched, "rev-parse", "HEAD", cwd=watched.main) == main_head


def test_the_fixtures_common_directory_is_left_as_the_agent_left_it(tmp_path):
    watched = ss.watched_loop(tmp_path, linked=True, hooks_path="")
    disturb, left = ss.capturing(AGENT_WRITES["a live onboarding run"])

    returned = ss.attempt_disturbing(watched, disturb)

    assert ss.stopped_disturbed(returned), returned.doc
    assert ss.shared_state(watched) == left

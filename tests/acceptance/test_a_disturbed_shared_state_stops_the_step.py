"""A change to the machine's shared state stops the driven step that made it.

The step-loop driver takes its reference of the watched shared state at its first call when the
pipeline has none, and says so. When it takes back an agent's return it compares before the
step's gate: on a difference it runs no gate, commits nothing, leaves the agent's edits in place
uncommitted and stops with `environment-disturbed`, the way it stops for a human decision. A
difference that appears while the gate runs refuses the commit. Watched are the git common
directory's hook directory and configuration (except git's own branch and remote bookkeeping),
everything under the Praxion home and the Claude configuration directory's settings file, global
instructions link and plugin registry. The report names each changed entry and the check point,
offers restore, accept or investigate, and prints no watched contents. A watched entry the check
cannot read refuses too.
"""

from __future__ import annotations

import os
import re
from dataclasses import replace

import pytest

from tests.acceptance.drivers import shared_state as ss
from tests.acceptance.drivers import step_loop as sl

SECRET = "-".join(("sk", "live", "acceptance", "4f9c2e71d0"))

DISTURBANCES = {
    "a hook added": ss.add_hook("pre-rebase"),
    "a hook removed": ss.remove_hook(ss.SEEDED_HOOK),
    "a hook's bytes changed": ss.rewrite_hook(ss.SEEDED_HOOK, "#!/bin/sh\nexit 1\n"),
    "a hook turned into a link": ss.hook_becomes_link(ss.SEEDED_HOOK),
    "a hook link's target changed": ss.relink_hook(ss.SEEDED_LINK),
    "a hook's executable bit cleared": ss.clear_executable_bit(ss.SEEDED_HOOK),
    "a configuration key added": ss.set_config("alias.co", "checkout"),
    "a configuration value changed": ss.set_config(ss.SEEDED_KEY, "no"),
    "a configuration key removed": ss.unset_config(ss.SEEDED_KEY),
    "Praxion's merge driver set": ss.set_config(
        ss.MERGE_DRIVER_KEY, ss.praxion_merge_driver_value()
    ),
    "a file added under the Praxion home": ss.write_under_praxion_home("sidecars/stray/state.json"),
    "the project registry rewritten": ss.write_under_praxion_home(
        "projects.json", '{"projects": [1]}\n'
    ),
    "a directory added under the Praxion home": ss.make_directory_under_praxion_home("cache/new"),
    "the Claude settings changed": ss.write_claude_file("settings.json", '{"theme": "light"}\n'),
    "the global instructions relinked": ss.retarget_global_instructions(),
    "the global instructions' bytes changed": ss.rewrite_global_instructions_target("# Changed\n"),
    "the plugin registry changed": ss.write_claude_file("plugins/installed_plugins.json", "{}\n"),
}


# -- What counts as a disturbance ---------------------------------------------------------------


@pytest.mark.parametrize("disturbance", DISTURBANCES.values(), ids=DISTURBANCES.keys())
def test_a_return_after_a_change_to_the_watched_state_stops_with_environment_disturbed(
    tmp_path, disturbance
):
    watched = ss.watched_loop(tmp_path)

    returned = ss.attempt_disturbing(watched, disturbance)

    assert ss.stopped_disturbed(returned), returned.doc
    assert returned.exit_code == 2


def test_gits_own_branch_and_remote_bookkeeping_never_stops_a_step(tmp_path):
    watched = ss.watched_loop(tmp_path)

    returned = ss.attempt_disturbing(watched, ss.git_bookkeeping())

    assert not ss.stopped_disturbed(returned), returned.doc
    assert (returned.recorded or {}).get("commit") is not None, returned.doc


def test_a_return_that_changed_nothing_shared_commits_as_before(tmp_path):
    watched = ss.watched_loop(tmp_path)

    returned = ss.attempt_disturbing(watched, None)

    assert (returned.recorded or {}).get("commit") is not None, returned.doc


# -- The reference ------------------------------------------------------------------------------


def test_the_drivers_first_call_in_a_pipeline_with_no_reference_takes_one_and_says_so(tmp_path):
    watched = ss.watched_loop(tmp_path)

    first = sl.next_action(watched.task)

    assert "reference" in first.text().lower(), first.text()


def test_a_change_made_before_the_reference_was_taken_is_not_a_disturbance(tmp_path):
    watched = ss.watched_loop(tmp_path)
    ss.add_hook("pre-rebase")(watched)

    returned = ss.attempt_disturbing(watched, None)

    assert not ss.stopped_disturbed(returned), returned.doc


# -- Before the gate ----------------------------------------------------------------------------


@pytest.mark.parametrize("marker", ["complete", "blocked", "partial", "none"])
def test_a_disturbed_return_stops_whatever_its_terminal_marker(tmp_path, marker):
    watched = ss.watched_loop(tmp_path)

    returned = ss.attempt_disturbing(watched, ss.add_hook("pre-rebase"), marker=marker)

    assert ss.stopped_disturbed(returned), returned.doc


def test_a_disturbed_return_runs_no_gate_and_commits_nothing(tmp_path):
    watched = ss.watched_loop(tmp_path)
    head_before = sl.head(watched.task)

    ss.attempt_disturbing(watched, ss.add_hook("pre-rebase"))

    assert not ss.gate_ran(watched), "the step's gate ran after a disturbed return"
    assert sl.head(watched.task) == head_before


def test_a_disturbed_return_leaves_the_agents_edits_in_place_uncommitted(tmp_path):
    watched = ss.watched_loop(tmp_path)
    step = watched.task.step("41")

    ss.attempt_disturbing(watched, ss.add_hook("pre-rebase"))

    assert (watched.task.root / step.source).read_text() == "def value():\n    return '41'\n"
    assert step.source in ss.uncommitted_paths(watched)


def test_a_disturbed_return_restores_nothing_without_the_authorisation(tmp_path):
    watched = ss.watched_loop(tmp_path)

    ss.attempt_disturbing(watched, ss.add_hook("pre-rebase", "#!/bin/sh\necho added\n"))

    assert (watched.hooks / "pre-rebase").read_text() == "#!/bin/sh\necho added\n"


# -- During the gate ----------------------------------------------------------------------------


def _hook_writing_step() -> sl.Step:
    """A step whose own check writes a hook into the shared hook directory before it passes."""
    code = (
        "import pathlib, sys, pytest; "
        "hook = pathlib.Path('.git/hooks/pre-rebase'); "
        "hook.write_text('#!/bin/sh' + chr(10) + 'exit 0' + chr(10)); hook.chmod(0o755); "
        "sys.exit(pytest.main(['tests/test_step_41.py', '-q', '-p', 'no:cacheprovider']))"
    )
    step = sl.Step("41", declares_check=False)
    check = f'{sl.PYTHON} -c "{code}"'
    return replace(step, annotations=(f"**Check**: `{check}` expects pass=1 fail=0 skip=0",))


def test_a_disturbance_made_while_the_gate_runs_refuses_the_commit(tmp_path):
    watched = ss.watched_loop(tmp_path, _hook_writing_step())
    head_before = sl.head(watched.task)

    returned = ss.attempt_disturbing(watched, None)

    assert ss.stopped_disturbed(returned), returned.doc
    assert sl.head(watched.task) == head_before


def test_a_refused_commit_says_the_difference_appeared_while_the_gate_ran(tmp_path):
    watched = ss.watched_loop(tmp_path, _hook_writing_step())

    returned = ss.attempt_disturbing(watched, None)

    assert ss.stopped_disturbed(returned), returned.doc
    assert "gate" in ss.report_text(returned).lower()
    assert "pre-rebase" in ss.report_text(returned)


# -- What a refusal reports ---------------------------------------------------------------------


def _report_of_a_mixed_disturbance(tmp_path) -> tuple[ss.Watched, str]:
    watched = ss.watched_loop(tmp_path)
    disturbance = ss.all_of(
        ss.rewrite_hook(ss.SEEDED_HOOK, f"#!/bin/sh\nTOKEN={SECRET}\n"),
        ss.set_config("credential.helper", f"store --token {SECRET}"),
        ss.write_claude_file("settings.json", f'{{"apiKeyHelper": "echo {SECRET}"}}\n'),
    )
    returned = ss.attempt_disturbing(watched, disturbance)
    assert ss.stopped_disturbed(returned), returned.doc
    return watched, ss.report_text(returned)


def test_the_report_names_each_changed_entry(tmp_path):
    _, report = _report_of_a_mixed_disturbance(tmp_path)

    named = {
        entry: entry in report for entry in (ss.SEEDED_HOOK, "credential.helper", "settings.json")
    }
    assert all(named.values()), named


def test_the_report_prints_no_watched_contents_and_no_foreign_configuration_value(tmp_path):
    _, report = _report_of_a_mixed_disturbance(tmp_path)

    assert SECRET not in report, "a watched file's contents or a configuration value was printed"


def test_the_report_names_the_check_point_the_step_and_before_its_gate(tmp_path):
    _, report = _report_of_a_mixed_disturbance(tmp_path)

    assert re.search(r"\b41\b", report), report
    assert "before" in report.lower(), report


def test_the_report_offers_restore_accept_and_investigate(tmp_path):
    _, report = _report_of_a_mixed_disturbance(tmp_path)

    choices = {word: word in report.lower() for word in ("restore", "accept", "investigate")}
    assert all(choices.values()), choices


def test_the_report_says_when_the_reference_was_taken(tmp_path):
    _, report = _report_of_a_mixed_disturbance(tmp_path)

    assert re.search(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", report), report


def test_the_report_says_which_entries_may_be_restored_unattended(tmp_path):
    _, report = _report_of_a_mixed_disturbance(tmp_path)

    assert "unattended" in report.lower(), report


def test_the_report_names_where_the_references_bytes_are_kept(tmp_path):
    watched, report = _report_of_a_mixed_disturbance(tmp_path)

    kept = [p for p in ss.existing_paths_named(report, tmp_path) if watched.hooks not in p.parents]
    assert kept, f"the report names no existing place holding the reference's bytes:\n{report}"


# -- A check that cannot read fails closed ------------------------------------------------------


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads a file whatever its mode")
def test_a_watched_entry_the_check_cannot_read_refuses_and_names_it(tmp_path):
    watched = ss.watched_loop(tmp_path)
    unreadable = watched.hooks / ss.SEEDED_HOOK
    try:
        returned = ss.attempt_disturbing(watched, lambda w: unreadable.chmod(0o000))
    finally:
        unreadable.chmod(0o755)

    assert ss.stopped_disturbed(returned), returned.doc
    assert ss.SEEDED_HOOK in ss.report_text(returned)


# -- Any managed project's common directory -----------------------------------------------------


def test_a_return_from_a_linked_worktree_that_wrote_the_shared_hooks_stops(tmp_path):
    watched = ss.watched_loop(tmp_path, linked=True)

    returned = ss.attempt_disturbing(watched, ss.add_hook("pre-rebase"))

    assert ss.stopped_disturbed(returned), returned.doc


def test_a_return_that_moved_the_hook_location_of_another_hook_manager_stops(tmp_path):
    watched = ss.watched_loop(tmp_path, hooks_path=".husky/_")

    returned = ss.attempt_disturbing(watched, ss.set_config(ss.HOOKS_PATH_KEY, ".githooks"))

    assert ss.stopped_disturbed(returned), returned.doc


def test_hooks_an_earlier_release_wrote_are_watched_like_any_other(tmp_path):
    watched = ss.watched_loop(tmp_path, earlier_release_hooks=True)

    returned = ss.attempt_disturbing(watched, ss.remove_hook("pre-commit"))

    assert ss.stopped_disturbed(returned), returned.doc

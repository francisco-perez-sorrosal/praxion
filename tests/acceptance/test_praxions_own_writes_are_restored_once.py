"""A first disturbance made only of Praxion's own writes is restored byte-exact; nothing else is.

With the restore authorisation the user gave at intake, a first disturbance whose every changed
entry is Praxion's own (a shared hook whose new bytes a Praxion release writes there, or one of
Praxion's configuration keys set to a value Praxion writes) is put back exactly as the reference
holds it, never recomposed from the installed release, then compared again; the check point goes
on as if it had found nothing. The restore is recorded in the pipeline's learnings and told to the
user in one line. Anything else, and any second disturbance, restores nothing and stops. An
earlier release's hooks come back as that release wrote them.
"""

from __future__ import annotations

import os
import re

import pytest

from tests.acceptance.drivers import shared_state as ss
from tests.acceptance.drivers import step_loop as sl

PRAXION_KEY_WRITE = ss.set_config(ss.MERGE_DRIVER_KEY, ss.praxion_merge_driver_value())
EARLIER_GATE_ADDED = ss.add_hook("pre-commit", ss.EARLIER_COMMIT_GATE)


def _authorised(tmp_path, *steps: sl.Step, **layout) -> ss.Watched:
    watched = ss.watched_loop(tmp_path, *steps, **layout)
    ss.authorise_unattended_restores(watched)
    return watched


def _reference_of(watched: ss.Watched) -> dict[str, object]:
    """The state the driver's first call takes as the reference: nothing changes before it."""
    return ss.shared_state(watched)


# -- What is restored unattended ----------------------------------------------------------------


@pytest.mark.parametrize(
    "disturbance",
    [PRAXION_KEY_WRITE, EARLIER_GATE_ADDED],
    ids=["Praxion's merge driver key", "a hook with an earlier release's bytes"],
)
def test_a_first_disturbance_of_praxions_own_writes_is_restored_and_the_step_commits(
    tmp_path, disturbance
):
    watched = _authorised(tmp_path)
    reference = _reference_of(watched)

    returned = ss.attempt_disturbing(watched, disturbance)

    assert ss.shared_state(watched) == reference
    assert (returned.recorded or {}).get("commit") is not None, returned.doc
    assert ss.gate_ran(watched)


SHAPES = tuple(ss.merge_driver_shapes(ss.REPO_ROOT).keys())
FOREIGN_SHAPES = tuple(ss.foreign_merge_driver_shapes(ss.REPO_ROOT).keys())


@pytest.mark.parametrize("shape", SHAPES)
def test_each_merge_driver_shape_a_praxion_release_writes_is_restored_unattended(tmp_path, shape):
    watched = _authorised(tmp_path)
    reference = _reference_of(watched)
    value = ss.merge_driver_shapes(watched.hooks)[shape]

    returned = ss.attempt_disturbing(watched, ss.set_config(ss.MERGE_DRIVER_KEY, value))

    assert ss.shared_state(watched) == reference
    assert (returned.recorded or {}).get("commit") is not None, returned.doc


@pytest.mark.parametrize("shape", FOREIGN_SHAPES)
def test_a_merge_driver_value_outside_the_shapes_praxion_writes_restores_nothing(tmp_path, shape):
    watched = _authorised(tmp_path)
    _reference_of(watched)
    value = ss.foreign_merge_driver_shapes(tmp_path / "another-project")[shape]
    disturb, left = ss.capturing(ss.set_config(ss.MERGE_DRIVER_KEY, value))

    returned = ss.attempt_disturbing(watched, disturb)

    assert ss.stopped_disturbed(returned), returned.doc
    assert ss.shared_state(watched) == left


UNRECORDED_EARLIER_WRITES = {
    "an earlier release's finalize link": ss.relink_to_dispatcher("post-checkout"),
    "an earlier commit gate's bytes in another slot": ss.rewrite_hook(
        ss.SEEDED_HOOK, ss.EARLIER_COMMIT_GATE
    ),
    "a hook location outside the common directory": ss.set_config(ss.HOOKS_PATH_KEY, ".githooks"),
}


@pytest.mark.parametrize(
    "disturbance", UNRECORDED_EARLIER_WRITES.values(), ids=UNRECORDED_EARLIER_WRITES.keys()
)
def test_an_earlier_releases_write_the_history_does_not_record_restores_nothing(
    tmp_path, disturbance
):
    watched = _authorised(tmp_path)
    _reference_of(watched)
    disturb, left = ss.capturing(disturbance)

    returned = ss.attempt_disturbing(watched, disturb)

    assert ss.stopped_disturbed(returned), returned.doc
    assert ss.shared_state(watched) == left


def test_the_installed_releases_composition_written_over_an_earlier_releases_hooks_is_undone_byte_exact(
    tmp_path,
):
    watched = _authorised(tmp_path, earlier_release_hooks=True)
    reference = _reference_of(watched)
    composition = ss.praxion_composition_entries(watched, tmp_path)

    returned = ss.attempt_disturbing(watched, ss.install_entries(composition))

    assert ss.hook_entries(watched.hooks) == reference["hooks"], (
        "the earlier release's hooks did not come back as they were"
    )
    assert (returned.recorded or {}).get("commit") is not None, returned.doc


def test_a_restore_puts_back_a_removed_praxion_key_as_absent(tmp_path):
    watched = _authorised(tmp_path)
    _reference_of(watched)

    ss.attempt_disturbing(watched, PRAXION_KEY_WRITE)

    assert ss.config_value(watched, ss.MERGE_DRIVER_KEY) is None


# -- What is never restored unattended ----------------------------------------------------------

NEVER_RESTORED = {
    "a hook with other bytes": ss.rewrite_hook(ss.SEEDED_HOOK, "#!/bin/sh\nexit 1\n"),
    "a removed hook": ss.remove_hook(ss.SEEDED_HOOK),
    "another configuration key": ss.set_config("alias.co", "checkout"),
    "Praxion's key with a value Praxion never writes": ss.set_config(ss.MERGE_DRIVER_KEY, "cat %A"),
    "a file under the Praxion home": ss.write_under_praxion_home("sidecars/stray/state.json"),
    "a watched Claude file": ss.write_claude_file("settings.json", '{"theme": "light"}\n'),
    "Praxion's own write beside a foreign one": ss.all_of(
        PRAXION_KEY_WRITE, ss.set_config("alias.co", "checkout")
    ),
}


@pytest.mark.parametrize("disturbance", NEVER_RESTORED.values(), ids=NEVER_RESTORED.keys())
def test_a_disturbance_with_any_entry_that_is_not_praxions_own_restores_nothing_and_stops(
    tmp_path, disturbance
):
    watched = _authorised(tmp_path)
    _reference_of(watched)

    disturb, left = ss.capturing(disturbance)

    returned = ss.attempt_disturbing(watched, disturb)

    assert ss.stopped_disturbed(returned), returned.doc
    assert ss.shared_state(watched) == left, (
        "an entry was restored although not every one is Praxion's own"
    )


def test_a_changed_copy_of_a_hook_praxion_displaced_is_never_restored_unattended(tmp_path):
    watched = _authorised(tmp_path)
    ss.add_hook("pre-commit.pre-praxion", "#!/bin/sh\necho the project's own gate\n")(watched)
    _reference_of(watched)

    returned = ss.attempt_disturbing(
        watched, ss.rewrite_hook("pre-commit.pre-praxion", "#!/bin/sh\necho changed\n")
    )

    assert ss.stopped_disturbed(returned), returned.doc
    assert (watched.hooks / "pre-commit.pre-praxion").read_text() == "#!/bin/sh\necho changed\n"


def test_without_the_authorisation_even_praxions_own_write_stops_for_the_user(tmp_path):
    watched = ss.watched_loop(tmp_path)

    returned = ss.attempt_disturbing(watched, PRAXION_KEY_WRITE)

    assert ss.stopped_disturbed(returned), returned.doc
    assert ss.config_value(watched, ss.MERGE_DRIVER_KEY) == ss.praxion_merge_driver_value()


# -- A restore that does not take ---------------------------------------------------------------


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes a directory whatever its mode")
def test_a_restore_that_does_not_take_stops_as_a_failed_restore(tmp_path):
    watched = _authorised(tmp_path)
    _reference_of(watched)

    def disturb_then_lock(w: ss.Watched) -> None:
        EARLIER_GATE_ADDED(w)
        w.hooks.chmod(0o555)

    try:
        returned = ss.attempt_disturbing(watched, disturb_then_lock)
    finally:
        watched.hooks.chmod(0o755)

    report = ss.report_text(returned).lower()
    assert returned.outcome == "needs-human", returned.doc
    assert "restor" in report, report
    assert "fail" in report, report
    assert (returned.recorded or {}).get("commit") is None


# -- Logged and told ----------------------------------------------------------------------------


def test_a_restore_is_recorded_in_the_pipelines_learnings_with_fingerprints(tmp_path):
    watched = _authorised(tmp_path)
    _reference_of(watched)

    ss.attempt_disturbing(watched, PRAXION_KEY_WRITE)

    learnings = (watched.task.task_dir / "LEARNINGS.md").read_text(encoding="utf-8")
    assert ss.MERGE_DRIVER_KEY in learnings, learnings
    assert len(set(re.findall(r"\b[0-9a-f]{12,64}\b", learnings))) >= 2, learnings


def test_a_restore_is_told_to_the_user_in_one_line(tmp_path):
    watched = _authorised(tmp_path)
    _reference_of(watched)

    returned = ss.attempt_disturbing(watched, PRAXION_KEY_WRITE)

    told = [
        line
        for line in returned.text().splitlines()
        if "restor" in line.lower() and ss.MERGE_DRIVER_KEY in line
    ]
    assert told, returned.text()


# -- A second disturbance -----------------------------------------------------------------------


def _second_disturbance(tmp_path) -> tuple[ss.Watched, sl.Envelope]:
    watched = _authorised(tmp_path, sl.Step("41"), sl.Step("42", check_marker=ss.GATE_MARKER))
    _reference_of(watched)
    first = ss.attempt_disturbing(watched, PRAXION_KEY_WRITE)
    assert (first.recorded or {}).get("commit") is not None, first.doc
    return watched, ss.attempt_disturbing(watched, EARLIER_GATE_ADDED)


def test_a_second_disturbance_restores_nothing_even_when_it_is_praxions_own(tmp_path):
    watched, second = _second_disturbance(tmp_path)

    assert ss.stopped_disturbed(second), second.doc
    assert (watched.hooks / "pre-commit").read_bytes() == ss.EARLIER_COMMIT_GATE
    assert not ss.gate_ran(watched)


def test_a_second_disturbance_names_the_first_and_asks_for_a_root_cause_step(tmp_path):
    _, second = _second_disturbance(tmp_path)

    report = ss.report_text(second)
    assert ss.MERGE_DRIVER_KEY in report, report
    assert "restor" in report.lower(), report
    assert re.search(r"root[ -]cause", report, re.IGNORECASE), report

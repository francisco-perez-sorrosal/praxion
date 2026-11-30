"""Every check point outside the driven step compares the shared state with the reference.

A commit through the assistant's shell, by the orchestrator or any agent, in a checkout whose
pipeline has a reference, is refused with `environment-disturbed` and commits nothing when the
watched state differs; a checkout with no pipeline reference is not affected. An agent the
orchestrator started outside the step loop is compared when it ends, and the report names it.
The exit procedure compares with the intake reference before any merge and stops on a difference
the per-step checks missed. A change the user accepts as intended becomes the reference for the
changed entries only, so it stops the pipeline once, and the exit counts it.
"""

from __future__ import annotations

from tests.acceptance.drivers import shared_state as ss
from tests.acceptance.drivers import step_loop as sl


def _with_reference(tmp_path) -> ss.Watched:
    watched = ss.watched_loop(tmp_path)
    sl.next_action(watched.task)  # the driver's first call takes the pipeline's reference
    return watched


# -- A commit through the assistant's shell -----------------------------------------------------


def test_a_shell_commit_after_a_disturbance_is_refused_with_environment_disturbed(tmp_path):
    watched = _with_reference(tmp_path)
    ss.add_hook("pre-rebase")(watched)

    verdict = ss.shell_commit(watched)

    assert verdict.refused, verdict.text
    assert ss.CAUSE in verdict.text, verdict.text
    assert "pre-rebase" in verdict.text, verdict.text


def test_a_refused_shell_commit_prints_no_watched_contents(tmp_path):
    secret = "-".join(("ghp", "acceptance", "9d3e1f0b27"))
    watched = _with_reference(tmp_path)
    ss.write_claude_file("settings.json", f'{{"apiKeyHelper": "echo {secret}"}}\n')(watched)

    verdict = ss.shell_commit(watched)

    assert verdict.refused, verdict.text
    assert secret not in verdict.text


def test_a_shell_commit_in_an_undisturbed_pipeline_checkout_is_not_refused_for_its_state(tmp_path):
    watched = _with_reference(tmp_path)

    verdict = ss.shell_commit(watched)

    assert ss.CAUSE not in verdict.text, verdict.text


def test_a_shell_commit_in_a_checkout_with_no_pipeline_reference_is_not_affected(tmp_path):
    watched = ss.watched_loop(tmp_path)
    ss.add_hook("pre-rebase")(watched)

    verdict = ss.shell_commit(watched)

    assert not verdict.refused, verdict.text
    assert ss.CAUSE not in verdict.text, verdict.text


# -- An out-of-loop agent's return --------------------------------------------------------------


def test_an_out_of_loop_agent_that_disturbed_the_state_is_named_in_the_report(tmp_path):
    watched = _with_reference(tmp_path)
    ss.set_config(ss.MERGE_DRIVER_KEY, ss.praxion_merge_driver_value())(watched)

    compared = ss.out_of_loop_return(watched, "systems-architect")

    assert compared.disturbed, compared.text
    assert ss.CAUSE in compared.text, compared.text
    assert "systems-architect" in compared.text, compared.text


def test_an_out_of_loop_agent_that_left_the_state_alone_is_not_reported(tmp_path):
    watched = _with_reference(tmp_path)

    compared = ss.out_of_loop_return(watched, "verifier")

    assert not compared.disturbed, compared.text


# -- The exit comparison ------------------------------------------------------------------------


def test_the_exit_stops_before_the_merge_on_a_difference_the_per_step_checks_missed(tmp_path):
    watched = _with_reference(tmp_path)
    ss.write_under_praxion_home("sidecars/stray/state.json")(watched)

    compared = ss.exit_comparison(watched)

    assert compared.disturbed, compared.text
    assert "missed" in compared.text.lower(), compared.text
    assert "state.json" in compared.text, compared.text


def test_the_exit_of_an_undisturbed_pipeline_goes_on(tmp_path):
    watched = _with_reference(tmp_path)

    compared = ss.exit_comparison(watched)

    assert not compared.disturbed, compared.text


# -- A change the user accepts ------------------------------------------------------------------


def _accepted_hook_change(tmp_path) -> ss.Watched:
    watched = ss.watched_loop(tmp_path)
    report = ss.attempt_disturbing(watched, ss.add_hook("pre-rebase"))
    assert ss.stopped_disturbed(report), report.doc
    ss.accept_reported_change(watched, report)
    return watched


def test_an_accepted_change_stops_the_pipeline_once_not_at_every_check_point(tmp_path):
    watched = _accepted_hook_change(tmp_path)

    verdict = ss.shell_commit(watched)

    assert ss.CAUSE not in verdict.text, verdict.text


def test_an_acceptance_covers_only_the_entries_it_accepted(tmp_path):
    watched = _accepted_hook_change(tmp_path)
    ss.rewrite_hook(ss.SEEDED_HOOK, "#!/bin/sh\nexit 1\n")(watched)

    verdict = ss.shell_commit(watched)

    assert verdict.refused, verdict.text
    assert ss.SEEDED_HOOK in verdict.text, verdict.text
    assert "pre-rebase" not in verdict.text, verdict.text


def test_the_exit_counts_an_accepted_change_as_part_of_the_reference(tmp_path):
    watched = _accepted_hook_change(tmp_path)

    compared = ss.exit_comparison(watched)

    assert not compared.disturbed, compared.text

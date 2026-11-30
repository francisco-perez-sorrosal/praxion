"""The opt-outs are counted, and every Python pocket's default run carries a canary.

The opt-out count check, part of the root pocket's default run over every Python pocket, lists
each opt-out declaration with its protection, its reason and the tests it covers. It fails on a
declaration with no reason or only a placeholder reason, and on more than five declarations,
naming the count as the decision's reversal trigger. Each pocket's canary passes only under the
test environment and fails in a pocket where the environment is absent.
"""

from __future__ import annotations

import pytest

from tests.acceptance.drivers import hermetic_environment as he

REASON = "it proves the uninstaller reaches brew, against a stand-in on its own path"


def test_the_opt_out_check_lists_a_declaration_with_its_protection_reason_and_tests(tmp_path):
    run = he.run_opt_out_count_check(tmp_path, [(he.HOST_TOOL_REFUSAL, REASON)])

    assert run.exit_code == 0, run.output
    assert he.HOST_TOOL_REFUSAL in run.output, run.output
    assert REASON in run.output, run.output


@pytest.mark.parametrize("reason", ["", "TODO", "n/a", "..."])
def test_the_opt_out_check_fails_on_a_missing_or_placeholder_reason(tmp_path, reason):
    run = he.run_opt_out_count_check(tmp_path, [(he.HOST_TOOL_REFUSAL, reason)])

    assert run.exit_code != 0, run.output


def test_the_opt_out_check_fails_past_five_declarations_naming_the_reversal_trigger(tmp_path):
    declarations = [(he.HOST_TOOL_REFUSAL, f"{REASON} (case {n})") for n in range(6)]

    run = he.run_opt_out_count_check(tmp_path, declarations)

    assert run.exit_code != 0, run.output
    assert "6" in run.output, run.output
    assert "revers" in run.output.lower(), run.output


@pytest.mark.parametrize("pocket", he.EVERY_POCKET, ids=lambda p: p.label)
def test_each_pockets_canary_passes_under_the_test_environment(pocket):
    run = he.run_pocket_canary(pocket, environment_present=True)

    assert run.exit_code == 0, run.output


@pytest.mark.parametrize("pocket", he.EVERY_POCKET, ids=lambda p: p.label)
def test_each_pockets_canary_fails_where_the_test_environment_is_absent(pocket):
    run = he.run_pocket_canary(pocket, environment_present=False)

    assert run.exit_code != 0, run.output

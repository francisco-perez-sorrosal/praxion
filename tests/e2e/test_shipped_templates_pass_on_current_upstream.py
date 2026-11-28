"""The files onboarding ships pass every reader at its latest release, and the check bites.

The shipped-template check runs at the root of a scratch copy of this tree, against the live
package registries. On the tree as it stands it passes: every pair the inventory marks run passed,
each tool is named with the exact version it ran, that version is the newest a plain install
resolves today, the canary was rejected, and the copy is left as it was found. With the starter
contract as it stood before its citation moved to `broken_contract_guidance`, or with a
placeholder left unfilled in it, the same check is red and says where; a GitHub workflow
expression (a dollar sign before the two braces) is no placeholder and turns nothing red.
"""

from __future__ import annotations

import re

import pytest

from tests.acceptance.drivers.gate_liveness import make_copy
from tests.acceptance.drivers.shipped_check import (
    full_status,
    managed_projects,
    own_home,
    run_check,
)
from tests.acceptance.drivers.shipped_inventory import inventory_entries, run_pairs
from tests.e2e.drivers.upstream_releases import TOOL_PACKAGES, newest_release

pytestmark = pytest.mark.large

STARTER_CONTRACT = "claude/aac-templates/fitness-import-linter.cfg.tmpl"
RENDERED_CONTRACT = "fitness/import-linter.cfg"
EXACT_VERSION = re.compile(r"^\d+(?:\.\d+)+(?:[.-]?[0-9A-Za-z]+)*$")
LEFTOVER = "{{UNFILLED_STAND_IN_OWNER}}"
WORKFLOW_EXPRESSION = "${{ github.ref }}"


@pytest.fixture(scope="module")
def green(tmp_path_factory):
    """One run on the tree as it stands, with the copy's full status before and after."""
    copy = make_copy(tmp_path_factory.mktemp("green"))
    before = full_status(copy)
    run = run_check(copy)
    return before, run, full_status(copy)


def _pre_fix_contract(text: str) -> str:
    """The starter contract with each citation in an option named description instead."""
    old = re.sub(r"(?m)^broken_contract_guidance(\s*)=", r"description\1=", text)
    assert old != text, f"{STARTER_CONTRACT} carries no broken_contract_guidance option to move"
    return old


# -- Green on the tree as it stands -----------------------------------------------------------


def test_the_check_passes_on_the_tree_as_it_stands(green):
    _, run, _ = green

    failing = [
        (p.file, p.tool, p.outcome, p.message) for p in run.report.pairs if p.outcome != "passed"
    ]

    assert failing == [], f"pairs that did not pass: {failing}\n{run.tail()}"
    assert run.report.canary.outcome == "rejected", run.tail()
    assert run.exit_code == 0, run.tail()


def test_every_pair_the_inventory_marks_run_has_an_outcome_in_the_run(green):
    _, run, _ = green

    reported = {(p.file, p.tool) for p in run.report.pairs}
    expected = run_pairs(inventory_entries())

    assert expected, "the inventory marks no pair run"
    assert expected <= reported, f"pairs skipped without an outcome: {sorted(expected - reported)}"


def test_every_tool_run_is_named_on_a_line_with_its_exact_version(green):
    _, run, _ = green
    tools = run.report.tools

    inexact = {t: v for t, v in tools.items() if not EXACT_VERSION.match(v)}
    unprinted = [
        t
        for t, v in tools.items()
        if not any(t in ln and v in ln for ln in run.output.splitlines())
    ]

    assert tools, f"the run names no tool:\n{run.tail()}"
    assert inexact == {}, f"tools named without an exact version: {inexact}"
    assert unprinted == [], f"tools whose version is not printed beside their name: {unprinted}"


def test_every_tool_runs_at_the_newest_release_a_plain_install_resolves(green):
    _, run, _ = green
    tools = {t: v for t, v in run.report.tools.items() if t in TOOL_PACKAGES}

    stale = {t: (v, newest_release(t)) for t, v in tools.items() if v != newest_release(t)}

    assert {"import-linter", "ruff"} <= set(tools), f"the run names {sorted(run.report.tools)}"
    assert stale == {}, f"tools not at their newest release (ran, newest): {stale}"


def test_the_canary_is_rejected_by_the_import_linter_the_run_used(green):
    _, run, _ = green

    canary = run.report.canary

    assert (canary.outcome, canary.version) == ("rejected", run.report.tools["import-linter"]), (
        run.tail()
    )


def test_the_run_leaves_nothing_in_the_tree_it_checked(green):
    before, run, after = green

    assert after == before, f"the run changed the checkout:\n{after}\n--- run:\n{run.tail(1500)}"


def test_the_run_leaves_nothing_in_the_record_of_the_projects_praxion_manages(tmp_path):
    copy = make_copy(tmp_path / "copy")
    home = own_home(tmp_path / "home")
    before = managed_projects(copy, home)

    run = run_check(copy, extra_env=home)

    after = managed_projects(copy, home)
    assert before.startswith("exit=0"), f"praxion-project list did not run:\n{before}"
    assert after == before, f"the run changed the record:\n{after}\n--- run:\n{run.tail(1500)}"


# -- It bites -----------------------------------------------------------------------------------


def test_the_starter_contract_from_before_the_citation_moved_fails_naming_file_tool_and_version(
    tmp_path,
):
    copy = make_copy(tmp_path)
    copy.write(STARTER_CONTRACT, _pre_fix_contract(copy.read(STARTER_CONTRACT)))
    copy.commit("the starter contract as it stood with its citation in description")

    run = run_check(copy)

    pair = run.pair(RENDERED_CONTRACT, "import-linter")
    assert run.exit_code != 0, run.tail()
    assert (pair.outcome, bool(pair.version)) == ("failed", True), pair
    assert all(word in run.output for word in (RENDERED_CONTRACT, "import-linter", pair.version)), (
        run.tail()
    )


def test_a_placeholder_left_unfilled_in_a_shipped_file_is_red_naming_file_and_placeholder(tmp_path):
    copy = make_copy(tmp_path)
    copy.write(STARTER_CONTRACT, copy.read(STARTER_CONTRACT) + f"# owner: {LEFTOVER}\n")
    copy.commit("a placeholder no instruction fills")

    run = run_check(copy)

    named = [ln for ln in run.output.splitlines() if RENDERED_CONTRACT in ln and LEFTOVER in ln]
    assert run.exit_code != 0, run.tail()
    assert named, f"no line names {RENDERED_CONTRACT} with {LEFTOVER}:\n{run.tail()}"


def test_a_workflow_expression_in_a_shipped_file_is_no_placeholder_and_turns_nothing_red(tmp_path):
    copy = make_copy(tmp_path)
    copy.write(STARTER_CONTRACT, copy.read(STARTER_CONTRACT) + f"# ref: {WORKFLOW_EXPRESSION}\n")
    copy.commit("a GitHub workflow expression, which no one replaces")

    run = run_check(copy)

    flagged = [ln for ln in run.output.splitlines() if WORKFLOW_EXPRESSION in ln]
    assert run.pair(RENDERED_CONTRACT, "import-linter").outcome == "passed", run.tail()
    assert flagged == [], f"the run reports the workflow expression: {flagged}"
    assert run.exit_code == 0, run.tail()

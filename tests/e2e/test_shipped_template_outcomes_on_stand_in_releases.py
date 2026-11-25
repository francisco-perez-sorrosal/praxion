"""Each file-and-reader pair ends passed, failed or not run, and only a full pass with a biting canary is green.

The shipped-template check runs at the root of a scratch copy of this tree, handed a directory of
stand-in releases newer than any upstream one, so the tool it meets behaves in one known way: an
import-linter that passes while warning of a deprecation and records how it was run, a ruff that
passes only when told to fix, a mypy that cannot be installed, an import-linter that accepts even
the canary. The other readers come from the live registries, so these runs need the network.
"""

from __future__ import annotations

import pytest

from tests.acceptance.drivers.gate_liveness import make_copy
from tests.acceptance.drivers.shipped_check import run_check
from tests.e2e.drivers import stand_in_releases as stand_in

pytestmark = pytest.mark.large

RENDERED_CONTRACT = "fitness/import-linter.cfg"
MANIFEST = "pyproject.toml"
# The arguments the shipped architecture workflow's fitness job gives import-linter.
SHIPPED_FITNESS_ARGUMENTS = ["--config", "fitness/import-linter.cfg", "--no-cache"]
NO_LONGER_BITES = ("no longer bites", "stopped biting", "does not bite", "did not bite")


@pytest.fixture(scope="module")
def warning_linter(tmp_path_factory):
    """One run meeting an import-linter that passes the starter contract with a deprecation."""
    workspace = tmp_path_factory.mktemp("warning-linter")
    argv_log = workspace / "import-linter-argv.jsonl"
    stand_in.strict_import_linter(workspace / "packages", argv_log)
    run = run_check(make_copy(workspace), stand_ins=workspace / "packages")
    return run, stand_in.recorded_argvs(argv_log)


# -- Deprecations are news, not failures ------------------------------------------------------


def test_a_tool_that_warns_of_a_deprecation_while_passing_keeps_its_pair_passed(warning_linter):
    run, _ = warning_linter

    pair = run.pair(RENDERED_CONTRACT, "import-linter")

    assert (pair.outcome, pair.version) == ("passed", stand_in.STAND_IN_VERSION), run.tail()


def test_the_deprecation_is_repeated_with_its_file_tool_and_version(warning_linter):
    run, _ = warning_linter

    repeated = [
        d
        for d in run.report.deprecations
        if (d.file, d.tool, d.version)
        == (RENDERED_CONTRACT, "import-linter", stand_in.STAND_IN_VERSION)
        and stand_in.DEPRECATION_WORDS in d.text
    ]

    assert repeated, (
        f"the deprecation is not repeated with its file, tool and version:\n{run.tail()}"
    )
    assert stand_in.DEPRECATION_WORDS in run.output, run.tail()


def test_import_linter_runs_the_way_the_shipped_fitness_job_runs_it(warning_linter):
    run, argvs = warning_linter

    assert SHIPPED_FITNESS_ARGUMENTS in argvs, f"import-linter was run as {argvs}:\n{run.tail()}"


# -- A failure is a failure, whatever the tool can fix ---------------------------------------


def test_a_tool_that_passes_only_when_told_to_fix_fails_with_its_version_and_its_own_message(
    tmp_path,
):
    stand_in.fix_only_ruff(tmp_path / "packages")

    run = run_check(make_copy(tmp_path), stand_ins=tmp_path / "packages")

    pair = run.pair(MANIFEST, "ruff")
    assert (pair.outcome, pair.version) == ("failed", stand_in.STAND_IN_VERSION), run.tail()
    assert stand_in.RUFF_FAULT_WORDS in pair.message, pair
    assert run.exit_code != 0, run.tail()


# -- A tool that could not be installed is never a pass --------------------------------------


def test_a_tool_whose_latest_release_cannot_be_installed_is_not_run_with_a_reason(tmp_path):
    stand_in.uninstallable(tmp_path / "packages", "mypy")

    run = run_check(make_copy(tmp_path), stand_ins=tmp_path / "packages")

    pair = run.pair(MANIFEST, "mypy")
    assert pair.outcome == "not run", pair
    assert pair.message.strip(), f"the pair gives no reason it was not run: {pair}"
    assert run.exit_code != 0, run.tail()


# -- A check that stopped biting is red -------------------------------------------------------


def test_a_run_whose_canary_is_accepted_is_red_saying_the_canary_no_longer_bites(tmp_path):
    stand_in.lenient_import_linter(tmp_path / "packages")

    run = run_check(make_copy(tmp_path), stand_ins=tmp_path / "packages")

    assert run.report.canary.outcome == "accepted", run.tail()
    assert run.exit_code != 0, run.tail()
    assert any(words in run.output.lower() for words in NO_LONGER_BITES), run.tail()

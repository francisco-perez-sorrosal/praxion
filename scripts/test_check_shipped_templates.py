"""Unit tests for `check_shipped_templates.py`: what it prints, how it exits and what it cleans up.

The render and run stages are replaced by fakes that answer with known outcomes, so each test reads
the command's own composition: the report round-trips through the acceptance driver's reader, the
exit code follows the verdict and the scratch directory is gone however the run ended. The real
inventory is loaded, and the real command meets stand-in releases in the end-to-end file.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import _shipped_outcome as out
import _shipped_render as render
import _shipped_run as shell
import check_shipped_templates as check
import pytest

from tests.acceptance.drivers.shipped_check import read_report

CONTRACT = "fitness/import-linter.cfg"
STARTER = "fitness/tests/test_starter.py"
LEFTOVER = render.Leftover(CONTRACT, "{{YOUR_ROOT_PACKAGE}}", "claude/aac-templates/x.tmpl")


BITING = out.Rejected("2.16")


def execution(*pairs: out.Pair, canary: out.CanaryOutcome = BITING) -> shell.Execution:
    return shell.Execution(pairs, (("import-linter", "2.16"), ("ruff", "0.15.1")), canary)


PASSING = execution(
    out.Pair(CONTRACT, "import-linter", out.Passed("2.16", ())),
    out.Pair(STARTER, "ruff", out.Passed("0.15.1", ())),
)


@pytest.fixture
def stages(monkeypatch):
    """Stand-ins for the machine: a recorded scratch directory and a settable run result."""
    seen = {
        "scratch": None,
        "leftovers": (),
        "execution": PASSING,
        "fail_with": None,
        "inherited": None,
    }

    def fake_render(inventory, tree, scratch, env, run):
        seen["scratch"] = scratch.parent
        (scratch.parent / "home" / "left-behind.txt").write_text("x", encoding="utf-8")
        return (render.Rendered("python", scratch / "python", seen["leftovers"]),)

    def fake_execute(inventory, renders, inherited, canary_dir, run):
        seen["inherited"] = dict(inherited)
        if seen["fail_with"]:
            raise seen["fail_with"]
        return seen["execution"]

    monkeypatch.setattr(check.render, "render_stacks", fake_render)
    monkeypatch.setattr(check.shell, "execute", fake_execute)
    monkeypatch.setattr(
        check,
        "_run_process",
        lambda argv, cwd, env, timeout=0: render.CommandResult(0, "v22.4.0\n"),
    )
    return seen


def run_main(capsys, *argv: str) -> tuple[int, str]:
    code = check.main(list(argv))
    return code, capsys.readouterr().out


# -- The report -----------------------------------------------------------------------------------


def test_the_last_line_of_stdout_is_the_one_machine_line(stages, capsys):
    _, printed = run_main(capsys)

    machine = [line for line in printed.splitlines() if line.startswith(check.REPORT_PREFIX)]
    assert len(machine) == 1
    assert printed.splitlines()[-1] == machine[0]


def test_the_report_reads_back_through_the_drivers_reader(stages, capsys):
    stages["execution"] = execution(
        out.Pair(CONTRACT, "import-linter", out.Passed("2.16", ("DeprecationWarning: a",))),
        out.Pair(STARTER, "ruff", out.Failed("0.15.1", "E501 line too long")),
        out.Pair("rustfmt.toml", "rustfmt", out.NotRun("rustup is not installed")),
        canary=out.Accepted("2.16"),
    )

    _, printed = run_main(capsys)
    report = read_report(printed)

    assert [(p.file, p.tool, p.outcome, p.version, p.message) for p in report.pairs] == [
        (CONTRACT, "import-linter", "passed", "2.16", ""),
        (STARTER, "ruff", "failed", "0.15.1", "E501 line too long"),
        ("rustfmt.toml", "rustfmt", "not run", None, "rustup is not installed"),
    ]
    assert [(d.file, d.tool, d.version, d.text) for d in report.deprecations] == [
        (CONTRACT, "import-linter", "2.16", "DeprecationWarning: a")
    ]
    assert (report.canary.outcome, report.canary.version) == ("accepted", "2.16")
    assert report.tools == {"import-linter": "2.16", "ruff": "0.15.1"}


def test_the_human_lines_name_each_pair_and_indent_a_failures_message(stages, capsys):
    stages["execution"] = execution(
        out.Pair(STARTER, "ruff", out.Failed("0.15.1", "first\nsecond")),
        out.Pair("rustfmt.toml", "rustfmt", out.NotRun("rustup is not installed")),
    )

    _, printed = run_main(capsys)

    assert f"failed  {STARTER}  ruff 0.15.1\n    first\n    second\n" in printed
    assert "not run  rustfmt.toml  rustfmt\n    rustup is not installed\n" in printed
    assert "tool import-linter 2.16\n" in printed
    assert "runtime node 22.4.0\n" in printed


def test_a_deprecation_line_carries_its_file_tool_version_and_text(stages, capsys):
    stages["execution"] = execution(
        out.Pair(CONTRACT, "import-linter", out.Passed("2.16", ("DeprecationWarning: a",)))
    )

    _, printed = run_main(capsys)

    assert f"deprecation {CONTRACT} import-linter 2.16 DeprecationWarning: a\n" in printed


def test_a_placeholder_left_unfilled_is_a_line_and_turns_the_run_red(stages, capsys):
    stages["leftovers"] = (LEFTOVER,)

    code, printed = run_main(capsys)

    assert code == check.EXIT_RED
    assert (
        f"leftover placeholder {{{{YOUR_ROOT_PACKAGE}}}} in {CONTRACT} "
        "(from claude/aac-templates/x.tmpl)\n"
    ) in printed
    assert read_report(printed).pairs  # the report still holds the pairs


def test_canary_rejected_prints_the_tool_and_its_version(stages, capsys):
    _, printed = run_main(capsys)

    assert "canary rejected by import-linter 2.16\n" in printed


def test_canary_accepted_prints_that_the_canary_no_longer_bites_and_is_red(stages, capsys):
    stages["execution"] = execution(
        out.Pair(CONTRACT, "import-linter", out.Passed("2.16", ())), canary=out.Accepted("2.16")
    )

    code, printed = run_main(capsys)

    assert "canary accepted by import-linter 2.16: the canary no longer bites\n" in printed
    assert "verdict red: the canary was not rejected\n" in printed
    assert code == check.EXIT_RED


def test_canary_not_run_prints_its_reason_and_is_red(stages, capsys):
    stages["execution"] = execution(
        out.Pair(CONTRACT, "import-linter", out.Passed("2.16", ())),
        canary=out.CanaryNotRun("import-linter could not be installed"),
    )

    code, printed = run_main(capsys)

    assert "canary not run: import-linter could not be installed\n" in printed
    assert code == check.EXIT_RED
    assert read_report(printed).canary.outcome == "not run"


# -- The exit code --------------------------------------------------------------------------------


def test_a_green_run_exits_zero_and_says_so(stages, capsys):
    code, printed = run_main(capsys)

    assert code == check.EXIT_GREEN
    assert "verdict green: all 2 pairs passed and the canary was rejected\n" in printed
    assert printed.splitlines()[-1].count('"verdict": "green"') == 1


@pytest.mark.parametrize(
    ("result", "said"),
    [
        (out.Failed("0.15.1", "boom"), "verdict red: 1 pairs failed\n"),
        (out.NotRun("no installer"), "verdict red: 1 pairs not run\n"),
    ],
)
def test_a_pair_that_did_not_pass_turns_the_run_red(stages, capsys, result, said):
    stages["execution"] = execution(out.Pair(STARTER, "ruff", result))

    code, printed = run_main(capsys)

    assert code == check.EXIT_RED
    assert said in printed


def test_a_run_that_read_no_file_is_red(stages, capsys):
    stages["execution"] = execution()

    code, printed = run_main(capsys)

    assert code == check.EXIT_RED
    assert "no file was read by any tool" in printed


@pytest.mark.parametrize(
    ("contents", "named"),
    [(None, "cannot be read"), ("schema = 1\n[canary]\n", "[canary]")],
)
def test_a_missing_or_broken_inventory_exits_two_naming_the_entry(
    stages, capsys, monkeypatch, tmp_path, contents, named
):
    path = tmp_path / "shipped_inventory.toml"
    if contents is not None:
        path.write_text(contents, encoding="utf-8")
    monkeypatch.setattr(check, "INVENTORY", path)

    code = check.main([])

    assert code == check.EXIT_BROKEN_INVENTORY
    assert named in capsys.readouterr().err
    assert stages["scratch"] is None  # nothing was rendered


# -- The scratch directory ------------------------------------------------------------------------


def test_the_scratch_directory_is_outside_the_checkout_and_removed_after_a_run(stages, capsys):
    run_main(capsys)

    scratch = Path(stages["scratch"])
    assert not scratch.is_relative_to(check.TREE)
    assert not scratch.exists()


def test_the_scratch_directory_is_removed_when_the_run_breaks(stages, capsys):
    stages["fail_with"] = RuntimeError("the machine fell over")

    with pytest.raises(RuntimeError):
        check.main([])

    assert not Path(stages["scratch"]).exists()


def test_keep_leaves_the_scratch_directory_and_prints_its_path_before_the_machine_line(
    stages, capsys
):
    code, printed = run_main(capsys, "--keep")
    scratch = Path(stages["scratch"])

    try:
        assert code == check.EXIT_GREEN
        assert scratch.is_dir()
        assert f"kept the scratch directory: {scratch}" in printed.splitlines()[-2]
    finally:
        check.shutil.rmtree(scratch)


def test_keep_is_the_only_flag(stages):
    with pytest.raises(SystemExit) as refused:
        check.main(["--verbose"])

    assert refused.value.code == 2


# -- What the installers and tools are handed -------------------------------------------------------


@pytest.mark.parametrize("name", ["GIT_DIR", "ANTHROPIC_API_KEY", "CLAUDE_CODE_ENTRYPOINT"])
def test_a_scrubbed_name_in_the_callers_environment_reaches_no_tool(
    stages, capsys, monkeypatch, name
):
    monkeypatch.setenv(name, "not-for-the-tools")

    run_main(capsys)

    assert name not in stages["inherited"], f"{name} reached the install-and-run stage"


def test_the_tools_keep_the_callers_path(stages, capsys, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")

    run_main(capsys)

    assert stages["inherited"]["PATH"] == "/usr/bin:/bin"


# -- Leaving the tree as it was found ---------------------------------------------------------------


def test_every_process_the_command_starts_is_asked_to_write_no_bytecode(tmp_path):
    asked = "import os; print(os.environ['PYTHONDONTWRITEBYTECODE'])"

    done = check._run_process((sys.executable, "-c", asked), tmp_path, {})

    assert (done.returncode, done.output.strip()) == (0, "1")


def test_importing_the_command_writes_no_bytecode_into_the_tree_it_checks():
    asked = "import check_shipped_templates, sys; print(sys.dont_write_bytecode)"

    done = subprocess.run(
        [sys.executable, "-c", asked],
        cwd=check.TREE / "scripts",
        capture_output=True,
        text=True,
        check=True,
    )

    assert done.stdout.strip() == "True"

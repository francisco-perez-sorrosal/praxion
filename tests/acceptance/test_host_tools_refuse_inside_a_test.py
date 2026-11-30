"""Inside a test, the host's package managers and service launcher refuse; an opt-out is visible.

A test, or a child of it, that runs brew, npm, launchctl, pipx or uv's tool subcommand by name
from the search path fails at once with a message naming the tool, saying the test environment
refused it and saying how to opt out, and the host is left unchanged. Every other uv subcommand
runs, and a stand-in the test puts earlier on the search path is used. An opt-out names the one
protection it lifts and a reason, lifts only that protection for the tests it covers, and the
run's summary names every opted-out test that ran with its reason.
"""

from __future__ import annotations

import pytest

from tests.acceptance.drivers import hermetic_environment as he

HOST_CALLS = {
    "brew": ["brew", "--version"],
    "npm": ["npm", "--version"],
    "launchctl": ["launchctl", "version"],
    "pipx": ["pipx", "--version"],
    "uv": ["uv", "tool", "list"],
}

HOST_PROBE = f"""
HOST_CALLS = {HOST_CALLS!r}


def test_records_each_host_tool_called_by_name():
    record("host", {{tool: run_named(argv) for tool, argv in HOST_CALLS.items()}})


def test_records_a_host_tool_called_by_a_child():
    code = "import subprocess, sys; done = subprocess.run(['npm', '--version'], capture_output=True, text=True); print(done.stdout + done.stderr); sys.exit(done.returncode)"
    record("child", run_named([sys.executable, "-c", code]))


def test_records_another_uv_subcommand():
    record("uv-other", run_named(["uv", "--version"]))


def test_records_a_stand_in_the_test_put_first_on_the_search_path(tmp_path, monkeypatch):
    bin_dir = tmp_path / "own-bin"
    bin_dir.mkdir()
    stand_in = bin_dir / "brew"
    stand_in.write_text("#!/bin/sh\\necho own brew stand-in of the test\\n")
    stand_in.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ["PATH"])
    record("own-stand-in", run_named(["brew", "--version"]))
"""


@pytest.mark.parametrize("tool", sorted(HOST_CALLS))
def test_a_host_tool_called_by_name_inside_a_test_is_refused_with_how_to_opt_out(tmp_path, tool):
    shell = he.developer_shell(tmp_path)

    call = he.run_probe(tmp_path, HOST_PROBE, shell).result("host")[tool]

    assert he.refusal_problems(call, tool) == [], call


def test_a_refused_host_tool_leaves_the_host_unchanged(tmp_path):
    shell = he.developer_shell(tmp_path)

    he.run_probe(tmp_path, HOST_PROBE, shell).result("host")

    assert shell.host_calls() == [], "a host tool was reached from inside a test"


def test_a_host_tool_called_by_a_child_of_a_test_is_refused(tmp_path):
    shell = he.developer_shell(tmp_path)

    call = he.run_probe(tmp_path, HOST_PROBE, shell).result("child")

    assert he.refusal_problems(call, "npm") == [], call
    assert not any(line.startswith("npm") for line in shell.host_calls())


def test_every_other_uv_subcommand_runs_inside_a_test(tmp_path):
    shell = he.developer_shell(tmp_path)

    call = he.run_probe(tmp_path, HOST_PROBE, shell).result("uv-other")

    assert call["exit"] == 0, call


def test_a_stand_in_the_test_puts_first_on_the_search_path_is_used(tmp_path):
    shell = he.developer_shell(tmp_path)

    call = he.run_probe(tmp_path, HOST_PROBE, shell).result("own-stand-in")

    assert call["exit"] == 0, call
    assert "own brew stand-in of the test" in call["out"], call


# -- Opt-outs -----------------------------------------------------------------------------------

HOST_REASON = "it proves the uninstaller reaches brew, against a stand-in on its own path"
HOME_REASON = "it reads how the installer resolves a home it did not create"


def _opt_out_probe(protection: str, reason: str) -> str:
    declaration = he.opt_out_declaration(protection, reason)
    return f"""
{declaration}
def test_opted_out(tmp_path):
    record("opted", {{"brew": run_named(["brew", "--version"]), "view": own_view()}})


def test_not_opted_out(tmp_path):
    record("not-opted", {{"brew": run_named(["brew", "--version"]), "view": own_view()}})
"""


def test_an_opt_out_of_the_host_tool_refusal_lifts_only_that_protection(tmp_path):
    shell = he.developer_shell(tmp_path)

    opted = he.run_probe(tmp_path, _opt_out_probe(he.HOST_TOOL_REFUSAL, HOST_REASON), shell).result(
        "opted"
    )

    assert opted["brew"]["exit"] == 0
    assert any(c.startswith("brew") for c in shell.host_calls())
    assert not he.is_inside(opted["view"]["env"]["HOME"], shell.dev_home), opted["view"]["env"][
        "HOME"
    ]


def test_an_opt_out_of_the_home_redirect_lifts_only_that_protection(tmp_path):
    shell = he.developer_shell(tmp_path)

    opted = he.run_probe(tmp_path, _opt_out_probe(he.HOME_REDIRECT, HOME_REASON), shell).result(
        "opted"
    )

    assert he.is_inside(opted["view"]["env"]["HOME"], shell.dev_home), opted["view"]["env"]["HOME"]
    assert he.refusal_problems(opted["brew"], "brew") == [], opted["brew"]


def test_an_opt_out_covers_only_the_tests_it_is_declared_on(tmp_path):
    shell = he.developer_shell(tmp_path)

    run = he.run_probe(tmp_path, _opt_out_probe(he.HOST_TOOL_REFUSAL, HOST_REASON), shell)

    assert he.refusal_problems(run.result("not-opted")["brew"], "brew") == []


@pytest.mark.parametrize(
    ("protection", "reason"),
    [(he.HOST_TOOL_REFUSAL, HOST_REASON), (he.HOME_REDIRECT, HOME_REASON)],
)
def test_the_run_summary_names_each_opted_out_test_with_its_reason(tmp_path, protection, reason):
    shell = he.developer_shell(tmp_path)

    run = he.run_probe(tmp_path, _opt_out_probe(protection, reason), shell)

    assert "test_opted_out" in run.output, run.output[-3000:]
    assert reason in run.output, run.output[-3000:]

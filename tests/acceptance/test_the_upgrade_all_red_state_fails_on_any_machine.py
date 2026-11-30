"""The upgrade-all fixture's red state fails under the suite on any machine; its fixed state passes.

In the red state a scratch project is onboarded with the minimal profile and then committed by a
git process that has the project's hooks active and was given no environment of its own. Under
the suite that commit is refused by the commit gate, which finds no checker and no registered
Praxion plugin, even when the developer's real home has a Praxion plugin registered (as a
developer's laptop does and a fresh CI runner does not). The fixed state, the same commit with the
project's hooks turned off, passes.
"""

from __future__ import annotations

from tests.acceptance.drivers import hermetic_environment as he

UPGRADE_ALL_PROBE = """
def _onboarded(tmp_path):
    project = tmp_path / "dev" / "app"
    project.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    applied = run_named([LIFECYCLE_TOOL, "apply", "--profile", "minimal"], cwd=project,
                        stdin=subprocess.DEVNULL)
    subprocess.run(["git", "add", "-A"], cwd=project, check=True)
    return project, applied


def test_records_the_red_state(tmp_path):
    project, applied = _onboarded(tmp_path)
    commit = run_named(["git", "commit", "-q", "-m", "x"], cwd=project)
    record("red", {"applied": applied, "commit": commit})


def test_records_the_fixed_state(tmp_path):
    project, applied = _onboarded(tmp_path)
    commit = run_named(["git", "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "x"],
                       cwd=project)
    record("fixed", {"applied": applied, "commit": commit})
"""


def test_the_red_state_is_refused_by_the_commit_gate_on_a_machine_with_praxion_registered(tmp_path):
    shell = he.developer_shell(tmp_path)

    red = he.run_probe(tmp_path, UPGRADE_ALL_PROBE, shell).result("red")

    assert red["applied"]["exit"] == 0, red["applied"]
    refusal = red["commit"]["out"].lower()
    assert red["commit"]["exit"] != 0, red["commit"]
    assert "not found" in refusal, red["commit"]["out"]
    assert "plugin" in refusal, red["commit"]["out"]


def test_the_fixed_state_commits_on_a_machine_with_praxion_registered(tmp_path):
    shell = he.developer_shell(tmp_path)

    fixed = he.run_probe(tmp_path, UPGRADE_ALL_PROBE, shell).result("fixed")

    assert fixed["applied"]["exit"] == 0, fixed["applied"]
    assert fixed["commit"]["exit"] == 0, fixed["commit"]

"""`praxion-project upgrade --all`: the upgrade of each registered project the plugin would change,
one after another. The outcomes and their views are values (`_project_list`); the run is driven
in-process over throwaway repositories, each run with a home of its own under `tmp_path`.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest
from _exit_contract import EXIT_ACTIONABLE, EXIT_OK, EXIT_REFUSED
from _project_cli import main
from _project_list import (
    Stopped,
    Upgraded,
    render_upgrades,
    upgrade_all_status,
    upgrades_json,
)
from _project_messages import Problem
from _project_render import ToolInfo

SCRIPTS = Path(__file__).resolve().parent
TOOL = SCRIPTS / "praxion-project"
STAMP = ".ai-state/.praxion-onboard.json"
SEED = ".ai-state/principles.yaml"
EARLIER_CONTRACT = "0.1.0"
CURRENT = "0.70.0"
TOOL_INFO = ToolInfo("0.70.0", CURRENT, str(TOOL), "checkout")
DIRTY = Problem(
    "dirty-files", EXIT_REFUSED, "1 file(s) it would change have uncommitted changes.",
    fixes=("commit or stash them, then: praxion-project -C /dev/app upgrade",),
)  # fmt: skip
ENVIRONMENT = Problem("write-failed", 4, "writing CLAUDE.md failed (disk full).", changes_made=2)


def run(home: Path, *argv: str, cwd: Path | None = None) -> tuple[int, str, str]:
    """`praxion-project` started in `cwd` (default: the home) with `home` as its whole machine."""
    out, err = io.StringIO(), io.StringIO()
    status = main(
        argv, tool_path=TOOL, cwd=cwd or home, environ={"HOME": str(home)}, stdout=out, stderr=err
    )
    return status, out.getvalue(), err.getvalue()


def commit_everything(repo: Path) -> None:
    # The setup installed Praxion's commit gate, which finds the plugin through the machine's
    # registry: on a machine with none (a fresh CI runner) it refuses, as it must. This commit only
    # records the setup, so it runs no hook.
    identity = [
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.com",
        "-c",
        "core.hooksPath=/dev/null",
    ]
    subprocess.run(["git", *identity, "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", *identity, "-C", str(repo), "commit", "-q", "-m", "x"], check=True)


def set_up(home: Path, name: str) -> Path:
    repo = home / "dev" / name
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    run(home, "apply", "--profile", "minimal", cwd=repo)
    return repo


def make_behind(repo: Path) -> None:
    """What an earlier release leaves: an older recorded contract and a surface the plugin adds."""
    stamp = repo / STAMP
    document = json.loads(stamp.read_text())
    document["contract"] = EARLIER_CONTRACT
    stamp.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
    (repo / SEED).unlink()


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def registered(home: Path, name: str, *, behind: bool = True) -> Path:
    """A project set up under `home`, so the registry knows it; behind unless said otherwise."""
    repo = set_up(home, name)
    if behind:
        make_behind(repo)
    return repo


def head_of(repo: Path) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "-q", "HEAD"],
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


# --- The run: each behind project, one after another ---------------------------------------------


def test_each_behind_project_is_upgraded_and_a_current_one_is_left_alone(home):
    old = registered(home, "proj-old")
    current = registered(home, "proj-current", behind=False)
    current_before = (current / STAMP).read_bytes()

    status, out, _ = run(home, "upgrade", "--all")

    assert status == EXIT_OK
    assert (old / SEED).is_file()
    assert (current / STAMP).read_bytes() == current_before
    assert "Upgrading 1 of 2 registered projects" in out
    assert f"{old} " in out
    assert str(current) not in out


def test_a_project_that_refuses_is_named_and_the_run_goes_on_to_the_next_and_exits_refused(home):
    refusing = registered(home, "proj-dirty", behind=False)
    commit_everything(refusing)
    make_behind(refusing)
    upgradable = registered(home, "proj-old")

    status, out, _ = run(home, "upgrade", "--all")

    assert status == EXIT_REFUSED
    assert (upgradable / SEED).is_file()
    assert not (refusing / SEED).exists()
    assert f"{refusing} " in out
    assert "skipped: " in out
    assert "1 upgraded · 1 skipped · nothing was committed or staged." in out


def test_it_stages_and_commits_nothing(home):
    repo = registered(home, "proj-old", behind=False)
    commit_everything(repo)
    make_behind(repo)
    head = head_of(repo)

    run(home, "upgrade", "--all")

    assert head_of(repo) == head
    staged = subprocess.run(
        ["git", "-C", str(repo), "diff", "--cached", "--name-only"], capture_output=True, text=True
    )
    assert staged.stdout == ""


def test_a_dry_run_writes_nothing_and_says_what_would_be_upgraded(home):
    repo = registered(home, "proj-old")

    status, out, _ = run(home, "upgrade", "--all", "--dry-run")

    assert not (repo / SEED).exists()
    assert status == EXIT_OK
    assert "Would upgrade 1 of 1 registered project" in out
    assert "would be upgraded" in out


def test_nothing_behind_says_so_and_exits_ok(home):
    registered(home, "proj-current", behind=False)

    status, out, _ = run(home, "upgrade", "--all")

    assert status == EXIT_OK
    assert out.startswith("No registered project is behind contract")


def test_an_empty_registry_says_how_projects_join_it(home):
    status, out, _ = run(home, "upgrade", "--all")

    assert status == EXIT_OK
    assert "No projects are registered on this machine" in out


def test_an_unreadable_registry_stops_the_run_and_is_kept(home):
    registry = home / ".praxion" / "projects.json"
    registry.parent.mkdir()
    registry.write_text("{ not json")

    status, out, err = run(home, "upgrade", "--all")

    assert (status, out) == (4, "")
    assert "registry-unreadable" in err or "cannot be read" in err
    assert registry.read_text() == "{ not json"


def test_the_json_names_each_project_and_what_became_of_it(home):
    old = registered(home, "proj-old")

    status, out, _ = run(home, "upgrade", "--all", "--json")

    document = json.loads(out)
    assert status == EXIT_OK
    assert (document["verb"], document["scope"], document["registered"]) == ("upgrade", "all", 1)
    assert [(row["root"], row["outcome"]) for row in document["results"]] == [
        (str(old), "upgraded")
    ]
    assert document["results"][0]["from"] == EARLIER_CONTRACT


# --- The outcomes and their views ----------------------------------------------------------------


def upgraded(root: str = "/dev/app", *, pending: bool = False) -> Upgraded:
    return Upgraded(root, "0.66.0", {"add": 2, "update": 3, "keep": 1}, pending)


def stopped(problem: Problem = DIRTY, root: str = "/dev/app") -> Stopped:
    return Stopped(root, "0.62.0", problem)


def test_a_project_that_stopped_outranks_a_decision_left_which_outranks_a_clean_run():
    assert upgrade_all_status([upgraded()]) == EXIT_OK
    assert upgrade_all_status([upgraded(), upgraded(pending=True)]) == EXIT_ACTIONABLE
    assert upgrade_all_status([upgraded(pending=True), stopped()]) == EXIT_REFUSED


def test_a_refusal_reads_skipped_and_any_other_stop_reads_failed():
    assert stopped(DIRTY).word == "skipped"
    assert stopped(ENVIRONMENT).word == "failed"


def test_a_line_says_what_each_project_went_through_and_names_the_fix_of_one_that_stopped():
    results = [upgraded("/dev/app", pending=True), stopped(root="/dev/old")]

    text = render_upgrades(results, registered=3, current=CURRENT, dry_run=False)

    assert "Upgrading 2 of 3 registered projects to contract 0.70.0" in text
    assert (
        "0.66.0 → 0.70.0   upgraded: 2 added · 3 updated · 1 kept · a decision is pending" in text
    )
    assert "0.62.0 → 0.70.0   skipped: 1 file(s) it would change have uncommitted changes." in text
    assert "Fix: commit or stash them, then: praxion-project -C /dev/app upgrade" in text
    assert "1 upgraded · 1 skipped · nothing was committed or staged." in text


def test_the_json_gives_a_stopped_project_its_reason_and_an_upgraded_one_its_counts():
    results = [upgraded("/dev/app"), stopped(root="/dev/old")]

    document = upgrades_json(
        results, TOOL_INFO, registered=2, dry_run=False, status=upgrade_all_status(results)
    )

    assert document["outcome"] == "refused"
    assert document["results"][0]["counts"] == {"add": 2, "update": 3, "keep": 1}
    assert document["results"][1]["reason"] == {
        "code": "dirty-files",
        "message": DIRTY.cause,
        "fix": list(DIRTY.fixes),
    }

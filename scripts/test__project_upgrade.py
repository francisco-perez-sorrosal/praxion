"""`praxion-project upgrade`: apply for a project already set up, under the answers it recorded.
Run in-process over throwaway repositories built under `tmp_path`.
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest
from _project_cli import main

SCRIPTS = Path(__file__).resolve().parent
TOOL = SCRIPTS / "praxion-project"
STAMP = ".ai-state/.praxion-onboard.json"
PROCESS_SURFACE = "claude-md-praxion-process"
PROCESS_HEADING = "## Praxion Process\n"
OUR_RULE = "Our own rule, written after Praxion's.\n"
FAR_FUTURE = "999.0.0"
A_BASELINE_PRAXION_NEVER_WROTE = "0" * 64


def run(cwd: Path, *argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(argv, tool_path=TOOL, cwd=cwd, environ={"HOME": str(cwd)}, stdout=out, stderr=err)
    return status, out.getvalue(), err.getvalue()


def tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".git/objects" not in path.as_posix()
    }


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "my-app"
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


@pytest.fixture
def set_up(repo: Path) -> Path:
    run(repo, "apply", "--profile", "minimal")
    return repo


def edit_stamp(repo: Path, change) -> None:
    stamp = repo / STAMP
    document = json.loads(stamp.read_text())
    change(document)
    stamp.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")


def baseline_of(repo: Path, surface_id: str) -> str:
    return json.loads((repo / STAMP).read_text())["surfaces"][surface_id]["baseline"]


@pytest.fixture
def with_a_pending_decision(set_up: Path) -> Path:
    """The user rewrote Praxion's process block, and Praxion's text has moved on since."""
    claude_md = set_up / "CLAUDE.md"
    claude_md.write_text(claude_md.read_text().replace(PROCESS_HEADING, PROCESS_HEADING + OUR_RULE))
    edit_stamp(
        set_up,
        lambda document: document["surfaces"][PROCESS_SURFACE].update(
            baseline=A_BASELINE_PRAXION_NEVER_WROTE
        ),
    )
    return set_up


# --- A project that was never set up ---------------------------------------------------------


def test_an_upgrade_of_a_repository_never_set_up_is_refused_naming_both_ways_to_set_it_up(repo):
    before = tree(repo)

    status, out, err = run(repo, "upgrade")

    assert (status, out) == (3, "")
    assert "Refusing to upgrade: Praxion is not set up in" in err
    assert "praxion-project apply   (in a session: /praxion:onboard-project)" in err
    assert tree(repo) == before


def test_an_upgrade_dry_run_of_a_repository_never_set_up_is_refused_too(repo):
    status, _, err = run(repo, "upgrade", "--dry-run")

    assert status == 3
    assert "Praxion is not set up in" in err


def test_upgrade_all_is_said_to_be_unavailable_rather_than_ignored(set_up):
    status, out, err = run(set_up, "upgrade", "--all")

    assert (status, out) == (4, "")
    assert "--all of praxion-project upgrade is not available in this build yet." in err


# --- A project set up by a newer Praxion ---------------------------------------------------------


@pytest.fixture
def ahead(set_up: Path) -> Path:
    edit_stamp(set_up, lambda document: document.update(contract=FAR_FUTURE))
    return set_up


@pytest.mark.parametrize("verb", ["apply", "upgrade"])
def test_a_project_newer_than_the_plugin_is_refused_with_the_plugin_update_as_the_fix(ahead, verb):
    before = tree(ahead)

    status, out, err = run(ahead, verb)

    assert (status, out) == (3, "")
    assert f"Refusing to {verb}: the installed plugin is older than this project's setup" in err
    assert f"claude plugin update praxion@bit-agora, then re-run: praxion-project {verb}" in err
    assert tree(ahead) == before


def test_status_of_a_project_newer_than_the_plugin_says_the_plugin_is_older(ahead):
    status, out, _ = run(ahead, "status")

    assert status == 1
    assert f"Ahead: this project's setup is contract {FAR_FUTURE}" in out


# --- What an upgrade leaves, and what it asks ----------------------------------------------------


def test_an_upgrade_of_a_current_project_changes_nothing_and_says_so(set_up):
    before = tree(set_up)

    status, out, _ = run(set_up, "upgrade")

    assert status == 0
    assert "\nUp to date: nothing to change (contract " in out
    assert tree(set_up) == before


def test_an_upgrade_preview_names_upgrade_as_the_command_that_carries_it_out(set_up):
    (set_up / ".ai-state" / "principles.yaml").unlink()

    _, upgraded, _ = run(set_up, "upgrade", "--dry-run")
    _, planned, _ = run(set_up, "plan")

    assert upgraded.endswith("Run: praxion-project upgrade\n")
    assert planned.endswith("Run: praxion-project apply\n")
    assert upgraded.replace("upgrade", "apply") == planned


def test_an_upgrade_adds_what_is_missing_and_lists_it_beside_what_it_found_current(set_up):
    (set_up / ".ai-state" / "principles.yaml").unlink()

    status, out, _ = run(set_up, "upgrade")

    assert status == 0
    assert (set_up / ".ai-state" / "principles.yaml").is_file()
    assert "Add (1)\n  .ai-state/principles.yaml" in out
    assert out.endswith("Done: 1 added. Nothing was committed or staged. Review: git status\n")


def test_an_upgrade_leaves_a_changed_block_alone_and_asks_for_the_choice_afterwards(
    with_a_pending_decision,
):
    repo = with_a_pending_decision
    before = tree(repo)

    status, out, _ = run(repo, "upgrade")

    assert status == 1
    assert tree(repo) == before
    assert "You changed it — kept (1)" in out
    assert "1 decision pending: praxion-project plan --diff CLAUDE.md, then --take or --keep" in out


def test_keep_makes_the_changed_block_settled_and_leaves_its_bytes_alone(with_a_pending_decision):
    repo = with_a_pending_decision
    claude_md = (repo / "CLAUDE.md").read_bytes()

    status, _, _ = run(repo, "upgrade", "--keep", PROCESS_SURFACE)

    assert status == 0
    assert (repo / "CLAUDE.md").read_bytes() == claude_md
    assert baseline_of(repo, PROCESS_SURFACE) != A_BASELINE_PRAXION_NEVER_WROTE
    again_status, again, _ = run(repo, "upgrade")
    assert again_status == 0
    assert "yours; Praxion's text has not changed since" in again
    assert "decision" not in again


def test_take_replaces_the_changed_block_with_praxions_text(with_a_pending_decision):
    repo = with_a_pending_decision

    status, out, _ = run(repo, "upgrade", "--take", PROCESS_SURFACE)

    assert status == 0
    assert OUR_RULE not in (repo / "CLAUDE.md").read_text()
    assert "Replace yours (--take) (1)" in out
    assert "1 replaced." in out


def test_a_real_upgrade_prints_the_listing_a_preview_of_it_prints(with_a_pending_decision):
    repo = with_a_pending_decision
    _, previewed, _ = run(repo, "upgrade", "--dry-run")

    _, performed, _ = run(repo, "upgrade")

    listing = previewed.split("\n\nNothing to change")[0]
    assert performed.startswith(listing)


def test_an_upgrade_json_describes_the_action_it_performed_under_its_own_verb(set_up):
    (set_up / ".ai-state" / "principles.yaml").unlink()

    status, out, _ = run(set_up, "upgrade", "--json")
    document = json.loads(out)

    assert (status, document["verb"], document["dry_run"], document["outcome"]) == (
        0,
        "upgrade",
        False,
        "ok",
    )
    assert [action["surface"] for action in document["actions"]] == ["principles"]


def test_with_names_a_capability_to_add_and_the_upgrade_records_it(set_up):
    status, out, _ = run(set_up, "upgrade", "--with", "arch")
    stamp = json.loads((set_up / STAMP).read_text())

    assert status == 0
    assert "capabilities +arch" in out
    assert "arch" in stamp["answers"]["capabilities"]


def test_new_capabilities_are_those_the_contract_added_after_the_project_was_set_up(set_up):
    edit_stamp(set_up, lambda document: document.update(contract="0.0.1"))

    _, out, _ = run(set_up, "plan", "--json")
    offered = json.loads(out)["new_capabilities"]

    assert offered, "a project older than every capability is offered each one it did not select"
    assert not {entry["id"] for entry in offered} & {"core", "observability"}
    assert all(entry["since"] and entry["summary"] for entry in offered)

"""Unit tests for `_project_sidecar.py`: the contract as a sidecar project sees it, what a plan
calls for, and `praxion-sidecar` as a subprocess.

The view is built from this checkout's own contract. The subprocess is a stand-in executable that
records how it was called, so the exit-status mapping is judged without a sidecar repository; one
command-line test runs the real tool over a scratch repository and a scratch home.
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
from pathlib import Path

import _project_sidecar as sidecar
import pytest
from _exit_contract import EnvironmentProblem, Refused, UsageError
from _project_answers import Answers
from _project_cli import main
from _project_contract import Contract, load_contract
from _project_plan import Action, ActionVerb, Plan
from _project_stamp import Profile
from _project_surface import (
    Capability,
    EnsureLines,
    JsonEntries,
    JsonSetting,
    ManagedBlock,
    Mode,
    Placement,
    Scope,
)

SCRIPTS = Path(__file__).resolve().parent
PLUGIN_ROOT = SCRIPTS.parent
TOOL = SCRIPTS / "praxion-project"
SIDECAR_ANSWERS = Answers(Mode.FULL, Placement.SIDECAR, frozenset({Capability.CORE}))
TEAM_INSTRUCTIONS = b"# The team's own notes\n"


@pytest.fixture(scope="module")
def contract() -> Contract:
    return load_contract(PLUGIN_ROOT)


def blocks_of(view: Contract) -> list[ManagedBlock]:
    return [spec.policy for spec in view.surfaces if isinstance(spec.policy, ManagedBlock)]


# --- the contract as a sidecar project sees it -----------------------------------------------


def test_a_sidecar_view_has_no_attributes_row_and_one_exclude_row_for_the_mount_and_the_links(
    contract,
):
    view = sidecar.sidecar_view(contract, team_instructions=False)

    rows = {spec.id: spec for spec in view.surfaces}
    assert sidecar.ATTRIBUTES_ROW_ID not in rows
    exclude = rows[sidecar.EXCLUDE_ROW_ID]
    assert (exclude.scope, exclude.placements) == (Scope.LOCAL, frozenset({Placement.SIDECAR}))
    assert exclude.policy == EnsureLines(
        ".git/info/exclude",
        "praxion:sidecar",
        ("/.praxion-state/", "/.ai-state", "/CLAUDE.local.md", "/.claude/settings.local.json"),
        (),
    )


def test_a_sidecar_view_puts_every_settings_row_in_the_local_settings_file(contract):
    view = sidecar.sidecar_view(contract, team_instructions=False)

    settings = [
        spec.policy.path
        for spec in view.surfaces
        if isinstance(spec.policy, (JsonEntries, JsonSetting))
        and spec.policy.path.startswith(".claude/settings")
    ]
    assert settings
    assert set(settings) == {sidecar.LOCAL_SETTINGS_PATH}


@pytest.mark.parametrize(
    ("team_instructions", "path"),
    [(False, "CLAUDE.md"), (True, "CLAUDE.local.md")],
    ids=["the sidecar shadows CLAUDE.md", "the team's CLAUDE.md is left alone"],
)
def test_the_blocks_land_in_the_file_the_sidecar_leaves_for_them(contract, team_instructions, path):
    view = sidecar.sidecar_view(contract, team_instructions=team_instructions)

    assert {block.path for block in blocks_of(view)} == {path}


def test_the_view_leaves_the_contract_it_was_made_from_as_it_was(contract):
    before = tuple(contract.surfaces)

    sidecar.sidecar_view(contract, team_instructions=True)

    assert contract.surfaces == before


def test_a_project_is_seen_as_a_sidecar_one_only_when_it_is_or_is_asked_to_be(tmp_path, contract):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)

    in_repo = sidecar.placed_contract(contract, tmp_path, asked=None)
    asked = sidecar.placed_contract(contract, tmp_path, asked="sidecar")

    assert in_repo is contract
    assert sidecar.EXCLUDE_ROW_ID in {spec.id for spec in asked.surfaces}


# --- what a plan calls for -------------------------------------------------------------------


def plan_of(contract: Contract, *surface_ids: str, verb: ActionVerb = ActionVerb.ADD) -> Plan:
    scopes = {spec.id: spec.scope for spec in contract.surfaces}
    actions = tuple(
        Action(order, surface_id, verb, "path", None, None, scopes[surface_id])
        for order, surface_id in enumerate(surface_ids)
    )
    return Plan(actions, None, "0.70.0", "digest")


@pytest.fixture(scope="module")
def sidecar_rows(contract):
    view = sidecar.sidecar_view(contract, team_instructions=False)
    return view, view.select(SIDECAR_ANSWERS, Profile.MANAGED)


@pytest.mark.parametrize(
    "surface_id", ["sidecar-link-ai-state", sidecar.EXCLUDE_ROW_ID], ids=["a link", "an exclude"]
)
def test_a_plan_that_writes_a_link_or_an_ignore_entry_calls_for_the_sidecar(
    sidecar_rows, surface_id
):
    view, rows = sidecar_rows

    assert sidecar.calls_for_sidecar(plan_of(view, surface_id), rows)


def test_a_plan_of_hooks_and_files_calls_for_no_sidecar(sidecar_rows):
    view, rows = sidecar_rows

    assert not sidecar.calls_for_sidecar(plan_of(view, "hook-pre-commit", "principles"), rows)


def test_a_link_the_plan_only_keeps_calls_for_no_sidecar(sidecar_rows):
    view, rows = sidecar_rows

    kept = plan_of(view, "sidecar-link-ai-state", verb=ActionVerb.KEEP)

    assert not sidecar.calls_for_sidecar(kept, rows)


def test_the_sidecars_name_is_asked_of_a_sidecar_project_only(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "remote", "add", "origin", "git@github.com:acme/billing.git"],
        check=True,
    )

    assert sidecar.sidecar_id_for(tmp_path, Placement.IN_REPO) is None
    assert sidecar.sidecar_id_for(tmp_path, Placement.SIDECAR) == "github.com--acme--billing"


# --- `praxion-sidecar`, as a subprocess ------------------------------------------------------


def stand_in(plugin_root: Path, *, status: int, said: str = "") -> Path:
    """A `praxion-sidecar` that writes its arguments and directory to `called` and exits."""
    tool = plugin_root / "scripts" / sidecar.SIDECAR_TOOL
    tool.parent.mkdir(parents=True)
    called = plugin_root / "called"
    tool.write_text(
        f'#!/bin/sh\necho "$PWD $*" > "{called}"\ncat <<\'SAID\' >&2\n{said}\nSAID\nexit {status}\n'
    )
    tool.chmod(0o755)
    return called


@pytest.mark.parametrize(
    ("first_setup", "verb"),
    [(True, "init"), (False, "link")],
    ids=["a first setup creates the sidecar", "a set-up project is linked again"],
)
def test_the_sidecar_is_started_in_the_project_with_the_verb_the_setup_needs(
    tmp_path, first_setup, verb
):
    project = tmp_path / "project"
    project.mkdir()
    called = stand_in(tmp_path / "plugin", status=0)

    sidecar.set_up_sidecar(project, tmp_path / "plugin", first_setup=first_setup)

    assert called.read_text().split() == [str(project.resolve()), verb, "--quiet"]


@pytest.mark.parametrize(
    ("status", "error"),
    [(2, UsageError), (3, Refused), (4, EnvironmentProblem), (1, EnvironmentProblem)],
)
def test_each_status_of_the_sidecar_stops_the_run_with_the_same_status(tmp_path, status, error):
    stand_in(tmp_path / "plugin", status=status, said="It stopped.")

    with pytest.raises(error) as stopped:
        sidecar.set_up_sidecar(tmp_path, tmp_path / "plugin", first_setup=True)

    assert stopped.value.status in (2, 3, 4)
    assert stopped.value.cause == "It stopped."


def test_a_refusal_of_the_sidecar_keeps_its_cause_its_reason_and_its_commands_apart(tmp_path):
    said = (
        "Refusing to init: the sidecar already belongs to acme.\n"
        "init creates a sidecar.\n"
        "Pick an explicit id:  praxion-sidecar init --id x\n"
        "Or link it:  praxion-sidecar link"
    )
    stand_in(tmp_path / "plugin", status=3, said=said)

    with pytest.raises(sidecar.SidecarRefused) as stopped:
        sidecar.set_up_sidecar(tmp_path, tmp_path / "plugin", first_setup=True)

    assert stopped.value.cause == "the sidecar already belongs to acme."
    assert stopped.value.why == "init creates a sidecar."
    assert stopped.value.fixes == (
        "Pick an explicit id:  praxion-sidecar init --id x",
        "Or link it:  praxion-sidecar link",
    )


def test_a_sidecar_that_cannot_be_started_is_an_environment_problem(tmp_path):
    with pytest.raises(sidecar.SidecarUnavailable, match="cannot be run"):
        sidecar.set_up_sidecar(tmp_path, tmp_path / "no-plugin", first_setup=True)


# --- through the command line, with the real `praxion-sidecar` -------------------------------


@pytest.fixture
def scratch_home(tmp_path, monkeypatch) -> Path:
    """A home of its own, and a git identity: the sidecar the command starts reads both from the
    process's environment, not from the `environ` the command line is handed."""
    home = tmp_path / "home"
    home.mkdir()
    for name, value in {
        "HOME": str(home),
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }.items():
        monkeypatch.setenv(name, value)
    return home


def team_repository(root: Path, files: dict[str, bytes]) -> Path:
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    for name, content in files.items():
        (root / name).write_bytes(content)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(root), "commit", "-q", "--no-verify", "-m", "start"], check=True
    )
    return root


def run(root: Path, home: Path, *words: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    environ = {"HOME": str(home)}
    status = main(list(words), tool_path=TOOL, cwd=root, environ=environ, stdout=out, stderr=err)
    return status, out.getvalue() + err.getvalue()


def porcelain(root: Path) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def digest_of_tree(directory: Path) -> str:
    """The files under `directory`, git's own bookkeeping aside, as one digest."""
    files = sorted(p for p in directory.rglob("*") if p.is_file() and ".git" not in p.parts)
    each = {
        str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files
    }
    return json.dumps(each, sort_keys=True)


def test_a_teams_own_instruction_file_stays_byte_identical_and_its_blocks_go_to_the_local_one(
    tmp_path, scratch_home
):
    root = team_repository(tmp_path / "team", {"CLAUDE.md": TEAM_INSTRUCTIONS})

    status, said = run(root, scratch_home, "apply", "--placement", "sidecar")

    assert status == 0, said
    assert (root / "CLAUDE.md").read_bytes() == TEAM_INSTRUCTIONS
    assert "## Praxion Sidecar Placement" in (root / "CLAUDE.local.md").read_text()
    assert porcelain(root) == ""


def test_the_sidecar_block_names_the_sidecar_the_project_has(tmp_path, scratch_home):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})

    status, said = run(root, scratch_home, "apply", "--placement", "sidecar")

    assert status == 0, said
    (named,) = (scratch_home / ".praxion" / "sidecars").iterdir()
    assert f"~/.praxion/sidecars/{named.name}" in (root / "CLAUDE.md").read_text()
    assert "<sidecar-id>" not in (root / "CLAUDE.md").read_text()


def test_running_apply_and_upgrade_again_leaves_the_sidecar_as_it_was(tmp_path, scratch_home):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})
    run(root, scratch_home, "apply", "--placement", "sidecar")
    (sidecar_repository,) = (scratch_home / ".praxion" / "sidecars").iterdir()
    before = digest_of_tree(sidecar_repository)

    applied, _ = run(root, scratch_home, "apply")
    upgraded, said = run(root, scratch_home, "upgrade")

    assert (applied, upgraded) == (0, 0), said
    assert digest_of_tree(sidecar_repository) == before
    assert porcelain(root) == ""


def test_a_plan_that_is_not_the_approved_one_creates_no_sidecar(tmp_path, scratch_home):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})
    not_the_plans_digest = f"sha256:{'0' * 64}"

    status, said = run(
        root, scratch_home, "apply", "--placement", "sidecar", "--expect", not_the_plans_digest
    )

    assert status == 3, said
    assert not (scratch_home / ".praxion").exists()
    assert not (root / ".praxion-state").exists()

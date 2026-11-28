"""A hook slot that holds someone else's hook is work for `apply`, and until `apply` has chained it
the project is never reported current.

Each test sets a scratch repository up under `tmp_path` (its home and git configuration sandboxed
by the acceptance driver), puts the person's own hook in a slot, and runs the real `praxion-project`
against it: the real snapshot, the real classification and the real hook writer. Nothing outside
`tmp_path` is read or written.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc

PERSONS_HOOK = '#!/bin/sh\ntouch "$PWD/persons-hook-ran"\n'
RAN = "persons-hook-ran"
# `minimal` selects core alone, so the commit gate has no capability block to be missing as well.
MINIMAL = ("--profile", "minimal")


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


@pytest.fixture
def project(sb: lc.Sandbox, tmp_path: Path) -> Path:
    repo = lc.new_repository(sb, tmp_path / "proj")
    lc.apply(sb, repo, *MINIMAL)
    lc.commit_all(sb, repo, "chore: set up Praxion")
    return repo


def hook_slot(project: Path, name: str) -> Path:
    return project / ".git" / "hooks" / name


def put_persons_hook(project: Path, name: str) -> None:
    slot = hook_slot(project, name)
    slot.unlink()
    slot.write_text(PERSONS_HOOK)
    slot.chmod(0o755)


def put_directory(project: Path, name: str) -> None:
    slot = hook_slot(project, name)
    slot.unlink()
    slot.mkdir()


def verdict_of(sb: lc.Sandbox, project: Path) -> tuple[int, str]:
    result = lc.status(sb, project)
    return result.exit_code, json.loads(result.stdout)["verdict"]


def planned_verbs(sb: lc.Sandbox, project: Path) -> dict[str, str]:
    plan = json.loads(lc.praxion_project(sb, project, "plan", "--json").stdout)
    return {action["surface"]: action["action"] for action in plan["actions"]}


def test_a_setup_that_is_untouched_reads_current(sb, project):
    assert verdict_of(sb, project) == (lc.EXIT_OK, "current")


@pytest.mark.parametrize("slot", ["pre-commit", "post-merge"])
def test_a_slot_holding_the_persons_own_hook_reads_as_this_clone_missing_machinery(
    sb, project, slot
):
    put_persons_hook(project, slot)

    assert verdict_of(sb, project) == (lc.EXIT_ACTIONABLE, "local-missing")


def test_the_status_line_for_the_persons_hook_says_apply_chains_it(sb, project):
    put_persons_hook(project, "pre-commit")

    result = lc.praxion_project(sb, project, "status")

    assert result.exit_code == lc.EXIT_ACTIONABLE, str(result)
    assert "apply chains it behind Praxion's" in result.stdout, str(result)
    assert "praxion-project apply --local-only" in result.stdout, str(result)


def test_applying_chains_the_persons_hook_and_the_project_reads_current(sb, project):
    put_persons_hook(project, "pre-commit")

    lc.apply(sb, project, "--local-only")

    assert verdict_of(sb, project) == (lc.EXIT_OK, "current")
    assert hook_slot(project, "pre-commit.pre-praxion").read_text() == PERSONS_HOOK


def test_the_persons_hook_still_runs_once_it_is_chained(sb, project):
    put_persons_hook(project, "pre-commit")
    lc.apply(sb, project, "--local-only")

    # Praxion's own gate runs after the person's hook; only the person's hook is looked for.
    subprocess.run([str(hook_slot(project, "pre-commit"))], cwd=project, env=sb.env, check=False)

    assert (project / RAN).exists()


@pytest.mark.parametrize("slot", ["post-merge", "pre-commit"])
def test_a_directory_in_a_hook_slot_is_planned_as_chained(sb, project, slot):
    put_directory(project, slot)

    assert planned_verbs(sb, project)[f"hook-{slot}"] == "chain"


def test_a_directory_in_a_hook_slot_reads_not_current_until_apply_moves_it_aside(sb, project):
    put_directory(project, "post-merge")
    assert verdict_of(sb, project) == (lc.EXIT_ACTIONABLE, "local-missing")

    lc.apply(sb, project, "--local-only")

    assert hook_slot(project, "post-merge.pre-praxion").is_dir()
    assert verdict_of(sb, project) == (lc.EXIT_OK, "current")

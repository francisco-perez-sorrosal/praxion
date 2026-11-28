"""Hackathon mode survives apply and upgrade and promotes to the full contract's end state;
sidecar placement commits nothing to the project repository and its removal leaves the sidecar."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


@pytest.fixture
def hackathon(sb, tmp_path) -> Path:
    repo = lc.new_repository(sb, tmp_path / "proj-hack")
    lc.apply(sb, repo, "--mode", "hackathon")
    lc.commit_all(sb, repo, "chore: hackathon setup")
    return repo


@pytest.mark.parametrize("verb", ["apply", "upgrade"])
def test_hackathon_mode_survives_a_later_run(sb, hackathon, verb):
    lc.praxion_project(sb, hackathon, verb)

    result = lc.status(sb, hackathon)

    assert result.report["answers"]["mode"] == "hackathon", str(result)
    assert result.exit_code == lc.EXIT_OK, str(result)


def test_a_promoted_hackathon_project_equals_a_fresh_full_setup(sb, hackathon, tmp_path):
    full = lc.new_repository(sb, tmp_path / "proj-full")
    lc.apply(sb, full)

    lc.apply(sb, hackathon, "--mode", "full")

    skip = (lc.STAMP,)
    promoted = lc.normalized(lc.repo_state(sb, hackathon, skip=skip), hackathon, sb)
    expected = lc.normalized(lc.repo_state(sb, full, skip=skip), full, sb)
    assert lc.differences(expected, promoted) == {}
    assert lc.status(sb, hackathon).exit_code == lc.EXIT_OK


@pytest.fixture
def sidecar_project(sb, tmp_path) -> Path:
    repo = lc.new_repository(sb, tmp_path / "proj-side")
    lc.apply(sb, repo, "--placement", "sidecar")
    return repo


def test_a_sidecar_setup_leaves_nothing_to_commit_in_the_project_repository(sb, sidecar_project):
    assert lc.porcelain(sb, sidecar_project) == ""


def test_a_sidecar_project_upgrades_in_place_and_reports_every_surface_current(sb, sidecar_project):
    lc.praxion_project(sb, sidecar_project, "upgrade")

    result = lc.status(sb, sidecar_project)

    assert result.report["answers"]["placement"] == "sidecar", str(result)
    assert result.exit_code == lc.EXIT_OK, str(result)
    assert lc.porcelain(sb, sidecar_project) == ""


def test_removing_a_sidecar_project_leaves_the_sidecar_and_says_where_it_is(sb, sidecar_project):
    sidecars = _outside_the_repository(sb)
    assert sidecars, "the sidecar setup created no sidecar repository under the home directory"

    result = lc.remove(sb, sidecar_project)

    assert result.exit_code == lc.EXIT_OK, str(result)
    assert _outside_the_repository(sb) == sidecars
    assert result.says("sidecar"), str(result)


def test_removing_a_sidecar_project_takes_away_its_links_and_ignore_entries(sb, tmp_path):
    repo = lc.new_repository(sb, tmp_path / "proj-side")
    before = lc.repo_state(sb, repo)
    exclude_before = (repo / ".git" / "info" / "exclude").read_bytes()
    lc.apply(sb, repo, "--placement", "sidecar")

    lc.remove(sb, repo)

    assert lc.differences(before, lc.repo_state(sb, repo)) == {}
    assert (repo / ".git" / "info" / "exclude").read_bytes() == exclude_before


def _outside_the_repository(sb: lc.Sandbox) -> dict[str, str]:
    """Every file Praxion keeps under the sandbox's ~/.praxion, the registry aside."""
    root = sb.home / ".praxion"
    if not root.is_dir():
        return {}
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.name != "projects.json"
    }

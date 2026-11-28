"""A place held by the person's own file, a file Praxion did not write at a path a surface goes,
is never counted current until a keep is recorded for it: status names it and is not up to date.

A first setup by `praxion-project apply` keeps the file and records that keep, so the adopted
repository ends current. `praxion-project upgrade` leaves a held place untouched, unrecorded and
reported. `--keep <surface>` records the keep; `--take <surface>` writes Praxion's file instead.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc

OWN_TEXT = "# Our team's own settings, not Praxion's\nroot = true\n"
EARLIER_CONTRACT = "version-only stamp"
# A capability that writes a whole committed file, so the person's own file can hold its place.
CAPABILITY = "quality"


@dataclass(frozen=True)
class HeldPlace:
    repo: Path
    place: str  # repository-relative path of the person's own file
    praxions_text: bytes  # what Praxion writes there when nothing holds the place

    @property
    def file(self) -> Path:
        return self.repo / self.place


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


@pytest.fixture
def held_since_an_earlier_contract(sb, tmp_path) -> HeldPlace:
    """A project an earlier release set up, holding its own file where the capability it is
    upgraded with puts a file."""
    probe = lc.past_release_project(sb, EARLIER_CONTRACT, tmp_path / "proj-probe").root
    lc.praxion_project(sb, probe, "upgrade", "--with", CAPABILITY)
    place, praxions_text = _the_capabilitys_file(sb, probe)
    repo = lc.past_release_project(sb, EARLIER_CONTRACT, tmp_path / "proj-held").root
    lc.write(repo, place, OWN_TEXT)
    lc.commit_all(sb, repo, "chore: our own file")
    return HeldPlace(repo, place, praxions_text)


@pytest.fixture
def upgraded(sb, held_since_an_earlier_contract) -> tuple[HeldPlace, lc.Result]:
    held = held_since_an_earlier_contract
    result = lc.praxion_project(sb, held.repo, "upgrade", "--with", CAPABILITY)
    lc.commit_all(sb, held.repo, "chore: upgrade Praxion")
    return held, result


def test_a_held_place_with_no_recorded_keep_is_named_and_never_reported_current(sb, upgraded):
    held, _ = upgraded

    text = lc.praxion_project(sb, held.repo, "status")
    report = lc.status(sb, held.repo).report

    assert text.exit_code == lc.EXIT_ACTIONABLE, str(text)
    assert report.get("verdict") != "current", str(text)
    assert held.place in text.stdout, f"status does not name {held.place}:\n{text}"
    assert _states_at(report, held) == ["foreign"], f"{held.place}: {_rows_at(report, held)}"


def test_an_upgrade_leaves_a_held_place_byte_identical_and_reports_it(upgraded):
    held, result = upgraded

    assert held.file.read_text() == OWN_TEXT
    assert held.place in result.stdout + result.stderr, (
        f"upgrade never names {held.place}:\n{result}"
    )


def test_adopting_a_repository_that_holds_a_place_keeps_its_file_and_ends_current(sb, tmp_path):
    probe = lc.new_repository(sb, tmp_path / "proj-probe")
    lc.apply(sb, probe, "--with", CAPABILITY)
    place, _ = _the_capabilitys_file(sb, probe)
    repo = lc.new_repository(sb, tmp_path / "proj-adopted", {place: OWN_TEXT})

    lc.apply(sb, repo, "--with", CAPABILITY)
    lc.commit_all(sb, repo, "chore: adopt Praxion")
    result = lc.status(sb, repo)

    assert (repo / place).read_text() == OWN_TEXT
    assert result.exit_code == lc.EXIT_OK, str(result)
    assert result.report.get("verdict") == "current", str(result)


def test_keeping_a_held_place_leaves_its_file_and_makes_the_project_current(sb, upgraded):
    held, _ = upgraded
    surface = _surface_id_at(sb, held)

    lc.praxion_project(sb, held.repo, "plan", "--keep", surface)
    lc.apply(sb, held.repo, "--keep", surface)
    lc.commit_all(sb, held.repo, "chore: keep our own file")
    result = lc.status(sb, held.repo)

    assert held.file.read_text() == OWN_TEXT
    assert result.exit_code == lc.EXIT_OK, str(result)
    assert result.report.get("verdict") == "current", str(result)


def test_taking_praxions_version_of_a_held_place_writes_praxions_file(sb, upgraded):
    held, _ = upgraded
    surface = _surface_id_at(sb, held)

    lc.praxion_project(sb, held.repo, "plan", "--take", surface)
    result = lc.praxion_project(sb, held.repo, "apply", "--take", surface)

    assert held.file.read_bytes() == held.praxions_text, f"{held.place} after --take:\n{result}"


# -- How the scenarios find a place to hold -------------------------------------------------------


def _the_capabilitys_file(sb: lc.Sandbox, probe: Path) -> tuple[str, bytes]:
    """The first committed whole file `CAPABILITY` wrote in `probe`, relative, with its bytes."""
    rows = [
        s
        for s in lc.surfaces(lc.status(sb, probe).report)
        if s.get("capability") == CAPABILITY
        and s.get("scope") == "committed"
        and Path(s.get("path", "")).is_file()
    ]
    assert rows, f"no committed file of the {CAPABILITY} capability in {probe}"
    written = Path(rows[0]["path"])
    return written.relative_to(probe.resolve()).as_posix(), written.read_bytes()


def _rows_at(report: dict, held: HeldPlace) -> list[dict]:
    return [
        s for s in lc.surfaces(report) if Path(s.get("path", "")).resolve() == held.file.resolve()
    ]


def _states_at(report: dict, held: HeldPlace) -> list[str]:
    return [s.get("state") for s in _rows_at(report, held)]


def _surface_id_at(sb: lc.Sandbox, held: HeldPlace) -> str:
    rows = _rows_at(lc.status(sb, held.repo).report, held)
    assert len(rows) == 1, f"status lists {len(rows)} surfaces at {held.place}: {rows}"
    return rows[0]["id"]

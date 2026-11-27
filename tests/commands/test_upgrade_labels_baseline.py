"""The label taxonomy of a project that chose `ci`, carried through `praxion-project upgrade`.

The caller that runs the hub's reconciler is a `Seed` row of the project contract: written once,
then the project's own. The manifest (`.github/labels.yml`) is a block row fenced by its top-level
`baseline:` key: Praxion's block is refreshed on every upgrade and every other key is the
team's. These tests run `apply` and `upgrade`
in-process over scratch repositories under `tmp_path`, with the home directory and git
configuration stood in for under `tmp_path` too, and read the plan and the tree back.
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

sys.path.insert(0, str(c.REPO_ROOT / "scripts"))
from _contract_ci import ci_template_fills  # noqa: E402
from _project_cli import main  # noqa: E402
from _project_contract import load_contract  # noqa: E402
from _project_snapshot import text_digest  # noqa: E402
from _project_stamp import STAMP_PATH, parse_stamp, render_stamp  # noqa: E402
from _template_doc import installed_text  # noqa: E402
from _yaml_key_block import key_block, replace_key_block  # noqa: E402

TOOL = c.REPO_ROOT / "scripts" / "praxion-project"
MANIFEST = "ci-labels-manifest"
RECONCILER_CALLER = "ci-labels-reconcile-caller"
THE_TEAMS_OWN_LABELS = "additional:\n  - {name: team-owned, color: ededed}\n"
EARLIER_BASELINE = 'baseline:\n  - { name: old-label, color: "ffffff", description: "old" }\n'
THE_TEAMS_OWN_KEYS = (
    "# the team's own labels\nadditional:\n  - { name: team-owned, color: ededed }\nowner: team-x\n"
)


@pytest.fixture(autouse=True)
def isolated_machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No home directory or git configuration of the machine is read."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project set up with the `ci` capability, as a person chooses it."""
    path = c.bare_repo(tmp_path / "project")
    status, _ = run(path, "apply", "--with", "ci")
    assert status == 0
    return path


def run(project: Path, *argv: str) -> tuple[int, str]:
    out = io.StringIO()
    status = main(
        argv,
        tool_path=TOOL,
        cwd=project,
        environ={"HOME": os.environ["HOME"]},
        stdout=out,
        stderr=io.StringIO(),
    )
    return status, out.getvalue()


def path_of(surface_id: str) -> str:
    return c.path_of(c.row(surface_id))


def rendered(surface_id: str) -> str:
    template = c.REPO_ROOT / c.row(surface_id).policy.template
    return ci_template_fills()[surface_id](installed_text(template.read_text(encoding="utf-8")))


def planned_surfaces(project: Path) -> list[str]:
    _, out = run(project, "upgrade", "--dry-run", "--json")
    return [action["surface"] for action in json.loads(out)["actions"]]


def test_an_upgrade_of_a_project_with_its_labels_in_place_has_nothing_to_do(project):
    assert planned_surfaces(project) == []


def test_an_upgrade_leaves_the_labels_the_team_added_to_the_manifest(project):
    manifest = project / path_of(MANIFEST)
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + THE_TEAMS_OWN_LABELS, encoding="utf-8"
    )
    before = manifest.read_bytes()

    status, _ = run(project, "upgrade")

    assert status == 0
    assert manifest.read_bytes() == before


def test_an_upgrade_names_a_missing_manifest_in_its_plan_before_adding_it(project):
    (project / path_of(MANIFEST)).unlink()

    assert planned_surfaces(project) == [MANIFEST]
    assert not (project / path_of(MANIFEST)).exists()


def test_an_upgrade_adds_back_the_manifest_the_project_removed(project):
    (project / path_of(MANIFEST)).unlink()

    status, _ = run(project, "upgrade")

    assert status == 0
    assert (project / path_of(MANIFEST)).read_text(encoding="utf-8") == rendered(MANIFEST)


def test_an_upgrade_adds_back_the_reconciler_caller_the_project_removed(project):
    (project / path_of(RECONCILER_CALLER)).unlink()

    status, _ = run(project, "upgrade")

    assert status == 0
    assert (project / path_of(RECONCILER_CALLER)).read_text(encoding="utf-8") == rendered(
        RECONCILER_CALLER
    )


# -- The baseline block is Praxion's, the rest of the manifest is the team's ----------------------


def without_baseline(text: str) -> str:
    return text.replace(key_block(text, "baseline") or "", "")


def behind_with_the_teams_keys(project: Path) -> tuple[Path, str]:
    """The manifest as an earlier release left it: its baseline block older, the team's own keys
    beside it, and the stamp holding that block as the one Praxion wrote."""
    manifest = project / path_of(MANIFEST)
    text = manifest.read_text(encoding="utf-8")
    behind = replace_key_block(
        text.replace("additional: []\n", THE_TEAMS_OWN_KEYS), "baseline", EARLIER_BASELINE
    )
    manifest.write_text(behind, encoding="utf-8")
    contract = load_contract(c.REPO_ROOT)
    stamp_file = project / STAMP_PATH
    stamp = parse_stamp(
        stamp_file.read_text(encoding="utf-8"), contract.every_row, contract.version
    )
    stamp = stamp.with_baseline(c.row(MANIFEST), text_digest(key_block(behind, "baseline") or ""))
    stamp_file.write_bytes(render_stamp(stamp))
    return manifest, behind


def test_an_upgrade_names_a_behind_baseline_block_in_its_plan(project):
    behind_with_the_teams_keys(project)

    assert MANIFEST in planned_surfaces(project)


def test_an_upgrade_refreshes_the_baseline_block_to_the_shipped_one(project):
    manifest, _ = behind_with_the_teams_keys(project)

    status, _ = run(project, "upgrade")

    assert status == 0
    assert key_block(manifest.read_text(encoding="utf-8"), "baseline") == key_block(
        rendered(MANIFEST), "baseline"
    )


def test_an_upgrade_that_changes_the_baseline_keeps_every_other_key_byte_for_byte(project):
    manifest, behind = behind_with_the_teams_keys(project)

    run(project, "upgrade")

    refreshed = manifest.read_text(encoding="utf-8")
    assert without_baseline(refreshed) == without_baseline(behind)
    assert THE_TEAMS_OWN_KEYS in refreshed


def test_a_second_upgrade_changes_nothing(project):
    manifest, _ = behind_with_the_teams_keys(project)
    run(project, "upgrade")
    once = manifest.read_bytes()

    run(project, "upgrade")

    assert manifest.read_bytes() == once
    assert planned_surfaces(project) == []


def test_a_baseline_block_the_team_edited_is_kept_not_overwritten(project):
    manifest = project / path_of(MANIFEST)
    edited = manifest.read_text(encoding="utf-8").replace("auto-filed", "team-renamed")
    manifest.write_text(edited, encoding="utf-8")

    run(project, "upgrade")

    assert manifest.read_text(encoding="utf-8") == edited


def test_a_manifest_without_a_baseline_gets_the_block_and_keeps_the_teams_keys(project):
    manifest = project / path_of(MANIFEST)
    manifest.write_text(THE_TEAMS_OWN_KEYS, encoding="utf-8")

    run(project, "upgrade")

    refreshed = manifest.read_text(encoding="utf-8")
    assert refreshed.startswith(THE_TEAMS_OWN_KEYS)
    assert key_block(refreshed, "baseline").rstrip("\n") == key_block(
        rendered(MANIFEST), "baseline"
    ).rstrip("\n")

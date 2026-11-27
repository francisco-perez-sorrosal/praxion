"""The capability vocabulary onboarding offers, and the defaults a first setup derives.

Capabilities are `Capability` values the contract's rows belong to, and the defaults are what
`Answers.parse` derives from the signals `gather` reads off the repository and the machine. These
tests drive that real path: a scratch repository under `tmp_path`, the `claude` CLI and the plugin
registry stood in by files under `tmp_path`, and the answers a first setup would preselect read
back. The units of `scripts/test__project_answers.py` hold the same rules over hand-built signals;
what is checked here is that detection feeds them.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

sys.path.insert(0, str(c.REPO_ROOT / "scripts"))
from _project_answers import SELECTABLE_CAPABILITIES, AnswerFlags, Answers, NotSetUp  # noqa: E402
from _project_snapshot import gather  # noqa: E402

OBSIDIAN_PLUGIN = "obsidian@obsidian-skills"
ALL_PROFILE = AnswerFlags(profile="all")

# The ids a person types after `--with`, `--without` and `--profile`, besides the always-on `core`.
SELECTABLE_IDS = (
    "arch",
    "quality",
    "tests",
    "ci",
    "aac",
    "ml",
    "obsidian",
    "observability",
)


def _selected(
    repo: Path,
    tmp_path: Path,
    flags: AnswerFlags = AnswerFlags(),  # noqa: B008 - a frozen value
    *,
    cli_present: bool = False,
    plugin_installed: bool = False,
) -> set[str]:
    """The capability ids a first setup of `repo` is brought to, given the machine it runs on."""
    registry = tmp_path / "installed_plugins.json"
    plugins = {OBSIDIAN_PLUGIN: [{"version": "test"}]} if plugin_installed else {}
    registry.write_text(json.dumps({"plugins": plugins}), encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    if cli_present:
        stub = bin_dir / "claude"
        stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        stub.chmod(0o755)
    snapshot = gather(repo, c.contract(), plugin_registry=registry, search_path=str(bin_dir))
    answers = Answers.parse(flags, NotSetUp(snapshot.signals))
    return {capability.value for capability in answers.capabilities}


def _repository(root: Path, *files: str) -> Path:
    repo = c.bare_repo(root)
    for name in files:
        (repo / name).write_text("existing project\n", encoding="utf-8")
    return repo


@pytest.fixture
def existing_repo(tmp_path: Path) -> Path:
    return _repository(tmp_path / "existing", "README.md")


@pytest.fixture
def empty_repo(tmp_path: Path) -> Path:
    return _repository(tmp_path / "empty")


# -- the vocabulary ------------------------------------------------------------


@pytest.mark.parametrize("capability_id", ["core", *SELECTABLE_IDS])
def test_each_published_capability_id_owns_a_row_of_the_contract(capability_id: str) -> None:
    capability = c.Capability(capability_id)

    owned = [spec.id for spec in c.contract().surfaces if spec.capability is capability]

    assert owned, f"no contract row belongs to `{capability_id}`, so choosing it installs nothing"


def test_core_is_the_one_capability_a_person_cannot_select() -> None:
    selectable = {capability.value for capability in SELECTABLE_CAPABILITIES}

    assert set(SELECTABLE_IDS) <= selectable
    assert "core" not in selectable


def test_the_all_profile_selects_every_published_capability(existing_repo, tmp_path) -> None:
    selected = _selected(existing_repo, tmp_path, ALL_PROFILE)

    assert set(SELECTABLE_IDS) <= selected


# -- the defaults a first setup derives from the repository ---------------------


def test_a_first_setup_of_a_bare_existing_repository_selects_the_always_on_and_arch(
    existing_repo, tmp_path
) -> None:
    selected = _selected(existing_repo, tmp_path)

    assert selected == {"core", "observability", "arch"}


@pytest.mark.parametrize(
    ("cli_present", "plugin_installed", "expect_obsidian"),
    [(True, True, True), (True, False, False), (False, True, False), (False, False, False)],
    ids=["both", "cli-only", "plugin-only", "neither"],
)
def test_obsidian_defaults_on_only_when_the_cli_and_the_marketplace_plugin_are_present(
    existing_repo, tmp_path, cli_present, plugin_installed, expect_obsidian
) -> None:
    selected = _selected(
        existing_repo, tmp_path, cli_present=cli_present, plugin_installed=plugin_installed
    )

    assert ("obsidian" in selected) is expect_obsidian


@pytest.mark.parametrize("capability_id", ["ci", "aac"])
def test_ci_and_aac_default_off_and_come_on_with_the_all_profile(
    existing_repo, tmp_path, capability_id
) -> None:
    assert capability_id not in _selected(existing_repo, tmp_path)
    assert capability_id in _selected(existing_repo, tmp_path, ALL_PROFILE)


def test_ml_defaults_on_when_the_repository_shows_ml_signals(tmp_path) -> None:
    repo = _repository(tmp_path / "ml", "train.py")

    assert "ml" in _selected(repo, tmp_path)


def test_ml_defaults_off_when_the_repository_shows_no_ml_signal(existing_repo, tmp_path) -> None:
    assert "ml" not in _selected(existing_repo, tmp_path)


# -- the `tests` capability: on for a new project, opt-in for an existing one ----


@pytest.mark.parametrize(
    ("flags", "expect_tests"),
    [
        (AnswerFlags(), False),
        (AnswerFlags(with_capabilities=("tests",)), True),
        (ALL_PROFILE, True),
        (AnswerFlags(profile="all", without_capabilities=("tests",)), False),
    ],
    ids=["default", "with-tests", "profile-all", "profile-all-without-tests"],
)
def test_existing_repository_tests_capability_is_opt_in(
    existing_repo, tmp_path, flags: AnswerFlags, expect_tests: bool
) -> None:
    assert ("tests" in _selected(existing_repo, tmp_path, flags)) is expect_tests


def test_a_new_repository_selects_the_tests_capability_by_default(empty_repo, tmp_path) -> None:
    assert "tests" in _selected(empty_repo, tmp_path)

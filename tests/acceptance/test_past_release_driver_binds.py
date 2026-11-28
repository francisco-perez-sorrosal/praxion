"""The driver that builds a project as an earlier Praxion release left it hands back what the
upgrade scenarios rely on: a committed repository whose first commit holds only the team's own
files, hooks that point at this checkout, and the stamp (or its absence) the shape records."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from tests.acceptance.drivers import project_lifecycle as lc


@pytest.fixture
def sb(tmp_path: Path) -> lc.Sandbox:
    return lc.sandbox(tmp_path)


@pytest.fixture(params=lc.PAST_SHAPES)
def shape(request) -> str:
    return request.param


@pytest.fixture
def past(sb, shape, tmp_path) -> lc.PastProject:
    return lc.past_release_project(sb, shape, tmp_path / "proj-old")


def _manifest(shape: str) -> dict:
    return json.loads((lc.PAST_RELEASES / shape.replace(" ", "-") / "MANIFEST.json").read_text())


def test_a_past_project_is_a_committed_repository_with_a_clean_tree(sb, past):
    assert (past.root / ".git").is_dir()
    assert lc.porcelain(sb, past.root) == ""


def test_the_first_commit_holds_only_the_teams_own_files(sb, past, shape):
    first = lc.git(sb, past.root, "rev-list", "--max-parents=0", "HEAD").split()[0]

    names = lc.git(sb, past.root, "ls-tree", "-r", "--name-only", first).split()

    assert sorted(names) == sorted(_manifest(shape)["own_files"])


def test_the_releases_files_arrive_in_a_second_commit(sb, past):
    commits = lc.git(sb, past.root, "rev-list", "--count", "HEAD").strip()

    assert commits == "2"


def _installed_hooks(past: lc.PastProject) -> list[Path]:
    hooks = past.root / ".git" / "hooks"
    return [h for h in sorted(hooks.iterdir()) if not h.name.endswith(".sample")]


def test_every_hook_is_in_place_and_none_keeps_the_placeholder(past):
    placeholder_left = [
        h.name
        for h in _installed_hooks(past)
        if lc.PLUGIN_ROOT_PLACEHOLDER in (os.readlink(h) if h.is_symlink() else h.read_text())
    ]

    assert _installed_hooks(past), "the shape installs no hook"
    assert placeholder_left == []


def test_every_linked_hook_points_at_a_file_of_this_checkout(past):
    links = [h for h in _installed_hooks(past) if h.is_symlink()]

    outside = [h.name for h in links if not Path(os.readlink(h)).is_relative_to(lc.REPO_ROOT)]
    dangling = [h.name for h in links if not h.resolve().is_file()]

    assert (outside, dangling) == ([], [])


def test_the_pre_commit_hook_is_executable(past):
    assert os.access(past.root / ".git" / "hooks" / "pre-commit", os.X_OK)


def test_the_merge_driver_setting_points_at_this_checkout(sb, past, shape):
    expected = {
        key: value.replace(lc.PLUGIN_ROOT_PLACEHOLDER, str(lc.REPO_ROOT))
        for key, value in _manifest(shape)["git_config"].items()
    }
    actual = {key: lc.git(sb, past.root, "config", "--get", key).strip() for key in expected}

    assert actual == expected


def test_the_version_only_stamp_reports_the_version_and_time_it_records(sb, tmp_path):
    past = lc.past_release_project(sb, "version-only stamp", tmp_path / "proj-old")

    recorded = json.loads((past.root / lc.STAMP).read_text())

    assert (recorded["onboarded_with_version"], recorded["onboarded_at"]) == (
        past.first_version,
        past.first_time,
    )


@pytest.mark.parametrize("shape", ["no stamp", "partial onboarding"])
def test_an_unstamped_shape_has_no_stamp_and_no_recorded_time(sb, shape, tmp_path):
    past = lc.past_release_project(sb, shape, tmp_path / "proj-old")

    assert not (past.root / lc.STAMP).exists()
    assert (past.first_version, past.first_time) == (None, None)


def test_the_version_only_stamp_hides_the_surfaces_later_releases_added(sb, tmp_path):
    past = lc.past_release_project(sb, "version-only stamp", tmp_path / "proj-old")
    gitignore_lines = (past.root / ".gitignore").read_text().splitlines()

    assert "tmp/" not in gitignore_lines
    assert not (past.root / ".ai-state" / "principles.yaml").exists()


def test_a_partial_onboarding_stopped_after_the_hook_phase(sb, tmp_path):
    past = lc.past_release_project(sb, "partial onboarding", tmp_path / "proj-old")

    assert not (past.root / ".claude" / "settings.json").exists()
    assert not (past.root / ".gitattributes").exists()
    assert "## Agent Pipeline" not in (past.root / "CLAUDE.md").read_text()
    assert (past.root / ".git" / "hooks" / "pre-commit").is_file()


def _digest(path: Path) -> str:
    content = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
    return hashlib.sha256(content).hexdigest()


def _on_disk(fixture: Path, restored: str) -> Path:
    """The manifest keys a file by the path it restores to; `.html` files sit under a mark."""
    frozen = fixture / (restored + lc.FROZEN_MARK)
    return frozen if frozen.exists() else fixture / restored


def test_the_frozen_files_match_the_checksums_their_manifest_records(shape):
    fixture = lc.PAST_RELEASES / shape.replace(" ", "-")
    recorded = _manifest(shape)["files"]

    actual = {restored: _digest(_on_disk(fixture, restored)) for restored in recorded}

    assert actual == recorded


def test_a_materialized_shape_carries_the_metrics_stub_byte_identical_and_no_frozen_file(
    sb, past, shape
):
    restored = "project/.ai-state/metrics_reports/index.html"
    frozen = lc.PAST_RELEASES / shape.replace(" ", "-") / (restored + lc.FROZEN_MARK)
    stub = past.root / ".ai-state" / "metrics_reports" / "index.html"
    leftovers = sorted(p.name for p in past.root.rglob(f"*{lc.FROZEN_MARK}"))

    assert _digest(stub) == _digest(frozen)
    assert leftovers == []
    assert lc.porcelain(sb, past.root) == ""


def test_the_fixture_tree_holds_no_symlink():
    links = sorted(
        str(p.relative_to(lc.PAST_RELEASES)) for p in lc.PAST_RELEASES.rglob("*") if p.is_symlink()
    )

    assert links == [], "a tracked symlink dangles; freeze a link as <name>.link holding its target"


def test_a_materialized_shape_has_real_hook_symlinks_and_no_link_file(past):
    hooks = past.root / ".git" / "hooks"
    finalize = ["post-checkout", "post-commit", "post-merge"]

    linked = sorted(name for name in finalize if (hooks / name).is_symlink())
    link_files = sorted(p.name for p in hooks.glob(f"*{lc.LINK_MARK}"))

    assert (linked, link_files) == (finalize, [])


def test_no_html_file_is_frozen_under_its_own_name():
    html = sorted(p.name for p in lc.PAST_RELEASES.rglob("*.html"))

    assert html == [], "an .html file needs a Markdown source; freeze it as <name>.html.frozen"


def test_a_shape_the_builder_never_froze_is_rejected_with_the_known_shapes(sb, tmp_path):
    with pytest.raises(ValueError, match="version-only stamp"):
        lc.past_release_project(sb, "from the future", tmp_path / "proj-old")


def test_a_past_project_leaves_the_commit_gate_runnable(sb, past):
    gate = lc.fire(sb, past.root, "pre-commit")

    assert gate.returncode not in (126, 127), gate.stderr

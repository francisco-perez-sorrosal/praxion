"""`praxion-project list`: what is listed, pruned and registered is decided from readings alone
(`reconcile`), the folder walk is the one scan effect, and the views are text, warnings and one JSON
object. Everything is built under `tmp_path`, each run with a home of its own.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
from pathlib import Path

import pytest
from _exit_contract import EXIT_ACTIONABLE, EXIT_OK
from _project_args import UsageProblem
from _project_cli import main
from _project_list import (
    Listed,
    Listing,
    Pruned,
    PruneReason,
    Scan,
    Walk,
    exit_status,
    list_projects,
    listing_json,
    reconcile,
    render_listing,
    scan_folder,
    walk_for_stamps,
    warnings_of,
)
from _project_registry import RegistryUnreadable, add, read_registry, registry_file
from _project_render import ToolInfo, Verdict
from _project_stamp import STAMP_PATH

TOOL = Path(__file__).resolve().parent / "praxion-project"
CURRENT = "0.70.0"
AT = "2026-11-26T10:00:00Z"
TOOL_INFO = ToolInfo("0.70.0", CURRENT, str(TOOL), "checkout")


def _listed(
    root: str, verdict: Verdict = Verdict.CURRENT, recorded: str | None = CURRENT
) -> Listed:
    return Listed(root, recorded, verdict, "full", "in-repo")


def _repository(path: Path, *, stamped: bool = False) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    if stamped:
        stamp = path / STAMP_PATH
        stamp.parent.mkdir(parents=True)
        stamp.write_text("{}")
    return path


# --- reconcile: the decision, from readings alone ---------------------------------------------


def test_a_registered_project_that_reads_as_a_row_is_listed_in_registry_order():
    readings = {"/a": _listed("/a"), "/b": _listed("/b")}

    changes = reconcile(("/b", "/a"), (), readings)

    assert [project.root for project in changes.projects] == ["/a", "/b"][::-1]
    assert changes.pruned == ()
    assert changes.to_add == ()


def test_a_registered_project_that_reads_as_a_reason_is_pruned_with_that_reason():
    readings = {"/gone": PruneReason.MISSING, "/plain": PruneReason.NOT_SET_UP}

    changes = reconcile(("/gone", "/plain"), (), readings)

    assert changes.projects == ()
    assert changes.pruned == (
        Pruned("/gone", PruneReason.MISSING),
        Pruned("/plain", PruneReason.NOT_SET_UP),
    )


def test_a_found_project_joins_after_the_registered_ones_and_a_known_one_is_not_added_twice():
    readings = {"/known": _listed("/known"), "/new": _listed("/new")}

    changes = reconcile(("/known",), ("/known", "/new"), readings)

    assert [project.root for project in changes.projects] == ["/known", "/new"]
    assert changes.to_add == ("/new",)
    assert changes.already_registered == ("/known",)


def test_a_found_project_that_is_not_managed_is_ignored_since_it_was_never_registered():
    changes = reconcile((), ("/found",), {"/found": PruneReason.NOT_SET_UP})

    assert changes == reconcile((), (), {})


# --- the walk: bounded, never follows links, never enters what it should not ------------------


def test_the_walk_finds_the_stamped_repositories_at_any_level_within_the_depth(tmp_path):
    stamped = _repository(tmp_path / "team" / "proj-b", stamped=True)
    _repository(tmp_path / "plain")

    walk = walk_for_stamps(tmp_path, 4)

    assert walk.stamped == (stamped,)
    assert walk.repositories == 2


def test_the_walk_stops_at_its_depth(tmp_path):
    _repository(tmp_path / "one" / "two" / "proj", stamped=True)

    assert walk_for_stamps(tmp_path, 2).stamped == ()
    assert len(walk_for_stamps(tmp_path, 3).stamped) == 1


def test_the_walk_does_not_enter_a_repository_it_found(tmp_path):
    _repository(tmp_path / "outer", stamped=True)
    _repository(tmp_path / "outer" / "vendor" / "inner", stamped=True)

    assert walk_for_stamps(tmp_path, 4).stamped == (tmp_path / "outer",)


@pytest.mark.parametrize("skipped", [".hidden", "node_modules"])
def test_the_walk_does_not_enter_hidden_directories_or_node_modules(tmp_path, skipped):
    _repository(tmp_path / skipped / "proj", stamped=True)

    assert walk_for_stamps(tmp_path, 4).stamped == ()


def test_the_walk_does_not_follow_a_symbolic_link(tmp_path):
    _repository(tmp_path / "real" / "proj", stamped=True)
    elsewhere = tmp_path / "scanned"
    elsewhere.mkdir()
    (elsewhere / "link").symlink_to(tmp_path / "real")

    assert walk_for_stamps(elsewhere, 4).stamped == ()


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every directory")
def test_a_directory_the_walk_cannot_read_is_reported_not_skipped_silently(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        walk = walk_for_stamps(tmp_path, 4)
    finally:
        locked.chmod(0o700)

    assert walk.unreadable == (locked,)


def test_the_folder_a_scan_names_must_be_a_directory(tmp_path):
    with pytest.raises(UsageProblem) as raised:
        scan_folder("missing", tmp_path)

    assert raised.value.code == "scan-folder-missing"
    assert scan_folder(None, tmp_path) is None
    assert scan_folder(".", tmp_path) == tmp_path.resolve()


# --- list_projects: the registry, the readings and the changes -------------------------------


def _ready(tmp_path: Path) -> Path:
    registry = registry_file(tmp_path / "home")
    return registry


def test_an_unreadable_registry_stops_the_list_before_anything_is_scanned_or_replaced(tmp_path):
    registry = _ready(tmp_path)
    registry.parent.mkdir(parents=True)
    registry.write_text("{ not json")
    read = []

    with pytest.raises(RegistryUnreadable):
        list_projects(
            registry,
            folder=tmp_path,
            depth=4,
            at=AT,
            read_project=lambda root: read.append(root) or _listed(str(root)),
        )

    assert read == []
    assert registry.read_text() == "{ not json"


def test_the_registry_loses_a_pruned_project_and_gains_a_scanned_one(tmp_path):
    registry = _ready(tmp_path)
    gone = tmp_path / "gone"
    add(registry, gone, AT)
    found = _repository(tmp_path / "dev" / "proj", stamped=True).resolve()

    def read_project(root: Path) -> Listed | PruneReason:
        return PruneReason.MISSING if root == gone.resolve() else _listed(str(root))

    listing = list_projects(
        registry, folder=tmp_path / "dev", depth=4, at=AT, read_project=read_project
    )

    assert [entry.root for entry in read_registry(registry).entries] == [str(found)]
    assert [pruned.root for pruned in listing.pruned] == [str(gone.resolve())]
    assert listing.scan is not None
    assert listing.scan.registered == (str(found),)


def test_a_list_without_a_folder_scans_nothing_and_adds_nothing(tmp_path):
    registry = _ready(tmp_path)
    _repository(tmp_path / "proj", stamped=True)

    listing = list_projects(
        registry, folder=None, depth=4, at=AT, read_project=lambda r: _listed("x")
    )

    assert listing.scan is None
    assert listing.projects == ()
    assert not registry.exists()


# --- the views ---------------------------------------------------------------------------------


def _listing(*projects: Listed, pruned: tuple[Pruned, ...] = ()) -> Listing:
    return Listing(projects, pruned)


def test_a_row_names_the_project_its_recorded_contract_its_state_and_its_answers():
    text = render_listing(_listing(_listed("/dev/app")), CURRENT, behind_only=False)

    row = next(line for line in text.splitlines() if "/dev/app" in line)
    assert CURRENT in row
    assert "current" in row
    assert "full · in-repo" in row


def test_a_project_with_no_recorded_contract_says_so():
    listing = _listing(_listed("/dev/app", Verdict.BEHIND, recorded=None))

    assert "not recorded" in render_listing(listing, CURRENT, behind_only=False)


def test_behind_leaves_out_a_project_the_plugin_would_not_change():
    listing = _listing(
        _listed("/dev/app"),
        _listed("/dev/old", Verdict.BEHIND, "0.60.0"),
        _listed("/dev/local", Verdict.LOCAL_MISSING),
    )

    text = render_listing(listing, CURRENT, behind_only=True)

    assert "/dev/old" in text
    assert "/dev/app" not in text
    assert "/dev/local" not in text
    assert exit_status(listing, behind_only=True) == EXIT_ACTIONABLE
    assert exit_status(listing, behind_only=False) == EXIT_OK


def test_behind_with_nothing_behind_exits_ok_and_says_so():
    listing = _listing(_listed("/dev/app"))

    assert exit_status(listing, behind_only=True) == EXIT_OK
    assert "No registered project is behind" in render_listing(listing, CURRENT, behind_only=True)


def test_an_empty_registry_says_how_projects_join_it():
    text = render_listing(_listing(), CURRENT, behind_only=False)

    assert "No projects are registered" in text
    assert "list --scan" in text


def test_the_text_names_what_needs_attention_and_the_command_that_upgrades_it():
    listing = _listing(_listed("/dev/app"), _listed("/dev/old", Verdict.BEHIND, "0.60.0"))

    assert "1 needs attention. Upgrade every project that is behind" in render_listing(
        listing, CURRENT, behind_only=False
    )


def test_a_scan_is_reported_above_the_table():
    scan = Scan("/dev", 4, Walk(12, 3, (), ()), ("/dev/a",), ("/dev/b",))
    listing = Listing((_listed("/dev/a"), _listed("/dev/b")), (), scan)

    text = render_listing(listing, CURRENT, behind_only=False)

    assert "Scanned /dev (depth 4): 12 directories, 3 git repositories, 2 set up" in text
    assert "Registered 1: /dev/a · 1 already registered." in text


def test_pruned_entries_and_unreadable_directories_are_warnings_not_output():
    scan = Scan("/dev", 4, Walk(1, 0, (), (Path("/dev/locked"),)), (), ())
    listing = Listing((), (Pruned("/dev/gone", PruneReason.MISSING),), scan)

    warnings = warnings_of(listing)

    assert warnings == (
        "Removed 1 registry entry no longer on disk or set up: /dev/gone",
        "Warning: skipped 1 unreadable directory: /dev/locked",
    )


def test_the_json_carries_each_project_what_was_pruned_and_the_scan():
    scan = Scan("/dev", 4, Walk(12, 3, (), ()), ("/dev/a",), ())
    listing = Listing(
        (_listed("/dev/a", Verdict.BEHIND, "0.60.0"),),
        (Pruned("/dev/gone", PruneReason.NOT_SET_UP),),
        scan,
    )

    document = listing_json(listing, TOOL_INFO, behind_only=False, status=EXIT_OK)

    assert document["verb"] == "list"
    assert document["contract_current"] == CURRENT
    assert document["projects"] == [
        {
            "root": "/dev/a",
            "name": "a",
            "verdict": "behind",
            "contract_recorded": "0.60.0",
            "mode": "full",
            "placement": "in-repo",
        }
    ]
    assert document["pruned"] == [{"root": "/dev/gone", "reason": "not-set-up"}]
    assert document["scan"]["registered"] == ["/dev/a"]
    assert document["scan"]["set_up"] == 1


# --- the command: no repository needed, nothing scans unasked --------------------------------


def _run(home: Path, cwd: Path, *argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(
        argv, tool_path=TOOL, cwd=cwd, environ={"HOME": str(home)}, stdout=out, stderr=err
    )
    return status, out.getvalue(), err.getvalue()


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "outside-any-repository"
    path.mkdir()
    return path


def test_list_runs_outside_any_repository_and_writes_no_registry_when_there_is_none(
    tmp_path, folder
):
    status, out, _ = _run(tmp_path / "home", folder, "list")

    assert status == EXIT_OK
    assert "No projects are registered" in out
    assert not registry_file(tmp_path / "home").exists()


def test_a_scan_of_a_missing_folder_is_a_usage_error(tmp_path, folder):
    status, _, err = _run(tmp_path / "home", folder, "list", "--scan", "nope")

    assert status == 2
    assert "is not a directory" in err


def test_a_stamped_repository_is_not_registered_without_a_scan(tmp_path, folder):
    subprocess.run(["git", "init", "-q", str(folder / "proj")], check=True)
    (folder / "proj" / STAMP_PATH).parent.mkdir(parents=True)
    (folder / "proj" / STAMP_PATH).write_text("{}")

    _run(tmp_path / "home", folder, "list")

    assert not registry_file(tmp_path / "home").exists()


def test_list_json_is_one_object_whatever_the_registry_holds(tmp_path, folder):
    status, out, _ = _run(tmp_path / "home", folder, "list", "--json")

    document = json.loads(out)
    assert status == EXIT_OK
    assert document["projects"] == []
    assert document["verb"] == "list"

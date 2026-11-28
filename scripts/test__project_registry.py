"""The registry of managed projects: its shape, its two changes and what keeps them safe.

Every registry lives under `tmp_path`, never in a real home.
"""

from __future__ import annotations

import fcntl
import json
import os
import threading
from pathlib import Path

import _project_registry as registry_module
import pytest
from _project_registry import (
    Entry,
    Registry,
    RegistryUnreadable,
    add,
    drop,
    parse_registry,
    registry_file,
    render_registry,
)

FIRST_AT = "2026-11-24T10:00:00Z"
LATER_AT = "2026-11-25T11:30:00Z"
HELD_FOR_SECONDS = 0.3


@pytest.fixture
def registry(tmp_path: Path) -> Path:
    return registry_file(tmp_path / "home")


def _project(tmp_path: Path, name: str) -> Path:
    root = tmp_path / name
    root.mkdir()
    return root


def _roots(registry: Path) -> list[str]:
    return [entry["root"] for entry in json.loads(registry.read_text())["projects"]]


def test_registry_lives_under_the_home_it_is_given(tmp_path):
    assert registry_file(tmp_path) == tmp_path / ".praxion" / "projects.json"


def test_add_records_the_realpath_of_the_project_and_when_it_joined(registry, tmp_path):
    root = _project(tmp_path, "proj-a")

    add(registry, root, FIRST_AT)

    assert json.loads(registry.read_text()) == {
        "schema": 1,
        "projects": [{"root": str(root.resolve()), "added": FIRST_AT}],
    }


def test_add_names_a_project_reached_through_a_symlink_by_its_real_directory(registry, tmp_path):
    root = _project(tmp_path, "proj-a")
    link = tmp_path / "link"
    link.symlink_to(root)

    add(registry, link, FIRST_AT)
    add(registry, root, LATER_AT)

    assert _roots(registry) == [str(root.resolve())]


def test_add_of_a_project_already_registered_keeps_its_first_instant_and_its_bytes(
    registry, tmp_path
):
    root = _project(tmp_path, "proj-a")
    add(registry, root, FIRST_AT)
    before = registry.read_bytes()

    add(registry, root, LATER_AT)

    assert registry.read_bytes() == before


def test_add_keeps_the_projects_already_registered_in_order(registry, tmp_path):
    roots = [_project(tmp_path, name) for name in ("proj-b", "proj-a", "proj-c")]

    for root in roots:
        add(registry, root, FIRST_AT)

    assert _roots(registry) == [str(root.resolve()) for root in roots]


def test_drop_removes_only_the_named_project(registry, tmp_path):
    kept, gone = _project(tmp_path, "proj-a"), _project(tmp_path, "proj-b")
    add(registry, kept, FIRST_AT)
    add(registry, gone, FIRST_AT)

    drop(registry, gone)

    assert _roots(registry) == [str(kept.resolve())]


def test_drop_of_a_project_that_was_never_registered_creates_no_registry(registry, tmp_path):
    drop(registry, _project(tmp_path, "proj-a"))

    assert not registry.exists()


def test_a_change_leaves_only_the_registry_and_its_lock_beside_it(registry, tmp_path):
    add(registry, _project(tmp_path, "proj-a"), FIRST_AT)

    assert sorted(path.name for path in registry.parent.iterdir()) == [
        "projects.json",
        "projects.json.lock",
    ]


def test_a_registry_is_written_as_indented_ascii_json(registry):
    registry.parent.mkdir(parents=True)
    add(registry, Path("/caf\u00e9"), FIRST_AT)

    assert registry.read_bytes() == (
        b'{\n  "schema": 1,\n  "projects": [\n    {\n'
        b'      "root": "/caf\\u00e9",\n      "added": "2026-11-24T10:00:00Z"\n    }\n  ]\n}\n'
    )


def test_a_registry_survives_a_round_trip_through_its_text():
    original = Registry((Entry("/a", FIRST_AT), Entry("/b", LATER_AT)))

    assert parse_registry(render_registry(original)) == original


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("{ not json", "Expecting property name"),
        ("[]", "not a registry of schema 1"),
        ('{"schema": 2, "projects": []}', "not a registry of schema 1"),
        ('{"projects": []}', "not a registry of schema 1"),
        ('{"schema": 1, "projects": {}}', "`projects` is not a list"),
        ('{"schema": 1, "projects": [{"root": "/a"}]}', "lacks its `root` or its `added`"),
        ('{"schema": 1, "projects": [{"root": 7, "added": "x"}]}', "lacks its `root`"),
        ('{"schema": 1, "projects": ["/a"]}', "lacks its `root` or its `added`"),
    ],
)
@pytest.mark.parametrize("change", [lambda path, root: add(path, root, FIRST_AT), drop])
def test_a_registry_that_cannot_be_read_is_named_with_its_reason_and_kept_whatever_the_change(
    registry, tmp_path, text, reason, change
):
    registry.parent.mkdir(parents=True)
    registry.write_text(text)

    with pytest.raises(RegistryUnreadable) as raised:
        change(registry, _project(tmp_path, "proj-a"))

    assert str(registry) in raised.value.cause
    assert reason in raised.value.cause
    assert registry.read_text() == text


def test_an_unreadable_registry_tells_what_is_kept_and_how_to_go_on(registry):
    error = RegistryUnreadable(registry, "a reason")

    assert "kept" in error.why
    assert error.fixes == (f"fix or delete {registry}, then run the command again",)


def test_a_registry_that_cannot_be_read_does_not_keep_the_lock(registry, tmp_path):
    registry.parent.mkdir(parents=True)
    registry.write_text("{ not json")
    with pytest.raises(RegistryUnreadable):
        add(registry, _project(tmp_path, "proj-a"), FIRST_AT)
    registry.unlink()

    add(registry, _project(tmp_path, "proj-b"), FIRST_AT)

    assert len(_roots(registry)) == 1


def test_a_home_that_cannot_hold_a_registry_is_named(tmp_path):
    blocked = tmp_path / "home"
    blocked.write_text("a file where the home should be")

    with pytest.raises(RegistryUnreadable) as raised:
        add(registry_file(blocked), _project(tmp_path, "proj-a"), FIRST_AT)

    assert str(registry_file(blocked)) in raised.value.cause
    assert str(raised.value.__cause__) in raised.value.cause


def test_a_write_that_fails_leaves_the_registry_as_it_was_and_no_temporary_file(
    registry, tmp_path, monkeypatch
):
    add(registry, _project(tmp_path, "proj-a"), FIRST_AT)
    before = registry.read_bytes()

    def refuse_to_rename(source, target):
        raise OSError("disk full")

    monkeypatch.setattr(registry_module.os, "replace", refuse_to_rename)
    with pytest.raises(RegistryUnreadable) as raised:
        add(registry, _project(tmp_path, "proj-b"), FIRST_AT)

    assert "disk full" in raised.value.cause
    assert registry.read_bytes() == before
    assert sorted(path.name for path in registry.parent.iterdir()) == [
        "projects.json",
        "projects.json.lock",
    ]


def test_a_change_waits_while_another_process_holds_the_lock(registry, tmp_path):
    registry.parent.mkdir(parents=True)
    root = _project(tmp_path, "proj-a")
    adder = threading.Thread(target=add, args=(registry, root, FIRST_AT))

    with open(str(registry) + ".lock", "a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        adder.start()
        adder.join(HELD_FOR_SECONDS)
        waiting_while_held = adder.is_alive()
        wrote_while_held = registry.exists()
    adder.join()

    assert waiting_while_held
    assert not wrote_while_held
    assert _roots(registry) == [str(root.resolve())]


def test_changes_made_at_the_same_time_are_all_kept(registry, tmp_path):
    roots = [_project(tmp_path, f"proj-{n}") for n in range(12)]
    threads = [threading.Thread(target=add, args=(registry, root, FIRST_AT)) for root in roots]

    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(_roots(registry)) == sorted(os.path.realpath(root) for root in roots)

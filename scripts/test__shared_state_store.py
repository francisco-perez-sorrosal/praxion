"""Tests for `_shared_state_store.py`: the pipeline's reference, byte copies and event log on disk.

Every store lives under `tmp_path`; the only subprocesses are two interpreters appending to one log.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _shared_state_store as store_module  # noqa: E402
from _shared_state import (  # noqa: E402
    Absent,
    ChangeKind,
    Directory,
    Entry,
    File,
    Link,
    Locations,
    NotPraxionOwn,
    Reference,
    Refusal,
    Snapshot,
    StepReturn,
    Surface,
    TakenBy,
    TargetNotRecorded,
    Unreadable,
    Values,
    compare,
)
from _shared_state import Store as ProjectStateStore  # noqa: E402
from _shared_state_log import (  # noqa: E402
    Authorised,
    DisturbanceFound,
    ExitChecked,
    ExitOutcome,
    LoggedChange,
    RestoreMode,
    RestoreRan,
)
from _shared_state_store import (  # noqa: E402
    Blobs,
    NoReferenceError,
    PipelineStore,
    StoreError,
    active_references,
    existing_stores,
    gather_blobs,
)

SLUG = "pipeline"
GATE = b"#!/bin/sh\nexit 0\n"
OTHER = b"#!/bin/sh\necho other\n"
CONFIG = b"[core]\n\thooksPath = hooks\n"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def machine(tmp_path: Path) -> Path:
    """A fixture common directory holding two hooks, a wrapper-directory hook and a config file."""
    common = tmp_path / "common"
    for directory, name, data in (
        ("hooks", "pre-commit", GATE),
        ("hooks", "post-merge", GATE),
        ("praxion-hooks", "praxion-pre-commit-gate", OTHER),
    ):
        (common / directory).mkdir(parents=True, exist_ok=True)
        (common / directory / name).write_bytes(data)
    (common / "config").write_bytes(CONFIG)
    return common


def reference_of(tmp_path: Path, extra: dict | None = None) -> Reference:
    common = machine(tmp_path)
    states = {
        Entry(Surface.HOOKS, "pre-commit"): File(sha(GATE), True),
        Entry(Surface.HOOKS, "post-merge"): File(sha(GATE), False),
        Entry(Surface.PRAXION_HOOKS, "praxion-pre-commit-gate"): File(sha(OTHER), True),
        Entry(Surface.GIT_CONFIG, "core.hookspath"): Values("fp-1", ("hooks",)),
        Entry(Surface.GIT_CONFIG, "user.name"): Values("fp-2", None),
        Entry(Surface.PRAXION_HOME, "sidecars/p"): ProjectStateStore(),
        Entry(Surface.CLAUDE, "CLAUDE.md"): Link("/somewhere/CLAUDE.md", sha(b"text")),
        Entry(Surface.CLAUDE, "settings.json"): Link("/somewhere/settings.json", None),
        Entry(Surface.PRAXION_HOME, "sidecars"): Directory(),
        Entry(Surface.HOOKS, "commit-msg"): Absent(),
        **(extra or {}),
    }
    locations = Locations(tmp_path / "checkout", common, tmp_path / "praxion", tmp_path / "claude")
    return Reference(Snapshot(locations, states), "2026-11-30T10:00:00Z", TakenBy.INTAKE)


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    path = tmp_path / "checkout"
    path.mkdir()
    return path


@pytest.fixture
def store(checkout: Path) -> PipelineStore:
    return PipelineStore.for_task(checkout, SLUG)


@pytest.fixture
def kept(tmp_path: Path, store: PipelineStore) -> Reference:
    reference = reference_of(tmp_path)
    store.create_reference(reference, gather_blobs(reference))
    return reference


def mode_of(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def disturbance(n: int, fingerprint: str = "fp") -> DisturbanceFound:
    entry = Entry(Surface.HOOKS, "pre-commit")
    change = LoggedChange(entry, ChangeKind.BYTES_CHANGED, NotPraxionOwn(Refusal.FOREIGN_BYTES))
    return DisturbanceFound(n, StepReturn("3", "r", "implementer"), (change,), fingerprint)


# --- the reference round trip --------------------------------------------------------------------


def test_a_reference_reads_back_as_it_was_written(store: PipelineStore, kept: Reference) -> None:
    stored = store.read_reference()

    assert stored.reference == kept
    assert stored.config_digest == sha(CONFIG)


def test_creating_a_reference_logs_that_it_was_taken(store: PipelineStore, kept: Reference) -> None:
    lifecycle = store.read_lifecycle()

    assert lifecycle.reference is not None
    assert lifecycle.reference.taken_at == kept.taken_at
    assert lifecycle.reference.taken_by is TakenBy.INTAKE
    assert not lifecycle.closed


def test_a_pipeline_holds_one_reference(
    tmp_path: Path, store: PipelineStore, kept: Reference
) -> None:
    with pytest.raises(StoreError, match="already holds a reference"):
        store.create_reference(kept, gather_blobs(kept))


def test_replacing_a_reference_keeps_the_new_one(
    tmp_path: Path, store: PipelineStore, kept: Reference
) -> None:
    changed = reference_of(
        tmp_path, {Entry(Surface.CLAUDE, "settings.json"): Link("/elsewhere/settings.json", None)}
    )

    store.replace_reference(changed, gather_blobs(changed))

    assert store.read_reference().reference == changed


def test_a_store_without_a_reference_says_so(store: PipelineStore) -> None:
    with pytest.raises(NoReferenceError):
        store.read_reference()


def test_a_reference_holding_an_unreadable_entry_is_refused(
    tmp_path: Path, store: PipelineStore
) -> None:
    reference = reference_of(
        tmp_path, {Entry(Surface.CLAUDE, "settings.json"): Unreadable("permission denied")}
    )

    with pytest.raises(StoreError, match="unreadable"):
        store.create_reference(reference, gather_blobs(reference))
    assert not store.reference_path.exists()


# --- refusing what cannot be read ----------------------------------------------------------------


def edit_reference(store: PipelineStore, edit) -> None:
    document = json.loads(store.reference_path.read_text())
    edit(document)
    store.reference_path.write_text(json.dumps(document))


def test_a_reference_of_another_version_is_refused(store: PipelineStore, kept: Reference) -> None:
    edit_reference(store, lambda document: document.update(v=2))

    with pytest.raises(StoreError, match="version 2"):
        store.read_reference()


def test_a_key_a_later_release_added_to_the_reference_is_ignored(
    store: PipelineStore, kept: Reference
) -> None:
    edit_reference(store, lambda document: document.update(added_later="x"))

    assert store.read_reference().reference == kept


@pytest.mark.parametrize(
    "damage",
    [
        lambda document: document.update(taken_by="nobody"),
        lambda document: document.pop("entries"),
        lambda document: document["entries"][0].update(entry="no-colon"),
        lambda document: document["entries"][0].update(state={"kind": "bogus"}),
        lambda document: document["entries"].append(document["entries"][0]),
    ],
)
def test_a_reference_that_does_not_parse_is_refused(
    store: PipelineStore, kept: Reference, damage
) -> None:
    edit_reference(store, damage)

    with pytest.raises(StoreError):
        store.read_reference()


def test_a_log_line_of_another_version_is_refused(store: PipelineStore, kept: Reference) -> None:
    with store.log_path.open("a") as log:
        log.write(json.dumps({"v": 2, "event": "authorised"}) + "\n")

    with pytest.raises(StoreError, match="version"):
        store.read_lifecycle()


# --- permissions and content addressing -----------------------------------------------------------


def test_the_store_is_private_to_its_user(store: PipelineStore, kept: Reference) -> None:
    assert mode_of(store.blobs_dir) == 0o700
    assert mode_of(store.root) == 0o700
    for path in (store.reference_path, store.lock_path, store.log_path, *store.blobs_dir.iterdir()):
        assert mode_of(path) == 0o600


def test_bytes_are_kept_under_their_sha256_once(store: PipelineStore, kept: Reference) -> None:
    names = sorted(path.name for path in store.blobs_dir.iterdir())

    assert names == sorted({sha(GATE), sha(OTHER), sha(CONFIG)})
    assert store.read_blob(sha(GATE)) == GATE


def test_bytes_that_no_longer_hash_to_their_name_are_refused(
    store: PipelineStore, kept: Reference
) -> None:
    (store.blobs_dir / sha(GATE)).write_bytes(b"tampered")

    with pytest.raises(StoreError, match="no longer hash"):
        store.read_blob(sha(GATE))


@pytest.mark.parametrize("name", ["../reference.json", "abc", sha(b"a").upper(), ""])
def test_a_blob_name_that_is_not_a_digest_is_never_opened(store: PipelineStore, name: str) -> None:
    with pytest.raises(StoreError, match="not a sha256"):
        store.read_blob(name)


def test_bytes_filed_under_the_wrong_digest_are_refused() -> None:
    with pytest.raises(StoreError, match="hash to"):
        Blobs({sha(GATE): b"something else"})


def test_a_hook_file_without_its_bytes_is_refused(tmp_path: Path, store: PipelineStore) -> None:
    reference = reference_of(tmp_path)

    with pytest.raises(StoreError, match="no bytes given"):
        store.create_reference(reference, Blobs({sha(GATE): GATE}))


def test_gathering_reads_only_hook_files_and_the_configuration(tmp_path: Path) -> None:
    extra = {Entry(Surface.PRAXION_HOME, "notes.txt"): File(sha(b"notes"), False)}
    blobs = gather_blobs(reference_of(tmp_path, extra))

    assert dict(blobs.files) == {sha(GATE): GATE, sha(OTHER): OTHER}
    assert blobs.config == CONFIG


def test_a_hook_that_changed_after_the_snapshot_read_it_is_refused(tmp_path: Path) -> None:
    reference = reference_of(tmp_path)
    (reference.snapshot.locations.common_dir / "hooks" / "pre-commit").write_bytes(b"new")

    with pytest.raises(StoreError, match="changed after the snapshot"):
        gather_blobs(reference)


def test_existing_stores_are_the_home_entries_that_were_stores(tmp_path: Path) -> None:
    assert existing_stores(reference_of(tmp_path)) == ("sidecars/p",)


# --- the log --------------------------------------------------------------------------------------


def test_an_event_is_appended_as_one_line_and_folded(store: PipelineStore, kept: Reference) -> None:
    lifecycle = store.append_event(Authorised())

    assert lifecycle.authorised
    lines = store.log_path.read_text().splitlines()
    assert [json.loads(line)["event"] for line in lines] == ["reference-taken", "authorised"]


def test_an_event_the_log_could_not_hold_is_refused_and_writes_nothing(
    store: PipelineStore, kept: Reference
) -> None:
    before = store.log_path.read_bytes()

    with pytest.raises(StoreError, match="cannot be read"):
        store.append_event(RestoreRan(1, RestoreMode.ATTENDED, "a", "b"))
    assert store.log_path.read_bytes() == before


def test_an_event_that_does_not_read_back_is_refused(
    store: PipelineStore, kept: Reference, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store_module, "parse_event", lambda line: Authorised())

    with pytest.raises(StoreError, match="does not read back"):
        store.append_event(ExitChecked(ExitOutcome.STOPPED, ()))


def test_a_log_cut_off_mid_line_takes_no_further_line(
    store: PipelineStore, kept: Reference
) -> None:
    with store.log_path.open("a") as log:
        log.write('{"v":1,"event":"auth')

    with pytest.raises(StoreError, match="mid-line"):
        store.append_event(Authorised())


def test_two_processes_appending_leave_every_line_whole(
    store: PipelineStore, kept: Reference
) -> None:
    script = (
        "import sys\n"
        "from pathlib import Path\n"
        "from _shared_state_log import Authorised\n"
        "from _shared_state_store import PipelineStore\n"
        "store = PipelineStore(Path(sys.argv[1]))\n"
        "for _ in range(25):\n"
        "    store.append_event(Authorised())\n"
    )
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parent)}
    processes = [
        subprocess.Popen([sys.executable, "-c", script, str(store.root)], env=env) for _ in range(2)
    ]

    assert [process.wait(timeout=60) for process in processes] == [0, 0]
    lines = store.log_path.read_text().splitlines()
    assert len(lines) == 1 + 50
    assert store.read_lifecycle().authorised


def test_a_lock_that_stays_held_is_refused_not_waited_on_forever(
    store: PipelineStore, kept: Reference, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store_module, "LOCK_WAIT_SECONDS", 0.1)
    holder = PipelineStore(store.root)

    with holder.locked(), pytest.raises(StoreError, match="stayed held"):
        store.append_event(Authorised())


# --- the one predicate ----------------------------------------------------------------------------


def test_a_checkout_with_no_store_holds_no_active_reference(checkout: Path) -> None:
    assert active_references(checkout) == ()
    (checkout / ".ai-work" / "plain").mkdir(parents=True)
    assert active_references(checkout) == ()


def test_a_reference_with_no_clean_exit_is_active(
    checkout: Path, store: PipelineStore, kept: Reference
) -> None:
    assert active_references(checkout) == (SLUG,)


def test_a_clean_exit_closes_the_reference(
    checkout: Path, store: PipelineStore, kept: Reference
) -> None:
    store.append_event(ExitChecked(ExitOutcome.CLEAN, ()))

    assert active_references(checkout) == ()


def test_a_stopped_exit_leaves_the_reference_active(
    checkout: Path, store: PipelineStore, kept: Reference
) -> None:
    store.append_event(disturbance(1))
    store.append_event(ExitChecked(ExitOutcome.STOPPED, (Entry(Surface.HOOKS, "pre-commit"),)))

    assert active_references(checkout) == (SLUG,)


def test_a_store_that_cannot_be_read_counts_as_active(
    checkout: Path, store: PipelineStore, kept: Reference
) -> None:
    edit_reference(store, lambda document: document.update(v=2))

    assert active_references(checkout) == (SLUG,)


def test_every_active_pipeline_of_a_checkout_is_named_in_order(
    tmp_path: Path, checkout: Path, store: PipelineStore, kept: Reference
) -> None:
    earlier = PipelineStore.for_task(checkout, "alpha")
    earlier.create_reference(kept, gather_blobs(kept))
    closed = PipelineStore.for_task(checkout, "beta")
    closed.create_reference(kept, gather_blobs(kept))
    closed.append_event(ExitChecked(ExitOutcome.CLEAN, ()))

    assert active_references(checkout) == ("alpha", SLUG)


@pytest.mark.parametrize("slug", ["../escape", "a/b", "", ".hidden"])
def test_a_slug_that_is_not_a_task_name_names_no_store(checkout: Path, slug: str) -> None:
    with pytest.raises(StoreError, match="not a task slug"):
        PipelineStore.for_task(checkout, slug)


# --- reports and notes ----------------------------------------------------------------------------


def test_the_full_report_is_kept_by_its_number(store: PipelineStore, kept: Reference) -> None:
    path = store.write_report(2, "the report\n")

    assert path == store.root / "DISTURBANCE_2.md"
    assert path.read_text() == "the report\n"
    assert mode_of(path) == 0o600


def test_restore_records_are_appended_to_the_pipelines_learnings(
    store: PipelineStore, kept: Reference
) -> None:
    store.learnings_path.write_text("# Learnings\n- first\n")

    store.append_learnings("- **[shared-state]** restored one hook\n\n")
    store.append_learnings("- **[shared-state]** restored another")

    assert store.learnings_path.read_text() == (
        "# Learnings\n- first\n\n- **[shared-state]** restored one hook\n"
        "\n- **[shared-state]** restored another\n"
    )


def test_an_empty_learnings_entry_is_refused(store: PipelineStore, kept: Reference) -> None:
    with pytest.raises(StoreError, match="some text"):
        store.append_learnings("\n\n")


# --- the target bytes of a stored link -------------------------------------------------------------

SETTINGS = Entry(Surface.CLAUDE, "settings.json")
INSTRUCTIONS = Entry(Surface.CLAUDE, "CLAUDE.md")
TARGET = "/t"


def store_links_as_before_the_marker(store: PipelineStore, links: dict[str, str | None]) -> None:
    """Replace entries, by label, with the shape a release that never wrote `target_recorded` wrote."""

    def edit(document: dict) -> None:
        document["entries"] = [item for item in document["entries"] if item["entry"] not in links]
        for label, digest in links.items():
            state = {"kind": "link", "target": TARGET, "target_digest": digest}
            document["entries"].append({"entry": label, "state": state})

    edit_reference(store, edit)


def link_of(store: PipelineStore, entry: Entry) -> Link:
    state = store.read_reference().reference.snapshot.state(entry)
    assert isinstance(state, Link)
    return state


@pytest.mark.parametrize(
    ("label", "digest", "expected"),
    [
        ("claude:settings.json", None, TargetNotRecorded()),
        ("claude:plugins/installed_plugins.json", None, TargetNotRecorded()),
        ("claude:CLAUDE.md", "d", "d"),
        ("claude:CLAUDE.md", None, None),
        ("hooks:pre-push", None, None),
        ("praxion-home:sidecars/q", None, None),
    ],
)
def test_a_link_state_stored_without_the_marker_decodes_by_its_surface_and_name(
    store: PipelineStore, kept: Reference, label: str, digest: str | None, expected: object
) -> None:
    store_links_as_before_the_marker(store, {label: digest})

    stored = store.read_reference().reference.snapshot.states
    surface, _, name = label.partition(":")
    assert stored[Entry(Surface(surface), name)] == Link(TARGET, expected)


@pytest.mark.parametrize(
    ("digest", "recorded", "written"),
    [("d", True, "d"), (None, True, None), (TargetNotRecorded(), False, None)],
)
def test_every_stored_link_says_whether_its_target_bytes_were_recorded(
    tmp_path: Path, store: PipelineStore, digest: object, recorded: bool, written: str | None
) -> None:
    reference = reference_of(tmp_path, {SETTINGS: Link(TARGET, digest)})
    store.create_reference(reference, gather_blobs(reference))

    entries = json.loads(store.reference_path.read_text())["entries"]
    state = next(item["state"] for item in entries if item["entry"] == SETTINGS.label)
    assert state["target_recorded"] is recorded
    assert state["target_digest"] == written


def unrecorded(tmp_path: Path, store: PipelineStore) -> Reference:
    reference = reference_of(tmp_path, {SETTINGS: Link(TARGET, TargetNotRecorded())})
    store.create_reference(reference, gather_blobs(reference))
    return reference


def test_an_unrecorded_link_survives_an_acceptance(tmp_path: Path, store: PipelineStore) -> None:
    reference = unrecorded(tmp_path, store)

    store.replace_reference(reference, gather_blobs(reference))

    assert link_of(store, SETTINGS) == Link(TARGET, TargetNotRecorded())


def test_accepting_an_unrecorded_link_replaces_it_with_the_bytes_read(
    tmp_path: Path, store: PipelineStore
) -> None:
    unrecorded(tmp_path, store)
    accepted = reference_of(tmp_path, {SETTINGS: Link(TARGET, "d")})

    store.replace_reference(accepted, gather_blobs(accepted))

    assert link_of(store, SETTINGS) == Link(TARGET, "d")


def test_a_not_recorded_marker_with_a_digest_is_refused_naming_the_entry(
    tmp_path: Path, store: PipelineStore
) -> None:
    unrecorded(tmp_path, store)

    def contradict(document: dict) -> None:
        for item in document["entries"]:
            if item["entry"] == SETTINGS.label:
                item["state"]["target_digest"] = "d"

    edit_reference(store, contradict)

    with pytest.raises(StoreError, match=SETTINGS.label):
        store.read_reference()


@pytest.mark.parametrize("label", ["claude:CLAUDE.md", "hooks:pre-push", "praxion-home:sidecars/q"])
def test_a_not_recorded_marker_on_a_link_whose_target_is_always_read_is_refused(
    store: PipelineStore, kept: Reference, label: str
) -> None:
    def mark_not_recorded(document: dict) -> None:
        document["entries"] = [item for item in document["entries"] if item["entry"] != label]
        state = {"kind": "link", "target": TARGET, "target_digest": None, "target_recorded": False}
        document["entries"].append({"entry": label, "state": state})

    edit_reference(store, mark_not_recorded)

    with pytest.raises(StoreError, match=label):
        store.read_reference()


@pytest.mark.parametrize(
    ("name", "now", "moved"),
    [
        ("settings.json", Link(TARGET, "now-read"), ()),
        ("CLAUDE.md", Link(TARGET, "other"), ((INSTRUCTIONS, ChangeKind.BYTES_CHANGED),)),
        (
            "settings.json",
            Link("/elsewhere", "now-read"),
            ((SETTINGS, ChangeKind.LINK_RETARGETED),),
        ),
    ],
)
def test_a_reference_stored_before_the_change_compares_as_the_machine_it_recorded(
    store: PipelineStore, kept: Reference, name: str, now: Link, moved: tuple
) -> None:
    store_links_as_before_the_marker(store, {SETTINGS.label: None, INSTRUCTIONS.label: "d"})
    reference = store.read_reference().reference
    snapshot = reference.snapshot
    states = {**snapshot.states, Entry(Surface.CLAUDE, name): now}

    changes = compare(reference, Snapshot(snapshot.locations, states))

    assert tuple((change.entry, change.kind) for change in changes) == moved

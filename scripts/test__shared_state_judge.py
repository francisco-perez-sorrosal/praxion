"""Tests for the eligibility half of `_shared_state.py`: `judge` and `restore_unattended`.

Pure values built in the test; no file is read and no process is started. The recognisers a real
run gathers at the edge are stood in for by a few fixed byte strings.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _contract_machinery  # noqa: E402
import _hook_files  # noqa: E402
import _shared_state as ss  # noqa: E402
from _shared_state import (  # noqa: E402
    Absent,
    Change,
    ChangeKind,
    Directory,
    Eligibility,
    Entry,
    Exit,
    File,
    Link,
    NotPraxionOwn,
    OwnKind,
    PraxionOwn,
    Recheck,
    Recognisers,
    Refusal,
    ShellCommit,
    StepReturn,
    Surface,
    Unreadable,
    Values,
    judge,
    restore_unattended,
)

COMMON = Path("/work/checkout/.git")
HOOKS_DIR = COMMON / "hooks"
WRAPPER_DIR = COMMON / "praxion-hooks"
PLUGIN_ROOT = Path("/opt/praxion/plugin")
ELSEWHERE = Path("/work/other/.git")

GATE = b"#!/bin/sh\n# this release's commit gate\n"
BARE_GATE = b"#!/bin/sh\n# the bare installer's commit gate\n"
PAST_GATE = b"#!/bin/sh\n# an earlier release's commit gate\n"
FINALIZE = b"#!/bin/sh\n# the finalize hook\n"
SHIM = b"#!/bin/sh\n# the shim\n"
WRAPPER = b"#!/bin/sh\n# a wrapper\n"


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def recognisers(**overrides: object) -> Recognisers:
    """Built when a test runs, never at import, so the mutation sensor's mutants reach it."""
    fields: dict[str, object] = {
        "planned_hooks": {
            "pre-commit": (GATE, BARE_GATE),
            "post-merge": (FINALIZE,),
            "praxion-run": (SHIM,),
        },
        "planned_praxion_hooks": {
            "pre-commit": (WRAPPER,),
            "praxion-pre-commit-gate": (GATE, BARE_GATE),
            "praxion-run": (SHIM,),
        },
        "recorded_gate_digests": frozenset({sha(PAST_GATE)}),
        "hooks_dir": HOOKS_DIR,
        "praxion_hooks_dir": WRAPPER_DIR,
        "merge_script_roots": frozenset({PLUGIN_ROOT}),
    }
    return Recognisers(**{**fields, **overrides})  # type: ignore[arg-type]


HOOK_PRE_COMMIT = Entry(Surface.HOOKS, "pre-commit")
HOOK_POST_MERGE = Entry(Surface.HOOKS, "post-merge")
HOOK_PRE_PUSH = Entry(Surface.HOOKS, "pre-push")
WRAPPER_PRE_COMMIT = Entry(Surface.PRAXION_HOOKS, "pre-commit")
WRAPPER_GATE = Entry(Surface.PRAXION_HOOKS, "praxion-pre-commit-gate")
MERGE_DRIVER = Entry(Surface.GIT_CONFIG, ss.MERGE_DRIVER_KEY)
HOOKS_PATH = Entry(Surface.GIT_CONFIG, ss.HOOKS_PATH_KEY)
OTHER_KEY = Entry(Surface.GIT_CONFIG, "user.email")
HOME_FILE = Entry(Surface.PRAXION_HOME, "projects.json")
CLAUDE_MD = Entry(Surface.CLAUDE, "CLAUDE.md")

# The driver's arguments as the contract writes them, after its quoted runner path.
ARGS = _contract_machinery.MERGE_DRIVER_VALUE_TEMPLATE.split('" ', 1)[1]
RUNNER_IN_HOOKS = f'"{HOOKS_DIR}/praxion-run" {ARGS}'
RUNNER_IN_WRAPPER = f'"{WRAPPER_DIR}/praxion-run" {ARGS}'
RELATIVE_SCRIPT = f"python3 scripts/{ARGS}"
ROOT_SCRIPT = f"python3 {PLUGIN_ROOT}/scripts/{ARGS}"

_KIND_BY_STATE = {Absent: ChangeKind.REMOVED, Unreadable: ChangeKind.UNREADABLE}


def file_of(body: bytes, executable: bool = True) -> File:
    return File(sha(body), executable)


def one(value: str) -> Values:
    return Values("fp", (value,))


def changed(entry: Entry, after: object) -> Change:
    kind = _KIND_BY_STATE.get(type(after), ChangeKind.BYTES_CHANGED)
    return Change(entry, File("before", True), after, kind)  # type: ignore[arg-type]


def verdict(entry: Entry, after: object) -> Eligibility:
    return judge(changed(entry, after), recognisers())


# -- Each eligible kind ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entry", "after", "kind"),
    [
        pytest.param(HOOK_PRE_COMMIT, file_of(GATE), OwnKind.COMPOSED_HOOK, id="project's gate"),
        pytest.param(HOOK_PRE_COMMIT, file_of(BARE_GATE), OwnKind.COMPOSED_HOOK, id="bare gate"),
        pytest.param(HOOK_POST_MERGE, file_of(FINALIZE), OwnKind.COMPOSED_HOOK, id="finalize"),
        pytest.param(
            Entry(Surface.HOOKS, "praxion-run"), file_of(SHIM), OwnKind.COMPOSED_HOOK, id="shim"
        ),
        pytest.param(
            WRAPPER_PRE_COMMIT, file_of(WRAPPER), OwnKind.COMPOSED_HOOK, id="wrapper in wrapper dir"
        ),
        pytest.param(WRAPPER_GATE, file_of(GATE), OwnKind.COMPOSED_HOOK, id="gate file"),
        pytest.param(
            HOOK_PRE_COMMIT, file_of(PAST_GATE), OwnKind.RECORDED_GATE, id="recorded in pre-commit"
        ),
        pytest.param(
            WRAPPER_GATE, file_of(PAST_GATE), OwnKind.RECORDED_GATE, id="recorded in gate file"
        ),
        pytest.param(
            MERGE_DRIVER, one(RUNNER_IN_HOOKS), OwnKind.MERGE_DRIVER_SHAPE, id="runner in hooks"
        ),
        pytest.param(
            MERGE_DRIVER, one(RUNNER_IN_WRAPPER), OwnKind.MERGE_DRIVER_SHAPE, id="runner in wrapper"
        ),
        pytest.param(
            MERGE_DRIVER, one(RELATIVE_SCRIPT), OwnKind.MERGE_DRIVER_SHAPE, id="relative script"
        ),
        pytest.param(
            MERGE_DRIVER, one(ROOT_SCRIPT), OwnKind.MERGE_DRIVER_SHAPE, id="plugin-root script"
        ),
        pytest.param(
            HOOKS_PATH, one(str(WRAPPER_DIR)), OwnKind.PRAXION_HOOKS_PATH, id="hooks path"
        ),
    ],
)
def test_each_write_praxion_makes_is_its_own(entry, after, kind):
    assert verdict(entry, after) == PraxionOwn(kind)


@pytest.mark.parametrize(
    ("entry", "body"),
    [
        pytest.param(HOOK_PRE_COMMIT, GATE, id="a composed hook"),
        pytest.param(WRAPPER_GATE, PAST_GATE, id="a recorded gate"),
    ],
)
def test_a_hook_that_lost_its_executable_bit_is_not_praxions_to_restore(entry, body):
    """`chmod -x` switches a hook off, and the writer never leaves one so."""
    after = file_of(body, executable=False)
    assert verdict(entry, after) == NotPraxionOwn(Refusal.FOREIGN_BYTES)


def test_a_surface_the_judge_does_not_know_is_refused_loudly():
    unknown = Entry("a-new-place", "x")  # type: ignore[arg-type]
    with pytest.raises(AssertionError, match="a-new-place"):
        judge(Change(unknown, Absent(), File(sha(GATE), True), ChangeKind.ADDED), recognisers())


# -- Each refusal reason ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entry", "after", "reason"),
    [
        pytest.param(
            HOOK_PRE_PUSH, file_of(b"mine\n"), Refusal.FOREIGN_BYTES, id="a hook of other bytes"
        ),
        pytest.param(
            HOOK_PRE_COMMIT, file_of(b"mine\n"), Refusal.FOREIGN_BYTES, id="a gate of other bytes"
        ),
        pytest.param(HOOK_PRE_COMMIT, Link("/x", None), Refusal.FOREIGN_BYTES, id="a link"),
        pytest.param(HOOK_PRE_COMMIT, Directory(), Refusal.FOREIGN_BYTES, id="a directory"),
        pytest.param(HOOK_PRE_COMMIT, Absent(), Refusal.REMOVED, id="a removed hook"),
        pytest.param(WRAPPER_GATE, Absent(), Refusal.REMOVED, id="a removed gate file"),
        pytest.param(MERGE_DRIVER, Absent(), Refusal.REMOVED, id="a removed merge driver"),
        pytest.param(HOOKS_PATH, Absent(), Refusal.REMOVED, id="a removed hooks path"),
        pytest.param(
            Entry(Surface.HOOKS, "pre-commit.pre-praxion"),
            file_of(GATE),
            Refusal.DISPLACED_COPY,
            id="a displaced copy holding composed bytes",
        ),
        pytest.param(
            Entry(Surface.PRAXION_HOOKS, "pre-push.pre-praxion"),
            file_of(b"mine\n"),
            Refusal.DISPLACED_COPY,
            id="a displaced copy in the wrapper directory",
        ),
        pytest.param(
            Entry(Surface.HOOKS, "pre-commit.pre-praxion"),
            Absent(),
            Refusal.DISPLACED_COPY,
            id="a removed displaced copy",
        ),
        pytest.param(OTHER_KEY, one("a@b.c"), Refusal.OTHER_KEY, id="another key"),
        pytest.param(OTHER_KEY, Absent(), Refusal.OTHER_KEY, id="another key removed"),
        pytest.param(
            MERGE_DRIVER,
            one("python3 other.py"),
            Refusal.VALUE_NOT_A_PRAXION_SHAPE,
            id="odd driver",
        ),
        pytest.param(
            MERGE_DRIVER, Values("fp", None), Refusal.VALUE_NOT_A_PRAXION_SHAPE, id="no values kept"
        ),
        pytest.param(
            MERGE_DRIVER,
            Values("fp", (RELATIVE_SCRIPT, ROOT_SCRIPT)),
            Refusal.VALUE_NOT_A_PRAXION_SHAPE,
            id="two values",
        ),
        pytest.param(
            MERGE_DRIVER, Values("fp", ()), Refusal.VALUE_NOT_A_PRAXION_SHAPE, id="no value"
        ),
        pytest.param(
            MERGE_DRIVER, file_of(GATE), Refusal.VALUE_NOT_A_PRAXION_SHAPE, id="not a value state"
        ),
        pytest.param(
            HOOKS_PATH, one(str(HOOKS_DIR)), Refusal.VALUE_NOT_A_PRAXION_SHAPE, id="own hooks dir"
        ),
        pytest.param(HOME_FILE, file_of(b"{}"), Refusal.PRAXION_HOME, id="a Praxion home file"),
        pytest.param(CLAUDE_MD, Link("/x", "d"), Refusal.CLAUDE_FILE, id="a Claude file"),
        pytest.param(
            Entry(Surface.CLAUDE, "settings.json"),
            Link("/x", "d"),
            Refusal.CLAUDE_FILE,
            id="a Claude link stays detect-only",
        ),
        pytest.param(
            HOOK_PRE_COMMIT, Unreadable("denied"), Refusal.UNREADABLE, id="an unreadable hook"
        ),
        pytest.param(
            MERGE_DRIVER, Unreadable("denied"), Refusal.UNREADABLE, id="an unreadable key"
        ),
        pytest.param(
            CLAUDE_MD, Unreadable("denied"), Refusal.UNREADABLE, id="unreadable beats claude-file"
        ),
        pytest.param(
            HOME_FILE, Unreadable("denied"), Refusal.UNREADABLE, id="unreadable beats the home"
        ),
    ],
)
def test_a_change_that_is_not_praxions_own_names_why(entry, after, reason):
    assert verdict(entry, after) == NotPraxionOwn(reason)


# -- Slot binding ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "entry",
    [
        pytest.param(HOOK_POST_MERGE, id="another hook"),
        pytest.param(HOOK_PRE_PUSH, id="an unplanned hook"),
        pytest.param(WRAPPER_PRE_COMMIT, id="the wrapper directory's own pre-commit"),
        pytest.param(Entry(Surface.PRAXION_HOOKS, "praxion-run"), id="the wrapper directory shim"),
    ],
)
def test_a_recorded_gate_digest_counts_only_in_the_gate_slots(entry):
    assert verdict(entry, file_of(PAST_GATE)) == NotPraxionOwn(Refusal.FOREIGN_BYTES)


@pytest.mark.parametrize(
    ("entry", "body"),
    [
        pytest.param(HOOK_POST_MERGE, GATE, id="the gate in the finalize slot"),
        pytest.param(HOOK_PRE_COMMIT, FINALIZE, id="the finalize hook in the gate slot"),
        pytest.param(HOOK_PRE_COMMIT, WRAPPER, id="a wrapper in the hooks directory"),
        pytest.param(WRAPPER_PRE_COMMIT, GATE, id="the gate in the wrapper's pre-commit"),
        pytest.param(
            Entry(Surface.PRAXION_HOOKS, "post-merge"), FINALIZE, id="a hook only hooks has"
        ),
    ],
)
def test_planned_bytes_count_only_in_the_slot_they_are_planned_for(entry, body):
    assert verdict(entry, file_of(body)) == NotPraxionOwn(Refusal.FOREIGN_BYTES)


def test_a_displaced_copy_is_refused_even_with_a_recorded_gate_digest():
    entry = Entry(Surface.HOOKS, "pre-commit.pre-praxion")
    assert verdict(entry, file_of(PAST_GATE)) == NotPraxionOwn(Refusal.DISPLACED_COPY)


# -- Look-alike merge-driver values ------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(f'"{ELSEWHERE}/hooks/praxion-run" {ARGS}', id="another project's runner"),
        pytest.param(f'"{HOOKS_DIR}/other-run" {ARGS}', id="another runner name"),
        pytest.param(f"{HOOKS_DIR}/praxion-run {ARGS}", id="an unquoted runner"),
        pytest.param(f'"{HOOKS_DIR}/praxion-run" {ARGS} --x', id="a runner with an extra argument"),
        pytest.param(f'"{HOOKS_DIR}/sub/praxion-run" {ARGS}', id="a runner below the directory"),
        pytest.param(f"python3 {ELSEWHERE}/scripts/{ARGS}", id="a root without the script"),
        pytest.param(f"python {PLUGIN_ROOT}/scripts/{ARGS}", id="another interpreter"),
        pytest.param(f"python3 {PLUGIN_ROOT}/{ARGS}", id="a root without the scripts directory"),
        pytest.param(
            f"python3 {PLUGIN_ROOT}/scripts/{ARGS} %P", id="a root with an extra argument"
        ),
        pytest.param(f"python3 ./scripts/{ARGS}", id="a dotted relative script"),
        pytest.param(f"python3 scripts/{ARGS} ", id="a trailing space"),
        pytest.param(f"{RELATIVE_SCRIPT}; true", id="a chained command"),
        pytest.param("", id="empty"),
    ],
)
def test_a_value_that_only_looks_like_a_praxion_driver_is_refused(value):
    assert verdict(MERGE_DRIVER, one(value)) == NotPraxionOwn(Refusal.VALUE_NOT_A_PRAXION_SHAPE)


def test_a_plugin_root_shape_needs_a_root_that_holds_the_script():
    without_root = recognisers(merge_script_roots=frozenset())
    assert judge(changed(MERGE_DRIVER, one(ROOT_SCRIPT)), without_root) == NotPraxionOwn(
        Refusal.VALUE_NOT_A_PRAXION_SHAPE
    )


def test_the_runner_shape_follows_this_projects_hook_directories():
    elsewhere = recognisers(hooks_dir=ELSEWHERE / "hooks")
    assert judge(changed(MERGE_DRIVER, one(RUNNER_IN_HOOKS)), elsewhere) == NotPraxionOwn(
        Refusal.VALUE_NOT_A_PRAXION_SHAPE
    )


def test_the_hooks_path_must_name_this_projects_wrapper_directory():
    elsewhere = recognisers(praxion_hooks_dir=ELSEWHERE / "praxion-hooks")
    assert judge(changed(HOOKS_PATH, one(str(WRAPPER_DIR))), elsewhere) == NotPraxionOwn(
        Refusal.VALUE_NOT_A_PRAXION_SHAPE
    )


# -- Whether a restore may run unattended -----------------------------------------------------

OWN = PraxionOwn(OwnKind.COMPOSED_HOOK)
NOT_OWN = NotPraxionOwn(Refusal.FOREIGN_BYTES)
AT_RETURN = StepReturn("15", "s15-a1", "implementer")


@pytest.mark.parametrize(
    ("authorised", "earlier", "eligibilities", "check_point", "expected"),
    [
        pytest.param(True, 0, (OWN,), AT_RETURN, True, id="the one case that runs"),
        pytest.param(
            True, 0, (OWN, PraxionOwn(OwnKind.RECORDED_GATE)), ShellCommit(), True, id="several"
        ),
        pytest.param(True, 0, (OWN,), Recheck(), True, id="a recheck"),
        pytest.param(False, 0, (OWN,), AT_RETURN, False, id="not authorised"),
        pytest.param(True, 1, (OWN,), AT_RETURN, False, id="a second disturbance"),
        pytest.param(True, 2, (OWN,), AT_RETURN, False, id="a third disturbance"),
        pytest.param(True, 0, (OWN,), Exit(), False, id="at the exit"),
        pytest.param(True, 0, (OWN, NOT_OWN), AT_RETURN, False, id="one change not Praxion's"),
        pytest.param(True, 0, (NOT_OWN,), AT_RETURN, False, id="no change Praxion's"),
        pytest.param(True, 0, (), AT_RETURN, False, id="no change at all"),
    ],
)
def test_a_restore_runs_unattended_only_when_every_condition_holds(
    authorised, earlier, eligibilities, check_point, expected
):
    assert restore_unattended(authorised, earlier, eligibilities, check_point) is expected


def test_a_restore_decision_reads_a_one_shot_iterable_once():
    assert restore_unattended(True, 0, iter((OWN, OWN)), AT_RETURN) is True


# -- The closed sets, the frozen value and the writer parity ------------------------------------


def test_the_closed_enums_hold_exactly_the_names_the_reports_use():
    assert {each.value for each in Refusal} == {
        "foreign-bytes",
        "removed",
        "displaced-copy",
        "other-key",
        "value-not-a-praxion-shape",
        "praxion-home",
        "claude-file",
        "unreadable",
    }
    assert {each.value for each in OwnKind} == {
        "composed-hook",
        "recorded-gate",
        "merge-driver-shape",
        "praxion-hooks-path",
    }


def test_recognisers_keep_the_bodies_they_were_built_with():
    source = {"pre-commit": (GATE,)}
    built = recognisers(planned_hooks=source)
    source["pre-commit"] = (b"changed",)
    assert built.planned_hooks["pre-commit"] == (GATE,)


def test_recognisers_refuse_a_write_to_their_planned_bodies():
    with pytest.raises(TypeError):
        recognisers().planned_praxion_hooks["x"] = ()  # type: ignore[index]


def test_the_names_the_judge_binds_to_are_the_writers_own():
    assert ss.GATE_FILENAME == _hook_files.GATE_FILENAME
    assert ss.RUNNER_NAME == _contract_machinery.SHIM_NAME
    assert ss.MERGE_DRIVER_KEY == _contract_machinery.MERGE_DRIVER_KEY.lower()
    assert ss.HOOKS_PATH_KEY == "core.hooksPath".lower()


def test_the_runner_shape_is_what_the_writer_writes_for_a_shim_in_this_hook_directory():
    written = _hook_files.merge_driver_value(HOOKS_DIR / ss.RUNNER_NAME)
    assert verdict(MERGE_DRIVER, one(written)) == PraxionOwn(OwnKind.MERGE_DRIVER_SHAPE)

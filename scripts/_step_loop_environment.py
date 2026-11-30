"""The step-loop driver's adapter to the shared-state library: the reference and the check points.

The driver watches the machine state every checkout shares (see `_shared_state.py`) at three
moments of a pipeline it drives, and this module is how it asks, so `_step_loop_record.py` and
`step_loop.py` gain calls and no comparison logic:

    ensure_reference(task)         the driver's first call: take the reference when none exists
    check_return(task, ...)        an agent returned, before anything is gated or judged
    check_commit(task, ...)        the gate passed, before the commit
    open_disturbance(task)         what `next` reads: the disturbance still waiting for a person

A check answers `Clean` or `Disturbed(report)`. A disturbance is logged as the `disturbance` event
and its full report is written to `DISTURBANCE_<n>.md` before the answer is returned, so the stop
that follows always has something to point at. The same disturbed state found again re-reports the
open disturbance instead of opening a new number; a different one takes the next.

The adapter only compares and logs: it never restores, and it never touches the machine. It takes
the pipeline's store, the lock and the reference from the library and adds no judgement of its
own. A store, log or machine it cannot read raises (`StoreError`, `CommonDirUnresolvedError`);
a check that cannot tell is never reported clean. A reference a clean exit closed is no longer
watched, so a check against one is `Clean`.

3.9-safe at runtime: `X | None` appears only in annotations.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Union

from _project_contract import load_contract
from _shared_state import Change, CheckPoint, StepCommit, StepReturn, TakenBy, compare, judge
from _shared_state_capture import capture
from _shared_state_log import DisturbanceFound, Lifecycle, LoggedChange, ReferenceFound
from _shared_state_report import DisturbanceReport, Report, ReportedChange, render_report
from _shared_state_restore import gather_recognisers
from _shared_state_store import NoReferenceError, PipelineStore, StoredReference, existing_stores
from shared_state import PLUGIN_ROOT, post_fingerprint, take_pipeline_reference


class EnvironmentTask(Protocol):
    """What the adapter reads of the driver's task: the pipeline's slug and the worktree that holds
    its `.ai-work/<slug>/`, which is also the checkout whose shared state is watched."""

    @property
    def slug(self) -> str: ...
    @property
    def work(self) -> Path: ...


@dataclass(frozen=True)
class Clean:
    """The shared state equals the reference."""


@dataclass(frozen=True)
class Disturbed:
    """The shared state differs: disturbance `number`, its report, and the stored full report."""

    number: int
    report: Report
    report_path: Path


Verdict = Union[Clean, Disturbed]  # noqa: UP007


@dataclass(frozen=True)
class OpenDisturbance:
    """A disturbance no one has resolved. `step` is null when it was found outside the loop."""

    number: int
    step: str | None
    report_path: Path


def ensure_reference(task: EnvironmentTask) -> str | None:
    """Take the pipeline's reference now when it holds none; the one-line notice, else `None`."""
    store = _store(task)
    if store.reference_path.exists():
        return None
    reference = take_pipeline_reference(task.work, store, TakenBy.DRIVER_FIRST_CALL)
    return (
        f"shared-state: {task.slug} held no reference, so one was taken now at the driver's "
        f"first call ({reference.taken_at}); changes made before it are not checked"
    )


def check_return(task: EnvironmentTask, step: str, request: str, agent: str) -> Verdict:
    """Compare when `agent` has returned for `request` of `step`, before its gate runs."""
    return _check(task, StepReturn(step, request, agent))


def check_commit(task: EnvironmentTask, step: str, request: str) -> Verdict:
    """Compare after the gate of `request` passed, before the driver commits it."""
    return _check(task, StepCommit(step, request))


def open_disturbance(task: EnvironmentTask) -> OpenDisturbance | None:
    """The disturbance still open in the pipeline, or `None` (no reference, a closed one, or none)."""
    store = _store(task)
    if not store.reference_path.exists():
        return None
    lifecycle = store.read_lifecycle()
    record = None if lifecycle.closed else lifecycle.open
    if record is None:
        return None
    return OpenDisturbance(
        record.number, _step_of(record.disturbance.check_point), store.report_path(record.number)
    )


def _store(task: EnvironmentTask) -> PipelineStore:
    return PipelineStore.for_task(task.work, task.slug)


def _step_of(check_point: CheckPoint) -> str | None:
    return check_point.step if isinstance(check_point, (StepReturn, StepCommit)) else None


def _check(task: EnvironmentTask, check_point: CheckPoint) -> Verdict:
    store = _store(task)
    if not store.reference_path.exists():  # the lock lives in the store a reference creates
        raise NoReferenceError(f"{task.slug} holds no reference")
    with store.locked():
        stored = store.read_reference()
        lifecycle = store.read_lifecycle()
        if lifecycle.closed:
            return Clean()
        reference = stored.reference
        current = capture(reference.snapshot.locations, existing_stores(reference))
        changes = compare(reference, current)
        if not changes:
            _close_open(store, lifecycle)
            return Clean()
        reported = _judged(stored, changes)
        return _report(store, stored, lifecycle, reported, check_point)


def _close_open(store: PipelineStore, lifecycle: Lifecycle) -> None:
    """A comparison that finds the state equal to the reference ends any open disturbance."""
    record = lifecycle.open
    if record is not None:
        store.append_event(ReferenceFound(record.number))


def _judged(stored: StoredReference, changes: tuple[Change, ...]) -> tuple[ReportedChange, ...]:
    recognisers = gather_recognisers(
        stored.reference.snapshot.locations,
        changes,
        blocks=load_contract(PLUGIN_ROOT).gate_blocks,
        plugin_root=PLUGIN_ROOT,
    )
    return tuple(ReportedChange(change, judge(change, recognisers)) for change in changes)


def _report(
    store: PipelineStore,
    stored: StoredReference,
    lifecycle: Lifecycle,
    reported: tuple[ReportedChange, ...],
    check_point: CheckPoint,
) -> Disturbed:
    fingerprint = post_fingerprint(item.change for item in reported)
    numbering = lifecycle.numbering(fingerprint)
    if not numbering.re_report:
        logged = tuple(
            LoggedChange(item.change.entry, item.change.kind, item.eligibility) for item in reported
        )
        lifecycle = store.append_event(
            DisturbanceFound(numbering.n, check_point, logged, fingerprint)
        )
    record = lifecycle.records[numbering.n - 1]
    report = render_report(
        DisturbanceReport(
            slug=store.slug,
            n=record.number,
            check_point=record.disturbance.check_point,
            changes=reported,
            reference_taken_at=stored.reference.taken_at,
            handling=record.status,
            authorised=lifecycle.authorised,
            earlier=lifecycle.records[: record.number - 1],
            store_dir=store.root,
        )
    )
    return Disturbed(record.number, report, store.write_report(record.number, report.full))

"""The disturbance report: what a refusal says, in a short form for hooks and a full one to store.

A comparison that finds a difference stops a pipeline with the cause `environment-disturbed`. The
user decides from the report alone, so it states where the difference was found, each changed entry
by surface, name and kind, when the reference was taken, per entry whether a restore may run
unattended and why not, whether a restore ran and where the reference's bytes are kept, and the
three choices (restore, accept as intended, investigate) with their commands in both spellings.

    render_report(DisturbanceReport) -> Report(short, full)

The short form is what a hook prints into a transcript: it lists at most `ENTRY_CAP_PER_SURFACE`
entries per surface, then a count, and names the stored full report. The full form lists every
entry and also each earlier disturbance with its entries. A second disturbance names the first and
how it was handled, and asks for a root-cause step; the short form names it by number only, so an
entry the user accepted earlier is not named again.

It never prints what a watched entry holds. An entry is named, never shown: no digest, link target
or fingerprint, and a configuration value only for Praxion's own two keys, which arrive as explicit
values on the entry state. A credential in the userinfo of a key's subsection name is masked.

Pure and stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`. The store that writes the full
report and the command that prints the short one are elsewhere.
"""

from __future__ import annotations

import enum
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from _shared_state import (
    HOOKS_PATH_KEY,
    MERGE_DRIVER_KEY,
    Absent,
    AgentReturn,
    Change,
    CheckPoint,
    Eligibility,
    Entry,
    EntryState,
    Exit,
    PraxionOwn,
    Recheck,
    Refusal,
    ShellCommit,
    StepCommit,
    StepReturn,
    Surface,
    Unreadable,
    Values,
    _unreachable,
    restore_unattended,
)
from _shared_state_log import (
    Accepted,
    Cleared,
    Open,
    Record,
    Restored,
    RestoreFailed,
    Status,
    Superseded,
)

CAUSE = "environment-disturbed"
ENTRY_CAP_PER_SURFACE = 8
MANAGED_COMMAND = "shared_state.py"
CHECKOUT_COMMAND = "python3 scripts/shared_state.py"

# The only configuration keys whose values a report may show: the two Praxion itself writes.
_PRAXION_KEYS = frozenset({MERGE_DRIVER_KEY, HOOKS_PATH_KEY})
_USERINFO = re.compile(r"(://)[^/@\s]+@")
_REASON_LIMIT = 200

_REFUSAL_TEXT: Mapping[Refusal, str] = {
    Refusal.FOREIGN_BYTES: "its bytes are not ones Praxion writes in that slot, or it is not executable",
    Refusal.REMOVED: "it was removed, and a removal is never a Praxion write",
    Refusal.DISPLACED_COPY: "it is a copy an installer set aside, which Praxion never rewrites",
    Refusal.OTHER_KEY: "it is not one of Praxion's two configuration keys",
    Refusal.VALUE_NOT_A_PRAXION_SHAPE: "its value is not one Praxion writes in this project",
    Refusal.PRAXION_HOME: "the Praxion home is never restored unattended",
    Refusal.CLAUDE_FILE: "a file of the Claude directory is never restored unattended",
    Refusal.UNREADABLE: "the check could not read it",
}


@dataclass(frozen=True)
class ReportedChange:
    change: Change
    eligibility: Eligibility


@dataclass(frozen=True)
class DisturbanceReport:
    """Everything a report states, gathered once by the caller.

    `earlier` holds the records of disturbances 1 to n-1 in order, whatever became of each;
    `handling` is what became of this one; `store_dir` is `.ai-work/<slug>/shared-state/`.
    """

    slug: str
    n: int
    check_point: CheckPoint
    changes: tuple[ReportedChange, ...]
    reference_taken_at: str
    handling: Status
    authorised: bool
    earlier: tuple[Record, ...]
    store_dir: Path

    def __post_init__(self) -> None:
        if not self.changes:
            raise ValueError("a disturbance report names at least one changed entry")
        if tuple(record.number for record in self.earlier) != tuple(range(1, self.n)):
            raise ValueError(f"disturbance {self.n} follows records 1 to {self.n - 1}")


@dataclass(frozen=True)
class Report:
    short: str
    full: str


class Form(enum.Enum):
    SHORT = "short"
    FULL = "full"


def render_report(report: DisturbanceReport) -> Report:
    return Report(short=_render(report, Form.SHORT), full=_render(report, Form.FULL))


def _render(report: DisturbanceReport, form: Form) -> str:
    sections = (
        _headline(report),
        _changes(report, form),
        _handling(report),
        _earlier(report, form),
        _choices(report),
        _pointer(report, form),
    )
    return "\n\n".join(section for section in sections if section) + "\n"


def _headline(report: DisturbanceReport) -> str:
    return "\n".join(
        (
            f"{CAUSE}: the machine state shared by every checkout changed (disturbance {report.n}).",
            f"Found at: {describe_check_point(report.check_point)}.",
            f"The reference was taken at {report.reference_taken_at}.",
        )
    )


def describe_check_point(check_point: CheckPoint) -> str:
    if isinstance(check_point, StepReturn):
        return (
            f"step {check_point.step}, when the {check_point.agent} agent returned, "
            "before its gate ran"
        )
    if isinstance(check_point, StepCommit):
        return (
            f"step {check_point.step}, at its commit, after its gate passed; "
            "the difference appeared during the gate's run"
        )
    if isinstance(check_point, ShellCommit):
        return "a commit made through the shell"
    if isinstance(check_point, AgentReturn):
        return f"the return of the {check_point.agent} agent, outside the step loop"
    if isinstance(check_point, Exit):
        return "the pipeline's exit, before the merge; the per-step checks missed this difference"
    if isinstance(check_point, Recheck):
        return "a comparison run by hand"
    _unreachable(check_point)


# --- the changed entries -----------------------------------------------------------------------


def _changes(report: DisturbanceReport, form: Form) -> str:
    cap = ENTRY_CAP_PER_SURFACE if form is Form.SHORT else None
    lines = [f"Changed entries ({len(report.changes)}):"]
    for surface in Surface:
        group = [item for item in report.changes if item.change.entry.surface is surface]
        if not group:
            continue
        shown = group if cap is None else group[:cap]
        lines.append(f"{surface.value} ({len(group)}):")
        for item in shown:
            lines.extend(_entry_lines(item))
        if len(shown) < len(group):
            lines.append(
                f"  ... and {len(group) - len(shown)} more under {surface.value}; "
                "the full report lists them"
            )
    return "\n".join(lines)


def _entry_lines(item: ReportedChange) -> list[str]:
    change = item.change
    lines = [
        f"  - {visible_name(change.entry)}: {change.kind.value}. "
        f"{_eligibility_text(item.eligibility)}"
    ]
    values = _praxion_key_values(change)
    if values is not None:
        lines.append(f"      {values}")
    if isinstance(change.after, Unreadable):
        lines.append(f"      could not read it: {_one_line(change.after.reason)}")
    return lines


def visible_name(entry: Entry) -> str:
    """The entry's label with any userinfo of a key's subsection (`url.<base>.insteadof`) masked."""
    return _USERINFO.sub(r"\1***@", entry.label)


def _eligibility_text(eligibility: Eligibility) -> str:
    if isinstance(eligibility, PraxionOwn):
        return f"May be restored unattended (Praxion's own: {eligibility.kind.value})."
    return (
        f"Not restorable unattended: {eligibility.reason.value}, "
        f"{_REFUSAL_TEXT[eligibility.reason]}."
    )


def _praxion_key_values(change: Change) -> Optional[str]:  # noqa: UP045
    """The values of one of Praxion's two keys, the only configuration values a report shows."""
    entry = change.entry
    if entry.surface is not Surface.GIT_CONFIG or entry.name not in _PRAXION_KEYS:
        return None
    return f"reference value: {_values_text(change.before)}; now: {_values_text(change.after)}"


def _values_text(state: EntryState) -> str:
    if isinstance(state, Values) and state.values is not None:
        return json.dumps(list(state.values))
    return "absent" if isinstance(state, Absent) else "not kept"


def _one_line(text: str) -> str:
    return " ".join(text.split())[:_REASON_LIMIT]


# --- what became of it, and of earlier ones ----------------------------------------------------


def _handling(report: DisturbanceReport) -> str:
    lines = [
        f"Restore: {_describe_status(report.handling)}",
        f"The reference's bytes are kept in {report.store_dir} (the hook files and one copy of the "
        "git configuration file, under blobs/; the Praxion home and the Claude directory are "
        "kept as fingerprints only, so a change there cannot be restored).",
    ]
    if isinstance(report.handling, Open):
        reasons = _why_not_unattended(report)
        if reasons:
            lines.insert(1, "No restore may run unattended here: " + "; ".join(reasons) + ".")
    return "\n".join(lines)


def _describe_status(status: Status, form: Form = Form.FULL) -> str:
    if isinstance(status, Open):
        return "no restore ran; the disturbance is open."
    if isinstance(status, Restored):
        return f"a restore ran ({status.mode.value}) and the machine now equals the reference."
    if isinstance(status, RestoreFailed):
        return (
            f"a restore ran and did not take ({_one_line(status.reason)}); "
            "the disturbance is still open."
        )
    if isinstance(status, Accepted):
        if form is Form.SHORT:
            return "no restore ran; the change was accepted as intended."
        entries = ", ".join(visible_name(entry) for entry in status.entries)
        return f"no restore ran; the change was accepted as intended for {entries}."
    if isinstance(status, Cleared):
        return "no restore ran; the machine was found equal to the reference again."
    if isinstance(status, Superseded):
        return "no restore ran; a later, different disturbance took its place."
    _unreachable(status)


def _why_not_unattended(report: DisturbanceReport) -> list[str]:
    eligibilities = [item.eligibility for item in report.changes]
    if restore_unattended(
        report.authorised, len(report.earlier), eligibilities, report.check_point
    ):
        return []
    reasons = []
    if not report.authorised:
        reasons.append("the user did not authorise unattended restores at intake")
    if report.earlier:
        reasons.append("an earlier disturbance was found in this pipeline")
    if isinstance(report.check_point, Exit):
        reasons.append("the exit never restores, because a restore there would hide the miss")
    if not all(isinstance(each, PraxionOwn) for each in eligibilities):
        reasons.append("not every changed entry is Praxion's own")
    return reasons


def _earlier(report: DisturbanceReport, form: Form) -> str:
    if not report.earlier:
        return ""
    lines = [
        f"This is disturbance {report.n}; {len(report.earlier)} came before it in this pipeline."
    ]
    for record in report.earlier:
        lines.append(f"Disturbance {record.number}: {_describe_status(record.status, form)}")
        if form is Form.FULL:
            lines.extend(_earlier_detail(record))
    lines.append(
        "A second disturbance means the first fix did not stop its writer. Add a root-cause "
        "step to the plan that finds what writes to this state before the pipeline goes on; "
        "restoring again only repeats it."
    )
    return "\n".join(lines)


def _earlier_detail(record: Record) -> list[str]:
    disturbance = record.disturbance
    lines = [f"  found at: {describe_check_point(disturbance.check_point)}"]
    lines.extend(
        f"  - {visible_name(each.entry)}: {each.kind.value}" for each in disturbance.changes
    )
    return lines


# --- the choices -------------------------------------------------------------------------------


def _choices(report: DisturbanceReport) -> str:
    return "\n".join(
        (
            "Choose one:",
            *_choice(
                "restore: put the reference back, byte for byte "
                "(the git common directory's hooks and configuration only)",
                f"restore {report.slug}",
            ),
            *_choice(
                "accept as intended: make the current state the reference for these entries",
                f"accept {report.slug}",
            ),
            *_choice(
                "investigate: look at what changed, fix it by hand if needed, then compare again",
                f"check {report.slug}",
            ),
        )
    )


def _choice(description: str, arguments: str) -> tuple[str, str, str]:
    return (
        f"  {description}",
        f"      {MANAGED_COMMAND} {arguments}    (in a managed project)",
        f"      {CHECKOUT_COMMAND} {arguments}    (in the Praxion checkout)",
    )


def _pointer(report: DisturbanceReport, form: Form) -> str:
    path = report.store_dir / f"DISTURBANCE_{report.n}.md"
    if form is Form.SHORT:
        return f"Full report, every entry and every earlier disturbance: {path}"
    return f"This report is stored at {path}."

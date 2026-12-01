"""The pipeline's append-only event log, and the disturbance lifecycle read off it.

A pipeline keeps one line per event: the reference taken, the restore authorised, a disturbance
found, a restore that ran or did not take, a change accepted, the reference found again, the exit
checked. Nothing else is stored. Whether a disturbance is still open, how many there have been
and whether the reference is closed are all derived by `fold`, so no flag can drift from the log
it summarises.

    Event      = ReferenceTaken | Authorised | DisturbanceFound | RestoreRan | RestoreDidNotTake
               | ChangeAccepted | ReferenceFound | ExitChecked
    Status     = Open | Restored | Accepted | Cleared | RestoreFailed | Superseded

A line never holds a watched entry's contents: a change is logged as the entry, the kind of change
and whether it is Praxion's own, so the log is as safe to print as the report. `render_event` and
`parse_event` read each other back, and a line whose version is not 1 is refused rather than
guessed at. A key added later is optional under that version (`RestoreRan.at`, the restore's
time): a line without it still reads, and an event without it renders without it. `fold` refuses a log no run could have written (an event for a disturbance that is not
open, a number out of sequence, anything after a clean exit), so a damaged log never reads as a
state.

Pure and stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`. The store that appends the lines
and the code that reads the machine are elsewhere.
"""

from __future__ import annotations

import enum
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, fields, replace
from typing import Any, NoReturn, Optional, Union

from _shared_state import (
    AgentReturn,
    ChangeKind,
    CheckPoint,
    Eligibility,
    Entry,
    Exit,
    NotPraxionOwn,
    OwnKind,
    PraxionOwn,
    Recheck,
    Refusal,
    ShellCommit,
    StepCommit,
    StepReturn,
    Surface,
    TakenBy,
)

LOG_VERSION = 1


class LogError(ValueError):
    """A line or a log that no writer of this module could have produced."""


class RestoreMode(enum.Enum):
    UNATTENDED = "unattended"
    ATTENDED = "attended"


class ExitOutcome(enum.Enum):
    CLEAN = "clean"
    STOPPED = "stopped"


@dataclass(frozen=True)
class LoggedChange:
    """One changed entry as the log keeps it: what changed and whether it is Praxion's own."""

    entry: Entry
    kind: ChangeKind
    eligibility: Eligibility


@dataclass(frozen=True)
class ReferenceTaken:
    taken_at: str
    taken_by: TakenBy


@dataclass(frozen=True)
class Authorised:
    pass


@dataclass(frozen=True)
class DisturbanceFound:
    """A comparison found a difference. `post_fingerprint` identifies the disturbed state, so the
    same state found again is one disturbance and a different state is the next."""

    n: int
    check_point: CheckPoint
    changes: tuple[LoggedChange, ...]
    post_fingerprint: str

    def __post_init__(self) -> None:
        _require_number(self.n)
        if not self.changes:
            raise LogError("a disturbance names at least one changed entry")


@dataclass(frozen=True)
class RestoreRan:
    """A restore ran and the machine then equalled the reference."""

    n: int
    mode: RestoreMode
    reference_fp: str
    disturbed_fp: str
    at: Optional[str] = None  # noqa: UP045  (UTC time of the restore; a log from before it has none)

    def __post_init__(self) -> None:
        _require_number(self.n)


@dataclass(frozen=True)
class RestoreDidNotTake:
    n: int
    reason: str

    def __post_init__(self) -> None:
        _require_number(self.n)


@dataclass(frozen=True)
class ChangeAccepted:
    """The user took the disturbed state of `entries` as the new reference."""

    n: int
    entries: tuple[Entry, ...]

    def __post_init__(self) -> None:
        _require_number(self.n)
        if not self.entries:
            raise LogError("an acceptance names at least one entry")


@dataclass(frozen=True)
class ReferenceFound:
    """A later comparison found the machine equal to the reference: fixed by hand."""

    n: int

    def __post_init__(self) -> None:
        _require_number(self.n)


@dataclass(frozen=True)
class ExitChecked:
    """The exit comparison. `missed` are the differences no open disturbance covered."""

    outcome: ExitOutcome
    missed: tuple[Entry, ...]

    def __post_init__(self) -> None:
        if self.outcome is ExitOutcome.CLEAN and self.missed:
            raise LogError("a clean exit missed nothing")


# `Union`, not `X | Y`: a runtime alias in that form needs Python 3.10 (`scripts/**` targets 3.9+).
Event = Union[  # noqa: UP007
    ReferenceTaken,
    Authorised,
    DisturbanceFound,
    RestoreRan,
    RestoreDidNotTake,
    ChangeAccepted,
    ReferenceFound,
    ExitChecked,
]


def _require_number(n: int) -> None:
    if type(n) is not int or n < 1:
        raise LogError(f"a disturbance number counts from 1, not {n!r}")


# --- the wire: one JSON object per line ------------------------------------------------------

_EVENT_NAMES: Mapping[type, str] = {
    ReferenceTaken: "reference-taken",
    Authorised: "authorised",
    DisturbanceFound: "disturbance",
    RestoreRan: "restored",
    RestoreDidNotTake: "restore-failed",
    ChangeAccepted: "accepted",
    ReferenceFound: "cleared",
    ExitChecked: "exit",
}
_EVENT_CLASSES: Mapping[str, type] = {name: cls for cls, name in _EVENT_NAMES.items()}

_CHECK_POINT_NAMES: Mapping[type, str] = {
    StepReturn: "step-return",
    StepCommit: "step-commit",
    ShellCommit: "shell-commit",
    AgentReturn: "agent-return",
    Exit: "exit",
    Recheck: "recheck",
}
_CHECK_POINT_CLASSES: Mapping[str, type] = {name: cls for cls, name in _CHECK_POINT_NAMES.items()}

_OWN_PREFIX = "own:"
_NOT_OWN_PREFIX = "not-own:"


@dataclass(frozen=True)
class _Codec:
    encode: Callable[[Any], Any]
    decode: Callable[[Any], Any]


def _decode_text(value: Any) -> str:
    if not isinstance(value, str):
        raise LogError(f"expected text, got {value!r}")
    return value


def _decode_count(value: Any) -> int:
    if type(value) is not int or value < 1:
        raise LogError(f"expected a number from 1, got {value!r}")
    return value


def _enum_codec(kind: type[enum.Enum]) -> _Codec:
    def decode(value: Any) -> enum.Enum:
        try:
            return kind(value)
        except ValueError as error:
            raise LogError(f"{value!r} is not a {kind.__name__}") from error

    return _Codec(lambda member: member.value, decode)


def _list_codec(item: _Codec) -> _Codec:
    def decode(value: Any) -> tuple[Any, ...]:
        if not isinstance(value, list):
            raise LogError(f"expected a list, got {value!r}")
        return tuple(item.decode(each) for each in value)

    return _Codec(lambda items: [item.encode(each) for each in items], decode)


def _mapping(value: Any, keys: Iterable[str]) -> dict[str, Any]:
    """`value` as an object holding exactly `keys`: a missing or an extra key is refused."""
    expected = set(keys)
    if not isinstance(value, dict) or set(value) != expected:
        raise LogError(f"expected an object with exactly {sorted(expected)}, got {value!r}")
    return value


def _decode_entry(value: Any) -> Entry:
    surface, separator, name = _decode_text(value).partition(":")
    if not separator or not name:
        raise LogError(f"{value!r} is not a surface:name label")
    return Entry(_enum_codec(Surface).decode(surface), name)


def _encode_eligibility(eligibility: Eligibility) -> str:
    if isinstance(eligibility, PraxionOwn):
        return _OWN_PREFIX + eligibility.kind.value
    return _NOT_OWN_PREFIX + eligibility.reason.value


def _decode_eligibility(value: Any) -> Eligibility:
    text = _decode_text(value)
    if text.startswith(_OWN_PREFIX):
        return PraxionOwn(_enum_codec(OwnKind).decode(text[len(_OWN_PREFIX) :]))
    if text.startswith(_NOT_OWN_PREFIX):
        return NotPraxionOwn(_enum_codec(Refusal).decode(text[len(_NOT_OWN_PREFIX) :]))
    raise LogError(f"{value!r} is not an eligibility")


def _decode_change(value: Any) -> LoggedChange:
    body = _mapping(value, ("entry", "kind", "eligibility"))
    return LoggedChange(
        _decode_entry(body["entry"]),
        _enum_codec(ChangeKind).decode(body["kind"]),
        _decode_eligibility(body["eligibility"]),
    )


def _encode_change(change: LoggedChange) -> dict[str, str]:
    return {
        "entry": change.entry.label,
        "kind": change.kind.value,
        "eligibility": _encode_eligibility(change.eligibility),
    }


def check_point_name(check_point: CheckPoint) -> str:
    """The name the log gives a check point's kind, for the lines that report it."""
    return _CHECK_POINT_NAMES[type(check_point)]


def _encode_check_point(check_point: CheckPoint) -> dict[str, str]:
    named = {f.name: getattr(check_point, f.name) for f in fields(check_point)}
    return {"at": _CHECK_POINT_NAMES[type(check_point)], **named}


def _decode_check_point(value: Any) -> CheckPoint:
    at = value.get("at") if isinstance(value, dict) else None
    cls = _CHECK_POINT_CLASSES.get(at) if isinstance(at, str) else None
    if cls is None:
        raise LogError(f"{at!r} is not a check point")
    body = _mapping(value, ("at", *(f.name for f in fields(cls))))
    return cls(**{name: _decode_text(text) for name, text in body.items() if name != "at"})


def _field_codecs() -> Mapping[str, _Codec]:
    """One codec per field name: a name means the same thing in every event that carries it.

    Built per call, not once at import: a codec built at import is constructed outside the
    mutation sensor's active mutant, so a defect in a factory would go unmeasured."""
    text = _Codec(lambda value: value, _decode_text)
    entry = _Codec(lambda value: value.label, _decode_entry)
    return {
        "n": _Codec(lambda n: n, _decode_count),
        "taken_at": text,
        "taken_by": _enum_codec(TakenBy),
        "check_point": _Codec(_encode_check_point, _decode_check_point),
        "changes": _list_codec(_Codec(_encode_change, _decode_change)),
        "post_fingerprint": text,
        "mode": _enum_codec(RestoreMode),
        "at": text,
        "reference_fp": text,
        "disturbed_fp": text,
        "reason": text,
        "entries": _list_codec(entry),
        "outcome": _enum_codec(ExitOutcome),
        "missed": _list_codec(entry),
    }


def render_event(event: Event) -> str:
    """The event as one line of JSON, without its newline."""
    line: dict[str, Any] = {"v": LOG_VERSION, "event": _EVENT_NAMES[type(event)]}
    codecs = _field_codecs()
    for each in fields(event):
        value = getattr(event, each.name)
        if (
            value is None
        ):  # an optional key left unset is not written, so an old line stays as it was
            continue
        line[each.name] = codecs[each.name].encode(value)
    return json.dumps(line, separators=(",", ":"))


def parse_event(line: str) -> Event:
    """One line back as the event it renders from; anything else is a `LogError`."""
    try:
        raw = json.loads(line)
    except ValueError as error:
        raise LogError(f"not JSON: {error}") from error
    if not isinstance(raw, dict):
        raise LogError("a log line is a JSON object")
    version = raw.get("v")
    if type(version) is not int or version != LOG_VERSION:
        raise LogError(f"log version {version!r} is not {LOG_VERSION}")
    name = raw.get("event")
    cls = _EVENT_CLASSES.get(name) if isinstance(name, str) else None
    if cls is None:
        raise LogError(f"{name!r} is not an event")
    required = [each.name for each in fields(cls) if each.default is not None]
    optional = [each.name for each in fields(cls) if each.default is None and each.name in raw]
    body = _mapping(raw, ("v", "event", *required, *optional))
    try:
        codecs = _field_codecs()
        values = {each: codecs[each].decode(body[each]) for each in (*required, *optional)}
    except LogError as error:
        raise LogError(f"{name} event: {error}") from error
    return cls(**values)


def parse_log(text: str) -> tuple[Event, ...]:
    """Every event of a log file's text, in order; blank lines are skipped."""
    events = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            events.append(parse_event(line))
        except LogError as error:
            raise LogError(f"line {number}: {error}") from error
    return tuple(events)


# --- the lifecycle: a pure fold over the events ----------------------------------------------


@dataclass(frozen=True)
class Open:
    pass


@dataclass(frozen=True)
class Restored:
    mode: RestoreMode
    reference_fp: str
    disturbed_fp: str
    at: Optional[str] = None  # noqa: UP045


@dataclass(frozen=True)
class Accepted:
    entries: tuple[Entry, ...]


@dataclass(frozen=True)
class Cleared:
    pass


@dataclass(frozen=True)
class RestoreFailed:
    """A restore ran and did not take: the disturbance is still open."""

    reason: str


@dataclass(frozen=True)
class Superseded:
    """A different disturbed state was found while this one was open, and took the next number."""


Status = Union[Open, Restored, Accepted, Cleared, RestoreFailed, Superseded]  # noqa: UP007


@dataclass(frozen=True)
class Record:
    number: int
    disturbance: DisturbanceFound
    status: Status

    @property
    def is_open(self) -> bool:
        return isinstance(self.status, (Open, RestoreFailed))


@dataclass(frozen=True)
class Numbering:
    """The number a disturbance found now carries, and whether it is one already reported."""

    n: int
    re_report: bool

    @property
    def earlier_disturbances(self) -> int:
        """How many disturbances came before this one, accepted ones included."""
        return self.n - 1


@dataclass(frozen=True)
class Counts:
    """What the calibration entry records: how the check behaved over the pipeline."""

    disturbances: int
    unattended_restores: int
    attended_restores: int
    false_stops: int


@dataclass(frozen=True)
class Lifecycle:
    """Everything the log says, derived. At most one disturbance is open, always the latest."""

    reference: Optional[ReferenceTaken] = None  # noqa: UP045
    authorised: bool = False
    records: tuple[Record, ...] = ()
    last_exit: Optional[ExitChecked] = None  # noqa: UP045

    @property
    def open(self) -> Optional[Record]:  # noqa: UP045
        if self.records and self.records[-1].is_open:
            return self.records[-1]
        return None

    @property
    def closed(self) -> bool:
        """A clean exit closes the reference; a stopped one leaves it active."""
        return self.last_exit is not None and self.last_exit.outcome is ExitOutcome.CLEAN

    def numbering(self, post_fingerprint: str) -> Numbering:
        """The same post-image as the open disturbance re-reports it; any other opens the next."""
        open_record = self.open
        if open_record is not None and open_record.disturbance.post_fingerprint == post_fingerprint:
            return Numbering(open_record.number, re_report=True)
        return Numbering(len(self.records) + 1, re_report=False)

    @property
    def counts(self) -> Counts:
        statuses = [record.status for record in self.records]
        restores = [status.mode for status in statuses if isinstance(status, Restored)]
        return Counts(
            disturbances=len(statuses),
            unattended_restores=restores.count(RestoreMode.UNATTENDED),
            attended_restores=restores.count(RestoreMode.ATTENDED),
            false_stops=sum(isinstance(status, Accepted) for status in statuses),
        )


def fold(events: Iterable[Event]) -> Lifecycle:
    """The lifecycle a log tells; a log no run could have written is a `LogError`."""
    lifecycle = Lifecycle()
    for event in events:
        lifecycle = _apply(lifecycle, event)
    return lifecycle


def _apply(lifecycle: Lifecycle, event: Event) -> Lifecycle:
    if lifecycle.closed:
        raise LogError(f"{_EVENT_NAMES[type(event)]} event after a clean exit")
    if isinstance(event, ReferenceTaken):
        if lifecycle.reference is not None:
            raise LogError("the reference was taken twice")
        return replace(lifecycle, reference=event)
    if isinstance(event, Authorised):
        return replace(lifecycle, authorised=True)
    if lifecycle.reference is None:
        raise LogError(f"{_EVENT_NAMES[type(event)]} event before the reference was taken")
    if isinstance(event, ExitChecked):
        return replace(lifecycle, last_exit=event)
    if isinstance(event, DisturbanceFound):
        return _apply_disturbance(lifecycle, event)
    return _apply_resolution(lifecycle, event)


def _apply_disturbance(lifecycle: Lifecycle, event: DisturbanceFound) -> Lifecycle:
    numbering = lifecycle.numbering(event.post_fingerprint)
    if event.n != numbering.n:
        raise LogError(f"disturbance {event.n} found where {numbering.n} was due")
    if numbering.re_report:
        return lifecycle
    earlier = _supersede_open(lifecycle.records)
    return replace(lifecycle, records=(*earlier, Record(event.n, event, Open())))


def _supersede_open(records: tuple[Record, ...]) -> tuple[Record, ...]:
    if records and records[-1].is_open:
        return (*records[:-1], replace(records[-1], status=Superseded()))
    return records


def _apply_resolution(
    lifecycle: Lifecycle,
    event: Union[RestoreRan, RestoreDidNotTake, ChangeAccepted, ReferenceFound],  # noqa: UP007
) -> Lifecycle:
    open_record = lifecycle.open
    if open_record is None or open_record.number != event.n:
        raise LogError(f"{_EVENT_NAMES[type(event)]} event for disturbance {event.n}, not open")
    resolved = replace(open_record, status=_resolved(open_record, event))
    return replace(lifecycle, records=(*lifecycle.records[:-1], resolved))


def _resolved(
    record: Record,
    event: Union[RestoreRan, RestoreDidNotTake, ChangeAccepted, ReferenceFound],  # noqa: UP007
) -> Status:
    if isinstance(event, RestoreRan):
        return Restored(event.mode, event.reference_fp, event.disturbed_fp, event.at)
    if isinstance(event, RestoreDidNotTake):
        return RestoreFailed(event.reason)
    if isinstance(event, ChangeAccepted):
        changed = {change.entry for change in record.disturbance.changes}
        if not set(event.entries) <= changed:
            raise LogError(f"accepted entries outside disturbance {record.number}")
        return Accepted(event.entries)
    if isinstance(event, ReferenceFound):
        return Cleared()
    _unreachable(event)


def _unreachable(value: NoReturn) -> NoReturn:
    """Closes an exhaustive `isinstance` chain; `typing.assert_never` is 3.11+, and this module
    keeps its 3.9 runtime floor."""
    raise AssertionError(f"unhandled case: {value!r}")

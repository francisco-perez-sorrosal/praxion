"""Each surface of a project, classified into its state: the compute step between the snapshot and
the plan.

`classify(snapshot, answers, contract, renders)` takes the rows the answers call for and judges
each one by its policy, from nothing but its arguments:

- a file, a fenced block, a declared region or a JSON setting follows the baseline rule. With L the live digest,
  B the stamp's baseline and R the current render: `L == R` is ok; `L == B != R` is stale, the
  user never touched Praxion's old version; `L != B` with `B == R` is modified and kept, since
  Praxion has nothing new to offer over the user's text; `L != B != R` is modified and pending.
  The decision is derived here every time, never stored. With no baseline a match to a past
  render is stale. Any other text is the user's, modified and pending, when a legacy or newer
  stamp says Praxion set the project up without recording baselines; it is foreign under a
  current stamp, which records a baseline for everything Praxion writes, and under no stamp,
  and waits on the person's decision: a keep is recorded as a baseline, so from then on it reads
  as modified and kept until Praxion's own text changes again;
- a seeded workflow that runs a reusable workflow of the Praxion hub is judged by the commit its
  one `uses:` line pins: behind the contract's, it is stale; a file whose line is not one Praxion
  can move (a foreign hub, a branch or tag, a path in the repository, several pinned lines) is
  foreign, reported and never written. A seed the project's own policy declines, while it is
  missing, gets no state;
- a seeded record file is judged by its presence: once it exists it is the project's, unless it
  is byte for byte a template an earlier release seeded, which nobody has written in since and
  which reads as stale. A ledger read by its declared region reads stale the same way while it
  is still such a template whole; once rows are added only its region is Praxion's;
- lines and JSON entries are judged by set inclusion: every required element present and no
  retired one left; an element Praxion never shipped is ignored, so these never read as edited;
- hooks, git settings and links are judged by their markers in this clone;
- a surface another installer owns, or one on a remote service, gets no state here: its owner
  reports it.

`unchecked` comes only from a reading that failed; nothing here guesses past one.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import NoReturn, Union

from _contract_machinery import SHIM_NAME
from _hook_slots import LinkVerdict, judge_link
from _project_answers import Answers
from _project_contract import Contract
from _project_snapshot import (
    ConfigValue,
    Content,
    Declined,
    Elements,
    HookSlotReading,
    LinkTarget,
    Missing,
    Occupied,
    ProjectSnapshot,
    Reading,
    RegionAbsent,
    SlotKind,
    Unreadable,
    WrapperChain,
)
from _project_stamp import Ahead, LegacyStamp, Stamp, StampReading
from _project_surface import (
    Absent,
    CreateIfAbsent,
    Decision,
    EnsureLines,
    External,
    Foreign,
    GitConfig,
    HookBlock,
    HookSlot,
    JsonEntries,
    JsonSetting,
    Link,
    ManagedBlock,
    ManagedHeader,
    Modified,
    Ok,
    Remote,
    Seed,
    Stale,
    SurfaceSpec,
    SurfaceState,
    Unchecked,
)

NOT_PRAXIONS = "Praxion has no record of writing it"
FOREIGN_HOOK = "a hook Praxion did not install"
UNUSABLE_SLOT = "the hook slot holds a directory or a link that leads nowhere"
# The person's own file where Praxion writes one: it waits on their keep or take, and a recorded
# keep is a baseline, which turns it into a kept edit.
_HELD = Foreign(NOT_PRAXIONS, Decision.PENDING)


@dataclass(frozen=True)
class Render:
    """What the installed plugin writes for one surface, in the form the snapshot reads the live
    surface in: the digest of the file, the block body, the declared region or the hook, or the
    value of a git setting. `past` holds the same for what earlier releases wrote; a ledger's
    region never changed between releases, so its `past` holds instead the file digests of the
    earlier templates that differ from today's."""

    current: str
    past: frozenset[str] = frozenset()


@dataclass(frozen=True)
class PresenceOnly:
    """A surface whose render holds a value filled in per project, so no render can match it:
    only whether it is there is judged."""


Expected = Union[Render, PresenceOnly]  # noqa: UP007 -- runtime value, 3.9 floor


def classify(
    snapshot: ProjectSnapshot,
    answers: Answers,
    contract: Contract,
    renders: Mapping[str, Expected],
) -> Mapping[str, SurfaceState]:
    """The state of every row `answers` call for, keyed by surface id. `renders` holds an entry
    for each row judged against a render: files, blocks, regions, hook slots and git settings."""
    rows = contract.select(answers, snapshot.profile)
    evidence = _Evidence.of(snapshot.stamp)
    states = ((spec.id, _classify_row(spec, snapshot, evidence, renders)) for spec in rows)
    return MappingProxyType(
        {surface_id: state for surface_id, state in states if state is not None}
    )


@dataclass(frozen=True)
class _Evidence:
    """What the stamp says about who wrote a surface: its baselines, and the state of a present
    surface that matches no render and has no baseline."""

    baselines: Mapping[str, str]
    unbaselined: SurfaceState

    @classmethod
    def of(cls, stamp: StampReading | None) -> _Evidence:
        if isinstance(stamp, Stamp):
            baselines = {
                surface_id: record.baseline for surface_id, record in stamp.surfaces.items()
            }
            # A current stamp records a baseline for everything Praxion writes, so a surface it
            # holds none for was written by someone else.
            return cls(baselines, _HELD)
        if isinstance(stamp, (LegacyStamp, Ahead)):
            # Praxion set the project up but left no baseline this reader can use: the text may
            # be the user's edit, so it is never replaced without asking.
            return cls({}, Modified(Decision.PENDING))
        return cls({}, _HELD)


def _classify_row(
    spec: SurfaceSpec,
    snapshot: ProjectSnapshot,
    evidence: _Evidence,
    renders: Mapping[str, Expected],
) -> SurfaceState | None:
    policy = spec.policy
    if isinstance(policy, Seed):
        return _seed(policy, snapshot.surfaces[spec.id], renders.get(spec.id))
    if isinstance(policy, EnsureLines):
        return _by_inclusion(snapshot.surfaces[spec.id], policy.lines, policy.retired)
    if isinstance(policy, JsonEntries):
        return _by_inclusion(snapshot.surfaces[spec.id], policy.entries, policy.retired_elements)
    if isinstance(policy, ManagedHeader) and _is_past_template(
        snapshot.surfaces[spec.id], _render(renders, spec)
    ):
        return Stale()
    if isinstance(policy, (CreateIfAbsent, ManagedBlock, ManagedHeader, JsonSetting)):
        return _by_baseline_reading(
            spec, snapshot.surfaces[spec.id], evidence, _render(renders, spec)
        )
    if isinstance(policy, HookSlot):
        return _hook_slot(
            snapshot.hooks.slots[policy.name],
            _full_render(renders, spec),
            chainable=policy.name != SHIM_NAME,
        )
    if isinstance(policy, HookBlock):
        return _hook_block(snapshot.hooks.slots[policy.slot], policy.capability_block)
    if isinstance(policy, GitConfig):
        return _git_setting(snapshot.surfaces[spec.id], _full_render(renders, spec))
    if isinstance(policy, Link):
        return _link(snapshot.surfaces[spec.id], policy.target)
    if isinstance(policy, (External, Remote)):
        return None
    _unreachable(policy)


def _render(renders: Mapping[str, Expected], spec: SurfaceSpec) -> Expected:
    try:
        return renders[spec.id]
    except KeyError:
        raise ValueError(f"no render was given for surface {spec.id}") from None


def _full_render(renders: Mapping[str, Expected], spec: SurfaceSpec) -> Render:
    # A hook or a git setting holds no per-project value, so it is always judged against bytes.
    expected = _render(renders, spec)
    if isinstance(expected, PresenceOnly):
        raise ValueError(f"surface {spec.id} is judged against a render, not by presence")
    return expected


# --- The baseline rule: files, blocks and declared regions -------------------------------------


def _by_baseline_reading(
    spec: SurfaceSpec, reading: Reading, evidence: _Evidence, expected: Expected
) -> SurfaceState:
    if isinstance(reading, RegionAbsent) and isinstance(spec.policy, (ManagedBlock, JsonSetting)):
        return Absent()  # the shared file is there and the block or the key is not
    if isinstance(reading, (Content, RegionAbsent)):
        # A declared region gone from a file that is there is a change to it, judged like any.
        live = reading.digest if isinstance(reading, Content) else None
        return _by_baseline(live, evidence.baselines.get(spec.id), expected, evidence.unbaselined)
    return _without_content(reading)


def _by_baseline(
    live: str | None, baseline: str | None, expected: Expected, unbaselined: SurfaceState
) -> SurfaceState:
    """`live` is `None` when the file is there without the region the row declares."""
    if isinstance(expected, PresenceOnly):
        return Absent() if live is None else Ok()
    if live == expected.current:
        return Ok()
    if baseline is None:
        return Stale() if live in expected.past else unbaselined
    if live == baseline:
        return Stale()
    return Modified(Decision.KEPT if baseline == expected.current else Decision.PENDING)


# --- Presence and set inclusion: records, lines and entries ------------------------------------


def _is_past_template(reading: Reading, expected: Expected) -> bool:
    # A ledger nobody has written in since an earlier release seeded it is that release's text,
    # whole: its `past` holds those templates' file digests, the current template's left out.
    return (
        isinstance(reading, Content)
        and isinstance(expected, Render)
        and reading.file_digest in expected.past
    )


def _seed(policy: Seed, reading: Reading, expected: Expected | None) -> SurfaceState | None:
    if isinstance(reading, Declined):
        return None  # the project's own policy declines the file, so there is nothing to judge
    if policy.pin is not None:
        return _pinned(reading, expected)
    return _seeded(reading, expected)


def _pinned(reading: Reading, expected: Expected | None) -> SurfaceState:
    """A seeded workflow is Praxion's to move only at the hub commit its one `uses:` line pins:
    behind the contract's commit it is stale; any other file is reported as it is."""
    if not isinstance(reading, Content):
        return _without_content(reading)
    current = isinstance(expected, Render) and reading.digest == expected.current
    return Ok() if current else Stale()


def _seeded(reading: Reading, expected: Expected | None) -> SurfaceState:
    # An untouched copy of an old template is Praxion's text, not the project's.
    if (
        isinstance(reading, Content)
        and isinstance(expected, Render)
        and reading.digest in expected.past
        and reading.digest != expected.current
    ):
        return Stale()
    return _by_presence(reading)


def _by_presence(reading: Reading) -> SurfaceState:
    # Whatever holds a record file's path is the project's; only an empty path is Praxion's work.
    return Absent() if isinstance(reading, Missing) else Ok()


def _by_inclusion(
    reading: Reading, required: tuple[str, ...], retired: tuple[str, ...]
) -> SurfaceState:
    if not isinstance(reading, Elements):
        return _without_content(reading)
    complete = reading.present.issuperset(required) and reading.present.isdisjoint(retired)
    return Ok() if complete else Stale()


# --- Markers in this clone: hooks, git settings and links --------------------------------------


def _hook_slot(slot: HookSlotReading, expected: Render, *, chainable: bool) -> SurfaceState:
    """`chainable` is false for the run-time shim: git never runs it, so there is no hook to run
    first behind it, and an occupant that is not Praxion's shim is the person's to move."""
    if slot.kind is SlotKind.ABSENT:
        return Absent()
    # A link is judged by the one judgement the writer applies to it, before anything else about
    # the slot: where it leads, not what the file at its end holds, says whose it is.
    if _link_verdict(slot) is LinkVerdict.REPAIR:
        return Stale()
    if slot.kind is SlotKind.OTHER:
        return Foreign(UNUSABLE_SLOT, chainable=chainable)
    # A composed hook is Praxion's current text when its base is: each capability block is judged by
    # its own row, so the chosen capabilities never make the slot read as behind.
    if expected.current in (slot.digest, slot.base_digest):
        return Ok()
    if slot.wrapper is not None:
        # The chaining wrapper is Praxion's file whatever hook it chains to, so the user's hook
        # beside it never makes the slot foreign; the writer refreshes a wrapper that is behind.
        return Ok() if slot.wrapper is WrapperChain.INTACT else Stale()
    return (
        Stale() if _is_praxions_hook(slot, expected) else Foreign(FOREIGN_HOOK, chainable=chainable)
    )


def _link_verdict(slot: HookSlotReading) -> LinkVerdict | None:
    """The verdict on a slot that is a link, `None` for one that is not. A link that leads
    nowhere reads as `OTHER` and still names its target."""
    if slot.symlink_target is None:
        return None
    return judge_link(slot.symlink_target)


def _is_praxions_hook(slot: HookSlotReading, expected: Render) -> bool:
    """A hook an earlier release wrote: its exact bytes, or a composed hook's marked blocks."""
    return slot.digest in expected.past or bool(slot.blocks)


def _hook_block(slot: HookSlotReading, block: str) -> SurfaceState:
    # A slot that is no file holds no block; the slot's own row says what becomes of the occupant.
    return Ok() if block in slot.blocks else Absent()


def _git_setting(reading: Reading, expected: Render) -> SurfaceState:
    if not isinstance(reading, ConfigValue):
        return _without_content(reading)
    if reading.value is None:
        return Absent()
    if reading.value == expected.current:
        return Ok()
    # The keys Praxion sets name a driver only Praxion defines, so another value is one an
    # earlier release wrote: until the shim, each pinned a versioned plugin path.
    return Stale()


def _link(reading: Reading, target: str) -> SurfaceState:
    if not isinstance(reading, LinkTarget):
        return _without_content(reading)
    return Ok() if reading.target == target else Foreign(f"a link to {reading.target}")


# --- Readings that carry no content -------------------------------------------------------------


def _without_content(reading: Reading) -> SurfaceState:
    if isinstance(reading, Missing):
        return Absent()
    if isinstance(reading, Occupied):
        return Foreign(reading.evidence)
    if isinstance(reading, Unreadable):
        return Unchecked(reading.reason)
    raise AssertionError(f"a reading this row's policy never produces: {reading!r}")


def _unreachable(value: NoReturn) -> NoReturn:
    """Closes an exhaustive `isinstance` chain; `typing.assert_never` is 3.11+."""
    raise AssertionError(f"unhandled case: {value!r}")

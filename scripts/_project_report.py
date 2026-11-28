"""What the views of `praxion-project` are built from: the rows of a status or plan report, the
counts beside them and the closing lines of a run that wrote.

Every function here is pure. The command line (`_project_cli`) reads the world and hands the
values in; nothing in this module reads a file, a clock or the environment.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from _project_answers import Answers
from _project_contract import Contract
from _project_plan import STAMP_SURFACE_ID, Action, ActionVerb, surface_path
from _project_render import (
    SEPARATOR,
    AnswersSource,
    ExternalRow,
    StatusRow,
    Style,
    SurfaceRow,
    capability_values,
    join_blocks,
    plural,
)
from _project_render_plan import (
    CAPABILITY_SUMMARIES,
    NewCapability,
    PlanReport,
    PlanRow,
    plan_listing,
)
from _project_snapshot import ProjectSnapshot
from _project_stamp import STAMP_PATH
from _project_surface import (
    PROJECT,
    Capability,
    Condition,
    Decision,
    EnsureLines,
    External,
    GitConfig,
    JsonEntries,
    JsonSetting,
    Klass,
    ManagedBlock,
    Modified,
    Ok,
    Policy,
    Scope,
    SurfaceSpec,
    SurfaceState,
    _version_key,
)

NOTHING_STAGED = "Nothing was committed or staged. Review: git status"

STAMP_ROW = SurfaceRow(
    STAMP_SURFACE_ID, STAMP_PATH, "", Capability.CORE, Scope.COMMITTED, Klass.RECORD
)

# What a real run calls each verb it performed; a verb not listed is said by its own name.
_DONE_WORDS: Mapping[ActionVerb, str] = {
    ActionVerb.ADD: "added",
    ActionVerb.UPDATE: "updated",
    ActionVerb.CHAIN: "chained",
    ActionVerb.TAKE: "replaced",
    ActionVerb.KEEP: "kept",
    ActionVerb.REMOVE: "removed",
}

# --- The closing lines of a run that wrote ---------------------------------------------------


def performed_text(
    report: PlanReport,
    changes: Sequence[Action],
    pending: Sequence[Action],
    style: Style,
    *,
    local_only: bool,
) -> str:
    """The defaults line, the listing `plan` prints, then the trailer of a run that wrote."""
    blocks: list[list[str]] = []
    if report.project.answers_source is AnswersSource.DEFAULTS:
        blocks.append([named_defaults(report.answers)])
    blocks.extend(plan_listing(report, style))
    if changes:
        blocks.append([done_line(changes, local_only=local_only)])
    elif not pending:
        blocks.append([f"Up to date: nothing to change (contract {report.current})."])
    if pending:
        decisions = plural(len(pending), "decision")
        first = plan_diff(report, pending[0])
        blocks.append([f"{decisions} pending: {first}, then --take or --keep"])
    return join_blocks(blocks)


def plan_diff(report: PlanReport, action: Action) -> str:
    return f"{report.tool} plan --diff {action.path}"


def named_defaults(answers: Answers) -> str:
    chosen = ", ".join(capability_values(answers.capabilities))
    return (
        "No answers were recorded here, so this repository's defaults are used and recorded: "
        f"{answers.mode.value}{SEPARATOR}{answers.placement.value}{SEPARATOR}capabilities {chosen}"
    )


def done_line(changes: Sequence[Action], *, local_only: bool) -> str:
    verbs = [verb for verb in ActionVerb if any(action.verb is verb for action in changes)]
    counts = [
        f"{sum(action.verb is verb for action in changes)} {_DONE_WORDS.get(verb, verb.value)}"
        for verb in verbs
    ]
    ending = "No committed file changed." if local_only else NOTHING_STAGED
    return f"Done: {SEPARATOR.join(counts)}. {ending}"


# --- The rows and counts of a report ---------------------------------------------------------


def status_rows(
    contract: Contract, snapshot: ProjectSnapshot, states: Mapping[str, SurfaceState]
) -> tuple[StatusRow, ...]:
    return tuple(
        StatusRow(surface_row(spec, surface_path(spec, snapshot)), states[spec.id], spec.changed_in)
        for spec in contract.surfaces
        if spec.id in states
    )


def external_rows(
    contract: Contract, answers: Answers, snapshot: ProjectSnapshot
) -> tuple[ExternalRow, ...]:
    """The surfaces other installers own that `answers` select for `snapshot`'s project, their
    commands naming its root."""
    root = str(snapshot.root)
    return tuple(
        ExternalRow(spec.id, spec.capability, *_commands(spec.policy, root))
        for spec in contract.select(answers, snapshot.profile)
        if isinstance(spec.policy, External)
    )


def _commands(policy: External, root: str) -> tuple[str, str | None, str | None]:
    """The installer, the check and the uninstaller, each naming `root`."""

    def naming_root(command: str | None) -> str | None:
        return None if command is None else command.replace(PROJECT, root)

    return (
        policy.installer.replace(PROJECT, root),
        naming_root(policy.check),
        naming_root(policy.uninstaller),
    )


def plan_rows(contract: Contract, actions: Sequence[Action]) -> tuple[PlanRow, ...]:
    specs = {spec.id: spec for spec in contract.surfaces}
    return tuple(
        PlanRow(
            STAMP_ROW
            if action.surface_id == STAMP_SURFACE_ID
            else surface_row(specs[action.surface_id], action.path),
            action.verb,
        )
        for action in actions
    )


def kept_rows(
    contract: Contract,
    snapshot: ProjectSnapshot,
    actions: Sequence[Action],
    states: Mapping[str, SurfaceState],
) -> tuple[PlanRow, ...]:
    """The surfaces the user changed that Praxion has nothing new to say about: no action, but
    a run says it left them be."""
    acted = {action.surface_id for action in actions}
    return tuple(
        PlanRow(surface_row(spec, surface_path(spec, snapshot)), ActionVerb.KEEP, True)
        for spec in contract.surfaces
        if spec.id not in acted and _is_settled_keep(states.get(spec.id))
    )


def count_current(
    contract: Contract, states: Mapping[str, SurfaceState], *, local_only: bool
) -> int:
    scopes = {spec.id: spec.scope for spec in contract.surfaces}
    return sum(
        isinstance(state, Ok) and (not local_only or scopes[surface_id] is Scope.LOCAL)
        for surface_id, state in states.items()
    )


def new_capabilities(
    contract: Contract, recorded: str | None, answers: Answers
) -> tuple[NewCapability, ...]:
    """Capabilities the project has not selected that the contract added after `recorded`, the
    contract version of its own setup (none when it has no record of one)."""
    if recorded is None:
        return ()
    first_seen: dict[Capability, str] = {}
    # A row applied while its capability is absent (an opt-out) is nothing choosing it would add.
    for spec in (spec for spec in contract.surfaces if spec.when is Condition.CHOSEN):
        known = first_seen.get(spec.capability, spec.since)
        first_seen[spec.capability] = min(known, spec.since, key=_version_key)
    return tuple(
        NewCapability(capability.value, since, CAPABILITY_SUMMARIES[capability])
        for capability, since in first_seen.items()
        if capability is not Capability.CORE
        and capability not in answers.capabilities
        and _version_key(since) > _version_key(recorded)
    )


def _is_settled_keep(state: SurfaceState | None) -> bool:
    return isinstance(state, Modified) and state.decision is Decision.KEPT


def surface_row(spec: SurfaceSpec, path: str) -> SurfaceRow:
    policy = spec.policy
    if isinstance(policy, GitConfig):
        # A setting lives in a file Praxion does not own, the clone's own config. Naming the key
        # in the path keeps the row from reading as a file that can be rewritten or deleted whole.
        return SurfaceRow(
            spec.id, f"{path}#{policy.key}", "", spec.capability, spec.scope, spec.klass
        )
    return SurfaceRow(spec.id, path, _label(policy), spec.capability, spec.scope, spec.klass)


def _label(policy: Policy) -> str:
    """What qualifies a shared file's row: the block, the lines or the entries Praxion owns in it."""
    if isinstance(policy, ManagedBlock):
        return f'"{policy.fence_id.removeprefix("## ")}" block'
    if isinstance(policy, EnsureLines):
        return f'"{policy.block_id}" lines'
    if isinstance(policy, JsonEntries):
        return f"{policy.pointer.rsplit('/', 1)[-1]} entries"
    if isinstance(policy, JsonSetting):
        return f'"{policy.pointer.rsplit("/", 1)[-1]}" setting'
    return ""

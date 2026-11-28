"""The answers of a project Praxion set up before stamps recorded any, read from its surfaces.

A legacy record (a v1 stamp, or a v0 record directory with no stamp) says Praxion set the project
up and, at most, when and with which release; it holds no answers and no baselines. Both halves
are recovered from evidence, never guessed:

- the answers are the ones the project's surfaces imply (`implied_answers`): hackathon mode when
  its instruction-file block is there, sidecar placement unless `.ai-state/` is an ordinary
  directory, and every optional capability one of whose surfaces is there, over the defaults a
  first setup preselects from the same repository. A release that offered no such capability left
  no surface for it, so an absent surface is no evidence that the project declined one;
- each surface is then judged against what Praxion's releases wrote, by the classifier under the
  legacy evidence: a match to the current render is ok, to a past render stale, to neither the
  user's edit, pending. The past renders come from the instruction-file block history and the
  contract history (`_project_renders`): each record file's earlier whole templates, so a copy
  still byte-equal to one reads stale and is replaced, while one with rows added below its header
  is judged by the header region alone; and each commit-gate hook an onboarding left, so Praxion's
  own old hook is replaced rather than chained. The first apply then writes a baseline for each
  surface it leaves current.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from _contract_blocks import row_id
from _project_answers import ALWAYS_PRESELECTED, Answers, default_capabilities
from _project_contract import Contract
from _project_snapshot import Content, Elements, ProjectSnapshot
from _project_surface import Capability, HookBlock, Mode, Placement, SurfaceSpec
from _state_repo import Dangling, InRepo, NotYetLinked, SidecarOwned
from _state_repo import Foreign as ForeignShadow

HACKATHON_BLOCK = row_id("hackathon-mode")

# Every release put state outside the repository only as a sidecar, so any state placement but an
# ordinary directory is sidecar evidence: a linked worktree before its own `link` belongs to a
# sidecar-owned project, a dangling shadow is a mount awaiting its heal, and a shadow resolving
# into a sidecar not recognised as this project's still says the state was moved out of the repo.
# Implying in-repo for any of them would answer the opposite of what the surface shows.
PLACEMENT_OF_STATE = {
    InRepo: Placement.IN_REPO,
    SidecarOwned: Placement.SIDECAR,
    NotYetLinked: Placement.SIDECAR,
    Dangling: Placement.SIDECAR,
    ForeignShadow: Placement.SIDECAR,
}


def implied_answers(snapshot: ProjectSnapshot, contract: Contract) -> Answers:
    """The answers `snapshot`'s surfaces imply. Only a project with no recorded answers has the
    repository signals the defaults derive from, so any other snapshot is refused."""
    if snapshot.signals is None:
        raise ValueError("the project records its answers; nothing is implied over them")
    placement = _placement(snapshot)
    mode = _mode(snapshot, placement)
    capabilities = default_capabilities(mode, snapshot.signals)
    if mode is Mode.FULL:
        capabilities |= _capabilities_present(snapshot, contract)
    return Answers(mode, placement, capabilities)


def _placement(snapshot: ProjectSnapshot) -> Placement:
    return PLACEMENT_OF_STATE[type(snapshot.placement)]


def _mode(snapshot: ProjectSnapshot, placement: Placement) -> Mode:
    # No release set up hackathon mode in a sidecar, so a hackathon block there was copied in by
    # hand and the placement, which is where the state really lives, decides.
    has_block = isinstance(snapshot.surfaces.get(HACKATHON_BLOCK), Content)
    return Mode.HACKATHON if has_block and placement is Placement.IN_REPO else Mode.FULL


def _capabilities_present(snapshot: ProjectSnapshot, contract: Contract) -> frozenset[Capability]:
    return frozenset(
        spec.capability
        for spec in contract.surfaces
        if spec.capability not in ALWAYS_PRESELECTED and _is_present(spec, snapshot)
    )


def _is_present(spec: SurfaceSpec, snapshot: ProjectSnapshot) -> bool:
    policy = spec.policy
    if isinstance(policy, HookBlock):
        slot = snapshot.hooks.slots.get(policy.slot)
        return slot is not None and policy.capability_block in slot.blocks
    reading = snapshot.surfaces.get(spec.id)
    if isinstance(reading, Elements):
        return bool(reading.present)
    return isinstance(reading, Content)

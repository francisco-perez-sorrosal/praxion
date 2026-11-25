"""The answers a project is set up with: its mode, its placement and its capabilities.

`Answers` holds the three judgment choices; `Answers.parse(flags, recorded)` decides them from
the options a person gave and what the project already recorded. A recorded answer wins over
silence, a given one overrides it within two limits: placement is chosen once, at the first
setup, and mode moves only from hackathon to full (the promotion), never back. A promotion adds
to the recorded capabilities those a first full setup would preselect from the project's signals. A project never
set up has no recorded answers; its capabilities come from `default_capabilities`, the one
derivation the onboarding skill preselects from as well.

`--profile` names the capability set `--with` and `--without` then adjust (`CapabilityPreset`):
`minimal` is core alone, `all` is every capability the mode offers, and `standard` is what the
project already has: the defaults at a first setup, the recorded set afterwards.

Hackathon mode with sidecar placement is the one illegal pair, kept from the onboarding gate
this module replaces. Construction refuses it, so no `Answers` value can hold it.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import ClassVar, TypeVar

from _exit_contract import EXIT_REFUSED, EXIT_USAGE, ContractError
from _project_surface import Capability, Mode, Placement

# The ids `--with` and `--without` accept, in the order every message lists them; core is
# always on, so naming it is as unknown as naming nothing.
SELECTABLE_CAPABILITIES: tuple[Capability, ...] = tuple(
    capability for capability in Capability if capability is not Capability.CORE
)
ILLEGAL_PAIRS: frozenset[tuple[Mode, Placement]] = frozenset({(Mode.HACKATHON, Placement.SIDECAR)})
DEFAULT_MODE = Mode.FULL
DEFAULT_PLACEMENT = Placement.IN_REPO


@dataclass(frozen=True)
class AnswerFlags:
    """The answer options exactly as given: `None` or empty when absent. Each `--with` and
    `--without` value may hold several comma-separated ids."""

    mode: str | None = None
    placement: str | None = None
    with_capabilities: tuple[str, ...] = ()
    without_capabilities: tuple[str, ...] = ()
    profile: str | None = None


class CapabilityPreset(enum.Enum):
    """The named capability sets of `--profile`; `STANDARD` is the default."""

    MINIMAL = "minimal"
    STANDARD = "standard"
    ALL = "all"


@dataclass(frozen=True)
class DetectedSignals:
    """What a repository never set up shows about itself, read once at its first setup."""

    new_project: bool  # an empty directory or a repository with no files yet
    stack_detected: bool  # a language stack the quality baseline can configure
    architecture_documented: bool  # `.ai-state/DESIGN.md` or `docs/architecture.md` exists
    ml_signals: bool  # ML training code, an ML framework dependency or an ML `program.md`
    obsidian_available: bool  # the `claude` CLI and the `obsidian@obsidian-skills` plugin


@dataclass(frozen=True)
class NotSetUp:
    """A project with no recorded answers, and the signals its defaults derive from."""

    signals: DetectedSignals


@dataclass(frozen=True)
class Answers:
    mode: Mode
    placement: Placement
    capabilities: frozenset[Capability]

    def __post_init__(self) -> None:
        if not all(isinstance(capability, Capability) for capability in self.capabilities):
            raise ValueError(f"capabilities must be Capability values, got {self.capabilities!r}")
        if Capability.CORE not in self.capabilities:
            raise ValueError("capabilities must include core, which is always on")
        _refuse_illegal_pair(self.mode, self.placement)

    @classmethod
    def parse(
        cls,
        flags: AnswerFlags,
        recorded: Answers | NotSetUp,
        *,
        signals: DetectedSignals | None = None,
    ) -> Answers:
        """The answers to act on: `flags` over `recorded`, or over the defaults when the
        project is not set up. `signals` are what a recorded hackathon project shows about
        itself now; a promotion preselects from them as a first full setup would."""
        asked_mode = _parse_choice("--mode", flags.mode, Mode)
        asked_placement = _parse_choice("--placement", flags.placement, Placement)
        preset = _parse_choice("--profile", flags.profile, CapabilityPreset)
        added = _parse_capabilities(flags.with_capabilities)
        removed = _parse_capabilities(flags.without_capabilities)
        if asked_mode is not None and asked_placement is not None:
            # A usage error outranks a refusal: the options are wrong before the record is read.
            _refuse_illegal_pair(asked_mode, asked_placement)
        if isinstance(recorded, NotSetUp):
            mode = asked_mode or DEFAULT_MODE
            placement = asked_placement or DEFAULT_PLACEMENT
            standard = default_capabilities(mode, recorded.signals)
        else:
            mode = _keep_or_promote(recorded.mode, asked_mode)
            placement = _keep_placement(recorded.placement, asked_placement)
            standard = _standard_after(recorded, mode, signals)
        base = _preset_capabilities(preset, mode, standard)
        return cls(mode, placement, (base | added) - removed)


def default_capabilities(mode: Mode, signals: DetectedSignals) -> frozenset[Capability]:
    """The capabilities a first setup preselects. Hackathon mode offers no optional one; ci
    (it needs repository secrets set by hand) and aac are never preselected."""
    if mode is Mode.HACKATHON:
        return ALWAYS_PRESELECTED
    detected = {capability for capability, is_on in _DETECTED.items() if is_on(signals)}
    return ALWAYS_PRESELECTED | detected


def _standard_after(
    recorded: Answers, mode: Mode, signals: DetectedSignals | None
) -> frozenset[Capability]:
    """What `standard` is on a recorded project: what it has, and at a promotion also what a
    first full setup of it would preselect, so it ends as a fresh full setup would while
    nothing it chose is dropped."""
    promoted = recorded.mode is Mode.HACKATHON and mode is Mode.FULL
    if not promoted or signals is None:
        return recorded.capabilities
    return recorded.capabilities | default_capabilities(mode, signals)


def _preset_capabilities(
    preset: CapabilityPreset | None, mode: Mode, standard: frozenset[Capability]
) -> frozenset[Capability]:
    if preset is CapabilityPreset.MINIMAL:
        return frozenset({Capability.CORE})
    if preset is CapabilityPreset.ALL:
        # Hackathon mode offers no optional capability, so every one it allows is the always-on set.
        return ALWAYS_PRESELECTED if mode is Mode.HACKATHON else frozenset(Capability)
    return standard


ALWAYS_PRESELECTED: frozenset[Capability] = frozenset({Capability.CORE, Capability.OBSERVABILITY})

# Full mode's preselection rule for each capability that depends on the repository.
_DETECTED: Mapping[Capability, Callable[[DetectedSignals], bool]] = {
    Capability.ARCH: lambda signals: not signals.architecture_documented,
    Capability.QUALITY: lambda signals: signals.stack_detected,
    Capability.TESTS: lambda signals: signals.new_project,
    Capability.ML: lambda signals: signals.ml_signals,
    Capability.OBSIDIAN: lambda signals: signals.obsidian_available,
}


# --- Refusals ------------------------------------------------------------------------------


class AnswersError(ContractError):
    """Answers that cannot be acted on. `code` is the error's wire name and `cause` its
    message without the verb, which the caller prefixes; `fixes` are commands to offer."""

    def __init__(self, code: str, cause: str, *fixes: str) -> None:
        super().__init__(cause)
        self.code = code
        self.cause = cause
        self.fixes = fixes


class InvalidAnswers(AnswersError):  # noqa: N818 - named for what the answers are, as `UsageError`
    status: ClassVar[int] = EXIT_USAGE


class AnswersRefused(AnswersError):  # noqa: N818 - a refusal to act, as `Refused`
    """Understood and declined: acting on these answers would undo the project's setup."""

    status: ClassVar[int] = EXIT_REFUSED


# --- Legality -----------------------------------------------------------------------------


def _refuse_illegal_pair(mode: Mode, placement: Placement) -> None:
    if (mode, placement) in ILLEGAL_PAIRS:
        raise InvalidAnswers(
            "illegal-combination",
            f"--mode {mode.value} cannot be used with --placement {placement.value}.",
        )


# --- Recorded answers ----------------------------------------------------------------------

# Moving the record between the repository and a sidecar is its own operation, owned by the
# sidecar command; the key is the placement the person asked for.
_PLACEMENT_MOVE: Mapping[Placement, str] = {
    Placement.SIDECAR: "praxion-sidecar absorb",
    Placement.IN_REPO: "praxion-sidecar publish",
}


def _keep_or_promote(recorded: Mode, asked: Mode | None) -> Mode:
    if asked is None or asked is recorded:
        return recorded
    if recorded is Mode.HACKATHON:
        return asked  # the promotion
    raise AnswersRefused(
        "mode-change",
        f"this project is in {recorded.value} mode; "
        f"--mode {asked.value} would turn it back into a {asked.value} project.",
        f"keep {recorded.value} mode (omit --mode), or remove Praxion and onboard again in "
        f"{asked.value} mode: praxion-project remove",
    )


def _keep_placement(recorded: Placement, asked: Placement | None) -> Placement:
    if asked is None or asked is recorded:
        return recorded
    raise AnswersRefused(
        "placement-change",
        f"this project's placement is {recorded.value}; "
        f"--placement {asked.value} would move its record.",
        _PLACEMENT_MOVE[asked],
    )


# --- Parsing the options -------------------------------------------------------------------


_Choice = TypeVar("_Choice", bound=enum.Enum)


def _parse_choice(option: str, value: str | None, kind: type[_Choice]) -> _Choice | None:
    if value is None:
        return None
    try:
        return kind(value)
    except ValueError:
        known = " or ".join(member.value for member in kind)
        raise InvalidAnswers("usage", f"{option} must be {known} (got '{value}').") from None


def _parse_capabilities(values: tuple[str, ...]) -> frozenset[Capability]:
    by_id = {capability.value: capability for capability in SELECTABLE_CAPABILITIES}
    named = [name.strip() for value in values for name in value.split(",")]
    unknown = next((name for name in named if name not in by_id), None)
    if unknown is not None:
        known = ", ".join(capability.value for capability in SELECTABLE_CAPABILITIES)
        raise InvalidAnswers(
            "unknown-capability", f"unknown capability '{unknown}'. Known: {known}."
        )
    return frozenset(by_id[name] for name in named)

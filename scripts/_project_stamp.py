"""The project's stamp: Praxion's committed record of what it last brought the project to.

`parse_stamp` reads the stamp file into one of three readings. A `Stamp` is the current shape
(schema 2): the contract version the project was brought current with, the profile, the record
of the first onboarding, the answers, and one baseline per committed surface, the bytes Praxion
last reconciled that surface against. A `LegacyStamp` is a project set up before stamps carried
baselines: a stamp with no `schema` key (v1), or a record directory with no stamp at all (v0);
either is behind, whatever its version says, because it has no baselines. `Ahead` is a stamp a
newer Praxion wrote, a higher `schema` or a newer contract than the reader's, which nothing
here may change. `render_stamp` writes a `Stamp` back.

How the shape evolves without a flag day: `schema` and `contract` keep their meaning in every
future schema, so any reader can tell a newer stamp is ahead before it reads anything else, and
keys a reader does not know, at the top level or on a surface, are kept and written back. The
stamp holds no timestamp of a run and no stored decision, so re-running on a current project
renders the same bytes.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import enum
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any, Union

from _exit_contract import EnvironmentProblem
from _project_answers import Answers, AnswersError

# One form and order for versions, shared with the surface table's `since` and `changed_in`.
from _project_surface import (
    _VERSION,
    Capability,
    Mode,
    Placement,
    Scope,
    SurfaceSpec,
    _version_key,
)

STAMP_PATH = ".ai-state/.praxion-onboard.json"
STAMP_SCHEMA = 2
PLUGIN = "praxion"


class Profile(enum.Enum):
    MANAGED = "managed"
    PLUGIN_SOURCE = "plugin-source"


@dataclass(frozen=True)
class FirstOnboarding:
    """When the project was first onboarded, and by which release; `None` when not known."""

    version: str | None
    at: str | None

    def __post_init__(self) -> None:
        if self.version is not None:
            _version_key(self.version)
        if self.at is not None and not _ISO_8601_INSTANT.fullmatch(self.at):
            raise ValueError(f"first onboarding time must be ISO-8601, got {self.at!r}")


NOT_RECORDED = FirstOnboarding(version=None, at=None)


@dataclass(frozen=True)
class SurfaceRecord:
    """A committed surface's baseline (a sha256), and its keys this reader does not know, each
    held as the JSON text of its value."""

    baseline: str
    unknown_keys: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not _SHA256.fullmatch(self.baseline):
            raise ValueError(f"baseline must be a sha256 hex digest, got {self.baseline!r}")
        _freeze_unknown(self, _SURFACE_KEYS)


@dataclass(frozen=True)
class Stamp:
    """The current stamp. `surfaces` maps a committed surface id to its record; an id is
    checked against the contract's scopes where it enters, in `parse_stamp` and
    `with_baseline`."""

    contract: str
    profile: Profile
    first: FirstOnboarding
    answers: Answers
    surfaces: Mapping[str, SurfaceRecord] = field(default_factory=dict)
    unknown_keys: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _version_key(self.contract)
        _require_type("profile", self.profile, Profile)
        _require_type("first", self.first, FirstOnboarding)
        _require_type("answers", self.answers, Answers)
        if not all(isinstance(record, SurfaceRecord) for record in self.surfaces.values()):
            raise TypeError("every surface entry must be a SurfaceRecord")
        object.__setattr__(self, "surfaces", MappingProxyType(dict(self.surfaces)))
        _freeze_unknown(self, _STAMP_KEYS)

    def with_baseline(self, surface: SurfaceSpec, baseline: str) -> Stamp:
        """This stamp with `surface`'s baseline set, keeping that surface's unknown keys. Only
        a committed surface has one: a local surface's ownership is read from its markers in
        each clone, so a committed claim about it would be wrong in every other clone."""
        _require_committed(surface.id, surface.scope)
        previous = self.surfaces.get(surface.id)
        record = SurfaceRecord(baseline, previous.unknown_keys if previous else {})
        return replace(self, surfaces={**self.surfaces, surface.id: record})


@dataclass(frozen=True)
class LegacyStamp:
    """A project set up before stamps carried baselines: a v1 stamp, whose first onboarding is
    the version and time it recorded in a readable form, or a v0 record with no stamp,
    `LegacyStamp(NOT_RECORDED)`. Always behind."""

    first: FirstOnboarding


@dataclass(frozen=True)
class Ahead:
    """A stamp a newer Praxion wrote; `contract` is the one it records."""

    contract: str


StampReading = Union[Stamp, LegacyStamp, Ahead]  # noqa: UP007 -- runtime value, 3.9 floor


class StampUnreadable(EnvironmentProblem):
    """The stamp file cannot be read as a stamp; `cause` says what is wrong with it."""

    code = "record-unreadable"
    fixes = (
        f"git checkout -- {STAMP_PATH}",
        "delete it; apply re-detects ownership from the files",
    )

    def __init__(self, cause: str) -> None:
        super().__init__(cause)
        self.cause = cause


def parse_stamp(
    text: str, contract_surfaces: Iterable[SurfaceSpec], current_contract: str
) -> StampReading:
    """Read the stamp file's `text` against the reader's contract: its surfaces (current and
    retired, so a stamp from an older contract still reads) and its version."""
    _version_key(current_contract)
    try:
        document = _decode(text)
        if _SCHEMA not in document:
            return LegacyStamp(_legacy_first(document))
        schema = _schema(document)
        contract = _text(document, _CONTRACT)
        is_newer_contract = _version_key(contract) > _version_key(current_contract)
        if schema > STAMP_SCHEMA or is_newer_contract:
            return Ahead(contract)
        return _parse_current(document, contract, contract_surfaces)
    except (ValueError, TypeError, AnswersError) as error:
        raise StampUnreadable(str(error)) from error


def render_stamp(stamp: Stamp) -> bytes:
    """The stamp file's bytes. Keys are sorted at every level, so two plugin releases that
    hold the same content, known keys and unknown alike, write the same bytes."""
    document = {
        **_thaw(stamp.unknown_keys),
        _SCHEMA: STAMP_SCHEMA,
        _CONTRACT: stamp.contract,
        "plugin": PLUGIN,
        "profile": stamp.profile.value,
        "first": {"version": stamp.first.version, "at": stamp.first.at},
        "answers": _answers_to_wire(stamp.answers),
        "surfaces": {
            surface_id: {**_thaw(record.unknown_keys), "baseline": record.baseline}
            for surface_id, record in stamp.surfaces.items()
        },
    }
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")


# --- Reading the current shape -------------------------------------------------------------

_SCHEMA = "schema"
_CONTRACT = "contract"
_STAMP_KEYS = frozenset({_SCHEMA, _CONTRACT, "plugin", "profile", "first", "answers", "surfaces"})
_SURFACE_KEYS = frozenset({"baseline"})
_FIRST_KEYS = frozenset({"version", "at"})
_ANSWER_KEYS = frozenset({"mode", "placement", "capabilities"})


def _parse_current(
    document: Mapping[str, Any], contract: str, contract_surfaces: Iterable[SurfaceSpec]
) -> Stamp:
    if document.get("plugin") != PLUGIN:
        raise ValueError(f"plugin must be {PLUGIN!r}, got {document.get('plugin')!r}")
    scopes = {surface.id: surface.scope for surface in contract_surfaces}
    return Stamp(
        contract=contract,
        profile=Profile(_text(document, "profile")),
        first=_first(_object(document, "first")),
        answers=_answers(_object(document, "answers")),
        surfaces={
            surface_id: _surface_record(surface_id, entry, scopes)
            for surface_id, entry in _object(document, "surfaces").items()
        },
        unknown_keys=_unknown(document, _STAMP_KEYS),
    )


def _first(entry: Mapping[str, Any]) -> FirstOnboarding:
    _require_exact_keys("first", entry, _FIRST_KEYS)
    return FirstOnboarding(version=_optional_text(entry, "version"), at=_optional_text(entry, "at"))


def _answers(entry: Mapping[str, Any]) -> Answers:
    _require_exact_keys("answers", entry, _ANSWER_KEYS)
    capabilities = entry["capabilities"]
    if not isinstance(capabilities, list) or len(set(capabilities)) != len(capabilities):
        raise ValueError(
            f"answers.capabilities must be a list of distinct ids, got {capabilities!r}"
        )
    return Answers(
        mode=Mode(_text(entry, "mode")),
        placement=Placement(_text(entry, "placement")),
        capabilities=frozenset(Capability(capability) for capability in capabilities),
    )


def _surface_record(surface_id: str, entry: Any, scopes: Mapping[str, Scope]) -> SurfaceRecord:
    if surface_id not in scopes:
        raise ValueError(f"surfaces names {surface_id!r}, which the contract does not know")
    _require_committed(surface_id, scopes[surface_id])
    if not isinstance(entry, dict):
        raise ValueError(f"surfaces.{surface_id} must be an object, got {entry!r}")
    return SurfaceRecord(_text(entry, "baseline"), _unknown(entry, _SURFACE_KEYS))


def _legacy_first(document: Mapping[str, Any]) -> FirstOnboarding:
    """A v1 field that does not read as its form is not known, never a reason to refuse the
    stamp: the v1 writer was prose, which records `"unknown"` when it could not capture the
    version and leaves the timestamp's form to the model, and a legacy project must read as
    behind so that upgrading it can begin."""
    return FirstOnboarding(
        version=_legacy_value(document, "onboarded_with_version", _VERSION),
        at=_legacy_value(document, "onboarded_at", _ISO_8601_INSTANT),
    )


def _legacy_value(document: Mapping[str, Any], key: str, form: re.Pattern[str]) -> str | None:
    value = document.get(key)
    return value if isinstance(value, str) and form.fullmatch(value) else None


def _schema(document: Mapping[str, Any]) -> int:
    schema = document[_SCHEMA]
    # A bool is an int to Python and never a schema number.
    if isinstance(schema, bool) or not isinstance(schema, int) or schema < STAMP_SCHEMA:
        raise ValueError(f"schema must be a whole number from {STAMP_SCHEMA}, got {schema!r}")
    return schema


# --- Reading JSON ---------------------------------------------------------------------------


def _decode(text: str) -> Mapping[str, Any]:
    document = json.loads(text, object_pairs_hook=_refuse_duplicate_keys)
    if not isinstance(document, dict):
        raise ValueError(f"the stamp must be a JSON object, got {type(document).__name__}")
    return document


def _refuse_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [key for key, _ in pairs]
    duplicated = sorted({key for key in keys if keys.count(key) > 1})
    if duplicated:
        raise ValueError(f"keys appear more than once: {duplicated}")
    return dict(pairs)


def _object(document: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = document.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"{key} must be an object, got {value!r}")
    return value


def _text(document: Mapping[str, Any], key: str) -> str:
    value = document.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string, got {value!r}")
    return value


def _optional_text(document: Mapping[str, Any], key: str) -> str | None:
    return None if document.get(key) is None else _text(document, key)


def _require_exact_keys(name: str, entry: Mapping[str, Any], keys: frozenset[str]) -> None:
    # A key added here changes the stamp's key set, which moves the contract version, so a
    # stamp carrying one reads as ahead before this check is reached.
    if set(entry) != keys:
        raise ValueError(f"{name} must have exactly the keys {sorted(keys)}, got {sorted(entry)}")


def _unknown(document: Mapping[str, Any], known: frozenset[str]) -> dict[str, str]:
    return {key: _canonical(value) for key, value in document.items() if key not in known}


# --- Writing -------------------------------------------------------------------------------


def _answers_to_wire(answers: Answers) -> dict[str, Any]:
    return {
        "mode": answers.mode.value,
        "placement": answers.placement.value,
        "capabilities": [
            capability.value for capability in Capability if capability in answers.capabilities
        ],
    }


def _thaw(unknown_keys: Mapping[str, str]) -> dict[str, Any]:
    return {key: json.loads(value) for key, value in unknown_keys.items()}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


# --- Construction checks -------------------------------------------------------------------

_SHA256 = re.compile(r"[0-9a-f]{64}")
_ISO_8601_INSTANT = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})"
)


def _require_committed(surface_id: str, scope: Scope) -> None:
    if scope is not Scope.COMMITTED:
        raise ValueError(
            f"{surface_id} is a {scope.value} surface; only a committed surface has a baseline"
        )


def _require_type(name: str, value: object, kind: type) -> None:
    if not isinstance(value, kind):
        raise TypeError(f"{name} must be a {kind.__name__}, got {value!r}")


def _freeze_unknown(value: Stamp | SurfaceRecord, known: frozenset[str]) -> None:
    """Holds `unknown_keys` read-only, and refuses a key the shape already names, which would
    be written over on render."""
    clashing = sorted(set(value.unknown_keys) & known)
    if clashing:
        raise ValueError(f"unknown keys may not reuse known names: {clashing}")
    for text in value.unknown_keys.values():
        json.loads(text)
    object.__setattr__(value, "unknown_keys", MappingProxyType(dict(value.unknown_keys)))

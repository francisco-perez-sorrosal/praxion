"""The core surfaces of the project contract: the files every managed project carries whatever
capabilities it chose.

`core_surfaces(plugin_root)` is the one entry point. It reads the few templates whose text the
rows are made of (the ignore block, the attributes lines, the settings baseline, the ledger
headers), then builds the rows from those texts alone, so the rows have one source for each
line Praxion ships and the templates stay the only place to edit it.

Every record file is a `Seed` (created once, from then on the project's) or a `ManagedHeader`
(a ledger whose schema line Praxion still repairs): rows a project appends under a header never
count as edits to it. The shared files (`.gitignore`, `.gitattributes`, `.claude/settings.json`)
hold lines and entries Praxion owns inside the user's own text, so a user's lines are never
touched and a retired line is removed.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from _project_surface import (
    EnsureLines,
    JsonEntries,
    Klass,
    ManagedHeader,
    Placement,
    Policy,
    RetiredSetting,
    Scope,
    Seed,
    SurfaceSpec,
)

TEMPLATES = "claude/project-contract/templates"
RECORD_TEMPLATES = f"{TEMPLATES}/record"
GITIGNORE_TEMPLATE = f"{TEMPLATES}/gitignore-block.txt.tmpl"
GITATTRIBUTES_TEMPLATE = f"{TEMPLATES}/gitattributes-lines.txt.tmpl"
SETTINGS_TEMPLATE = f"{TEMPLATES}/settings-baseline.json.tmpl"
TECH_DEBT_TEMPLATE = f"{RECORD_TEMPLATES}/TECH_DEBT_LEDGER.md.tmpl"
CONSULT_LEDGER_TEMPLATE = f"{RECORD_TEMPLATES}/CONSULT_LEDGER.md.tmpl"
CONSULT_COSTS_TEMPLATE = f"{RECORD_TEMPLATES}/CONSULT_COSTS.md.tmpl"
CONSULT_PRIORS_TEMPLATE = f"{RECORD_TEMPLATES}/CONSULT_PRIORS.md.tmpl"

# The templates whose text the rows are built from; the other templates are only named by a row.
TEXT_TEMPLATES = (
    GITIGNORE_TEMPLATE,
    GITATTRIBUTES_TEMPLATE,
    SETTINGS_TEMPLATE,
    TECH_DEBT_TEMPLATE,
    CONSULT_LEDGER_TEMPLATE,
    CONSULT_COSTS_TEMPLATE,
)

# A project onboarded before a stamp could name a contract version reads as this one; the
# contract history, not this module, knows which release first shipped each row.
ORIGINAL_VERSION = "0.8.0"

# The consult-priors header declares from when a blind second reader classifies challenges. A
# project onboarded before it existed holds the file without this line, so its absence is what
# marks that file stale. Only the label is the region: the instant after it is substituted on
# the first write, so the template's full line never matches a real project's.
BLIND_CLASSIFICATION_MARKER = "**Blind classification begins**:"

# Lines whose merge driver or target is gone. `memory-json` was dropped with the in-house memory
# subsystem; the raw log lost its attribute when the committed rollup took over as the merge target.
RETIRED_ATTRIBUTE_LINES = (
    ".ai-state/memory.json merge=memory-json",
    ".ai-state/observations.jsonl merge=observations-jsonl",
)

SETTINGS_PATH = ".claude/settings.json"
SETTINGS_ARRAY_POINTER = "/permissions/allow"
# Earlier releases wrote observability as on (`"0"`) into the project's settings; it is on
# without the key. A `"1"` there is the team's opt-out, so only the value Praxion wrote retires.
RETIRED_SETTINGS = (RetiredSetting("/env/PRAXION_DISABLE_OBSERVABILITY", "0"),)


def core_surfaces(plugin_root: Path) -> tuple[SurfaceSpec, ...]:
    """The core rows, built from the templates under `plugin_root`."""
    texts = {
        relative: (plugin_root / relative).read_text(encoding="utf-8")
        for relative in TEXT_TEMPLATES
    }
    return _surfaces_from(texts)


def _surfaces_from(texts: Mapping[str, str]) -> tuple[SurfaceSpec, ...]:
    return (
        *_shared_file_rows(texts),
        *_ledger_rows(texts),
        *_seed_rows(),
    )


def _shared_file_rows(texts: Mapping[str, str]) -> tuple[SurfaceSpec, ...]:
    ignore_heading, ignore_lines = commented_block(texts[GITIGNORE_TEMPLATE])
    attribute_heading, attribute_lines = commented_block(texts[GITATTRIBUTES_TEMPLATE])
    settings = json.loads(texts[SETTINGS_TEMPLATE])
    return (
        # Under sidecar placement the tracked ignore file stays untouched: the sidecar writes its own
        # block into the clone's exclude file, so this row never applies there.
        _spec(
            "gitignore",
            Klass.MACHINERY,
            EnsureLines(".gitignore", ignore_heading, ignore_lines, retired=()),
            placements=frozenset({Placement.IN_REPO}),
        ),
        _spec(
            "gitattributes",
            Klass.MACHINERY,
            EnsureLines(
                ".gitattributes",
                attribute_heading,
                attribute_lines,
                retired=RETIRED_ATTRIBUTE_LINES,
            ),
        ),
        _spec(
            "settings",
            Klass.MACHINERY,
            JsonEntries(
                SETTINGS_PATH,
                SETTINGS_ARRAY_POINTER,
                entries=tuple(settings["baseline"]["permissions"]["allow"]),
                retired=tuple(settings["retired"]["permissions"]["allow"]),
                retired_settings=RETIRED_SETTINGS,
            ),
            changed_in="0.70.0",
        ),
    )


def _ledger_rows(texts: Mapping[str, str]) -> tuple[SurfaceSpec, ...]:
    return (
        _spec(
            "tech-debt-ledger",
            Klass.RECORD,
            ManagedHeader(
                ".ai-state/TECH_DEBT_LEDGER.md",
                _table_header(texts[TECH_DEBT_TEMPLATE]),
                TECH_DEBT_TEMPLATE,
            ),
        ),
        _spec(
            "consult-ledger",
            Klass.RECORD,
            ManagedHeader(
                ".ai-state/CONSULT_LEDGER.md",
                _table_header(texts[CONSULT_LEDGER_TEMPLATE]),
                CONSULT_LEDGER_TEMPLATE,
            ),
        ),
        _spec(
            "consult-costs",
            Klass.RECORD,
            ManagedHeader(
                ".ai-state/CONSULT_COSTS.md",
                _table_header(texts[CONSULT_COSTS_TEMPLATE]),
                CONSULT_COSTS_TEMPLATE,
            ),
        ),
        _spec(
            "consult-priors",
            Klass.RECORD,
            ManagedHeader(
                ".ai-state/CONSULT_PRIORS.md",
                BLIND_CLASSIFICATION_MARKER,
                CONSULT_PRIORS_TEMPLATE,
            ),
            changed_in="0.70.0",
        ),
    )


def _seed_rows() -> tuple[SurfaceSpec, ...]:
    # The two observation logs are not rows: the raw log is ignored and created by its hook on
    # first use, and the committed rollup is written by the stop hook, so Praxion seeds neither.
    return (
        _seed("decisions-index", ".ai-state/decisions/DECISIONS_INDEX.md", "DECISIONS_INDEX.md"),
        _seed("calibration-log", ".ai-state/calibration_log.md", "calibration_log.md"),
        _seed(
            "praxion-feedback",
            ".ai-state/praxion_feedback/PENDING.md",
            "praxion_feedback/PENDING.md",
        ),
        # These two seeds are copied from the baseline directories they already live in, the same
        # files the onboarding skill copies today.
        _spec(
            "principles",
            Klass.RECORD,
            Seed(".ai-state/principles.yaml", "claude/project-baseline/principles.yaml.tmpl"),
        ),
        _spec(
            "metrics-stub",
            Klass.ASSET,
            Seed(
                ".ai-state/metrics_reports/index.html",
                "claude/aac-templates/metrics-viewer.html.tmpl",
            ),
        ),
        # The rules blacklist's starting point: the plugin's own copy is the template, so the
        # example has one source, and from the first write the project's file is its own.
        _spec(
            "rules-blacklist-example",
            Klass.ASSET,
            Seed(".claude/praxion-rules.yaml.example", "claude/config/praxion-rules.yaml.example"),
            since="0.70.0",
            changed_in="0.70.0",
        ),
    )


def _seed(surface_id: str, path: str, record_template: str) -> SurfaceSpec:
    return _spec(
        surface_id,
        Klass.RECORD,
        Seed(path, f"{RECORD_TEMPLATES}/{record_template}.tmpl"),
    )


def _spec(surface_id: str, klass: Klass, policy: Policy, **overrides: Any) -> SurfaceSpec:
    fields = {
        "id": surface_id,
        "scope": Scope.COMMITTED,
        "klass": klass,
        "policy": policy,
        "since": ORIGINAL_VERSION,
        "changed_in": ORIGINAL_VERSION,
        **overrides,
    }
    return SurfaceSpec(**fields)


def commented_block(text: str) -> tuple[str, tuple[str, ...]]:
    """A template that opens with one `# heading` line: the heading's words, then every other
    non-blank line. The heading is how a project's file is searched for the block."""
    first, *rest = text.splitlines()
    if not first.startswith("# "):
        raise ValueError(f"a block template opens with a '# heading' line, got {first!r}")
    return first[2:].strip(), tuple(line for line in rest if line.strip())


def _table_header(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("|"):
            return line
    raise ValueError("a ledger template holds a table header line")

"""The kernel manifest checker: holds the always-loaded guidance, the manifest and the kernels together.

`python3 scripts/check_kernel_manifest.py [--json] [--repo-root DIR]` is the commit gate behind the
per-role kernels and the adoption ledger. It reads the repository once, then judges eleven
invariants; a finding's kind names the invariant it breaks. Exit 0 clean, 1 findings, 2 input
error (no manifest, no plugin checkout, PyYAML absent, an unreadable file) -- a gate that cannot
read its input never passes. (`--liveness` also exits 2 when its log is unknown, below.)

| Kind                         | Holds when                                                              |
| ---------------------------- | ----------------------------------------------------------------------- |
| `I1-unclassified`            | every section and part of every always-loaded source (and of each rule a resident file names) has an audience entry; every line of a resident file is a line of its rule |
| `I1-orphan`                  | every entry names a section or part that exists                         |
| `I1-duplicate-heading`       | no source holds two sections of one heading (an entry could not tell apart) |
| `I2-missing-core`            | every detected agent has a kernel core: the index lists it with strings |
| `I3-contract-drift`          | the core carries the contract rule's own lines, and the preamble is current |
| `I4-over-cap`                | no committed kernel file and no injected string exceeds the harness cap |
| `I5-group-mismatch`          | the ADR-author and ledger-writer groups equal the agents that write those |
| `I6-stale-pin`               | every condensed form's pin matches the source it condenses              |
| `I7-resident-text-in-kernel` | no orchestrator-only or no-actor paragraph is in any kernel or injected string |
| `I8-stale-kernel`            | the committed kernels, index, definitions' blocks and preamble equal what the generator writes now |
| `I8-slot-registration`       | `hooks/hooks.json` registers exactly the index's K synchronous spawn-hook slots, under the plugin's own matcher |
| `I9-flag-not-literal-true`   | `omitClaudeMd` is written as the literal `true`: false, yes, no, on, off, a quoted true, 1, null and empty are refused |
| `I9-flag-without-record`     | `omitClaudeMd` is set on an agent only while its adoption record is switched |
| `I9-switch-without-flag`     | an agent whose record is switched carries `omitClaudeMd`                |
| `I9-record-incomplete`       | a switched record is eligible and holds every piece of flip evidence, the passing run from the adherence eval; a held record states its reason |
| `I9-run-index-stale`         | the run index lists every results file beside it, each with the sha256 of its bytes now |
| `I9-run-missing`             | every run a switched record cites (new, changed or unchanged) has a readable results file in the index |
| `I9-run-part-unreadable`     | ...whose lineage's results files all read: one that cannot be read is named, with why |
| `I9-run-wrong-role`          | ...whose results measured that role                                     |
| `I9-run-pairs-differ`        | ...whose lineage's complete pairs are the record's                      |
| `I9-run-flag-disagrees`      | ...whose lineage's flip verdict agrees with the record's pass flag      |
| `I9-run-passing-short`       | ...and the passing run's lineage is clear on at least 20 complete pairs |
| `I9-eligible-in-ledger`      | the ledger carries no `eligible` key: the eligible roles are pinned in `scripts/kernel_eligibility.py` |
| `I9-eligible-with-move`      | a commit that changes the eligible roles carries no adoption record and no `omitClaudeMd` flag |
| `I9-eligible-not-yet`        | a role moves to switched only if the parent commit already listed it as eligible |
| `I9-ledger-transition`       | since the parent commit's ledger a role stays or moves absent -> trial, trial -> switched or held, held -> trial |
| `I9-ledger-reopen-no-since`  | a held role re-opened as a trial records its own `since`                |
| `I9-ledger-reopen-before-parent` | that `since` is later than the commit the re-opening follows        |
| `I9-ledger-reopen-after-commit` | ...and no later than the re-opening commit (the gate's clock while it is built) |
| `I9-ledger-runs-rewritten`   | a role's runs at the parent commit open its runs now: none dropped, reordered or rewritten |
| `I9-ledger-held-run-added`   | a role that stays held keeps its runs unchanged                         |
| `I9-ledger-deleted`          | a ledger present at the parent commit is still there                    |
| `I10-hook-misread`           | the spawn hook reads every role's ledger status as PyYAML does          |
| `I11-spawn-split-drift`      | a split recipient receives, for each core unit, exactly the split its source and the audience manifest give now, never the whole unit a stale or edited entry falls back to (subject: the unit; detail: its source and the first differing line) |
| `I11-spawn-split-unreadable` | `claude/kernels/spawn_split.json` exists and parses as the artifact's schema |

The `I9-run-*` kinds judge each run a switched record cites from its own results files
(`kernel_run_evidence.py`), the run index (`kernel_run_index.py`) only locating them. A lineage
the files cannot chain is `I9-run-missing` too; a lineage whose chain reaches a results file
that cannot be read is `I9-run-part-unreadable`, named with why and judged no further. A
lineage records a standing and the pairs it states (`I9-run-standing-unrecorded`,
`I9-run-recorded-pairs-differ`); the index agrees with the files on the lineage, the pairs and
the flip (`I9-run-lineage-differs`, `I9-run-index-pairs-differ`,
`I9-run-index-flip-differs`); a passing run scored the role's convention check
(`I9-run-convention-unscored`). Each `I9-run-*` kind has a canary in
`scripts/test_kernel_ledger_checks_evidence.py` or
`scripts/test_kernel_ledger_checks_scored.py`. `I10-hook-misread` holds both ways: a record in
any layout but the generated block shape would inject nothing, and one PyYAML discards, such as
under a second `roles:` key, would inject with no record judged. `I11` is silent while `I1`
fails, since unclassified sources cannot be cut.

`--liveness [--since REV] [--plugin-root DIR]` is a second mode, over an observation log instead
of the kernels: `liveness-missing-row` names each spawn of a role at trial or switched (by the
plugin's ledger) that left no `kernel_injected` row -- the only sign that the spawn hook did not
run for it. A held role is not judged. A role's spawns count from its record's `since`;
`--since` keeps spawns at or after that revision's commit time. The log is the one under
`--repo-root`: a log it cannot find is an input error, and a segment inside the judged window
(from the earliest instant any adopted role is judged from) that is missing from the archive
positions, unreadable or holding a line that does not parse makes the result unknown: each such
segment is named, the findings from the rest are still listed, and the exit status is 2, never
0. The kind of such a finding is `liveness-unknown-segment`. A segment wholly before the window
changes nothing. Every report counts the spawns it judged, so a clean one never means that
nothing was judged.

The totality, pin, transition and group judgements are `kernel_model`'s; this module (its
command line, `gather` and `check`) gathers the evidence, names the findings of I1 to I8
and I11 and renders every report. I11 judges the delivery
with the hook's own `_rule_delivery.spawn_units` over the committed artifact, against the split
`kernel_spawn_split.expected_split` cuts now, so the gate, the hook and the generator share one
reading of the artifact and one cutter. The ledger's findings (I9, I10)
are `kernel_ledger_checks`', over the run index `kernel_run_index` reads; the liveness judgement
and its log reading are `kernel_liveness`'. The kernel index `claude/kernels/index.json` is read
here as plain JSON, not through `kernel_model`, because the model refuses an over-cap string at
parse time and I4 must report one, not die on it.

Detected, never listed: the agents come from `agents/*.md`, the always-loaded sources from the
tree, so a new agent or rule is covered the day it exists. No setting or variable turns any of
this off: the gate that cannot be disabled is the point.

Wired as the `kernel-manifest` pre-commit hook. Tests: `scripts/test_check_kernel_manifest.py`,
`scripts/test_check_kernel_manifest_flip.py`, `scripts/test_check_kernel_manifest_freshness.py`,
`scripts/test_check_kernel_manifest_liveness.py`,
`scripts/test_check_kernel_manifest_spawn_split.py`. See `docs/lean-spawn-how-to.md`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path

import generate_kernels as gk
import kernel_ledger as kl
import kernel_ledger_history as kh
import kernel_model as km
import kernel_run_evidence as kre
import kernel_run_index as kri
import kernel_sources as ks
import kernel_spawn_split as kss
from _repo_root import is_plugin_cache_path, resolve_repo_root
from kernel_eligibility import ELIGIBLE_ROLES

# The ledger's invariants (I9, I10) and the liveness mode are judged in their own modules. The
# names marked below are re-exported: the tests and their testkit reach them through this one.
from kernel_ledger_checks import (
    ADHERENCE_ENTRY,  # noqa: F401
    RunEvidence,
    cited_run_findings,
    deletion_findings,
    eligibility_findings,
    flip_findings,
    inject_kernel,  # noqa: F401
    misreading_findings,
    omit_flags,
    record_findings,
    run_index_findings,
    transition_findings,
)
from kernel_liveness import (
    LivenessReport,
    check_liveness,
    liveness_report,  # noqa: F401
    reader,  # noqa: F401
)

# The hook's pure module, as the generator imports it (`kernel_spawn_split` puts hooks/ on the path).
rd = kss.rd

SCRIPT_DIR = Path(__file__).resolve().parent

REPORT_SCHEMA = 1
KERNEL_FILE_GLOB = "*.md"
CORE_FILES = ("core.md", "core-1.md")  # a core above the cap is numbered parts; part one leads
PARAGRAPH_END = "\n\n"
IDENTIFYING_CHARS = 24  # a paragraph shorter than this names no source
RESIDENT_SCOPES = (km.OrchestratorOnly, km.NoActor)

HOOKS_PATH = "hooks/hooks.json"
SLOT_EVENT = "SubagentStart"
SLOT_COMMAND = re.compile(r"hooks/inject_kernel\.py --slot (\d+)$")
SLOT_MATCHER = "^praxion:.*"  # whole agent types; a full-match driver still fires


# -- Pure: invariants I1 to I8 ---------------------------------------------------------


def totality_findings(
    manifest: km.Manifest, sections: Mapping[str, Sequence[ks.Section]], required: Collection[str]
) -> tuple[km.Finding, ...]:
    """I1: every section and part classified, no entry orphaned."""
    return tuple(
        km.Finding(f"I1-{found.kind}", found.subject, found.detail)
        for found in km.check_totality(manifest, sections, required)
    )


def foreign_line_findings(foreign: Sequence[ks.ForeignLine]) -> tuple[km.Finding, ...]:
    """I1: a resident file is a projection, so each of its lines must be a line of its rule."""
    return tuple(
        km.Finding(
            "I1-unclassified", f"{line.source} '{line.text}'", f"is no line of {line.parent}"
        )
        for line in foreign
    )


def core_findings(
    agents: Collection[str],
    index_strings: Mapping[str, Sequence[str]] | None,
    kernel_files: Mapping[str, str],
) -> tuple[km.Finding, ...]:
    """I2: a kernel core for every agent: a core file, and the index lists the agent with text."""
    if not any(name in kernel_files for name in CORE_FILES):
        return (km.Finding("I2-missing-core", gk.KERNELS_DIR, "there is no core kernel file"),)
    if index_strings is None:
        return (km.Finding("I2-missing-core", km.INDEX_PATH, "the index does not exist"),)
    return tuple(
        km.Finding("I2-missing-core", f"agent {agent}", "the index gives it no kernel strings")
        for agent in sorted(agents)
        if not index_strings.get(agent)
    )


def contract_findings(
    manifest: km.Manifest,
    sections: Mapping[str, Sequence[ks.Section]],
    kernel_files: Mapping[str, str],
    preamble: str | None,
) -> tuple[km.Finding, ...]:
    """I3: the core's contract block is the contract rule's own lines, the preamble derived."""
    lines = _contract_lines(manifest, sections)
    where = f"{gk.CONTRACT_SOURCE} '{gk.CONTRACT_HEADING}'"
    if lines is None:
        return (km.Finding("I3-contract-drift", where, "the core carries no behavioral contract"),)
    expected = [gk.CONTRACT_LEAD_IN, *lines]
    findings = [
        finding
        for name in (gk.BLOCKS_FILE, _core_file(kernel_files))
        if (finding := _block_drift(f"{gk.KERNELS_DIR}/{name}", kernel_files.get(name), expected))
    ]
    return (*findings, *_preamble_drift(expected, preamble))


def cap_findings(
    texts: Mapping[str, str], cap: int = km.MAX_STRING_CHARS
) -> tuple[km.Finding, ...]:
    """I4: no text above `cap` characters; `texts` maps where each came from to its text."""
    return tuple(
        km.Finding("I4-over-cap", where, f"{len(text)} characters exceed the {cap} cap")
        for where, text in texts.items()
        if len(text) > cap
    )


def group_findings(manifest: km.Manifest, definitions: Mapping[str, str]) -> tuple[km.Finding, ...]:
    """I5: the writer groups against what the definitions say, both ways."""
    return tuple(
        km.Finding("I5-group-mismatch", found.subject, found.detail)
        for found in km.group_coherence(manifest.groups, definitions)
    )


def pin_findings(
    manifest: km.Manifest, sections: Mapping[str, Sequence[ks.Section]]
) -> tuple[km.Finding, ...]:
    """I6: every condensed form's pin matches the source section it condenses."""
    return tuple(
        km.Finding(f"I6-{found.kind}", found.subject, found.detail)
        for found in km.stale_pins(manifest, sections)
    )


def resident_findings(
    manifest: km.Manifest, sections: Mapping[str, Sequence[ks.Section]], injected: Mapping[str, str]
) -> tuple[km.Finding, ...]:
    """I7: no paragraph of an orchestrator-only or no-actor section in any text a spawn receives.

    `injected` maps where each text came from to the text. A paragraph counts when it is long
    enough to identify its source and is not a bare heading (two rules may share a heading); so
    does each such line of a list or table, which a kernel may carry without its neighbours.
    """
    resident = {
        entry: _identifying_texts(text)
        for entry, text in km.entry_texts(manifest, sections).items()
        if isinstance(entry.scope, RESIDENT_SCOPES)
    }
    return tuple(
        km.Finding(
            "I7-resident-text-in-kernel",
            where,
            f"holds text of the {_audience(entry)} section {_section_label(entry)}",
        )
        for where, text in injected.items()
        for entry, paragraphs in resident.items()
        if any(identifying in text for identifying in paragraphs)
    )


def stale_findings(regeneration: tuple[str, ...] | km.KernelModelError) -> tuple[km.Finding, ...]:
    """I8: the paths the generator would change now, or why it cannot say."""
    if isinstance(regeneration, km.KernelModelError):
        detail = f"the generator cannot assemble the kernels: {regeneration}"
        return (km.Finding("I8-stale-kernel", gk.KERNELS_DIR, detail),)
    return tuple(
        km.Finding("I8-stale-kernel", path, "differs from what the generator writes: regenerate")
        for path in regeneration
    )


@dataclass(frozen=True)
class SlotEntry:
    """One registration of the spawn hook in `hooks/hooks.json`, as the harness would run it."""

    slot: int
    matcher: str
    synchronous: bool


def slot_findings(slots: int | None, entries: Sequence[SlotEntry] | None) -> tuple[km.Finding, ...]:
    """I8: the spawn hook is registered once per slot of the index, synchronously, for this plugin.

    A slot that is missing, doubled, asynchronous (its output never reaches the role) or under
    another matcher (it fires for nobody, or for everybody) delivers a partial kernel or none.
    `slots` None is no index: I2 reports that, and there is no K to hold registrations to.
    """
    if slots is None:
        return ()
    if entries is None:
        return (km.Finding("I8-slot-registration", HOOKS_PATH, "no spawn-hook registration found"),)
    registered = sorted(entry.slot for entry in entries)
    expected = list(range(1, slots + 1))
    findings = []
    if registered != expected:
        detail = f"registers slots {registered}; the index's {slots} slots need {expected}"
        findings.append(km.Finding("I8-slot-registration", HOOKS_PATH, detail))
    for entry in sorted(entries, key=lambda each: each.slot):
        if not entry.synchronous:
            detail = "is asynchronous: its string would never reach the role"
            findings.append(km.Finding("I8-slot-registration", f"slot {entry.slot}", detail))
        if entry.matcher != SLOT_MATCHER:
            detail = f"has matcher {entry.matcher!r}, not {SLOT_MATCHER!r}"
            findings.append(km.Finding("I8-slot-registration", f"slot {entry.slot}", detail))
    return tuple(findings)


# -- Pure: invariant I11 --------------------------------------------------------------------------


@dataclass(frozen=True)
class UnitReading:
    """One core unit as I11 judges it: its body now and the text a split recipient should get."""

    unit: rd.CoreUnit
    body: str
    expected: str  # the unit's split as its sources give it now; the body when nothing is dropped


@dataclass(frozen=True)
class SpawnReading:
    """The committed artifact and what the checkout's sources give each core unit now."""

    split: rd.SpawnSplit | None  # None: absent, not UTF-8 or not the artifact's schema
    manifest_sha256: str  # of the audience manifest's bytes, as the hook digests them
    units: tuple[UnitReading, ...]  # the core units whose source exists


def spawn_split_findings(reading: SpawnReading | ks.PartPrefixError) -> tuple[km.Finding, ...]:
    """I11: what the hook delivers a split recipient is exactly the split of today's sources.

    A fallback to the whole unit is a finding too: the fallback keeps a spawn safe, and the gate
    keeps the committed tree from relying on it. Judge it only when I1 passes: I1 reports every
    part prefix the cutter refuses, so a refusal here is an input I1 failed to read.
    """
    if isinstance(reading, ks.PartPrefixError):
        raise reading
    if reading.split is None:
        detail = "absent or not the artifact the generator writes: regenerate the kernels"
        return (km.Finding("I11-spawn-split-unreadable", rd.SPAWN_SPLIT_PATH, detail),)
    bodies = {each.unit.unit_id: each.body for each in reading.units}
    delivered = rd.spawn_units(bodies, reading.split, reading.manifest_sha256)
    return tuple(
        km.Finding("I11-spawn-split-drift", each.unit.unit_id, _drift_detail(each, received))
        for each in reading.units
        if (received := delivered[each.unit.unit_id]) != each.expected
    )


def _drift_detail(reading: UnitReading, received: str) -> str:
    what = "the whole unit" if received == reading.body else "a stored split"
    # Lines keep their ends, so two texts that differ always differ in some line.
    pairs = zip_longest(
        received.splitlines(keepends=True), reading.expected.splitlines(keepends=True), fillvalue=""
    )
    number, got, wanted = next(
        (n, line, split_line) for n, (line, split_line) in enumerate(pairs, 1) if line != split_line
    )
    return (
        f"{reading.unit.path}: a split recipient receives {what}, not its split; first differing "
        f"line {number}: receives {got!r}, the split has {wanted!r}: regenerate the kernels"
    )


def _identifying_texts(text: str) -> tuple[str, ...]:
    texts: list[str] = []
    for block in (b.strip() for b in re.split(r"\n\s*\n", text)):
        if len(block) >= IDENTIFYING_CHARS and not block.startswith("#"):
            texts.append(block)
        lines = [line.strip() for line in block.splitlines()]
        if len(lines) > 1:
            texts += [line for line in lines if _names_its_source(line)]
    return tuple(texts)


def _names_its_source(line: str) -> bool:
    """A line long enough in letters and digits to be this source's: rules of dashes name none."""
    return not line.startswith("#") and sum(c.isalnum() for c in line) >= IDENTIFYING_CHARS


def _audience(entry: km.AudienceEntry) -> str:
    return "orchestrator-only" if isinstance(entry.scope, km.OrchestratorOnly) else "no-actor"


def _section_label(entry: km.AudienceEntry) -> str:
    target = entry.target
    label = f"{target.source} '{target.heading}'"
    return f"{label} (part {target.prefix!r})" if isinstance(target, km.PartTarget) else label


def _contract_lines(
    manifest: km.Manifest, sections: Mapping[str, Sequence[ks.Section]]
) -> list[str] | None:
    """The rule's contract lines the core carries, as the manifest classifies them; None for none."""
    target = (gk.CONTRACT_SOURCE, gk.CONTRACT_HEADING)
    entry = next(
        (
            e
            for e in manifest.entries
            if isinstance(e.scope, km.Core) and (e.target.source, e.target.heading) == target
        ),
        None,
    )
    text = km.entry_texts(manifest, sections).get(entry) if entry else None
    return None if text is None else [line.rstrip() for line in text.splitlines() if line.strip()]


def _core_file(kernel_files: Mapping[str, str]) -> str:
    return next((name for name in CORE_FILES if name in kernel_files), CORE_FILES[0])


def _block_drift(where: str, text: str | None, expected: Sequence[str]) -> km.Finding | None:
    """A finding when `text` does not open with the contract block `expected`, line for line."""
    if text is None:
        return km.Finding("I3-contract-drift", where, "the file does not exist")
    actual = text.split(PARAGRAPH_END, 1)[0].splitlines()
    for want, got in zip_longest(expected, actual):
        if want != got:
            return km.Finding(
                "I3-contract-drift",
                where,
                f"the contract block differs: wanted {want!r}, has {got!r}",
            )
    return None


def _preamble_drift(expected: Sequence[str], preamble: str | None) -> tuple[km.Finding, ...]:
    where = gk.PREAMBLE_PATH
    try:
        derived = gk.render_preamble("\n".join(expected))
    except gk.KernelPlanError as exc:
        return (km.Finding("I3-contract-drift", where, f"no preamble can be derived: {exc}"),)
    if preamble is None:
        return (km.Finding("I3-contract-drift", where, "the file does not exist"),)
    if preamble != derived:
        detail = "the preamble's wording is not derived from the contract: regenerate the kernels"
        return (km.Finding("I3-contract-drift", where, detail),)
    return ()


# -- Edge: reading the repository ---------------------------------------------------------


@dataclass(frozen=True)
class Evidence:
    """Everything the invariants judge, read once from one checkout."""

    definitions: Mapping[str, str]
    manifest: km.Manifest
    sections: Mapping[str, Sequence[ks.Section]]
    required: tuple[str, ...]
    foreign_lines: tuple[ks.ForeignLine, ...]  # resident-file lines that are no line of their rule
    kernel_files: Mapping[str, str]  # name -> text, for each `claude/kernels/*.md`
    index_strings: Mapping[str, tuple[str, ...]] | None  # role -> injected strings; None: no index
    index_slots: int | None  # how many spawn-hook slots the index asks for; None: no index
    slot_entries: tuple[SlotEntry, ...] | None  # the spawn hook as registered; None: none found
    preamble: str | None
    regeneration: (
        tuple[str, ...] | km.KernelModelError
    )  # paths the generator would change, or why not
    statuses: Mapping[str, str]  # role -> trial, switched or held, whatever else it holds
    entries: Mapping[str, kl.Entry]  # role -> status, start and run ids, for the moves
    ledger_text: str | None  # the ledger as the spawn hook reads it; None: no ledger
    ledger: kl.Ledger | km.KernelModelError | None  # evidence-checked, the refusal, or no file
    parent: kl.ParentLedger | None  # the ledger at HEAD as the moves read it; None: no ledger
    records: Mapping[str, object]  # role -> adoption record as written; empty: no ledger
    parent_flip: kh.ParentFlip | None  # eligible roles, records and definitions at the parent
    runs: RunEvidence  # the results files read once, the ones unreadable, and the run index
    spawn: SpawnReading | ks.PartPrefixError  # the split and today's units, or why no cut


def gather(root: Path) -> Evidence:
    definitions = km.agent_definitions(root)
    manifest = km.load_manifest(root, definitions)
    required = ks.always_loaded_sources(root)
    sources = {*required, *(entry.target.source for entry in manifest.entries)}
    ledger_text = _read_text(root / km.LEDGER_PATH)
    return Evidence(
        definitions,
        manifest,
        {s: ks.load_sections(root, s) for s in sorted(sources) if (root / s).is_file()},
        required,
        ks.resident_foreign_lines(root),
        _kernel_files(root),
        _index_strings(root),
        _index_slots(root),
        _slot_entries(root),
        _read_text(root / gk.PREAMBLE_PATH),
        _regeneration(root),
        km.load_statuses(root),  # first: a ledger it cannot read is an input error, not a finding
        kl.load_entries(root),
        ledger_text,
        _evidence_checked_ledger(root, definitions),
        _parent_ledger(root),
        kh.written_records(kh.ledger_mapping(ledger_text, km.LEDGER_PATH)),
        kh.parent_flip(root, definitions),
        _gather_runs(root),
        _spawn_reading(root, manifest),
    )


def check(root: Path) -> tuple[km.Finding, ...]:
    """Every finding for the checkout at `root`; raises on an input it cannot read."""
    evidence = gather(root)
    injected = injected_texts(evidence)
    totality = totality_findings(evidence.manifest, evidence.sections, evidence.required)
    flags = omit_flags(evidence.definitions)
    return (
        *totality,
        *foreign_line_findings(evidence.foreign_lines),
        *core_findings(evidence.definitions, evidence.index_strings, evidence.kernel_files),
        *contract_findings(
            evidence.manifest, evidence.sections, evidence.kernel_files, evidence.preamble
        ),
        *cap_findings(injected),
        *group_findings(evidence.manifest, evidence.definitions),
        *pin_findings(evidence.manifest, evidence.sections),
        *resident_findings(evidence.manifest, evidence.sections, injected),
        # the generator refuses sources that fail I1: that refusal is I1's finding, not a second
        *(() if totality else stale_findings(evidence.regeneration)),
        *slot_findings(evidence.index_slots, evidence.slot_entries),
        *flip_findings(flags, evidence.statuses),
        *record_findings(evidence.ledger),
        *run_index_findings(evidence.runs.index),
        *cited_run_findings(evidence.ledger, evidence.runs),
        *transition_findings(evidence.parent, evidence.entries),
        *eligibility_findings(ELIGIBLE_ROLES, evidence.parent_flip, evidence.records, flags),
        *deletion_findings(evidence.parent, evidence.ledger),
        *misreading_findings(evidence.statuses, evidence.ledger_text),
        # nor can the spawn split be cut from sources that fail I1: that drift is I1's finding too
        *(() if totality else spawn_split_findings(evidence.spawn)),
    )


def injected_texts(evidence: Evidence) -> dict[str, str]:
    """Where each text a spawn can receive came from, to the text: kernel files, then strings."""
    texts = {f"{gk.KERNELS_DIR}/{name}": text for name, text in evidence.kernel_files.items()}
    for role, strings in (evidence.index_strings or {}).items():
        texts.update({f"{km.INDEX_PATH} {role} string {n}": s for n, s in enumerate(strings, 1)})
    return texts


def _gather_runs(root: Path) -> RunEvidence:
    """The run index and, once, every results file beside it: the judging reads no file."""
    index = kri.read_adherence(root)
    reading = kre.read_results(index.directory)
    return RunEvidence(reading.files, reading.unreadable, index)


def _spawn_reading(root: Path, manifest: km.Manifest) -> SpawnReading | ks.PartPrefixError:
    try:
        units = tuple(
            _unit_reading(root, manifest, unit)
            for unit in rd.MANAGED_CORE_UNITS
            if (root / unit.path).is_file()
        )
    except ks.PartPrefixError as refusal:  # I1's orphan finding: judged, not raised, here
        return refusal
    manifest_sha256 = rd.source_digest((root / rd.AUDIENCE_MANIFEST_PATH).read_bytes())
    return SpawnReading(_read_spawn_split(root), manifest_sha256, units)


def _unit_reading(root: Path, manifest: km.Manifest, unit: rd.CoreUnit) -> UnitReading:
    # Read as the hook reads it (`inject_rules._read_rule_body`): newlines translated.
    body = rd.rule_body(rd.decode_source((root / unit.path).read_bytes()))
    entry = kss.expected_split(root, manifest, unit)
    return UnitReading(unit, body, entry.text if entry is not None else body)


def _read_spawn_split(root: Path) -> rd.SpawnSplit | None:
    """The artifact as the hook parses it (`inject_rules._parsed_split`)."""
    path = root / rd.SPAWN_SPLIT_PATH
    if not path.is_file():
        return None
    try:
        return rd.parse_spawn_split(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, RecursionError):  # JSON nested past the parser's depth
        return None


def _read_text(path: Path) -> str | None:
    return path.read_bytes().decode("utf-8") if path.is_file() else None


def _kernel_files(root: Path) -> dict[str, str]:
    directory = root / gk.KERNELS_DIR
    paths = sorted(directory.glob(KERNEL_FILE_GLOB)) if directory.is_dir() else []
    return {path.name: path.read_bytes().decode("utf-8") for path in paths}


def _read_index(root: Path) -> dict | None:
    path = root / km.INDEX_PATH
    if not path.is_file():
        return None
    try:
        index = json.loads(path.read_bytes().decode("utf-8"))
        if not isinstance(index["roles"], dict):
            raise TypeError("roles is not a mapping")
        return index
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise km.KernelModelError(f"{path}: not an index this checker can read: {exc!r}") from exc


def _index_strings(root: Path) -> dict[str, tuple[str, ...]] | None:
    index = _read_index(root)
    if index is None:
        return None
    try:
        return {role: tuple(body["strings"]) for role, body in index["roles"].items()}
    except (KeyError, TypeError, AttributeError) as exc:
        raise km.KernelModelError(
            f"{root / km.INDEX_PATH}: not an index this checker can read: {exc!r}"
        ) from exc


def _index_slots(root: Path) -> int | None:
    index = _read_index(root)
    slots = None if index is None else index.get("slots")
    if index is not None and (type(slots) is not int or slots < 1):
        raise km.KernelModelError(
            f"{root / km.INDEX_PATH}: slots {slots!r} is not a positive integer"
        )
    return slots


def _slot_entries(root: Path) -> tuple[SlotEntry, ...] | None:
    """The spawn hook's registrations under `SubagentStart`; None when the file is absent."""
    path = root / HOOKS_PATH
    if not path.is_file():
        return None
    try:
        groups = json.loads(path.read_bytes().decode("utf-8"))["hooks"].get(SLOT_EVENT, [])
        return tuple(
            SlotEntry(int(found.group(1)), group.get("matcher", ""), hook.get("async") is not True)
            for group in groups
            for hook in group["hooks"]
            if (found := SLOT_COMMAND.search(hook["command"]))
        )
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as exc:
        raise km.KernelModelError(
            f"{path}: not a hook registry this checker can read: {exc!r}"
        ) from exc


def _parent_ledger(root: Path) -> kl.ParentLedger | None:
    """The parent commit's ledger; None when it holds none. One it cannot read is an input error."""
    match kh.parent_ledger(root):
        case kh.Present(ledger):
            return ledger
        case kh.Absent():
            return None
        case kh.Unreadable(detail):
            raise km.KernelModelError(f"the parent commit's ledger cannot be read: {detail}")


def _regeneration(root: Path) -> tuple[str, ...] | km.KernelModelError:
    try:
        return tuple(gk.stale_files(root, gk.plan_kernels(root).files))
    except km.KernelModelError as refusal:
        return refusal


def _evidence_checked_ledger(
    root: Path, definitions: Collection[str]
) -> kl.Ledger | km.KernelModelError | None:
    if not (root / km.LEDGER_PATH).is_file():
        return None
    try:
        return kl.load_ledger(root, definitions)
    except km.KernelModelError as refusal:
        return refusal


# -- Edge: the command line ---------------------------------------------------------------


def render_human(
    findings: Sequence[km.Finding], label: str = "kernel manifest", scope: str = ""
) -> str:
    """The report as text; `scope` says how much was judged, shown after the verdict."""
    tail = f" ({scope})" if scope else ""
    if not findings:
        return f"{label}: clean{tail}"
    lines = [finding_line(f) for f in findings]
    return "\n".join([*lines, f"{label}: {len(findings)} finding(s){tail}"])


def finding_line(finding: km.Finding) -> str:
    return f"{finding.kind}: {finding.subject}" + (
        f" -- {finding.detail}" if finding.detail else ""
    )


def render_json(findings: Sequence[km.Finding], **extra: object) -> str:
    report = {
        "schema": REPORT_SCHEMA,
        "findings": [{"kind": f.kind, "subject": f.subject, "detail": f.detail} for f in findings],
        **extra,
    }
    return json.dumps(report, indent=2, ensure_ascii=False)


def render_liveness(report: LivenessReport, as_json: bool) -> str:
    if as_json:
        extra: dict[str, object] = {"unplaced": list(report.unplaced)} if report.unplaced else {}
        if report.lost:
            extra["unknown"] = [{"segment": str(s.path), "reason": s.reason} for s in report.lost]
        return render_json(report.findings, judged=report.judged, adopted=report.adopted, **extra)
    scope = f"{report.judged} spawn(s) of {report.adopted} adopted role(s) judged"
    if report.unplaced:
        scope += f"; no ledger history to place a re-opening of {', '.join(report.unplaced)}"
    if not report.lost:
        return render_human(report.findings, "kernel liveness", scope)
    lines = [finding_line(f) for f in report.findings]
    lines += [f"liveness-unknown-segment: {s.path} -- {s.reason}" for s in report.lost]
    unknown = (
        f"{len(report.lost)} segment(s) not read whole; "
        f"{len(report.findings)} finding(s) from the rest; {scope}"
    )
    return "\n".join([*lines, f"kernel liveness: unknown ({unknown})"])


def liveness_status(report: LivenessReport) -> int:
    """Unknown is 2, as for any input the gate cannot judge; findings 1; clean 0."""
    return 2 if report.lost else 1 if report.findings else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Hold the kernels to the manifest and its sources."
    )
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    parser.add_argument("--repo-root", help="repository root (defaults to git discovery)")
    parser.add_argument(
        "--liveness",
        action="store_true",
        help="judge the observation log under --repo-root instead of the kernels: each spawn of "
        "a role at trial or switched that left no kernel_injected row",
    )
    parser.add_argument(
        "--since", metavar="REV", help="with --liveness: only spawns at or after REV's commit time"
    )
    parser.add_argument(
        "--plugin-root",
        help="with --liveness: the plugin checkout whose ledger names the adopted roles "
        "(defaults to the checkout this script is in)",
    )
    args = parser.parse_args(argv)
    if (args.since or args.plugin_root) and not args.liveness:
        parser.error("--since and --plugin-root apply only with --liveness")
    try:
        root = resolve_repo_root(args.repo_root, script_dir=SCRIPT_DIR)
        if is_plugin_cache_path(root):
            raise ValueError(f"{root} is an installed-plugin cache: check the source checkout")
        if args.liveness:
            plugin_root = Path(args.plugin_root) if args.plugin_root else SCRIPT_DIR.parent
            report = check_liveness(root, plugin_root, args.since)
            output, status = render_liveness(report, args.json), liveness_status(report)
        else:
            findings = check(root)
            output = render_json(findings) if args.json else render_human(findings)
            status = 1 if findings else 0
    except (ValueError, km.MissingParserError, OSError) as exc:  # model errors are ValueErrors
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(output)
    return status


if __name__ == "__main__":
    sys.exit(main())

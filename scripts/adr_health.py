#!/usr/bin/env python3
"""ADR reference-decay classifier.

An `affected_files` entry that no longer resolves on disk is a *reference-decay*
signal, not a retirement signal. Measured on a 316-ADR corpus, 125 of 1,432
references were orphaned -- and classifying them by cause shows the default
disposition is **repair**, not retirement:

    placeholder-shape   a path *shape*, never a real path        -> fix the entry
    out-of-repo         `~/...` -- outside the repository        -> fix the entry
    ephemeral-path      cites a gitignored `.ai-work/`-shaped    -> fix the entry
                        path (or `tmp/`, `.claude/worktrees/`)
    lazy-artifact       absence is declared expected             -> nothing
    renamed             the subject moved                        -> update the path
    renamed-by-self     this decision renamed it                 -> nothing; it worked
    removed-by-self     this decision deleted it                 -> nothing; it worked
    removed-by-later    another decision deleted it              -> link the supersession
    vanished            no successor found                       -> retirement candidate

Only `vanished` means retire. A naive "does the path exist" rule would flag every
"remove X" decision as stale -- inverting the truth on some of the most
load-bearing records in a corpus.

`removed-by-later` is the highest-value output. It reconstructs decision-graph
edges that exist in reality but were never recorded, which is the honest
explanation for a supersession rate near 4%: the corpus is under-linked, not
bloated with dead decisions.

`ephemeral-path` is checked before the on-disk existence test, not after: an
`.ai-work/`-shaped reference from an in-flight pipeline can still resolve
locally on the authoring machine and would otherwise slip past every other
class as a false "present". The path is wrong regardless of whether it
currently exists, because `.ai-work/`, `tmp/`, and `.claude/worktrees/` are
gitignored and deleted at cleanup -- the entry should have cited the
persistent artifact the ephemeral document informed.

Advisory by construction: emits candidates, never edits an ADR, never changes a
`status`, and exits 0 even with findings. A decision can be correct and silent
forever; automatic demotion would destroy exactly the constraints that work
without being spoken. Humans and agents dispose.

Both oracles can fail silently and would then mislabel everything as `vanished`
-- the worst possible failure for this feature. Each is checked, and when
unavailable its dependent classes are **withheld with a named reason** rather
than defaulted (`--json` reports them under `withheld`).

`vanished` is itself a dependent class. It does not mean "nothing matched"; it
means every repair class was *tried* and none matched, which is only true when
every oracle answered. So an unavailable oracle withholds the residual too, as
`unclassified` -- otherwise the report would suppress a class in `withheld`
while re-emitting its members under the one disposition that retires a decision.

Decisions at a terminal status are excluded: their references are history, not
a live index. They are counted in `skipped_terminal`. `retired` ones are still
probed in the other direction -- when a retired decision's paths resolve again
its subject has returned, and it is offered as a **re-open candidate** (`reopen_candidates`) so
architecture that comes back finds its prior reasoning waiting instead of being
re-litigated from zero. A path only qualifies once its prior *absence* is
confirmed by the deletion index -- a decision retired before its subject was
ever implemented never had an absence to reverse, and re-firing on it every run
would just be noise. Without git history the deletion index cannot answer, so
no re-open candidates are offered at all (withheld, not defaulted to silence).

Also reports `category_mix`: whether a decision changed the component
inventory is not derivable from its frontmatter, so the `architectural` test
cannot be checked here -- only its *effect* can be watched, against the
adoption baseline recorded in `adr-authoring-protocols.md`. A measurement,
not a threshold: inventing a cutoff would be a number with no evidence
behind it.

Invoked by the sentinel's DH dimension (`--json`); also runnable standalone. Exit code is always
0 -- this reports, it does not gate. Tests + per-class canaries in `scripts/test_adr_health.py`.

Cites: rules/swe/gate-liveness.md (a named consumer for every gate output);
CLAUDE.md§Root Causes Over Workarounds.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from _repo_root import resolve_repo_root
from validate_adr_references import parse_affected_files

SCRIPT_DIR = Path(__file__).resolve().parent

# -- Constants ----------------------------------------------------------------

# The check ids this script's row surface declares -- a literal tuple so the row/registry/
# script Triangle in `tests/test_sentinel_check_triangle.py` can read it via AST without
# importing this module. Additive only: a new id lands here in the same commit that
# writes its row. DH01 (`removed-by-later`) and DH06 (`status_edge_conflicts`) join
# DH02/DH04/DH05 here as the family envelope's `findings[].check` tagging (below)
# takes over the routing that used to live only in the sentinel's prose -- see
# `_dh01_dh02_findings`/`_dh04_findings`/`_dh05_findings`/`_dh06_findings`.
CHECK_IDS: tuple[str, ...] = ("DH01", "DH02", "DH04", "DH05", "DH06")

# Decay classes DH02's row treats as findings -- `renamed`/`placeholder-shape`/
# `out-of-repo` (simple repairs). `removed-by-later` is DH01's own class, tagged
# separately in `_dh01_dh02_findings`. Every other class (`lazy-artifact`,
# `removed-by-self`, `renamed-by-self`, `unclassified`, `vanished`) stays a
# `findings[]` member -- every existing consumer reads every class from there --
# but carries no family `check` tag, matching the sentinel row's own exclusion.
_DH02_DECAY_CLASSES = frozenset({"renamed", "placeholder-shape", "out-of-repo"})

# A path *shape* teaching a convention, never a concrete file.
_SHAPE = re.compile(r"<[^>]*>|\*|\{\{|\bNNN\b|\bYYYY\b")

# Gitignored, cleanup-deleted roots -- a reference here is wrong for the
# record's whole life regardless of whether it happens to resolve on disk
# right now (see `_ephemeral_root`). One tuple constant so the docstring,
# `_classify_one`, and any future consumer share a single enumeration.
_EPHEMERAL_ROOTS = (".ai-work/", "tmp/", ".claude/worktrees/")

# Titles/summaries whose decision is itself a removal. Deliberately broad: a
# false positive here only downgrades a finding to "the decision worked", which
# is far cheaper than falsely proposing a load-bearing record for retirement.
_REMOVAL_INTENT = re.compile(
    r"\b(remove|retire|delete|drop|replac|supersed|consolidat|migrat|rename|unif|retir)",
    re.IGNORECASE,
)

# Absence is only evidence of decay when presence was expected. The inventory
# declares, per artifact, what absence *means*.
_EXPECTED_ABSENT_STATES = frozenset({"optional-lazy", "threshold-lazy", "future-designed"})
_INVENTORY = Path("skills/software-planning/references/artifact-inventory.md")
_INVENTORY_ROW = re.compile(r"^\|\s*`([^`]+)`[^|]*\|\s*([a-z-]+)\s*\|")
# Below this, the table format has changed and the parse is not trustworthy.
_MIN_INVENTORY_ROWS = 8

# A decision at a terminal status no longer constrains work, so its references
# are history rather than a live index and their decay is expected, not
# actionable. Skipping these is the exclusion DH01 already specifies ("no
# supersedes/superseded_by link between them"). `retired` is listed ahead of
# the status existing: it is the terminal state B2 introduces, and omitting it
# would make every retired decision start emitting decay findings the day it
# lands.
#
# Full supersession writes `superseded_by` and flips `status` to a terminal
# value in the same edit, so for that field status and edge always agree.
# Partial supersession does not: a narrowed record keeps its live status and
# only grows a `superseded_in_part_by` entry, so status no longer subsumes the
# link check for every edge shape. `status_edge_conflicts` (below) exists
# precisely to police that divergence -- mechanically, from frontmatter alone.
_TERMINAL_STATUSES = frozenset({"superseded", "rejected", "retired"})
_STATUS = re.compile(r"^status:\s*(\S+)", re.MULTILINE)
_CATEGORY = re.compile(r"^category:\s*(\S+)", re.MULTILINE)
_FRONTMATTER = re.compile(r"^---\n(.*?\n)---", re.DOTALL)

# Dispositions for the five `status_edge_conflicts` shapes -- see
# `_status_edge_conflicts` for what each shape detects.
_CONFLICT_DISPOSITIONS = {
    "a": "resolve manually -- a record cannot both supersede and be superseded by the same id",
    "b": "resolve manually -- a terminal-status record should not carry a live partial edge",
    "c": "resolve manually -- the narrowing record must be reinstated, or the edge removed",
    "d": "resolve manually -- migration residue: drop the stale re_affirmed_by entry",
    "e": "resolve manually -- flip status to a terminal value, or remove superseded_by",
}

# Decisions are ordered by id, so the tail is the most recently authored. A
# window, because a corpus-wide share barely moves as new decisions land and so
# cannot show whether an authoring rule is working.
_RECENT_WINDOW = 50

# The decision that adopted the falsifiable `architectural` test. Everything at
# or below it was categorised under the older "significant trade-off" reading
# and was deliberately not migrated, so it cannot evidence the new rule either
# way -- including it is how a fixed window ends up measuring history instead of
# behaviour.
_ADOPTION_ID = 318

# Measured the day the falsifiable test landed (dec-318): the corpus as a whole
# was 72% `architectural` (227/317), while the 50 decisions immediately
# preceding adoption were already trending to 84% -- the widening `verdict`
# exists to detect a return to. `recent` is what `_category_mix_verdict`
# compares `post_adoption.architectural_share` against, per
# `adr-authoring-protocols.md § The architectural Test`; `corpus` is
# retained purely as reported context.
_ARCHITECTURAL_BASELINE = {
    "corpus": 0.72,
    "recent": 0.84,
    "source": "adr-authoring-protocols.md § The `architectural` Test",
}

_GIT_TIMEOUT = 30

# Family envelope's `bound` -- what "clean" means per check id, shared verbatim
# by every consumer (no computed pieces, so a constant rather than a function).
_DH_BOUND: dict[str, str] = {
    "DH01": "DH01 clean means every removed-by-later reference carries a supersession link.",
    "DH02": (
        "DH02 clean means renamed/placeholder-shape/out-of-repo references are repaired promptly."
    ),
    "DH04": "DH04 clean means no retired decision's subject has quietly returned.",
    "DH05": "DH05 clean means the architectural-category test still discriminates (not widening).",
    "DH06": "DH06 clean means status and supersession edges never contradict each other.",
}


# -- Git history indexes ------------------------------------------------------


def _git(repo_root: Path, *args: str) -> str | None:
    """Run git; return stdout, or None when the command is unusable."""
    try:
        result = subprocess.run(  # noqa: S603
            ["git", "-C", str(repo_root), *args],
            capture_output=True,
            text=True,
            timeout=_GIT_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def history_available(repo_root: Path) -> bool:
    """True when the clone carries enough history to classify deletions.

    A shallow clone can still answer `git log`, but only over a truncated
    window, so a deletion outside that window looks like it never happened --
    which would silently promote repairable findings to retirement candidates.
    """
    if _git(repo_root, "rev-parse", "--git-dir") is None:
        return False
    return (_git(repo_root, "rev-parse", "--is-shallow-repository") or "").strip() != "true"


def build_deletion_index(repo_root: Path, *, strict: bool = False) -> dict[str, str] | None:
    """Map deleted path -> ISO date of the commit that deleted it (most recent).

    One git call for the whole repository. Per-path `git log` would be ~1,400
    subprocesses on a corpus this size. With `strict`, a failed read returns None
    instead of an empty index, so a caller can withhold rather than read "no deletions".
    """
    out = _git(repo_root, "log", "--diff-filter=D", "--name-only", "--format=%cI", "--no-renames")
    if out is None and strict:
        return None
    index: dict[str, str] = {}
    date = ""
    for line in (out or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}T.*", line):
            date = line[:10]
        elif line not in index:  # log is newest-first; keep the most recent
            index[line] = date
    return index


def build_rename_index(repo_root: Path, *, strict: bool = False) -> dict[str, str] | None:
    """Map old path -> newest known new path, following rename chains.

    With `strict`, a failed read returns None instead of an empty index.
    """
    out = _git(repo_root, "log", "--diff-filter=R", "-M", "--name-status", "--format=")
    if out is None and strict:
        return None
    direct: dict[str, str] = {}
    for line in (out or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0].startswith("R") and parts[1] not in direct:
            direct[parts[1]] = parts[2]
    resolved: dict[str, str] = {}
    for old in direct:
        seen, cur = {old}, direct[old]
        while cur in direct and direct[cur] not in seen:
            seen.add(cur)
            cur = direct[cur]
        resolved[old] = cur
    return resolved


def _as_prefix(ref: str) -> str:
    """The subtree a reference names, whether or not its author typed a slash."""
    return ref if ref.endswith("/") else ref + "/"


def _deletion_date(ref: str, deletions: dict[str, str]) -> str | None:
    """Newest deletion date for `ref`, resolving a directory by its subtree.

    Git names files, never directories, so a directory-shaped reference can
    never be an exact key in either index. Matching exact keys only sends every
    such reference to `vanished` -- inverting the truth on precisely the
    "remove X" decisions this classifier exists to protect.
    """
    exact = deletions.get(ref)
    if exact:
        return exact
    prefix = _as_prefix(ref)
    under = [date for path, date in deletions.items() if path.startswith(prefix)]
    return max(under) if under else None


def _rename_target(ref: str, renames: dict[str, str]) -> str | None:
    """Rename target for `ref`, resolving a wholesale directory move.

    The deletion index is built with `--no-renames`, so a moved file also
    appears there as a deletion -- renames must be consulted first or a move
    reads as a removal. That ordering only holds for directories if a directory
    move is detectable, which it is when every rename beneath the prefix lands
    under one new prefix. A scattered move yields no single target and falls
    through to the deletion path, which is the honest answer.
    """
    exact = renames.get(ref)
    if exact:
        return exact
    prefix = _as_prefix(ref)
    targets = set()
    for old, new in renames.items():
        if not old.startswith(prefix):
            continue
        tail = old[len(prefix) :]
        targets.add(new[: -len(tail)] if tail and new.endswith(tail) else new)
    return targets.pop() if len(targets) == 1 else None


# -- Lifecycle oracle ---------------------------------------------------------


def _inventory_candidates(repo_root: Path) -> list[Path]:
    """Where the lifecycle table may live, nearest authority first.

    The decision corpus is *consumer state* and resolves from `repo_root`. The
    lifecycle table is *plugin reference data*: it declares what each shipped
    artifact's absence means, and no onboarding phase writes it into a managed
    project. Resolving it from `repo_root` alone therefore left the oracle
    permanently unavailable everywhere except this repository -- the single
    environment in which that failure is invisible.

    This is the mirror image of `_repo_root`'s warning against `__file__`, not a
    violation of it: that guards consumer state, which must never resolve to the
    plugin; this is plugin-owned data, which must. `SCRIPT_DIR.parent` is the
    plugin root for an installed copy and this repository for a checkout, so
    self-hosting keeps resolving the same file it always did. A project that
    ships its own table still wins, because `repo_root` is tried first.
    """
    return [repo_root / _INVENTORY, SCRIPT_DIR.parent / _INVENTORY]


def load_expected_absent_shapes(repo_root: Path) -> list[str] | None:
    """Artifact shapes whose absence the inventory declares expected.

    Returns None when no candidate table parses -- the caller then withholds the
    `lazy-artifact` class *and the residual that depends on it*, rather than
    misreporting those artifacts as vanished.
    """
    for path in _inventory_candidates(repo_root):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        rows = [m.groups() for line in text.splitlines() if (m := _INVENTORY_ROW.match(line))]
        if len(rows) < _MIN_INVENTORY_ROWS:
            continue
        return [shape for shape, state in rows if state in _EXPECTED_ABSENT_STATES]
    return None


def _matches_shape(path: str, shape: str) -> bool:
    """Match a concrete path against an inventory shape like `foo/BAR_*.md`."""
    stem = shape.split("*")[0].rstrip("/")
    return bool(stem) and (stem in path or path in stem)


# -- Status/edge conflicts -----------------------------------------------------


def _parse_edge_ids(fm: str, field: str) -> list[str]:
    """Extract a supersession-edge frontmatter field as a list of ids.

    `supersedes` is scalar-or-list per the ADR schema; the others are always
    lists. Trying block-list, then inline-list, then scalar in turn keeps every
    caller field-agnostic about which shape a given record used. Anchoring on
    `^{field}:` (colon required immediately after the name) is what keeps
    `supersedes:` from matching a `supersedes_in_part:` line.
    """
    block = re.search(rf"^{field}:\s*\n((?:\s+-\s.*\n)+)", fm, re.MULTILINE)
    if block:
        return [line.split("-", 1)[1].strip().strip("\"'") for line in block.group(1).splitlines()]
    inline = re.search(rf"^{field}:\s*\[(.*?)\]\s*$", fm, re.MULTILINE)
    if inline:
        return [v.strip().strip("\"'") for v in inline.group(1).split(",") if v.strip()]
    scalar = re.search(rf"^{field}:\s*(\S+)\s*$", fm, re.MULTILINE)
    if scalar:
        return [scalar.group(1).strip().strip("\"'")]
    return []


def _conflict(rid: str, shape: str, detail: str) -> dict:
    return {
        "id": rid,
        "shape": shape,
        "detail": detail,
        "disposition": _CONFLICT_DISPOSITIONS[shape],
    }


def _status_edge_conflicts(adrs: list[Path]) -> list[dict]:
    """Frontmatter-only contradictions between a record's status and its edges.

    Every finding here is mechanical -- derived from `status` and the five
    supersession-edge fields alone, never from prose (see the module docstring
    on why prose-based heuristics are the wrong tool for a gate). Runs over
    every record, including terminal ones: shapes (b) and (e) are specifically
    about a status/edge pair that disagrees, so excluding terminal records
    would hide the very shapes that name a terminal status as one side of the
    contradiction.

    (a) the same id appears in both `supersedes` and `superseded_by` -- a
        record cannot both supersede and be superseded by the same decision.
    (b) `supersedes_in_part`/`superseded_in_part_by` is non-empty while the
        record's own status is terminal -- a live partial edge has no meaning
        once the record it is attached to no longer constrains work.
    (c) an id in `superseded_in_part_by` names a record that is itself
        `retired`/`rejected` -- the narrower cannot be gone while its edge
        still stands.
    (d) the same id appears in `re_affirmed_by` alongside either
        `superseded_in_part_by` or the full `superseded_by` -- migration
        residue from the pre-partial-supersession encoding, where a
        supersession (full or partial) was *also* recorded as a
        re-affirmation of the very decision it superseded.
    (e) `superseded_by` is set but status is not terminal -- full supersession
        always writes both together, so this pair alone means the edit is
        incomplete.
    """
    records = []
    for adr in adrs:
        text = adr.read_text(encoding="utf-8")
        fm = (_FRONTMATTER.match(text) or [None, ""])[1]
        rid = (re.search(r"^id:\s*(\S+)", fm, re.MULTILINE) or [None, ""])[1].strip()
        status = (_STATUS.search(text) or [None, ""])[1].strip().strip("\"'")
        records.append(
            {
                "id": rid,
                "status": status,
                "supersedes": _parse_edge_ids(fm, "supersedes"),
                "superseded_by": _parse_edge_ids(fm, "superseded_by"),
                "supersedes_in_part": _parse_edge_ids(fm, "supersedes_in_part"),
                "superseded_in_part_by": _parse_edge_ids(fm, "superseded_in_part_by"),
                "re_affirmed_by": _parse_edge_ids(fm, "re_affirmed_by"),
            }
        )
    status_by_id = {r["id"]: r["status"] for r in records}

    findings = []
    for r in records:
        shared_full = set(r["supersedes"]) & set(r["superseded_by"])
        for target in sorted(shared_full):
            findings.append(
                _conflict(r["id"], "a", f"names {target} in both supersedes and superseded_by")
            )

        if r["status"] in _TERMINAL_STATUSES and (
            r["supersedes_in_part"] or r["superseded_in_part_by"]
        ):
            findings.append(
                _conflict(
                    r["id"], "b", f"carries a partial edge while status is terminal ({r['status']})"
                )
            )

        for target in r["superseded_in_part_by"]:
            target_status = status_by_id.get(target)
            if target_status in {"retired", "rejected"}:
                findings.append(
                    _conflict(
                        r["id"], "c", f"{target} narrows this record but is itself {target_status}"
                    )
                )

        superseded_targets = set(r["superseded_in_part_by"]) | set(r["superseded_by"])
        shared_partial_reaffirm = superseded_targets & set(r["re_affirmed_by"])
        for target in sorted(shared_partial_reaffirm):
            findings.append(
                _conflict(
                    r["id"],
                    "d",
                    f"names {target} in both superseded_in_part_by and re_affirmed_by",
                )
            )

        # Excludes targets already reported under (a): a record whose only
        # `superseded_by` id is the one it also `supersedes` is exclusively an
        # (a) contradiction, not an additional (e) finding for the same edge.
        residual_full = set(r["superseded_by"]) - shared_full
        if residual_full and r["status"] not in _TERMINAL_STATUSES:
            findings.append(
                _conflict(
                    r["id"],
                    "e",
                    f"carries superseded_by while status is {r['status']!r}, not terminal",
                )
            )

    return findings


# -- Classification -----------------------------------------------------------


def _withheld_reasons(have_history: bool, lazy_shapes: list[str] | None) -> list[str]:
    """Reasons a dependent class is suppressed rather than defaulted -- see the module docstring."""
    withheld = []
    if not have_history:
        withheld.append(
            "renamed/removed-by-self/removed-by-later: git history unavailable "
            "(shallow clone or not a repository) -- these findings are withheld, "
            "not defaulted to `vanished`"
        )
        withheld.append(
            "reopen_candidates: git history unavailable (shallow clone or not a "
            "repository) -- a retired decision's paths cannot be confirmed as "
            "having been deleted, so none are offered as re-open candidates"
        )
    if lazy_shapes is None:
        withheld.append(
            f"lazy-artifact, and the `vanished` residual that depends on it: could not "
            f"parse {_INVENTORY} under either the project root or the plugin (needs "
            f"{_MIN_INVENTORY_ROWS}+ lifecycle rows) -- withheld, not defaulted"
        )
    return withheld


def _removal_index(
    adrs: list[Path], repo_root: Path
) -> tuple[list[tuple[str, str, set[str], set[str]]], list[str], list[int]]:
    """Removal-intent ADRs (name, date, cited paths, gone paths) plus category/id columns.

    Lets a deletion be attributed to the decision that caused it rather than to
    whichever decision merely mentioned the path.
    """
    removers, categories, adr_ids = [], [], []
    for adr in adrs:
        text = adr.read_text(encoding="utf-8")
        date = (re.search(r"^date:\s*(\S+)", text, re.MULTILINE) or [None, ""])[1]
        title = (re.search(r"^title:\s*(.+)$", text, re.MULTILINE) or [None, ""])[1]
        summary = (re.search(r"^summary:\s*(.+)$", text, re.MULTILINE) or [None, ""])[1]
        categories.append((_CATEGORY.search(text) or [None, ""])[1].strip().strip("\"'"))
        adr_ids.append(int(m.group(1)) if (m := re.match(r"(\d+)", adr.name)) else 0)
        if _REMOVAL_INTENT.search(f"{title} {summary}"):
            paths = set(parse_affected_files(text))
            gone = {p for p in paths if not (repo_root / p).exists()}
            removers.append((adr.name, date, paths, gone))
    return removers, categories, adr_ids


def _scan_references(
    adrs: list[Path],
    repo_root: Path,
    deletions: dict[str, str],
    renames: dict[str, str],
    lazy_shapes: list[str] | None,
    removers: list[tuple[str, str, set[str], set[str]]],
    have_history: bool,
) -> tuple[list[dict], int, list[str], list[dict]]:
    """Classify every unresolved reference; skip terminal ADRs, probing `retired` ones for re-open."""
    findings, scanned, skipped_terminal, reopen = [], 0, [], []
    for adr in adrs:
        text = adr.read_text(encoding="utf-8")
        status = (_STATUS.search(text) or [None, ""])[1].strip().strip("\"'")
        if status in _TERMINAL_STATUSES:
            skipped_terminal.append(adr.name)
            if status == "retired":
                # Prior *absence* is the gate, not mere presence: a decision
                # retired before its subject was ever implemented never had an
                # absence to reverse, and would otherwise re-fire every run
                # (see the module docstring's re-open paragraph).
                returned = [
                    r
                    for r in parse_affected_files(text)
                    if (repo_root / r).exists() and _deletion_date(r, deletions) is not None
                ]
                if returned:
                    reopen.append({"adr": adr.name, "paths_returned": sorted(returned)})
            continue
        for ref in parse_affected_files(text):
            scanned += 1
            static = _classify_static(ref)
            if static is not None:
                # Checked before the existence test on purpose -- an in-flight
                # `.ai-work/` path can still resolve on disk (see `_ephemeral_root`).
                findings.append(_finding(adr.name, ref, *static))
                continue
            if (repo_root / ref).exists():
                continue
            cls, disp, detail = _classify_one(
                adr.name, ref, deletions, renames, lazy_shapes, removers, have_history
            )
            findings.append(_finding(adr.name, ref, cls, disp, detail))
    return findings, scanned, skipped_terminal, reopen


# -- Family envelope (DH01, DH02, DH04, DH05, DH06) ---------------------------


def _dh01_dh02_findings(decay_findings: list[dict]) -> list[dict]:
    """Return only the two family-actionable classes, `check`-tagged.

    `removed-by-later` -> DH01; the three simple-repair classes -> DH02. Every
    other class (`lazy-artifact`, `removed-by-self`, `renamed-by-self`,
    `unclassified`, `vanished`) is dropped here -- it stays a `decay_findings[]`
    member (existing consumers read every class from there), but has no family
    `check` id and must not enter the family-aggregated `findings[]`, which
    `run_check_families.py` buckets strictly by `finding["check"]`.
    """
    tagged = []
    for f in decay_findings:
        if f["decay_class"] == "removed-by-later":
            check = "DH01"
        elif f["decay_class"] in _DH02_DECAY_CLASSES:
            check = "DH02"
        else:
            continue
        tagged.append(
            {
                **f,
                "check": check,
                "severity": "warn",
                "entity": f"{f['adr']}:{f['path']}",
                "message": f"{f['decay_class']} -> {f['disposition']} ({f['detail']})",
            }
        )
    return tagged


def _dh04_findings(reopen: list[dict]) -> list[dict]:
    """One DH04 finding per retired decision whose subject resolves again."""
    findings = []
    for r in reopen:
        paths = ", ".join(r["paths_returned"])
        detail = f"{len(r['paths_returned'])} path(s) resolve again: {paths}"
        findings.append(
            {
                "adr": r["adr"],
                "path": paths,
                "decay_class": "reopen-candidate",
                "disposition": "reopen",
                "detail": detail,
                "check": "DH04",
                "severity": "warn",
                "entity": r["adr"],
                "message": f"retired decision has {detail}",
            }
        )
    return findings


def _dh05_findings(category_mix: dict) -> list[dict]:
    """One Suggested DH05 finding, only on a `widening` verdict."""
    if category_mix.get("verdict") != "widening":
        return []
    post = category_mix["post_adoption"]
    share = post["architectural_share"] or 0.0
    detail = f"architectural share {share:.0%} of {post['n']} post-adoption decisions"
    return [
        {
            "adr": "",
            "path": "",
            "decay_class": "category-mix-widening",
            "disposition": "none",
            "detail": detail,
            "check": "DH05",
            "severity": "suggested",
            "entity": "category_mix",
            "message": f"architectural share is widening: {detail}",
        }
    ]


def _dh06_findings(conflicts: list[dict]) -> list[dict]:
    """One DH06 finding per status/edge contradiction shape (a)-(e)."""
    return [
        {
            "adr": c["id"],
            "path": "",
            "decay_class": "status-edge-conflict",
            "disposition": c["disposition"],
            "detail": c["detail"],
            "check": "DH06",
            "severity": "warn",
            "entity": c["id"],
            "message": f"shape {c['shape']}: {c['detail']} -> {c['disposition']}",
        }
        for c in conflicts
    ]


def _family_skipped(decisions_dir: Path) -> dict[str, dict | None]:
    """All 5 checks skip together -- they share one substrate, the ADR corpus."""
    if decisions_dir.is_dir():
        return dict.fromkeys(CHECK_IDS)
    reason = {"reason": "substrate-absent", "path": str(decisions_dir)}
    return dict.fromkeys(CHECK_IDS, reason)


def _family_examined(
    scanned: int,
    family_findings: list[dict],
    reopen: list[dict],
    skipped_terminal: list[str],
    category_mix: dict,
    adrs: list[Path],
) -> dict[str, dict]:
    """Per-check corpus-size stats -- a measurement, never a verdict."""
    by_check: dict[str, int] = {}
    for f in family_findings:
        check = f.get("check")
        if check:
            by_check[check] = by_check.get(check, 0) + 1
    post = category_mix["post_adoption"]
    return {
        "DH01": {"scanned_references": scanned, "findings": by_check.get("DH01", 0)},
        "DH02": {"scanned_references": scanned, "findings": by_check.get("DH02", 0)},
        "DH04": {"retired": len(skipped_terminal), "findings": by_check.get("DH04", 0)},
        "DH05": {
            "verdict": category_mix["verdict"],
            "post_adoption_n": post["n"],
            "architectural_share": post["architectural_share"],
        },
        "DH06": {"adrs": len(adrs), "findings": by_check.get("DH06", 0)},
    }


def classify(repo_root: Path) -> dict:
    """Classify every unresolved `affected_files` reference in the corpus."""
    decisions_dir = repo_root / ".ai-state" / "decisions"
    adrs = sorted(decisions_dir.glob("[0-9]*.md"))

    have_history = history_available(repo_root)
    deletions = (build_deletion_index(repo_root) or {}) if have_history else {}
    renames = (build_rename_index(repo_root) or {}) if have_history else {}
    lazy_shapes = load_expected_absent_shapes(repo_root)
    withheld = _withheld_reasons(have_history, lazy_shapes)

    removers, categories, adr_ids = _removal_index(adrs, repo_root)
    decay_findings, scanned, skipped_terminal, reopen = _scan_references(
        adrs, repo_root, deletions, renames, lazy_shapes, removers, have_history
    )
    category_mix = _category_mix(categories, adr_ids)
    conflicts = _status_edge_conflicts(adrs)

    # `findings` is the family-aggregated stream `run_check_families.py` buckets
    # strictly by `finding["check"]` -- every entry here MUST carry one. The
    # pre-existing per-reference classification (every decay class, tagged or
    # not) stays under `decay_findings`, untouched, for `--only`/the text report.
    family_findings = (
        _dh01_dh02_findings(decay_findings)
        + _dh04_findings(reopen)
        + _dh05_findings(category_mix)
        + _dh06_findings(conflicts)
    )

    return {
        "scanned_references": scanned,
        "adrs": len(adrs),
        "decay_findings": decay_findings,
        "findings": family_findings,
        "withheld": withheld,
        "skipped_terminal": skipped_terminal,
        "reopen_candidates": reopen,
        "category_mix": category_mix,
        "summary": _summarize(decay_findings),
        "status_edge_conflicts": conflicts,
        "checks": list(CHECK_IDS),
        "skipped": _family_skipped(decisions_dir),
        "examined": _family_examined(
            scanned, family_findings, reopen, skipped_terminal, category_mix, adrs
        ),
        "bound": _DH_BOUND,
    }


def _category_mix(categories: list[str], ids: list[int] | None = None) -> dict:
    """Corpus and recent-window category counts, plus the architectural share.

    A measurement, not a gate. Whether a decision changed the component
    inventory is not derivable from its frontmatter, so the `architectural`
    test cannot be checked here -- but its *effect* can be watched. The signal
    is movement in the recent share, not an absolute threshold: a threshold
    would be a number with no evidence behind it.

    `post_adoption` exists because the recent window cannot yet measure what it
    is read for. The falsifiable test was adopted with no retroactive migration,
    so a fixed 50-decision window is dominated by records authored under the
    *old* rule -- and will read "the test is being ignored" for roughly fifty
    more decisions no matter how authors behave. Reporting the share over
    decisions authored *since* adoption separates the question "is the test
    working?" from "how much pre-adoption history is still in frame?". Early on
    the post-adoption count is small and the share is noisy; `n` is reported
    alongside it so a reader can see when it becomes worth believing.
    """
    recent = categories[-_RECENT_WINDOW:]

    def counts(values: list[str]) -> dict[str, int]:
        out: dict[str, int] = {}
        for value in values:
            out[value or "unset"] = out.get(value or "unset", 0) + 1
        return dict(sorted(out.items()))

    share = recent.count("architectural") / len(recent) if recent else 0.0
    mix = {
        "corpus": counts(categories),
        "recent": counts(recent),
        "recent_window": len(recent),
        "architectural_share_recent": round(share, 3),
        "baseline": _ARCHITECTURAL_BASELINE,
    }
    if ids is not None:
        since = [c for n, c in zip(ids, categories, strict=False) if n > _ADOPTION_ID]
        post_adoption = {
            "since_decision": _ADOPTION_ID,
            "n": len(since),
            "counts": counts(since),
            "architectural_share": (
                round(since.count("architectural") / len(since), 3) if since else None
            ),
        }
        mix["post_adoption"] = post_adoption
        mix["verdict"] = _category_mix_verdict(post_adoption)
    return mix


def _category_mix_verdict(post_adoption: dict) -> str:
    """Classify post-adoption `architectural`-share movement against the baseline.

    A separate function from `_category_mix` on purpose: `adr_health.py` already
    carries a hotspot function per the sentinel's complexity ledger, and folding
    a new classification into it would compound that rather than leave it as a
    later, dedicated cleanup.

    `insufficient-n` holds whenever `post_adoption["n"]` is below the recent
    window, *regardless of the share* -- a sample that small cannot evidence
    either "the test discriminates" or "the test is widening", so the share is
    not consulted at all until enough decisions have been authored under the
    rule. Once `n` clears the window, the comparison is against
    `_ARCHITECTURAL_BASELINE["recent"]` (84%), not `["corpus"]` (72%):
    `adr-authoring-protocols.md § The architectural Test` states "a later run
    showing the recent share below 84% is the test working, and a run at or
    above it is the test being ignored" -- `corpus` is the wider-history
    reference point the same section reports alongside it, not the verdict
    boundary.
    """
    if post_adoption["n"] < _RECENT_WINDOW:
        return "insufficient-n"
    share = post_adoption["architectural_share"]
    if share is not None and share >= _ARCHITECTURAL_BASELINE["recent"]:
        return "widening"
    return "discriminating"


def _finding(adr_name: str, ref: str, cls: str, disp: str, detail: str) -> dict:
    """Build one `findings` entry -- shared shape for every decay class."""
    return {"adr": adr_name, "path": ref, "decay_class": cls, "disposition": disp, "detail": detail}


def _ephemeral_root(ref: str) -> str | None:
    """The ephemeral root `ref` falls under, or None.

    Deliberately a plain prefix match, not `_SHAPE`: an ephemeral reference is
    almost always a concrete, currently-real path (the in-flight document a
    pipeline just wrote), which is exactly why the existence check alone
    cannot catch it.
    """
    return next((root for root in _EPHEMERAL_ROOTS if ref.startswith(root)), None)


def _classify_static(ref: str) -> tuple[str, str, str] | None:
    """Classes decidable from the reference string alone -- no existence check needed.

    Evaluated before the on-disk existence test in `classify()`, not after: an
    `.ai-work/`-shaped reference can still resolve locally (an in-flight pipeline
    document), and the existence short-circuit would otherwise hide it forever.
    Order matters -- a placeholder shape like `.ai-work/<task-slug>/x.md` teaches
    a convention rather than citing a real ephemeral document, so shape wins.
    """
    if _SHAPE.search(ref):
        return "placeholder-shape", "fix-entry", "a path shape, not a concrete path"
    if ref.startswith(("~", "/")):
        return "out-of-repo", "fix-entry", "resolves outside the repository"
    if _ephemeral_root(ref) is not None:
        return (
            "ephemeral-path",
            "fix-entry",
            "ephemeral, gitignored path; cite the persistent artifact it informed",
        )
    return None


def _classify_one(adr_name, ref, deletions, renames, lazy_shapes, removers, have_history):
    """Return (decay_class, disposition, detail) for one unresolved reference."""
    if lazy_shapes is not None and any(_matches_shape(ref, s) for s in lazy_shapes):
        return "lazy-artifact", "none", "artifact-inventory declares absence expected"
    if not have_history:
        return "unclassified", "none", "history unavailable; cause not determined"
    renamed_to = _rename_target(ref, renames)
    if renamed_to:
        return _renamed_verdict(adr_name, ref, renamed_to, removers)
    deleted_on = _deletion_date(ref, deletions)
    if deleted_on:
        return _removed_verdict(adr_name, ref, deleted_on, removers, lazy_shapes)
    return _residual("absent, with no deletion recorded", lazy_shapes)


def _renamed_verdict(adr_name, ref, renamed_to, removers) -> tuple[str, str, str]:
    """The verdict for a reference that a rename moved: the decision that did it, or a repair."""
    # Mirror of `removed-by-self`, and needed for the same reason: the
    # decision that *performed* a rename cites the old path because that is
    # the path it decided about. Reporting "update the path" there asks the
    # record to erase its own subject -- `132-rename-architecture-to-design`
    # flagged for `.ai-state/ARCHITECTURE.md` is the decision working, not
    # decaying. `removers` is already the right index: `_REMOVAL_INTENT`
    # matches `rename` among its verbs, so no second scan is needed -- this
    # branch simply returned before ever consulting it.
    #
    # Intent alone is too weak here, and unlike `removed-by-later` this
    # verdict *silences* a finding rather than ranking candidates for a
    # human, so a false positive hides a genuinely stale path. `036` matches
    # on "**Replac**e hardcoded SPIRIT lens" and `096` on "live-file
    # **migrat**ions"; neither has anything to do with renaming
    # `ARCHITECTURE.md`. The discriminating evidence is that a decision
    # which renamed X to Y also *touched* Y, so Y appears in its own
    # `affected_files` -- true for `132`, false for both impostors. A
    # decision that renamed without listing the target falls through to
    # `renamed`/`update-path`, which is the safe direction: repair, never
    # silence.
    own = next(
        (
            paths
            for name, _, paths, gone in removers
            if name == adr_name and _covers(paths, gone, ref)
        ),
        None,
    )
    if own is not None and renamed_to in own:
        return "renamed-by-self", "none", f"this decision renamed it to {renamed_to}"
    return "renamed", "update-path", f"renamed to {renamed_to}"


def _removed_verdict(adr_name, ref, deleted_on, removers, lazy_shapes) -> tuple[str, str, str]:
    """The verdict for a reference whose file was deleted: its remover, candidates, or residual."""
    owners = [(n, d) for n, d, paths, gone in removers if _covers(paths, gone, ref)]
    if any(n == adr_name for n, _ in owners):
        return "removed-by-self", "none", f"this decision removed it ({deleted_on})"
    if owners:
        # Removal intent is matched broadly, so several decisions can claim the
        # same path. Rank by date proximity to the deletion: the decision that
        # actually caused it is the one closest in time. Naming all of them
        # would make the disposition ("record the supersession link") require
        # the reader to re-do this attribution by hand.
        ranked = [n for n, _ in sorted(owners, key=lambda o: _date_distance(o[1], deleted_on))]
        # Ordering is a hint, not a verdict. Date proximity is a weak proxy
        # for causation -- an unrelated decision landing near the deletion can
        # outrank the real remover -- so candidates are offered for the human
        # disposition step rather than asserted. The CLASS is the reliable
        # part: some decision removed this, and no link records it.
        detail = (
            f"removed {deleted_on}; candidate removers, nearest-dated first: "
            f"{', '.join(ranked)} -- confirm which, then record the link"
        )
        return "removed-by-later", "link-supersession", detail
    return _residual(f"deleted {deleted_on}, no owning decision found", lazy_shapes)


def _residual(detail: str, lazy_shapes: list[str] | None) -> tuple[str, str, str]:
    """The class left once no repair class applied.

    `vanished` asserts something stronger than "nothing matched": it asserts
    every repair class was *tried*, which holds only when every oracle answered.
    With the lifecycle table unavailable, an artifact whose absence that table
    declares expected is indistinguishable from one that genuinely vanished, so
    the honest answer is `unclassified` -- the same answer the history oracle
    already gives when it cannot determine a cause.

    Withholding a class must withhold its members too. Reporting them under
    `retire-candidate` -- the one disposition that removes a decision's standing
    -- while `withheld` says the class was suppressed points the reader in
    precisely the wrong direction, and is the inversion this classifier exists
    to prevent.
    """
    if lazy_shapes is None:
        return (
            "unclassified",
            "none",
            f"{detail}; lifecycle oracle unavailable, so an artifact whose "
            "absence is declared expected cannot be ruled out",
        )
    return "vanished", "retire-candidate", detail


def _covers(paths: set[str], gone: set[str], ref: str) -> bool:
    """Does a removal-intent decision's `affected_files` account for `ref`?

    Containment runs both ways and both directions occur. A decision may cite
    the directory it deleted, or the files inside it, or both -- all the same
    claim of ownership. Matching only downward loses the commoner shape, since
    a removal ADR names the directory it deleted: the memory-subsystem removal
    cites `memory-mcp/` and never `memory-mcp/pyproject.toml`, so ownership of
    that file fell instead to a decision that merely listed it and happened to
    carry a removal verb in its title.

    The upward direction is bounded to *`gone`* -- cited paths that no longer
    resolve. An ancestor that still exists was not removed, so its citer cannot
    own a later deletion beneath it; without the bound, the decision that
    *created* `dashboard_app/` would claim every file ever deleted from it.
    """
    return (
        ref in paths
        or any(p.startswith(_as_prefix(ref)) for p in paths)
        or any(ref.startswith(_as_prefix(p)) for p in gone)
    )


def _date_distance(a: str, b: str) -> int:
    """Absolute day distance between two ISO dates; large when either is absent."""
    try:
        from datetime import date

        d1 = date.fromisoformat(a[:10])
        d2 = date.fromisoformat(b[:10])
    except (ValueError, TypeError):
        return 10**6
    return abs((d1 - d2).days)


def _summarize(findings: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in findings:
        out[f["decay_class"]] = out.get(f["decay_class"], 0) + 1
    return dict(sorted(out.items()))


# -- CLI ----------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ADR reference-decay classifier (advisory).")
    parser.add_argument("--json", action="store_true", help="emit findings as JSON")
    parser.add_argument("--repo-root", help="repository root (defaults to git discovery)")
    parser.add_argument(
        "--class",
        dest="only",
        help="report only this decay class (e.g. removed-by-later)",
    )
    args = parser.parse_args(argv)

    report = classify(resolve_repo_root(args.repo_root, script_dir=SCRIPT_DIR))
    if args.only:
        # Both streams carry `decay_class` on every entry -- family findings
        # inherit it from the decay entry they derive from (DH01/DH02) or set
        # their own (DH04/DH05/DH06) -- so a single `--class` filters both
        # consistently instead of narrowing `decay_findings` while leaving the
        # family `findings` an unfiltered, contradicting view of the corpus.
        report["decay_findings"] = [
            f for f in report["decay_findings"] if f["decay_class"] == args.only
        ]
        report["findings"] = [f for f in report["findings"] if f["decay_class"] == args.only]

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    scanned_adrs = report["adrs"] - len(report["skipped_terminal"])
    print(f"scanned {report['scanned_references']} references across {scanned_adrs} ADRs")
    if report["skipped_terminal"]:
        print(
            f"  skipped {len(report['skipped_terminal'])} at a terminal status "
            f"(decay on a decision that no longer constrains work is expected)"
        )
    for reason in report["withheld"]:
        print(f"  WITHHELD -- {reason}")
    mix = report["category_mix"]
    print(
        f"  architectural: {mix['architectural_share_recent']:.0%} of the last "
        f"{mix['recent_window']} decisions ({mix['recent'].get('architectural', 0)}/"
        f"{mix['recent_window']}); corpus {mix['corpus'].get('architectural', 0)}/"
        f"{sum(mix['corpus'].values())}"
    )
    for candidate in report["reopen_candidates"]:
        print(
            f"  RE-OPEN? {candidate['adr']} is retired, but "
            f"{len(candidate['paths_returned'])} of its paths resolve again: "
            f"{', '.join(candidate['paths_returned'][:3])}"
        )
    for cls, n in report["summary"].items():
        print(f"  {cls:20} {n:4}")
    for c in report["status_edge_conflicts"]:
        print(f"\n  CONFLICT ({c['shape']}) {c['id']}: {c['detail']}\n    {c['disposition']}")
    for f in report["decay_findings"]:
        if f["disposition"] != "none":
            print(
                f"\n  {f['adr']}: {f['path']}\n    {f['decay_class']} -> "
                f"{f['disposition']} ({f['detail']})"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())

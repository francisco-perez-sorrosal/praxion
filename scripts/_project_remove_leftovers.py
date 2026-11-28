"""What a removal leaves for the person: gathered before the run, listed after it.

`plan_leftovers` is pure: from the `LeftoverFacts` it is handed, each leftover with the command
that deletes it. Praxion runs none of them. The gathering (`gather_leftovers`) reads the world once,
before the removal deletes the files it reads, the labels manifest among them.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from pathlib import Path

from _project_answers import Answers
from _project_render import Leftover
from _project_sidecar import sidecar_id_for
from _project_surface import Placement, Remote
from _project_verbs import World
from _sidecar_cli import sidecar_root

WORKTREES_PATH = Path(".claude") / "worktrees"
RECIPES_PATH = Path(".praxion") / "recipes.json"
MANIFEST_PATH = Path(".github") / "labels.yml"
# The `baseline:` block of the labels manifest, the names Praxion's template gave, one flow mapping
# per line; the `additional:` block after it is the project's own and is not read.
_BASELINE_KEY = "baseline:"
_LABEL_ENTRY = re.compile(r'\{\s*name:\s*(?:"([^"]+)"|([^,}\s]+))')
_NO_LABELS_LISTED = "GitHub labels on origin — the manifest names none"


@dataclass(frozen=True)
class LeftoverFacts:
    """What a removal could leave, gathered once. `labels` is `None` for a project with no GitHub
    labels to name, and otherwise the baseline names (empty when the manifest cannot be read)."""

    worktrees: tuple[Path, ...]
    recipes: Path | None
    labels: tuple[str, ...] | None
    sidecar: Path | None


def plan_leftovers(facts: LeftoverFacts) -> tuple[Leftover, ...]:
    """Each leftover with the command that deletes it, from `facts` alone."""
    leftovers = [
        Leftover(f"pipeline worktree {path}", (f"git worktree remove {shlex.quote(str(path))}",))
        for path in facts.worktrees
    ]
    if facts.recipes is not None:
        leftovers.append(_recipes_leftover(facts.recipes))
    if facts.labels is not None:
        leftovers.append(_labels_leftover(facts.labels))
    if facts.sidecar is not None:
        leftovers.append(_sidecar_leftover(facts.sidecar))
    return tuple(leftovers)


def _recipes_leftover(path: Path) -> Leftover:
    return Leftover(f"launcher recipes {path}", (f"rm {shlex.quote(str(path))}",))


def _labels_leftover(names: tuple[str, ...]) -> Leftover:
    if not names:
        return Leftover(_NO_LABELS_LISTED, ("gh label list",))
    deletions = tuple(f"gh label delete {shlex.quote(name)} --yes" for name in names)
    return Leftover("GitHub labels on origin", deletions)


def _sidecar_leftover(path: Path) -> Leftover:
    return Leftover(f"sidecar repository {path}", (f"rm -rf {shlex.quote(str(path))}",))


def baseline_label_names(manifest: str) -> tuple[str, ...]:
    """The names of the labels in a manifest's `baseline:` block, in file order."""
    names: list[str] = []
    in_baseline = False
    for line in manifest.splitlines():
        if line and not line[0].isspace() and not line.startswith("#"):
            in_baseline = line.rstrip() == _BASELINE_KEY
        entry = _LABEL_ENTRY.search(line) if in_baseline else None
        if entry is not None:
            names.append(entry.group(1) or entry.group(2))
    return tuple(names)


def gather_leftovers(world: World, answers: Answers, *, local_only: bool) -> tuple[Leftover, ...]:
    """What the removal leaves, read before it is carried out: the labels manifest is one of the
    files it may delete. `--local-only` leaves the project's own files alone and lists nothing."""
    if local_only:
        return ()
    root = world.snapshot.root
    return plan_leftovers(
        LeftoverFacts(
            worktrees=_pipeline_worktrees(root),
            recipes=_present_file(root / RECIPES_PATH),
            labels=_label_names(world, answers),
            sidecar=_sidecar_repository(root, answers.placement),
        )
    )


def _pipeline_worktrees(root: Path) -> tuple[Path, ...]:
    directory = root / WORKTREES_PATH
    if not directory.is_dir():
        return ()
    return tuple(sorted(path for path in directory.iterdir() if path.is_dir()))


def _present_file(path: Path) -> Path | None:
    return path if path.is_file() else None


def _label_names(world: World, answers: Answers) -> tuple[str, ...] | None:
    """The baseline labels, when the project's contract puts GitHub labels in its scope."""
    selected = world.contract.select(answers, world.snapshot.profile)
    if not any(isinstance(spec.policy, Remote) for spec in selected):
        return None
    try:
        manifest = (world.snapshot.root / MANIFEST_PATH).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ()  # no names: the leftover falls back to listing them on GitHub
    return baseline_label_names(manifest)


def _sidecar_repository(root: Path, placement: Placement) -> Path | None:
    project_id = sidecar_id_for(root, placement)
    return None if project_id is None else sidecar_root() / project_id

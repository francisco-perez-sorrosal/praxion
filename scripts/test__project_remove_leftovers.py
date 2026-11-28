"""What a removal leaves for the person to decide: each leftover with the command that deletes it.
The planning and the listing are pure and tested from values; the removal's own listing runs
in-process over a throwaway repository with a home of its own under `tmp_path`, so nothing here
touches a real checkout or the real home.
"""

from __future__ import annotations

import json
from pathlib import Path

from _exit_contract import EXIT_OK
from _project_remove import LeftoverFacts, baseline_label_names, plan_leftovers
from _project_render import Leftover, leftover_json, leftover_lines

# The helpers of the committed-surfaces tests, which build the same repositories.
from test__project_remove import run, set_up

ROOT = Path("/work/app")
MANIFEST = """\
baseline:
  # --- reporter ---
  - { name: auto-filed,           color: "5319e7", description: "Auto-filed" }
  - { name: "category:agents",    color: "5319e7", description: "Category" }
additional: []
"""


def test_each_pipeline_worktree_is_listed_with_the_command_that_removes_it():
    facts = LeftoverFacts(
        worktrees=(ROOT / ".claude/worktrees/feat-a", ROOT / ".claude/worktrees/feat b"),
        recipes=None,
        labels=None,
        sidecar=None,
    )

    leftovers = plan_leftovers(facts)

    assert [row.what for row in leftovers] == [
        f"pipeline worktree {ROOT / '.claude/worktrees/feat-a'}",
        f"pipeline worktree {ROOT / '.claude/worktrees/feat b'}",
    ]
    assert leftovers[1].commands == (f"git worktree remove '{ROOT / '.claude/worktrees/feat b'}'",)


def test_launcher_recipes_and_github_labels_are_listed_with_the_command_that_deletes_each():
    facts = LeftoverFacts(
        worktrees=(),
        recipes=ROOT / ".praxion/recipes.json",
        labels=("auto-filed", "category:agents"),
        sidecar=None,
    )

    recipes, labels = plan_leftovers(facts)

    assert recipes == Leftover(
        f"launcher recipes {ROOT / '.praxion/recipes.json'}",
        (f"rm {ROOT / '.praxion/recipes.json'}",),
    )
    assert labels.commands == (
        "gh label delete auto-filed --yes",
        "gh label delete category:agents --yes",
    )


def test_labels_the_manifest_does_not_name_point_to_listing_them_on_github():
    facts = LeftoverFacts(worktrees=(), recipes=None, labels=(), sidecar=None)

    (labels,) = plan_leftovers(facts)

    assert labels == Leftover(
        "GitHub labels on origin — the manifest names none", ("gh label list",)
    )


def test_under_sidecar_placement_the_sidecar_repository_is_named_with_its_location_and_command():
    sidecar = Path("/home/me/.praxion/sidecars/app-1a2b")
    facts = LeftoverFacts(worktrees=(), recipes=None, labels=None, sidecar=sidecar)

    (row,) = plan_leftovers(facts)

    assert row.what == f"sidecar repository {sidecar}"
    assert row.commands == (f"rm -rf {sidecar}",)


def test_the_baseline_block_names_the_labels_and_the_project_additional_block_is_not_read():
    assert baseline_label_names(MANIFEST) == ("auto-filed", "category:agents")


def test_a_listing_puts_each_leftover_under_one_heading_with_its_commands_indented():
    rows = (
        Leftover(f"pipeline worktree {ROOT}/.claude/worktrees/a", ("git worktree remove a",)),
        Leftover("GitHub labels on origin", ("gh label delete x --yes", "gh label delete y --yes")),
    )

    assert leftover_lines(rows) == [
        "Left for you to decide (2)",
        f"  pipeline worktree {ROOT}/.claude/worktrees/a",
        "    git worktree remove a",
        "  GitHub labels on origin",
        "    gh label delete x --yes",
        "    gh label delete y --yes",
    ]
    assert leftover_json(rows)[1] == {
        "what": "GitHub labels on origin",
        "commands": ["gh label delete x --yes", "gh label delete y --yes"],
    }
    assert leftover_lines(()) == []


def test_a_removal_lists_what_it_leaves_with_the_command_for_each(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    repo = set_up(home)
    (repo / ".claude" / "worktrees" / "feat-a").mkdir(parents=True)
    (repo / ".praxion").mkdir()
    (repo / ".praxion" / "recipes.json").write_text("{}\n")
    worktree = (repo / ".claude" / "worktrees" / "feat-a").resolve()

    status, out, err = run(home, repo, "remove", "--yes", "--json")

    assert status == EXIT_OK, err
    recipes = (repo / ".praxion" / "recipes.json").resolve()
    assert json.loads(out)["leftovers"] == [
        {"what": f"pipeline worktree {worktree}", "commands": [f"git worktree remove {worktree}"]},
        {"what": f"launcher recipes {recipes}", "commands": [f"rm {recipes}"]},
    ]

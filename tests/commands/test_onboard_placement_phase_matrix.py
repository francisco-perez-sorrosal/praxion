"""What sidecar placement changes in the project contract, capability by capability.

Placement is an answer (`Answers.placement`), not a phase: the contract rows a project is brought
to are the rows of its answers, seen through `sidecar_view` when the project keeps its state in a
sidecar. These tests read that view: which rows a sidecar project is given, where its writes land,
which tracked files it withholds until they are named with `--share`, and which capability it
cannot have at all. Nothing here runs the tool or starts a sidecar; `scripts/test__project_sidecar.py`
owns the view's own invariants and the subprocess surface.
"""

from __future__ import annotations

import re
import sys

import pytest

from tests.consumer_layout import contract as c

sys.path.insert(0, str(c.REPO_ROOT / "scripts"))
import _project_sidecar as sidecar  # noqa: E402
from _project_args import UsageProblem  # noqa: E402
from _project_contract import Contract  # noqa: E402
from _project_surface import Link, SurfaceSpec  # noqa: E402

EXCLUDE_FILE = ".git/info/exclude"
SIDECAR_BLOCK = "claude-md-sidecar-placement"
LOCAL_CAPABILITIES = (
    c.Capability.ARCH,
    c.Capability.ML,
    c.Capability.AAC,
    c.Capability.OBSERVABILITY,
)
# Tracked files a sidecar project is given only when it names them with `--share`.
SHARE_GATED_FILES = {
    c.Capability.QUALITY: {".editorconfig"},
    c.Capability.OBSIDIAN: {".obsidian/app.json"},
    c.Capability.TESTS: {
        "tests/acceptance/README.md",
        "tests/e2e/README.md",
        "tests/declared-deps.toml",
    },
}
SHADOW_LINKS = {
    c.Capability.AAC: {"sidecar-link-architecture", "sidecar-link-fitness"},
    c.Capability.ML: {"sidecar-link-program.md"},
}
EPHEMERAL_ID = re.compile(r"\bdec-(draft-|[0-9]{3}\b)|ARCH_WT_RULING")


def sidecar_answers(*chosen: c.Capability) -> c.Answers:
    capabilities = frozenset({c.Capability.CORE, *chosen})
    return c.Answers(c.Mode.FULL, c.Placement.SIDECAR, capabilities)


def sidecar_view(
    *, team_instructions: bool = False, shares: frozenset[str] = frozenset()
) -> Contract:
    return sidecar.sidecar_view(c.contract(), team_instructions=team_instructions, shares=shares)


def every_optional_capability() -> c.Answers:
    """Every capability a sidecar project can hold; `ci` is refused, so it is left out."""
    return sidecar_answers(*(set(c.Capability) - {c.Capability.CI}))


def rows_of(view: Contract, answers: c.Answers) -> tuple[SurfaceSpec, ...]:
    return view.select(answers, c.Profile.MANAGED)


def row_in(view: Contract, surface_id: str) -> SurfaceSpec:
    return next(spec for spec in view.surfaces if spec.id == surface_id)


def paths_written(rows: tuple[SurfaceSpec, ...]) -> set[str]:
    return {
        spec.policy.path for spec in rows if isinstance(getattr(spec.policy, "path", None), str)
    }


def withheld_by(view: Contract, answers: c.Answers, capability: c.Capability) -> set[str]:
    rows = sidecar.not_installed_rows(view, answers, c.Profile.MANAGED)
    return {row.path for row in rows if row.capability is capability}


# -- Where the state lives ----------------------------------------------------------------------


def test_the_mount_is_ignored_ahead_of_the_links_that_point_into_it():
    exclude = row_in(sidecar_view(), sidecar.EXCLUDE_ROW_ID).policy

    assert exclude.path == EXCLUDE_FILE
    assert exclude.lines[0] == "/.praxion-state/"
    assert set(exclude.lines[1:]) == {
        "/.ai-state",
        "/CLAUDE.local.md",
        "/.claude/settings.local.json",
    }


def test_the_state_skeleton_is_written_through_a_link_into_the_mount():
    view = sidecar_view()

    written = paths_written(rows_of(view, sidecar_answers()))

    assert set(c.ai_state_skeleton()) <= written
    assert row_in(view, "sidecar-link-ai-state").policy == Link(
        ".ai-state", ".praxion-state/.ai-state"
    )


def test_the_merge_driver_is_registered_in_the_clone_and_no_tracked_attributes_file_is_written():
    chosen = {spec.id for spec in rows_of(sidecar_view(), sidecar_answers())}

    assert "merge-driver" in chosen
    assert "gitattributes" not in chosen


# -- The team's tracked files --------------------------------------------------------------------


def test_an_in_repository_project_ignores_in_its_gitignore():
    assert ".gitignore" in paths_written(c.committed_rows(c.CORE_ANSWERS))


def test_a_sidecar_project_leaves_the_teams_gitignore_untouched():
    written = paths_written(rows_of(sidecar_view(), every_optional_capability()))

    assert ".gitignore" not in written


@pytest.mark.parametrize("capability", [c.Capability.ML, c.Capability.OBSIDIAN])
def test_a_capabilitys_ignore_lines_go_to_this_clones_exclude_file(capability):
    rows = rows_of(sidecar_view(), every_optional_capability())

    ignores = [
        spec
        for spec in rows
        if spec.capability is capability and isinstance(spec.policy, c.EnsureLines)
    ]

    assert {spec.policy.path for spec in ignores} == {EXCLUDE_FILE}


@pytest.mark.parametrize(
    ("team_instructions", "path"), [(False, "CLAUDE.md"), (True, "CLAUDE.local.md")]
)
def test_the_blocks_land_in_the_local_file_when_the_team_owns_the_instruction_file(
    team_instructions, path
):
    view = sidecar_view(team_instructions=team_instructions)

    blocks = [
        spec for spec in rows_of(view, sidecar_answers()) if isinstance(spec.policy, c.ManagedBlock)
    ]

    assert {spec.policy.path for spec in blocks} == {path}


def test_only_a_sidecar_project_is_given_the_block_that_names_its_sidecar():
    in_repository = {spec.id for spec in c.contract().select(c.CORE_ANSWERS, c.Profile.MANAGED)}
    in_sidecar = {spec.id for spec in rows_of(sidecar_view(), sidecar_answers())}

    assert SIDECAR_BLOCK in in_sidecar
    assert SIDECAR_BLOCK not in in_repository


# -- The capabilities ----------------------------------------------------------------------------


@pytest.mark.parametrize("capability", SHARE_GATED_FILES)
def test_a_share_gated_capability_writes_no_tracked_file_until_it_is_named(capability):
    answers = sidecar_answers(capability)

    withheld = withheld_by(sidecar_view(), answers, capability)

    assert withheld == SHARE_GATED_FILES[capability]


def test_a_file_named_with_share_is_written_and_no_longer_withheld():
    answers = sidecar_answers(c.Capability.QUALITY)
    view = sidecar_view(shares=frozenset({".editorconfig"}))

    assert ".editorconfig" in paths_written(rows_of(view, answers))
    assert withheld_by(view, answers, c.Capability.QUALITY) == set()


@pytest.mark.parametrize("capability", LOCAL_CAPABILITIES)
def test_a_local_capability_withholds_nothing_from_a_sidecar_project(capability):
    answers = sidecar_answers(capability)

    assert withheld_by(sidecar_view(), answers, capability) == set()


@pytest.mark.parametrize("capability", SHADOW_LINKS)
def test_a_shadowed_capability_lands_in_the_sidecar_through_links(capability):
    rows = rows_of(sidecar_view(), sidecar_answers(capability))

    links = {spec.id for spec in rows if isinstance(spec.policy, Link)} - {
        spec.id for spec in rows_of(sidecar_view(), sidecar_answers())
    }

    assert links == SHADOW_LINKS[capability]


def test_ci_is_refused_because_what_it_writes_is_visible_on_github():
    with pytest.raises(UsageProblem) as refused:
        sidecar.refuse_unplaceable(sidecar_answers(c.Capability.CI))

    assert refused.value.code == "ci-under-sidecar"


def test_a_sidecar_project_is_given_no_ci_row_even_if_it_chose_the_capability():
    chosen = rows_of(sidecar_view(), sidecar_answers(c.Capability.CI))

    assert [spec.id for spec in chosen if spec.capability is c.Capability.CI] == []


# -- The block that names the sidecar -------------------------------------------------------------


def test_the_sidecar_block_ships_in_the_plugin():
    template = c.row(SIDECAR_BLOCK).policy.template

    assert c.missing_assets((template,), c.REPO_ROOT) == ()


def test_the_sidecar_block_cites_no_ephemeral_pipeline_identifier():
    """It ships into every managed project, where such a citation dangles."""
    text = (c.REPO_ROOT / c.row(SIDECAR_BLOCK).policy.template).read_text(encoding="utf-8")

    assert EPHEMERAL_ID.search(text) is None

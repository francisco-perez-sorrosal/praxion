"""Unit tests for `_project_sidecar.py`: the contract as a sidecar project sees it, what a plan
calls for, and `praxion-sidecar` as a subprocess.

The view is built from this checkout's own contract. The subprocess is a stand-in executable that
records how it was called, so the exit-status mapping is judged without a sidecar repository; one
command-line test runs the real tool over a scratch repository and a scratch home.
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
from pathlib import Path

import _project_sidecar as sidecar
import pytest
from _exit_contract import EnvironmentProblem, Refused, UsageError
from _project_answers import Answers
from _project_cli import main
from _project_contract import Contract, load_contract
from _project_plan import Action, ActionVerb, Plan
from _project_stamp import Profile
from _project_surface import (
    Capability,
    EnsureLines,
    Fence,
    JsonEntries,
    JsonSetting,
    ManagedBlock,
    Mode,
    Placement,
    Scope,
)
from _sidecar_link import BLOCK_END, BLOCK_START

SCRIPTS = Path(__file__).resolve().parent
PLUGIN_ROOT = SCRIPTS.parent
TOOL = SCRIPTS / "praxion-project"
SIDECAR_ANSWERS = Answers(Mode.FULL, Placement.SIDECAR, frozenset({Capability.CORE}))
TEAM_INSTRUCTIONS = b"# The team's own notes\n"


@pytest.fixture(scope="module")
def contract() -> Contract:
    return load_contract(PLUGIN_ROOT)


def blocks_of(view: Contract) -> list[ManagedBlock]:
    """The blocks under a heading of the instruction file; a key block of another file is no
    instruction block."""
    return [
        spec.policy
        for spec in view.surfaces
        if isinstance(spec.policy, ManagedBlock) and spec.policy.fence is Fence.HEADING
    ]


# --- the contract as a sidecar project sees it -----------------------------------------------


def test_a_sidecar_view_has_no_attributes_row_and_one_exclude_row_for_the_mount_and_the_links(
    contract,
):
    view = sidecar.sidecar_view(contract, team_instructions=False)

    rows = {spec.id: spec for spec in view.surfaces}
    assert sidecar.ATTRIBUTES_ROW_ID not in rows
    exclude = rows[sidecar.EXCLUDE_ROW_ID]
    assert (exclude.scope, exclude.placements) == (Scope.LOCAL, frozenset({Placement.SIDECAR}))
    assert exclude.policy == EnsureLines(
        ".git/info/exclude",
        "praxion:sidecar",
        ("/.praxion-state/", "/.ai-state", "/CLAUDE.local.md", "/.claude/settings.local.json"),
        (),
    )


def test_a_sidecar_view_puts_every_settings_row_in_the_local_settings_file(contract):
    view = sidecar.sidecar_view(contract, team_instructions=False)

    settings = [
        spec.policy.path
        for spec in view.surfaces
        if isinstance(spec.policy, (JsonEntries, JsonSetting))
        and spec.policy.path.startswith(".claude/settings")
    ]
    assert settings
    assert set(settings) == {sidecar.LOCAL_SETTINGS_PATH}


@pytest.mark.parametrize(
    ("team_instructions", "path"),
    [(False, "CLAUDE.md"), (True, "CLAUDE.local.md")],
    ids=["the sidecar shadows CLAUDE.md", "the team's CLAUDE.md is left alone"],
)
def test_the_blocks_land_in_the_file_the_sidecar_leaves_for_them(contract, team_instructions, path):
    view = sidecar.sidecar_view(contract, team_instructions=team_instructions)

    assert {block.path for block in blocks_of(view)} == {path}


def test_the_view_leaves_the_contract_it_was_made_from_as_it_was(contract):
    before = tuple(contract.surfaces)

    sidecar.sidecar_view(contract, team_instructions=True)

    assert contract.surfaces == before


def test_a_project_is_seen_as_a_sidecar_one_only_when_it_is_or_is_asked_to_be(tmp_path, contract):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)

    in_repo = sidecar.placed_contract(contract, tmp_path, sidecar.SidecarChoices())
    asked = sidecar.placed_contract(contract, tmp_path, sidecar.SidecarChoices("sidecar"))

    assert in_repo is contract
    assert sidecar.EXCLUDE_ROW_ID in {spec.id for spec in asked.surfaces}


# --- what a plan calls for -------------------------------------------------------------------


def plan_of(contract: Contract, *surface_ids: str, verb: ActionVerb = ActionVerb.ADD) -> Plan:
    scopes = {spec.id: spec.scope for spec in contract.surfaces}
    actions = tuple(
        Action(order, surface_id, verb, "path", None, None, scopes[surface_id])
        for order, surface_id in enumerate(surface_ids)
    )
    return Plan(actions, None, "0.70.0", "digest")


@pytest.fixture(scope="module")
def sidecar_rows(contract):
    view = sidecar.sidecar_view(contract, team_instructions=False)
    return view, view.select(SIDECAR_ANSWERS, Profile.MANAGED)


@pytest.mark.parametrize(
    "surface_id", ["sidecar-link-ai-state", sidecar.EXCLUDE_ROW_ID], ids=["a link", "an exclude"]
)
def test_a_plan_that_writes_a_link_or_an_ignore_entry_calls_for_the_sidecar(
    sidecar_rows, surface_id
):
    view, rows = sidecar_rows

    assert sidecar.calls_for_sidecar(plan_of(view, surface_id), rows)


def test_a_plan_of_hooks_and_files_calls_for_no_sidecar(sidecar_rows):
    view, rows = sidecar_rows

    assert not sidecar.calls_for_sidecar(plan_of(view, "hook-pre-commit", "principles"), rows)


def test_a_link_the_plan_only_keeps_calls_for_no_sidecar(sidecar_rows):
    view, rows = sidecar_rows

    kept = plan_of(view, "sidecar-link-ai-state", verb=ActionVerb.KEEP)

    assert not sidecar.calls_for_sidecar(kept, rows)


def test_the_sidecars_name_is_asked_of_a_sidecar_project_only(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "remote", "add", "origin", "git@github.com:acme/billing.git"],
        check=True,
    )

    assert sidecar.sidecar_id_for(tmp_path, Placement.IN_REPO) is None
    assert sidecar.sidecar_id_for(tmp_path, Placement.SIDECAR) == "github.com--acme--billing"


# --- taking the ignore entries out -----------------------------------------------------------

ML_BLOCK_ID = "ml-checkpoint-gitignore"
ML_ANSWERS = Answers(Mode.FULL, Placement.SIDECAR, frozenset({Capability.CORE, Capability.ML}))
ML_HEADING = "# ML training checkpoints (Praxion-managed)"
EXCLUDE_WITH_BOTH = f"""\
mine.log
{BLOCK_START}
/.praxion-state/
/.ai-state
{BLOCK_END}

{ML_HEADING}
runs/
checkpoints/
*.pt
*.bin
*.safetensors
wandb/
mlruns/

theirs.tmp
"""


@pytest.fixture
def exclude_file(tmp_path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    exclude = tmp_path / ".git" / "info" / "exclude"
    exclude.parent.mkdir(exist_ok=True)
    exclude.write_text(EXCLUDE_WITH_BOTH)
    return exclude


def take_out(contract: Contract, exclude: Path, *surface_ids: str) -> None:
    """Carry out a removal plan naming `surface_ids` over the project holding `exclude`."""
    view = sidecar.sidecar_view(contract, team_instructions=False)
    actions = tuple(
        Action(order, surface_id, ActionVerb.REMOVE, sidecar.EXCLUDE_PATH, None, None, Scope.LOCAL)
        for order, surface_id in enumerate(surface_ids)
    )
    plan = Plan(actions, None, "0.70.0", "digest")
    rows = view.select(ML_ANSWERS, Profile.MANAGED)
    sidecar.take_out_ignores(plan, rows, view, exclude.parents[2])


def test_taking_out_the_ignores_removes_the_fence_and_the_entries_and_keeps_every_other_line(
    exclude_file, contract
):
    take_out(contract, exclude_file, sidecar.EXCLUDE_ROW_ID, ML_BLOCK_ID)

    assert exclude_file.read_text() == "mine.log\n\ntheirs.tmp\n"


def test_taking_out_the_ignores_leaves_an_entry_block_the_plan_does_not_name(
    exclude_file, contract
):
    take_out(contract, exclude_file, sidecar.EXCLUDE_ROW_ID)

    kept = exclude_file.read_text()
    assert BLOCK_START not in kept
    assert f"{ML_HEADING}\nruns/\n" in kept


def test_a_plan_with_no_ignore_to_take_out_writes_nothing(exclude_file, contract):
    take_out(contract, exclude_file, "hook-pre-commit")

    assert exclude_file.read_text() == EXCLUDE_WITH_BOTH


# --- `praxion-sidecar`, as a subprocess ------------------------------------------------------


def stand_in(plugin_root: Path, *, status: int, said: str = "") -> Path:
    """A `praxion-sidecar` that writes its arguments and directory to `called`, the `HOME` it was
    started with to `home_seen`, and exits."""
    tool = plugin_root / "scripts" / sidecar.SIDECAR_TOOL
    tool.parent.mkdir(parents=True)
    called = plugin_root / "called"
    tool.write_text(
        "#!/bin/sh\n"
        f'echo "$PWD $*" > "{called}"\n'
        f'echo "$HOME" > "{plugin_root}/home_seen"\n'
        f"cat <<'SAID' >&2\n{said}\nSAID\n"
        f"exit {status}\n"
    )
    tool.chmod(0o755)
    return called


@pytest.mark.parametrize(
    ("first_setup", "verb"),
    [(True, "init"), (False, "link")],
    ids=["a first setup creates the sidecar", "a set-up project is linked again"],
)
def test_the_sidecar_is_started_in_the_project_with_the_verb_the_setup_needs(
    tmp_path, first_setup, verb
):
    project = tmp_path / "project"
    project.mkdir()
    called = stand_in(tmp_path / "plugin", status=0)

    sidecar.set_up_sidecar(project, tmp_path / "plugin", first_setup=first_setup)

    assert called.read_text().split() == [str(project.resolve()), verb, "--quiet"]


def test_the_sidecar_is_started_in_the_environment_of_the_run_not_the_process(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("HOME", str(tmp_path / "process-home"))
    stand_in(tmp_path / "plugin", status=0)

    sidecar.set_up_sidecar(
        tmp_path,
        tmp_path / "plugin",
        first_setup=True,
        environ={"HOME": str(tmp_path / "run-home")},
    )

    assert (tmp_path / "plugin" / "home_seen").read_text().strip() == str(tmp_path / "run-home")


def test_a_first_setup_hands_the_sidecar_its_shadows_and_shares(tmp_path):
    called = stand_in(tmp_path / "plugin", status=0)
    options = sidecar.sidecar_options(
        answers_with(), sidecar.SidecarChoices("sidecar", ("fitness/",), ("docs/architecture.md",))
    )

    sidecar.set_up_sidecar(tmp_path, tmp_path / "plugin", first_setup=True, options=options)

    assert called.read_text().split()[1:] == [
        "init",
        "--shadow",
        "docs/architecture.md",
        "--share",
        "fitness/",
        "--quiet",
    ]


@pytest.mark.parametrize(
    ("status", "error"),
    [(2, UsageError), (3, Refused), (4, EnvironmentProblem), (1, EnvironmentProblem)],
)
def test_each_status_of_the_sidecar_stops_the_run_with_the_same_status(tmp_path, status, error):
    stand_in(tmp_path / "plugin", status=status, said="It stopped.")

    with pytest.raises(error) as stopped:
        sidecar.set_up_sidecar(tmp_path, tmp_path / "plugin", first_setup=True)

    assert stopped.value.status in (2, 3, 4)
    assert stopped.value.cause == "It stopped."


def test_a_refusal_of_the_sidecar_keeps_its_cause_its_reason_and_its_commands_apart(tmp_path):
    said = (
        "Refusing to init: the sidecar already belongs to acme.\n"
        "init creates a sidecar.\n"
        "Pick an explicit id:  praxion-sidecar init --id x\n"
        "Or link it:  praxion-sidecar link"
    )
    stand_in(tmp_path / "plugin", status=3, said=said)

    with pytest.raises(sidecar.SidecarRefused) as stopped:
        sidecar.set_up_sidecar(tmp_path, tmp_path / "plugin", first_setup=True)

    assert stopped.value.cause == "the sidecar already belongs to acme."
    assert stopped.value.why == "init creates a sidecar."
    assert stopped.value.fixes == (
        "Pick an explicit id:  praxion-sidecar init --id x",
        "Or link it:  praxion-sidecar link",
    )


def test_a_sidecar_that_cannot_be_started_is_an_environment_problem(tmp_path):
    with pytest.raises(sidecar.SidecarUnavailable, match="cannot be run"):
        sidecar.set_up_sidecar(tmp_path, tmp_path / "no-plugin", first_setup=True)


# --- through the command line, with the real `praxion-sidecar` -------------------------------


@pytest.fixture
def scratch_home(tmp_path, monkeypatch) -> Path:
    """A home of its own, and a git identity: the sidecar the command starts reads both from the
    process's environment, not from the `environ` the command line is handed."""
    home = tmp_path / "home"
    home.mkdir()
    for name, value in {
        "HOME": str(home),
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }.items():
        monkeypatch.setenv(name, value)
    return home


def team_repository(root: Path, files: dict[str, bytes]) -> Path:
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    for name, content in files.items():
        (root / name).write_bytes(content)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(root), "commit", "-q", "--no-verify", "-m", "start"], check=True
    )
    return root


def run(root: Path, home: Path, *words: str) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    environ = {"HOME": str(home)}
    status = main(list(words), tool_path=TOOL, cwd=root, environ=environ, stdout=out, stderr=err)
    return status, out.getvalue() + err.getvalue()


def porcelain(root: Path) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def digest_of_tree(directory: Path) -> str:
    """The files under `directory`, git's own bookkeeping aside, as one digest."""
    files = sorted(p for p in directory.rglob("*") if p.is_file() and ".git" not in p.parts)
    each = {
        str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files
    }
    return json.dumps(each, sort_keys=True)


def test_a_teams_own_instruction_file_stays_byte_identical_and_its_blocks_go_to_the_local_one(
    tmp_path, scratch_home
):
    root = team_repository(tmp_path / "team", {"CLAUDE.md": TEAM_INSTRUCTIONS})

    status, said = run(root, scratch_home, "apply", "--placement", "sidecar")

    assert status == 0, said
    assert (root / "CLAUDE.md").read_bytes() == TEAM_INSTRUCTIONS
    assert "## Praxion Sidecar Placement" in (root / "CLAUDE.local.md").read_text()
    assert porcelain(root) == ""


def test_the_sidecar_block_names_the_sidecar_the_project_has(tmp_path, scratch_home):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})

    status, said = run(root, scratch_home, "apply", "--placement", "sidecar")

    assert status == 0, said
    (named,) = (scratch_home / ".praxion" / "sidecars").iterdir()
    assert f"~/.praxion/sidecars/{named.name}" in (root / "CLAUDE.md").read_text()
    assert "<sidecar-id>" not in (root / "CLAUDE.md").read_text()


def test_a_sidecar_set_up_in_a_run_with_its_own_home_lands_under_that_home_only(
    tmp_path, scratch_home, monkeypatch
):
    decoy = tmp_path / "process-home"
    decoy.mkdir()
    monkeypatch.setenv("HOME", str(decoy))
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})

    status, said = run(root, scratch_home, "apply", "--placement", "sidecar")

    assert status == 0, said
    assert len(list((scratch_home / ".praxion" / "sidecars").iterdir())) == 1
    assert not (decoy / ".praxion").exists()


def test_running_apply_and_upgrade_again_leaves_the_sidecar_as_it_was(tmp_path, scratch_home):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})
    run(root, scratch_home, "apply", "--placement", "sidecar")
    (sidecar_repository,) = (scratch_home / ".praxion" / "sidecars").iterdir()
    before = digest_of_tree(sidecar_repository)

    applied, _ = run(root, scratch_home, "apply")
    upgraded, said = run(root, scratch_home, "upgrade")

    assert (applied, upgraded) == (0, 0), said
    assert digest_of_tree(sidecar_repository) == before
    assert porcelain(root) == ""


def test_a_plan_that_is_not_the_approved_one_creates_no_sidecar(tmp_path, scratch_home):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})
    not_the_plans_digest = f"sha256:{'0' * 64}"

    status, said = run(
        root, scratch_home, "apply", "--placement", "sidecar", "--expect", not_the_plans_digest
    )

    assert status == 3, said
    assert not (scratch_home / ".praxion").exists()
    assert not (root / ".praxion-state").exists()


# --- the capability table of sidecar placement -----------------------------------------------

EVERY_PLACEABLE = ("arch", "quality", "tests", "aac", "ml", "obsidian")


def answers_with(*capabilities: Capability) -> Answers:
    return Answers(Mode.FULL, Placement.SIDECAR, frozenset({Capability.CORE, *capabilities}))


def paths_of(rows) -> set[str]:
    return {getattr(spec.policy, "path", None) for spec in rows}


def selected_rows(view: Contract, capability: Capability) -> dict:
    return {spec.id: spec for spec in view.select(answers_with(capability), Profile.MANAGED)}


def test_a_tracked_file_is_withheld_unless_it_is_shared_or_recorded(contract):
    unshared = sidecar.sidecar_view(contract, team_instructions=False)
    shared = sidecar.sidecar_view(
        contract, team_instructions=False, shares=frozenset({".editorconfig"})
    )
    recorded = sidecar.sidecar_view(
        contract, team_instructions=False, recorded=frozenset({"quality-editorconfig"})
    )

    assert ".editorconfig" in paths_of(unshared.withheld) - paths_of(unshared.surfaces)
    assert ".editorconfig" in paths_of(shared.surfaces) - paths_of(shared.withheld)
    assert ".editorconfig" in paths_of(recorded.surfaces) - paths_of(recorded.withheld)


def test_the_withheld_files_are_listed_once_each_under_the_capability_that_writes_them(contract):
    view = sidecar.sidecar_view(contract, team_instructions=False)

    rows = sidecar.not_installed_rows(view, answers_with(Capability.OBSIDIAN), Profile.MANAGED)

    assert [(row.capability, row.path) for row in rows] == [
        (Capability.CORE, ".claude/praxion-rules.yaml.example"),
        (Capability.OBSIDIAN, ".obsidian/app.json"),
    ]


def test_a_capabilitys_ignore_block_goes_to_this_clones_exclude_file(contract):
    view = sidecar.sidecar_view(contract, team_instructions=False)

    rows = selected_rows(view, Capability.ML)

    checkpoints = rows["ml-checkpoint-gitignore"]
    assert (checkpoints.scope, checkpoints.policy.path) == (Scope.LOCAL, ".git/info/exclude")
    assert rows["sidecar-link-program.md"].policy.path == "program.md"
    assert "sidecar-exclude-ml" not in rows


def test_aac_is_shadowed_into_the_sidecar_and_its_links_kept_out_of_the_index(contract):
    view = sidecar.sidecar_view(contract, team_instructions=False)

    rows = selected_rows(view, Capability.AAC)

    links = {rows[f"sidecar-link-{name}"].policy.path for name in ("architecture", "fitness")}
    assert links == {"architecture", "fitness"}
    assert "sidecar-exclude-aac" not in rows, "the sidecar's own exclude block keeps the links out"
    assert "fitness/README.md" not in paths_of(view.withheld)


def test_the_sidecar_is_set_up_with_the_shadows_aac_needs_and_the_shares_it_links():
    choices = sidecar.SidecarChoices(
        "sidecar", (".editorconfig", "fitness/"), ("docs/architecture.md",)
    )

    options = sidecar.sidecar_options(answers_with(Capability.AAC), choices)

    assert options == (
        "--shadow",
        "docs/architecture.md",
        "--shadow",
        "architecture/",
        "--share",
        "fitness/",
    )


def test_ml_is_set_up_with_its_program_file_shadowed_into_the_sidecar():
    options = sidecar.sidecar_options(
        answers_with(Capability.ML), sidecar.SidecarChoices("sidecar")
    )

    assert options == ("--shadow", "program.md")


def test_ci_under_sidecar_placement_is_refused_naming_the_local_hook_chain():
    with pytest.raises(UsageError) as refused:
        sidecar.refuse_unplaceable(answers_with(Capability.CI))

    assert "local hook chain" in refused.value.why


@pytest.mark.parametrize(
    ("asked", "shares", "code"),
    [(None, [".editorconfig"], "needs-sidecar"), ("sidecar", ["nowhere.txt"], "unknown-share")],
    ids=["a project in its repository", "a path no setup writes"],
)
def test_a_share_a_sidecar_setup_cannot_honour_is_a_usage_error(
    tmp_path, contract, asked, shares, code
):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)

    with pytest.raises(UsageError) as refused:
        sidecar.placed_contract(contract, tmp_path, sidecar.SidecarChoices(asked, shares))

    assert refused.value.code == code


def test_a_sidecar_setup_naming_no_share_leaves_nothing_to_commit_whatever_it_chooses(
    tmp_path, scratch_home
):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})
    chosen = [word for capability in EVERY_PLACEABLE for word in ("--with", capability)]

    applied, said = run(root, scratch_home, "apply", "--placement", "sidecar", *chosen)
    upgraded, _ = run(root, scratch_home, "upgrade")

    assert (applied, upgraded) == (0, 0), said
    assert "Not installed" in said
    assert porcelain(root) == ""


def test_a_shared_file_is_the_one_thing_left_to_commit_and_it_stays_through_an_upgrade(
    tmp_path, scratch_home
):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})
    sharing = ("--with", "quality", "--share", ".editorconfig")

    applied, said = run(root, scratch_home, "apply", "--placement", "sidecar", *sharing)
    upgraded, _ = run(root, scratch_home, "upgrade")

    assert (applied, upgraded) == (0, 0), said
    assert porcelain(root) == "?? .editorconfig\n"


def test_shadowing_the_architecture_guide_keeps_it_in_the_sidecar(tmp_path, scratch_home):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})
    opting_out = ("--with", "arch", "--shadow", "docs/architecture.md")

    status, said = run(root, scratch_home, "apply", "--placement", "sidecar", *opting_out)

    assert status == 0, said
    assert (root / "docs" / "architecture.md").is_symlink()
    assert porcelain(root) == ""


@pytest.mark.parametrize(
    "asked",
    [("--shadow", "docs/architecture.md"), ("--share", "CLAUDE.local.md")],
    ids=["a shadow of a shared path", "a share of a linked path"],
)
def test_a_choice_only_a_first_setup_honours_is_refused_once_the_sidecar_is_set_up(
    tmp_path, scratch_home, asked
):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})
    run(root, scratch_home, "apply", "--placement", "sidecar")

    status, said = run(root, scratch_home, "apply", *asked)

    assert status == 2, said
    assert f"{asked[0]} {asked[1]} is chosen when a sidecar is first set up" in said


def test_repeating_the_first_setup_with_the_same_shadow_is_up_to_date(tmp_path, scratch_home):
    root = team_repository(tmp_path / "plain", {"README.md": b"# plain\n"})
    first = ("apply", "--placement", "sidecar", "--shadow", "docs/architecture.md")
    run(root, scratch_home, *first)

    status, said = run(root, scratch_home, *first)

    assert status == 0, said
    assert "Up to date" in said, said

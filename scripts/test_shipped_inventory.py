"""Tests of `shipped_inventory.toml` as it stands in the tree: what its head says is true of the
files it points at, and that each entry says what onboarding does with its file. The rules the
parser holds any inventory to are in `test__shipped_inventory.py`.

What onboarding writes is derived the way onboarding decides it: `praxion-project plan --json`
for a scratch project of each stack gives (surface, destination) pairs, `load_contract` joins each
surface to the shipped template it is made from, and the dry run of each installer a row of the
contract names covers what the plan leaves to it."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import NamedTuple

import _contract_aac as aac
import _contract_arch as arch
import _contract_machinery as machinery
import _project_contract
import _shipped_inventory as inv
import install_diagram_kit as diagram_kit
import pytest
from _contract_quality import Stack, detect_stacks
from _project_surface import EnsureLines, HookBlock, HookSlot, JsonEntries, JsonSetting, SurfaceSpec
from _template_doc import installed_text

SCRIPTS = Path(__file__).resolve().parent
INVENTORY_FILE = SCRIPTS / "shipped_inventory.toml"
PLUGIN_ROOT = next(
    parent for parent in Path(__file__).resolve().parents if (parent / aac.AAC_TEMPLATES).is_dir()
)
TEMPLATES_OF_THE_CONTRACT = "claude/project-contract/templates"
SHIPPED_DIRECTORIES = (
    aac.AAC_TEMPLATES,
    "claude/project-baseline",
    TEMPLATES_OF_THE_CONTRACT,
    "skills/python-development/assets",
    "skills/typescript-development/assets",
    "skills/rust-development/assets",
)
PRAXION_PROJECT = "scripts/praxion-project"
SCRATCH_ENVIRONMENT_PREFIXES = ("CLAUDE", "PRAXION_", "GIT_", "XDG_")
XDG_HOMES = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")
COMMAND_TIMEOUT_SECONDS = 120
DRY_RUN_FLAG = "--dry-run"
WOULD_INSTALL = "would install "
RUN_TOOLS = {
    "import-linter",
    "pytest",
    "ruff",
    "biome",
    "typescript",
    "eslint",
    "prettier",
    "rustfmt",
}
PYTHON_STAND_IN_MODULES = {
    "src/stand_in/__init__.py",
    "src/stand_in/api.py",
    "src/stand_in/persistence.py",
}
STARTER_CONTRACT = "fitness/import-linter.cfg"

INVENTORY = inv.load_inventory(INVENTORY_FILE)
STATED = [i for i in INVENTORY.invocations if i.stated_in is not None]
STAND_INS = {stand_in.stack: stand_in for stand_in in INVENTORY.stand_ins}


def installed_starter_contract() -> str:
    """The text onboarding writes at the starter contract's destination."""
    templates = {path: template for _, path, template in aac.FITNESS_FILES}
    template = PLUGIN_ROOT / aac.AAC_TEMPLATES / templates[STARTER_CONTRACT]
    return installed_text(template.read_text(encoding="utf-8"))


# -- What onboarding writes ----------------------------------------------------------------------


class Write(NamedTuple):
    """One shipped file landing in a project: the capability that writes it, and where."""

    shipped: str
    capability: str
    destination: str


ROWS = {spec.id: spec for spec in _project_contract.load_contract(PLUGIN_ROOT).every_row}
CONTRACT_TEMPLATES = {
    path.relative_to(PLUGIN_ROOT).as_posix(): path.read_text(encoding="utf-8")
    for path in sorted((PLUGIN_ROOT / TEMPLATES_OF_THE_CONTRACT).rglob("*"))
    if path.is_file()
}
ARCH_BLOCKS = arch.commit_gate_blocks(
    (PLUGIN_ROOT / arch.ARCH_TEMPLATES).read_text(encoding="utf-8")
)
HOOK_TEMPLATES = {
    machinery.SHIM_NAME: machinery.SHIM_TEMPLATE,
    **dict.fromkeys(machinery.FINALIZE_HOOK_NAMES, machinery.FINALIZE_HOOK_TEMPLATE),
}


def onboarding_writes() -> dict[str, frozenset[Write]]:
    """Per stack, every shipped file onboarding writes into a fresh project of that stack."""
    return {stack.value: _writes_into_a_project_of(stack.value) for stack in Stack}


def _writes_into_a_project_of(stack: str) -> frozenset[Write]:
    with tempfile.TemporaryDirectory() as scratch:
        project, env = _scratch_project(Path(scratch), STAND_INS[stack])
        plan = json.loads(
            _run([PRAXION_PROJECT, "plan", "--profile", "all", "--json"], project, env)
        )
        return frozenset((*_planned_writes(plan), *_installer_writes(plan, project, env)))


def _scratch_project(base: Path, stand_in: inv.StandIn) -> tuple[Path, dict[str, str]]:
    """The stand-in as a repository, run under a home of its own so that no record of this
    machine's managed projects takes part."""
    home, project = base / "home", base / "project"
    home.mkdir()
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(SCRATCH_ENVIRONMENT_PREFIXES)
    }
    env |= {"HOME": str(home), **{name: str(home / name.lower()) for name in XDG_HOMES}}
    for path, text in stand_in.files:
        (project / path).parent.mkdir(parents=True, exist_ok=True)
        (project / path).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "--quiet"], cwd=project, env=env, check=True)
    return project, env


def _run(argv: list[str], cwd: Path, env: dict[str, str]) -> str:
    """Stdout of a script of this checkout. `plan` exits 1 when it has actions to propose, so the
    exit code is not read: a command that printed nothing usable fails the caller's parse."""
    command = [sys.executable, str(PLUGIN_ROOT / argv[0]), *argv[1:]]
    done = subprocess.run(
        command, cwd=cwd, env=env, capture_output=True, text=True, timeout=COMMAND_TIMEOUT_SECONDS
    )
    return done.stdout


def _planned_writes(plan: dict) -> Iterator[Write]:
    """The plan's actions, each joined to the shipped files its surface is made from."""
    root = plan["project"]["root"] + "/"
    for action in plan["actions"]:
        spec = ROWS.get(action["surface"])
        if spec is None:  # the stamp is the plan's own record, no row of the contract
            continue
        for template in _templates_of(spec):
            yield Write(template, spec.capability.value, action["path"].removeprefix(root))


def _templates_of(spec: SurfaceSpec) -> tuple[str, ...]:
    """The shipped files a surface is made from: the template its policy names, the machinery
    template a hook is copied from, the architecture gate block, or else the templates of the
    contract that hold every element the surface ensures."""
    policy = spec.policy
    if (named := getattr(policy, "template", None)) is not None:
        return (named,)
    if isinstance(policy, HookSlot):
        return tuple(filter(None, (HOOK_TEMPLATES.get(policy.name),)))
    if isinstance(policy, HookBlock):
        return (arch.ARCH_TEMPLATES,) if policy.capability_block in ARCH_BLOCKS else ()
    return tuple(path for path, text in CONTRACT_TEMPLATES.items() if _holds(policy, text))


def _holds(policy: object, text: str) -> bool:
    if isinstance(policy, EnsureLines):
        elements = policy.lines
    elif isinstance(policy, JsonEntries):
        elements = tuple(json.dumps(entry)[1:-1] for entry in policy.entries)
    elif isinstance(policy, JsonSetting):
        elements = (json.dumps(policy.pointer.rsplit("/", 1)[1]),)
    else:
        return False
    return bool(elements) and all(element in text for element in elements)


def _installer_writes(plan: dict, project: Path, env: dict[str, str]) -> Iterator[Write]:
    """What the dry run of each installer a contract row names would put in the project."""
    dry_runs = {
        (row["capability"], row["check"])
        for row in plan["external"]
        if row["check"] is not None and row["check"].endswith(DRY_RUN_FLAG)
    }
    for capability, command in sorted(dry_runs):
        _, script, *arguments = shlex.split(command)  # the first word is the interpreter
        assert script.endswith(Path(diagram_kit.__file__).name), (
            f"{command!r} is an installer this test cannot match to templates"
        )
        templates = _diagram_kit_templates(project)
        for line in _run([script, *arguments], PLUGIN_ROOT, env).splitlines():
            destination = line.removeprefix(WOULD_INSTALL)
            if line.startswith(WOULD_INSTALL) and destination in templates:
                yield Write(templates[destination], capability, destination)


def _diagram_kit_templates(project: Path) -> dict[str, str]:
    """Destination to shipped template, for each item of the kit's table made from one."""
    items = diagram_kit.plan(project, PLUGIN_ROOT, PurePosixPath(diagram_kit.DEFAULT_DIAGRAMS_DIR))
    models = {
        (PLUGIN_ROOT / path).read_bytes(): path.as_posix()
        for path in (diagram_kit.STYLE_KIT_TEMPLATE, diagram_kit.EXAMPLE_TEMPLATE)
    }
    by_content = {
        item.path.as_posix(): models[item.content] for item in items if item.content in models
    }
    return {**by_content, diagram_kit.WORKFLOW.as_posix(): diagram_kit.WORKFLOW_TEMPLATE.as_posix()}


def disagreements(entry: inv.Entry, written: dict[str, frozenset[Write]]) -> list[str]:
    """Where `entry` says something about its file that onboarding does not do, one line each,
    naming the shipped file, the stack and the destination.

    A file onboarding writes to several places in one stack is held by the entry to one of them,
    the copy its readers run on; the other slots stay the contract's to name. A stack whose
    writes do not include the entry's own claim is reported with every write the entry leaves
    unsaid."""
    placement = entry.placement
    unfounded, unsaid = [], []
    for stack in sorted({*written, *(placement.stacks if placement else ())}):
        writes = {
            (write.capability, write.destination)
            for write in written.get(stack, ())
            if write.shipped == entry.shipped
        }
        claim = None
        if placement is not None and stack in placement.stacks:
            claim = (placement.capability, placement.destination)
        if claim in writes:
            continue
        if claim is not None:
            unfounded.append(
                f"{entry.shipped}: the entry says {claim[0]} writes it for stack {stack} at "
                f"{claim[1]}, which onboarding does not"
            )
        unsaid.extend(
            f"{entry.shipped}: {capability} writes it for stack {stack} at {destination}, "
            "which the entry does not say"
            for capability, destination in sorted(writes)
        )
    return [*unfounded, *unsaid]


def test_the_head_invokes_each_run_tool_once():
    assert {i.tool for i in INVENTORY.invocations} == RUN_TOOLS
    assert len(INVENTORY.invocations) == len(RUN_TOOLS)


@pytest.mark.parametrize("stack", sorted(stack.value for stack in Stack))
def test_every_stack_the_contract_detects_has_a_stand_in_project(stack):
    assert stack in STAND_INS


def test_no_stand_in_belongs_to_a_stack_the_contract_does_not_detect():
    assert set(STAND_INS) == {stack.value for stack in Stack}


@pytest.mark.parametrize("stack", sorted(STAND_INS))
def test_a_stand_in_shows_onboarding_its_own_stack_and_no_other(stack, tmp_path: Path):
    for path, text in STAND_INS[stack].files:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")

    assert detect_stacks(tmp_path) == {Stack(stack)}


def test_the_python_stand_in_holds_the_package_the_starter_contract_names_and_no_test_package():
    paths = {path for path, _ in STAND_INS["python"].files}

    assert PYTHON_STAND_IN_MODULES <= paths
    assert "tests/__init__.py" not in paths


@pytest.mark.parametrize("invocation", INVENTORY.invocations, ids=lambda i: i.tool)
def test_every_invocation_runs_in_a_stack_that_has_a_stand_in(invocation):
    assert invocation.stack in STAND_INS


@pytest.mark.parametrize("invocation", STATED, ids=lambda i: i.tool)
def test_a_stated_command_is_in_the_shipped_file_that_states_it(invocation):
    text = (PLUGIN_ROOT / invocation.stated_in).read_text(encoding="utf-8")

    missing = [" ".join(argv) for argv in invocation.commands if " ".join(argv) not in text]

    assert missing == [], f"{invocation.stated_in} does not hold {missing}"


def test_a_fill_key_sits_on_a_replace_line_of_the_text_it_fills():
    ((_, names),) = STAND_INS["python"].fill
    lines = installed_starter_contract().splitlines()
    replace_text = "\n".join(line for line in lines if "Replace" in line)

    unplaced = [name for name, _ in names if "{{" + name + "}}" not in replace_text]

    assert unplaced == []


def test_the_python_fill_names_the_package_the_stand_in_holds():
    ((destination, names),) = STAND_INS["python"].fill

    assert destination == STARTER_CONTRACT
    assert dict(names) == {"YOUR_ROOT_PACKAGE": "stand_in"}


def test_the_canary_renames_an_option_the_shipped_starter_contract_sets():
    old, _ = INVENTORY.canary.rename

    options = [line.partition("=")[0].strip() for line in installed_starter_contract().splitlines()]

    assert INVENTORY.canary.destination == STARTER_CONTRACT
    assert old in options


# -- The entries ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def written() -> dict[str, frozenset[Write]]:
    return onboarding_writes()


@pytest.mark.parametrize("entry", INVENTORY.entries, ids=lambda entry: entry.shipped)
def test_an_entry_says_what_onboarding_does_with_its_file(entry, written):
    assert disagreements(entry, written) == []


def test_a_wrong_placement_is_reported_with_its_file_stack_and_destination():
    entry = inv.Entry("a/shipped.cfg", inv.Placement("aac", ("python",), "wrong/place.cfg"), ())
    onboarding = {"python": frozenset({Write("a/shipped.cfg", "aac", "right/place.cfg")})}

    assert disagreements(entry, onboarding) == [
        "a/shipped.cfg: the entry says aac writes it for stack python at wrong/place.cfg, "
        "which onboarding does not",
        "a/shipped.cfg: aac writes it for stack python at right/place.cfg, "
        "which the entry does not say",
    ]


def test_a_file_written_to_several_places_is_held_to_one_of_them():
    placement = inv.Placement("core", ("python",), "hooks/a")
    entry = inv.Entry("a/shipped.sh", placement, ())
    onboarding = {
        "python": frozenset(
            {Write("a/shipped.sh", "core", "hooks/a"), Write("a/shipped.sh", "core", "hooks/b")}
        )
    }

    assert disagreements(entry, onboarding) == []


def test_a_destination_among_several_that_onboarding_never_writes_is_reported():
    placement = inv.Placement("core", ("python",), "hooks/c")
    entry = inv.Entry("a/shipped.sh", placement, ())
    onboarding = {
        "python": frozenset(
            {Write("a/shipped.sh", "core", "hooks/a"), Write("a/shipped.sh", "core", "hooks/b")}
        )
    }

    assert disagreements(entry, onboarding) == [
        "a/shipped.sh: the entry says core writes it for stack python at hooks/c, "
        "which onboarding does not",
        "a/shipped.sh: core writes it for stack python at hooks/a, which the entry does not say",
        "a/shipped.sh: core writes it for stack python at hooks/b, which the entry does not say",
    ]


def test_a_stack_onboarding_writes_the_file_in_is_reported_when_the_entry_leaves_it_out():
    placement = inv.Placement("core", ("python",), "hooks/a")
    entry = inv.Entry("a/shipped.sh", placement, ())
    onboarding = {
        "python": frozenset({Write("a/shipped.sh", "core", "hooks/a")}),
        "rust": frozenset({Write("a/shipped.sh", "core", "hooks/a")}),
    }

    assert disagreements(entry, onboarding) == [
        "a/shipped.sh: core writes it for stack rust at hooks/a, which the entry does not say"
    ]


def test_a_file_onboarding_writes_is_reported_when_its_entry_says_it_writes_nothing():
    entry = inv.Entry("a/shipped.cfg", None, ())
    onboarding = {"rust": frozenset({Write("a/shipped.cfg", "quality", "shipped.cfg")})}

    assert disagreements(entry, onboarding) == [
        "a/shipped.cfg: quality writes it for stack rust at shipped.cfg, "
        "which the entry does not say"
    ]


PLACED = [entry for entry in INVENTORY.entries if entry.placement is not None]


@pytest.mark.parametrize("entry", PLACED, ids=lambda entry: entry.shipped)
def test_a_file_that_is_placed_has_a_reader(entry):
    placement = entry.placement
    assert placement is not None

    assert entry.readers, (
        f"{entry.shipped} is written for stacks {list(placement.stacks)} at "
        f"{placement.destination} but lists no reader"
    )


PINNED = [(e, r) for e in INVENTORY.entries for r in e.readers if isinstance(r, inv.Pinned)]


@pytest.mark.parametrize(
    ("entry", "reader"), PINNED, ids=[f"{e.shipped}::{r.tool}" for e, r in PINNED]
)
def test_a_pin_sits_in_the_file_the_entry_names_and_holds_the_version_it_says(entry, reader):
    text = (PLUGIN_ROOT / reader.pin_location).read_text(encoding="utf-8")

    assert reader.pin_version in text, f"{reader.pin_location} does not hold {reader.pin_version}"


NOT_RUN = [(e, r) for e in INVENTORY.entries for r in e.readers if isinstance(r, inv.NotRun)]


@pytest.mark.parametrize(
    ("entry", "reader"), NOT_RUN, ids=[f"{e.shipped}::{r.tool}" for e, r in NOT_RUN]
)
def test_a_reader_not_run_states_a_reason_that_is_not_a_placeholder(entry, reader):
    assert len(reader.reason.split()) >= inv.MIN_REASON_WORDS, f"{entry.shipped}: {reader.reason!r}"
    assert not inv.PLACEHOLDER_REASON.search(reader.reason), f"{entry.shipped}: {reader.reason!r}"


def shipped_files() -> set[str]:
    return {
        path.relative_to(PLUGIN_ROOT).as_posix()
        for directory in SHIPPED_DIRECTORIES
        for path in (PLUGIN_ROOT / directory).rglob("*")
        if path.is_file()
    }


def test_every_shipped_file_has_an_entry():
    listed = {entry.shipped for entry in INVENTORY.entries}

    unlisted = sorted(shipped_files() - listed)

    assert unlisted == [], f"shipped files with no inventory entry: {unlisted}"


def test_every_entry_names_a_file_that_is_still_shipped():
    on_disk = shipped_files()

    strays = sorted(entry.shipped for entry in INVENTORY.entries if entry.shipped not in on_disk)

    assert strays == [], f"entries naming no file under the shipped directories: {strays}"


def test_every_tool_the_head_runs_has_an_entry_that_marks_it_run():
    run = {r.tool for e in INVENTORY.entries for r in e.readers if isinstance(r, inv.Run)}

    assert run == RUN_TOOLS

"""Unit tests for `_shipped_render.py`: the scrubbed environment, the fill, the leftover scan and
the render of each stack. A fake runner stands in for the processes; the files are real, in a
temporary directory, because they are what the module reads and writes."""

from __future__ import annotations

import ast
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import _shipped_inventory as inv
import _shipped_render as render
import pytest

TREE = Path("/praxion-tree")
STARTER = "claude/aac-templates/fitness-starter.py.tmpl"
CONTRACT = "claude/aac-templates/import-linter.cfg.tmpl"
WORKFLOW = "claude/aac-templates/architecture.yml.tmpl"
STARTER_AT = "fitness/tests/test_starter.py"
CONTRACT_AT = "fitness/import-linter.cfg"
WORKFLOW_AT = ".github/workflows/architecture.yml"

HEAD = """\
schema = 1

[run.ruff]
stack = "python"
installer = "uv"
packages = ["ruff"]
commands = [["ruff", "check", "{check}"]]
check = ["fitness/tests/test_starter.py", "src/"]

[run.pytest]
stack = "python"
installer = "uv"
packages = ["pytest"]
commands = [["pytest", "fitness/tests/"]]
configs = ["fitness/tests/test_starter.py"]

[run.import-linter]
stack = "python"
installer = "uv"
packages = ["import-linter"]
commands = [["lint-imports", "--config", "fitness/import-linter.cfg", "--no-cache"]]
configs = ["fitness/import-linter.cfg"]

[run.tsc]
stack = "js-ts"
installer = "npm"
packages = ["typescript"]
commands = [["tsc", "--noEmit", "-p", "."]]
configs = ["tsconfig.json"]

[stand_in.python]
files = { "pyproject.toml" = "[project]\\nname = 'x'\\n", "src/x/__init__.py" = "x = 1", "src/x/more.py" = "y = 2" }
fill = { "fitness/import-linter.cfg" = { YOUR_ROOT_PACKAGE = "stand_in" } }

[stand_in.js-ts]
files = { "package.json" = "{}" }

[stand_in.go]
files = { "go.mod" = "module x" }

[canary]
destination = "fitness/import-linter.cfg"
invocation = "import-linter"
rename = ["broken_contract_guidance", "description"]
"""

RUN_STARTER = f"""
[[entry]]
shipped = "{STARTER}"
placement = {{ capability = "aac", stacks = ["python"], destination = "{STARTER_AT}" }}
reader = [ {{ tool = "ruff", standing = "run" }}, {{ tool = "pytest", standing = "run" }} ]
"""
RUN_CONTRACT = f"""
[[entry]]
shipped = "{CONTRACT}"
placement = {{ capability = "aac", stacks = ["python"], destination = "{CONTRACT_AT}" }}
reader = [ {{ tool = "import-linter", standing = "run" }} ]
"""
UNPLACED = """
[[entry]]
shipped = "claude/aac-templates/unwritten.tmpl"
reader = [ { tool = "sh", standing = "not run", reason = "written into no project" } ]
"""
NOT_RUN_WORKFLOW = f"""
[[entry]]
shipped = "{WORKFLOW}"
placement = {{ capability = "aac", stacks = ["python"], destination = "{WORKFLOW_AT}" }}
reader = [ {{ tool = "github-actions", standing = "not run", reason = "no run reader of workflows" }} ]
"""

OK = render.CommandResult(0, "")


def inventory(entries: str = "") -> inv.Inventory:
    return inv.parse_inventory(HEAD + entries)


class FakeRunner:
    """Stands in for the processes: records each call, and writes `onboarding` where `apply` runs."""

    def __init__(
        self,
        onboarding: Mapping[str, str] | None = None,
        *,
        git: render.CommandResult = OK,
        apply: Callable[[Path], render.CommandResult] | render.CommandResult = OK,
    ) -> None:
        self.onboarding = onboarding or {}
        self.git = git
        self.apply = apply
        self.calls: list[tuple[tuple[str, ...], Path, dict[str, str]]] = []
        self.at_apply: list[set[str]] = []

    def __call__(self, argv: Sequence[str], cwd: Path, env: Mapping[str, str]):
        self.calls.append((tuple(argv), cwd, dict(env)))
        if argv[0] == "git":
            return self.git
        self.at_apply.append({str(p.relative_to(cwd)) for p in cwd.rglob("*") if p.is_file()})
        result = self.apply(cwd) if callable(self.apply) else self.apply
        if result.returncode == 0:
            for name, text in self.onboarding.items():
                (cwd / name).parent.mkdir(parents=True, exist_ok=True)
                (cwd / name).write_text(text, encoding="utf-8")
        return result

    def applied(self) -> list[Path]:
        return [cwd for argv, cwd, _ in self.calls if argv[0] != "git"]


def render_all(
    tmp_path: Path,
    runner: FakeRunner,
    entries: str = RUN_CONTRACT,
    env: Mapping[str, str] | None = None,
) -> tuple[render.Render, ...]:
    return render.render_stacks(inventory(entries), TREE, tmp_path, env or {"PATH": "/bin"}, runner)


def rendered(tmp_path: Path, runner: FakeRunner, entries: str = RUN_CONTRACT) -> render.Rendered:
    (python,) = (r for r in render_all(tmp_path, runner, entries) if r.stack == "python")
    assert isinstance(python, render.Rendered)
    return python


# -- The environment ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "CLAUDECODE",
        "CLAUDE_CODE_ENTRYPOINT",
        "PRAXION_PROJECT_HANDED_OFF",
        "GIT_DIR",
        "GIT_CONFIG_GLOBAL",
        "ANTHROPIC_API_KEY",
    ],
)
def test_the_environment_drops_every_name_a_scrubbed_prefix_opens(name: str):
    env = render.render_environment({"PATH": "/bin", name: "x"}, Path("/h"))
    assert name not in env


@pytest.mark.parametrize(
    "name", ["PATH", "LANG", "GITHUB_TOKEN", "NOT_GIT_DIR", "MY_CLAUDE", "PRAXION"]
)
def test_the_environment_keeps_path_and_names_that_only_resemble_a_prefix(name: str):
    assert render.render_environment({name: "kept"}, Path("/h"))[name] == "kept"


@pytest.mark.parametrize(
    ("name", "leaf"),
    [
        ("HOME", ""),
        ("XDG_CONFIG_HOME", "xdg_config_home"),
        ("XDG_DATA_HOME", "xdg_data_home"),
        ("XDG_STATE_HOME", "xdg_state_home"),
        ("XDG_CACHE_HOME", "xdg_cache_home"),
    ],
)
def test_the_environment_points_home_and_the_four_xdg_variables_into_the_given_home(
    name: str, leaf: str
):
    inherited = {"HOME": "/real/home", "XDG_CONFIG_HOME": "/real/c", "XDG_DATA_HOME": "/real/d"}
    env = render.render_environment(inherited, Path("/tmp/h"))
    assert Path(env[name]) == Path("/tmp/h") / leaf


def test_the_environment_leaves_the_inherited_mapping_as_it_was():
    inherited = {"PATH": "/bin", "GIT_DIR": "x", "HOME": "/real"}
    render.render_environment(inherited, Path("/h"))
    assert inherited == {"PATH": "/bin", "GIT_DIR": "x", "HOME": "/real"}


def test_the_scrubbed_environment_drops_the_prefixes_and_keeps_the_real_home():
    inherited = {"PATH": "/bin", "HOME": "/real", "GIT_DIR": "x", "ANTHROPIC_API_KEY": "x"}
    assert render.scrubbed_environment(inherited) == {"PATH": "/bin", "HOME": "/real"}


# -- Fill and the placeholder rule ----------------------------------------------------------------


def test_a_declared_placeholder_is_filled_wherever_it_stands():
    text = "root {{NAME}} and {{NAME}}.api"
    assert render.fill(text, (("NAME", "stand_in"),)) == "root stand_in and stand_in.api"


def test_a_value_is_written_as_given_whatever_characters_it_holds():
    assert render.fill("{{NAME}}", (("NAME", r"a\1\g<0>b"),)) == r"a\1\g<0>b"


def test_a_placeholder_nobody_declared_is_left_as_written():
    assert render.fill("{{OTHER}} {{NAME}}", (("NAME", "v"),)) == "{{OTHER}} v"


def test_a_workflow_expression_of_a_declared_name_is_left_as_written():
    assert render.fill("${{NAME}} {{NAME}}", (("NAME", "v"),)) == "${{NAME}} v"


def test_a_scan_names_each_placeholder_once_in_the_order_it_first_appears():
    text = "{{B}} {{A}} {{B}} {{ C }}"
    assert render.placeholders_in(text) == ("{{B}}", "{{A}}", "{{ C }}")


@pytest.mark.parametrize(
    "expression", ["${{ github.sha }}", "${{secrets.TOKEN}}", "${{ matrix.os }}-${{ runner.arch }}"]
)
def test_a_workflow_expression_is_no_placeholder(expression: str):
    assert render.placeholders_in(f"run: echo {expression}") == ()


def test_a_scan_reads_a_placeholder_that_follows_a_workflow_expression():
    assert render.placeholders_in("${{ a }}{{B}}") == ("{{B}}",)


# -- Rendering a stack ----------------------------------------------------------------------------


def test_a_stack_is_made_a_repository_then_onboarded_in_its_own_directory(tmp_path: Path):
    runner = FakeRunner()
    render_all(tmp_path, runner, env={"PATH": "/bin", "HOME": "/the-home"})
    project = tmp_path / "python"
    assert runner.calls[0] == (
        ("git", "init", "-q"),
        project,
        {"PATH": "/bin", "HOME": "/the-home"},
    )
    assert runner.calls[1] == (
        (
            "python3",
            str(TREE / "scripts" / "praxion-project"),
            "apply",
            "-C",
            str(project),
            "--profile",
            "all",
            "--allow-dirty",
            "--json",
        ),
        project,
        {"PATH": "/bin", "HOME": "/the-home"},
    )


def test_the_stand_in_files_are_written_before_onboarding_runs(tmp_path: Path):
    runner = FakeRunner()
    render_all(tmp_path, runner)
    assert runner.at_apply[0] == {"pyproject.toml", "src/x/__init__.py", "src/x/more.py"}
    assert (tmp_path / "python" / "pyproject.toml").read_text(
        encoding="utf-8"
    ) == "[project]\nname = 'x'\n"


def test_only_stacks_a_run_invocation_names_are_rendered(tmp_path: Path):
    runner = FakeRunner()
    results = render_all(tmp_path, runner)
    assert [r.stack for r in results] == ["python", "js-ts"]
    assert not (tmp_path / "go").exists()


def test_a_stack_with_several_invocations_is_rendered_once(tmp_path: Path):
    runner = FakeRunner()
    render_all(tmp_path, runner)
    assert runner.applied().count(tmp_path / "python") == 1


def test_a_failed_onboarding_run_makes_the_stack_not_run_with_the_commands_own_message(
    tmp_path: Path,
):
    runner = FakeRunner(apply=render.CommandResult(3, "refused: the project is not clean\n"))
    results = render_all(tmp_path, runner)
    assert results[0] == render.RenderFailed("python", "refused: the project is not clean")


def test_a_failed_repository_start_fails_the_stack_before_onboarding_runs(tmp_path: Path):
    runner = FakeRunner(git=render.CommandResult(128, "fatal: cannot mkdir"))
    results = render_all(tmp_path, runner)
    assert results[0] == render.RenderFailed("python", "fatal: cannot mkdir")
    assert runner.applied() == []


def test_a_failure_with_no_message_still_says_how_the_command_ended(tmp_path: Path):
    runner = FakeRunner(apply=render.CommandResult(4, "  \n"))
    failure = render_all(tmp_path, runner)[0]
    assert isinstance(failure, render.RenderFailed)
    assert "python3" in failure.message
    assert "4" in failure.message


def test_one_stack_failing_leaves_the_others_rendered(tmp_path: Path):
    runner = FakeRunner(
        apply=lambda cwd: render.CommandResult(1 if cwd.name == "python" else 0, "no")
    )
    python, js = render_all(tmp_path, runner)
    assert isinstance(python, render.RenderFailed)
    assert isinstance(js, render.Rendered)
    assert js.project == tmp_path / "js-ts"


def test_a_stack_the_inventory_gives_no_stand_in_cannot_be_rendered(tmp_path: Path):
    text = HEAD.replace('[stand_in.js-ts]\nfiles = { "package.json" = "{}" }\n', "")
    results = render.render_stacks(inv.parse_inventory(text), TREE, tmp_path, {}, FakeRunner())
    failure = next(r for r in results if r.stack == "js-ts")
    assert failure == render.RenderFailed("js-ts", "the inventory has no [stand_in.js-ts] project")


# -- Fill and leftovers in the rendered project ---------------------------------------------------

CONTRACT_TEXT = "# Replace {{YOUR_ROOT_PACKAGE}}\nroot_packages =\n    {{YOUR_ROOT_PACKAGE}}\n"


def test_a_declared_placeholder_is_filled_in_the_file_onboarding_wrote(tmp_path: Path):
    runner = FakeRunner({CONTRACT_AT: CONTRACT_TEXT})
    result = rendered(tmp_path, runner)
    written = (result.project / CONTRACT_AT).read_text(encoding="utf-8")
    assert written == "# Replace stand_in\nroot_packages =\n    stand_in\n"
    assert result.leftovers == ()


def test_a_placeholder_left_after_filling_is_reported_by_destination_placeholder_and_shipped_file(
    tmp_path: Path,
):
    runner = FakeRunner({CONTRACT_AT: "{{YOUR_ROOT_PACKAGE}} {{ANOTHER}}\n"})
    result = rendered(tmp_path, runner)
    assert result.leftovers == (render.Leftover(CONTRACT_AT, "{{ANOTHER}}", CONTRACT),)


def test_a_workflow_expression_in_a_file_a_reader_reads_is_no_leftover(tmp_path: Path):
    runner = FakeRunner({CONTRACT_AT: "x: ${{ github.sha }}\n", STARTER_AT: "# ${{ secrets.T }}\n"})
    assert rendered(tmp_path, runner, RUN_CONTRACT + RUN_STARTER).leftovers == ()


def test_a_file_no_run_reader_reads_is_not_scanned(tmp_path: Path):
    runner = FakeRunner({CONTRACT_AT: "x\n", WORKFLOW_AT: "{{PROJECT_PATHS_DIAGRAMS}}\n"})
    assert rendered(tmp_path, runner, NOT_RUN_WORKFLOW + RUN_CONTRACT).leftovers == ()


def test_a_file_two_run_readers_read_is_reported_once(tmp_path: Path):
    runner = FakeRunner({CONTRACT_AT: "x\n", STARTER_AT: "{{LEFT}}\n"})
    result = rendered(tmp_path, runner, RUN_STARTER)
    assert result.leftovers == (render.Leftover(STARTER_AT, "{{LEFT}}", STARTER),)


def test_each_leftover_of_each_read_file_is_reported_in_the_order_the_inventory_lists_them(
    tmp_path: Path,
):
    runner = FakeRunner({CONTRACT_AT: "{{ONE}}\n", STARTER_AT: "{{TWO}} {{THREE}}\n"})
    result = rendered(tmp_path, runner, RUN_CONTRACT + RUN_STARTER)
    assert [(found.destination, found.placeholder) for found in result.leftovers] == [
        (CONTRACT_AT, "{{ONE}}"),
        (STARTER_AT, "{{TWO}}"),
        (STARTER_AT, "{{THREE}}"),
    ]


def test_a_file_a_reader_reads_that_onboarding_did_not_write_fails_the_stack(tmp_path: Path):
    results = render_all(tmp_path, FakeRunner({CONTRACT_AT: "x"}), RUN_CONTRACT + RUN_STARTER)
    assert results[0] == render.RenderFailed("python", f"onboarding wrote no {STARTER_AT}")


def test_a_destination_to_fill_that_onboarding_did_not_write_fails_the_stack(tmp_path: Path):
    results = render_all(tmp_path, FakeRunner({}), RUN_STARTER)
    assert results[0] == render.RenderFailed("python", f"onboarding wrote no {CONTRACT_AT}")


def test_a_file_placed_after_one_written_into_no_project_is_still_scanned(tmp_path: Path):
    runner = FakeRunner({CONTRACT_AT: "{{LEFT}}\n"})
    result = rendered(tmp_path, runner, UNPLACED + RUN_CONTRACT)
    assert result.leftovers == (render.Leftover(CONTRACT_AT, "{{LEFT}}", CONTRACT),)


@pytest.fixture
def text_encodings(monkeypatch: pytest.MonkeyPatch) -> list[str | None]:
    """The `encoding` each text write and read of a `Path` is given, recorded as it passes."""
    seen: list[str | None] = []
    write, read = Path.write_text, Path.read_text

    def spy_write(self: Path, data: str, encoding: str | None = None, **rest):
        seen.append(encoding)
        return write(self, data, encoding=encoding, **rest)

    def spy_read(self: Path, encoding: str | None = None, **rest):
        seen.append(encoding)
        return read(self, encoding=encoding, **rest)

    monkeypatch.setattr(Path, "write_text", spy_write)
    monkeypatch.setattr(Path, "read_text", spy_read)
    return seen


def test_every_file_the_render_writes_or_reads_is_utf_8_whatever_the_machines_locale(
    tmp_path: Path, text_encodings: list[str | None]
):
    runner = FakeRunner({CONTRACT_AT: CONTRACT_TEXT})
    rendered(tmp_path, runner)
    assert set(text_encodings) == {"utf-8"}


# -- What the module is not --------------------------------------------------------------------------


PROCESS_MODULES = frozenset({"subprocess", "os", "shutil"})


def imported_modules(source: str | None = None) -> set[str]:
    tree = ast.parse(source if source is not None else Path(render.__file__).read_text("utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.add(node.module or "")
    return found


def top_level(modules: set[str]) -> set[str]:
    """Each import by its first segment, so `import os.path` counts as `os`."""
    return {module.split(".")[0] for module in modules}


def test_the_module_imports_none_of_onboardings_private_modules():
    assert [m for m in imported_modules() if m.startswith(("_project", "_contract"))] == []


def test_the_module_starts_no_process_of_its_own():
    assert top_level(imported_modules()).isdisjoint(PROCESS_MODULES)


@pytest.mark.parametrize(
    "source", ["import os.path", "from os import path", "import subprocess as run"]
)
def test_the_process_guard_catches_a_dotted_from_or_renamed_import(source: str):
    assert not top_level(imported_modules(source)).isdisjoint(PROCESS_MODULES)

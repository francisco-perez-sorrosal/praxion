"""Unit tests for `_shipped_run.py`: how each tool is installed and run, and how a failure to do
either ends. A fake runner stands in for every process and answers from a script; the projects
and the files an install leaves (`uv.lock`, `node_modules`) are real, in a temporary directory."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import _shipped_inventory as inv
import _shipped_outcome as out
import _shipped_render as render
import _shipped_run as shell
import pytest

CONTRACT_AT = "fitness/import-linter.cfg"
STARTER_AT = "fitness/tests/test_starter.py"
CONTRACT = "[importlinter]\nroot_package = stand_in\nbroken_contract_guidance = keep layers apart\n"
UV_LOCK = (
    '[[package]]\nname = "import-linter"\nversion = "2.16"\n\n'
    '[[package]]\nname = "ruff"\nversion = "0.15.1"\n'
)

HEAD = """\
schema = 1

[run.import-linter]
stack = "python"
installer = "uv"
packages = ["import-linter"]
commands = [["lint-imports", "--config", "fitness/import-linter.cfg", "--no-cache"]]
configs = ["fitness/import-linter.cfg"]

[run.ruff]
stack = "python"
installer = "uv"
packages = ["ruff"]
commands = [["ruff", "check", "{check}"], ["ruff", "format", "--check", "{check}"]]
check = ["fitness/tests/test_starter.py", "src/"]

[run.biome]
stack = "js-ts"
installer = "npm"
packages = ["@biomejs/biome"]
commands = [["biome", "check", "."]]
configs = ["biome.json"]

[run.rustfmt]
stack = "rust"
installer = "rustup"
packages = []
commands = [["cargo", "fmt", "--all", "--", "--check"]]
configs = ["rustfmt.toml"]
version_of = "rustfmt"

[stand_in.python]
files = { "pyproject.toml" = "[project]\\nname = 'x'\\n" }

[stand_in.js-ts]
files = { "package.json" = "{}" }

[stand_in.rust]
files = { "Cargo.toml" = "[package]\\nname = 'x'\\n" }

[canary]
destination = "fitness/import-linter.cfg"
invocation = "import-linter"
rename = ["broken_contract_guidance", "description"]

[[entry]]
shipped = "claude/aac-templates/import-linter.cfg.tmpl"
placement = { capability = "aac", stacks = ["python"], destination = "fitness/import-linter.cfg" }
reader = [ { tool = "import-linter", standing = "run" } ]

[[entry]]
shipped = "claude/aac-templates/fitness-starter.py.tmpl"
placement = { capability = "aac", stacks = ["python"], destination = "fitness/tests/test_starter.py" }
reader = [ { tool = "ruff", standing = "run" }, { tool = "likec4", standing = "pinned", pin_location = "claude/aac-templates/architecture.yml.tmpl", pin_version = "1.59.4" } ]

[[entry]]
shipped = "claude/aac-templates/biome.json.tmpl"
placement = { capability = "quality", stacks = ["js-ts"], destination = "biome.json" }
reader = [ { tool = "biome", standing = "run" } ]

[[entry]]
shipped = "claude/aac-templates/rustfmt.toml.tmpl"
placement = { capability = "quality", stacks = ["rust"], destination = "rustfmt.toml" }
reader = [ { tool = "rustfmt", standing = "run" } ]
"""

OK = render.CommandResult(0, "")
ENV = {"PATH": "/usr/bin", "HOME": "/home/me", "XDG_CACHE_HOME": "/cache"}


@dataclass(frozen=True)
class Call:
    argv: tuple[str, ...]
    cwd: Path
    env: dict[str, str]
    timeout: int


Answer = Callable[[Call], render.CommandResult]


class FakeRunner:
    """Records each call and answers by the first rule whose prefix the argv starts with.

    A rule's answer may be a result, an exception to raise, or a function of the call; a call no
    rule matches succeeds with no output.
    """

    def __init__(self, *rules: tuple[tuple[str, ...], render.CommandResult | Exception | Answer]):
        self.rules = rules
        self.calls: list[Call] = []

    def __call__(self, argv: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: int):
        call = Call(tuple(argv), cwd, dict(env), timeout)
        self.calls.append(call)
        for prefix, answer in self.rules:
            if call.argv[: len(prefix)] != prefix:
                continue
            if isinstance(answer, Exception):
                raise answer
            return answer(call) if callable(answer) else answer
        return OK

    def argvs(self) -> list[tuple[str, ...]]:
        return [call.argv for call in self.calls]

    def ran(self, *prefix: str) -> list[Call]:
        return [call for call in self.calls if call.argv[: len(prefix)] == prefix]


def inventory() -> inv.Inventory:
    return inv.parse_inventory(HEAD)


def projects(tmp_path: Path, *stacks: str) -> tuple[render.Rendered, ...]:
    """Real, empty projects; the python one holds the rendered contract the canary mutates."""
    made = []
    for stack in stacks or ("python", "js-ts", "rust"):
        project = tmp_path / "projects" / stack
        project.mkdir(parents=True)
        made.append(render.Rendered(stack, project, ()))
    contract = tmp_path / "projects" / "python" / CONTRACT_AT
    if contract.parent.parent.exists():
        contract.parent.mkdir(parents=True, exist_ok=True)
        contract.write_text(CONTRACT, encoding="utf-8")
    return tuple(made)


def leaves(path: Path, text: str) -> Answer:
    """An answer that writes `text` at `path` under the call's working directory, then succeeds."""

    def write(call: Call) -> render.CommandResult:
        (call.cwd / path).parent.mkdir(parents=True, exist_ok=True)
        (call.cwd / path).write_text(text, encoding="utf-8")
        return OK

    return write


def go(
    tmp_path: Path,
    runner: FakeRunner,
    renders: Sequence[render.Render] | None = None,
    env: Mapping[str, str] = ENV,
    *,
    head: str = HEAD,
    canary_dir: Path | None = None,
) -> shell.Execution:
    chosen = projects(tmp_path) if renders is None else renders
    return shell.execute(
        inv.parse_inventory(head), chosen, env, canary_dir or tmp_path / "canary", runner
    )


def outcome_of(done: shell.Execution, tool: str) -> out.Outcome:
    (found,) = {p.outcome for p in done.pairs if p.tool == tool}
    return found


# -- The install commands -------------------------------------------------------------------------


def test_uv_adds_each_python_tool_to_the_dev_group_as_a_bare_name_in_its_project(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    adds = runner.ran("uv", "add")

    assert [(c.argv, c.cwd) for c in adds] == [
        (("uv", "add", "--dev", "import-linter"), tmp_path / "projects" / "python"),
        (("uv", "add", "--dev", "ruff"), tmp_path / "projects" / "python"),
    ]


def test_npm_installs_each_tool_as_a_dev_dependency_without_audit_or_fund_noise(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    (install,) = runner.ran("npm")

    assert (install.argv, install.cwd) == (
        ("npm", "install", "--save-dev", "--no-audit", "--no-fund", "@biomejs/biome"),
        tmp_path / "projects" / "js-ts",
    )


def test_rustup_installs_the_projects_own_toolchain_by_naming_no_toolchain(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    (install,) = runner.ran("rustup", "toolchain")

    assert (install.argv, install.cwd) == (
        ("rustup", "toolchain", "install"),
        tmp_path / "projects" / "rust",
    )


def test_every_installer_the_inventory_allows_has_an_install_command():
    assert set(shell.INSTALL_COMMANDS) == set(inv.INSTALLERS)


def test_a_pinned_reader_is_never_installed(tmp_path):
    runner = FakeRunner()
    done = go(tmp_path, runner)

    assert not any("likec4" in " ".join(argv) for argv in runner.argvs())
    assert "likec4" not in {pair.tool for pair in done.pairs}


# -- The environment ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "VIRTUAL_ENV",
        "PYTHONPATH",
        "UV_PROJECT_ENVIRONMENT",
        "UV_INDEX_URL",
        "UV_DEFAULT_INDEX",
        "UV_INDEX",
        "UV_EXTRA_INDEX_URL",
        "PIP_INDEX_URL",
        "PIP_EXTRA_INDEX_URL",
        "NPM_CONFIG_REGISTRY",
        "npm_config_registry",
    ],
)
def test_an_installer_does_not_inherit_what_would_steer_it_off_the_live_registries(tmp_path, name):
    runner = FakeRunner()
    go(tmp_path, runner, env={**ENV, name: "somewhere"})

    assert all(name not in call.env for call in runner.calls)


@pytest.mark.parametrize(
    "name", ["UV_FIND_LINKS", "UV_CACHE_DIR", "npm_config_cache", "LANG", "HOME"]
)
def test_an_installer_keeps_the_find_links_the_caches_and_the_rest_of_the_environment(
    tmp_path, name
):
    runner = FakeRunner()
    go(tmp_path, runner, env={**ENV, name: "kept"})

    assert all(call.env[name] == "kept" for call in runner.calls)


def test_rust_runs_in_a_toolchain_home_and_cargo_home_under_the_cache_directory(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    (install,) = runner.ran("rustup", "toolchain")

    assert (install.env["RUSTUP_HOME"], install.env["CARGO_HOME"]) == (
        "/cache/praxion-shipped-check/rustup",
        "/cache/praxion-shipped-check/cargo",
    )


def test_the_cache_directory_falls_back_to_the_dot_cache_of_home():
    assert shell.cache_root({"HOME": "/home/me"}) == Path("/home/me/.cache/praxion-shipped-check")


def test_the_tools_a_python_install_leaves_are_found_first_on_the_path(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    run = runner.ran("lint-imports")[0]

    assert run.env["PATH"].split(":")[:2] == [
        str(tmp_path / "projects" / "python" / ".venv" / "bin"),
        "/usr/bin",
    ]


def test_the_tools_an_npm_install_leaves_are_found_first_on_the_path(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    (run,) = runner.ran("biome")

    assert run.env["PATH"].split(":")[0] == str(
        tmp_path / "projects" / "js-ts" / "node_modules" / ".bin"
    )


# -- Running: the project, the timeout, the files handed over ------------------------------------


def test_every_process_runs_with_the_ten_minute_timeout(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    assert {call.timeout for call in runner.calls} == {600}


def test_each_command_runs_in_the_project_of_its_stack_after_its_install(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    (biome,) = runner.ran("biome")

    assert (biome.argv, biome.cwd) == (("biome", "check", "."), tmp_path / "projects" / "js-ts")


def test_the_check_files_replace_the_lone_check_element_of_every_command(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    assert [call.argv for call in runner.ran("ruff")] == [
        ("ruff", "check", STARTER_AT, "src/"),
        ("ruff", "format", "--check", STARTER_AT, "src/"),
    ]


# -- How a run ends -------------------------------------------------------------------------------


def test_a_tool_whose_commands_exit_zero_passes_at_the_version_it_was_installed_at(tmp_path):
    runner = FakeRunner((("uv", "add"), leaves(Path("uv.lock"), UV_LOCK)))

    done = go(tmp_path, runner)

    assert outcome_of(done, "ruff") == out.Passed("0.15.1", ())


def test_a_passing_tool_that_warns_of_a_deprecation_keeps_the_warning_on_its_pass(tmp_path):
    warning = "DeprecationWarning: --no-cache will go"
    runner = FakeRunner(
        (("uv", "add"), leaves(Path("uv.lock"), UV_LOCK)),
        (("lint-imports",), render.CommandResult(0, f"kept\n{warning}\n")),
    )

    done = go(tmp_path, runner)

    assert outcome_of(done, "import-linter") == out.Passed("2.16", (warning,))


def test_a_tool_that_exits_nonzero_fails_with_its_version_and_its_own_message(tmp_path):
    runner = FakeRunner(
        (("uv", "add"), leaves(Path("uv.lock"), UV_LOCK)),
        (("ruff", "check"), render.CommandResult(1, "src/a.py:1 F401 unused import\n")),
    )

    done = go(tmp_path, runner)

    assert outcome_of(done, "ruff") == out.Failed("0.15.1", "src/a.py:1 F401 unused import")


def test_the_commands_after_a_failing_one_do_not_run(tmp_path):
    runner = FakeRunner((("ruff", "check"), render.CommandResult(1, "bad")))

    go(tmp_path, runner)

    assert runner.ran("ruff", "format") == []


def test_a_command_that_times_out_fails_naming_the_timeout(tmp_path):
    runner = FakeRunner((("biome",), TimeoutError("timed out after 600 s")))

    done = go(tmp_path, runner)

    assert outcome_of(done, "biome") == out.Failed(
        shell.UNKNOWN_VERSION, "biome: timed out after 600 s"
    )


# -- An installer that is missing or fails -------------------------------------------------------


def test_a_missing_installer_leaves_its_tools_not_run_naming_the_tool_and_the_installer(tmp_path):
    runner = FakeRunner((("npm",), FileNotFoundError(2, "No such file or directory")))

    done = go(tmp_path, runner)

    reason = outcome_of(done, "biome")
    assert isinstance(reason, out.NotRun)
    assert "biome" in reason.reason
    assert "npm: [Errno 2] No such file or directory" in reason.reason


def test_a_failed_install_leaves_its_tool_not_run_with_the_installers_own_message(tmp_path):
    runner = FakeRunner(
        (("uv", "add", "--dev", "ruff"), render.CommandResult(2, "No solution found\n"))
    )

    done = go(tmp_path, runner)

    assert outcome_of(done, "ruff") == out.NotRun(
        "ruff could not be installed by uv: No solution found"
    )


def test_a_failed_install_never_runs_its_commands_and_leaves_the_other_tools_to_run(tmp_path):
    runner = FakeRunner((("uv", "add", "--dev", "ruff"), render.CommandResult(2, "no")))

    done = go(tmp_path, runner)

    assert runner.ran("ruff") == []
    assert isinstance(outcome_of(done, "import-linter"), out.Passed)


def test_an_installer_that_prints_nothing_still_gives_a_reason(tmp_path):
    runner = FakeRunner((("rustup", "toolchain"), render.CommandResult(1, "")))

    done = go(tmp_path, runner)

    assert outcome_of(done, "rustfmt") == out.NotRun(
        "rustfmt could not be installed by rustup: the installer ended with an error"
    )


def test_a_stack_that_was_not_rendered_leaves_its_tools_not_run_with_the_renders_message(tmp_path):
    failed = render.RenderFailed("js-ts", "onboarding wrote no biome.json")

    done = go(tmp_path, FakeRunner(), (*projects(tmp_path, "python", "rust"), failed))

    assert outcome_of(done, "biome") == out.NotRun(
        "the js-ts project was not rendered: onboarding wrote no biome.json"
    )


def test_a_stack_the_render_did_not_return_leaves_its_tools_not_run(tmp_path):
    done = go(tmp_path, FakeRunner(), projects(tmp_path, "python", "rust"))

    assert outcome_of(done, "biome") == out.NotRun(
        "the js-ts project was not rendered: it has no stand-in project"
    )


# -- Pairs and versions ---------------------------------------------------------------------------


def test_each_placed_file_pairs_with_each_run_reader_and_shares_the_tools_outcome(tmp_path):
    runner = FakeRunner((("uv", "add"), leaves(Path("uv.lock"), UV_LOCK)))

    done = go(tmp_path, runner)

    assert [(p.file, p.tool) for p in done.pairs] == [
        (CONTRACT_AT, "import-linter"),
        (STARTER_AT, "ruff"),
        ("biome.json", "biome"),
        ("rustfmt.toml", "rustfmt"),
    ]


def test_the_version_of_a_python_tool_is_read_from_the_lock_the_install_wrote(tmp_path):
    runner = FakeRunner((("uv", "add"), leaves(Path("uv.lock"), UV_LOCK)))

    done = go(tmp_path, runner)

    assert dict(done.versions)["import-linter"] == "2.16"


def test_the_version_of_an_npm_tool_is_read_from_its_installed_package_json(tmp_path):
    manifest = json.dumps({"name": "@biomejs/biome", "version": "2.6.9"})
    runner = FakeRunner(
        (("npm",), leaves(Path("node_modules/@biomejs/biome/package.json"), manifest))
    )

    done = go(tmp_path, runner)

    assert dict(done.versions)["biome"] == "2.6.9"


def test_the_version_of_a_rust_tool_is_read_through_rustup_run_of_the_active_toolchain(tmp_path):
    runner = FakeRunner(
        (("rustup", "show"), render.CommandResult(0, "1.95.0-aarch64 (overridden by 'x')\n")),
        (("rustup", "run"), render.CommandResult(0, "rustfmt 1.8.0-stable (abc 2026-01-01)\n")),
    )

    done = go(tmp_path, runner)

    (run,) = runner.ran("rustup", "run")
    assert (run.argv, dict(done.versions)["rustfmt"]) == (
        ("rustup", "run", "1.95.0-aarch64", "rustfmt", "--version"),
        "1.8.0-stable",
    )


def test_a_version_that_cannot_be_read_is_reported_as_unknown_and_the_tool_still_runs(tmp_path):
    done = go(tmp_path, FakeRunner())

    assert outcome_of(done, "ruff") == out.Passed(shell.UNKNOWN_VERSION, ())


def test_a_tool_that_was_not_installed_has_no_version(tmp_path):
    runner = FakeRunner((("uv", "add", "--dev", "ruff"), render.CommandResult(2, "no")))

    done = go(tmp_path, runner)

    assert "ruff" not in dict(done.versions)


# -- The canary -----------------------------------------------------------------------------------


def canary_runs(runner: FakeRunner) -> list[Call]:
    return [call for call in runner.ran("lint-imports") if "canary" in " ".join(call.argv)]


def test_the_canary_runs_the_import_linter_command_on_the_mutant_in_the_canary_directory(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    (canary,) = canary_runs(runner)

    assert canary.argv == (
        "lint-imports",
        "--config",
        str(tmp_path / "canary" / "import-linter.cfg"),
        "--no-cache",
    )


def test_the_canary_contract_is_the_rendered_one_with_the_option_renamed(tmp_path):
    go(tmp_path, FakeRunner())

    mutant = (tmp_path / "canary" / "import-linter.cfg").read_text(encoding="utf-8")

    assert mutant == CONTRACT.replace("broken_contract_guidance", "description")


def test_the_canary_leaves_the_rendered_contract_as_it_was(tmp_path):
    go(tmp_path, FakeRunner())

    kept = (tmp_path / "projects" / "python" / CONTRACT_AT).read_text(encoding="utf-8")

    assert kept == CONTRACT


def test_a_canary_the_tool_rejects_is_rejected_at_the_version_that_judged_it(tmp_path):
    runner = FakeRunner(
        (("uv", "add"), leaves(Path("uv.lock"), UV_LOCK)),
        (
            ("lint-imports", "--config", str(tmp_path / "canary" / "import-linter.cfg")),
            render.CommandResult(1, "unknown option description"),
        ),
    )

    done = go(tmp_path, runner)

    assert done.canary == out.Rejected("2.16")


def test_a_canary_the_tool_accepts_is_accepted_so_the_check_can_say_it_no_longer_bites(tmp_path):
    runner = FakeRunner((("uv", "add"), leaves(Path("uv.lock"), UV_LOCK)))

    done = go(tmp_path, runner)

    assert done.canary == out.Accepted("2.16")


def test_a_canary_whose_tool_could_not_be_installed_is_not_run_with_the_installers_reason(
    tmp_path,
):
    runner = FakeRunner((("uv", "add", "--dev", "import-linter"), render.CommandResult(2, "no")))

    done = go(tmp_path, runner)

    assert done.canary == out.CanaryNotRun("import-linter could not be installed by uv: no")


def test_a_canary_command_that_cannot_start_is_not_run_rather_than_rejected(tmp_path):
    runner = FakeRunner(
        (
            ("lint-imports", "--config", str(tmp_path / "canary" / "import-linter.cfg")),
            FileNotFoundError(2, "No such file or directory"),
        )
    )

    done = go(tmp_path, runner)

    assert done.canary == out.CanaryNotRun("lint-imports: [Errno 2] No such file or directory")


def test_a_rendered_contract_with_no_such_option_is_a_canary_that_cannot_be_built(tmp_path):
    renders = projects(tmp_path)
    (renders[0].project / CONTRACT_AT).write_text("[importlinter]\n", encoding="utf-8")

    done = go(tmp_path, FakeRunner(), renders)

    assert isinstance(done.canary, out.CanaryNotRun)
    assert "the canary contract could not be built" in done.canary.reason


def test_a_render_of_the_canarys_stack_that_failed_leaves_the_canary_not_run(tmp_path):
    failed = render.RenderFailed("python", "git init failed")

    done = go(tmp_path, FakeRunner(), (failed, *projects(tmp_path, "js-ts", "rust")))

    assert done.canary == out.CanaryNotRun("the python project was not rendered: git init failed")


def test_a_command_with_no_config_argument_cannot_carry_the_canary():
    assert shell._pointed_at([("lint-imports", "--no-cache")], "/x") is None


def test_a_trailing_config_option_with_no_value_cannot_carry_the_canary():
    assert shell._pointed_at([("lint-imports", "--config")], "/x") is None


def test_a_canary_command_with_no_config_option_leaves_the_canary_not_run(tmp_path):
    head = HEAD.replace(
        '"lint-imports", "--config", "fitness/import-linter.cfg", ', '"lint-imports", '
    )

    done = go(tmp_path, FakeRunner(), head=head)

    assert done.canary == out.CanaryNotRun("no import-linter command takes --config")


def test_a_config_option_that_is_the_last_but_one_word_is_still_pointed_at_the_canary():
    assert shell._pointed_at([("lint-imports", "--config", "x")], "/c") == (
        "lint-imports",
        "--config",
        "/c",
    )


def test_the_canary_runs_in_the_project_of_the_tool_it_judges(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner)

    (canary,) = canary_runs(runner)

    assert canary.cwd == tmp_path / "projects" / "python"


def test_the_canary_directory_may_already_exist(tmp_path):
    (tmp_path / "canary").mkdir()

    done = go(tmp_path, FakeRunner())

    assert isinstance(done.canary, out.Accepted)


def test_the_canary_directory_may_be_nested_in_directories_that_do_not_exist_yet(tmp_path):
    done = go(tmp_path, FakeRunner(), canary_dir=tmp_path / "scratch" / "deep" / "canary")

    assert isinstance(done.canary, out.Accepted)


# -- The reads that name what was installed ------------------------------------------------------


def test_a_rustup_tool_with_no_version_name_is_read_under_the_tools_own_name(tmp_path):
    head = HEAD.replace('version_of = "rustfmt"\n', "")
    runner = FakeRunner((("rustup", "show"), render.CommandResult(0, "stable-x (default)\n")))

    go(tmp_path, runner, head=head)

    (run,) = runner.ran("rustup", "run")
    assert run.argv == ("rustup", "run", "stable-x", "rustfmt", "--version")


def test_the_rust_version_reads_run_in_the_project_with_the_toolchain_environment(tmp_path):
    runner = FakeRunner((("rustup", "show"), render.CommandResult(0, "stable-x (default)\n")))
    go(tmp_path, runner)

    reads = [*runner.ran("rustup", "show"), *runner.ran("rustup", "run")]

    assert {(call.cwd, call.env["RUSTUP_HOME"]) for call in reads} == {
        (tmp_path / "projects" / "rust", "/cache/praxion-shipped-check/rustup")
    }


def test_a_toolchain_that_cannot_be_shown_leaves_the_version_unknown_and_asks_no_more(tmp_path):
    runner = FakeRunner((("rustup", "show"), render.CommandResult(1, "no active toolchain\n")))

    done = go(tmp_path, runner)

    assert (runner.ran("rustup", "run"), dict(done.versions)["rustfmt"]) == (
        [],
        shell.UNKNOWN_VERSION,
    )


def test_a_tool_whose_version_command_fails_has_an_unknown_version(tmp_path):
    runner = FakeRunner(
        (("rustup", "show"), render.CommandResult(0, "stable-x (default)\n")),
        (("rustup", "run"), render.CommandResult(1, "error: toolchain not installed\n")),
    )

    done = go(tmp_path, runner)

    assert dict(done.versions)["rustfmt"] == shell.UNKNOWN_VERSION


def test_without_a_path_in_the_environment_the_tools_directory_is_the_whole_path(tmp_path):
    runner = FakeRunner()
    go(tmp_path, runner, env={"HOME": "/home/me"})

    (run,) = runner.ran("biome")

    assert run.env["PATH"] == str(tmp_path / "projects" / "js-ts" / "node_modules" / ".bin")


def test_the_cache_directory_falls_back_to_the_current_users_home_when_home_is_unset():
    assert shell.cache_root({}) == Path("~").expanduser() / ".cache" / "praxion-shipped-check"


# -- Text files: where they are read, and how -----------------------------------------------------


def test_each_file_the_shell_reads_or_writes_is_given_utf_8_and_read_where_the_install_left_it(
    tmp_path, monkeypatch
):
    read_at: list[str] = []
    encodings: list[str | None] = []
    real_read, real_write = Path.read_text, Path.write_text

    def read(self, encoding=None, errors=None):
        read_at.append(self.as_posix())
        encodings.append(encoding)
        return real_read(self, encoding=encoding, errors=errors)

    def write(self, data, encoding=None, errors=None, newline=None):
        encodings.append(encoding)
        return real_write(self, data, encoding=encoding, errors=errors, newline=newline)

    monkeypatch.setattr(Path, "read_text", read)
    monkeypatch.setattr(Path, "write_text", write)
    manifest = json.dumps({"version": "2.6.9"})
    runner = FakeRunner(
        (("uv", "add"), leaves(Path("uv.lock"), UV_LOCK)),
        (("npm",), leaves(Path("node_modules/@biomejs/biome/package.json"), manifest)),
    )

    go(tmp_path, runner)

    projects_ = tmp_path.as_posix() + "/projects"
    assert set(encodings) == {"utf-8"}
    assert f"{projects_}/python/uv.lock" in read_at
    assert f"{projects_}/js-ts/node_modules/@biomejs/biome/package.json" in read_at

"""The opt-out census counts declaration sites with `ast`, judges each reason and bounds the total.

Every scenario builds a small repository under `tmp_path` and runs the census over it, in-process
for the readings and through `main` for the exit codes and the report.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.support import opt_out_census as census_module
from tests.support.hermetic import HOME_OPT_OUT, HOST_TOOL_OPT_OUT, OPT_OUTS

REASON = "it reaches the real thing through a stand-in of its own"
HOST = OPT_OUTS[HOST_TOOL_OPT_OUT]
HOME = OPT_OUTS[HOME_OPT_OUT]
PYTEST_CONFIG = '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'


def host(reason: str = REASON) -> str:
    return f"@pytest.mark.{HOST_TOOL_OPT_OUT}(reason={reason!r})"


def write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def repository(tmp_path: Path, config: str = PYTEST_CONFIG) -> Path:
    write(tmp_path, "pyproject.toml", config)
    return tmp_path


def census_of(root: Path, *also: Path) -> census_module.Census:
    return census_module.take_census(root, also)


def test_a_decorator_on_a_function_is_one_declaration_with_its_protection_reason_and_test(tmp_path):
    root = repository(tmp_path)
    write(
        root,
        "tests/test_a.py",
        f"import pytest\n\n\n{host()}\ndef test_reaches_brew():\n    pass\n",
    )

    (declaration,) = census_of(root).declarations

    assert (declaration.path, declaration.line) == ("tests/test_a.py", 4)
    assert (declaration.protection, declaration.reason) == (HOST, REASON)
    assert declaration.problem is None
    assert declaration.tests == ("test_reaches_brew",)


def test_a_decorator_on_a_class_covers_every_test_method_of_it(tmp_path):
    root = repository(tmp_path)
    source = (
        "import pytest\n\n\n"
        f"@pytest.mark.{HOME_OPT_OUT}(reason={REASON!r})\n"
        "class TestHome:\n"
        "    def test_one(self):\n        pass\n\n"
        "    def test_two(self):\n        pass\n\n"
        "    def helper(self):\n        pass\n"
    )
    write(root, "tests/test_a.py", source)

    (declaration,) = census_of(root).declarations

    assert declaration.protection == HOME
    assert declaration.tests == ("TestHome::test_one", "TestHome::test_two")


def test_a_pytestmark_entry_is_a_declaration_covering_the_modules_tests(tmp_path):
    root = repository(tmp_path)
    source = (
        "import pytest\n\n"
        f"pytestmark = [pytest.mark.{HOME_OPT_OUT}(reason={REASON!r}), pytest.mark.slow]\n\n\n"
        "def test_one():\n    pass\n\n\n"
        "class TestTwo:\n    def test_inner(self):\n        pass\n"
    )
    write(root, "tests/test_a.py", source)

    (declaration,) = census_of(root).declarations

    assert declaration.protection == HOME
    assert declaration.tests == ("test_one", "TestTwo::test_inner")


def test_two_markers_on_one_test_are_two_declarations(tmp_path):
    root = repository(tmp_path)
    source = (
        "import pytest\n\n\n"
        f"{host()}\n"
        f"@pytest.mark.{HOME_OPT_OUT}(reason={REASON!r})\n"
        "def test_both():\n    pass\n"
    )
    write(root, "tests/test_a.py", source)

    protections = {d.protection for d in census_of(root).declarations}

    assert protections == {HOST, HOME}


@pytest.mark.parametrize(
    "marker",
    [
        f"@pytest.mark.{HOST_TOOL_OPT_OUT}",
        f"@pytest.mark.{HOST_TOOL_OPT_OUT}()",
        f"@pytest.mark.{HOST_TOOL_OPT_OUT}(reason='')",
        f"@pytest.mark.{HOST_TOOL_OPT_OUT}(reason='TODO')",
        f"@pytest.mark.{HOST_TOOL_OPT_OUT}(reason='n/a')",
        f"@pytest.mark.{HOST_TOOL_OPT_OUT}(reason='...')",
        f"@pytest.mark.{HOST_TOOL_OPT_OUT}(reason=compute())",
    ],
)
def test_a_missing_or_placeholder_reason_fails_the_census(tmp_path, marker):
    root = repository(tmp_path)
    write(root, "tests/test_a.py", f"import pytest\n\n\n{marker}\ndef test_x():\n    pass\n")

    result = census_of(root)

    assert not result.ok
    assert [d.protection for d in result.unreasoned] == [HOST]


def test_a_reason_held_in_a_module_constant_is_read_as_its_text(tmp_path):
    root = repository(tmp_path)
    source = (
        "import pytest\n\n"
        f"WHY = {REASON!r}\n\n\n"
        f"@pytest.mark.{HOST_TOOL_OPT_OUT}(reason=WHY)\n"
        "def test_x():\n    pass\n"
    )
    write(root, "tests/test_a.py", source)

    (declaration,) = census_of(root).declarations

    assert (declaration.reason, declaration.problem) == (REASON, None)


def test_marker_text_inside_a_string_is_not_a_declaration(tmp_path):
    root = repository(tmp_path)
    source = (
        f'PROBE = """\n{host()}\ndef test_probe():\n    pass\n"""\n\n\ndef test_x():\n    pass\n'
    )
    write(root, "tests/test_a.py", source)

    assert census_of(root).declarations == ()


def test_five_declarations_pass_and_six_fail_naming_the_count_and_the_reversal_trigger(tmp_path):
    root = repository(tmp_path)
    for index in range(census_module.MAX_OPT_OUTS):
        write(
            root,
            f"tests/test_{index}.py",
            f"import pytest\n\n\n{host()}\ndef test_x():\n    pass\n",
        )
    at_the_bound = census_of(root)
    write(root, "tests/test_extra.py", f"import pytest\n\n\n{host()}\ndef test_x():\n    pass\n")
    past_the_bound = census_of(root)

    assert at_the_bound.ok
    assert not past_the_bound.ok
    report = census_module.render(past_the_bound)
    assert "6 declarations" in report
    assert "reversal trigger" in report


def test_a_probe_env_directory_a_killed_run_left_is_skipped(tmp_path):
    root = repository(tmp_path)
    write(
        root,
        "tests/_probe_env_abc/test_probe.py",
        f"import pytest\n\n\n{host()}\ndef test_x():\n    pass\n",
    )

    assert census_of(root).declarations == ()


def test_the_pockets_python_files_pattern_selects_what_is_read(tmp_path):
    config = '[tool.pytest.ini_options]\ntestpaths = ["tests"]\npython_files = ["check_*.py"]\n'
    root = repository(tmp_path, config)
    body = f"import pytest\n\n\n{host()}\ndef test_x():\n    pass\n"
    write(root, "tests/check_it.py", body)
    write(root, "tests/test_it.py", body)

    paths = [d.path for d in census_of(root).declarations]

    assert paths == ["tests/check_it.py"]


def test_every_python_pocket_is_read_not_only_the_root(tmp_path):
    root = repository(tmp_path)
    write(root, "inner/pyproject.toml", PYTEST_CONFIG)
    body = f"import pytest\n\n\n{host()}\ndef test_x():\n    pass\n"
    write(root, "tests/test_a.py", body)
    write(root, "inner/tests/test_b.py", body)

    paths = sorted(d.path for d in census_of(root).declarations)

    assert paths == ["inner/tests/test_b.py", "tests/test_a.py"]


def test_the_command_exits_0_and_lists_the_declaration_when_the_census_passes(tmp_path, capsys):
    root = repository(tmp_path)
    write(root, "tests/test_a.py", f"import pytest\n\n\n{host()}\ndef test_x():\n    pass\n")

    exit_code = census_module.main(["--repo-root", str(root)])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert HOST in output
    assert REASON in output
    assert "test_x" in output


def test_the_command_exits_1_naming_the_problem_when_a_reason_is_a_placeholder(tmp_path, capsys):
    root = repository(tmp_path)
    write(root, "tests/test_a.py", f"import pytest\n\n\n{host('TODO')}\ndef test_x():\n    pass\n")

    exit_code = census_module.main(["--repo-root", str(root)])

    assert exit_code == 1
    assert "NOT A REASON" in capsys.readouterr().out


def test_also_adds_the_directorys_files_to_the_census(tmp_path, capsys):
    root = repository(tmp_path / "repository")
    extra = tmp_path / "extra"
    write(extra, "test_probe.py", f"import pytest\n\n\n{host()}\ndef test_probe():\n    pass\n")

    exit_code = census_module.main(["--repo-root", str(root), "--also", str(extra)])

    assert exit_code == 0
    assert "test_probe" in capsys.readouterr().out


def test_json_output_carries_the_count_the_verdict_and_each_declaration(tmp_path, capsys):
    root = repository(tmp_path)
    write(root, "tests/test_a.py", f"import pytest\n\n\n{host()}\ndef test_x():\n    pass\n")

    census_module.main(["--repo-root", str(root), "--json"])

    report = json.loads(capsys.readouterr().out)
    assert (report["count"], report["limit"], report["ok"]) == (1, 5, True)
    assert report["declarations"][0]["tests"] == ["test_x"]

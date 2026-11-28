"""`praxion-project init`: the directory it accepts, the repository it makes, the questions a
person at a terminal is asked and the first steps it ends on. The questions run over a scripted
`ask`; the verb runs in-process over real directories and a real `git init`."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest
from _project_answers import AnswerFlags, DetectedSignals
from _project_cli import main
from _project_init import (
    ask_answers,
    create_repository,
    first_steps,
    refuse_unless_new,
)
from _project_plan import PlanRefused

SCRIPTS = Path(__file__).resolve().parent
TOOL = SCRIPTS / "praxion-project"
STAMP = ".ai-state/.praxion-onboard.json"
NEW_PROJECT = DetectedSignals(True, False, False, False, False)
FIRST_STEPS_CEILING = 10


class Terminal(io.StringIO):
    """A stream that says it is a terminal, so `init` may ask."""

    def isatty(self) -> bool:
        return True


def scripted(*replies: str):
    """An `ask` that answers each question in turn and records the prompts it was given."""
    remaining = list(replies)
    prompts: list[str] = []

    def ask(prompt: str) -> str:
        prompts.append(prompt)
        return remaining.pop(0)

    ask.prompts = prompts  # type: ignore[attr-defined]
    return ask


def never_asked(prompt: str) -> str:
    raise AssertionError(f"nothing should have been asked, got: {prompt}")


def run(cwd: Path, *argv: str, stdin: io.StringIO | None = None) -> tuple[int, str, str]:
    out, err = Terminal() if stdin else io.StringIO(), io.StringIO()
    status = main(
        argv,
        tool_path=TOOL,
        cwd=cwd,
        environ={"HOME": str(cwd)},
        stdin=stdin or io.StringIO(),
        stdout=out,
        stderr=err,
    )
    return status, out.getvalue(), err.getvalue()


def recorded_answers(project: Path) -> dict:
    return json.loads((project / STAMP).read_text())["answers"]


# --- The directory ----------------------------------------------------------------------------


def test_a_directory_that_does_not_exist_is_a_new_project(tmp_path):
    refuse_unless_new(tmp_path / "later")


def test_an_empty_directory_is_a_new_project(tmp_path):
    refuse_unless_new(tmp_path)


def test_a_directory_with_files_is_refused_naming_apply_and_the_onboarding_skill(tmp_path):
    (tmp_path / "main.py").write_text("print('hi')\n")

    with pytest.raises(PlanRefused) as refused:
        refuse_unless_new(tmp_path)

    assert refused.value.status == 3
    assert "apply" in refused.value.fixes[0]
    assert "/onboard-project" in refused.value.fixes[1]


def test_a_path_that_is_a_file_is_refused_as_not_a_directory(tmp_path):
    occupied = tmp_path / "notes.txt"
    occupied.write_text("x\n")

    with pytest.raises(PlanRefused) as refused:
        refuse_unless_new(occupied)

    assert "is not a directory" in refused.value.cause


def test_creating_the_repository_makes_missing_parents_and_stages_nothing(tmp_path):
    target = tmp_path / "deep" / "new-app"

    create_repository(target)

    staged = subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=target,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert (target / ".git").is_dir()
    assert staged == ""


# --- The questions ----------------------------------------------------------------------------


def test_blank_replies_take_the_defaults():
    flags = ask_answers(AnswerFlags(), NEW_PROJECT, scripted("", ""))

    assert (flags.mode, flags.with_capabilities, flags.without_capabilities) == ("full", (), ())


def test_a_capability_list_replaces_the_preselection():
    flags = ask_answers(AnswerFlags(), NEW_PROJECT, scripted("full", "arch,ci"))

    assert flags.with_capabilities == ("ci",)
    assert flags.without_capabilities == ("observability", "tests")


def test_hackathon_mode_ends_the_questions_without_asking_for_capabilities():
    ask = scripted("hackathon")

    flags = ask_answers(AnswerFlags(), NEW_PROJECT, ask)

    assert flags.mode == "hackathon"
    assert len(ask.prompts) == 1


def test_a_reply_naming_something_unknown_is_asked_again():
    ask = scripted(
        "expert",
        "full",
        "",
    )

    flags = ask_answers(AnswerFlags(), NEW_PROJECT, ask)

    assert flags.mode == "full"
    assert "expert" in ask.prompts[1]


def test_nothing_an_option_already_settled_is_asked():
    flags = AnswerFlags(mode="full", with_capabilities=("ci",))

    assert ask_answers(flags, NEW_PROJECT, never_asked) == flags


# --- The first steps --------------------------------------------------------------------------


def test_the_first_steps_are_a_short_block_after_a_blank_line():
    block = first_steps("new app")

    lines = block.split("\n\n")[-1].splitlines()

    assert block.startswith("\n")
    assert 0 < len(lines) <= FIRST_STEPS_CEILING
    assert "cd 'new app'" in block


# --- The verb ---------------------------------------------------------------------------------


def test_init_without_a_terminal_records_the_default_answers_and_ends_with_the_first_steps(
    tmp_path,
):
    status, out, _ = run(tmp_path, "init", "app")

    assert status == 0
    assert out.rstrip().endswith("what you are building")
    assert recorded_answers(tmp_path / "app")["mode"] == "full"


def test_init_with_a_terminal_applies_the_capabilities_the_person_chose(tmp_path):
    status, _, _ = run(tmp_path, "init", "app", stdin=Terminal("full\nobservability\n"))

    assert status == 0
    assert sorted(recorded_answers(tmp_path / "app")["capabilities"]) == ["core", "observability"]


def test_init_in_hackathon_mode_offers_no_optional_capability(tmp_path):
    status, _, _ = run(tmp_path, "init", "app", stdin=Terminal("hackathon\n"))

    assert status == 0
    assert recorded_answers(tmp_path / "app")["mode"] == "hackathon"


def test_init_takes_the_options_it_was_given_without_asking(tmp_path):
    status, _, _ = run(tmp_path, "init", "app", "--profile", "minimal", stdin=Terminal("full\n"))

    assert status == 0
    assert recorded_answers(tmp_path / "app")["capabilities"] == ["core"]


def test_init_refuses_a_directory_with_files_and_changes_nothing(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("x = 1\n")

    status, _, err = run(tmp_path, "init", "app")

    assert status == 3
    assert "apply" in err
    assert sorted(path.name for path in (tmp_path / "app").iterdir()) == ["main.py"]


def test_init_stops_on_an_unusable_option_before_making_the_directory(tmp_path):
    status, _, _ = run(tmp_path, "init", "app", "--mode", "hackathon", "--placement", "sidecar")

    assert status == 2
    assert not (tmp_path / "app").exists()


def test_init_leaves_a_dry_run_unavailable_and_makes_nothing(tmp_path):
    status, _, err = run(tmp_path, "init", "app", "--dry-run")

    assert status == 4
    assert "not available" in err
    assert not (tmp_path / "app").exists()


def test_init_stages_and_commits_nothing(tmp_path):
    run(tmp_path, "init", "app")

    staged = subprocess.run(
        ["git", "status", "--porcelain"], cwd=tmp_path / "app", capture_output=True, text=True
    ).stdout
    assert staged != ""
    assert not [line for line in staged.splitlines() if not line.startswith("??")]

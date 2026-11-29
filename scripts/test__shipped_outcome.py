"""Unit tests for `_shipped_outcome.py`: what each result means. Everything here is a pure function
over text and numbers, so no test needs a fake, a process or a file."""

from __future__ import annotations

import _shipped_outcome as out
import pytest

CONTRACT = """\
# Each contract carries a broken_contract_guidance= field that cites a principle.
[importlinter:contract:independence-example]
name = api must not import persistence
type = independence
broken_contract_guidance = Decouple the layers. CLAUDE.md§Structural Beauty
modules =
    stand_in.api
    stand_in.persistence
"""

UV_LOCK = """\
version = 1

[[package]]
name = "import-linter"
version = "2.16"

[[package]]
name = "typing_extensions"
version = "4.15.0"
"""

BIOME_WARNING = "The use of the recommended field has been deprecated."


def passed(version: str = "1.0", *warnings: str) -> out.Passed:
    return out.Passed(version, warnings)


def pair(outcome: out.Outcome, file: str = "biome.json", tool: str = "biome") -> out.Pair:
    return out.Pair(file, tool, outcome)


# -- classify: the exit code alone decides ----------------------------------------------------------


def test_zero_exit_is_passed_with_the_version_it_ran_at() -> None:
    assert out.classify(0, "all clear\n", "2.6.9") == out.Passed("2.6.9", ())


def test_nonzero_exit_is_failed_with_the_tools_own_message() -> None:
    failed = out.classify(1, "\n  src/a.ts:1 unsorted imports\n", "2.6.9")

    assert failed == out.Failed("2.6.9", "src/a.ts:1 unsorted imports")


def test_failed_output_with_no_error_word_is_still_failed() -> None:
    assert isinstance(out.classify(2, "quiet", "1.0"), out.Failed)


def test_passed_output_full_of_error_words_is_still_passed() -> None:
    assert isinstance(out.classify(0, "error: 0 errors, 0 failed", "1.0"), out.Passed)


# -- deprecations: a warning rides on a pass --------------------------------------------------------


def test_passing_run_carries_its_deprecation_warning_and_stays_passed() -> None:
    result = out.classify(0, f"checked 3 files\n  {BIOME_WARNING}\n", "2.6.9")

    assert result == out.Passed("2.6.9", (BIOME_WARNING,))


def test_deprecation_scan_matches_any_case_and_a_word_start_only() -> None:
    output = "DEPRECATION notice\nDeprecated flag\nundeprecated thing\nnothing here"

    assert out.deprecation_lines(output) == ("DEPRECATION notice", "Deprecated flag")


def test_deprecation_scan_keeps_a_repeated_line_once() -> None:
    assert out.deprecation_lines("deprecated x\ndeprecated x\n") == ("deprecated x",)


def test_deprecations_are_kept_with_file_tool_and_version() -> None:
    pairs = [pair(passed("2.6.9", BIOME_WARNING)), pair(passed("1.0"), tool="tsc")]

    assert out.deprecations_of(pairs) == (
        out.Deprecation("biome.json", "biome", "2.6.9", BIOME_WARNING),
    )


def test_a_failed_or_not_run_pair_contributes_no_deprecation() -> None:
    pairs = [pair(out.Failed("1.0", "deprecated and broken")), pair(out.NotRun("no network"))]

    assert out.deprecations_of(pairs) == ()


# -- the {check} expansion --------------------------------------------------------------------------


def test_check_element_expands_in_place_to_the_files() -> None:
    argv = ("ruff", "check", "{check}", "--quiet")

    assert out.expand_check(argv, ("a.py", "src/")) == ("ruff", "check", "a.py", "src/", "--quiet")


def test_argv_without_the_element_is_unchanged() -> None:
    assert out.expand_check(("tsc", "--noEmit"), ("a.ts",)) == ("tsc", "--noEmit")


# -- version readers over text already in hand ------------------------------------------------------


def test_uv_lock_names_the_version_by_its_normalized_package_name() -> None:
    assert out.uv_lock_version(UV_LOCK, "import-linter") == "2.16"
    assert out.uv_lock_version(UV_LOCK, "Typing-Extensions") == "4.15.0"


def test_uv_lock_without_the_package_has_no_version() -> None:
    assert out.uv_lock_version(UV_LOCK, "ruff") is None


def test_node_modules_package_json_names_the_version() -> None:
    assert out.npm_package_version('{"name": "@biomejs/biome", "version": "2.6.9"}') == "2.6.9"


@pytest.mark.parametrize("text", ["", "not json", "[]", '{"name": "x"}', '{"version": 3}'])
def test_unreadable_package_json_has_no_version(text: str) -> None:
    assert out.npm_package_version(text) is None


def test_rustup_version_line_names_the_version() -> None:
    assert (
        out.rustup_tool_version("rustfmt 1.8.0-stable (17067e9ac6 2025-05-09)\n") == "1.8.0-stable"
    )
    assert out.rustup_tool_version("cargo 1.90.0 (840b83a10 2025-07-30)") == "1.90.0"


def test_rustup_output_that_is_no_version_line_has_no_version() -> None:
    assert out.rustup_tool_version("error: toolchain is not installed") is None


# -- the canary: a mutant and a verdict -------------------------------------------------------------


def test_canary_mutant_renames_the_option_where_it_is_set() -> None:
    mutant = out.canary_mutant(CONTRACT, ("broken_contract_guidance", "description"))

    assert "\ndescription = Decouple the layers." in mutant
    assert "\nbroken_contract_guidance =" not in mutant


def test_canary_mutant_leaves_prose_that_mentions_the_option_alone() -> None:
    mutant = out.canary_mutant(CONTRACT, ("broken_contract_guidance", "description"))

    assert mutant.splitlines()[0] == CONTRACT.splitlines()[0]


def test_canary_mutant_rejects_a_contract_that_sets_no_such_option() -> None:
    with pytest.raises(out.CanaryMutantError, match="broken_contract_guidance"):
        out.canary_mutant(
            "[importlinter]\nroot_packages =\n    x\n", ("broken_contract_guidance", "d")
        )


def test_canary_nonzero_exit_is_rejected_and_zero_exit_is_accepted() -> None:
    assert out.judge_canary(1, "2.16") == out.Rejected("2.16")
    assert out.judge_canary(0, "2.16") == out.Accepted("2.16")


# -- the green rule ---------------------------------------------------------------------------------

GREEN_PAIRS = [pair(passed()), pair(passed("2.0"), tool="tsc")]
REJECTED = out.Rejected("2.16")


def test_every_pair_passed_nothing_left_over_and_canary_rejected_is_green() -> None:
    assert out.is_green(GREEN_PAIRS, [], REJECTED)


def test_a_deprecation_warning_does_not_turn_the_run_red() -> None:
    assert out.is_green([pair(passed("2.6.9", BIOME_WARNING))], [], REJECTED)


@pytest.mark.parametrize(
    "bad", [out.Failed("1.0", "boom"), out.NotRun("its latest release could not be installed")]
)
def test_a_pair_that_did_not_pass_makes_the_run_red(bad: out.Outcome) -> None:
    assert not out.is_green([*GREEN_PAIRS, pair(bad, tool="eslint")], [], REJECTED)


def test_a_leftover_placeholder_makes_the_run_red() -> None:
    assert not out.is_green(GREEN_PAIRS, ["{{YOUR_ROOT_PACKAGE}}"], REJECTED)


@pytest.mark.parametrize("canary", [out.Accepted("2.16"), out.CanaryNotRun("no installer")])
def test_canary_not_rejected_makes_the_run_red(canary: out.CanaryOutcome) -> None:
    assert not out.is_green(GREEN_PAIRS, [], canary)


def test_a_run_that_ran_no_pair_is_not_green() -> None:
    assert not out.is_green([], [], REJECTED)

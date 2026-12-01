"""Tests for `_shared_state_gate.py`: which commits the shared-state judge lets through and which
it refuses.

The judge is given a stand-in for the per-pipeline check, so each branch of its fail-open and
fail-closed split is reached without a machine to disturb: the decision "does this checkout hold an
active reference" is faked at the two functions it reads, and the real one is exercised once over a
scratch repository whose HOME is under `tmp_path`.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import _shared_state_gate as gate  # noqa: E402
import shared_state  # noqa: E402
from _shared_state import UnreadableReferenceError  # noqa: E402
from _shared_state_capture import CommonDirUnresolvedError  # noqa: E402
from _shared_state_report import CAUSE  # noqa: E402
from _shared_state_store import StoreError  # noqa: E402

SLUG = "loop-task"
REPORT = f"{CAUSE}: the machine state shared by every checkout changed (disturbance 1).\nhooks:x\n"


class Spy:
    """A per-pipeline check that records the pipelines it was asked about."""

    def __init__(self, answers: dict[str, object]) -> None:
        self.answers = answers
        self.asked: list[str] = []

    def __call__(self, root: Path, slug: str) -> tuple[int, str]:
        self.asked.append(slug)
        answer = self.answers[slug]
        if isinstance(answer, BaseException):
            raise answer
        return answer  # type: ignore[return-value]


def holding(monkeypatch: pytest.MonkeyPatch, root: Path, slugs: tuple[str, ...]) -> None:
    """Fake the decision: `root` is the checkout and `slugs` hold an active reference."""
    monkeypatch.setattr(gate, "git_toplevel_from_cwd", lambda: root)
    monkeypatch.setattr(gate, "active_references", lambda checkout: slugs)


def judged(capsys: pytest.CaptureFixture[str], check: Spy) -> tuple[int, str, str]:
    code = gate.judge_commit(check)
    out = capsys.readouterr()
    return code, out.out, out.err


# -- Fail open: every failure up to the decision passes ------------------------------------------


def test_a_directory_that_is_no_checkout_passes_without_a_check(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(gate, "git_toplevel_from_cwd", lambda: None)
    spy = Spy({})

    code, out, err = judged(capsys, spy)

    assert (code, out, err) == (gate.EXIT_PASS, "", "")
    assert spy.asked == []


def test_a_plugin_cache_root_passes_without_a_check(monkeypatch, capsys, tmp_path):
    cache = tmp_path / "home" / "plugins" / "cache" / "owner" / "praxion" / "1.0"
    holding(monkeypatch, cache, (SLUG,))
    spy = Spy({SLUG: (1, REPORT)})

    code, out, _ = judged(capsys, spy)

    assert (code, out) == (gate.EXIT_PASS, "")
    assert spy.asked == []


def test_a_checkout_with_no_active_reference_passes_without_a_check(monkeypatch, capsys, tmp_path):
    holding(monkeypatch, tmp_path, ())
    spy = Spy({})

    code, out, err = judged(capsys, spy)

    assert (code, out, err) == (gate.EXIT_PASS, "", "")
    assert spy.asked == []


def test_a_listing_that_fails_passes_with_one_stderr_line(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(gate, "git_toplevel_from_cwd", lambda: tmp_path)

    def cannot_list(checkout: Path) -> tuple[str, ...]:
        raise StoreError("cannot list .ai-work: permission denied")

    monkeypatch.setattr(gate, "active_references", cannot_list)
    spy = Spy({})

    code, out, err = judged(capsys, spy)

    assert (code, out) == (gate.EXIT_PASS, "")
    assert err.count("\n") == 1
    assert "permission denied" in err
    assert "passing" in err
    assert spy.asked == []


def test_a_defect_before_the_decision_passes_whatever_it_is(monkeypatch, capsys, tmp_path):
    def broken() -> Path:
        raise RuntimeError("a defect")

    monkeypatch.setattr(gate, "git_toplevel_from_cwd", broken)

    code, out, err = judged(capsys, Spy({}))

    assert (code, out) == (gate.EXIT_PASS, "")
    assert "a defect" in err
    assert err.count("\n") == 1


# -- Once a reference is active: clean passes, a disturbance or an unreadable state refuses ----


def test_an_active_reference_that_matches_passes_and_prints_nothing(monkeypatch, capsys, tmp_path):
    holding(monkeypatch, tmp_path, (SLUG,))
    spy = Spy({SLUG: (0, "the shared state matches the reference\n")})

    code, out, err = judged(capsys, spy)

    assert (code, out, err) == (gate.EXIT_PASS, "", "")
    assert spy.asked == [SLUG]


def test_a_disturbance_refuses_with_the_short_report_on_stdout(monkeypatch, capsys, tmp_path):
    holding(monkeypatch, tmp_path, (SLUG,))

    code, out, _ = judged(capsys, Spy({SLUG: (1, REPORT)}))

    assert code == gate.EXIT_REFUSE
    assert out == REPORT


@pytest.mark.parametrize(
    "error",
    [
        StoreError("the log ends mid-line"),
        CommonDirUnresolvedError(Path("/checkout"), "no git common directory"),
        UnreadableReferenceError([]),
        PermissionError("denied"),
        ValueError("not a reference"),
    ],
    ids=lambda error: type(error).__name__,
)
def test_a_state_that_cannot_be_read_refuses_like_a_disturbance(
    monkeypatch, capsys, tmp_path, error
):
    holding(monkeypatch, tmp_path, (SLUG,))

    code, out, _ = judged(capsys, Spy({SLUG: error}))

    assert code == gate.EXIT_REFUSE
    assert CAUSE in out
    assert SLUG in out
    assert "cannot be read" in out


@pytest.mark.parametrize("answer", [(1, ""), (2, ""), (1, "\n")], ids=["one", "two", "newline"])
def test_a_check_that_refuses_without_a_report_still_refuses_naming_the_pipeline(
    monkeypatch, capsys, tmp_path, answer
):
    holding(monkeypatch, tmp_path, (SLUG,))

    code, out, _ = judged(capsys, Spy({SLUG: answer}))

    assert code == gate.EXIT_REFUSE
    assert CAUSE in out
    assert SLUG in out


def test_a_defect_in_the_check_of_an_active_reference_is_not_hidden(monkeypatch, capsys, tmp_path):
    holding(monkeypatch, tmp_path, (SLUG,))

    with pytest.raises(RuntimeError, match="a defect"):
        gate.judge_commit(Spy({SLUG: RuntimeError("a defect")}))


def test_only_the_disturbed_pipeline_is_reported_when_two_hold_references(
    monkeypatch, capsys, tmp_path
):
    holding(monkeypatch, tmp_path, ("calm", SLUG))
    spy = Spy({"calm": (0, "matches\n"), SLUG: (1, REPORT)})

    code, out, _ = judged(capsys, spy)

    assert code == gate.EXIT_REFUSE
    assert out == REPORT
    assert spy.asked == ["calm", SLUG]


def test_a_long_report_is_cut_below_the_wrapper_cap_with_a_pointer(monkeypatch, capsys, tmp_path):
    holding(monkeypatch, tmp_path, (SLUG,))
    long_report = "".join(f"line {number}\n" for number in range(100))

    code, out, _ = judged(capsys, Spy({SLUG: (1, long_report)}))

    lines = out.splitlines()
    assert code == gate.EXIT_REFUSE
    assert len(lines) == gate.REFUSAL_LINE_CAP < 40
    assert lines[0] == "line 0"
    assert "71 more line(s)" in lines[-1]


def test_a_report_within_the_cap_is_printed_whole(monkeypatch, capsys, tmp_path):
    holding(monkeypatch, tmp_path, (SLUG,))
    exact = "".join(f"line {number}\n" for number in range(gate.REFUSAL_LINE_CAP))

    _, out, _ = judged(capsys, Spy({SLUG: (1, exact)}))

    assert out == exact


# -- The real decision, over a scratch repository -------------------------------------------------


def _scratch_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "checkout"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    monkeypatch.chdir(root)
    return root.resolve()


def test_a_reference_that_cannot_be_read_counts_as_active_for_the_real_decision(
    monkeypatch, capsys, tmp_path
):
    root = _scratch_checkout(tmp_path, monkeypatch)
    store = root / ".ai-work" / SLUG / "shared-state"
    store.mkdir(parents=True)
    (store / "reference.json").write_text("not json", encoding="utf-8")
    spy = Spy({SLUG: StoreError("cannot read reference.json")})

    code, out, _ = judged(capsys, spy)

    assert code == gate.EXIT_REFUSE
    assert spy.asked == [SLUG]
    assert CAUSE in out


def test_a_checkout_that_holds_no_pipeline_passes_for_the_real_decision(
    monkeypatch, capsys, tmp_path
):
    _scratch_checkout(tmp_path, monkeypatch)
    spy = Spy({})

    code, out, err = judged(capsys, spy)

    assert (code, out, err) == (gate.EXIT_PASS, "", "")
    assert spy.asked == []


# -- How `shared_state.py` reaches the judge --------------------------------------------------------


def test_no_arguments_under_the_commit_payload_signal_run_the_judge(monkeypatch):
    monkeypatch.setenv(shared_state.COMMIT_PAYLOAD_ENV, "1")
    monkeypatch.setattr(sys, "argv", ["shared_state.py"])
    monkeypatch.setattr(shared_state, "judge_commit", lambda check: 7)

    assert shared_state.main() == 7


def test_no_arguments_without_the_signal_are_a_usage_error(monkeypatch):
    monkeypatch.delenv(shared_state.COMMIT_PAYLOAD_ENV, raising=False)
    monkeypatch.setattr(sys, "argv", ["shared_state.py"])
    monkeypatch.setattr(shared_state, "judge_commit", lambda check: 7)

    with pytest.raises(SystemExit) as stopped:
        shared_state.main()

    assert stopped.value.code == shared_state.EXIT_CANNOT_READ


def test_a_verb_under_the_signal_still_runs_the_verb(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv(shared_state.COMMIT_PAYLOAD_ENV, "1")
    monkeypatch.setattr(shared_state, "judge_commit", lambda check: 7)
    (tmp_path / ".ai-work" / SLUG).mkdir(parents=True)

    code = shared_state.main(["status", SLUG, "--repo-root", str(tmp_path)])

    assert code == shared_state.EXIT_DONE
    assert "holds no reference" in capsys.readouterr().out


def test_a_pipeline_without_a_reference_is_a_store_error_for_the_gate(tmp_path):
    (tmp_path / ".ai-work" / SLUG).mkdir(parents=True)

    with pytest.raises(StoreError, match="holds no reference"):
        shared_state.check_shell_commit(tmp_path, SLUG)

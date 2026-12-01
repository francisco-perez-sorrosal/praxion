"""The commit entry of `shared_state.py` passes when its own library cannot load.

Each test starts the real file in a subprocess. A stand-in for one library module sits ahead of
`scripts/` on the import path (the file is run by `runpy`, which leaves the path alone) and raises
at import: the commit entry must then exit 0 with one stderr line, and every other entry must still
fail loudly. With nothing broken the commit entry still refuses a disturbed commit.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent
SHARED_STATE = SCRIPTS / "shared_state.py"
BROKEN_MODULE = "_shared_state_store"
FAILURE_TEXT = "stand-in cannot load"
SLUG = "load-task"
RUN_TIMEOUT_SECONDS = 60

# Runs the real file as `__main__` with the stand-in directory first on the import path.
LAUNCHER = (
    "import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
    f"sys.path.insert(1, {str(SCRIPTS)!r}); "
    f"runpy.run_path({str(SHARED_STATE)!r}, run_name='__main__')"
)


def _environment(tmp_path: Path, *, payload: bool) -> dict:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1"}
    if payload:
        env["PRAXION_COMMIT_PAYLOAD"] = "1"
    return env


def _checkout(tmp_path: Path, env: dict) -> Path:
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    subprocess.run(["git", "init", "-q", str(checkout)], check=True, env=env, capture_output=True)
    return checkout


def _broken_library(tmp_path: Path) -> Path:
    shadow = tmp_path / "shadow"
    shadow.mkdir()
    (shadow / f"{BROKEN_MODULE}.py").write_text(
        f"raise ImportError({FAILURE_TEXT!r})\n", encoding="utf-8"
    )
    return shadow


def _run_broken(tmp_path: Path, args: list[str], *, payload: bool):
    env = _environment(tmp_path, payload=payload)
    checkout = _checkout(tmp_path, env)
    return subprocess.run(
        [sys.executable, "-c", LAUNCHER, str(_broken_library(tmp_path)), *args],
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        timeout=RUN_TIMEOUT_SECONDS,
        check=False,
    )


def test_the_commit_entry_passes_with_one_stderr_line_when_the_library_cannot_load(tmp_path):
    done = _run_broken(tmp_path, [], payload=True)

    assert done.returncode == 0, done.stderr
    assert done.stdout == ""
    lines = done.stderr.splitlines()
    assert len(lines) == 1
    assert FAILURE_TEXT in lines[0]
    assert "ImportError" in lines[0]


@pytest.mark.parametrize("args", [["status", SLUG], ["--help"]])
def test_every_other_entry_still_fails_loudly_when_the_library_cannot_load(tmp_path, args):
    done = _run_broken(tmp_path, args, payload=True)

    assert done.returncode != 0
    assert "Traceback" in done.stderr
    assert FAILURE_TEXT in done.stderr


def test_a_verb_fails_loudly_without_the_commit_payload_flag(tmp_path):
    done = _run_broken(tmp_path, ["status", SLUG], payload=False)

    assert done.returncode != 0
    assert FAILURE_TEXT in done.stderr


def test_the_commit_entry_with_nothing_broken_still_refuses_a_disturbed_commit(tmp_path):
    env = _environment(tmp_path, payload=True)
    checkout = _checkout(tmp_path, env)
    store = checkout / ".ai-work" / SLUG / "shared-state"
    store.mkdir(parents=True)
    (store / "reference.json").write_text("not json", encoding="utf-8")

    done = subprocess.run(
        [sys.executable, str(SHARED_STATE)],
        cwd=checkout,
        env={**env, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=RUN_TIMEOUT_SECONDS,
        check=False,
    )

    assert done.returncode == 1, done.stderr
    assert SLUG in done.stdout
    assert "Traceback" not in done.stderr

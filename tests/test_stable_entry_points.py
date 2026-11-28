"""The scripts a project onboarded with v0.68.0 calls from its git hooks keep their paths and arguments.

An older project's `.git/hooks` and `.gitattributes` point at the installed plugin by path and pass
those scripts the arguments below. Plugin updates replace the plugin in place, so a script that
moves, or stops taking an argument, breaks every such project at its next commit or merge until it
is upgraded: a flag day. This test probes a plugin tree for each entry point and fails naming the
one that moved or lost an argument, so the rename is a decision and not an accident.

The table below is frozen from what v0.68.0 wrote (the hook texts under
`tests/acceptance/fixtures/past_releases/`); extend it only for a release whose hooks call more.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# Each script and the arguments a v0.68.0 hook passes it. `--surface block-d` is passed by the
# finalize chain, which a hook runs; the scripts' behavior behind these arguments is tested with
# the scripts themselves.
ARGUMENTS_CALLED = {
    "scripts/check_ruff_pin_drift.py": ("--repo-root",),
    "scripts/check_id_citation_discipline.py": ("--repo-root", "--files"),
    "scripts/reconcile_aac_surfaces.py": (
        "--plugin-root",
        "--repo-root",
        "--mode",
        "--no-stage",
        "--surface",
        "block-d",
    ),
}
MERGE_DRIVER = "scripts/merge_driver_observations.py"
FINALIZE_HOOK = "scripts/git-finalize-hook.sh"
FINALIZE_CHAIN = "scripts/finalize_chain.sh"
HOOK_NAMES = ("post-merge", "post-commit", "post-checkout", "post-rewrite")

ENTRY_POINTS = (*ARGUMENTS_CALLED, MERGE_DRIVER, FINALIZE_HOOK, FINALIZE_CHAIN)


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    """A scratch plugin tree holding the shipped scripts and the hook helpers they import."""
    root = tmp_path / "plugin"
    for directory in ("scripts", "hooks"):
        (root / directory).mkdir(parents=True)
        for file in sorted((REPO_ROOT / directory).iterdir()):
            if file.is_file():
                shutil.copy2(file, root / directory / file.name)
    return root


def test_the_shipped_plugin_keeps_every_entry_point_an_older_project_calls(plugin):
    assert lost_entry_points(plugin) == []


@pytest.mark.parametrize("entry_point", ENTRY_POINTS)
def test_renaming_an_entry_point_fails_naming_it(plugin, entry_point):
    original = plugin / entry_point
    original.rename(original.with_name("renamed_" + original.name))

    lost = lost_entry_points(plugin)

    assert any(entry_point in line for line in lost), lost


def test_an_entry_point_that_stops_taking_an_argument_fails_naming_both(plugin):
    script = plugin / "scripts/check_id_citation_discipline.py"
    script.write_text(script.read_text().replace('"--files"', '"--staged-files"'))

    lost = lost_entry_points(plugin)

    assert any("check_id_citation_discipline.py" in line and "--files" in line for line in lost), (
        lost
    )


def test_a_hook_name_the_finalize_script_stops_answering_to_fails_naming_it(plugin):
    script = plugin / FINALIZE_HOOK
    script.write_text(script.read_text().replace("post-rewrite)", "post-rebase)"))

    lost = lost_entry_points(plugin)

    assert any("post-rewrite" in line for line in lost), lost


# --- Probes -----------------------------------------------------------------------------------


def lost_entry_points(plugin: Path) -> list[str]:
    """One line per way a v0.68.0 project's hooks would no longer find what they call."""
    lost = [f"{path}: moved or removed" for path in ENTRY_POINTS if not (plugin / path).is_file()]
    for path, arguments in ARGUMENTS_CALLED.items():
        lost += _arguments_no_longer_taken(plugin, path, arguments)
    lost += _merge_driver_no_longer_merging(plugin)
    lost += _hook_names_no_longer_answered(plugin)
    return lost


def _arguments_no_longer_taken(plugin: Path, path: str, arguments: tuple[str, ...]) -> list[str]:
    if not (plugin / path).is_file():
        return []
    usage = subprocess.run(
        [sys.executable, str(plugin / path), "--help"], capture_output=True, text=True
    ).stdout
    return [
        f"{path}: no longer takes {argument}" for argument in arguments if argument not in usage
    ]


def _merge_driver_no_longer_merging(plugin: Path) -> list[str]:
    """Git runs the driver as `<script> %O %A %B` and reads the merge back from `%A`."""
    if not (plugin / MERGE_DRIVER).is_file():
        return []
    scratch = plugin.parent / "merge"
    scratch.mkdir()
    ancestor, ours, theirs = (scratch / name for name in ("ancestor", "ours", "theirs"))
    for file in (ancestor, ours, theirs):
        file.write_text("")
    done = subprocess.run(
        [sys.executable, str(plugin / MERGE_DRIVER), str(ancestor), str(ours), str(theirs)],
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        return [
            f"{MERGE_DRIVER}: no longer merges `<ancestor> <ours> <theirs>`: {done.stderr.strip()}"
        ]
    return []


def _hook_names_no_longer_answered(plugin: Path) -> list[str]:
    """A hook set up before the runtime shim is a symlink named for the hook, into the plugin."""
    if not (plugin / FINALIZE_HOOK).is_file():
        return []
    repository = plugin.parent / "project"
    subprocess.run(
        ["git", "init", "-q", str(repository)], check=True, env=_isolated_environment(plugin.parent)
    )
    lost = []
    for name in HOOK_NAMES:
        hook = repository / ".git" / "hooks" / name
        hook.parent.mkdir(exist_ok=True)
        hook.symlink_to(plugin / FINALIZE_HOOK)
        done = subprocess.run(
            [str(hook)],
            cwd=repository,
            env=_isolated_environment(plugin.parent),
            capture_output=True,
            text=True,
        )
        if done.returncode in (126, 127) or "No such file" in done.stderr:
            lost.append(f"{FINALIZE_HOOK} as {name}: no longer runs:\n{done.stderr.strip()}")
        elif "invoked as" in done.stderr:
            lost.append(f"{FINALIZE_HOOK}: no longer answers to {name}")
    return lost


def _isolated_environment(home: Path) -> dict[str, str]:
    """The probe's git sees no user or system configuration, whoever runs the suite."""
    return {
        **os.environ,
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }

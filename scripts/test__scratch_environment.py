"""Unit tests for `_scratch_environment.py`: the one scrub list, the XDG names and the git isolation."""

from __future__ import annotations

from pathlib import Path

import _scratch_environment as scratch
import pytest


@pytest.mark.parametrize(
    "name",
    [
        "CLAUDECODE",
        "CLAUDE_CODE_ENTRYPOINT",
        "PRAXION_SIDECAR_ROOT",
        "GIT_DIR",
        "ANTHROPIC_API_KEY",
    ],
)
def test_a_name_under_a_scrubbed_prefix_is_removed(name: str):
    assert name not in scratch.scrubbed({name: "x", "PATH": "/bin"})


@pytest.mark.parametrize("name", ["GH_TOKEN", "GITHUB_TOKEN"])
def test_a_scrubbed_credential_name_is_removed(name: str):
    assert name not in scratch.scrubbed({name: "x"})


@pytest.mark.parametrize(
    "name", ["PATH", "HOME", "LANG", "NOT_GIT_DIR", "MY_CLAUDE", "PRAXION", "GITHUB_TOKEN_FILE"]
)
def test_a_name_that_only_resembles_a_scrubbed_one_survives(name: str):
    assert scratch.scrubbed({name: "kept"}) == {name: "kept"}


def test_no_names_keeps_the_credential_names_and_still_drops_the_prefixes():
    inherited = {"GITHUB_TOKEN": "t", "GH_TOKEN": "u", "GIT_DIR": "x", "PATH": "/bin"}
    assert scratch.scrubbed(inherited, names=()) == {
        "GITHUB_TOKEN": "t",
        "GH_TOKEN": "u",
        "PATH": "/bin",
    }


def test_scrubbing_leaves_the_inherited_mapping_as_it_was():
    inherited = {"GIT_DIR": "x", "PATH": "/bin"}
    scratch.scrubbed(inherited)
    assert inherited == {"GIT_DIR": "x", "PATH": "/bin"}


def test_the_xdg_names_are_the_four_per_user_locations():
    assert scratch.XDG_HOMES == (
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_STATE_HOME",
        "XDG_CACHE_HOME",
    )


def test_the_scrub_list_is_the_four_prefixes_and_two_credential_names():
    assert scratch.SCRUBBED_PREFIXES == ("CLAUDE", "PRAXION_", "GIT_", "ANTHROPIC_")
    assert scratch.SCRUBBED_NAMES == ("GH_TOKEN", "GITHUB_TOKEN")


def test_git_isolation_reads_no_system_file_and_takes_the_given_global_one(tmp_path: Path):
    config = tmp_path / ".gitconfig"
    assert scratch.git_isolation(config) == {
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": str(config),
    }

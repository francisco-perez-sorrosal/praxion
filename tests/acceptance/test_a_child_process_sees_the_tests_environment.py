"""A child process a test starts sees the test's own environment, never the developer's.

Whether the test gives the child no environment or a copy of its own, the child sees the same
home, per-user locations, git configuration and refusing host tools as the test, and nothing
under the developer's real home. That holds even when the test redirected its home only by
changing how its own process looks the home up, the way a test once let its child write state
stores into the real Praxion home.
"""

from __future__ import annotations

import pytest

from tests.acceptance.drivers import hermetic_environment as he

CHILD_PROBE = """
def test_records_a_child_given_no_environment():
    record("no-environment", {"parent": own_view(), "child": child_view()})


def test_records_a_child_given_a_copy_of_the_tests_environment():
    record("copied", {"parent": own_view(), "child": child_view(env=dict(os.environ))})


def test_records_a_child_after_the_home_lookup_is_redirected(tmp_path, monkeypatch):
    patched = tmp_path / "patched-home"
    patched.mkdir()
    monkeypatch.setattr(pathlib.Path, "home", classmethod(lambda cls: patched))
    monkeypatch.setattr(os.path, "expanduser", lambda p: p.replace("~", str(patched), 1))
    record("lookup-redirected", {
        "patched": str(patched),
        "environment_home": os.environ.get("HOME"),
        "tempdir": own_view()["tempdir"],
        "child": child_view(),
    })


def test_records_a_child_of_a_test_that_set_its_own_home(tmp_path, monkeypatch):
    own = tmp_path / "own-home"
    own.mkdir()
    monkeypatch.setenv("HOME", str(own))
    record("own-home", {"own": str(own), "parent": own_view(), "child": child_view()})
"""

SHARED_NAMES = (*he.LOCATION_NAMES, "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "PATH")


def _view_of(seen: dict, side: str) -> dict:
    view = seen[side]
    return {
        "env": {name: view["env"].get(name) for name in SHARED_NAMES},
        "praxion": {k: v for k, v in view["env"].items() if k.startswith("PRAXION_")},
        "tools": view["tools"],
    }


@pytest.mark.parametrize("how", ["no-environment", "copied"])
def test_a_child_sees_the_same_home_locations_git_configuration_and_tools_as_its_test(
    tmp_path, how
):
    shell = he.developer_shell(tmp_path)

    seen = he.run_probe(tmp_path, CHILD_PROBE, shell).result(how)

    assert _view_of(seen, "child") == _view_of(seen, "parent")
    assert not he.is_inside(seen["child"]["env"]["HOME"], shell.dev_home), seen["child"]["env"][
        "HOME"
    ]


@pytest.mark.parametrize("how", ["no-environment", "copied"])
def test_a_childs_git_reads_no_configuration_of_the_developer(tmp_path, how):
    shell = he.developer_shell(tmp_path)

    seen = he.run_probe(tmp_path, CHILD_PROBE, shell).result(how)

    origins = seen["child"]["git_origins"]
    assert he.GLOBAL_CONFIG_MARKER not in origins, origins
    assert he.XDG_CONFIG_MARKER not in origins, origins
    read = he.git_origin_files(origins)
    assert [f for f in read if he.is_inside(f, shell.dev_home)] == [], read


def test_a_child_of_a_test_that_only_redirected_its_home_lookup_never_sees_the_real_home(tmp_path):
    shell = he.developer_shell(tmp_path)

    child = he.run_probe(tmp_path, CHILD_PROBE, shell).result("lookup-redirected")["child"]

    assert not he.is_inside(child["home"], shell.dev_home), child["home"]
    assert not he.is_inside(child["env"].get("HOME"), shell.dev_home), child["env"].get("HOME")


def test_a_child_of_a_test_that_only_redirected_its_home_lookup_gets_the_environments_home(
    tmp_path,
):
    shell = he.developer_shell(tmp_path)

    seen = he.run_probe(tmp_path, CHILD_PROBE, shell).result("lookup-redirected")

    assert seen["child"]["env"].get("HOME") == seen["environment_home"]
    assert seen["child"]["env"].get("HOME") != seen["patched"]
    assert not he.is_inside(seen["child"]["env"].get("HOME"), shell.dev_home)
    assert he.is_inside(seen["child"]["env"].get("HOME"), seen["tempdir"]), seen["child"][
        "env"
    ].get("HOME")


def test_a_child_of_a_test_that_only_redirected_its_home_lookup_finds_no_praxion_home_under_the_real_one(
    tmp_path,
):
    shell = he.developer_shell(tmp_path)

    child = he.run_probe(tmp_path, CHILD_PROBE, shell).result("lookup-redirected")["child"]

    under_real_home = {k: v for k, v in child["env"].items() if v.startswith(str(shell.dev_home))}
    assert under_real_home == {}, f"the child still names the real home: {under_real_home}"


def test_a_test_that_sets_a_scratch_home_of_its_own_keeps_it_and_its_child_inherits_it(tmp_path):
    shell = he.developer_shell(tmp_path)

    seen = he.run_probe(tmp_path, CHILD_PROBE, shell).result("own-home")

    assert seen["parent"]["env"]["HOME"] == seen["own"]
    assert seen["child"]["env"]["HOME"] == seen["own"]

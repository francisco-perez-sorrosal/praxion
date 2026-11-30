"""A test in any Python pocket runs under a home and per-user locations of its own.

Started from a developer's shell whose home holds git configuration, a Praxion home, Claude
settings and a registered Praxion plugin, a test sees a `HOME` and per-user configuration, data
and state locations inside a temporary area no other test of the run writes into. git, run for
the test, reads none of the developer's configuration, yet a commit the test makes succeeds. A
suite started from inside a Claude session or a git hook sees none of the session's or hook's
`CLAUDE*`, `GIT_*` or `PRAXION_*` values. A tool's per-user cache and the interpreters it installed
stay where they were.
"""

from __future__ import annotations

import pytest

from tests.acceptance.drivers import hermetic_environment as he

LOCATIONS_PROBE = """
def test_records_its_locations(tmp_path):
    record("first", own_view())


def test_records_its_locations_again(tmp_path):
    record("second", own_view())
"""

GIT_PROBE = """
def test_records_what_git_reads_and_commits(tmp_path):
    origins = subprocess.run(
        ["git", "config", "--list", "--show-origin"],
        cwd=tmp_path, capture_output=True, text=True,
    ).stdout
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], capture_output=True)
    commit = run_named(["git", "commit", "-q", "--allow-empty", "-m", "probe"], cwd=repo)
    author = subprocess.run(
        ["git", "log", "-1", "--format=%an <%ae>"], cwd=repo, capture_output=True, text=True
    ).stdout.strip()
    count = subprocess.run(
        ["git", "rev-list", "--count", "HEAD"], cwd=repo, capture_output=True, text=True
    ).stdout.strip()
    record("git", {
        "origins": origins, "commit": commit, "author": author, "count": count,
        "tempdir": own_view()["tempdir"],
    })
"""

UV_PROBE = """
def test_records_where_uv_keeps_its_cache_and_interpreters():
    record("uv", {
        "cache": subprocess.run([REAL_UV, "cache", "dir"], capture_output=True, text=True).stdout.strip(),
        "pythons": subprocess.run([REAL_UV, "python", "dir"], capture_output=True, text=True).stdout.strip(),
    })
"""


def _locations_outside_the_test_area(view: dict, dev_home) -> dict[str, str | None]:
    """Each location the test sees that is unset, outside its temporary area or the
    developer's own."""
    wrong = {}
    for name in he.LOCATION_NAMES:
        value = view["env"].get(name)
        if not he.is_inside(value, view["tempdir"]) or he.is_inside(value, dev_home):
            wrong[name] = value
    return wrong


@pytest.mark.parametrize("pocket", he.EVERY_POCKET_SITE, ids=lambda p: p.label)
def test_a_test_sees_home_and_per_user_locations_inside_its_own_temporary_area(tmp_path, pocket):
    shell = he.developer_shell(tmp_path)

    run = he.run_probe(tmp_path, LOCATIONS_PROBE, shell, pocket)

    view = run.result("first")
    assert _locations_outside_the_test_area(view, shell.dev_home) == {}, (
        f"in the {pocket.label} pocket a test sees locations that are unset, outside its "
        f"temporary area or the developer's own; developer home {shell.dev_home}"
    )


def test_two_tests_of_one_run_never_share_a_home(tmp_path):
    shell = he.developer_shell(tmp_path)

    run = he.run_probe(tmp_path, LOCATIONS_PROBE, shell)

    first, second = run.result("first")["env"]["HOME"], run.result("second")["env"]["HOME"]
    assert not he.is_inside(first, shell.dev_home), first
    assert first != second
    assert not he.is_inside(first, second), (first, second)
    assert not he.is_inside(second, first), (first, second)


def test_the_lookup_of_home_agrees_with_the_home_variable(tmp_path):
    shell = he.developer_shell(tmp_path)

    view = he.run_probe(tmp_path, LOCATIONS_PROBE, shell).result("first")

    assert view["home"] == view["env"]["HOME"]
    assert not he.is_inside(view["home"], shell.dev_home), view["home"]


def test_git_run_for_a_test_reads_no_configuration_of_the_developer(tmp_path):
    shell = he.developer_shell(tmp_path)

    seen = he.run_probe(tmp_path, GIT_PROBE, shell).result("git")

    outside = [
        f for f in he.git_origin_files(seen["origins"]) if not he.is_inside(f, seen["tempdir"])
    ]
    assert outside == [], f"git read configuration from outside the test's area: {outside}"
    assert he.GLOBAL_CONFIG_MARKER not in seen["origins"]
    assert he.XDG_CONFIG_MARKER not in seen["origins"]


def test_a_commit_a_test_makes_succeeds_under_an_identity_that_is_not_the_developers(tmp_path):
    shell = he.developer_shell(tmp_path)

    seen = he.run_probe(tmp_path, GIT_PROBE, shell).result("git")

    assert seen["commit"]["exit"] == 0, seen["commit"]
    assert he.DEVELOPER_NAME not in seen["author"], seen["author"]


# -- From inside a Claude session or a git hook -------------------------------------------------


def test_no_outer_session_or_hook_value_reaches_a_test(tmp_path):
    shell = he.developer_shell(tmp_path, inside_session=True)

    view = he.run_probe(tmp_path, LOCATIONS_PROBE, shell).result("first")

    leaked = {
        name: value for name, value in shell.outer_values.items() if view["env"].get(name) == value
    }
    assert leaked == {}, f"a test still sees the outer session's or hook's values: {leaked}"


def test_every_praxion_location_a_test_sees_lies_in_its_own_temporary_area(tmp_path):
    shell = he.developer_shell(tmp_path, inside_session=True)

    view = he.run_probe(tmp_path, LOCATIONS_PROBE, shell).result("first")

    outside = {
        name: value
        for name, value in view["env"].items()
        if name.startswith("PRAXION_")
        and value.startswith("/")
        and (not he.is_inside(value, view["tempdir"]) or he.is_inside(value, shell.dev_home))
    }
    assert outside == {}, f"Praxion state locations outside the test's area: {outside}"


def test_a_commit_inside_a_git_hook_lands_in_the_tests_own_repository(tmp_path):
    shell = he.developer_shell(tmp_path, inside_session=True)

    seen = he.run_probe(tmp_path, GIT_PROBE, shell).result("git")

    assert seen["commit"]["exit"] == 0, seen["commit"]
    assert seen["count"] == "1", seen
    hook_commits = he.run_named_in(shell, ["git", "rev-list", "--all", "--count"], shell.hook_repo)
    assert hook_commits == "0", "the test's commit landed in the outer hook's repository"


# -- Tool caches stay reachable -----------------------------------------------------------------


@pytest.mark.skipif(he.real_uv() is None, reason="uv is not installed on this machine")
def test_uv_finds_the_developers_cache_and_installed_interpreters_inside_a_test(tmp_path):
    shell = he.developer_shell(tmp_path)
    expected = {
        "cache": he.uv_answer(shell, "cache dir"),
        "pythons": he.uv_answer(shell, "python dir"),
    }

    seen = he.run_probe(tmp_path, UV_PROBE, shell).result("uv")

    assert seen == expected

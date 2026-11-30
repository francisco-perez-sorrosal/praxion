"""A pytest plugin that gives every test a home, per-user locations and git configuration of its own.

Nothing registers it yet; load it with `-p tests.support.hermetic`. Two layers share one builder:

* a per-process floor, set in `pytest_configure` (the controller and every xdist worker), so code
  that runs outside a test function (module-, package- and session-scoped fixtures, import-time
  constants) never sees the outer session's home;
* a function-scoped autouse fixture that lays a fresh area over the floor for each test and puts
  `os.environ` back exactly afterwards.

The environment is `os.environ` itself, not patched lookups, so every child process inherits it
whether or not the test passes an `env`. A declared keep-list pins the few tool locations that must
stay the developer's real ones, so the redirect costs no download or rebuild.
"""

from __future__ import annotations

import importlib.util
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FLOOR_PREFIX = "praxion-hermetic-"
WORKER_INPUT_KEY = "praxion_developer_identity"
DISABLED_SIDE_EFFECTS = (
    "PRAXION_DISABLE_EVENT_POSTING",
    "PRAXION_DISABLE_AUTO_COMPLETE",
    "PRAXION_DISABLE_SIDECAR_AUTOCOMMIT",
)
_QUERY_TIMEOUT_SECONDS = 30


def _load_scratch_environment():
    """The scrub leaf, loaded by path so a pocket outside the root can use it too."""
    name = "_scratch_environment"
    if name in sys.modules:
        return sys.modules[name]
    path = REPO_ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_leaf = _load_scratch_environment()
scrubbed = _leaf.scrubbed
git_isolation = _leaf.git_isolation


# -- What stays the developer's own ---------------------------------------------------------------


@dataclass(frozen=True)
class Kept:
    """A name pinned to the developer's real location, and why.

    `home_default` is the directory under the real home the tool falls back to when the name is
    unset; `uv_subcommand` is what `uv` is asked when the name is unset.
    """

    name: str
    reason: str
    home_default: str | None = None
    uv_subcommand: str | None = None


KEEP_LIST = (
    Kept(
        "XDG_CACHE_HOME",
        "tools keep their downloads and build caches here; a fresh one per test downloads again",
        home_default=".cache",
    ),
    Kept(
        "UV_CACHE_DIR",
        "uv's package cache, as the real uv reports it; a fresh one rebuilds every environment",
        uv_subcommand="cache dir",
    ),
    Kept(
        "UV_PYTHON_INSTALL_DIR",
        "the interpreters uv installed, as the real uv reports it; a fresh one downloads them",
        uv_subcommand="python dir",
    ),
    Kept(
        "RUSTUP_HOME",
        "rustup's installed toolchains; the default lives under the home the test no longer has",
        home_default=".rustup",
    ),
    Kept(
        "CARGO_HOME",
        "cargo's registry and installed binaries; the default lives under the home the test "
        "no longer has",
        home_default=".cargo",
    ),
)


def ask_uv(uv: str | None, environ: Mapping[str, str]) -> dict[str, str]:
    """What the real `uv` (by absolute path) reports for each kept name `environ` leaves unset.

    A `uv` that is absent, slow or failing reports nothing, and that name is simply not pinned.
    """
    if uv is None:
        return {}
    reports = {}
    for kept in KEEP_LIST:
        if kept.uv_subcommand is None or kept.name in environ:
            continue
        try:
            done = subprocess.run(
                [uv, *kept.uv_subcommand.split()],
                env=dict(environ),
                capture_output=True,
                text=True,
                timeout=_QUERY_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if done.returncode == 0 and done.stdout.strip():
            reports[kept.name] = done.stdout.strip()
    return reports


def kept_values(
    environ: Mapping[str, str], home: Path, uv_reports: Mapping[str, str]
) -> dict[str, str]:
    """The real value of each kept name that has one: what is set, else what `uv` reported, else
    the default directory under `home` when it exists."""
    values = {}
    for kept in KEEP_LIST:
        default = home / kept.home_default if kept.home_default else None
        if kept.name in environ:
            values[kept.name] = environ[kept.name]
        elif kept.name in uv_reports:
            values[kept.name] = uv_reports[kept.name]
        elif default is not None and default.is_dir():
            values[kept.name] = str(default)
    return values


# -- The area a process or a test lives in --------------------------------------------------------


@dataclass(frozen=True)
class Identity:
    name: str
    email: str


def scratch_identity() -> Identity:
    """A git identity no committed line holds: its token is new for every process."""
    token = secrets.token_hex(4)
    return Identity(f"Scratch Tester {token}", f"scratch-{token}@example.invalid")


def build_area(area: Path, identity: Identity) -> dict[str, str]:
    """Create the home, per-user locations and git configuration under `area`; return the
    variables that point a process at them."""
    home = area / "home"
    locations = {
        "XDG_CONFIG_HOME": area / "xdg" / "config",
        "XDG_DATA_HOME": area / "xdg" / "data",
        "XDG_STATE_HOME": area / "xdg" / "state",
    }
    for directory in (home, *locations.values()):
        directory.mkdir(parents=True, exist_ok=True)
    gitconfig = area / ".gitconfig"
    gitconfig.write_text(
        f"[user]\n\tname = {identity.name}\n\temail = {identity.email}\n", encoding="utf-8"
    )
    return {
        "HOME": str(home),
        **{name: str(path) for name, path in locations.items()},
        **git_isolation(gitconfig),
        "GIT_TERMINAL_PROMPT": "0",
        **dict.fromkeys(DISABLED_SIDE_EFFECTS, "1"),
        "PRAXION_SIDECAR_ROOT": str(area / "sidecars"),
    }


def replace_environment(environ: Mapping[str, str]) -> None:
    """Make `os.environ` hold exactly `environ`."""
    os.environ.clear()
    os.environ.update(environ)


# -- The per-process floor ------------------------------------------------------------------------


@dataclass(frozen=True)
class Floor:
    scratch: Path
    developer: Identity
    scratch_identity: Identity
    outer_environ: Mapping[str, str]


_FLOOR = pytest.StashKey[Floor]()


def _git_config(key: str, cwd: Path, environ: Mapping[str, str]) -> str:
    """What `git config --get <key>` reports from `cwd`; empty when it is unset or git is absent."""
    try:
        done = subprocess.run(
            ["git", "config", "--get", key],
            cwd=cwd,
            env=dict(environ),
            capture_output=True,
            text=True,
            timeout=_QUERY_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def _developer_identity(config: pytest.Config, outer: Mapping[str, str]) -> Identity:
    """The identity git reports from the root directory before the floor hides it.

    An xdist worker starts inside the controller's floor, so the controller hands it the value.
    """
    handed = getattr(config, "workerinput", {}).get(WORKER_INPUT_KEY)
    if handed is not None:
        return Identity(**handed)
    return Identity(
        _git_config("user.name", config.rootpath, outer),
        _git_config("user.email", config.rootpath, outer),
    )


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    outer = dict(os.environ)
    developer = _developer_identity(config, outer)
    uv = shutil.which("uv", path=outer.get("PATH"))
    kept = kept_values(outer, Path.home(), ask_uv(uv, outer))
    scratch = Path(tempfile.mkdtemp(prefix=FLOOR_PREFIX)).resolve()
    identity = scratch_identity()
    replace_environment({**scrubbed(outer), **kept, **build_area(scratch, identity)})
    config.stash[_FLOOR] = Floor(scratch, developer, identity, outer)


def pytest_unconfigure(config: pytest.Config) -> None:
    floor = config.stash.get(_FLOOR, None)
    if floor is None:
        return
    replace_environment(floor.outer_environ)
    shutil.rmtree(floor.scratch, ignore_errors=True)


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node) -> None:
    developer = node.config.stash[_FLOOR].developer
    node.workerinput[WORKER_INPUT_KEY] = {"name": developer.name, "email": developer.email}


# -- Fixtures -------------------------------------------------------------------------------------


@pytest.fixture(scope="session")
def developer_identity(request: pytest.FixtureRequest) -> Identity:
    """The git name and email the developer's own configuration reports; empty when unset.

    Read once before the floor, kept in memory only.
    """
    return request.config.stash[_FLOOR].developer


@pytest.fixture(autouse=True)
def hermetic_environment(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Path]:
    """A home, per-user locations and git configuration of the test's own, over the floor."""
    area = tmp_path_factory.mktemp("environment")
    floor = dict(os.environ)
    os.environ.update(build_area(area, request.config.stash[_FLOOR].scratch_identity))
    yield area
    replace_environment(floor)

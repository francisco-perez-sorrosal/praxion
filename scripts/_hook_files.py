"""The files the hook writer puts in a hooks directory, and the merge driver setting beside them.

`install_git_hooks.py` decides *where* Praxion's hooks go; this module holds *what* it writes and
how a write is made safe: the bytes of the shim, the commit gate composed from the project's full
capability set, the three-line finalize hook and a chaining wrapper, the idempotent write, and the
merge driver's git setting, which runs through the shim.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from _contract_machinery import (
    FINALIZE_HOOK_TEMPLATE,
    MERGE_DRIVER_KEY,
    MERGE_DRIVER_VALUE_TEMPLATE,
    SHIM_NAME,
    SHIM_PATH_PLACEHOLDER,
    SHIM_TEMPLATE,
)
from _git_runner import run_git
from _hook_composition import COMPOSED_SLOT, PRECOMMIT_STEP_TEMPLATE, compose, compose_wrapper

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
PRECOMMIT_TEMPLATE_PATH = PLUGIN_ROOT / "scripts" / "assets" / "praxion-precommit-hook.sh.tmpl"
SHIM_TEMPLATE_PATH = PLUGIN_ROOT / SHIM_TEMPLATE
FINALIZE_TEMPLATE_PATH = PLUGIN_ROOT / FINALIZE_HOOK_TEMPLATE
WRAPPER_TEMPLATE_PATH = PLUGIN_ROOT / "scripts" / "assets" / "praxion-hook-wrapper.sh.tmpl"
# The composed commit gate, written beside a chaining wrapper (a hook manager's directory or
# `.git/hooks`), which runs it in place of the bare template.
GATE_FILENAME = "praxion-pre-commit-gate"
EXECUTABLE_MODE = 0o755


@dataclass(frozen=True)
class HookBodies:
    """The bytes of every file Praxion writes into a hooks directory."""

    shim: bytes
    gate: bytes
    finalize: bytes

    def slot(self, name: str) -> bytes:
        return self.gate if name == COMPOSED_SLOT else self.finalize


def load_hook_bodies(blocks: Mapping[str, str]) -> HookBodies:
    """Read the shipped templates (the edge) and compose the commit gate from `blocks`.

    `blocks` is the project's full capability set, one body per capability: `compose` renders
    every block at once, so a subset is only ever the caller's deliberate choice.
    """
    return HookBodies(
        shim=SHIM_TEMPLATE_PATH.read_bytes(),
        gate=compose(COMPOSED_SLOT, PRECOMMIT_TEMPLATE_PATH.read_text(encoding="utf-8"), blocks),
        finalize=FINALIZE_TEMPLATE_PATH.read_bytes(),
    )


def render_wrapper(
    *, hook_name: str, delegate_raw: str, delegate_mode: str, plugin_root: Path
) -> str:
    """One hook's chaining wrapper, read from the shipped template (the edge).

    The pre-commit wrapper runs the gate file written beside it (the commit gate composed from
    the project's capabilities), never the bare template: `compose_wrapper` renders the bare
    step, and this swaps it for the gate file so a capability's block runs beside a foreign
    hook manager.
    """
    rendered = compose_wrapper(
        WRAPPER_TEMPLATE_PATH.read_text(encoding="utf-8"),
        hook_name=hook_name,
        delegate_raw=delegate_raw,
        delegate_mode=delegate_mode,
        plugin_root=plugin_root,
    )
    if hook_name != COMPOSED_SLOT:
        return rendered
    bare_step = f'bash "{plugin_root}/scripts/assets/{PRECOMMIT_STEP_TEMPLATE}"'
    if bare_step not in rendered:
        raise ValueError("the pre-commit wrapper no longer runs the bare template")
    return rendered.replace(bare_step, f'bash "$(dirname "$0")/{GATE_FILENAME}"')


def planned_hook_files(
    blocks: Mapping[str, str],
    *,
    hook_names: Collection[str],
    plugin_root: Path,
    wrapper_delegate: str | None = None,
) -> Mapping[str, tuple[bytes, ...]]:
    """The bytes the hook writer would put in each file of a hooks directory; writes nothing.

    Keyed by file name; each value lists every body the writer may leave there, the one for the
    project's `blocks` first. The commit gate has two, because the bare installer composes it from
    no capability at all. `wrapper_delegate` is `None` for git's own hooks directory (the shim and
    one hook per name) and the delegate a wrapper directory chains to otherwise (the shim, the
    gate file, and one wrapper per name). It goes through `load_hook_bodies` and `render_wrapper`,
    the writer's own composition, so a recogniser built on it cannot drift from the writer.
    """
    project, bare = load_hook_bodies(blocks), load_hook_bodies({})
    plan: dict[str, tuple[bytes, ...]] = {SHIM_NAME: (project.shim,)}
    if wrapper_delegate is None:
        for name in hook_names:
            plan[name] = _distinct(body.slot(name) for body in (project, bare))
        return MappingProxyType(plan)
    plan[GATE_FILENAME] = _distinct(body.gate for body in (project, bare))
    for name in hook_names:
        wrapper = render_wrapper(
            hook_name=name,
            delegate_raw=wrapper_delegate,
            delegate_mode="dir",
            plugin_root=plugin_root,
        )
        plan[name] = (wrapper.encode("utf-8"),)
    return MappingProxyType(plan)


def _distinct(bodies: Iterable[bytes]) -> tuple[bytes, ...]:
    return tuple(dict.fromkeys(bodies))


def write_if_changed(path: Path, body: bytes) -> bool:
    """Write an executable file unless it already holds `body`; True iff it wrote.

    A symlink is replaced rather than written through: it points at a file of the plugin.
    """
    if path.is_symlink():
        path.unlink()
    elif path.is_file() and path.read_bytes() == body:
        return False
    path.write_bytes(body)
    path.chmod(EXECUTABLE_MODE)
    return True


def write_chaining_files(directory: Path, bodies: HookBodies) -> bool:
    """The shim and the composed gate a chaining wrapper in `directory` runs; True iff written."""
    wrote_shim = write_if_changed(directory / SHIM_NAME, bodies.shim)
    wrote_gate = write_if_changed(directory / GATE_FILENAME, bodies.gate)
    return wrote_shim or wrote_gate


def merge_driver_value(shim: Path) -> str:
    """The merge driver's command, through this clone's own shim: a bare `praxion-run` is on no
    `PATH`, and a linked worktree has no `.git/hooks/` of its own."""
    return MERGE_DRIVER_VALUE_TEMPLATE.replace(SHIM_PATH_PLACEHOLDER, str(shim))


def ensure_merge_driver(repo_root: Path, shim: Path) -> bool:
    """Point the merge driver at `shim`; True iff the setting changed."""
    wanted = merge_driver_value(shim)
    current = run_git(repo_root, "config", "--get", MERGE_DRIVER_KEY)
    if current.returncode == 0 and current.stdout.strip() == wanted:
        return False
    run_git(repo_root, "config", MERGE_DRIVER_KEY, wanted)
    return True


def remove_machinery(repo_root: Path, hooks_dir: Path, messages: list[str]) -> bool:
    """Remove the shim, the composed gate and the merge driver Praxion set; True iff any went."""
    removed = False
    current = run_git(repo_root, "config", "--get", MERGE_DRIVER_KEY)
    if current.returncode == 0 and SHIM_NAME in current.stdout:
        run_git(repo_root, "config", "--unset", MERGE_DRIVER_KEY)
        messages.append(f"{MERGE_DRIVER_KEY} unset")
        removed = True
    for name in (SHIM_NAME, GATE_FILENAME):
        if (hooks_dir / name).is_file():
            (hooks_dir / name).unlink()
            messages.append(f"{name}: removed")
            removed = True
    return removed

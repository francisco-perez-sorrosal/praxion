#!/usr/bin/env python3
"""Observe, then compose: install/heal/status/uninstall Praxion's git hooks.

Praxion previously wrote straight into ``.git/hooks``, backing up (and
displacing) whatever it found there and never looking at ``core.hooksPath``
at all. That is silently inert in any repo managed by husky, lefthook, or the
``pre-commit`` framework -- most of which set ``core.hooksPath`` to a
directory Praxion never inspected, or occupy ``.git/hooks/pre-commit``
directly. This script is the single writer of both surfaces: it *observes*
the repository's hook configuration (``scripts/_hook_chain_state`` sum
types below) and then installs the shape that *composes* with it rather than
displacing it -- see the hook-chaining ADR.

Data model (the hook-chain state machine):

    HooksPathState = Unset | PraxionWrapper{delegate} | Foreign{dir_raw, dir_abs}
                    | Unresolvable{raw, reason}
    HookSlotState  = Absent | PraxionSymlink | PraxionWrapperFile
                    | ForeignOccupied{path}
    DelegateRef    = {raw, is_relative}   -- stored raw; resolved per-worktree at
                                             hook-run time, never frozen absolute
                                             at install time

Observation -> action table (five branches, ``install_or_heal``):

    Unset + Absent           -> the shim, the commit gate and four three-line finalize
                                 hooks, written as files in .git/hooks
    Unset + ForeignOccupied  -> preserve occupant at <name>.pre-praxion, install a
                                 wrapper FILE in .git/hooks/<name>
    Foreign(d)                -> wrapper directory in the git COMMON dir, delegate
                                 recorded, core.hooksPath re-pointed
    PraxionWrapper            -> refresh wrapper bodies only, no config write
    Unresolvable               -> refuse, warn once, change nothing

A slot holding, byte for byte, a hook an earlier release's onboarding wrote is Praxion's own,
not an occupant: those releases' hooks carried no header marker this script knows, so they are
recognised by the digests the contract history records (`hooks` in
`claude/project-contract/history.json`, read by `_project_renders.read_past_digests`, the same
digests the upgrade plan judges the slot by) and replaced in place. A past hook the team edited
matches no digest and is chained like any other occupant.

Which hook in a slot is Praxion's is read by the leaf `_hook_slots.py` (`classify_hook_slot`,
which reads one slot). A slot that is a link is judged by its `judge_link(target)`, the one
judgement the upgrade plan (`_project_classify.py`) also calls, so the plan and the writer cannot
disagree: a link to the dispatcher, wherever it points and whether or not it leads anywhere, is
Praxion's and is replaced in place by the shim's finalize hook with no copy kept (the shim runs a
checkout's own scripts, so a link to a self-hosted checkout is redundant); a link to anything
else is chained like any other occupant.

Whatever the branch, the hooks directory ends up holding the ``praxion-run`` shim
(the merge driver runs through it too) and the commit gate composed from the
project's full capability set; a chaining wrapper calls the composed gate file,
never the bare template, so a capability's block runs beside a foreign manager.

The wrapper text it writes is composed in the pure leaf `_hook_composition.py`
(`compose_wrapper(template, ...)` and `chain_call_marker`, no file or repository read; the writer
reads the template and hands it in). `_hook_files.py` holds the rest of what the writer puts
down: the shim, the commit gate composed from the project's capability set, the finalize hook,
the idempotent write and the merge driver's git setting.

The non-ping-pong invariant (``delegate.resolve() != wrapper_dir``) is
enforced at every site that would write a delegate or re-point
``core.hooksPath``; a violation refuses the write rather than looping.

CLI: ``--install | --heal | --status | --uninstall`` (exactly one),
``--repo-root``, ``--plugin-root``, ``--json``. Exit codes: 0 ok, 1
actionable (``--status`` found a slot Praxion cannot fire), 2 usage
(argparse), 3 refused (``Unresolvable`` / non-ping-pong), 4 environment (not
a git repository). ``--status`` is the read-only inventory; it also feeds
`praxion-sidecar doctor`'s `hooks-path` row.

Tests: `scripts/test_install_git_hooks.py`, `scripts/test_install_git_hooks_past.py`,
`scripts/test_install_git_hooks_uninstall.py`, `scripts/test__hook_composition.py` and
`scripts/test_hook_slot_plan_matches_writer.py` (the plan's verdict for each shape of finalize
slot against what the writer then does). `scripts/test_install_git_hooks_profile.py` covers the
slots the writer is told to install, a slot left out being another manager's.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Union

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from _contract_machinery import SHIM_NAME  # noqa: E402
from _git_runner import git_output, run_git  # noqa: E402
from _hook_composition import (  # noqa: E402
    COMPOSED_SLOT,
    FINALIZE_DISPATCHER,  # noqa: F401 -- read by the tests
    WRAPPER_MARKER,  # noqa: F401 -- read by the tests
    chain_call_marker,
)
from _hook_files import (  # noqa: E402
    GATE_FILENAME,
    PRECOMMIT_TEMPLATE_PATH,  # noqa: F401 -- the shipped gate template, read by the tests
    HookBodies,
    ensure_merge_driver,
    load_hook_bodies,
    remove_machinery,
    render_wrapper,
    write_chaining_files,
    write_if_changed,
)
from _hook_slots import (  # noqa: E402
    PRECOMMIT_MARKER,  # noqa: F401 -- the gate's header marker, read by the tests
    Absent,
    ForeignOccupied,  # noqa: F401 -- the slot states, read by the tests
    PraxionSymlink,
    PraxionWrapperFile,
    classify_hook_slot,
    runs_through_shim,
)
from _project_renders import read_past_digests  # noqa: E402
from _repo_root import resolve_repo_root  # noqa: E402

WRAPPER_DIRNAME = "praxion-hooks"
DELEGATE_RECORD_FILENAME = ".praxion-delegate"
# The finalize hook names, declared once. The dispatcher's case arms
# (git-finalize-hook.sh), install_claude.sh and the contract's hook rows
# mirror this tuple; scripts/test_finalize_hook_names.py keeps the dispatcher equal.
FINALIZE_HOOK_NAMES = ("post-merge", "post-commit", "post-checkout", "post-rewrite")
ALL_HOOK_NAMES = ("pre-commit", *FINALIZE_HOOK_NAMES)
# No capability contributes a block to the commit gate yet. Checklist: the `--install`/`--heal`
# command line passes this, so when a capability gains a block, that call must pass the
# project's chosen set or a heal would rewrite the gate without it.
NO_CAPABILITY_BLOCKS: Mapping[str, str] = MappingProxyType({})

EXIT_OK = 0
EXIT_ACTIONABLE = 1
EXIT_REFUSED = 3
EXIT_ENVIRONMENT = 4


# ---- Hook-chain state machine sum types -------------------------------------


@dataclass(frozen=True)
class DelegateRef:
    raw: str
    is_relative: bool


@dataclass(frozen=True)
class Unset:
    """``core.hooksPath`` is not set (or unreadable-as-empty)."""


@dataclass(frozen=True)
class PraxionWrapper:
    """``core.hooksPath`` already names Praxion's own wrapper directory."""

    delegate: DelegateRef | None


@dataclass(frozen=True)
class Foreign:
    """``core.hooksPath`` names a directory Praxion does not own."""

    dir_raw: str
    dir_abs: Path


@dataclass(frozen=True)
class Unresolvable:
    """``core.hooksPath`` is set but cannot be read or resolved to a directory."""

    raw: str
    reason: str


# `Union`, not `X | Y`: a runtime alias in that form needs Python 3.10, and this
# script is invoked with the ambient `python3` by the SessionStart heal hook
# and by `praxion-project` in consumer projects whose interpreter
# Praxion does not choose (`scripts/**` targets 3.9+ -- `pyproject.toml`).
HooksPathState = Union[Unset, PraxionWrapper, Foreign, Unresolvable]  # noqa: UP007


@dataclass(frozen=True)
class InstallResult:
    changed: bool
    messages: list[str]
    refused: bool = False
    reason: str | None = None


# ---- Observation (pure, read-only) ------------------------------------------


def git_common_dir(repo_root: Path) -> Path | None:
    """Return the git COMMON directory -- shared across all linked worktrees.

    ``core.hooksPath`` is repo-local config shared by every worktree, so the
    wrapper directory must live here, never in a linked worktree's own
    ``.git`` file.
    """
    out = git_output(repo_root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(out).resolve() if out else None


def wrapper_dir_path(repo_root: Path) -> Path | None:
    common_dir = git_common_dir(repo_root)
    return None if common_dir is None else common_dir / WRAPPER_DIRNAME


def hooks_dir_for(repo_root: Path) -> Path:
    """`hooks_dir_for(repo_root)`: the plain-slot hooks directory, resolved through
    `git_common_dir()` -- the COMMON dir's ``hooks/``, never ``repo_root/.git/hooks``. In a linked
    worktree ``.git`` is a file, not that directory, so ``--install``'s plain slots, ``--status``
    and ``--uninstall`` must all resolve through here rather than re-deriving the path."""
    common_dir = git_common_dir(repo_root)
    return (common_dir if common_dir is not None else repo_root / ".git") / "hooks"


def read_recorded_delegate(wrapper_dir: Path) -> DelegateRef | None:
    """Read the delegate Praxion recorded when it adopted a ``Foreign`` hooksPath.

    ``core.hooksPath`` itself is overwritten to point at the wrapper the
    moment Praxion adopts it, so the original observed value would otherwise
    be unrecoverable -- this file is that record.
    """
    record = wrapper_dir / DELEGATE_RECORD_FILENAME
    if not record.is_file():
        return None
    raw = record.read_text(encoding="utf-8").strip()
    if not raw:
        return None
    return DelegateRef(raw=raw, is_relative=not Path(raw).is_absolute())


def write_recorded_delegate(wrapper_dir: Path, raw: str) -> None:
    (wrapper_dir / DELEGATE_RECORD_FILENAME).write_text(raw + "\n", encoding="utf-8")


def observe_hooks_path(repo_root: Path) -> HooksPathState:
    """Read and classify ``core.hooksPath``. Pure and read-only -- no writes."""
    result = run_git(repo_root, "config", "--get", "core.hooksPath")
    if result.returncode != 0:
        return Unset()
    raw = result.stdout.strip()
    if not raw:
        return Unset()

    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = repo_root / raw
    try:
        resolved = candidate.resolve()
    except OSError:
        return Unresolvable(raw=raw, reason="cannot-resolve-path")
    if not resolved.is_dir():
        return Unresolvable(raw=raw, reason="not-a-directory")

    wrapper_dir = wrapper_dir_path(repo_root)
    if wrapper_dir is not None and resolved == _safe_resolve(wrapper_dir):
        return PraxionWrapper(delegate=read_recorded_delegate(wrapper_dir))
    return Foreign(dir_raw=raw, dir_abs=resolved)


def _safe_resolve(path: Path) -> Path:
    try:
        return path.resolve()
    except OSError:
        return path


# ---- Wrapper rendering ------------------------------------------------------


def _wrapper_chain_intact(path: Path, hook_name: str) -> bool:
    """True iff `path`'s body still invokes Praxion's own step for `hook_name` and that step exists.

    The pre-commit wrapper runs the gate file beside it, so a deleted gate breaks the chain though
    the wrapper's text is untouched. A wrapper written before the composed gate ran the bare
    template from the plugin; it still counts, since it still runs a gate.
    """
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return False
    if hook_name == COMPOSED_SLOT and GATE_FILENAME in content:
        return (path.parent / GATE_FILENAME).is_file()
    return chain_call_marker(hook_name) in content


# ---- Wrapper bodies ------------------------------------------------------------


def _write_wrapper_bodies(
    wrapper_dir: Path,
    delegate_raw: str,
    delegate_mode: str,
    plugin_root: Path,
    bodies: HookBodies,
) -> bool:
    """Render + write every hook's wrapper body; return True iff any byte changed.

    Idempotency: a target whose rendered content already
    matches is never rewritten, so a second call performs zero writes.
    """
    wrapper_dir.mkdir(parents=True, exist_ok=True)
    changed = write_chaining_files(wrapper_dir, bodies)
    for name in ALL_HOOK_NAMES:
        rendered = render_wrapper(
            hook_name=name,
            delegate_raw=delegate_raw,
            delegate_mode=delegate_mode,
            plugin_root=plugin_root,
        )
        changed |= write_if_changed(wrapper_dir / name, rendered.encode("utf-8"))
    return changed


# ---- Plain (non-chaining) install -------------------------------------------


def _read_past_hooks(
    plugin_root: Path, consequence: str
) -> tuple[Mapping[str, frozenset[str]], list[str]]:
    """The digests of the hooks earlier releases wrote, by slot, and a note saying `consequence`
    when the contract history is damaged (then no past hook is recognised)."""
    try:
        return read_past_digests(plugin_root).hooks, []
    except ValueError as error:
        return {}, [f"{error}; {consequence}"]


def _install_plain_slots(
    repo_root: Path, plugin_root: Path, bodies: HookBodies, hook_names: Collection[str]
) -> InstallResult:
    # A heal runs at session start, so a damaged history must not stop it: with no past to
    # recognise, an earlier release's gate is chained beside Praxion's, never lost.
    past_hooks, messages = _read_past_hooks(
        plugin_root, "an earlier release's gate is chained, not replaced"
    )
    hooks_dir = hooks_dir_for(repo_root)
    hooks_dir.mkdir(parents=True, exist_ok=True)
    # The shim comes first: the finalize hooks and the merge driver run through it.
    shim = hooks_dir / SHIM_NAME
    changed = write_if_changed(shim, bodies.shim)
    changed |= ensure_merge_driver(repo_root, shim)
    for name in (name for name in ALL_HOOK_NAMES if name in hook_names):
        past = past_hooks.get(name, frozenset())
        wrote, message = _install_plain_slot(hooks_dir, name, plugin_root, bodies, past)
        changed |= wrote
        messages.append(message)
    return InstallResult(changed=changed, messages=messages)


def _install_plain_slot(
    hooks_dir: Path, name: str, plugin_root: Path, bodies: HookBodies, past: frozenset[str]
) -> tuple[bool, str]:
    """Install (or idempotently refresh) one slot; return whether it wrote and what to report.

    The write is the content-aware top-up: a hook whose body has drifted from the shipped
    template (a pre-shim symlink to the dispatcher included) is replaced in place, and one
    comparison keeps a current hook from ever being touched.
    """
    slot_state = classify_hook_slot(hooks_dir, name, past)
    if isinstance(slot_state, PraxionWrapperFile):
        wrote = write_chaining_files(hooks_dir, bodies) | _write_wrapper_file(
            hooks_dir, name, plugin_root
        )
        verb = "wrapper refreshed" if wrote else "already Praxion-installed (wrapper) -- unchanged"
        return wrote, f"{name}: {verb}"
    if isinstance(slot_state, ForeignOccupied):
        _install_wrapper_file(hooks_dir, name, slot_state.path, plugin_root, bodies)
        return True, (
            f"{name}: non-Praxion hook present -> preserved at {name}.pre-praxion + wrapper installed"
        )
    if not write_if_changed(hooks_dir / name, bodies.slot(name)):
        return False, f"{name}: already current -- unchanged"
    return (
        True,
        f"{name}: {'installed' if isinstance(slot_state, Absent) else 'topped up to current template'}",
    )


def _install_wrapper_file(
    hooks_dir: Path, name: str, occupant: Path, plugin_root: Path, bodies: HookBodies
) -> None:
    backup = hooks_dir / f"{name}.pre-praxion"
    if not backup.exists():
        # Never overwrite an existing backup.
        occupant.replace(backup)
    write_chaining_files(hooks_dir, bodies)
    _write_wrapper_file(hooks_dir, name, plugin_root)


def _write_wrapper_file(hooks_dir: Path, name: str, plugin_root: Path) -> bool:
    """Write the wrapper that runs the occupant preserved at `<name>.pre-praxion`, then Praxion."""
    rendered = render_wrapper(
        hook_name=name,
        delegate_raw=str(hooks_dir / f"{name}.pre-praxion"),
        delegate_mode="file",
        plugin_root=plugin_root,
    )
    return write_if_changed(hooks_dir / name, rendered.encode("utf-8"))


# ---- Foreign-hooksPath adoption + wrapper refresh + heal --------------------


def _resolve_delegate_target(repo_root: Path, delegate: DelegateRef) -> Path:
    root = Path(delegate.raw)
    if not root.is_absolute():
        root = repo_root / delegate.raw
    return _safe_resolve(root)


def _is_self_delegation(delegate_abs: Path, wrapper_dir: Path) -> bool:
    return delegate_abs == _safe_resolve(wrapper_dir)


def _adopt_foreign(
    repo_root: Path, dir_raw: str, wrapper_dir: Path, plugin_root: Path, bodies: HookBodies
) -> InstallResult:
    wrapper_dir.mkdir(parents=True, exist_ok=True)
    write_recorded_delegate(wrapper_dir, dir_raw)
    _write_wrapper_bodies(wrapper_dir, dir_raw, "dir", plugin_root, bodies)
    ensure_merge_driver(repo_root, wrapper_dir / SHIM_NAME)
    run_git(repo_root, "config", "core.hooksPath", str(wrapper_dir))
    return InstallResult(
        changed=True, messages=[f"core.hooksPath -> {wrapper_dir} (delegate: {dir_raw})"]
    )


def _refresh_wrapper_bodies(
    repo_root: Path, wrapper_dir: Path | None, plugin_root: Path, bodies: HookBodies
) -> InstallResult:
    if wrapper_dir is None or not wrapper_dir.is_dir():
        return InstallResult(
            changed=False,
            messages=[],
            refused=True,
            reason="core.hooksPath names the Praxion wrapper directory but it is missing on disk",
        )
    delegate = read_recorded_delegate(wrapper_dir)
    if delegate is None:
        return InstallResult(
            changed=False,
            messages=[],
            refused=True,
            reason="wrapper directory has no recorded delegate",
        )
    changed = _write_wrapper_bodies(wrapper_dir, delegate.raw, "dir", plugin_root, bodies)
    changed |= ensure_merge_driver(repo_root, wrapper_dir / SHIM_NAME)
    if changed:
        return InstallResult(changed=True, messages=["wrapper bodies refreshed"])
    return InstallResult(changed=False, messages=["wrapper bodies already current -- no write"])


def _heal_from_unset(repo_root: Path, wrapper_dir: Path | None) -> InstallResult:
    """The hook-chain state machine's sixth row: hooksPath went Unset while a wrapper directory survives."""
    if wrapper_dir is None or not wrapper_dir.is_dir():
        return InstallResult(
            changed=False,
            messages=[
                "core.hooksPath is unset and no Praxion wrapper directory exists -- nothing to heal"
            ],
        )
    delegate = read_recorded_delegate(wrapper_dir)
    if delegate is not None:
        delegate_abs = _resolve_delegate_target(repo_root, delegate)
        if _is_self_delegation(delegate_abs, wrapper_dir):
            return InstallResult(
                changed=False,
                messages=[],
                refused=True,
                reason=f"recorded delegate '{delegate.raw}' resolves to the wrapper directory itself -- refusing (non-ping-pong invariant)",
            )
    run_git(repo_root, "config", "core.hooksPath", str(wrapper_dir))
    return InstallResult(changed=True, messages=[f"core.hooksPath restored -> {wrapper_dir}"])


# ---- The five(+one)-branch action table --------------------------------------


def install_or_heal(
    repo_root: Path,
    mode: str,
    plugin_root: Path,
    blocks: Mapping[str, str],
    *,
    hook_names: Collection[str] = ALL_HOOK_NAMES,
) -> InstallResult:
    """Observe, then act. ``mode`` is ``"install"`` or ``"heal"``.

    ``blocks`` is the project's full capability set (one commit-gate block body per
    capability); every branch writes the gate composed from all of it, so a caller always
    states the set, even when it is `NO_CAPABILITY_BLOCKS`.

    ``hook_names`` are the slots the plain install may write; a slot left out is never read,
    moved or chained, so a checkout whose own hook manager owns ``pre-commit`` keeps it. A
    wrapper directory still forwards every hook: it replaces the hooks directory git reads, so a
    name left out of it would stop the delegate's own hook from running.

    Only the ``Unset`` branch distinguishes install from heal: ``heal`` never
    onboards a fresh ``Absent``/``ForeignOccupied`` slot (that is
    install-only territory), it only restores a **known** wrapper. The
    ``Foreign`` and ``PraxionWrapper`` branches behave identically under
    either mode.
    """
    assert mode in ("install", "heal")
    hooks_state = observe_hooks_path(repo_root)
    bodies = load_hook_bodies(blocks)

    if isinstance(hooks_state, Unresolvable):
        return InstallResult(
            changed=False,
            messages=[],
            refused=True,
            reason=f"core.hooksPath is set to '{hooks_state.raw}' but {hooks_state.reason} -- refusing to install or heal",
        )

    if isinstance(hooks_state, PraxionWrapper):
        return _refresh_wrapper_bodies(repo_root, wrapper_dir_path(repo_root), plugin_root, bodies)

    if isinstance(hooks_state, Foreign):
        wrapper_dir = wrapper_dir_path(repo_root)
        if wrapper_dir is None:
            return InstallResult(
                changed=False,
                messages=[],
                refused=True,
                reason="cannot resolve the git common directory",
            )
        if _is_self_delegation(hooks_state.dir_abs, wrapper_dir):
            return InstallResult(
                changed=False,
                messages=[],
                refused=True,
                reason=f"observed core.hooksPath '{hooks_state.dir_raw}' resolves to Praxion's own wrapper directory -- refusing to self-delegate (non-ping-pong invariant)",
            )
        return _adopt_foreign(repo_root, hooks_state.dir_raw, wrapper_dir, plugin_root, bodies)

    # hooks_state is Unset from here.
    if mode == "heal":
        return _heal_from_unset(repo_root, wrapper_dir_path(repo_root))
    return _install_plain_slots(repo_root, plugin_root, bodies, hook_names)


# ---- Status -------------------------------------------------------------------


def build_status(repo_root: Path, plugin_root: Path) -> dict:
    hooks_state = observe_hooks_path(repo_root)
    report: dict = {
        "hooks_path_state": type(hooks_state).__name__,
        "delegate": None,
        "slots": [],
        "cannot_fire": [],
    }

    if isinstance(hooks_state, Unresolvable):
        report["reason"] = hooks_state.reason
        report["raw"] = hooks_state.raw
        report["cannot_fire"] = ["all slots -- core.hooksPath is set but unresolvable"]
        return report

    if isinstance(hooks_state, PraxionWrapper):
        report["delegate"] = hooks_state.delegate.raw if hooks_state.delegate else None
        report["slots"], report["cannot_fire"] = _wrapper_slot_status(repo_root)
        return report

    if isinstance(hooks_state, Foreign):
        report["delegate"] = hooks_state.dir_raw
        report["cannot_fire"] = list(ALL_HOOK_NAMES)
        report["slots"] = [
            {"name": n, "state": "not-yet-adopted", "praxion_can_fire": False}
            for n in ALL_HOOK_NAMES
        ]
        return report

    report["slots"], report["cannot_fire"] = _unset_slot_status(repo_root)
    return report


def _wrapper_slot_status(repo_root: Path) -> tuple[list[dict], list[str]]:
    """Each hook's slot in Praxion's wrapper directory, and the hooks whose chain cannot fire."""
    slots: list[dict] = []
    cannot_fire: list[str] = []
    wrapper_dir = wrapper_dir_path(repo_root)
    for name in ALL_HOOK_NAMES:
        slot_path = wrapper_dir / name if wrapper_dir is not None else None
        present = slot_path is not None and slot_path.is_file()
        chain_intact = present and slot_path is not None and _wrapper_chain_intact(slot_path, name)
        slot: dict[str, Any] = {
            "name": name,
            "state": "wrapper-file" if present else "absent",
            "praxion_can_fire": chain_intact,
        }
        if present:
            slot["chain_intact"] = chain_intact
        slots.append(slot)
        if not chain_intact:
            cannot_fire.append(name)
    return slots, cannot_fire


def _unset_slot_status(repo_root: Path) -> tuple[list[dict], list[str]]:
    """Each hook's slot in git's own hooks directory, and the hooks that cannot fire from it."""
    slots: list[dict] = []
    cannot_fire: list[str] = []
    hooks_dir = hooks_dir_for(repo_root)
    shim_present = (hooks_dir / SHIM_NAME).is_file()
    for name in ALL_HOOK_NAMES:
        slot_state = classify_hook_slot(hooks_dir, name)
        can_fire = isinstance(slot_state, (PraxionSymlink, PraxionWrapperFile))
        if runs_through_shim(hooks_dir / name) and not shim_present:
            can_fire = False
        slot: dict[str, Any] = {
            "name": name,
            "state": type(slot_state).__name__,
            "praxion_can_fire": can_fire,
        }
        if isinstance(slot_state, PraxionWrapperFile):
            slot["chain_intact"] = _wrapper_chain_intact(hooks_dir / name, name)
            can_fire = slot["praxion_can_fire"] = slot["chain_intact"]
        slots.append(slot)
        if not can_fire:
            cannot_fire.append(name)
    return slots, cannot_fire


# ---- Uninstall ----------------------------------------------------------------


def _take_praxion_slots_out(
    hooks_dir: Path,
    hook_names: Collection[str],
    past_hooks: Mapping[str, frozenset[str]],
    messages: list[str],
) -> bool:
    """Empty each of `hook_names` that holds Praxion's own hook, putting back, byte for byte, the
    hook it replaced from `<name>.pre-praxion`. Returns whether any slot changed."""
    changed = False
    for name in (name for name in ALL_HOOK_NAMES if name in hook_names):
        slot_state = classify_hook_slot(hooks_dir, name, past_hooks.get(name, frozenset()))
        if not isinstance(slot_state, (PraxionSymlink, PraxionWrapperFile)):
            continue
        backup = hooks_dir / f"{name}.pre-praxion"
        (hooks_dir / name).unlink()
        changed = True
        if backup.is_file():
            backup.replace(hooks_dir / name)
            messages.append(f"{name}: restored from backup")
        else:
            messages.append(f"{name}: removed (no backup -- was a fresh install)")
    return changed


def uninstall(
    repo_root: Path,
    plugin_root: Path | None = None,
    hook_names: Collection[str] = ALL_HOOK_NAMES,
) -> InstallResult:
    """Reverse Praxion's hook chain (`--uninstall`): unchain a delegate, drop the shim, the gate and
    the merge driver, and take each of `hook_names` that is Praxion's own out of its slot, putting
    back the hook it replaced. With `plugin_root` a hook an earlier release wrote, untouched, is
    Praxion's too; without it that hook is left, as it may be the team's. A slot left out of
    `hook_names` belongs to another manager and is never read."""
    hooks_state = observe_hooks_path(repo_root)
    past_hooks, messages = (
        _read_past_hooks(plugin_root, "an earlier release's hook is left in place")
        if plugin_root is not None
        else ({}, [])
    )
    changed = False

    if isinstance(hooks_state, (Foreign, PraxionWrapper)):
        wrapper_dir = wrapper_dir_path(repo_root)
        delegate = hooks_state.delegate if isinstance(hooks_state, PraxionWrapper) else None
        if wrapper_dir is not None and wrapper_dir.is_dir():
            recorded = read_recorded_delegate(wrapper_dir)
            if recorded is not None:
                delegate = recorded
        if delegate is not None:
            run_git(repo_root, "config", "core.hooksPath", delegate.raw)
            messages.append(f"core.hooksPath restored -> {delegate.raw}")
        else:
            run_git(repo_root, "config", "--unset", "core.hooksPath")
            messages.append("core.hooksPath unset")
        changed = True
        if wrapper_dir is not None and wrapper_dir.is_dir():
            shutil.rmtree(wrapper_dir)
            messages.append(f"removed wrapper directory {wrapper_dir}")

    hooks_dir = hooks_dir_for(repo_root)
    changed |= remove_machinery(repo_root, hooks_dir, messages)
    changed |= _take_praxion_slots_out(hooks_dir, hook_names, past_hooks, messages)

    if not changed:
        messages.append("nothing to uninstall")
    return InstallResult(changed=changed, messages=messages)


# ---- CLI ---------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--install",
        action="store_true",
        help="Install the hook chain (Unset+Absent/ForeignOccupied + Foreign adoption)",
    )
    mode.add_argument(
        "--heal", action="store_true", help="Restore a known wrapper; never onboards a fresh slot"
    )
    mode.add_argument(
        "--status",
        action="store_true",
        help="Report observed chain state; exit 1 if a slot cannot fire",
    )
    mode.add_argument(
        "--uninstall", action="store_true", help="Fully reverse Praxion's hook chain presence"
    )
    parser.add_argument(
        "--repo-root", help="Target repository root (default: git rev-parse --show-toplevel)"
    )
    parser.add_argument(
        "--plugin-root", help="Praxion plugin install root (default: this script's parent)"
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    return parser


def _print_result(result: InstallResult, *, as_json: bool) -> None:
    if as_json:
        payload = {
            "changed": result.changed,
            "messages": result.messages,
            "refused": result.refused,
            "reason": result.reason,
        }
        print(json.dumps(payload, indent=2))
        return
    if result.refused:
        print(f"install_git_hooks: refused -- {result.reason}", file=sys.stderr)
        return
    for message in result.messages:
        print(f"  {message}")


def _print_status(report: dict, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, default=str, indent=2))
        return
    print(f"core.hooksPath: {report['hooks_path_state']}")
    if report.get("delegate"):
        print(f"  delegate: {report['delegate']}")
    for slot in report.get("slots", []):
        marker = "ok" if slot["praxion_can_fire"] else "CANNOT FIRE"
        print(f"  {slot['name']}: {slot['state']} [{marker}]")
    for name in report.get("cannot_fire", []):
        print(f"  cannot fire: {name}")


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    repo_root = resolve_repo_root(args.repo_root, script_dir=SCRIPT_DIR)
    if not (repo_root / ".git").exists():
        print(f"install_git_hooks: not a git repository: {repo_root}", file=sys.stderr)
        return EXIT_ENVIRONMENT

    plugin_root = Path(args.plugin_root).resolve() if args.plugin_root else SCRIPT_DIR.parent

    if args.status:
        report = build_status(repo_root, plugin_root)
        _print_status(report, as_json=args.json)
        return EXIT_ACTIONABLE if report.get("cannot_fire") else EXIT_OK

    if args.uninstall:
        result = uninstall(repo_root, plugin_root)
        _print_result(result, as_json=args.json)
        return EXIT_OK

    mode = "install" if args.install else "heal"
    result = install_or_heal(repo_root, mode, plugin_root, NO_CAPABILITY_BLOCKS)
    _print_result(result, as_json=args.json)
    return EXIT_REFUSED if result.refused else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

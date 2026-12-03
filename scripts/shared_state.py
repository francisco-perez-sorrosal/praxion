#!/usr/bin/env python3
"""The shared-state command: take, check, accept and restore a pipeline's reference by hand.

A pipeline records the state every checkout and session on the machine shares (the git common
directory's hooks and configuration, the Praxion home, three Claude files) as its reference, and
later compares the machine against it. This is the command line over the library modules
(`_shared_state*.py`) that do the work; it adds no judgement of its own. The modules:
`_shared_state.py` types, comparison and judgement; `_shared_state_log.py` event log;
`_shared_state_report.py` report text; `_shared_state_capture.py` machine reading;
`_shared_state_store.py` the pipeline's locked store; `_shared_state_restore.py`
recognisers and byte-exact restore.

    shared_state.py reference <slug>      take the reference now (the intake does this once)
    shared_state.py authorise <slug>      record the intake's yes to unattended restores (a
                                          pipeline with no reference takes it first)
    shared_state.py check <slug> [--at recheck|agent-return|exit] [--agent NAME] [--json]
    shared_state.py accept <slug>         make the reported state the reference for its entries
    shared_state.py restore <slug>        put Praxion's own common-directory changes back, byte
                                          for byte (attended: a person asked for it)
    shared_state.py status <slug>         read-only: the counts line, the authorisation
                                          and a line per restore

`check` compares and logs; it never restores, at the exit least of all (a restore there would
hide the miss). A later `check` that finds the machine equal to the reference logs `cleared`. At
the exit, a difference no open disturbance covers is reported as one the per-step checks missed,
and a clean exit closes the reference and prints the counts line the calibration entry copies.
The step-loop driver's adapter restores a first disturbance of Praxion's own writes unattended,
once the pipeline authorised it. `status` prints the counts line (`disturbances`,
`unattended-restores`, `attended-restores`, `false-stops`) and whether restores are authorised.

Exit 0 clean or done, 1 disturbed, 2 cannot read or usage error (a check that could not read the
state never reports it clean). Started with no arguments under `PRAXION_COMMIT_PAYLOAD=1`, it is
the commit gate's judge instead (`_shared_state_gate.py`): it checks every pipeline of the working
directory's checkout that holds an active reference and exits 1 on a disturbance; if the library
modules fail to load it passes with one stderr line instead (the other entries raise). The repository
root is `--repo-root`, else git's toplevel of the working directory, never this file's location:
managed projects run this through a `~/.local/bin` link, where the file's location is the plugin.
A plugin-cache root is refused.

Stdlib only, and 3.9-safe: no runtime `X | Y`, no `match`. The file is executable.
Tests: `scripts/test_shared_state_command.py`
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

try:
    from _contract_quality import detect_stacks
    from _project_apply_local import chosen_blocks
    from _project_contract import Contract, load_contract
    from _project_stamp import STAMP_PATH, Stamp, StampReading, StampUnreadable, parse_stamp
    from _repo_root import git_toplevel_from_cwd, is_plugin_cache_path
    from _shared_state import (
        Absent,
        AgentReturn,
        Change,
        CheckPoint,
        Entry,
        Exit,
        PraxionOwn,
        Recheck,
        Reference,
        ShellCommit,
        Snapshot,
        TakenBy,
        UnreadableReferenceError,
        compare,
        judge,
        take_reference,
    )
    from _shared_state_capture import (
        STORES_DIRNAME,
        CommonDirUnresolvedError,
        capture,
        resolve_locations,
    )
    from _shared_state_gate import judge_commit
    from _shared_state_log import (
        Authorised,
        ChangeAccepted,
        DisturbanceFound,
        ExitChecked,
        ExitOutcome,
        Lifecycle,
        LoggedChange,
        Record,
        ReferenceFound,
        Restored,
        RestoreDidNotTake,
        RestoreMode,
        RestoreRan,
        check_point_name,
    )
    from _shared_state_report import DisturbanceReport, Report, ReportedChange, render_report
    from _shared_state_restore import Restored as RestoreDone
    from _shared_state_restore import gather_recognisers, restore
    from _shared_state_store import (
        AI_WORK_DIRNAME,
        PipelineStore,
        StoredReference,
        StoreError,
        existing_stores,
        gather_blobs,
    )
except Exception as error:  # noqa: BLE001  # whatever fails to load, the commit entry hears of it
    # The commit gate runs this file with `--blocking`, where a traceback exits 1 and becomes a
    # refusal: a library that cannot load would block commits in every managed project. The
    # commit entry passes with one line instead; every other entry raises as it always did.
    if not (
        __name__ == "__main__"
        and not sys.argv[1:]
        and os.environ.get("PRAXION_COMMIT_PAYLOAD") == "1"  # COMMIT_PAYLOAD_ENV, below
    ):
        raise
    detail = " ".join(f"{type(error).__name__}: {error}".split())
    print(f"shared_state gate: cannot load its code ({detail}); passing.", file=sys.stderr)
    sys.exit(0)

EXIT_DONE = 0
EXIT_DISTURBED = 1
EXIT_CANNOT_READ = 2

AT_RECHECK = "recheck"
AT_AGENT_RETURN = "agent-return"
AT_EXIT = "exit"
CHECK_POINTS = (AT_RECHECK, AT_AGENT_RETURN, AT_EXIT)
AT_SHELL_COMMIT = "shell-commit"  # the commit gate's check point: no verb names it
COMMIT_PAYLOAD_ENV = "PRAXION_COMMIT_PAYLOAD"

# The script's own release: it names the plugin whose templates and history the recognisers read,
# the way `install_git_hooks.py` names its plugin root.
PLUGIN_ROOT = Path(__file__).resolve().parent.parent


class CannotProceedError(Exception):
    """The command cannot do what was asked, and says why: exit 2 (or 1 when `code` says so)."""

    def __init__(self, message: str, code: int = EXIT_CANNOT_READ) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Context:
    """What every verb needs, resolved once: the pipeline's store and where Praxion's release is."""

    slug: str
    root: Path
    store: PipelineStore
    plugin_root: Path
    at: str
    agent: Optional[str]  # noqa: UP045
    as_json: bool


# --- The command line ------------------------------------------------------------------------


def main(argv: Optional[Sequence[str]] = None) -> int:  # noqa: UP045
    given = sys.argv[1:] if argv is None else argv
    if not given and os.environ.get(COMMIT_PAYLOAD_ENV) == "1":
        return judge_commit(check_shell_commit)
    args = _parser().parse_args(argv)
    try:
        ctx = _context(args)
        return _VERBS[args.verb](ctx)
    except CannotProceedError as refusal:
        print(f"shared_state: {refusal}", file=sys.stderr)
        return refusal.code
    except (
        StoreError,
        CommonDirUnresolvedError,
        UnreadableReferenceError,
        OSError,
        ValueError,
    ) as error:
        print(f"shared_state: {error}", file=sys.stderr)
        return EXIT_CANNOT_READ


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("slug", help="the pipeline's task slug")
    common.add_argument("--repo-root", help="the checkout (default: git's toplevel of the cwd)")
    common.add_argument("--plugin-root", help="the installed Praxion release (default: this one)")
    parser = argparse.ArgumentParser(prog="shared_state.py", description=__doc__.split("\n")[0])
    verbs = parser.add_subparsers(dest="verb", required=True)
    for name in _VERBS:
        verb = verbs.add_parser(name, parents=[common])
        if name == "check":
            verb.add_argument("--at", choices=CHECK_POINTS, default=AT_RECHECK)
            verb.add_argument("--agent", help="the agent whose return is checked (agent-return)")
            verb.add_argument("--json", action="store_true", help="print one JSON object")
    return parser


def _context(args: argparse.Namespace) -> Context:
    root = _resolve_root(args.repo_root)
    at = getattr(args, "at", AT_RECHECK)
    agent = getattr(args, "agent", None)
    if at == AT_AGENT_RETURN and not agent:
        raise CannotProceedError("--at agent-return names the agent with --agent NAME")
    return Context(
        slug=args.slug,
        root=root,
        store=PipelineStore.for_task(root, args.slug),
        plugin_root=Path(args.plugin_root).resolve() if args.plugin_root else PLUGIN_ROOT,
        at=at,
        agent=agent,
        as_json=getattr(args, "json", False),
    )


def _resolve_root(given: Optional[str]) -> Path:  # noqa: UP045
    root = Path(given).resolve() if given else git_toplevel_from_cwd()
    if root is None:
        raise CannotProceedError("not in a git checkout: name it with --repo-root")
    root = root.resolve()
    if is_plugin_cache_path(root):
        raise CannotProceedError(f"{root} is an installed-plugin cache, not a checkout")
    return root


# --- reference, authorise, status -------------------------------------------------------------


def take_pipeline_reference(root: Path, store: PipelineStore, taken_by: TakenBy) -> Reference:
    """Read the machine and keep it as the pipeline's reference; refuses what it cannot read.

    The one way a reference is taken, shared by the intake's verb and the driver's first call.
    """
    locations = resolve_locations(root)
    stores = _existing_store_names(locations.praxion_home)
    snapshot = capture(locations, stores)
    reference = take_reference(snapshot, _utc_now(), taken_by)
    store.create_reference(reference, gather_blobs(reference))
    return reference


def _verb_reference(ctx: Context) -> int:
    _require_pipeline(ctx)
    if ctx.store.reference_path.exists():
        stored = ctx.store.read_reference()
        print(f"{ctx.slug} already holds a reference, taken {stored.reference.taken_at}")
        return EXIT_DONE
    reference = take_pipeline_reference(ctx.root, ctx.store, TakenBy.INTAKE)
    print(f"reference taken for {ctx.slug} at {reference.taken_at}")
    return EXIT_DONE


def _require_pipeline(ctx: Context) -> None:
    if not ctx.store.root.parent.is_dir():
        raise CannotProceedError(f"{AI_WORK_DIRNAME}/{ctx.slug} does not exist in {ctx.root}")


def _verb_authorise(ctx: Context) -> int:
    """The intake's yes. A pipeline that holds no reference yet takes it first, as the intake
    does, so the yes always belongs to a reference."""
    _require_pipeline(ctx)
    if not ctx.store.reference_path.exists():
        reference = take_pipeline_reference(ctx.root, ctx.store, TakenBy.INTAKE)
        print(f"reference taken for {ctx.slug} at {reference.taken_at}")
    with _holding(ctx):
        _stored, lifecycle = _open_reference(ctx)
        if lifecycle.authorised:
            print(f"{ctx.slug} already authorises unattended restores")
            return EXIT_DONE
        ctx.store.append_event(Authorised())
    print(f"{ctx.slug} authorises unattended restores of the git common directory")
    return EXIT_DONE


def _verb_status(ctx: Context) -> int:
    if not ctx.store.reference_path.exists():
        print(f"{ctx.slug} holds no reference")
        return EXIT_DONE
    stored = ctx.store.read_reference()
    lifecycle = ctx.store.read_lifecycle()
    state = "closed" if lifecycle.closed else "active"
    authorised = "yes" if lifecycle.authorised else "no"
    print(f"reference {state}, taken {stored.reference.taken_at}")
    print(f"{counts_line(lifecycle)} restores-authorised={authorised}")
    for line in restored_lines(lifecycle):
        print(line)
    return EXIT_DONE


def counts_line(lifecycle: Lifecycle) -> str:
    """How the check behaved over the pipeline: the line the calibration entry copies."""
    counts = lifecycle.counts
    return (
        f"shared-state: disturbances={counts.disturbances} "
        f"unattended-restores={counts.unattended_restores} "
        f"attended-restores={counts.attended_restores} false-stops={counts.false_stops}"
    )


def restored_lines(lifecycle: Lifecycle) -> tuple[str, ...]:
    """One greppable line per restore the log holds, entries by name and fingerprints only: the
    lines the calibration entry copies after the counts line."""
    return tuple(
        _restored_line(record, record.status)
        for record in lifecycle.records
        if isinstance(record.status, Restored)
    )


def _restored_line(record: Record, status: Restored) -> str:
    own = (
        change.entry.label
        for change in record.disturbance.changes
        if isinstance(change.eligibility, PraxionOwn)
    )
    return (
        f"restored n={record.number} "
        f"at={check_point_name(record.disturbance.check_point)} when={status.at or 'unknown'} "
        f"entries={','.join(own)} reference={status.reference_fp} "
        f"disturbed={status.disturbed_fp} mode={status.mode.value}"
    )


# --- check ------------------------------------------------------------------------------------


def _verb_check(ctx: Context) -> int:
    with _holding(ctx):
        stored, lifecycle = _open_reference(ctx)
        changes = _changes_now(stored)
        if not changes:
            return _report_clean(ctx, stored, _log_cleared(ctx, lifecycle))
        return _report_disturbed(ctx, stored, lifecycle, changes)


def check_shell_commit(root: Path, slug: str) -> tuple[int, str]:
    """The commit gate's check of one pipeline: the exit code and the short report it printed.

    The same comparison as `check`, logged as found at a shell commit. A refusal to proceed
    (a reference a clean exit just closed, one that was never taken) is a `StoreError`: the gate
    reads it as a state that cannot be read.
    """
    ctx = Context(
        slug=slug,
        root=root,
        store=PipelineStore.for_task(root, slug),
        plugin_root=PLUGIN_ROOT,
        at=AT_SHELL_COMMIT,
        agent=None,
        as_json=False,
    )
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed):
            code = _verb_check(ctx)
    except CannotProceedError as refusal:
        raise StoreError(str(refusal)) from refusal
    return code, printed.getvalue()


def _report_clean(ctx: Context, stored: StoredReference, lifecycle: Lifecycle) -> int:
    if ctx.at == AT_EXIT:
        lifecycle = ctx.store.append_event(ExitChecked(ExitOutcome.CLEAN, ()))
    text = f"the shared state matches the reference taken {stored.reference.taken_at}"
    if ctx.at == AT_EXIT:
        text = f"{text}\n{counts_line(lifecycle)}"
    _emit(ctx, {"outcome": "clean", "counts": counts_line(lifecycle)}, text)
    return EXIT_DONE


def _report_disturbed(
    ctx: Context, stored: StoredReference, lifecycle: Lifecycle, changes: tuple[Change, ...]
) -> int:
    reported = _judge_all(ctx, stored, changes)
    covered = _covered_entries(lifecycle)
    lifecycle, record = _log_disturbance(ctx, lifecycle, reported)
    missed = _missed_by_per_step_checks(ctx, covered, changes)
    if ctx.at == AT_EXIT:
        lifecycle = ctx.store.append_event(ExitChecked(ExitOutcome.STOPPED, missed))
    report = _render(ctx, stored, lifecycle, record, reported)
    ctx.store.write_report(record.number, report.full)
    text = report.short
    if missed:
        names = ", ".join(entry.label for entry in missed)
        text = f"The exit found a difference the per-step checks missed: {names}\n{text}"
    _emit(ctx, _disturbed_payload(ctx, record, reported, report.short), text)
    return EXIT_DISTURBED


def _log_disturbance(
    ctx: Context, lifecycle: Lifecycle, reported: tuple[ReportedChange, ...]
) -> tuple[Lifecycle, Record]:
    """Log the disturbance unless it re-reports the open one (the same state found again)."""
    fingerprint = post_fingerprint(item.change for item in reported)
    numbering = lifecycle.numbering(fingerprint)
    if not numbering.re_report:
        logged = tuple(
            LoggedChange(item.change.entry, item.change.kind, item.eligibility) for item in reported
        )
        event = DisturbanceFound(numbering.n, _check_point(ctx), logged, fingerprint)
        lifecycle = ctx.store.append_event(event)
    return lifecycle, lifecycle.records[numbering.n - 1]


def _covered_entries(lifecycle: Lifecycle) -> frozenset[Entry]:
    """The entries the open disturbance already reported: a difference there is not a miss."""
    record = lifecycle.open
    if record is None:
        return frozenset()
    return frozenset(change.entry for change in record.disturbance.changes)


def _missed_by_per_step_checks(
    ctx: Context, covered: frozenset[Entry], changes: tuple[Change, ...]
) -> tuple[Entry, ...]:
    """At the exit, the changed entries no open disturbance covers; empty at any other point."""
    if ctx.at != AT_EXIT:
        return ()
    return tuple(change.entry for change in changes if change.entry not in covered)


def _check_point(ctx: Context) -> CheckPoint:
    if ctx.at == AT_EXIT:
        return Exit()
    if ctx.at == AT_SHELL_COMMIT:
        return ShellCommit()
    if ctx.at == AT_AGENT_RETURN and ctx.agent:
        return AgentReturn(ctx.agent)
    return Recheck()


def _render(
    ctx: Context,
    stored: StoredReference,
    lifecycle: Lifecycle,
    record: Record,
    reported: tuple[ReportedChange, ...],
) -> Report:
    return render_report(
        DisturbanceReport(
            slug=ctx.slug,
            n=record.number,
            check_point=record.disturbance.check_point,
            changes=reported,
            reference_taken_at=stored.reference.taken_at,
            handling=record.status,
            authorised=lifecycle.authorised,
            earlier=lifecycle.records[: record.number - 1],
            store_dir=ctx.store.root,
        )
    )


def _disturbed_payload(
    ctx: Context, record: Record, reported: tuple[ReportedChange, ...], short: str
) -> dict:
    return {
        "outcome": "disturbed",
        "disturbance": record.number,
        "entries": [
            {
                "entry": item.change.entry.label,
                "kind": item.change.kind.value,
                "unattended": isinstance(item.eligibility, PraxionOwn),
            }
            for item in reported
        ],
        "report": str(ctx.store.report_path(record.number)),
        "short": short,
    }


# --- accept and restore ------------------------------------------------------------------------


def _verb_accept(ctx: Context) -> int:
    with _holding(ctx):
        stored, lifecycle = _open_reference(ctx)
        record = _require_open(lifecycle, "accept")
        current = _snapshot_now(stored)
        changes = compare(stored.reference, current)
        if not changes:
            return _cleared_by_hand(ctx, record)
        _require_reported_state(record, changes)
        entries = tuple(change.entry for change in changes)
        accepted = _accepted(stored.reference, current, entries)
        ctx.store.replace_reference(accepted, gather_blobs(accepted))
        ctx.store.append_event(ChangeAccepted(record.number, entries))
    names = ", ".join(entry.label for entry in entries)
    print(f"accepted disturbance {record.number}: {names} are now the reference")
    return EXIT_DONE


def _accepted(old: Reference, current: Snapshot, entries: Iterable[Entry]) -> Reference:
    """`old` with the current state of `entries` and nothing else changed, as it was taken."""
    states = dict(old.snapshot.states)
    for entry in entries:
        after = current.state(entry)
        if isinstance(after, Absent):
            states.pop(entry, None)
        else:
            states[entry] = after
    return take_reference(Snapshot(old.snapshot.locations, states), old.taken_at, old.taken_by)


def _verb_restore(ctx: Context) -> int:
    with _holding(ctx):
        stored, lifecycle = _open_reference(ctx)
        record = _require_open(lifecycle, "restore")
        changes = _changes_now(stored)
        if not changes:
            return _cleared_by_hand(ctx, record)
        _require_reported_state(record, changes)
        own = tuple(item for item in _judge_all(ctx, stored, changes) if _is_own(item))
        if not own:
            print("nothing in this disturbance is Praxion's own write: accept it or fix it by hand")
            return EXIT_DISTURBED
        return _restore_and_log(ctx, stored, record, own)


def _is_own(item: ReportedChange) -> bool:
    return isinstance(item.eligibility, PraxionOwn)


def _restore_and_log(
    ctx: Context, stored: StoredReference, record: Record, own: tuple[ReportedChange, ...]
) -> int:
    outcome = restore(ctx.store, own)
    if isinstance(outcome, RestoreDone):
        reference_fp = reference_fingerprint(stored.reference)
        disturbed_fp = record.disturbance.post_fingerprint
        mode = RestoreMode.ATTENDED
        at = _utc_now()
        ctx.store.append_event(RestoreRan(record.number, mode, reference_fp, disturbed_fp, at))
        print(f"restored {len(outcome.entries)} entries of disturbance {record.number}")
        return EXIT_DONE
    ctx.store.append_event(RestoreDidNotTake(record.number, outcome.reason))
    print(f"the restore did not take: {outcome.reason}")
    return EXIT_DISTURBED


def _cleared_by_hand(ctx: Context, record: Record) -> int:
    ctx.store.append_event(ReferenceFound(record.number))
    print(f"disturbance {record.number} is gone: the state equals the reference")
    return EXIT_DONE


def _require_open(lifecycle: Lifecycle, what: str) -> Record:
    record = lifecycle.open
    if record is None:
        raise CannotProceedError(f"no open disturbance to {what}: run `check` first")
    return record


def _require_reported_state(record: Record, changes: tuple[Change, ...]) -> None:
    """Refuse to act on a state the person has not been shown: it moved since it was reported."""
    if post_fingerprint(changes) != record.disturbance.post_fingerprint:
        raise CannotProceedError(
            f"the state changed since disturbance {record.number} was reported: run `check`",
            EXIT_DISTURBED,
        )


# --- Reading the machine ----------------------------------------------------------------------


@contextlib.contextmanager
def _holding(ctx: Context) -> Iterator[None]:
    """The pipeline's lock, taken only for a pipeline that holds a reference: the lock lives in
    the store, and a store nobody created is a missing reference, not a lock that cannot open."""
    if not ctx.store.reference_path.exists():
        raise CannotProceedError(f"{ctx.slug} holds no reference: run `reference` first")
    with ctx.store.locked():
        yield


def _open_reference(ctx: Context) -> tuple[StoredReference, Lifecycle]:
    stored = ctx.store.read_reference()
    lifecycle = ctx.store.read_lifecycle()
    if lifecycle.closed:
        raise CannotProceedError(f"{ctx.slug}'s reference was closed by a clean exit")
    return stored, lifecycle


def _snapshot_now(stored: StoredReference) -> Snapshot:
    """The machine as the reference reads it: the same places, the same state stores."""
    reference = stored.reference
    return capture(reference.snapshot.locations, existing_stores(reference))


def _changes_now(stored: StoredReference) -> tuple[Change, ...]:
    return compare(stored.reference, _snapshot_now(stored))


def _judge_all(
    ctx: Context, stored: StoredReference, changes: tuple[Change, ...]
) -> tuple[ReportedChange, ...]:
    recognisers = gather_recognisers(
        stored.reference.snapshot.locations,
        changes,
        blocks=chosen_gate_blocks(ctx.root, ctx.plugin_root),
        plugin_root=ctx.plugin_root,
    )
    return tuple(ReportedChange(change, judge(change, recognisers)) for change in changes)


def chosen_gate_blocks(root: Path, plugin_root: Path) -> Mapping[str, str]:
    """The commit gate's blocks this project's onboarding composed its gate from, read the way
    `praxion-project apply` reads them: the stamp's answers select the contract's rows, and the
    selected rows name the blocks. With no stamp, or one that records no current answers, the
    whole set is kept: a gate composed otherwise is then not recognised, and a restore stops."""
    contract = load_contract(plugin_root)
    stamp = _read_stamp(root, contract)
    if not isinstance(stamp, Stamp):
        return contract.gate_blocks
    rows = contract.for_stacks(detect_stacks(root)).select(stamp.answers, stamp.profile)
    return chosen_blocks(rows, contract.gate_blocks)


def _read_stamp(root: Path, contract: Contract) -> Optional[StampReading]:  # noqa: UP045
    """The project's onboarding stamp, or `None` when there is none or it cannot be read: an
    unreadable stamp is `praxion-project`'s to report, and here it only keeps the whole set."""
    try:
        text = (root / STAMP_PATH).read_text(encoding="utf-8")
        return parse_stamp(text, contract.every_row, contract.version)
    except (OSError, UnicodeDecodeError, StampUnreadable):
        return None


def _log_cleared(ctx: Context, lifecycle: Lifecycle) -> Lifecycle:
    """A comparison that finds the state equal to the reference ends any open disturbance."""
    record = lifecycle.open
    if record is None:
        return lifecycle
    return ctx.store.append_event(ReferenceFound(record.number))


def _existing_store_names(praxion_home: Path) -> tuple[str, ...]:
    """The state stores under the Praxion home, named as `capture` wants them: each is one entry,
    its history is not watched. A directory that cannot be listed gives none; `capture` then reads
    the same failure and names it as an unreadable entry, which refuses the reference."""
    try:
        names = sorted(os.listdir(praxion_home / STORES_DIRNAME))
    except OSError:
        return ()
    return tuple(
        f"{STORES_DIRNAME}/{name}"
        for name in names
        if (praxion_home / STORES_DIRNAME / name).is_dir()
        and not (praxion_home / STORES_DIRNAME / name).is_symlink()
    )


# --- Fingerprints and output ------------------------------------------------------------------


def post_fingerprint(changes: Iterable[Change]) -> str:
    """Identifies the disturbed state: the same changed entries in the same state give the same
    text, so a state found again is one disturbance and a different state is the next one."""
    digest = hashlib.sha256()
    for change in changes:
        digest.update(f"{change.entry.label}\0{change.after!r}\0".encode())
    return digest.hexdigest()


def reference_fingerprint(reference: Reference) -> str:
    """Identifies the reference's content, for the log of a restore that put it back."""
    digest = hashlib.sha256()
    for entry, state in sorted(reference.snapshot.states.items(), key=lambda item: item[0].label):
        digest.update(f"{entry.label}\0{state!r}\0".encode())
    return digest.hexdigest()


def _emit(ctx: Context, payload: dict, text: str) -> None:
    print(json.dumps(payload, indent=1) if ctx.as_json else text)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_VERBS = {
    "reference": _verb_reference,
    "authorise": _verb_authorise,
    "check": _verb_check,
    "accept": _verb_accept,
    "restore": _verb_restore,
    "status": _verb_status,
}

if __name__ == "__main__":
    sys.exit(main())

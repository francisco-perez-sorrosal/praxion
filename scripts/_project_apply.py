"""The use stage for committed surfaces: carry out the file actions of a `Plan`, in the plan's order.

`apply_committed(plan, contract, root, template_text)` writes what each `add`, `update` and `take`
action of a committed surface calls for, and the stamp last. The edit of every shared file is a
pure function of its current text, so what Praxion adds is the whole difference:

- a block under a heading is replaced in place, or appended when its heading is not there; the
  user's sections, and the blank lines around the block, stay as they were; a block fenced by a
  top-level YAML key is replaced the same way, every other key staying byte for byte;
- the hub commit of a seeded workflow is moved by its one pinned `uses:` line alone;
- lines are added at the end of Praxion's own comment block (or in a new one at the end of the
  file) and retired lines are dropped; every other line stays, in order;
- JSON entries are added to the array at the pointer, retired ones dropped, and every entry Praxion
  never shipped stays, in order. A document that needs no change is not rewritten at all; one that
  does is written back with its own indentation (on one line when it was written on one) and line
  endings, so only its layout can differ;
- a JSON setting is set at its pointer, the objects leading to it (and the file, as `{}`) created
  when absent; every other key stays where it was, and a document already holding the value is
  not rewritten;
- a ledger's declared region is repaired and the rows under it are never read; a ledger that is
  still, byte for byte, a template an earlier release seeded is replaced by today's, as a seed is;
- a retired setting is removed while it holds the value Praxion wrote, and an object it leaves
  empty goes with it;
- a `remove` takes Praxion's part out again and leaves the rest of the file as it was: a whole
  file Praxion wrote is deleted; a block goes with the blank line that set it off, lines with
  their heading once none is left, entries with an array they leave empty, and a setting with
  each object it leaves empty; a file Praxion's part was all of (blank, or `{}`) is deleted;
- a new file whose text opens with `#!` is a script, and is made executable as it is created;
- the stamp keeps the keys it does not know (`render_stamp`).

Each file lands by a temporary file renamed into place, so a reader sees the old file or the new
one and a failure leaves no half-written file. A write whose bytes equal the file's is skipped, so
a re-run of a current project changes nothing. Nothing here stages or commits: the user's own
diff review is the next step.

A record that `remove` archived to git history is brought back by `restore_record`, before the
plan is made: it writes the record's files into the tree from a commit, and stages nothing.

The plan is judged before anything is written: an `--expect` digest that is not the plan's own
refuses the run (`plan-changed`). A write that fails stops the run and says how many files it had
changed; running `apply` again finishes the job.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType

from _exit_contract import EnvironmentProblem
from _git_runner import GitUnavailableError, run_git
from _project_contract import Contract
from _project_plan import STAMP_SURFACE_ID, Action, ActionVerb, Plan, PlanRefused
from _project_render import RecordInfo, RecordState
from _project_snapshot import STATE_DIRECTORY, declared_region, hub_pin_pattern
from _project_stamp import render_stamp
from _project_surface import (
    CreateIfAbsent,
    EnsureLines,
    Fence,
    HubPin,
    JsonEntries,
    JsonSetting,
    ManagedBlock,
    ManagedHeader,
    Policy,
    Scope,
    Seed,
    SurfaceSpec,
)
from _template_doc import installed_text
from _yaml_key_block import replace_key_block, without_key_block
from canonical_block_identity import find_heading_span

DIGEST_PREFIX = "sha256:"
DEFAULT_JSON_INDENT = "  "
_BLANK_TEXTS = ("", "{}")

# The verbs that change a file; a keep only moves a baseline the stamp records.
_WRITING_VERBS = frozenset({ActionVerb.ADD, ActionVerb.UPDATE, ActionVerb.TAKE, ActionVerb.REMOVE})
_SHEBANG = b"#!"
_LEADING_WHITESPACE = re.compile(r"^([ \t]+)\S", re.MULTILINE)
_SECTION_HEADING = "## "
_ABSENT = object()

TemplateText = Callable[[SurfaceSpec], str]
# The sha256 of each whole template earlier releases seeded, by surface id.
PastTemplates = Mapping[str, frozenset[str]]
NO_PAST_TEMPLATES: PastTemplates = MappingProxyType({})


class WriteFailed(EnvironmentProblem):
    """A file could not be written or edited. `written` counts the files already changed, which
    the message states because apply is not undone, only finished by running it again."""

    code = "write-failed"

    def __init__(self, path: str, reason: str, written: int) -> None:
        super().__init__(f"writing {path} failed ({reason}).")
        self.path = path
        self.reason = reason
        self.written = written


def template_reader(plugin_root: Path) -> TemplateText:
    """The plain reader of a row's template: the text it installs, its maintainer header
    stripped. A caller whose templates carry a per-project value (an instant, a layout) fills
    it in and hands in its own `TemplateText`."""

    def read(spec: SurfaceSpec) -> str:
        template = getattr(spec.policy, "template", None)
        if template is None:
            raise ValueError(f"surface {spec.id} has no template")
        return installed_text((plugin_root / template).read_bytes().decode("utf-8"))

    return read


def apply_committed(
    plan: Plan,
    contract: Contract,
    root: Path,
    template_text: TemplateText,
    *,
    expect: str | None = None,
    past_templates: PastTemplates = NO_PAST_TEMPLATES,
) -> tuple[str, ...]:
    """Write the committed-file actions of `plan` under `root`, in the plan's order; the paths
    written, in that order. Local machinery is not touched. `past_templates` are what earlier
    releases seeded, so a ledger still holding one whole is replaced rather than repaired."""
    _refuse_unapproved(plan, expect)
    specs = {spec.id: spec for spec in contract.surfaces}
    written: list[str] = []
    for action in plan.actions:
        if not _is_file_write(action):
            continue
        try:
            changed = _carry_out(action, specs, plan, root, template_text, past_templates)
        except (OSError, ValueError) as error:
            reason = getattr(error, "strerror", None) or str(error)
            raise WriteFailed(action.path, reason, len(written)) from error
        if changed:
            written.append(action.path)
    return tuple(written)


def _refuse_unapproved(plan: Plan, expect: str | None) -> None:
    if expect is not None and expect.removeprefix(DIGEST_PREFIX) != plan.digest:
        raise PlanRefused(
            "plan-changed",
            "the plan is no longer the one that was approved.",
            "Something changed since it was computed.",
            "praxion-project plan, review, and approve again.",
        )


def _is_file_write(action: Action) -> bool:
    return action.scope is Scope.COMMITTED and action.verb in _WRITING_VERBS and action.writes


def _carry_out(
    action: Action,
    specs: dict[str, SurfaceSpec],
    plan: Plan,
    root: Path,
    template_text: TemplateText,
    past_templates: PastTemplates,
) -> bool:
    """Gather the file's current bytes, compute the new ones, write them when they differ."""
    path = root / action.path
    current = _read_current(path)
    if action.surface_id == STAMP_SURFACE_ID:
        if plan.stamp is None:
            raise ValueError("the plan holds a stamp action and no stamp")
        edited: bytes | None = render_stamp(plan.stamp)
    elif action.verb is ActionVerb.REMOVE:
        edited = _without(specs[action.surface_id], current, is_link=path.is_symlink())
    else:
        spec = specs[action.surface_id]
        edited = _edited(spec, current, template_text, past_templates.get(spec.id, frozenset()))
    if edited == current:
        return False
    if edited is None:
        path.unlink()
    else:
        _write_atomically(path, edited)
    return True


def _read_current(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _edited(
    spec: SurfaceSpec,
    current: bytes | None,
    template_text: TemplateText,
    past_templates: frozenset[str],
) -> bytes:
    policy: Policy = spec.policy
    before = None if current is None else current.decode("utf-8")
    if isinstance(policy, Seed) and policy.pin is not None and before is not None:
        return _repinned(before, policy.pin).encode("utf-8")
    if isinstance(policy, (CreateIfAbsent, Seed)):
        return template_text(spec).encode("utf-8")
    if isinstance(policy, ManagedBlock) and policy.fence is Fence.TOP_LEVEL_KEY:
        return _managed_key_block(before, template_text(spec), policy.fence_id).encode("utf-8")
    if isinstance(policy, ManagedBlock):
        return _managed_block(before, template_text(spec), policy.fence_id).encode("utf-8")
    if isinstance(policy, ManagedHeader) and _is_past_template(current, past_templates):
        return template_text(spec).encode("utf-8")
    if isinstance(policy, ManagedHeader):
        return _managed_header(before, template_text(spec), policy.region).encode("utf-8")
    if isinstance(policy, EnsureLines):
        return _ensure_lines(before, policy).encode("utf-8")
    if isinstance(policy, JsonEntries):
        return _json_entries(before, policy, current)
    if isinstance(policy, JsonSetting):
        return _json_setting(before, policy, current)
    raise ValueError(f"surface {spec.id} is not a committed file Praxion writes")


def _without(spec: SurfaceSpec, current: bytes | None, *, is_link: bool) -> bytes | None:
    """The file with Praxion's part of it taken out; `None` deletes it. A file Praxion's part was
    all of (a blank text, an empty JSON object) goes too: it is the file a setup created. Not when
    the path is a link into a sidecar, whose file stays as the sidecar held it."""
    if current is None or isinstance(spec.policy, CreateIfAbsent):
        return None
    edited = _part_taken_out(spec, current)
    left_blank = edited != current and edited.decode("utf-8").strip() in _BLANK_TEXTS
    return None if left_blank and not is_link else edited


def _part_taken_out(spec: SurfaceSpec, current: bytes) -> bytes:
    policy: Policy = spec.policy
    before = current.decode("utf-8")
    if isinstance(policy, ManagedBlock) and policy.fence is Fence.TOP_LEVEL_KEY:
        return without_key_block(before, policy.fence_id).encode("utf-8")
    if isinstance(policy, ManagedBlock):
        return _without_block(before, policy.fence_id).encode("utf-8")
    if isinstance(policy, EnsureLines):
        return _without_lines(before, policy).encode("utf-8")
    if isinstance(policy, JsonEntries):
        return _without_entries(before, policy, current)
    if isinstance(policy, JsonSetting):
        return _without_setting(before, policy, current)
    raise ValueError(f"surface {spec.id} is not a committed file Praxion removes its part of")


def _is_past_template(current: bytes | None, past_templates: frozenset[str]) -> bool:
    return current is not None and hashlib.sha256(current).hexdigest() in past_templates


# --- The record, brought back from git history -----------------------------------------------


def restore_source(record: RecordInfo, named: str) -> str:
    """The commit to bring the record back from: `named` when the person named one (`""` when
    they did not), else the last commit that held it. A record still in the tree is refused, since
    restoring over it would overwrite files the person may have changed."""
    if record.state is RecordState.PRESENT:
        raise PlanRefused(
            "record-present",
            f"{STATE_DIRECTORY}/ is already in the project.",
            "Restoring over it would overwrite files that may have changed.",
            f"move {STATE_DIRECTORY}/ aside, then: praxion-project apply --restore-record",
        )
    if named:
        return named
    if record.restore_from is None:
        raise PlanRefused(
            "record-not-in-history",
            f"git history holds no {STATE_DIRECTORY}/ to bring back.",
            "No commit on this branch ever held one.",
            "praxion-project apply   (sets up a new one)",
        )
    return record.restore_from


def restore_record(root: Path, commit: str) -> None:
    """Write the record as `commit` held it into the tree under `root`. The index is left alone:
    the person reviews and commits what came back."""
    try:
        done = run_git(root, "restore", f"--source={commit}", "--worktree", "--", STATE_DIRECTORY)
    except GitUnavailableError as error:
        raise WriteFailed(STATE_DIRECTORY, str(error), 0) from error
    if done.returncode != 0:
        raise PlanRefused(
            "record-not-in-history",
            f"{commit} holds no {STATE_DIRECTORY}/ to bring back.",
            done.stderr.strip() or "git could not read it.",
            "git log --oneline -- .ai-state   (find a commit that held it)",
        )


# --- Edits: each a pure function of the file's current text ----------------------------------


def _managed_key_block(current: str | None, template: str, key: str) -> str:
    return template if current is None else replace_key_block(current, key, template)


def _repinned(current: str, pin: HubPin) -> str:
    """`current` with the commit of its one pinned `uses:` line moved to the pin's; every other
    byte of the file stays."""
    pattern = hub_pin_pattern(pin.workflow)
    if len(pattern.findall(current)) != 1:
        raise ValueError(f"the file does not pin {pin.workflow} at one commit")
    return pattern.sub(lambda found: found.group(0).replace(found.group(1), pin.commit), current)


def _managed_block(current: str | None, template: str, heading: str) -> str:
    block = template.rstrip("\n") + "\n"
    if current is None:
        return block
    lines = current.splitlines(keepends=True)
    block = block.replace("\n", _line_ending(lines))
    span = find_heading_span(lines, heading)
    if span is None:
        return _appended(current, block)
    start, end = span
    return "".join([*lines[:start], block, *_trailing_blank_lines(lines, start, end), *lines[end:]])


def _managed_header(current: str | None, template: str, region: str) -> str:
    if current is None:
        return template
    lines = current.splitlines(keepends=True)
    ending = _line_ending(lines)
    if region.startswith("|"):
        return _repaired_table_header(lines, template, region, ending)
    if any(line.startswith(region) for line in lines):
        return current
    label = next(line for line in template.splitlines() if line.startswith(region))
    return _with_inserted(lines, [label + ending, ending], ending)


def _repaired_table_header(lines: list[str], template: str, region: str, ending: str) -> str:
    wanted = declared_region(template, region)
    template_lines = template.splitlines()
    if wanted is None:
        raise ValueError(f"the template lacks its region {region!r}")
    separator = template_lines[template_lines.index(wanted) + 1]
    at = next((index for index, line in enumerate(lines) if line.startswith("|")), None)
    if at is None:
        return _appended("".join(lines), f"{wanted}{ending}{separator}{ending}")
    own_ending = lines[at][len(lines[at].rstrip("\r\n")) :]
    return "".join([*lines[:at], wanted + own_ending, *lines[at + 1 :]])


def _ensure_lines(current: str | None, policy: EnsureLines) -> str:
    lines = (current or "").splitlines(keepends=True)
    retired = {line.strip() for line in policy.retired}
    kept = [line for line in lines if line.strip() not in retired]
    present = {line.strip() for line in kept}
    missing = [line for line in policy.lines if line.strip() not in present]
    if not missing:
        return "".join(kept)
    ending = _line_ending(kept)
    heading = f"# {policy.block_id}"
    end = _comment_block_end(kept, heading)
    if end is None:
        return _appended("".join(kept), ending.join([heading, *missing]) + ending)
    return _with_inserted(kept, [line + ending for line in missing], ending, at=end)


def _json_entries(current: str | None, policy: JsonEntries, raw: bytes | None) -> bytes:
    document = json.loads(current) if current is not None and current.strip() else {}
    removed = [
        _removed(document, setting.pointer, setting.value) for setting in policy.retired_settings
    ]
    array = _array_at(document, policy.pointer)
    retired = set(policy.retired)
    kept = [entry for entry in array if not (isinstance(entry, str) and entry in retired)]
    kept.extend(entry for entry in policy.entries if entry not in kept)
    if kept == array and not any(removed) and raw is not None:
        return raw
    array[:] = kept
    return _json_text(document, current)


def _json_setting(current: str | None, policy: JsonSetting, raw: bytes | None) -> bytes:
    document = json.loads(current) if current is not None and current.strip() else {}
    tokens = _pointer_tokens(policy.pointer)
    holder = _object_at(document, tokens[:-1], policy.pointer)
    # `True == 1` in Python, yet JSON tells them apart: compare the types too.
    held = holder.get(tokens[-1], _ABSENT)
    if raw is not None and type(held) is type(policy.value) and held == policy.value:
        return raw
    holder[tokens[-1]] = policy.value
    return _json_text(document, current)


def _json_text(document: object, current: str | None) -> bytes:
    """`document` in the indentation and line endings of the text it was read from."""
    indent = _json_indent(current)
    ending = _line_ending((current or "").splitlines(keepends=True))
    text = json.dumps(document, indent=indent, ensure_ascii=False).replace("\n", ending)
    return (text + (ending if current is None or current.endswith("\n") else "")).encode("utf-8")


# --- Removals: each a pure function of the file's current text -------------------------------


def _without_block(current: str, heading: str) -> str:
    lines = current.splitlines(keepends=True)
    span = find_heading_span(lines, heading)
    if span is None:
        return current
    start, end = span
    if end == len(lines):
        # The last block was appended after a blank line; that line goes with it.
        while start > 0 and not lines[start - 1].strip():
            start -= 1
    return "".join([*lines[:start], *lines[end:]])


def _without_lines(current: str, policy: EnsureLines) -> str:
    # Only the `# block_id` block is Praxion's: `_ensure_lines` counts a line the user already had
    # elsewhere as present and never writes it, so that copy stays.
    lines = current.splitlines(keepends=True)
    heading = f"# {policy.block_id}"
    end = _comment_block_end(lines, heading)
    if end is None:
        return current
    at = next(index for index, line in enumerate(lines) if line.strip() == heading)
    owned = {line.strip() for line in policy.lines}
    block = [line for line in lines[at + 1 : end] if line.strip() not in owned]
    if block:
        return "".join([*lines[: at + 1], *block, *lines[end:]])
    # The heading heads nothing now: it goes, with the blank line that set its block off.
    start = at - 1 if at > 0 and not lines[at - 1].strip() else at
    return "".join([*lines[:start], *lines[end:]])


def _without_entries(current: str, policy: JsonEntries, raw: bytes) -> bytes:
    document = json.loads(current) if current.strip() else {}
    array = _array_at(document, policy.pointer)
    owned = set(policy.entries)
    kept = [entry for entry in array if not (isinstance(entry, str) and entry in owned)]
    if kept == array:
        return raw
    array[:] = kept
    if not kept:
        _removed(document, policy.pointer, [])
    return _json_text(document, current)


def _without_setting(current: str, policy: JsonSetting, raw: bytes) -> bytes:
    document = json.loads(current) if current.strip() else {}
    if not _removed(document, policy.pointer, policy.value):
        return raw
    return _json_text(document, current)


# --- Text helpers ----------------------------------------------------------------------------


def _removed(document: object, pointer: str, value: object) -> bool:
    """Remove the key at `pointer` from `document` while it holds `value`, the one Praxion
    wrote, and each object the removal leaves empty (the document itself aside); whether it
    removed anything."""
    keys = _pointer_tokens(pointer)
    if not isinstance(document, dict):
        return False
    trail: list[dict[str, object]] = [document]
    for key in keys[:-1]:
        child = trail[-1].get(key)
        if not isinstance(child, dict):
            return False
        trail.append(child)
    held = trail[-1].get(keys[-1], _ABSENT)
    # `True == 1` in Python, yet JSON tells them apart: compare the types too.
    if type(held) is not type(value) or held != value:
        return False
    del trail[-1][keys[-1]]
    # `trail[depth + 1]` is `trail[depth][keys[depth]]`: prune upward while the child is empty.
    for depth in reversed(range(len(keys) - 1)):
        if trail[depth + 1]:
            break
        del trail[depth][keys[depth]]
    return True


def _array_at(document: object, pointer: str) -> list[object]:
    """The array at the RFC 6901 `pointer`, created (with the objects leading to it) when absent."""
    tokens = _pointer_tokens(pointer)
    array = _object_at(document, tokens[:-1], pointer).setdefault(tokens[-1], [])
    if not isinstance(array, list):
        raise ValueError(f"{pointer} is not an array")
    return array


def _object_at(document: object, tokens: list[str], pointer: str) -> dict[str, object]:
    """The object `tokens` lead to, created (with the objects before it) when absent."""
    node = document
    for token in tokens:
        if not isinstance(node, dict):
            raise ValueError(f"{pointer} passes through a value that is not an object")
        node = node.setdefault(token, {})
    if not isinstance(node, dict):
        raise ValueError(f"{pointer} passes through a value that is not an object")
    return node


def _pointer_tokens(pointer: str) -> list[str]:
    return [token.replace("~1", "/").replace("~0", "~") for token in pointer.split("/")[1:]]


def _json_indent(current: str | None) -> str | None:
    """The indentation of `current`; `None` for a document written on one line, which comes back
    on one line (an empty `{}` placeholder is not a layout, so it takes the default)."""
    if not current:
        return DEFAULT_JSON_INDENT
    body = current.strip()
    if "\n" not in body and body not in _BLANK_TEXTS:
        return None
    return _indent_of(current)


def _indent_of(text: str) -> str:
    found = _LEADING_WHITESPACE.search(text)
    return found.group(1) if found else DEFAULT_JSON_INDENT


def _line_ending(lines: list[str]) -> str:
    return "\r\n" if lines and lines[0].endswith("\r\n") else "\n"


def _appended(current: str, addition: str) -> str:
    """`addition` after `current`, one blank line between them, `current` otherwise untouched."""
    if not current:
        return addition
    ending = _line_ending(current.splitlines(keepends=True))
    separator = "" if current.endswith(("\n\n", "\r\n\r\n")) else ending
    unterminated = "" if current.endswith("\n") else ending
    return current + unterminated + separator + addition


def _trailing_blank_lines(lines: list[str], start: int, end: int) -> list[str]:
    cut = end
    while cut - 1 > start and not lines[cut - 1].strip():
        cut -= 1
    return lines[cut:end]


def _comment_block_end(lines: list[str], heading: str) -> int | None:
    """Where the contiguous run of lines under the `# heading` line ends, `None` without one."""
    start = next((index for index, line in enumerate(lines) if line.strip() == heading), None)
    if start is None:
        return None
    end = start + 1
    while end < len(lines) and lines[end].strip():
        end += 1
    return end


def _with_inserted(
    lines: list[str], addition: list[str], ending: str, at: int | None = None
) -> str:
    """`addition` inserted before line `at` (default: before the first `## ` heading, else the
    end); the line before it gets a terminator if it lacked one."""
    if at is None:
        at = next(
            (index for index, line in enumerate(lines) if line.startswith(_SECTION_HEADING)),
            len(lines),
        )
    head = list(lines[:at])
    if head and not head[-1].endswith("\n"):
        head[-1] += ending
    return "".join([*head, *addition, *lines[at:]])


# --- The one write ---------------------------------------------------------------------------


def _write_atomically(path: Path, data: bytes) -> None:
    """Write `data` to a file beside `path`, then rename it over `path`: a reader sees the old
    file or the new one. A link is followed, so a file reached through a shadow link is written
    where it lives; an existing file keeps its permissions."""
    target = path.resolve() if path.is_symlink() else path
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.praxion-tmp")
    try:
        with open(temporary, "xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if target.exists():
            os.chmod(temporary, target.stat().st_mode & 0o7777)
        elif data.startswith(_SHEBANG):
            os.chmod(temporary, _executable(temporary.stat().st_mode))
        os.replace(temporary, target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _executable(mode: int) -> int:
    """`mode` with execute permission for each class that may read, as `chmod +x` gives it."""
    return (mode | (mode & 0o444) >> 2) & 0o7777

"""The pure readings of text the snapshot takes: digests of bytes, blocks, fenced regions and JSON
values, the lines a file holds, the paths a porcelain listing names and the chain a hook wrapper
keeps. Each is a function of its arguments alone; `_project_snapshot` reads the files and hands
the text here, and re-exports every public name, so importers keep reading them there. The
classifier hashes a template through the same functions the live file was hashed with.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable

from _hook_composition import COMPOSED_SLOT, chain_call_marker, is_chaining_wrapper
from _hook_files import GATE_FILENAME
from _project_snapshot_readings import WrapperChain
from _project_surface import Fence
from _yaml_key_block import key_block
from canonical_block_identity import extract_live_body, hash_block_body

_RENAME_OR_COPY = ("R", "C")


def bytes_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def text_digest(text: str) -> str:
    return bytes_digest(text.encode("utf-8"))


def block_digest(text: str, heading: str) -> str | None:
    """The identity hash of the block under `heading` (its body up to the next `## `
    heading, whitespace-normalized), `None` when the heading is not in `text`."""
    body = extract_live_body(text, heading)
    return None if body is None else hash_block_body(body)


def fenced_digest(text: str, fence_id: str, fence: Fence) -> str | None:
    """The identity hash of the block `fence_id` names in `text`, by the way `fence` bounds it;
    `None` when the block is not there."""
    if fence is Fence.HEADING:
        return block_digest(text, fence_id)
    region = key_block(text, fence_id)
    return None if region is None else text_digest(region)


def pinned_commits(text: str, workflow: str) -> list[str]:
    """The 40-hex commits `uses:` lines of `text` run the hub's `workflow` at, in order."""
    return [match.group(1) for match in hub_pin_pattern(workflow).finditer(text)]


def hub_pin_pattern(workflow: str) -> re.Pattern[str]:
    """A `uses:` line running `workflow` at a 40-hex commit: group 1 is the commit."""
    return re.compile(rf"uses:[ \t]*{re.escape(workflow)}@([0-9a-f]{{40}})(?![0-9A-Za-z])")


def declared_value(text: str, key: str) -> str | None:
    """The first value `key` is given in a YAML `text`, its trailing comment dropped; `None`
    when no line gives one. Read by line, since a policy file is the project's to lay out."""
    found = re.search(rf"^[ \t]*{re.escape(key)}:[ \t]*([^\s#]*)", text, re.MULTILINE)
    return found.group(1) if found else None


def declared_region(text: str, region: str) -> str | None:
    """The part of `text` a `ManagedHeader` row watches. A region that opens with `|` is a
    table header: the file's first table line. Any other region is a label, which is its own
    live text, present when a line begins with it. `None` when the file lacks it."""
    lines = text.splitlines()
    if region.startswith("|"):
        return next((line.rstrip() for line in lines if line.startswith("|")), None)
    return region if any(line.startswith(region) for line in lines) else None


def present_lines(text: str, wanted: Iterable[str]) -> frozenset[str]:
    """The `wanted` lines found in `text`, compared without surrounding whitespace. A line
    counts anywhere in the file: git reads an ignore or attributes file as one list."""
    found = {line.strip() for line in text.splitlines()}
    return frozenset(line for line in wanted if line.strip() in found)


def setting_digest(value: object) -> str:
    """The hash of a JSON value, the same for every layout of the document that holds it."""
    return text_digest(json.dumps(value, sort_keys=True, separators=(",", ":")))


def json_value_at(text: str, pointer: str) -> object:
    """The value at the RFC 6901 `pointer`, `None` when the document has no such key. A
    document that is not JSON raises `ValueError`."""
    return json_lookup(text, pointer)[1]


def json_lookup(text: str, pointer: str) -> tuple[bool, object]:
    """Whether the document has the RFC 6901 `pointer`, and the value there (`None` when it has
    not), so a key holding `null` is told from a missing one. A document that is not JSON
    raises `ValueError`."""
    node: object = json.loads(text)
    for token in pointer.split("/")[1:]:
        key = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or key not in node:
            return False, None
        node = node[key]
    return True, node


def json_array_at(text: str, pointer: str) -> list[str]:
    """The string elements of the array at the RFC 6901 `pointer`; empty when the document has
    no such key. A document that is not JSON, or a pointer that leads to a non-array, raises
    `ValueError`."""
    node = json.loads(text)
    for token in pointer.split("/")[1:]:
        key = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict):
            raise ValueError(f"{pointer} passes through a value that is not an object")
        if key not in node:
            return []
        node = node[key]
    if not isinstance(node, list):
        raise ValueError(f"{pointer} is not an array")
    return [element for element in node if isinstance(element, str)]


def read_wrapper(text: str, hook_name: str, *, gate_file_present: bool) -> WrapperChain | None:
    """`None` for a hook that is not Praxion's chaining wrapper. For one that is, whether its
    chain call still runs Praxion's step: the commit gate runs the gate file written beside the
    wrapper, so that file must be there; a finalize hook sources the plugin's dispatcher."""
    if not is_chaining_wrapper(text):
        return None
    if hook_name == COMPOSED_SLOT:
        intact = GATE_FILENAME in text and gate_file_present
    else:
        intact = chain_call_marker(hook_name) in text
    return WrapperChain.INTACT if intact else WrapperChain.BEHIND


def parse_porcelain_z(output: str) -> frozenset[str]:
    """The paths in `git status --porcelain=v1 -z` output: for a rename or a copy both the new
    path and the one it came from, which follows as its own record."""
    paths: set[str] = set()
    records = iter(record for record in output.split("\0") if record)
    for record in records:
        paths.add(record[3:])
        if record[0] in _RENAME_OR_COPY or record[1] in _RENAME_OR_COPY:
            paths.add(next(records, ""))
    paths.discard("")
    return frozenset(paths)

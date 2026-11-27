"""The consumer layout: what a project looks like after Praxion onboards it.

Seven recent defects shared one root cause -- **self-hosting masks them**.
Praxion works because it *is* Praxion: its `permissions.allow` already exists,
its ledgers are already on disk, its templates are the files it ships. Each
defect was invisible from inside this repo and unavoidable from outside it. The
only durable answer is a harness that reasons about a tree that is *not* this
one.

## What this adds over the contract module's own unit tests

The rows of `scripts/_project_contract.py` are selected, never transcribed, and
applied with the production writer to scratch trees built in `tmp_path`. The unit
tests prove each writer on hand-built rows; these prove the *shipped* rows,
together, in a tree that holds none of Praxion:

1. **Every shipped row lands.** Each committed row, applied to a bare `git init`
   tree, writes its file; a second run changes nothing.
2. **The written tree means what the contract says.** Ignore lines are asked of
   `git check-ignore`, the merge driver of `git check-attr`, the skeleton of the
   file system, and the settings arrays are read back as JSON -- the tool that
   acts on each file is the judge, not a second copy of the writer's logic.
3. **Merge algebra.** The `permissions.allow` and `permissions.deny` baselines
   re-run clean, compose in either order, and leave the user's own entries and
   unrelated keys alone.
4. **Plugin-side asset closure.** Every template a row installs from must exist in
   the plugin tree, the same closure property `scripts/test_finalize_adrs.py`
   proves for the hook chain's dependency set.

## What this harness does NOT cover

* **It does not run `praxion-project`.** It drives the writer, not the command
  line, the planner or the classifier; those have their own tests.
* **Payload *semantics* are not judged** -- that the ignore entries are the
  *right* entries, or the grants the *right* grants, is the contract's job.
* **Rows scoped to a stack, a mode or a sidecar placement** are outside the
  two answer sets used here.
* **Adjacent gates are not duplicated**: template-versus-live drift belongs to
  `scripts/check_template_mirrors.py`, canonical-block sync to
  `scripts/sync_canonical_blocks.py`.

Everything runs in `tmp_path`; nothing here reads or writes this repository's own
`.ai-state/`, `.claude/`, or `HOME`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from . import contract as c

COMMITTED_ROWS = c.committed_rows(c.EVERY_CAPABILITY_ANSWERS)
IGNORE_LINES = c.row("gitignore").policy.lines
ATTRIBUTE_LINES = c.row("gitattributes").policy.lines
BASELINES = [c.allow_baseline(), c.deny_baseline()]

USER_CLAUDE_MD = "# My project\n\nNotes the team wrote by hand.\n"
USER_LABELS_YML = 'additional:\n  - { name: team-label, color: "ededed" }\n'
# What a project already holds in the file a block row shares with it, by that file.
USER_TEXT_BY_FILE = {".github/labels.yml": USER_LABELS_YML}


# -- Contract completeness ---------------------------------------------------


@pytest.mark.parametrize("asset", c.template_paths())
def test_every_plugin_side_template_a_row_installs_from_exists(asset: str) -> None:
    missing = c.missing_assets((asset,), c.REPO_ROOT)
    assert not missing, (
        f"the contract installs from {asset} in the plugin tree, but no such file ships. The read "
        "fails only in a consumer -- a session running inside this repo resolves it either way."
    )


def test_skeleton_omits_the_file_the_contract_forbids_creating() -> None:
    """The observability log must be absent until first use; pre-creating it confuses the merge driver."""
    skeleton = c.ai_state_skeleton()
    assert skeleton, "no skeleton files derived -- the row selection has lost its grip"
    assert ".ai-state/observations.jsonl" not in skeleton


# -- Every shipped row lands -------------------------------------------------


@pytest.mark.parametrize("spec", COMMITTED_ROWS, ids=lambda spec: spec.id)
def test_each_committed_row_writes_its_file_and_a_re_run_changes_nothing(
    spec, tmp_path: Path
) -> None:
    tree = c.bare_repo(tmp_path / "consumer")

    assert c.apply_rows((spec,), tree) == (c.path_of(spec),)
    assert c.apply_rows((spec,), tree) == (), (
        f"{spec.id}: a second run rewrote {c.path_of(spec)} -- the writer would churn the project "
        "on every re-run."
    )


# -- The written tree means what the contract says ---------------------------


def test_the_declared_skeleton_is_what_a_core_project_is_given(tmp_path: Path) -> None:
    tree = c.bare_repo(tmp_path / "consumer")
    skeleton_rows = tuple(
        spec
        for spec in c.committed_rows(c.CORE_ANSWERS)
        if c.path_of(spec) in c.ai_state_skeleton()
    )

    c.apply_rows(skeleton_rows, tree)

    assert not c.missing_skeleton_files(c.ai_state_skeleton(), tree)


@pytest.mark.parametrize("line", IGNORE_LINES)
def test_each_ignore_line_is_honored_by_git(line: str, tmp_path: Path) -> None:
    tree = c.bare_repo(tmp_path / "consumer")
    probe = c.probe_path(line)
    assert not c.is_ignored(tree, probe), f"{probe} is ignored before the block is written"

    c.apply_rows((c.row("gitignore"),), tree)

    assert c.is_ignored(tree, probe), (
        f"the ignore block is written, yet git still tracks {probe} -- the line {line!r} "
        "does nothing in a consumer."
    )


@pytest.mark.parametrize("line", ATTRIBUTE_LINES)
def test_each_attribute_line_names_the_merge_driver_git_resolves(line: str, tmp_path: Path) -> None:
    path, attribute = line.split()
    tree = c.bare_repo(tmp_path / "consumer")

    c.apply_rows((c.row("gitattributes"),), tree)

    assert c.merge_driver_of(tree, path) == attribute.removeprefix("merge=")


@pytest.mark.parametrize("spec", c.block_rows(), ids=lambda spec: spec.id)
def test_each_block_installs_under_its_heading_and_leaves_the_users_text(
    spec, tmp_path: Path
) -> None:
    tree = c.bare_repo(tmp_path / "consumer")
    shared = tree / c.path_of(spec)
    users = USER_TEXT_BY_FILE.get(c.path_of(spec), USER_CLAUDE_MD)
    shared.parent.mkdir(parents=True, exist_ok=True)
    shared.write_text(users, encoding="utf-8")

    c.apply_rows((spec,), tree)
    written = shared.read_text(encoding="utf-8")

    assert c.carries_heading(spec, tree), f"{spec.id}: the block is missing its own heading"
    assert written.startswith(users.rstrip("\n")), f"{spec.id}: the user's text moved"
    assert c.apply_rows((spec,), tree) == (), f"{spec.id}: a re-run rewrote the block"


# -- Merge algebra -----------------------------------------------------------


@pytest.mark.parametrize("baseline", BASELINES, ids=lambda spec: spec.id)
def test_each_settings_merge_satisfies_its_own_check_and_re_runs_clean(
    baseline, tmp_path: Path
) -> None:
    tree = c.bare_repo(tmp_path / "consumer")
    c.seed_settings(tree, {})
    assert c.missing_entries(baseline, tree), f"{baseline.id}: reports done on empty settings"

    assert c.apply_rows((baseline,), tree) == (c.SETTINGS_PATH,)
    assert not c.missing_entries(baseline, tree), (
        f"{baseline.id}: the merge ran, but the baseline entries are still missing from settings"
    )

    once = c.settings_of(tree)
    assert c.apply_rows((baseline,), tree) == ()
    assert c.settings_of(tree) == once, f"{baseline.id}: the merge is not idempotent"


def test_the_allow_and_deny_baselines_compose_in_either_order(tmp_path: Path) -> None:
    """Two rows write sibling arrays in one file; neither may clobber the other."""
    allow, deny = BASELINES

    results = []
    for order in ((allow, deny), (deny, allow)):
        tree = c.bare_repo(tmp_path / f"consumer-{len(results)}")
        c.seed_settings(tree, {"model": "opus"})
        c.apply_rows(order, tree)
        assert not c.missing_entries(allow, tree), (
            "the allow baseline is incomplete after both merges"
        )
        assert not c.missing_entries(deny, tree), (
            "the deny baseline is incomplete after both merges"
        )
        results.append(c.settings_of(tree))

    assert results[0] == results[1], (
        "the allow and deny merges do not commute; a project's final settings would depend on "
        "which optional capability the user happened to accept first."
    )
    assert results[0]["model"] == "opus", "an unrelated top-level key was not preserved"


@pytest.mark.parametrize("baseline", BASELINES, ids=lambda spec: spec.id)
def test_a_merge_preserves_an_entry_the_user_added(baseline, tmp_path: Path) -> None:
    custom = "Read(//custom/**)"
    array_name = baseline.policy.pointer.rsplit("/", 1)[1]
    tree = c.bare_repo(tmp_path / "consumer")
    c.seed_settings(tree, {"permissions": {array_name: [custom]}})

    c.apply_rows((baseline,), tree)

    assert custom in c.settings_of(tree)["permissions"][array_name]


# -- Canaries: the harness must flag a known-bad consumer tree ---------------


def test_flags_a_skeleton_missing_one_of_its_ledgers(tmp_path: Path) -> None:
    """The exact shape of a project whose consult convener appends to a file that never existed."""
    skeleton = c.ai_state_skeleton()
    dropped = next(p for p in skeleton if p.endswith("CONSULT_LEDGER.md"))
    tree = c.bare_repo(tmp_path / "consumer")
    c.apply_rows(
        tuple(spec for spec in c.committed_rows(c.CORE_ANSWERS) if c.path_of(spec) in skeleton),
        tree,
    )
    (tree / dropped).unlink()

    assert c.missing_skeleton_files(skeleton, tree) == (dropped,)


def test_flags_settings_that_carry_deny_but_no_allow_baseline(tmp_path: Path) -> None:
    """A file with a populated sibling array reads as configured; the check must not agree."""
    allow, deny = BASELINES
    tree = c.bare_repo(tmp_path / "consumer")
    c.seed_settings(tree, {})
    c.apply_rows((deny,), tree)

    assert c.missing_entries(allow, tree) == allow.policy.entries


def test_flags_a_permissions_allow_array_missing_a_required_entry(tmp_path: Path) -> None:
    """A non-empty allow list must not pass -- the check is a subset test, not existence."""
    allow = c.allow_baseline()
    tree = c.bare_repo(tmp_path / "consumer")
    c.seed_settings(tree, {"permissions": {"allow": ["Read(//somewhere/**)"]}})

    assert c.missing_entries(allow, tree) == allow.policy.entries


def test_flags_an_ignore_file_missing_one_of_its_lines(tmp_path: Path) -> None:
    tree = c.bare_repo(tmp_path / "consumer")
    kept, dropped = IGNORE_LINES[:-1], IGNORE_LINES[-1]
    (tree / ".gitignore").write_text("\n".join(kept) + "\n", encoding="utf-8")

    assert c.missing_lines(c.row("gitignore"), tree) == (dropped,)


def test_flags_a_block_installed_below_its_own_heading_level(tmp_path: Path) -> None:
    """A demoted heading leaves the payload present and the heading check blind to it."""
    spec = c.block_rows()[0]
    tree = c.bare_repo(tmp_path / "consumer")
    c.apply_rows((spec,), tree)
    written = (tree / "CLAUDE.md").read_text(encoding="utf-8")
    (tree / "CLAUDE.md").write_text(
        written.replace(spec.policy.fence_id, "#" + spec.policy.fence_id, 1), encoding="utf-8"
    )

    assert not c.carries_heading(spec, tree)


def test_flags_a_key_block_whose_key_is_no_longer_top_level(tmp_path: Path) -> None:
    """An indented key line is a child of another key: the block is not there for the reader."""
    spec = c.row("ci-labels-manifest")
    tree = c.bare_repo(tmp_path / "consumer")
    c.apply_rows((spec,), tree)
    assert c.carries_heading(spec, tree)
    path = tree / c.path_of(spec)
    path.write_text(
        path.read_text(encoding="utf-8").replace("baseline:", "  baseline:", 1), encoding="utf-8"
    )

    assert not c.carries_heading(spec, tree)


def test_flags_a_plugin_side_source_that_does_not_ship() -> None:
    real = c.template_paths()
    assert real, "no plugin-side templates derived -- the row selection has lost its grip"

    findings = c.missing_assets((*real, "claude/project-baseline/never-shipped.tmpl"), c.REPO_ROOT)

    assert findings == ("claude/project-baseline/never-shipped.tmpl",)


def test_flags_a_settings_file_that_is_not_valid_json(tmp_path: Path) -> None:
    """The parser used by the merge tests must not silently accept a corrupt file."""
    tree = c.bare_repo(tmp_path / "consumer")
    path = tree / ".claude" / "settings.json"
    path.parent.mkdir(parents=True)
    path.write_text("{ not json", encoding="utf-8")

    with pytest.raises(json.JSONDecodeError):
        c.settings_of(tree)

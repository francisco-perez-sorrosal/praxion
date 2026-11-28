"""The `permissions.allow` baseline a project is given, and what a re-run does to what is there.

The gap these guard against is invisible from inside Praxion: this repo's own `.claude/settings.json`
already pre-allows subagent writes to the ephemeral pipeline tree, so its pipelines never hit the
denial a freshly set-up project would hit on its very first run. The baseline is the settings row
of the project contract, applied by the production writer to a scratch repository under `tmp_path`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.consumer_layout import contract as c

# An `Edit(path)` rule covers every built-in file-editing tool, `Write` included; the harness
# ignores a `Write(path)` allow rule, so the entry earlier versions installed never matched and a
# re-run must retire it.
AI_WORK_EDIT_ENTRY = "Edit(.ai-work/**)"
RETIRED_AI_WORK_ENTRY = "Write(.ai-work/**)"
USERS_ENTRY = "Bash(just test)"
USERS_DENY = ["Read(./secrets/**)"]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    return c.bare_repo(tmp_path / "project")


def applied_allow(tree: Path) -> list[str]:
    return c.settings_of(tree)["permissions"]["allow"]


def test_every_project_is_selected_the_allow_baseline():
    selected = {spec.id for spec in c.committed_rows(c.CORE_ANSWERS)}

    assert c.allow_baseline().id in selected


def test_the_baseline_grants_subagent_writes_to_the_ephemeral_pipeline_tree():
    """A spawned subagent cannot answer a permission prompt, so without the entry the pipeline
    stalls mid-run on a denial the orchestrator never sees."""
    assert AI_WORK_EDIT_ENTRY in c.allow_baseline().policy.entries


def test_the_baseline_never_grants_the_inert_write_rule():
    assert RETIRED_AI_WORK_ENTRY not in c.allow_baseline().policy.entries


def test_the_baseline_retires_the_inert_write_rule():
    assert RETIRED_AI_WORK_ENTRY in c.allow_baseline().policy.retired


def test_the_baseline_grants_no_bash_permission():
    """A standing `Bash(...)` grant is never installed on a user's behalf."""
    granted = [entry for entry in c.allow_baseline().policy.entries if entry.startswith("Bash(")]

    assert granted == []


def test_the_baseline_grants_no_write_to_committed_project_intelligence():
    """`.ai-state/` holds committed decisions and ledgers, so writes there stay promptable; only
    the gitignored, cleanup-deleted `.ai-work/` tree qualifies."""
    granted = [entry for entry in c.allow_baseline().policy.entries if ".ai-state" in entry]

    assert granted == []


def test_a_project_with_no_settings_file_is_given_the_baseline(project):
    c.apply_rows((c.allow_baseline(),), project)

    assert c.missing_entries(c.allow_baseline(), project) == ()


def test_a_project_whose_allow_list_lacks_the_baseline_gains_it_beside_its_own_entries(project):
    """A project set up under a smaller entry set must gain the missing entries on a re-run."""
    c.seed_settings(project, {"permissions": {"allow": [USERS_ENTRY]}})

    c.apply_rows((c.allow_baseline(),), project)

    assert applied_allow(project) == [USERS_ENTRY, AI_WORK_EDIT_ENTRY]


def test_a_rerun_retires_the_inert_write_rule_and_keeps_the_users_entries(project):
    c.seed_settings(project, {"permissions": {"allow": [USERS_ENTRY, RETIRED_AI_WORK_ENTRY]}})

    c.apply_rows((c.allow_baseline(),), project)

    assert applied_allow(project) == [USERS_ENTRY, AI_WORK_EDIT_ENTRY]


def test_the_sibling_deny_array_is_left_as_the_project_wrote_it(project):
    """The Obsidian capability writes `permissions.deny`; the two arrays compose in either order."""
    c.seed_settings(project, {"permissions": {"deny": USERS_DENY}})

    c.apply_rows((c.allow_baseline(),), project)

    assert c.settings_of(project)["permissions"]["deny"] == USERS_DENY


def test_the_baseline_applied_again_changes_nothing_and_leaves_one_copy_of_each_entry(project):
    c.apply_rows((c.allow_baseline(),), project)

    changed = c.apply_rows((c.allow_baseline(),), project)

    assert (changed, applied_allow(project)) == ((), [AI_WORK_EDIT_ENTRY])

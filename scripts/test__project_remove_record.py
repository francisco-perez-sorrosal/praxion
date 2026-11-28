"""What `praxion-project remove` does with the two directories it deletes: `.ai-state/` is
archived to git history (its restore command is printed) or, with an uncommitted file in it that
is not as Praxion wrote it, refused; `.ai-work/` goes unless a pipeline in it is unfinished; the project leaves the machine's
registry. Each run is driven in-process over a throwaway repository with a home of its own under
`tmp_path`: nothing here touches a real checkout, a real record or the real home.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from _exit_contract import EXIT_ACTIONABLE, EXIT_OK, EXIT_REFUSED
from _project_plan import PlanRefused
from _project_remove_record import (
    CommittedRecord,
    NoRecord,
    NoWorkingDirectory,
    UncommittedRecord,
    WorkingDirectory,
    gather_record,
    gather_working_directory,
    has_unchecked_progress_step,
    is_unfinished,
    refuse_uncommitted_record,
    refuse_unfinished_pipelines,
    restore_command,
)

# The helpers of the committed-surfaces tests, which build the same repositories.
from test__project_remove import STATE, commit_everything, git, run, set_up, tree_of

REGISTRY = Path(".praxion") / "projects.json"
UNFINISHED = "# WIP\n\n## Progress\n\n- [x] Task one\n- [ ] Task two\n"
FINISHED = "# WIP\n\n## Progress\n\n- [x] Task one\n- [x] Task two\n"
COMMAND = "praxion-project"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def registered(home: Path) -> list[str]:
    document = json.loads((home / REGISTRY).read_text())
    return [entry["root"] for entry in document["projects"]]


def a_repository_with_a_record(tmp_path: Path) -> Path:
    """A repository whose `.ai-state/` is committed, with no Praxion in it."""
    repo = tmp_path / "plain"
    (repo / STATE).mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / STATE / "ledger.md").write_text("| a |\n")
    commit_everything(repo)
    return repo


def a_set_up_project_not_committed(home: Path) -> Path:
    """`set_up` less its last commit: the record is on disk, as the tools leave it, and in no commit."""
    repo = home / "dev" / "app"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("# Billing service\n")
    commit_everything(repo)
    status, _, err = run(home, repo, "apply", "--profile", "minimal")
    assert status == EXIT_OK, err
    return repo


def a_pipeline(repo: Path, slug: str, wip: str) -> None:
    (repo / ".ai-work" / slug).mkdir(parents=True)
    (repo / ".ai-work" / slug / "WIP.md").write_text(wip)


# --- The progress list: when a pipeline directory is unfinished ----------------------------------


@pytest.mark.parametrize(
    ("wip", "unfinished"),
    [
        (UNFINISHED, True),
        (FINISHED, False),
        ("# WIP\n\n## Progress\n\n- [x] Task one\n\n## Next\n\n- [ ] ring someone\n", False),
        ("# WIP\n\n## Progress\n\n### Phase one\n\n- [ ] Task one\n", True),
        ("# WIP\n\nno progress list at all\n", False),
        ("# WIP\n\n## Progress\n\n* [ ] Task one\n", True),
        ("# WIP\n\n## Progress\n\n- [x] Task one\n- [~] Task two\n", True),
        ("# WIP\n\n## Progress\n\n- [x] Task one\n- [!] Task two\n", True),
    ],
    ids=[
        "unchecked",
        "all-checked",
        "unchecked-elsewhere",
        "nested",
        "no-list",
        "star-bullet",
        "in-progress",
        "blocked",
    ],
)
def test_a_progress_list_is_unfinished_only_while_a_step_under_it_is_unchecked(wip, unfinished):
    assert has_unchecked_progress_step(wip) is unfinished


@pytest.mark.parametrize(
    ("wip", "open_rework", "unfinished"),
    [(None, True, True), (FINISHED, True, True), (FINISHED, False, False), (None, False, False)],
    ids=["rework-only", "rework-and-finished-list", "finished", "nothing-to-read"],
)
def test_a_pipeline_with_an_open_rework_list_is_unfinished_whatever_its_progress(
    wip, open_rework, unfinished
):
    assert is_unfinished(wip, open_rework) is unfinished


# --- Gathering: what the two directories hold ----------------------------------------------------


def test_a_record_git_holds_whole_is_committed_and_names_where_to_restore_it_from(tmp_path):
    repo = a_repository_with_a_record(tmp_path)

    assert gather_record(repo, {}) == CommittedRecord(git(repo, "rev-parse", "HEAD").strip())


@pytest.mark.parametrize(
    ("relative", "text"),
    [("notes.md", "new\n"), ("ledger.md", "| changed |\n")],
    ids=["untracked", "modified"],
)
def test_a_file_git_does_not_hold_makes_the_record_uncommitted_and_is_named(
    tmp_path, relative, text
):
    repo = a_repository_with_a_record(tmp_path)
    (repo / STATE / relative).write_text(text)

    assert gather_record(repo, {}) == UncommittedRecord((f"{STATE}/{relative}",))


def test_an_ignored_file_in_the_record_is_a_local_log_no_commit_can_hold(tmp_path):
    repo = a_repository_with_a_record(tmp_path)
    (repo / ".gitignore").write_text("*.jsonl\n")
    commit_everything(repo)
    (repo / STATE / "observations.jsonl").write_text("{}\n")
    (repo / STATE / "notes.md").write_text("new\n")

    assert gather_record(repo, {}) == UncommittedRecord(
        (f"{STATE}/notes.md",), (f"{STATE}/observations.jsonl",)
    )


# The lines the contract's own ignore rows hold for the record, as `gather_record` is handed them.
CONTRACT_IGNORE_LINES = (
    "tmp/",
    f"{STATE}/*.lock",
    f"{STATE}/**/*.lock",
    f"{STATE}/observations.jsonl",
    f"{STATE}/observations.jsonl.*",
)


def a_repository_ignoring(tmp_path: Path, *lines: str) -> Path:
    repo = a_repository_with_a_record(tmp_path)
    (repo / ".gitignore").write_text("".join(f"{line}\n" for line in lines))
    commit_everything(repo)
    return repo


def test_a_file_the_contracts_ignore_lines_name_is_deleted_with_the_record_and_is_not_a_refusal(
    tmp_path,
):
    repo = a_repository_ignoring(tmp_path, *CONTRACT_IGNORE_LINES)
    (repo / STATE / "observations.jsonl").write_text("{}\n")
    (repo / STATE / "observations.jsonl.1").write_text("{}\n")
    (repo / STATE / "decisions").mkdir()
    (repo / STATE / "decisions" / "drafts.lock").write_text("held\n")

    record = gather_record(repo, {}, CONTRACT_IGNORE_LINES)

    assert record == CommittedRecord(
        git(repo, "rev-parse", "HEAD").strip(),
        (
            f"{STATE}/decisions/drafts.lock",
            f"{STATE}/observations.jsonl",
            f"{STATE}/observations.jsonl.1",
        ),
    )


def test_an_ignored_file_no_contract_line_names_still_refuses_even_beside_one_that_is_named(
    tmp_path,
):
    repo = a_repository_ignoring(tmp_path, "*.log", *CONTRACT_IGNORE_LINES)
    (repo / STATE / "observations.jsonl").write_text("{}\n")
    (repo / STATE / "scratch.log").write_text("mine\n")

    record = gather_record(repo, {}, CONTRACT_IGNORE_LINES)

    assert record == UncommittedRecord(
        (), (f"{STATE}/scratch.log",), (f"{STATE}/observations.jsonl",)
    )


def test_a_line_names_a_file_by_git_glob_rules_a_star_stops_at_a_slash(tmp_path):
    repo = a_repository_ignoring(tmp_path, "*.jsonl")
    (repo / STATE / "top.jsonl").write_text("{}\n")
    (repo / STATE / "deep").mkdir()
    (repo / STATE / "deep" / "other.jsonl").write_text("{}\n")

    record = gather_record(repo, {}, (f"{STATE}/*.jsonl",))

    assert record == UncommittedRecord((), (f"{STATE}/deep/other.jsonl",), (f"{STATE}/top.jsonl",))


def test_a_named_file_that_is_not_ignored_is_untracked_so_it_refuses_as_a_file_a_commit_holds(
    tmp_path,
):
    repo = a_repository_with_a_record(tmp_path)  # no ignore line: the contract's is not in force
    (repo / STATE / "observations.jsonl").write_text("{}\n")

    record = gather_record(repo, {}, CONTRACT_IGNORE_LINES)

    assert record == UncommittedRecord((f"{STATE}/observations.jsonl",))


def test_a_file_reading_as_praxion_wrote_it_needs_no_commit_and_an_edited_one_does(tmp_path):
    repo = a_repository_with_a_record(tmp_path)
    (repo / STATE / "seed.md").write_text("as created\n")
    (repo / STATE / "edited.md").write_text("as created, and then some\n")
    created = {f"{STATE}/seed.md": b"as created\n", f"{STATE}/edited.md": b"as created\n"}

    assert gather_record(repo, created) == UncommittedRecord((f"{STATE}/edited.md",))


def test_a_record_praxion_just_wrote_is_in_no_commit_so_there_is_no_commit_to_restore_it_from(
    tmp_path,
):
    repo = tmp_path / "fresh"
    (repo / STATE).mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("# app\n")
    commit_everything(repo)
    (repo / STATE / "seed.md").write_text("as created\n")

    assert gather_record(repo, {f"{STATE}/seed.md": b"as created\n"}) == CommittedRecord(None)


def test_a_record_that_is_a_link_or_absent_is_no_record_of_the_projects_own(tmp_path):
    absent = tmp_path / "absent"
    absent.mkdir()
    linked = tmp_path / "linked"
    linked.mkdir()
    (tmp_path / "mount").mkdir()
    (linked / STATE).symlink_to(tmp_path / "mount")

    assert (gather_record(absent, {}), gather_record(linked, {})) == (NoRecord(), NoRecord())


def test_the_working_directory_names_each_pipeline_directory_not_finished(tmp_path):
    a_pipeline(tmp_path, "done", FINISHED)
    a_pipeline(tmp_path, "open", UNFINISHED)
    (tmp_path / ".ai-work" / "rework").mkdir()
    (tmp_path / ".ai-work" / "rework" / "REWORK_MANIFEST.md").write_text("| row |\n")
    (tmp_path / ".ai-work" / "loose-file.md").write_text("- [ ] not a pipeline\n")

    assert gather_working_directory(tmp_path) == WorkingDirectory(
        (".ai-work/open", ".ai-work/rework")
    )


def test_a_project_without_a_working_directory_has_none_to_gather(tmp_path):
    assert gather_working_directory(tmp_path) == NoWorkingDirectory()


def test_the_restore_command_names_the_commit_and_the_record_and_is_absent_without_a_commit():
    assert restore_command(CommittedRecord("abc123")) == "git checkout abc123 -- .ai-state"
    assert restore_command(CommittedRecord(None)) is None


# --- The refusals, as values ---------------------------------------------------------------------


def test_an_uncommitted_record_refuses_naming_its_files_and_offering_a_commit_or_a_purge():
    record = UncommittedRecord((".ai-state/a.md", ".ai-state/b.md"))

    with pytest.raises(PlanRefused) as refused:
        refuse_uncommitted_record(record, False, COMMAND)

    assert refused.value.code == "record-uncommitted"
    assert refused.value.paths == record.paths
    assert refused.value.fixes[0].startswith(f"git add {STATE}")
    assert refused.value.fixes[1] == f"{COMMAND} remove --purge   (deletes them for good)"


def test_a_local_log_is_named_apart_and_only_a_purge_is_offered_for_it():
    record = UncommittedRecord((), (f"{STATE}/observations.jsonl", f"{STATE}/observations.1.jsonl"))

    with pytest.raises(PlanRefused) as refused:
        refuse_uncommitted_record(record, False, COMMAND)

    assert refused.value.paths == record.local_logs
    assert "local logs, which git ignores and no commit can keep" in refused.value.why
    assert f"{STATE}/observations.jsonl" in refused.value.why
    assert refused.value.fixes == (f"{COMMAND} remove --purge   (deletes them for good)",)


def test_a_record_with_both_kinds_offers_the_commit_for_the_one_a_commit_can_hold():
    record = UncommittedRecord((f"{STATE}/a.md",), (f"{STATE}/observations.jsonl",))

    with pytest.raises(PlanRefused) as refused:
        refuse_uncommitted_record(record, False, COMMAND)

    assert refused.value.paths == (f"{STATE}/a.md", f"{STATE}/observations.jsonl")
    assert refused.value.fixes[0].startswith(f"git add {STATE}")
    assert "local logs" in refused.value.why


def test_a_refusal_names_only_a_few_local_logs_inline_and_counts_the_rest():
    logs = tuple(f"{STATE}/observations.{n}.jsonl" for n in range(5))

    with pytest.raises(PlanRefused) as refused:
        refuse_uncommitted_record(UncommittedRecord((), logs), False, COMMAND)

    assert "observations.2.jsonl" in refused.value.why
    assert "observations.3.jsonl" not in refused.value.why
    assert "and 2 more" in refused.value.why


def test_a_record_with_nothing_uncommitted_is_no_uncommitted_record():
    with pytest.raises(ValueError, match="CommittedRecord"):
        UncommittedRecord(())


@pytest.mark.parametrize(
    ("record", "purge"),
    [
        (UncommittedRecord((".ai-state/a.md",)), True),
        (CommittedRecord("abc"), False),
        (NoRecord(), False),
    ],
    ids=["purged", "committed", "none"],
)
def test_a_record_that_is_purged_or_held_by_git_or_absent_refuses_nothing(record, purge):
    refuse_uncommitted_record(record, purge, COMMAND)


def test_an_unfinished_pipeline_refuses_naming_it_and_offering_a_purge():
    working = WorkingDirectory((".ai-work/open",))

    with pytest.raises(PlanRefused) as refused:
        refuse_unfinished_pipelines(working, False, COMMAND)

    assert refused.value.code == "pipeline-unfinished"
    assert refused.value.paths == (".ai-work/open",)
    assert refused.value.fixes[1] == f"{COMMAND} remove --purge   (deletes them)"


@pytest.mark.parametrize(
    ("working", "purge"),
    [
        (WorkingDirectory((".ai-work/open",)), True),
        (WorkingDirectory(()), False),
        (NoWorkingDirectory(), False),
    ],
    ids=["purged", "all-finished", "none"],
)
def test_a_working_directory_that_is_purged_or_finished_or_absent_refuses_nothing(working, purge):
    refuse_unfinished_pipelines(working, purge, COMMAND)


# --- The verb: the record ------------------------------------------------------------------------


def test_removal_prints_the_command_that_restores_the_record_and_it_works(home):
    repo = set_up(home)
    head = git(repo, "rev-parse", "HEAD").strip()
    record = {path: data for path, data in tree_of(repo).items() if path.startswith(f"{STATE}/")}

    status, out, err = run(home, repo, "remove", "--yes")
    git(repo, "checkout", head, "--", STATE)

    assert status == EXIT_OK, err
    assert f"Bring the record back with: git checkout {head} -- {STATE}\n" in out
    assert {p: d for p, d in tree_of(repo).items() if p.startswith(f"{STATE}/")} == record


def test_the_json_of_a_removal_says_where_the_record_went_and_how_to_bring_it_back(home):
    repo = set_up(home)
    head = git(repo, "rev-parse", "HEAD").strip()

    _, out, _ = run(home, repo, "remove", "--yes", "--json")

    assert json.loads(out)["record"] == {
        "state": "archived",
        "commit": head,
        "restore": f"git checkout {head} -- {STATE}",
    }


def test_an_uncommitted_record_file_refuses_the_removal_names_it_and_changes_nothing(home):
    repo = set_up(home)
    (repo / STATE / "notes.md").write_text("an uncommitted thought\n")
    before = tree_of(repo)

    status, out, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_REFUSED
    assert f"{STATE}/notes.md" in err
    assert "--purge" in err
    assert (out, tree_of(repo)) == ("", before)


def test_a_dry_run_refuses_an_uncommitted_record_too_so_a_plan_never_promises_an_archive(home):
    repo = set_up(home)
    (repo / STATE / "notes.md").write_text("an uncommitted thought\n")

    status, _, err = run(home, repo, "remove", "--dry-run")

    assert status == EXIT_REFUSED
    assert f"{STATE}/notes.md" in err


def test_a_purge_deletes_an_uncommitted_record_and_names_every_file_it_deleted(home):
    repo = set_up(home)
    for name in ("one.md", "two.md"):
        (repo / STATE / name).write_text("not in git\n")

    status, out, err = run(home, repo, "remove", "--yes", "--purge")

    assert status == EXIT_OK, err
    assert not (repo / STATE).exists()
    assert f"  {STATE}/one.md\n  {STATE}/two.md" in out


def test_a_purged_removal_has_no_restore_command_and_says_the_record_was_purged(home):
    repo = set_up(home)
    (repo / STATE / "one.md").write_text("not in git\n")

    _, out, _ = run(home, repo, "remove", "--yes", "--purge", "--json")

    assert json.loads(out)["record"] == {"state": "purged", "commit": None, "restore": None}


def test_a_project_set_up_and_not_yet_committed_removes_cleanly_with_nothing_to_restore(home):
    repo = a_set_up_project_not_committed(home)
    assert git(repo, "status", "--porcelain", "--", STATE).startswith("??")

    status, out, err = run(home, repo, "remove", "--yes", "--json")

    assert status == EXIT_OK, err
    assert not (repo / STATE).exists()
    assert json.loads(out)["record"] == {"state": "archived", "commit": None, "restore": None}


def test_an_edited_ledger_in_a_project_not_yet_committed_refuses_the_removal_naming_it(home):
    repo = a_set_up_project_not_committed(home)
    ledger = repo / STATE / "TECH_DEBT_LEDGER.md"
    ledger.write_text(ledger.read_text() + "| td-001 | a row the pipeline appended |\n")
    before = tree_of(repo)

    status, out, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_REFUSED
    assert f"{STATE}/TECH_DEBT_LEDGER.md" in err
    assert f"{STATE}/CONSULT_LEDGER.md" not in err
    assert (out, tree_of(repo)) == ("", before)


def test_a_local_log_the_contract_does_not_name_refuses_the_removal_and_a_purge_deletes_it(home):
    repo = set_up(home)
    (repo / ".gitignore").open("a").write("*.scratch\n")
    commit_everything(repo)
    log = repo / STATE / "notes.scratch"
    log.write_text("mine\n")
    git(repo, "check-ignore", f"{STATE}/notes.scratch")

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_REFUSED
    assert "local logs" in err
    assert f"{STATE}/notes.scratch" in err
    assert "git add" not in err
    assert log.is_file()

    status, out, err = run(home, repo, "remove", "--yes", "--purge")

    assert status == EXIT_OK, err
    assert f"  {STATE}/notes.scratch" in out
    assert not (repo / STATE).exists()


def an_observation_log_and_a_lock_with_text(repo: Path) -> tuple[str, str]:
    """The ignored files the contract names, written the way the hooks leave them."""
    log, lock = f"{STATE}/observations.jsonl", f"{STATE}/.tech_debt_ledger_finalize.lock"
    (repo / log).write_text("{}\n")
    (repo / lock).write_text("held\n")
    git(repo, "check-ignore", log, lock)
    return log, lock


def test_a_dry_run_lists_each_ignored_file_the_removal_would_delete_with_the_record(home):
    repo = set_up(home)
    log, lock = an_observation_log_and_a_lock_with_text(repo)

    status, out, err = run(home, repo, "remove", "--dry-run")

    assert status == EXIT_ACTIONABLE, err
    assert "Delete with the record — ignored by git (2)" in out
    assert log in out
    assert lock in out


def test_removal_deletes_the_ignored_files_with_the_record_and_names_them_in_the_done_line(home):
    repo = set_up(home)
    log, lock = an_observation_log_and_a_lock_with_text(repo)

    status, out, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK, err
    assert not (repo / STATE).exists()
    done = out[out.index("Done:") :]
    assert f"Deleted with it, ignored by git and held by no commit (2):\n  {lock}\n  {log}" in done
    assert "Bring the record back with: git checkout" in done


def test_the_json_of_a_removal_lists_each_ignored_file_as_a_discarded_action(home):
    repo = set_up(home)
    log, _ = an_observation_log_and_a_lock_with_text(repo)

    _, out, _ = run(home, repo, "remove", "--dry-run", "--json")

    discarded = [a["path"] for a in json.loads(out)["actions"] if a["action"] == "discard"]
    assert str(repo / log) in discarded


def test_an_ignored_file_beside_one_the_contract_names_still_refuses_and_nothing_is_deleted(home):
    repo = set_up(home)
    log, _ = an_observation_log_and_a_lock_with_text(repo)
    (repo / ".gitignore").open("a").write("*.scratch\n")
    commit_everything(repo)
    (repo / STATE / "notes.scratch").write_text("mine\n")
    before = tree_of(repo)

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_REFUSED
    assert f"{STATE}/notes.scratch" in err
    assert log not in err
    assert tree_of(repo) == before


# --- The verb: the pipelines ---------------------------------------------------------------------


def test_removal_deletes_the_working_directory_when_every_pipeline_in_it_is_finished(home):
    repo = set_up(home)
    a_pipeline(repo, "done", FINISHED)

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK, err
    assert not (repo / ".ai-work").exists()


@pytest.mark.parametrize("marker", ["~", "!"], ids=["in-progress", "blocked"])
def test_a_step_in_progress_or_blocked_keeps_the_pipeline_unfinished_for_the_removal(home, marker):
    repo = set_up(home)
    a_pipeline(repo, "open", f"# WIP\n\n## Progress\n\n- [x] Task one\n- [{marker}] Task two\n")

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_REFUSED
    assert ".ai-work/open" in err
    assert (repo / ".ai-work" / "open" / "WIP.md").is_file()


@pytest.mark.parametrize("flags", [("--yes",), ("--dry-run",)], ids=["run", "dry-run"])
def test_an_unfinished_pipeline_refuses_the_removal_names_it_and_changes_nothing(home, flags):
    repo = set_up(home)
    a_pipeline(repo, "open", UNFINISHED)
    before = tree_of(repo)

    status, _, err = run(home, repo, "remove", *flags)

    assert status == EXIT_REFUSED
    assert ".ai-work/open" in err
    assert tree_of(repo) == before


def test_a_purge_deletes_an_unfinished_pipeline(home):
    repo = set_up(home)
    a_pipeline(repo, "open", UNFINISHED)

    status, _, err = run(home, repo, "remove", "--yes", "--purge")

    assert status == EXIT_OK, err
    assert not (repo / ".ai-work").exists()


def test_the_purge_question_counts_files_apart_from_the_directories_it_deletes_whole(home):
    repo = set_up(home)
    a_pipeline(repo, "open", UNFINISHED)
    (repo / STATE / "notes.md").write_text("not in git\n")

    _, out, _ = run(home, repo, "remove", "--purge", typed="no")

    assert "everything in .ai-work, .ai-state." in out
    assert "Type 'yes' to purge: " in out


def test_a_confirmation_for_a_plain_removal_does_not_ask_for_a_purge(home):
    repo = set_up(home)
    a_pipeline(repo, "done", FINISHED)

    _, out, _ = run(home, repo, "remove", typed="no")

    assert "to purge" not in out
    assert "Type 'yes' to remove Praxion from app: " in out


# --- The verb: the registry and the clone-only form ----------------------------------------------


def test_removal_takes_the_project_out_of_the_registry_and_leaves_the_others(home):
    repo = set_up(home)
    other = home / "dev" / "other"
    other.mkdir()
    registry = home / REGISTRY
    entries = json.loads(registry.read_text())
    entries["projects"].append({"root": str(other), "added": "2026-01-01T00:00:00Z"})
    registry.write_text(json.dumps(entries))

    run(home, repo, "remove", "--yes")

    assert registered(home) == [str(other)]


def test_an_unreadable_registry_is_a_warning_and_the_removal_still_happens(home):
    repo = set_up(home)
    (home / REGISTRY).write_text("not json at all")

    status, _, err = run(home, repo, "remove", "--yes")

    assert status == EXIT_OK
    assert not (repo / STATE).exists()
    assert "projects.json" in err
    assert (home / REGISTRY).read_text() == "not json at all"


def test_a_clone_only_removal_leaves_the_record_the_pipelines_and_the_registry(home):
    repo = set_up(home)
    a_pipeline(repo, "open", UNFINISHED)
    registry = (home / REGISTRY).read_text()

    status, out, err = run(home, repo, "remove", "--local-only", "--yes", "--json")

    assert status == EXIT_OK, err
    assert (repo / STATE).is_dir()
    assert (repo / ".ai-work" / "open" / "WIP.md").is_file()
    assert (home / REGISTRY).read_text() == registry
    assert json.loads(out)["record"]["state"] == "kept-local-only"

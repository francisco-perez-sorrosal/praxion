#!/usr/bin/env python3
"""Freeze the projects that earlier Praxion releases left behind, for the lifecycle acceptance tests.

Praxion-only and run by hand, never at collection: it reads git history, which the suite must not
(CI clones at depth 1). Usage, from a checkout holding the release tags:

    python3 tests/acceptance/fixtures/past_releases/build_fixtures.py [shape ...]

A past onboarding was model-executed skill prose, so a release cannot simply be re-run. Each shape
is rebuilt from the release's own tree: `git archive` the tag, run that release's own scripts
where it had them (`install_git_hooks.py`, `upgrade_project_pins.sh`) with `HOME` and the plugin
path pointed at the archived tree, and extract the fenced templates of its onboarding prose for
the parts a model once wrote (the gitignore block, the record skeletons, the settings baseline,
the instruction-file blocks, the stamp). The result is frozen under `<shape>/`:

    project/        the project's files as the onboarding left them, `.git` excluded
    hooks/          what the repository's hooks directory held; link targets and any path into the
                    archived tree hold {{PLUGIN_ROOT}}, which the driver replaces by this checkout
    MANIFEST.json   tag, shape, first_version, first_time, the project's own first-commit files,
                    git config to apply, sha256 per frozen file, and the notes of any fallback tag

`project/` keeps every name as the release wrote it; none collides with an ignore rule (checked
with `git check-ignore -v`), and the files hold no secret-shaped literal.
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKOUT = HERE.parents[3]
PLUGIN_ROOT = "{{PLUGIN_ROOT}}"
STAMP = ".ai-state/.praxion-onboard.json"
MERGE_DRIVER_KEY = "merge.observations-jsonl.driver"
FINALIZE_HOOKS = ("post-merge", "post-commit", "post-checkout")
CANDIDATES_PER_SHAPE = 6
# The repository's authorship gate demands a Markdown source beside every `.html` file; a frozen
# copy of what a release installed has none, so it is frozen under a suffix the driver strips.
# Keep in step with `FROZEN_MARK` in drivers/project_lifecycle.py.
FROZEN_SUFFIXES = (".html",)
FROZEN_MARK = ".frozen"
# A hook that was a symlink is frozen as `<name>.link`, a file holding the link's target text.
# Keep in step with `LINK_MARK` in drivers/project_lifecycle.py.
LINK_MARK = ".link"

# The project's own first commit: what exists before any Praxion setup.
OWN_FILES = {
    "README.md": "# An existing project\n",
    "CLAUDE.md": "# An existing project\n\nOur own words.\n",
    "src/app.py": "def main():\n    return 0\n",
    ".gitignore": "__pycache__/\n*.pyc\n",
}


class ExtractionError(Exception):
    """A release's prose lacks a template this builder reads."""


@dataclass(frozen=True)
class Release:
    tag: str
    tree: Path  # the archived tree, in a directory named after the version

    @property
    def version(self) -> str:
        return self.tag.removeprefix("v")

    def text(self, relative: str) -> str:
        path = self.tree / relative
        if not path.is_file():
            raise ExtractionError(f"{self.tag} has no {relative}")
        return path.read_text(encoding="utf-8")

    @property
    def phases(self) -> str:
        """The release's onboarding prose: a skill reference, or the single command file."""
        skill = "skills/onboard-project/references/phases-core.md"
        return self.text(skill if (self.tree / skill).exists() else "commands/onboard-project.md")

    @property
    def blocks(self) -> str:
        skill = "skills/onboard-project/references/claude-md-blocks.md"
        return self.text(skill if (self.tree / skill).exists() else "commands/onboard-project.md")


# -- Reading the release tags ---------------------------------------------------------------------


def run(*command: str, cwd: Path, env: dict | None = None, check: bool = True) -> str:
    proc = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"{' '.join(command)} failed in {cwd}:\n{proc.stderr}")
    return proc.stdout


def stamp_commit() -> str:
    """The commit that introduced the stamp's version field."""
    log = run(
        "git", "log", "-S", "onboarded_with_version", "--reverse", "--format=%H", cwd=CHECKOUT
    )
    return log.split()[0]


def tags_from_stamp_on() -> list[str]:
    """Release tags carrying the stamp, oldest first."""
    tags = run("git", "tag", "--contains", stamp_commit(), "--sort=version:refname", cwd=CHECKOUT)
    return tags.split()[:CANDIDATES_PER_SHAPE]


def tags_before_stamp() -> list[str]:
    """Release tags that predate the stamp, newest first."""
    tags = run("git", "tag", "--merged", stamp_commit(), "--sort=-version:refname", cwd=CHECKOUT)
    return tags.split()[:CANDIDATES_PER_SHAPE]


def unpack(tag: str, scratch: Path) -> Release:
    tree = scratch / "releases" / tag / tag.removeprefix("v")
    tree.mkdir(parents=True)
    archive = subprocess.run(
        ["git", "archive", tag], cwd=CHECKOUT, capture_output=True, check=True
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(tree, filter="data")
    return Release(tag, tree)


# -- Extracting a release's templates -------------------------------------------------------------


def section(text: str, heading: str) -> str:
    """From the `## §` heading containing `heading` to the next `## §` heading (a block's own
    `## ` headings sit inside its fence and do not end the section)."""
    start = re.search(rf"^## §.*{re.escape(heading)}.*$", text, re.M)
    if start is None:
        raise ExtractionError(f"no section {heading!r}")
    end = re.search(r"^## §", text[start.end() :], re.M)
    return text[start.start() : start.end() + (end.start() if end else len(text))]


def fences(text: str, language: str) -> list[str]:
    """The bodies of the fenced blocks tagged `language`, dedented by their fence's indent."""
    found = []
    pattern = rf"^( *)```{language}\n(.*?)\n\1```$"
    for match in re.finditer(pattern, text, re.M | re.S):
        indent = len(match.group(1))
        found.append("\n".join(line[indent:] for line in match.group(2).splitlines()))
    return found


def first_fence(text: str, language: str, what: str) -> str:
    blocks = fences(text, language)
    if not blocks:
        raise ExtractionError(f"no {language} fence for {what}")
    return blocks[0]


def skeleton_files(phase_two: str) -> dict[str, str]:
    """Each `.ai-state/` file a Phase 2 line names, with the fence that follows it."""
    files: dict[str, str] = {}
    current = ""
    indent = 0
    body: list[str] | None = None  # the open fence's lines; None between fences
    for line in phase_two.splitlines():
        named = re.match(r"^\s*(?:- )?`(\.ai-state/[^`]+\.(?:md|yaml))`", line)
        opened = re.match(r"^(\s*)```(markdown|yaml)\s*$", line)
        if body is None:
            if named:
                current = named.group(1)
            elif opened and current:
                indent, body = len(opened.group(1)), []
        elif re.match(r"^\s*```\s*$", line):
            files[current] = "\n".join(body) + "\n"
            current, body = "", None
        else:
            body.append(line[indent:])
    return files


# -- Onboarding a scratch project the way a release did --------------------------------------------


def git_env(home: Path) -> dict:
    identity = {"NAME": "Past Release", "EMAIL": "past-release@example.invalid"}
    env = {**os.environ, "HOME": str(home)}
    for role in ("AUTHOR", "COMMITTER"):
        env[f"GIT_{role}_NAME"], env[f"GIT_{role}_EMAIL"] = identity["NAME"], identity["EMAIL"]
    for key in [k for k in env if k.startswith(("CLAUDE", "PRAXION_"))]:
        del env[key]
    return env


def write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def start_project(root: Path, env: dict) -> None:
    root.mkdir(parents=True)
    run("git", "init", "-q", "-b", "main", cwd=root, env=env)
    for relative, text in OWN_FILES.items():
        write(root, relative, text)
    run("git", "add", "-A", cwd=root, env=env)
    run("git", "commit", "-q", "--no-verify", "-m", "chore: start", cwd=root, env=env)


def add_gitignore_block(release: Release, root: Path) -> None:
    block = first_fence(section(release.phases, "Phase 1"), "gitignore", "the gitignore block")
    existing = (root / ".gitignore").read_text()
    write(root, ".gitignore", f"{existing}\n{block}\n")


def add_record_skeleton(release: Release, root: Path) -> None:
    files = skeleton_files(section(release.phases, "Phase 2"))
    if not files:
        raise ExtractionError(f"{release.tag} Phase 2 names no skeleton file")
    for relative, text in files.items():
        write(root, relative, text)
    (root / ".ai-state/decisions/drafts").mkdir(parents=True, exist_ok=True)
    viewer = release.tree / "claude/aac-templates/metrics-viewer.html.tmpl"
    if viewer.is_file():
        write(root, ".ai-state/metrics_reports/index.html", viewer.read_text(encoding="utf-8"))


def add_gitattributes(release: Release, root: Path, env: dict) -> None:
    attributes = first_fence(section(release.phases, "Phase 3"), "gitattributes", "gitattributes")
    write(root, ".gitattributes", attributes + "\n")
    driver = f"python3 {release.tree}/scripts/merge_driver_observations.py %O %A %B"
    run("git", "config", MERGE_DRIVER_KEY, driver, cwd=root, env=env)


def add_hooks(release: Release, root: Path, env: dict) -> None:
    """The release's own installer when it had one; else the hooks its prose wrote."""
    installer = release.tree / "scripts/install_git_hooks.py"
    if installer.is_file():
        run(
            "python3", str(installer), "--install", "--repo-root", str(root),
            "--plugin-root", str(release.tree), cwd=root, env=env,
        )  # fmt: skip
        return
    hooks = root / ".git/hooks"
    scripts = fences(section(release.phases, "Phase 4"), "bash")
    pre_commit = next((s for s in scripts if s.startswith("#!/usr/bin/env bash")), None)
    if pre_commit is None:
        raise ExtractionError(f"{release.tag} Phase 4 carries no pre-commit script")
    write(hooks, "pre-commit", pre_commit + "\n")
    (hooks / "pre-commit").chmod(0o755)
    for name in FINALIZE_HOOKS:
        (hooks / name).symlink_to(f"{release.tree}/scripts/git-finalize-hook.sh")


def add_settings(release: Release, root: Path) -> None:
    phase_five = section(release.phases, "Phase 5")
    settings = json.loads(first_fence(phase_five, "json", "settings").replace("<value>", "0"))
    if "Write(.ai-work/**)" in phase_five:
        settings["permissions"] = {"allow": ["Write(.ai-work/**)"]}
    write(root, ".claude/settings.json", json.dumps(settings, indent=2) + "\n")


def add_instruction_blocks(release: Release, root: Path) -> None:
    names = (
        "Agent Pipeline",
        "Compaction Guidance",
        "Behavioral Contract",
        "Praxion Process",
        "Project Essentials",
    )
    bodies = []
    for name in names:
        body = first_fence(section(release.blocks, f"{name} Block"), "markdown", f"{name} block")
        # a command the project does not have is omitted, never invented
        bodies.append(re.sub(r"^(?:\d+\.|-) `<[^>\n]+>`.*\n?", "", body, flags=re.M))
    existing = (root / "CLAUDE.md").read_text()
    text = existing + "\n" + "\n\n".join(bodies)
    # Trailing blanks go: the repository's whitespace fixers rewrite them in any committed file,
    # which would drift a frozen copy from its recorded checksum.
    write(root, "CLAUDE.md", "\n".join(line.rstrip() for line in text.splitlines()).rstrip() + "\n")


def add_stamp(release: Release, root: Path) -> dict:
    template = first_fence(section(release.phases, "Phase 9"), "json", "the stamp")
    stamp = json.loads(template)
    stamp["onboarded_with_version"] = release.version
    stamp["onboarded_at"] = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    if "mode" in stamp:
        stamp["mode"] = "full"
    stamp["scope"] = "user"
    hooks = sorted(
        p.name for p in (root / ".git/hooks").iterdir() if not p.name.endswith(".sample")
    )
    stamp["artifacts"] = {
        "hooks": hooks,
        "merge_drivers": ["observations-jsonl"],
        "gitattributes": [line for line in (root / ".gitattributes").read_text().splitlines()
                          if line.endswith("merge=observations-jsonl")],
    }  # fmt: skip
    write(root, STAMP, json.dumps(stamp, indent=2) + "\n")
    return stamp


def upgrade_pins(release: Release, root: Path, env: dict) -> None:
    """`upgrade_project_pins.sh` as the release shipped it: bumps the stamp, adds no hook."""
    run(
        "bash", str(release.tree / "scripts/upgrade_project_pins.sh"), "--repo-root", str(root),
        "--plugin-path", str(release.tree), "--no-stage", cwd=root, env=env,
    )  # fmt: skip


# -- The three shapes -----------------------------------------------------------------------------


def build_version_only_stamp(tag: str, scratch: Path, root: Path, env: dict) -> tuple[str, str]:
    """Onboarded by the oldest stamped release, then pins-upgraded by v0.68.0: the stamp reads
    0.68.0 though Phases 1, 2, 5 and 6 of the later releases never ran."""
    onboarding, upgrading = unpack(tag, scratch), unpack("v0.68.0", scratch)
    start_project(root, env)
    add_gitignore_block(onboarding, root)
    add_record_skeleton(onboarding, root)
    add_gitattributes(onboarding, root, env)
    add_hooks(onboarding, root, env)
    add_settings(onboarding, root)
    add_instruction_blocks(onboarding, root)
    add_stamp(onboarding, root)
    upgrade_pins(upgrading, root, env)
    return "v0.68.0", f"onboarded by {tag}, then pins-upgraded by v0.68.0"


def build_no_stamp(tag: str, scratch: Path, root: Path, env: dict) -> tuple[str, str]:
    release = unpack(tag, scratch)
    start_project(root, env)
    add_gitignore_block(release, root)
    add_record_skeleton(release, root)
    add_gitattributes(release, root, env)
    add_hooks(release, root, env)
    add_settings(release, root)
    add_instruction_blocks(release, root)
    return tag, f"onboarded by {tag}, the newest release before the stamp"


def build_partial_onboarding(tag: str, scratch: Path, root: Path, env: dict) -> tuple[str, str]:
    release = unpack(tag, scratch)
    start_project(root, env)
    add_gitignore_block(release, root)
    add_record_skeleton(release, root)
    add_hooks(release, root, env)
    return tag, f"{tag} stopped after its hook phase: no settings, blocks, gitattributes or stamp"


SHAPES = {
    "version-only stamp": (
        lambda: ["v0.68.0"] if False else tags_from_stamp_on(),
        build_version_only_stamp,
    ),
    "no stamp": (tags_before_stamp, build_no_stamp),
    "partial onboarding": (lambda: ["v0.68.0", "v0.67.0", "v0.66.0"], build_partial_onboarding),
}


# -- Freezing -------------------------------------------------------------------------------------


def sha256_of(path: Path) -> str:
    content = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
    return hashlib.sha256(content).hexdigest()


def freeze(shape: str, root: Path, scratch: Path, tag: str, summary: str, notes: list[str]) -> None:
    target = HERE / shape.replace(" ", "-")
    shutil.rmtree(target, ignore_errors=True)
    project, hooks = target / "project", target / "hooks"
    files = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if ".git" in relative.parts or path.is_dir():
            continue
        destination = project / relative
        if destination.suffix in FROZEN_SUFFIXES:
            destination = destination.with_name(destination.name + FROZEN_MARK)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
        # keyed by the path the file restores to, not by its frozen name on disk
        files[f"project/{relative.as_posix()}"] = sha256_of(path)
    hooks.mkdir(parents=True)
    tree = str(scratch / "releases")
    for path in sorted((root / ".git/hooks").iterdir()):
        if path.name.endswith(".sample"):
            continue
        if path.is_symlink():
            # A link is recorded as data: a tracked symlink to the placeholder would dangle, and
            # tools that copy the checkout whole fail on it.
            frozen = hooks / (path.name + LINK_MARK)
            target_path = re.sub(rf"{re.escape(tree)}/[^/]+/[^/]+", PLUGIN_ROOT, os.readlink(path))
            frozen.write_text(target_path + "\n", encoding="utf-8")
        else:
            frozen = hooks / path.name
            text = path.read_text(encoding="utf-8")
            frozen.write_text(re.sub(rf"{re.escape(tree)}/[^/]+/[^/]+", PLUGIN_ROOT, text))
            frozen.chmod(path.stat().st_mode & 0o777)
        files[f"hooks/{frozen.name}"] = sha256_of(frozen)
    driver = run("git", "config", "--get", MERGE_DRIVER_KEY, cwd=root, check=False).strip()
    git_config = {}
    if driver:
        git_config[MERGE_DRIVER_KEY] = re.sub(
            rf"{re.escape(tree)}/[^/]+/[^/]+", PLUGIN_ROOT, driver
        )
    # A shape with no stamp records no first onboarding: name the release that built it instead,
    # which is the version the project's surfaces evidence.
    first_version, first_time = tag.removeprefix("v"), None
    stamp = root / STAMP
    if stamp.exists():
        recorded = json.loads(stamp.read_text())
        first_version, first_time = recorded["onboarded_with_version"], recorded["onboarded_at"]
    else:
        notes = [*notes, f"no stamp: first_version is the release that built it ({tag})"]
    manifest = {
        "tag": tag, "shape": shape, "summary": summary,
        "first_version": first_version, "first_time": first_time,
        "own_files": OWN_FILES, "git_config": git_config, "notes": notes, "files": files,
    }  # fmt: skip
    (target / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")


def build(shape: str) -> None:
    candidates, builder = SHAPES[shape]
    notes: list[str] = []
    for tag in candidates():
        with tempfile.TemporaryDirectory() as scratch_name:
            scratch = Path(scratch_name).resolve()
            home = scratch / "home"
            home.mkdir()
            env = git_env(home)
            root = scratch / "project"
            try:
                recorded_tag, summary = builder(tag, scratch, root, env)
            except ExtractionError as gap:
                notes.append(f"{tag} skipped, templates not extractable: {gap}")
                continue
            if notes:
                notes.append(f"fell back to {tag}")
            freeze(shape, root, scratch, recorded_tag, summary, notes)
            print(f"froze {shape!r} from {tag}" + (f" ({'; '.join(notes)})" if notes else ""))
            return
    raise SystemExit(f"no candidate tag could build {shape!r}: {notes}")


def main(argv: list[str]) -> None:
    for shape in argv or list(SHAPES):
        build(shape)


if __name__ == "__main__":
    main(sys.argv[1:])

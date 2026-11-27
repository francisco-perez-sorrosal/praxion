# Model-written content: the instruction file and Project Essentials

Read after a successful apply, for the text of the project's instruction file that only a model can write. Back to [SKILL.md](../SKILL.md).

None of this is a contract surface. The tool neither installs it nor judges it, so never report it as current or missing, and never ask the tool about it. It is yours to write once, from the code, and the person's to edit afterwards.

## Where it goes

The tool has already put Praxion's blocks into an instruction file; the plan's rows for them name it. Write into that same file: the project's own `CLAUDE.md`, or, under sidecar placement with a team-owned `CLAUDE.md`, the local one beside it. A shadowed local file loads through its link but refuses a direct write; write to its mount path, which the plan row also names.

## The project description

Needed only when this apply created the file: `detected.foreign` from the plan held no `claude-md`. The tool takes no purpose, so the person's answer to the purpose question goes into this text and nowhere else.

When the person gave a purpose, it is the first paragraph. Otherwise read what the repository says about itself, in this order: README, package metadata, entry points, build and test configuration. Then write at the top of the file:

- One paragraph: what the project is for and who uses it.
- A short structure note: the two or three directories a newcomer needs.
- A `## Commands` section listing only commands you verified exist in the configuration.

Keep it factual. Where something cannot be determined, leave a `# TODO:` for the person rather than guess. When there is no code yet, the person's purpose and a TODO for the rest is the whole description.

## Project Essentials

The block text is the plugin's `claude/canonical-blocks/project-essentials.md`; read it from the plugin root rather than recalling it. Append it once, at the end of the file, separated by one blank line.

Skip the append when the file already has the block's heading (`## Working in this project`): a re-run must not duplicate it, and a filled block is the person's now.

Fill its placeholders from the project, never from habit:

1. **Commands.** Take the type-check, test, lint and build commands from the project's configuration: `pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, a `Makefile`, CI workflows, the README. Omit a line, and renumber, when the project has no such command. A value you cannot determine keeps its placeholder with a `# TODO:` note.
2. **Rust.** Build is `cargo build`. Test is `cargo test`, or `cargo nextest run` once the project uses it, plus `cargo test --doc` on its own line because nextest skips doc-tests. Lint is `cargo clippy --all-targets -- -D warnings`. Omit the type-check line: the compiler does it. Add `cargo fmt --all -- --check` beside the list.
3. **Tests capability.** When `tests` was applied in this run, the test line points at the testing block the tool installed instead of naming a command.
4. **Frequent operations.** Replace the placeholder with at most five bullets of what an agent is most often asked to do here, from the code's shape and the README.

## Re-runs

A re-run on a project this skill already wrote for finds the description and the block in place and writes neither again. A description the person has edited is theirs: leave it. An unfilled placeholder that survives from an earlier run is the one thing to finish, and only when the person asks.

## Confirm

Say which of the two you wrote, in one line each, and where. Do not stage or commit them; the end card tells the person to review with `git status`.

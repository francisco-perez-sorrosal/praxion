---
name: onboard-project
description: "Set Praxion up in this project: ask the few questions only a person can answer, hand them to praxion-project, then write the model-written parts of the instruction file."
argument-hint: "[hackathon | promote] [yes]"
allowed-tools: ["Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/praxion-project *)", Read, AskUserQuestion, Write, Edit, Task]
disable-model-invocation: true
---

# Onboard this project to Praxion

This skill is the judgment layer over `praxion-project`. The tool detects, plans and writes every surface of the setup; this skill asks what the tool cannot decide, shows the person the plan, and writes the content a model writes.

Invocation arguments: $ARGUMENTS

Read the arguments from that line. `hackathon` starts a new project in hackathon mode, `promote` moves a hackathon project to full, `yes` takes every default and asks nothing. Empty means ask. Run the tool as `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/praxion-project`; below it is written `praxion-project`.

## Gotchas

- **The tool is the only writer of contract surfaces.** Never write, edit or delete a hook, ignore line, settings entry, ledger or instruction-file block yourself, and never describe one by hand. Name surfaces by the ids `status --json` returns.
- **Apply only with `--expect <digest>`**, the `digest` of the plan the person saw. A `plan-changed` refusal means plan again, show it again and confirm again.
- **Model-written content is never reported as current or missing.** The project description, Project Essentials and the architecture baseline are not surfaces; the tool knows nothing of them.
- **Read `$ARGUMENTS`, not an `arguments:` map.** Declaring one stops the harness from passing the input at all.
- **Show the tool's own text verbatim**; branch on its `--json`. One renderer means one wording.
- **One confirmation, before any committed file is written.** None when the plan writes no committed file and chains no hook of the person's. Nothing is ever committed or staged, by the tool or by you.
- **A refusal is shown verbatim.** Ask only when it has a judgment answer: `dirty-files` becomes "Continue with uncommitted edits in <files>? Praxion's changes would share one diff with yours." (`Stop so I can commit first`, `Continue`), and Continue adds `--allow-dirty`. Anything else stops.
- **Without `AskUserQuestion`**, show the question, take its default and still stop before writing committed files, unless `yes` was given.
- **This build cannot preview two plans**: `init --dry-run` and `plan --restore-record` are not available. State that in the confirmation and say what the answers are instead.

## 1. Read the state

Run `praxion-project status --json`. In a directory that is not a repository, `status` fails with `not-a-repo`: an empty directory is a new project (go to 2), anything else shows the tool's message and stops. A `project.kind` of `plugin-source` is Praxion's own checkout: show the tool's text and stop. Otherwise branch on `verdict`:

| Verdict | Do |
| --- | --- |
| `promote` argument, and `answers.mode` is `hackathon` | Whatever the verdict, even `current`: no question. Plan with `--mode full`, confirm, apply |
| `current` | Say `<name> is already set up and current (contract <current>). Nothing to do.` and stop |
| `local-missing` | A fresh clone. No question. Plan with `plan --local-only --json`, show it, then `apply --local-only --expect <digest> --json`. Confirm only if the plan has a `Chain with yours` group. When `behind` is also a problem, end by naming `/praxion:upgrade-project` |
| `behind`, `decision-pending`, `ahead` | Say `This project was set up with contract <recorded>; upgrading is /praxion:upgrade-project.` and stop |
| `not-set-up` | Ask the questions below |
| `incomplete` | An interrupted setup. Ask only what `answers` of `status --json` does not record: it holds the mode, placement and capabilities already given, so ask none of them. The purpose is not recorded; ask it only when the apply will create the instruction file. Apply again: the run converges on the same end state |

## 2. Ask

Ask in one `AskUserQuestion` form where possible. Skip a question the argument or the state already answers.

1. **Mode**, for a new project without the `hackathon` argument: `Full Praxion setup` (default) or `Hackathon mode: lean, promote later`.
2. **Purpose**, for a new project: free text, one or two sentences, empty skips. It is not an option of the tool; it opens the instruction file ([model-written-content.md](references/model-written-content.md)).
3. **Placement**, for an existing repository never set up, never for a new project (`init` asks none): `In this repository, shared with the team` (default) or `Outside, in a private sidecar`.
4. **Capabilities**, except in hackathon mode, which offers none: a multi-select preselected from `answers.capabilities` of `plan --json`, never from a rule of your own. In an empty directory there is no `plan`; the defaults are `init`'s own for a new project (`--profile standard`), so ask `The tool's defaults for a new project` (default) or `Choose` (the ids picked go as `--profile minimal --with <ids>`). Options and evidence: [capability-guide.md](references/capability-guide.md).
5. **Restore**, when `record.state` is `archived`: `This repository's history holds a Praxion record (last at <restore_from>). Bring it back?` (`Bring it back`, `Start fresh`).

Before the plan is confirmed, name each id in `detected.foreign` (hook managers, `core.hooksPath`, an assistant file) and how Praxion will sit beside it, from the same guide. The person hears this before anything changes.

## 3. Plan and confirm

Plan with the answers: `praxion-project plan <answers> --json` (flags: `--mode`, `--placement`, `--with`, `--without`, plus `--shadow` and `--share <relpath>` for sidecar). In an empty directory there is no repository to plan in: skip to the confirmation and state the answers, naming the capabilities as `the tool's defaults for a new project` unless the person chose.

Show the tool's text form of the plan, then confirm once: `Apply this plan to <name>? It adds <n> and updates <n> files, installs this clone's hooks<, then I write the project description><, then I draft the architecture baseline>. Nothing is committed.` Options: `Apply`, `Cancel`. Stop on Cancel; nothing has been written.

## Hackathon, sidecar and a removed record

- **Hackathon mode** installs lean and offers no capability. The tool refuses it together with sidecar placement. Promoting adds what a full setup would preselect for this repository; a hackathon file the person changed is kept and reported, never overwritten.
- **Sidecar placement** is chosen once, at the first setup. Nothing Praxion-related is committed to the team's repository; the plan's paths show what is linked in instead.
- **A removed record** can come back from history. Ask only when `record.state` is `archived`; starting fresh leaves that history alone.

## 4. Apply

Hand the answers to the tool, exactly:

- An existing repository: `praxion-project apply <answers> --expect <digest> --json`.
- Promotion: the same with `--mode full`.
- Restoring a record: `praxion-project apply --restore-record=<restore_from> <answers> --json`. No digest, because the plan after a restore cannot be previewed.
- A new project: `praxion-project init . <answers> --json`. It makes the repository and applies in one run.

Read the outcome from the JSON, not from your own reading of the tree. A non-zero exit is shown verbatim and stops here.

## 5. Write what only a model writes

Only what the confirmation named, and only after the tool succeeded:

- The project description, when this apply created the instruction file, and the Project Essentials block: [model-written-content.md](references/model-written-content.md).
- The architecture baseline, when `arch` was applied to a repository with code: [architecture-baseline.md](references/architecture-baseline.md).
- After an apply that added `ci`, the secret and allowlist steps the tool cannot take: the last section of [capability-guide.md](references/capability-guide.md).

## 6. End card

Print this last, with the slots filled from the tool's JSON:

```
Praxion is set up in <name> — contract <current> · <mode> · <placement>
  Changes     <n> added<, n updated> · nothing committed — review with: git status
  This clone  commit gate, finalize hooks and merge driver installed
Next
  1. Commit the setup: /praxion:co
  2. <new: Ask for the first thing to build; Praxion sizes the process and picks the agents.>
     <existing: Describe a real change you need; Praxion sizes the process and picks the agents.>
  3. Any time: praxion-project status
Teammates who clone <name> see a one-line prompt to set up their clone.
```

Fresh clone: `This clone of <name> is set up: <pieces> installed. No committed file changed.` Promotion: `<name> is promoted to full — contract <current>. Hackathon files removed: <n>< (<n> you changed kept)>. Nothing committed — review with: git status`.

---
name: offboard-project
description: "Take Praxion out of this project: show what goes and what stays, ask once, then remove it. The record stays in git history."
argument-hint: "[here-only | purge]"
allowed-tools: ["Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/praxion-project *)", AskUserQuestion]
disable-model-invocation: true
---

# Offboard this project from Praxion

This skill is the judgment layer over `praxion-project remove`. The tool plans the removal, keeps every file the person edited and writes; this skill shows the plan, explains what becomes of the record, asks once, then hands the answer back.

Invocation arguments: $ARGUMENTS

Read the arguments from that line. `here-only` removes only this clone's hooks and links (`--local-only`), touching no committed file. `purge` also deletes what git cannot bring back (`--purge`). Empty means the plain removal. Run the tool as `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/praxion-project`; below it is written `praxion-project`. `<flags>` is the flag each argument names, and nothing else.

## Gotchas

- **The tool is the only writer.** Never delete, edit or restore a hook, ignore line, setting, ledger or `.ai-state/` file yourself, and never describe a surface by hand: the tool's plan names them.
- **`--purge` only on an explicit `purge` argument.** It is never an option in a question and never a fix you offer after a refusal. Deleting what git does not hold cannot be undone.
- **Apply only with `--expect <digest>`**, the `digest` of the dry run the person saw, built with the same `<flags>`. A `plan-changed` refusal means show the dry run again and ask again.
- **A refusal is shown verbatim, then you stop.** `dirty-files`, `record-uncommitted` and `pipeline-unfinished` name their own fix for the person to run.
- **Praxion's own checkout is the plugin source.** The tool refuses a plain removal there; only `here-only` goes on, and only for this clone's hooks.
- **Show the tool's own text verbatim**; branch on its `--json`. One renderer means one wording.
- **One confirmation, before anything is written.** Never run `git commit` or `git add`: the removal is left as a change to review, by the tool and by you.
- **Read `$ARGUMENTS`, not an `arguments:` map.** Declaring one stops the harness from passing the input at all.
- **Without `AskUserQuestion`**, show the question and stop: removal is never taken by default.

## 1. Show the removal

Run `praxion-project remove <flags> --dry-run` and show it verbatim: what goes, what stays because the person edited it, and what the removal leaves for them to delete. Run it again with `--json` for the `digest` and for `record`.

A failure is shown verbatim and stops here. When the tool says there is nothing to remove, say so and stop.

## 2. Say what happens to the record

Read `record.state` from the JSON and say it plainly:

| State | Say |
| --- | --- |
| `archived` | `.ai-state/` goes from the working tree and stays in git commit <`record.commit`>. Bring it back with <`record.restore`>, verbatim. |
| `purged` | `.ai-state/` is deleted for good; git history did not hold every file. Name them from the dry run. |
| `kept-local-only` | The record is untouched; only this clone's hooks and links go. |
| `none` | There is no record to keep. |

## 3. Confirm and remove

Confirm once: `Remove Praxion from <name>? Files you edited stay. <what step 2 said> Nothing is committed.` Options: `Remove`, `Cancel`. Stop on Cancel; nothing has been written.

Remove with the same flags: `praxion-project remove <flags> --expect <digest> --yes --json`. Read the outcome from the JSON, not from your own reading of the tree. A non-zero exit is shown verbatim and stops here.

## 4. Report

Show the tool's `Done` line and its list of what is left for the person, each with the command that deletes it. Run none of them. Print this last, with the slots filled from the tool's JSON:

```
Praxion is removed from <name> · nothing committed — review with: git status
  Record     <where it went, and the restore command when archived>
  Kept       <n> of yours kept
Next
  1. Commit the removal: /praxion:co
  2. Set it up again any time: /praxion:onboard-project
```

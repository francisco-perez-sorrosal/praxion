---
name: upgrade-project
description: "Bring this project up to the Praxion you have installed, after a plugin update: show what would change, ask about each file you edited, then apply."
argument-hint: "[check | yes]"
allowed-tools: ["Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/praxion-project *)", "Bash(gh api repos/francisco-perez-sorrosal/praxion/commits/main *)", Read, AskUserQuestion]
disable-model-invocation: true
---

# Upgrade this project to the installed Praxion

This skill is the judgment layer over `praxion-project`. The tool compares the project with the contract of the installed plugin, plans every change and writes it; this skill asks, for each file the person edited and each place their own file holds, what to do with it, then hands the answers back.

Invocation arguments: $ARGUMENTS

Read the arguments from that line. `check` shows the state and the plan and stops, writing nothing. `yes` takes every default (every edited file and held place stays as it is, no capability is added) and asks nothing. Empty means ask. Run the tool as `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/praxion-project`; below it is written `praxion-project`.

## Gotchas

- **The tool is the only writer of contract surfaces.** Never write, edit or delete a hook, ignore line, settings entry, ledger or instruction-file block yourself, and never describe one by hand. Name surfaces by the ids `status --json` returns.
- **An edited surface or a held place is never replaced unasked.** Praxion's copy goes in only where the person chose `Take Praxion's`; the tool leaves every other such file as it is and says so.
- **Apply only with `--expect <digest>`**, the `digest` of the plan the person saw, built with the same `--take`, `--keep` and `--with` flags as the apply. A `plan-changed` refusal means plan again, show it again and confirm again.
- **Nothing is added that the person did not choose.** A capability Praxion gained since the project's version is named, never turned on unless the person says yes.
- **Read `$ARGUMENTS`, not an `arguments:` map.** Declaring one stops the harness from passing the input at all.
- **Show the tool's own text verbatim**; branch on its `--json`. One renderer means one wording.
- **One confirmation, before anything is written.** Nothing is ever committed or staged, by the tool or by you.
- **A refusal is shown verbatim.** Ask only when it has a judgment answer: `dirty-files` becomes "Continue with uncommitted edits in <files>? Praxion's changes would share one diff with yours." (`Stop so I can commit first`, `Continue`), and Continue adds `--allow-dirty`. Anything else stops.
- **Without `AskUserQuestion`**, show each question, take its default and still stop before the apply, unless `yes` was given.

## 1. Read the state

Run `praxion-project status --json`. When `status` fails with `not-a-repo`, or `project.kind` is `plugin-source` (Praxion's own checkout), show the tool's message and stop. Otherwise branch on `verdict`:

| Verdict | Do |
| --- | --- |
| `not-set-up`, `incomplete`, `local-missing` | Say `Praxion is not fully set up here; /praxion:onboard-project sets it up, then come back.` and stop |
| `ahead` | Show the tool's text, which names the plugin update, and stop |
| `unchecked` | Show each surface's `reason` and stop |
| `current` | Say `<name> is already current (contract <current>). Nothing to upgrade.`, then go to 5 |
| `behind`, `decision-pending` | Go to 2 |

## 2. Plan

Run `praxion-project plan --json`, show the tool's text form of the plan, and keep its `digest`. The project keeps the mode, placement and capabilities it was set up with; nothing in the plan changes them. With `check`, stop here.

## 3. Decide each edited surface and each held place

For every surface `status --json` returns with `decision` `pending`, ask in one `AskUserQuestion` form where possible. That is a `modified` surface (the person edited Praxion's copy) or a `foreign` one (a held place: the person's own file sits where Praxion writes one). Name it by its `label` and `path`, and say which of the two it is:

- `Show the difference`: run `praxion-project plan --diff <id>`, show it verbatim, then ask this question again without this option.
- `Keep yours`: collect `--keep <id>`. Praxion stops asking until its own copy of that surface changes again.
- `Take Praxion's`: collect `--take <id>`. The person's text is replaced.
- `Decide later`: collect nothing. The surface stays pending and is asked about again next time. This is the default.

When `plan --json` carries `new_capabilities`, name each one with its `summary` and the contract version in `since`, and ask which to add (none by default). Collect `--with <id>` for each yes.

Plan again with every collected flag, `praxion-project plan <flags> --json`, and show the tool's text form, so the person sees the plan their answers produce. Keep the new `digest`.

## 4. Confirm and apply

Confirm once: `Apply this plan to <name>? It adds <n> and updates <n> files, replaces <n> of yours. Nothing is committed.` Options: `Apply`, `Cancel`. Stop on Cancel; nothing has been written. Without a change in the plan, skip the confirmation and the apply.

Apply with the same flags: `praxion-project apply <flags> --expect <digest> --json`. Read the outcome from the JSON, not from your own reading of the tree. A non-zero exit is shown verbatim and stops here.

## 5. Report

When `gh` is available, compare the hub commit the project's CI files pin with the hub's current one. Take the pin from the `uses:` line of the surface in `status --json` whose `capability` is `ci` (Read its `path`), and the current one from `gh api repos/francisco-perez-sorrosal/praxion/commits/main --jq .sha`. A failure, or an answer that is not 40 hexadecimal characters, skips this note without a word. When they differ, say `The hub has a newer commit than this project pins. A Praxion release adopts it; nothing to do here.` The tool never reaches the network, and you change nothing.

Print this last, with the slots filled from the tool's JSON:

```
<name> is on contract <current>
  Changes     <n> added, <n> updated<, n replaced at your choice> · nothing committed — review with: git status
  Kept        <n> of yours kept<, n undecided: /praxion:upgrade-project asks again>
Next
  1. Commit the upgrade: /praxion:co
  2. Any time: praxion-project status
```

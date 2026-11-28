# Capability guide: what to offer, and how Praxion sits beside what is there

Read when the questions of [SKILL.md](../SKILL.md) reach the capability list, the placement choice or a project that already has hooks or instruction files. Everything here describes choices; the tool decides what each one writes.

## Preselecting capabilities

The preselection is `answers.capabilities` from `plan --json`: the tool's own derivation from this repository when `answers_source` is `defaults`, the project's recorded answers otherwise. Check exactly those boxes. Do not recompute them from this page, and do not drop `core`, which is always on and not offered.

Label each option with what you saw that makes it a fit, in a few words (`quality: Python and a test suite found`). A box the plan leaves unchecked gets the reason it is not a default only when the person asks.

| Id | What the person gets |
| --- | --- |
| `observability` | Session and agent activity recorded locally, so cost and behavior can be reviewed later |
| `arch` | An architecture baseline of the code as built, kept current by later feature work |
| `quality` | Linter, formatter, type-check, editor and commit-time configuration for the detected stacks |
| `tests` | A parallel test runner setup, acceptance and end-to-end test folders, and test workflows |
| `ci` | Automatic fixing of failed CI runs, cross-model review of pull requests and a label taxonomy |
| `aac` | Architecture as code: diagrams generated from a model, with fitness tests guarding the boundaries |
| `ml` | Experiment tracking, a GPU budget and checkpoint hygiene for training code |
| `obsidian` | The project's documents readable as an Obsidian vault, with link-safety settings |
| `codex` | Praxion's guidance for the Codex assistant, set up by that assistant's own installer; the tool reports it and hands the install over |
| `cursor` | Praxion's rules and skills for the Cursor editor, set up the same way by its own installer |

`ci` is the one capability with steps the tool cannot take for the person; see the last section.

## Placement

Ask only for an existing repository never set up, never for a new project; it is chosen once. `in-repo` commits Praxion's records with the project, so the team shares them. `sidecar` keeps them in a private repository mounted into the checkout, so nothing Praxion-related is committed to the team's repository. Sidecar refuses hackathon mode and `ci`; when the person picks either with sidecar, show the tool's refusal and ask again.

## Beside what is already there

Before the plan is confirmed, name each id in `detected.foreign` and say how Praxion sits beside it. The plan's `Chain with yours` rows and `Not Praxion's — untouched` rows are the exact list; this table is the explanation.

| Detected | How Praxion sits beside it |
| --- | --- |
| `husky` | Your hook keeps running first, byte for byte; Praxion's runs after it in the hooks directory git uses. Your husky files are never edited |
| `lefthook` | The same: your hook runs first and your configuration is never edited |
| `pre-commit-framework` | Your configuration is never edited; where a hook of yours holds a slot Praxion needs, yours runs first and comes back on removal |
| `core.hooksPath` | Praxion installs into the directory that setting names, because that is where git looks, and chains any hook already there. Hooks in a tracked directory show as modified files |
| `agents-md` | Praxion's setup never writes that file and its blocks go to the Claude instruction file; only the `codex` capability compiles one, through its own installer, and only when chosen |
| `claude-md` | Your text stays as written; Praxion adds its blocks around it. The plan row names the file they go to |
| `claude-settings` | Praxion adds its own permission entries; your other entries and keys stay |

A file of yours at a path Praxion would write (an editor or linter configuration, say) is left alone and listed as untouched. Never offer `--take` during onboarding.

## After an apply that adds `ci`

The tool prints none of this, so tell the person, and run none of it for them:

- `gh secret set CLAUDE_CODE_OAUTH_TOKEN`: the automatic fixer authenticates with it; without it the fixer step does nothing.
- `gh secret set CURSOR_API_KEY`, only when the plan added the cross-model review caller: the reviewer authenticates with it.
- The allowlist: when the organization restricts Actions to an allowlist, its owner must add the hub's reusable workflow. The `uses:` line of the installed fixer caller names it with the pinned commit; that line is the entry to add.

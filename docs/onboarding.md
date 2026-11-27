---
diataxis: how-to
audience: developer
---

# Project Onboarding

One command, `praxion-project`, sets Praxion up in a project, keeps it current and removes it. Seven verbs cover the lifecycle. The skills `/onboard-project`, `/upgrade-project` and `/offboard-project` ask the questions only a person can answer, show the plan, and then call the command. Nothing is committed or staged: review what changed with `git status`.

Flags and exit codes: `praxion-project --help`. The surface inventory of a project: `praxion-project status --json`.

## Contents

- [The verbs](#the-verbs)
- [What a setup writes](#what-a-setup-writes)
- [Journeys](#journeys)
- [The answers](#the-answers)
- [Placement](#placement)
- [Hackathon → full promotion](#hackathon--full-promotion)
- [Hook chaining](#hook-chaining)
- [Troubleshooting](#troubleshooting)
- [Limits](#limits)
- [Decisions](#decisions)

## The verbs

| Verb | What it does | Writes files |
|---|---|---|
| `init <dir>` | Creates a project in `<dir>` (absent or empty) and sets Praxion up in it | yes |
| `status` | Reports each Praxion surface as current, missing, out of date or changed by you. Exits `0` when current | no |
| `plan` | Shows what `apply` would change, with a `digest` for `apply --expect` | no |
| `apply` | Brings the project to the current contract. Adds and updates only what Praxion installed and you have not changed | yes |
| `upgrade` | `apply` for a project already set up. Keeps its answers. `--all` covers every registered project that is behind | yes |
| `remove` | Removes Praxion's machinery and archives `.ai-state/` to git history | yes |
| `list` | Lists the projects registered on this machine and their state. `--behind` shows those a plugin update would change | no (`--scan` registers projects) |

`plan` and `apply` read the same plan. `apply --expect <digest>` refuses when the project no longer matches the plan you reviewed. `status --json` names each surface by an `id`; `plan --diff`, `upgrade --take` and `upgrade --keep` take those ids.

Re-running `apply` on a current project changes nothing.

## What a setup writes

| Lands on disk | Why |
|---|---|
| `.gitignore` AI-assistants block | Excludes `.ai-work/`, lock files, `.env*` and `.claude/settings.local.json` from version control |
| `.ai-state/` skeleton (decisions, tech-debt ledger, calibration log, consult ledgers) | Persistent project intelligence the agent pipeline reads and writes |
| `.gitattributes` and the `merge.observations-jsonl.driver` git config entry | Structural JSONL merge for `.ai-state/observations.jsonl` |
| Git hooks: `pre-commit`, `post-merge`, `post-commit`, `post-checkout`, `post-rewrite` | The id-citation gate, and the finalize chain ([Hook chaining](#hook-chaining)) |
| `.claude/settings.json` toggles and `permissions.allow` baseline | Observability opt-in or out; the grant that keeps subagent writes to `.ai-work/` from stalling on a prompt |
| The canonical `CLAUDE.md` blocks and Project Essentials | The always-loaded context that makes sessions Praxion-aware |
| The capabilities you chose | Opt-in surfaces; see [The answers](#the-answers) |

Nothing is committed or staged. Review with `git status`, then commit yourself.

## Journeys

### A new project

```bash
praxion-project init ~/dev/my-app --brief "A CLI that syncs dotfiles"
```

`init` creates the repository and applies the setup in one run. `--brief` says what the project is for and seeds the new `CLAUDE.md`.

In a session, run `/onboard-project` in an empty directory. The skill asks the mode, the purpose, the placement and the capabilities, shows the plan, applies it with `init`, then writes the project description the tool does not write.

### An existing repository

```bash
praxion-project status        # what is there now
praxion-project plan         # what apply would change
praxion-project apply        # do it
```

Add a capability with `--with`, for example `praxion-project plan --with aac`, and review the plan before you apply it.

When the working tree has uncommitted edits, `apply` refuses with `dirty-files` (exit `3`) and changes nothing. Commit first, or pass `--allow-dirty` to put Praxion's changes in the same diff as yours.

In a session, `/onboard-project` asks the same questions, shows the plan and applies it after one confirmation.

### A project set up by an earlier Praxion

```bash
praxion-project list --behind     # registered projects a plugin update would change
praxion-project plan              # what upgrade would change
praxion-project upgrade           # apply it, keeping the answers
```

A file you edited is never replaced without your say-so. For each one:

- `plan --diff <id>` shows your copy against Praxion's.
- `upgrade --keep <id>` keeps yours and stops asking until Praxion's copy changes again.
- `upgrade --take <id>` replaces yours with Praxion's.

A surface you do not decide stays pending and is asked about again next time. A capability the release added is named by `plan` and added only with `upgrade --with <id>`.

`upgrade --all` upgrades every registered project that is behind. A project that needs a decision is skipped, and the command exits `1`; run `upgrade` in that project.

In a session, `/upgrade-project` asks about each edited file, then applies after one confirmation. `/upgrade-project check` shows the state and the plan and writes nothing.

### A fresh clone of a managed repository

```bash
praxion-project apply --local-only
```

This installs the clone's own hooks, git config and links. No committed file changes. Praxion reports at session start when a clone lacks them.

### Removing Praxion from a project

```bash
praxion-project remove --dry-run   # what goes, and what stays
praxion-project remove             # confirm at the prompt; --yes without a terminal
```

- Files you edited stay.
- `.ai-state/` is archived to git history. Bring it back with `praxion-project apply --restore-record`.
- `--local-only` removes only this clone's hooks, git config and links.
- `--purge` also deletes what git does not hold: an uncommitted `.ai-state/`, the project files Praxion created that you have not changed, and the sidecar repository. Use it only when that is intended.

In a session, `/offboard-project` shows the dry run, says what becomes of the record, and asks once. Its arguments are `here-only` (local only) and `purge`.

### Removing Praxion from the machine

Remove each project first. `praxion-project list` shows the ones still registered. Then use the entry that matches how Praxion was installed:

- **Clone install:** `./install.sh --uninstall` from the Praxion checkout.
- **Marketplace install:** `/praxion-complete-uninstall` checks the symlinks Praxion created and prints the exact `install.sh` command for you to run in your terminal. Run `claude plugin uninstall praxion` to remove the plugin itself.

## The answers

`init`, `plan` and `apply` take the answers. `upgrade` takes `--with`, `--without` and the surface options, and keeps the answers the project was set up with.

| Answer | Values | Meaning |
|---|---|---|
| `--mode` | `full` (default), `hackathon` | `full` on a hackathon project promotes it |
| `--profile` | `minimal`, `standard` (default), `all` | A named capability preset |
| `--with`, `--without` | capability ids | Adds or removes one capability. Core is always on |
| `--placement` | `in-repo` (default), `sidecar` | Where `.ai-state/` lives. First setup only |
| `--shadow`, `--share <relpath>` | paths | Sidecar placement paths |
| `--brief` | text | What the project is for; seeds a new `CLAUDE.md` |

Capability ids: `observability`, `arch`, `quality`, `tests`, `ci`, `aac`, `ml`, `obsidian`. What each one installs is in the [capability guide](../skills/onboard-project/references/capability-guide.md).

## Placement

By default, `.ai-state/` is committed in your project repository — the normal case, and the only one on a repo you own outright. On a team repo you do not own alone, that same commit history broadcasts every ADR, tech-debt row, and pipeline artifact to every co-owner. **Placement** answers where Praxion's state lives without changing the path contract agents read and write: `.ai-state/DESIGN.md` still resolves, `CLAUDE.local.md` still loads, only *what owns the git history behind that path* moves.

`--placement sidecar` moves state ownership to a separate, per-operator git repository — the **sidecar** — while the project repo sees, at most, a plain doc you chose to share. `--placement in-repo` (the default) is unchanged from every example above this section.

### The state mount

Sidecar state is projected into each checkout as a real directory, not a plain symlink:

```
<checkout>/.praxion-state/                 REAL dir; git worktree of the sidecar, branch per checkout
    .ai-state/                             tracked in the sidecar
    CLAUDE.local.md                        tracked in the sidecar
    settings.local.json                    tracked in the sidecar
    .git                                   FILE: "gitdir: <sidecar>/.git/worktrees/<name>"
<checkout>/.ai-state                    -> .praxion-state/.ai-state           (relative)
<checkout>/CLAUDE.local.md              -> .praxion-state/CLAUDE.local.md     (relative)
<checkout>/.claude/settings.local.json  -> ../.praxion-state/settings.local.json (relative)
```

**Why a mount, not a plain symlink.** Claude Code's worktree isolation refuses a `Write`/`Edit` on any lexically-in-worktree path whose `realpath` escapes the worktree — a symlink from inside a linked pipeline worktree straight out to `~/.praxion/sidecars/...` is refused mid-step, not at session start, with a harness message that points at a copy that does not exist. The mount avoids the refusal structurally: `<checkout>/.praxion-state` is a `git worktree` of the sidecar **materialised inside the checkout**, so every shadow symlink resolves to a realpath still under the checkout. This is the **in-checkout realpath invariant** — for every path Praxion asks an agent to write, `realpath(path)` stays inside the checkout the session is running in — and it holds uniformly for the main checkout and for every linked worktree, with no discriminator between them. Native worktree isolation's containment check and the dashboard's `project-root.ts` containment check both stay correct **without modification**, because the paths they see never leave the checkout to begin with.

The cost is a branch per checkout — the sidecar carries `main` for the main checkout and `wt/<name>` per linked worktree — and a merge step to bring a worktree's state home. That merge is a **convergence step**, not an ordering rule you must remember: three independent, idempotent channels can perform it (see [State convergence and merge-back](#state-convergence-and-merge-back) below), so skipping the explicit path costs latency, never correctness.

### Onboarding with `--placement sidecar`

**Mode rule.** `--placement sidecar` is legal only with mode `existing` — a `Sidecar` onboarding plan carries no mode field at all; it is structurally `existing`. `new` scaffolds a repo you just created and own; `hackathon` is a deliberately minimal, throwaway footprint; `promote` (hackathon → full) has no meaning without the in-repo hackathon artifacts sidecar placement would hide. Any other combination fails fast at exit `2`, naming the legal one:

```console
$ onboard-project --placement sidecar --mode new; echo "exit=$?"
Usage error: --placement sidecar is legal only when the resolved mode is existing (got: new). Onboard the project first with a plain run, then re-run with --placement sidecar.
exit=2
```

**`--shadow` / `--share`** move a path between the sidecar (shadowed — symlinked, excluded, never committed in the project) and the project (shared — a real tracked file). The allowlist and defaults:

| Path | Default | Opt-out |
|---|---|---|
| `.ai-state/` | shadow | — (a sidecar without it is not a sidecar) |
| `CLAUDE.local.md`, `.claude/settings.local.json` | shadow | — |
| `CLAUDE.md` — repo already has one | untouched (Praxion blocks go to `CLAUDE.local.md` instead) | — (never touched, by construction) |
| `CLAUDE.md` — repo has none | shadow | `--share CLAUDE.md` |
| `docs/architecture.md` | share (a plain doc; cites ADRs by **id text**, never by `.ai-state/` path — verify on your own project with `grep -c '\.ai-state/' docs/architecture.md`, which should report `0`) | `--shadow docs/architecture.md` |
| `architecture/`, `fitness/` (AaC tier) | shadow, when the tier is selected | `--share architecture` |
| `program.md` (ML tier) | shadow, when the tier is selected | `--share program.md` |

Before any write, the confirmation block names the exact split:

```
Praxion onboarding · plugin 0.27.1

  Directory   /Users/me/work/billing
  Placement   sidecar

  Project intelligence will live OUTSIDE this repository, in
    ~/.praxion/sidecars/github.com--acme--billing

  Shadowed — symlinked in, excluded via .git/info/exclude, never committed here:
    .ai-state/                        the whole pipeline + decision record
    CLAUDE.local.md                   your Praxion instructions (loads last, wins)
    .claude/settings.local.json       your local Claude Code settings

  Shared — committed in this repository, visible to the team:
    docs/architecture.md              a plain architecture doc; cites ADRs by id
                                      text, never by .ai-state/ path

  Unavailable under sidecar placement:
    ci                                CI workflows are GitHub-visible by construction

  Your teammates see no Praxion files. Only the sidecar autocommits; commits in
  this repository stay yours.

Proceed? [y/N]
```

Verify the "no Praxion files" claim on your own sidecar-placed project — `git
ls-files` lists only what you shared (`docs/architecture.md` here, nothing
under `.ai-state/` or the shadowed local files):

```console
$ git ls-files
app.py
docs/architecture.md
```

**The three `CLAUDE.md` cases**, decided once at `init` and immutable except through an explicit migration:

| Case | Precondition | Praxion block target | `CLAUDE.md` on disk |
|---|---|---|---|
| `untouched` | project already has a tracked `CLAUDE.md` | `CLAUDE.local.md` (shadowed) | untouched, tracked, byte-unchanged — verify with `git diff --stat -- CLAUDE.md` (empty) after `/refresh-claude-blocks --apply` |
| `shadow` (default) | no `CLAUDE.md` exists | `CLAUDE.md` (shadowed) | symlink into the sidecar, excluded |
| `share` | no `CLAUDE.md`, `--share CLAUDE.md` passed | `CLAUDE.md` | real file, tracked, committed |

**Capability × placement.** Every `core` surface redirects into the sidecar (`.gitignore` → `.git/info/exclude`, `.gitattributes` + merge driver → the sidecar's own, `.claude/settings.json` → the shadowed `settings.local.json`). Beyond `core`:

| Class | Capabilities | Behavior |
|---|---|---|
| **local** | `core`, `observability`, `arch` (with `docs/architecture.md` shared by default), `aac`, `ml` | Every tracked artifact redirects into the sidecar; the project repo sees nothing new (or, for `arch`, exactly the one shared doc) |
| **share-gated** | `quality`, `obsidian`, `tests` | These write ordinary tracked hygiene files (`.editorconfig`, `.pre-commit-config.yaml`, `.obsidian/app.json` pins, the pytest runner block, `tests/declared-deps.toml`). Never silent: the operator sees the exact file list and confirms, or declines and proposes them to the team as a normal PR. `tests`' two workflows are dropped, as `aac`'s `architecture.yml` is |
| **unavailable** | `ci` | `.github/workflows/*` and friends are GitHub-visible by construction — there is no invisible variant. Refused with a one-line reason naming the local hook chain as the closest equivalent |

**What `git status` shows afterwards.** Nothing — and that is the point:

```console
$ git status --porcelain
$ git add -A
$ git add .ai-state/x
fatal: adding files failed
```

The last command fails loudly (`... is beyond a symbolic link`) rather than silently leaking a shadowed file into a commit.

### `praxion-sidecar`

```
praxion-sidecar <command> [options]

  init         Create the sidecar for this project, move state into it, link it back
  link         (Re)project the sidecar into this checkout — the idempotent repair verb
  status       Where project intelligence lives, and whether it is clean       [--json]
  doctor       Health checks with per-row verdicts and one-line fixes          [--json]
  commit       Commit the sidecar's working tree (called by the finalize chain + Stop hook)
  merge-back   Merge one worktree's state branch back, or converge them all
  publish      Move sidecar state into the project repo, history preserved
  absorb       Move committed project state out into the sidecar
  remote       Show or set the sidecar's git remote (trust-boundary gated)
```

One example per verb. `status` and `doctor` below reproduce a **real run**
against a healthy sidecar-placed project — not hand-written; field set, row
order and the closing summary line are copied verbatim from
`praxion-sidecar status`/`doctor` output, with only the project name and
absolute paths normalized to this doc's running `billing` example. Each
checkout carries its own branch, so a healthy `status` names no
cross-checkout sharing claim:

```console
$ praxion-sidecar status
  Placement   sidecar
  Project     /Users/me/work/billing  (origin https://github.com/acme/billing)
  Checkout    /Users/me/work/billing  (main checkout, 1 of 1)
  Sidecar     ~/.praxion/sidecars/github.com--acme--billing
              branch main · clean · 4 commits unpushed
  Autocommit  on-finalize-and-stop
  Remote      none  (push: never)

  Shadowed    .ai-state                              linked
              CLAUDE.md                              linked
              CLAUDE.local.md                        linked
              .claude/settings.local.json            linked
  Shared      docs/architecture.md                   committed in the project repo
  Untouched   —

              Healthy.

$ praxion-sidecar doctor
praxion-sidecar doctor · github.com--acme--billing
PASS  exclude-block  Praxion entries current in .git/info/exclude
PASS  shadow:.ai-state  .ai-state -> sidecar
PASS  shadow:CLAUDE.md  CLAUDE.md -> sidecar
PASS  shadow:CLAUDE.local.md  CLAUDE.local.md -> sidecar
PASS  shadow:.claude/settings.local.json  .claude/settings.local.json -> sidecar
PASS  shared:docs/architecture.md  docs/architecture.md committed in the project repo
PASS  hooks-path  core.hooksPath resolves cleanly; every hook slot can fire
PASS  sidecar-repo  clean, no unusual backlog
PASS  remote-policy  no remote configured
PASS  manifest-roots  roots: this checkout is recorded in the manifest

0 failed · 0 warnings · 10 passed.
Healthy.

$ praxion-sidecar init --share docs/architecture.md
$ praxion-sidecar link
Linked 2 surface(s) into /Users/me/work/billing/.claude/worktrees/auth-flow.
$ praxion-sidecar commit
Committed 3 file(s) to the sidecar (a1b2c3d) — chore(state): session 0e2bf758.
$ praxion-sidecar merge-back --auto
$ praxion-sidecar publish   # sidecar -> project repo, history preserved, --yes or TTY-confirmed
$ praxion-sidecar absorb    # project repo -> sidecar
$ praxion-sidecar remote git@github.com:acme/billing-praxion.git --push on-autocommit
```

`doctor`'s per-row verdicts read the same when something is wrong — illustrative,
not captured:

```console
PASS  exclude-block         6 Praxion entries in .git/info/exclude
FAIL  shadow:CLAUDE.md      a real file occupies the slot, not a symlink
      why   a `git pull` brought a committed CLAUDE.md into a shadowed slot
      fix   mv CLAUDE.md CLAUDE.md.team && praxion-sidecar link
WARN  sidecar-repo          3 files uncommitted in the sidecar
      fix   praxion-sidecar commit
1 failed · 1 warning · 6 passed.
```

**Exit codes.**

| Exit | Meaning |
|---|---|
| `0` | success, healthy, or nothing to do |
| `1` | actionable: `doctor` found drift, `--dry-run` found pending work, or an automatic `merge-back --auto` aborted a conflict |
| `2` | usage error |
| `3` | refused on safety grounds (the message always names the exact fix) |
| `4` | environment: not a git repo, no manifest, sidecar unreadable, git failed |

**When it refuses (exit 3, unless noted).** A real directory occupies the `.ai-state` slot at `init`. `.ai-state` symlinks to a *different* sidecar. `--shadow .claude` (Claude Code refuses a worktree when `.claude/` itself is a symlink — shadow the settings file instead). `remote` targets a host that differs from the project origin's host, without `--allow-foreign-host`. `--placement sidecar` in `hackathon`/`promote` mode. `publish`/`absorb` with a dirty project working tree. `init` when the sidecar root already belongs to a different origin. Usage errors (`2`) cover a `--shadow` path off the allowlist and a confirmation prompt with no TTY and no `--yes`.

### State convergence and merge-back

Each checkout — main and every linked worktree — carries its own sidecar branch (`main`, `wt/<name>`). A worktree's writes need to reach the base branch before ADR promotion sees its drafts.

**Positive evidence, not memory.** A branch is judged **eligible** to merge back only when its recorded project branch is provably merged — an ancestor test, or (for squash merges) a squashed-branch patch-identity test. A deleted project branch, a removed worktree, or a missing mapping is **not** evidence of a merge; each leaves the branch `UnmergedIneligible` with its own named reason. Nothing is ever dropped on absent evidence.

**Three idempotent channels**, none of them mandatory:

1. The project's own `post-merge` finalize chain — converges **before** draft promotion, so a manual `git merge` or a GitHub-merge-then-`git pull` promotes drafts in the same run.
2. SessionStart self-heal (`praxion-sidecar link`) — covers `git reset --hard origin/main`, which fires no hook at all.
3. `/merge-worktree` step 4.5, explicit (`praxion-sidecar merge-back --from wt/<name>`) — **preferred, not required**: earliest visibility, and the only form allowed to leave conflict markers for you to resolve, because an operator is present.

**On conflict.** An automatic channel (1 or 2) **aborts** the merge and exits `1`, naming the branch — the mount is never left mid-merge. Only the explicit verb (`merge-back --from`) may leave markers; it prints both the resolve and the abort commands.

**`doctor`'s convergence rows**, each with its exact fix:

| Id | Level | Condition | Fix |
|---|---|---|---|
| `state-unmerged` | WARN | a branch has unmerged commits and no positive evidence of a merge | `praxion-sidecar merge-back --from wt/<name>` |
| `state-eligible` | WARN | eligible but not yet converged | `praxion-sidecar link` |
| `mount-orphaned` | WARN | a sidecar worktree entry with no project checkout behind it | `praxion-sidecar link --prune` |
| `mount-conflict` | FAIL | a mount is left mid-merge | resolve then commit in the mount, or abort the merge in the mount |

A **new** linked worktree starts with no mount of its own; `post-checkout` materialises one on `git worktree add`, and the SessionStart heal is the backstop for any creation path that skips hooks.

### Autocommit and remotes

| Policy | Meaning |
|---|---|
| `autocommit: on-finalize-and-stop` (default) | The sidecar commits on the finalize chain and on the `Stop` hook |
| `autocommit: on-finalize` | Finalize-triggered commits only |
| `autocommit: manual` | Nothing autocommits; run `praxion-sidecar commit` yourself |

**No remote by default.** `praxion-sidecar remote` prints "No remote configured. Push policy: never." until you set one. Setting a remote on a host that differs from the project origin's is refused (`--allow-foreign-host` overrides it deliberately) — on a work machine, project intelligence must not leave the boundary the code already lives in.

**The project repo never autocommits.** The one exception, and the only commit `praxion-sidecar` ever makes in the *project* repository, is `publish`'s single history-preserving import merge — operator-confirmed, never automatic.

> [!WARNING]
> With no remote configured (the default), the sidecar's history exists only on the machine that created it. A lost or wiped laptop loses the project intelligence with it. Backing up the sidecar — a remote, a periodic copy, whatever fits your setup — is an **operator responsibility**; Praxion does not solve it for you.

### Reversibility

Nothing here is a one-way door. `publish` moves sidecar state into the project repo with history preserved; `absorb` moves it back out. `PRAXION_DISABLE_SIDECAR_BANNER=1` and `PRAXION_DISABLE_SIDECAR_AUTOCOMMIT=1` opt out of the SessionStart banner and the autocommit hook respectively. `praxion-sidecar link --prune` removes a stale mount entry after a worktree is gone.

### Troubleshooting sidecar placement

| Symptom | Cause | Fix |
|---|---|---|
| `doctor` reports `shadow:<path>` as `dangling` or `missing` | The symlink target moved or was never created in this checkout | `praxion-sidecar link` |
| `doctor` reports `shadow:<path>` as `blocked`/`foreign` | A real file or directory occupies a shadowed slot (e.g. `git pull` brought in a tracked `CLAUDE.md`) | move it aside, then `praxion-sidecar link` |
| `mount-conflict` FAIL | A mount was left mid-merge by the explicit `merge-back --from` | resolve then commit in the mount, or abort the merge in the mount — never a "rule was violated," an operator may legitimately be mid-resolution |
| Project directory moved or was re-cloned | `.ai-state` (or the mount) now points at a stale sidecar path | `rm .ai-state && praxion-sidecar link` — plain `link` also repairs the sidecar's own reverse pointer automatically when the mount is intact but stale; if `.praxion-state/` itself is a foreign mount (a worktree of a different sidecar), `link` refuses — move it aside, then re-run `link` |
| A worktree's `.ai-state` looks empty right after creation | `NotYetLinked` — the mount has not materialised yet | `post-checkout` or the next SessionStart heals it; run `praxion-sidecar link` to force it now |
| `praxion-sidecar` hooks silently do nothing on an older Python | The consumer hooks require **Python ≥3.9** | upgrade the interpreter git invokes hooks with |
| `Refusing to write … it is a symbolic link` on `CLAUDE.local.md` or `.claude/settings.local.json` | Claude Code's `Write`/`Edit` refuse a **file-level** symlink target even when its realpath is inside the checkout | edit the file at its mount path instead — `.praxion-state/<name>` (`.ai-state/` is a directory shadow and needs no such care) |

---

## Hackathon → full promotion

Hackathon mode installs the core surfaces only: no capability is offered, and sidecar placement is refused.

```bash
praxion-project init url-shortener-poc --mode hackathon --brief "Link shortener proof of concept"
```

Promote the project when it becomes a real one:

```bash
praxion-project apply --mode full
```

Promotion removes the hackathon files, and keeps and reports any you changed. It then installs what a full setup would select for this repository. In a session, `/onboard-project promote` does the same after one confirmation.

## Hook chaining

Praxion writes the git hooks through `praxion-project apply`, and `apply --local-only` for a clone. Before it writes, it observes the repository's hook configuration and installs the shape that composes with what it finds, rather than displacing it.

- **`core.hooksPath` points at a directory Praxion does not own** (husky's `.husky/_`, lefthook's `.lefthook/`): a Praxion wrapper directory is created in the git common directory, the observed value is recorded as the delegate, and `core.hooksPath` is re-pointed at the wrapper. No tracked file is touched.
- **A hook slot holds a script Praxion did not write** (the `pre-commit` framework's `.git/hooks/pre-commit`): the script is preserved as `<name>.pre-praxion` and runs first.
- **Exit codes.** A non-zero exit from a preserved `pre-commit` hook aborts the commit, and Praxion's gates do not run. The `post-*` hooks report a non-zero exit on stderr and continue, always exiting `0`: a hook cannot abort a git operation that has already completed.
- **`core.hooksPath` set to a value that is not a directory.** Praxion refuses to install or heal, warns once with the observed value, and changes nothing.

The finalize chain runs from `post-merge`, `post-commit`, `post-checkout` and `post-rewrite`. It promotes ADRs, dedupes tech debt, merges each worktree's observation log in at a merge (the merge-in), and covers merges finished by a commit or a rebase (`git pull --rebase` included). It warns on a squash merge; squash merges are left to `/merge-worktree`.

**Self-heal.** A package manager's `prepare` script (husky on `npm install`, lefthook on `install`) can re-point `core.hooksPath` away from the wrapper. The `SessionStart` hook `hooks/heal_hook_chain.py` restores the chain and prints one line when it does. Opt out with `PRAXION_DISABLE_HOOK_CHAIN_HEAL=1`.

**Diagnosing and repairing.** `praxion-project status` names the hook surfaces that are missing or changed. `praxion-project apply --local-only` reinstalls them. `praxion-project remove --local-only` takes this clone's hooks and git config back out.

## Troubleshooting

Exit codes come from `praxion-project --help`:

| Exit | Meaning | What to do |
|---|---|---|
| `1` | Actionable: `status` found work, `plan` has changes, `list --behind` listed a project, or `upgrade --all` skipped one | Run `apply` or `upgrade` in that project |
| `2` | Usage error | Check the flags with `praxion-project --help` |
| `3` | Refused on safety grounds; nothing changed | Follow the message. `dirty-files`: commit first, or pass `--allow-dirty`. `plan-changed`: run `plan` again and confirm the new digest |
| `4` | Environment: not a git repository, git missing, or a Praxion file unreadable | Run it inside a repository, install git, or make the file readable |

## Limits

- The skills run in Claude Code. `praxion-project` needs only Python 3 and its standard library, and runs from any shell.
- `praxion-project` never commits and never stages.
- Sidecar placement is chosen at first setup, and the tool refuses it together with hackathon mode.

## Decisions

The contract and the verbs are recorded in [`DECISIONS_INDEX.md`](../.ai-state/decisions/DECISIONS_INDEX.md). Search it for "onboard" or "lifecycle".

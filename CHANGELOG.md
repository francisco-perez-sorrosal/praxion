## v0.72.0 (2026-12-05)

### Feat

- Read the primary checkout's and every worktree's transcripts in one call (`--include-worktrees`)
- Report each directory guide's cost on touch from `measure_token_budget.py`

### Fix

- Drop the dangling colon in NotListed reason
- Print the diff base in handoff commands

### Refactor

- Take the parser and the read step out of context_baseline main
- Move the T02 helpers of `measure_token_budget.py` into `scripts/_token_budget_t02.py`
- Move the catalogue to `scripts/README.md` and put the guidance and index in the guide

## v0.71.0 (2026-12-02)

### Feat

- Keep a durable record of every unattended restore in the calibration entry
- Let the session-start hook-chain heal defer, silently, while a checkout holds an active reference
- Record a background agent's disturbance on SubagentStop so the next commit refuses
- Compare on a foreground out-of-loop agent's return through a PostToolUse Agent|Task hook
- Refuse a shell commit after a disturbance through a fourth blocking commit-gate entry
- Carry the restore notice into the driver's envelope as a warning
- Log and tell every restore, and stop a second disturbance for a root cause
- Restore a first disturbance of Praxion's own writes unattended and go on
- Compare again before every driver commit and prove the end-to-end scenarios
- Compare before the gate on every driven return and stop with environment-disturbed
- Take the reference at the driver's first call when the pipeline has none
- Teach the pure stop decision and its rendering the cause environment-disturbed
- Add the driver's adapter to the shared-state library for the first-call reference and the two check points
- Add the shared-state command with its verbs and the catalog row
- Restore Praxion's own writes byte-exact and verify the restore
- Keep the pipeline's reference, byte copies and event log in a locked store
- Read the machine into a snapshot, failing closed on anything it cannot read
- Render the disturbance report: a short form for hooks and a full form for the stored file
- Define the append-only event log and the disturbance lifecycle as a fold over it
- Decide which changes are Praxion's own and when a restore may run unattended
- Define the shared-state entry, snapshot and change types and the comparison
- Expose the bytes the hook writer would write for each slot, without writing
- Add the opt-out census, its root-pocket guard and the declared dependency it needs
- Register the plugin in the eval and chronograph pockets with a canary each
- Register the plugin in the root conftest, add the canary fixture and the root canary
- Add the two opt-out markers, their one reason check and the run summary of opted-out tests
- Put read-only refusing stand-ins for the host tools first on every test's search path
- Give each test its own home, per-user locations and git configuration through the process environment
- Add the weekly `shipped-templates` job, sized from the measured run, and record the built component
- Run the check on live registries and fix what it shows
- The command: load, render, run, report, clean up
- Write the run's shell: install each reader at its latest release and run it
- Write the pure core of the run: outcomes, versions, deprecations, the canary's verdict
- Render each stack through onboarding itself, in a project outside the checkout
- Complete the inventory and fail the suite when it falls behind
- Enter the contract's templates and the remaining architecture-as-code templates
- Hold the inventory to what onboarding writes, and enter the files whose readers are run or pinned
- Write the run side of the inventory: invocations, stand-in projects, the canary
- Define the inventory's typed model and its parser

### Fix

- Leave the runner's interpreter pin out of the developer shell
- Install a project-scope plugin in the named project
- Refuse a not-recorded mark on an always-read link
- Read the target's bytes behind every watched Claude link
- Write `target_recorded` on every stored link and read a reference stored before it by the legacy rule
- Add the typed `TargetNotRecorded` link value and compare it by target alone
- Tolerate an exited group in the hand-path kill
- Take UV only when it names an executable file
- State the lazy-fixture limit and prove the restore
- Reach a module's scoped fixtures with its home opt-out through a module-scoped fixture in the plugin
- Pin the run's real uv as UV in the floor and state where it comes from
- Load the test environment in the root conftest by path, so a stray installed tests package cannot break it
- Let the commit gate pass when its own code cannot load
- Leave an accepted entry out of a later disturbance's short report
- Close the judge over every surface and refuse a disabled hook
- Fix or opt out the tests the environment broke, as Step 10 lists them
- Keep the job token from the shipped-template job
- Type the command's runner by the protocol it serves
- Scrub the tools' environment as the renders' is
- Replace the deprecated `recommended` in the shipped Biome configuration
- Type the CI capability's seeded files
- Correct the three shipped baselines at their source and move the contract version
- Name the inventory parser's commands key once

### Refactor

- Give the step-loop commit trailer one source
- Split the router from the ordinary step's recorder in the record path
- Move the commit phase of the record path into its own module
- Scrub the kernel sandbox through the shared leaf
- Scrub the hook replay through the shared leaf
- Move the scrub list and XDG names into one leaf and import it from the two existing helpers

## v0.70.0 (2026-11-28)

### Feat

- Remove the Codex and Cursor surfaces a project removal finds
- Share the install backups and back up the Desktop config
- Uninstall the Cursor and Claude Desktop targets and the project-level Codex and Cursor surfaces
- Dispatch the complete uninstall to the one sequence
- Point the marketplace uninstall at the same sequence and pair it with the install
- Sweep the retired terminal command's link on a relink
- Leave the home as it was: `--yes`, `--purge`, `HOME` and the run-time inventory
- Remove the plugin last and stop, naming the part, when an earlier part failed
- List registered projects and remove only this machine's machinery from each
- Filter the machine uninstall by ownership and ask separately for shared tools
- Back up every file the machine install replaces
- Scrub the last retired names and pin shipped-prose hygiene
- Delete the block-refresh skill, the demonstration and the phase prose
- Restore the AaC workflow namespace repair on upgrade
- Add the labels block reader the retirement left out
- Delete the retired terminal command, its placement helper, the pins reconciler and the block-refresh script
- Add `/offboard-project`
- Rewrite `/upgrade-project` as the per-surface decision loop
- Thin `/onboard-project` to the judgment layer
- Land the block edits, the contract version, the block history and the embedding deletion together
- Migrate the remaining tests that cite onboarding reference files
- Migrate the third group of onboarding command tests off skill prose
- Migrate the second group of onboarding command tests off skill prose
- Migrate the first group of onboarding command tests off skill prose
- Migrate the consumer-layout harness from skill prose to the contract module
- Print the one user line and the one model line that name the fix
- Register the gated session-start check and its no-output paths
- Return every entry state to where it started after a removal
- Bring back a removed record from git history on a later setup
- List what a removal leaves for the person to decide
- Archive the record to git history, guard the unfinished pipeline and the dirty files
- Remove the hooks and git settings and restore a replaced hook byte-identical
- Remove the committed surfaces Praxion added and keep what is the user's
- Upgrade every registered project in one command
- Add `list`, `--behind` and `--scan`
- Keep the machine's registry of managed projects and register on setup
- Pin the entry points an older project's hooks call
- Fail the suite when a contract literal is copied outside its home
- Check Praxion's committed surfaces in CI on every push
- Set up Praxion's own checkout through `praxion-project apply --local-only`
- Make `praxion-claude-dev` load the checkout it starts in
- Add the hand-off to another checkout's own command
- Run the checkout's own copy of the command when started inside another Praxion checkout
- Add the plugin-source profile and manage Praxion's own checkout
- Delegate sidecar placement to `praxion-sidecar`
- Keep hackathon mode through every verb and promote it to full
- Declare the Codex and Cursor project rows as `External` installers
- Declare the `obsidian` and `observability` capability rows
- Declare the `ml` capability rows
- Declare the `aac` capability rows
- Declare the `ci` capability rows with the hub SHA pinned in the contract
- Declare the `quality` capability rows
- Add `init` for a brand-new project
- Declare the `tests` capability rows
- Upgrade a past-release project to equal a fresh setup
- Migrate a v1 stamp or a v0 record by evidence
- Generate the contract history from the release tags
- Add the `arch` capability and keep its commit check on every re-run
- Give a fresh clone only its local machinery
- Add `upgrade`, the ahead refusal and the per-surface keep
- Adopt existing repositories: pre-existing hooks keep running beside Praxion's
- Adopt existing repositories: every file the user owns survives byte-for-byte
- Wire `apply` into the CLI with the default answers named
- Apply the local-machinery actions through the hook writer
- Apply the committed-file actions of a plan atomically
- Make the hook writer take the full block list and install the shim
- Add the `praxion-project` entry with `status` and `plan`
- Compose the pre-commit hook whole from the answers
- Render the tool's text and JSON from a plan or a report
- Build the deterministic `Plan`: actions, ordering, refusals and the digest
- Classify each surface into its state: the baseline-first rule per policy
- Gather the repository once into an immutable `ProjectSnapshot`
- Assemble the contract: aggregate, profiles, digest and the version-bump invariant
- Declare the `CLAUDE.md` managed-block rows from the canonical blocks
- Declare the local machinery rows and the runtime `praxion-run` shim
- Declare the core file surfaces: record skeleton, gitignore, attributes and settings rows
- Move the core file templates out of skill prose into `claude/project-contract/templates/`
- Define the v2 stamp: parse, render, evolution and the ahead check
- Define `Answers` with the mode x placement legality matrix and the capability vocabulary
- Define the surface values: `SurfaceSpec`, its policy sum type and `SurfaceState`

### Fix

- Keep the empty observation-log templates
- Report lifecycle refusals and prompts on the right streams
- Tidy the installer and the uninstall's reports
- Remove the record's own logs, and keep unsaved mount edits
- Hold a project short of current while a place stays undecided
- List the registered projects before the uninstall asks
- Ask only what the onboarding record does not answer
- Count a place held by the person's file as a pending decision
- Keep an edited AGENTS.md on a Codex uninstall
- Refuse an uninstall whose home or config path holds a separator
- Keep the labels file's final newline on a refresh
- Plan a hook slot the way the writer repairs it
- Drop a removed test from the declared dependencies
- Exempt the seeded metrics stub from the HTML gate
- Shadow program.md and accept repeated choices
- Exclude a directory shadow without a trailing slash
- Read an unreadable coverage encoding as no floor
- Strip a template's maintainer header before installing it
- Narrow the wrapper slot path before reading its chain
- Keep the hook heal working on a damaged history
- Reuse an imported git runner in its own tests
- Make the hook shim name every refusal it can reach
- Allow the hook shim and its test the pre-rename plugin key
- Allow the core contract rows to name the retired log attribute
- Read a legacy stamp's unknown version as not recorded
- Allow the stamp reader test's pre-rename plugin id
- Treat the frozen past-release fixtures as history
- Allow the commit-gate test's pre-rename registry key
- Match the calibration skeleton to the ledger schema
- Grant subagent writes to .ai-work with an Edit rule
- Name the cause and fix of every commit-gate refusal
- Read report retention as no squash
- Cite fitness contracts in a field 2.16 accepts

### Refactor

- Split the lifecycle modules past the size ceilings
- Extract the uninstall functions from `install_claude.sh` into `lib/uninstall.sh`
- Split hook composition out of `scripts/install_git_hooks.py` into `scripts/_hook_composition.py`
- Extract the exit-code contract from the sidecar CLI into `scripts/_exit_contract.py`

## v0.69.0 (2026-11-25)

### Feat

- Add `--json-report PATH` to the audit's command line
- Make the tracer record the reads of a `copytree` of the repository root
- Make the tracer record the reads of a checkout copy listed by `git ls-files`
- Teach the judge the `copy` channel and the copy note

### Fix

- Exit 2 when the verdict report cannot be written
- Make the verdict's directory before the audit
- Re-size the root pocket's gate bound
- Close the reads the first local audit pass named
- List the gate's imports in an isolated interpreter
- Refuse a report path that is a directory up front
- Say why the copy note set nothing aside
- Look up the working directory only for a git listing
- Close the whole-repository scanners by entries scoped to what each scans
- Close the state, fixture and doc remainders by reader-sized entries
- Close the agent, skill and script remainders by reader-sized entries
- Close every hook module by a reader-sized entry
- Close every rule file by a reader-sized entry
- Close the committed adherence results by a reader-sized entry
- Close the eval project file and the kernel adoption ledger by reader-sized entries

### Refactor

- Name each audited event's handler once

## v0.68.0 (2026-11-22)

### Feat

- Name the waiting pockets in status and in every stop, state the checkpoint in the step-loop skill and document it
- Leave a widened pocket for the checkpoint at the gate of a step with a check
- Run each waiting pocket's whole suite once at the checkpoint and answer complete, checkpoint-red or gate-running
- Add the pure representation of the waiting pockets and the checkpoint action

### Fix

- Mark a string that names a path in another tree
- Stop a silent session at its timeout
- Keep an in-time result and skip malformed events
- Append a checkpoint block without touching the one above

### Refactor

- State the adherence results layout once
- Name the scope run's result and its flag
- Share the pocket-run helpers with the checkpoint

## v0.67.0 (2026-11-21)

### Feat

- Retire the working-directory notice hook

### Fix

- Read repo-wide inputs once per resolver call
- Run the audit-gated liveness scenarios apart from the rest
- Name the project, not the worktree, in the doc manifest
- Size every limit and the audit's bound from the measured readings
- Close, continue and reindex find a paired run in its own directory
- Give the paired axis its own default results directory
- Name a refused spawn in the startup instrument's withheld reason
- Make a dry run state the smallest run cap that admits every planned session
- Remove the liveness jobs from the scheduled health workflow and its invariant test
- Add the liveness workflow's own invariant test
- Create the liveness workflow with its four jobs and placeholder limits
- Add the scenario record that reports each scenario's duration and the free disk
- Make the selection probe and the CLI hold the audit to its declared bound
- Declare the selection audit's own bound and read it from one place
- Read the pack transports and an assignment before a shell
- Run the mutation sensor on mutmut 3.8.1
- Recover from several outstanding requests by repairing WIP
- Read every option spelling a transport accepts
- Close the driver's small review remarks
- Read a commit a git option configures or runs
- Name Praxion's review skill qualified
- Say when a JavaScript pocket installs first

### Refactor

- Read the paired results directory into the output help
- Type the adherence axes as axes

## v0.66.0 (2026-11-18)

### Feat

- Tell the agent where a Bash call left the session, with a shell hook that costs nothing when silent

### Fix

- **test**: Read a frozen fixture's root the same way on every machine
- Judge a commit that for-each-repo or difftool runs
- Close the second verification pass's two code findings
- Tell the agent of a move made by a Bash call that fails, and close the verifier's findings
- Make the commit gate's first test linear and close the two hooks' review remarks
- Close the review remarks that needed a probe first
- Close the step loop's review remarks on five of its repairs
- Refuse a plan whose Check cannot collect before its first request spends an attempt
- **test**: Build fixture repositories with git's background work off
- Skip the commit gate's checkers for a command that is not a commit, deciding in shell where it can
- Hold an OS lock for a `record` call's whole run so a second record and the Stop guard can see it
- Stop under a cause of its own when a plan field cannot be read
- Print every command with the location options the caller gave and tell the relay to give the base once
- Copy a return's `Follow-ups:` line into the follow-up record when the driver records the return
- **test**: Read the validator's listing of what a file provides as no finding
- Say in the rendered implement and revise prompts that the driver runs the derived scope and the agent its Check
- Read a review file's current round above its superseded-record heading
- Match a red node in the pocket's own repository-relative form and retire the two Read-only workarounds
- Make a withdrawal issue nothing and let the plan be amended while no request is out
- Cut a result block's `Command:` line at 200 characters and keep the whole command in a file

### Refactor

- Move the ownership rule into one module and make a node entry own a node without withholding its file

## v0.65.1 (2026-11-16)

### Perf

- Deliver the refactoring skill at spawn, not preloaded

## v0.65.0 (2026-11-15)

### Feat

- Name the run's arms in the report's legend and verdict sentences
- Report a paired run in its own arms' names, and say why an arm was not shown
- Close, list and refuse to continue a paired run
- Run the paired move through the loop: the setup's axis, the kernel owed to both arms, the run's axis in its file, the earlier-run listing kept per axis
- Grade a pool session on the default checks, the role's end-state checklist and the skill's arrival
- Decide the delivery proof from the proof spawn's own transcript
- Build the two arms of the paired move as plugin copies, each shown in its preload state at no cost
- Grade a pool session from the change since its starting commit, with its task's own mode
- Stage a pool task's scratch repository without its answer key, as the new axis's staging
- Plan and dry-run the paired move from the refactoring pool
- The refactoring-delivery axis and its two arms as values
- Grade the test-engineer's refactoring end state: the second template's data
- Grade the test-engineer's refactoring end state: the checks and the first template's data
- Grade the implementer's refactoring end state: the second template's data
- Grade the implementer's refactoring end state: the grader and the first template's data
- Test-engineer refactoring pool: two pre-refactor templates
- Implementer refactoring pool, outside the default pool
- The reversible move tool, applied to copies only
- Wire the delivery into the emitter and turn the spawn scenarios green
- Decide and deliver, failing open and never silently
- Read the skill's body, bounded
- Render the block, the failure notice and the arrival matcher
- Read a definition's preload state
- Resolve a step-loop pointer to its step heading
- Classify a delegation by its own words
- Add the `skill_delivery` observation event class

### Fix

- A results file that names an unknown axis is refused when it is read
- Say what the marker does in words true in both states
- A session's own broken tests fail the item; only a run that could not judge them is an error
- The paired run's evidence: a damaged record proves nothing, a test run that could not run is not a failed item
- The move tool's follow-ups: never half-moved, a true drift message, tests that cannot go empty
- The delivery hook's follow-ups: a pointer line with trailing space, the failure report's edges, tests that write to the real log
- The paired run refuses in its own words, names the option it declines, and blocks only its own axis
- Keep the probe's check id in the registered script
- Snapshot the newest journal entries at compaction
- Restore the stamp gate's texts a split shortened
- Report a replayed review's verdict from its file
- Keep a stop a stop when HANDOFF.md is not the composer's
- Tell a plan-field stop to correct the plan line
- List a step's own files first in a marked stop
- Keep the newest attempts in a cut prompt slot
- Keep bracketed words in a commit subject
- Stop fitness tests claiming the name tests
- drop the retired rule from the delivery order
- warn when a packaged skill is not portable
- Log the id-citation gate fire in the judged repo
- Snapshot the newest test results at compaction
- Check a realign's from key against the row's own
- Stop the step-loop driver on a change type it cannot read
- Type the first commit the step-loop driver keeps for a step
- Read the conventional change type a plan declares for a step

### Refactor

- The launch, the arm copies and the proof read the run's record
- The axis run record, with the default axis's behaviour in every field, and the plan routed through it
- Positions and patched paths as values: the arm build, the pairing and the launch order read them
- Move the dry-run printer out of the eval's command line
- Move the arm copies, their record and their proof out of the session loop
- Give the prompt-rewrite emitter a trailing-segment slot
- Lift the marker grammar into the delivery module
- Move the probe's rendering to a sibling module
- Import the ledger record for annotations only
- split the Codex frontmatter reader
- Split the stamp gate's record-anchor checks out

## v0.64.0 (2026-11-14)

### Feat

- Cap routing-check spend, bill subscription
- Warn when a memory index write passes its budget
- Explain a clean-tree run and a wrong-command finding
- Warn when a memory index passes its budget
- Record the decision-record gates' verdicts
- Print each launch's managed-only switches in a dry run
- Name the checkout of each left-out agent

### Fix

- Finalize a batch under its planned names
- Let the prior-art principle stand alone
- Scope the small-debt sentence to a task
- Let the verifier accept a follow-up as a disposition
- Add Balanced Coupling to the Codex baseline
- Keep commit-gate stdout, hint and verdict whole
- Show commit-gate findings and the way out
- Say how a blocked stop and a refused record clear
- Treat a draft's re_affirms as pending finalize
- Make the interrupt test independent of launcher
- Accept a bare directory in goal --protect
- Name the counter ahead of its clipped error
- Refuse a transcript directory with no session
- Resolve a skill's own scripts in the GL05 scan
- Anchor quoted rule links to the rule's directory
- Share one git-listed source scan
- Type the kernel hook's slot argument
- Read the plugin registry the same way twice
- Pick the render slot by resolved paths
- Stop a watchdog whose launcher is gone
- Word a commit refusal by where git failed
- Harden the loop's restore and iteration patch
- Keep a bracketed hook command whole in a refusal
- Match --amend as a command token in the trigger reader
- Split the tail read on newlines only
- Skip log-health checks as unreachable on a failed listing
- Size P10's last append from the last physical line
- Read the iteration ledger from every checkout
- Keep an escaped pipe that ends a table cell
- never present stale coverage as current
- list cost-report checkouts through git
- Follow this version from an older cached link
- Report instructions behind in install --check
- Spare a person's own entries when linking scripts
- Scope spawns by the session start directory
- Read omitClaudeMd comments as YAML does
- Rank decisions by the session's real work
- Remove eval run trees with unreadable parts
- Derive the clone installer's identity defaults

### Refactor

- Split the kernel generator's tests by subject
- Read open follow-ups through their reader
- Delete the unused Tabs and chrome barrel
- Drop the unread sentinel digest timestamp
- Share one sentinel grading rule
- Split the pty runner's main into seams
- Split the ADR reference classifier
- Drop the unused read_run_files
- Split the supersession reciprocity check
- Drop the unused acceptance-design mode
- move cost dataclasses below the report module

## v0.63.0 (2026-11-12)

### Feat

- Start the likec4 MCP server only where it has a model

### Fix

- Let the Stop guard pass while a gate run is live
- Read a claim marker before a WIP step's id
- Review a step's work committed outside the loop
- Budget a marked step's whole review cycle
- Keep the instructions step past a failed cleanup
- Harden the hand-path skills' registry fallback
- Resolve the installed version in the hand-path skills
- Let the hand path finish the instructions
- Keep every hook script off the PATH
- Let a default fill a key left as its placeholder
- Keep test runs off the tracked specs index

### Perf

- Trim the four longest agent descriptions

## v0.62.0 (2026-11-11)

### Feat

- Name a hook interpreter below the floor

## v0.61.0 (2026-11-11)

### Feat

- Teach acceptance design the history and reuse rules
- Collect the suite at depth 1 before a merge

## v0.60.0 (2026-11-10)

### Feat

- Deliver the spawn split to plugin roles
- Generate the spawn split beside the kernels

### Fix

- Freeze the audience split's damaged-file list
- Refuse a non-UTF-8 manifest in the shed count
- Read rule files with newline translation everywhere
- Ask the judge for its verdict strictly
- Name a judge reply cut off at its cap
- Read a refusal with an unrefused twin as the role's

## v0.59.0 (2026-11-09)

### Feat

- Switch the systems-architect to its kernel
- Switch the test-engineer to its kernel

### Fix

- Load the budget's scope module without touching sys.path
- Ask the judge for its findings before its verdict
- Read a refusal another program reports as its own
- Match the assessment name anywhere in its title

## v0.58.2 (2026-11-07)

### Fix

- Make two prescribed scripts executable

## v0.58.1 (2026-11-06)

### Fix

- Complete a marketplace install on its real layout
- State which subagents start without CLAUDE.md
- Judge rule links against the manifest in --check

## v0.58.0 (2026-11-06)

### Feat

- Measure the budget a directory's session loads
- Deliver the four procedures to managed projects
- Link only every-project rules at install
- Switch the implementer to its kernel

### Fix

- Describe the managed delivery as built
- Leave the frozen gating fixtures out of BC05
- Keep confined kits' git off the hidden home
- Approve shell commands the kit sandbox confines

## v0.57.0 (2026-11-03)

### Feat

- Warn on a shell placeholder in a skill body
- Judge with Haiku 5.5
- Check confined kits' settings before a run

### Fix

- Read a driver request's routing from its tier field
- Correct two routing descriptions the verifier flagged

## v0.56.0 (2026-11-01)

### Feat

- Restate the routing directive to its floor contract
- Gate model-routing parity with agent models

### Fix

- Keep a half-filled section open in C5's finished reading
- Make the verifier's two scripts runnable by name
- Drop the directive's redundant kill-switch clause
- Hold a step's Check to its pocket's bound
- Carry the project on kernel_injected rows

## v0.55.0 (2026-10-31)

### Feat

- Give the git kit the traps its rule targets
- Route move continuations and record planned tasks

### Fix

- Narrow the gate's default-branch and key reading
- Drop the resident's unread Codex key
- Close two decision-record gate edges
- Drop staging by name from git move checks
- Count a no-commit floor session apart
- Accept the session token file as the credential
- Build move arms from what git lists
- Withdraw the eval-praxion prune trigger

### Refactor

- Export the lazy-load origin from the record reader
- Share the kernel and rule-line helpers of the arm build

## v0.54.0 (2026-10-27)

### Feat

- Select the root tests that drive a pocket

### Fix

- Record a spawn's checkout from the log it lands in
- Signal the gate run's group in a form dash accepts
- Hold the selection audit to the root suite's bound
- Install the Bash sandbox before the sentinel

## v0.53.0 (2026-10-23)

### Feat

- Reap background work; admit outer-loop allowlists
- Judge cited runs from gathered evidence
- Let a record call outlast its gate's runs
- Gate each pocket's run and keep its evidence
- Add the step-loop pocket-run module
- Refuse a passing run that left the convention unscored
- Judge cited runs from their results files
- Read a cited run's results files in the gate
- Hold a stop while an ended agent's return is unrecorded
- Find step-loop requests whose agent ended unrecorded
- Let the startup probe bill a subscription
- Make the implementer eligible to be switched
- Resolve every cited run through the run index
- Refuse changing eligibility beside a flip
- Pin the eligible roles in a gate-owned module
- Report liveness unknown over a lost segment
- Accept omitClaudeMd only as a literal true
- Write a digest-checked adherence run index
- Count a continued run as one run
- Refuse a continuation that measures elsewhere
- Continue a stopped run without repaying its finished pairs
- Decide continuation refusals and the pre-commitment
- Report the model each session resolved to
- Score the forced-stop check only on a role that ran out of turns
- Size every allowance by the run's own discordance
- State each mechanical allowance beside the margin
- Seed each task's arm launch order

### Fix

- Hold goal steps to the marked-return rule
- Carry a red check's failures to the next attempt
- Close the allowlist class against production riders
- Say what to do on gate-running
- Guard the gate's detached runs and evidence
- Keep the probe's not-held reason a literal type
- Tie stop-guard holds to their own task and checkout
- Pass the invocation to status_object's callers
- Keep a continued run on its first fixture page
- Run the kernel gate on deletion-only commits
- Run the kernel gate on every input it reads
- Refuse an unreadable parent ledger as input
- Let a budget-stopped session break the stop streak
- Name transcript directories as the harness does
- Read inline-array rule paths in the Codex bridge
- Link only the manifest's symlink rules
- One canonical stop line in five more definitions

### Refactor

- Break the adherence checks import cycle
- Split the ledger checks and liveness out of the kernel gate

## v0.52.1 (2026-10-16)

### Fix

- Find a non-ASCII project path under a C locale

## v0.52.0 (2026-10-16)

### Feat

- Let a trial close as held
- Let adherence sessions bill a subscription token
- Switch the researcher to its kernel
- The flip record cites the kernel deliveries a verdict relies on
- A project convention in the pilot fixtures and the role check that reads it
- The adherence eval's kernel_missing error kind and kernel evidence
- Register the kernel hook slots and create the adoption ledger
- The kernel spawn hook, unregistered
- Embed each role's kernel in its Codex wrapper
- Manifest checker invariants I6 to I9 and the kernel liveness check
- Manifest checker invariants I1 to I5 and the kernel-manifest commit gate
- First generated commit: regenerate the 17 definitions from the kernel generator
- Commit the first generated kernels and register the core as a BC05 consumer
- Author the kernel texts under claude/kernels/src
- Record the role's return with each measured session
- Move the role rows, document checks and output forms into their own modules (step 14)
- Split the ADR and process check constructors into their own modules (step 13)
- Check agent routing before any description change
- Count the always-loaded budget on the current-generation tokenizer
- Measure the real-token startup payload per session and agent

### Fix

- Never report a spawn made while a role was held
- Name a role's transcript directory as the harness does
- Read kernel delivery from the spawned role's transcript
- Name a numeric ledger key and state the fence-container limit
- Close the spawn hook re-review warnings
- Harden the spawn hook's project-file delivery
- One canonical stop line across the core and every pilot definition
- Revise the manifest checker after its light review
- Charge a lost session its budget; match the calibration file fully
- C2 counts the lines that carry text; C4 catches more verbs and wrappers
- Ship the cartographer's roadmap overlay as a template
- Pass the role through to the per-role allowance lookup (step 17)
- Narrow every Bash grant and template the ecosystem overlay (step 15 revision)

### Refactor

- Expose the tree-digest helpers of materialize for the arm build (step 8)

## v0.51.0 (2026-10-12)

### Feat

- Gate memory-index writes to short pointers
- Give every agent the Praxion process core
- Name the tokenizer behind every budget reading

### Fix

- Keep unstaged changes out of the commit gate
- List the transactions architect as an ADR author
- Track the renamed path-scoped rules section

### Refactor

- Treat rules/CLAUDE.md as a directory guide

## v0.50.0 (2026-10-11)

### Feat

- Excuse a retired model element only when an accepted decision names it
- Stop the step loop on a glob in a step's Files
- Refresh the opt-in hackathon block where a project carries it

### Fix

- Phrase the test trigger case as an action request
- Let the token ratchet be checked without recording a sample
- Declare the gate-liveness rule paths as an inline array
- Reject a skill name with a trailing newline
- Resolve a reference page's own title as a cataloged heading

## v0.49.1 (2026-10-11)

### Fix

- Allow .ai-work edits with the rule the harness honours

## v0.49.0 (2026-10-11)

All 44 slash workflows (`/praxion:co`, `/praxion:test`, `/praxion:release`, ...) now ship as skills under `skills/<name>/SKILL.md`, invoked by the same names and behaving as before; the `commands/` directory, the `commands` plugin key, the `command-crafting` skill and the Cursor and Codex command exporters are gone. Four argument fixes ride along (first positional argument in `create-simple-python-prj` and `document-api`, the dashboard's project root and launcher reach, literal dollar amounts in `eval-praxion`). Upgrading: update the marketplace and the plugin and restart; Cursor and Codex users re-run `install.sh cursor` / `install.sh codex`, which sweep the stale command exports earlier releases wrote and leave the user's own files alone.

### Feat

- **ratchet**: Honour a dated operator suspension of the byte ratchet

### Fix

- **install**: Sweep every workflow export a release ever wrote
- **install**: Delete only the Cursor exports earlier releases wrote
- **install**: Sweep only the 44 workflow exports earlier releases wrote
- Clear the retired-directory residuals the sweep named
- **gates**: Accept Mermaid and D2 sources in the AaC golden-rule gate
- **step-loop**: Take back an agent whose session exited before it returned
- **step-loop**: Read a vitest pocket's summary in the record gate

## v0.48.1 (2026-10-10)

### Fix

- **diagrams**: Point the off-pin d2 hint at the release tarball install

## v0.48.0 (2026-10-10)

### Feat

- **diagrams**: Draw the forward-flow views without the pipeline frame
- **diagrams**: Complete the sixteen-view set with loop detail and layout-aware emission
- **diagrams**: Author the restyled view set and tighten the legend (partial)
- **onboarding**: Add the idempotent diagram-kit installer
- **diagrams**: Switch the hook and the CI drift gate to the regeneration command
- **onboarding**: Ship the LikeC4 style kit, example model and regeneration CI template
- **diagrams**: Add the numeric review checks and the --check summary
- **diagrams**: Add the structural review checks to the regeneration command
- **diagrams**: Wire the regeneration command's toolchain edge and modes
- **diagrams**: Add the regeneration command's pure core
- **skills**: Add the style canon and LikeC4 authoring recipes to likec4-diagramming
- **skills**: Merge likec4-querying into the likec4-diagramming skill

### Fix

- **aac**: Recognise the src/ plus rendered/ layout in the golden-rule gate
- **dashboard**: Order architecture renders by their declared views
- **ci**: Install d2 from its pinned release tarball with a checksum
- **diagrams**: Read both toolchain pins from the command in the test kit
- **diagrams**: Read element names outside the title and legend
- **docs**: Embed the System Context view the kit renders
- **diagrams**: Stage renders from the work tree's top under a git hook
- **diagrams**: Refuse an off-pin toolchain under --staged

### Refactor

- **tests**: Split the regeneration core tests by subject
- **diagrams**: Split the regeneration command into a CLI over tokens and core modules
- **diagrams**: Split the model specification and record categories and read edges

## v0.47.0 (2026-10-10)

### Feat

- Run light reviews inside the step loop
- Report loop agents as iterations in the spawn counter

### Fix

- Count an agent's distinct requests in one place

### Refactor

- Move the mutation-line grammar into its own leaf module

## v0.46.0 (2026-10-08)

### Feat

- **pipeline**: Make record enforce the cap and stop the loop for a human or the budget
- **pipeline**: Make record gate an ended attempt on ground truth and commit it
- **pipeline**: Land the step-loop command with next and status
- **pipeline**: Add the step-loop driver's file and transcript adapters
- **pipeline**: Add the step-loop driver's git and command adapters
- **handoff**: Let the composer take the driver's next action
- **hooks**: Add the shared reader of a subagent's own transcript
- **pipeline**: Add the step-loop state, part two: reviews, budget, precedence
- **pipeline**: Add the step-loop state, part one: series, selection, done-ness
- **pipeline**: Add the step-loop driver's pure render module
- **pipeline**: Add the step-loop driver's pure gate module
- **pipeline**: Parse a plan step into a typed record
- **reconciler**: Read an outstanding attempt as in-flight
- **pipeline**: Let the Attempts line and the ledger carry a request id
- **instrument**: Count implementer cap-outs per agent type in the context baseline
- **pipeline**: State the attempt cap once and give the implementer its Check consumer clause
- **agents**: Pin the fill-as-you-check sentence across the three report agents
- **planning**: Author the Check field and the attempt line in the plan and WIP templates
- **registry**: Register the iteration ledger and guard the inventory tree against drift
- **ledger**: Add the iteration ledger library and CLI
- **pipeline**: Teach every reader of the verdict vocabulary the attempts-exhausted verdict
- **reconciler**: Judge each step from its declared check and attempt count
- **reconciler**: Decide a step from its declared check first, then apply the attempt cap
- **reconciler**: Parse a step's attempt count and name the attempt cap
- **reconciler**: Parse and evaluate a plan step's Check line
- **planning**: Bound the Fix Cycle and in-place verifier rework rounds
- **planning**: Size plan steps to one agent window, not a file count

### Fix

- **pipeline**: Keep a non-step heading out of a step's verdict and take the runner down on SIGTERM
- **pipeline**: Resolve the handoff's fork point nearest HEAD and pass the driver's base ref
- **pipeline**: Close the record pipeline's light-review findings
- **pipeline**: Harden the step-loop git and command adapters
- **pipeline**: Make the gate module fail closed on inconsistent pytest output
- **reconciler**: Route an unreadable ledger record to a human
- **test-scope**: Split a pocket's selection into collision-free invocations
- **reconciler**: Emit one JSON shape and report unnamed attempt lines on stderr
- **reconciler**: Surface an attempts line that names no step and route it to a human
- **pipeline**: Close the verifier's findings on the step-loop data structures
- **agents**: Stop the implementer at a committable state, never a commit

### Refactor

- **reconciler**: Move the Files: reader into a plan-step module
- **reconciler**: Extract the verdict state machine into _step_verdict

## v0.45.0 (2026-10-04)

### Feat

- **hooks**: Install post-rewrite wherever the finalize hooks install
- **hooks**: Run merge-in after commit-finished merges and rebases
- **scripts**: Add a named skip for an unresolvable merge-in revision
- **sentinel**: add the log-health check family P09 to P14
- **observation-log**: count spawns across every checkout and order verdicts by recorded time
- **observation-log**: merge worktree logs from /merge-worktree and the post-merge chain
- **observation-log**: Read every archive in the recovery reader and the cost collector
- **observation-log**: add checkout listing and worktree-log merge-in copy path
- **observation-log**: Shift numbered archives at rotation and add a batched append
- **observation-log**: Define the retention policy and the reader's archive discovery
- **dashboard**: Compose the Overview at the root and carry live signals in the sidebar
- **dashboard**: Stamp data-as-of on the reference surfaces and drop orphaned CSS
- **dashboard**: chrome with light-dark tokens, theme toggle and grouped sidebar
- **dashboard**: Present quality-eval history and digest on the Evals surface
- **dashboard**: Lead the Sentinel surface with a grade-first digest
- **dashboard**: Group workshops by recency with age and progress
- **dashboard**: Lay the digest foundation for the Overview

### Fix

- **tests**: Cover the rewrite entry point and name the reflog limit
- **observation-log**: Name unreadable worktree logs, bound archive discovery, resolve the mode key by key
- **observation-log**: Apply the merge-in re-review
- **observation-log**: copy only the worktrees a merge brings in and degrade unreadable ones
- **dashboard**: Resolve td-323, the sidebar's sentinel read is light
- **dashboard**: Stamp sentinel runs from the filename, pin the test zone
- **dashboard**: Label sentinel reports in local time; refresh the dashboard rule and guide
- **dashboard**: stamp reports by file time, local day labels, consistent sentinel digest, cheap sidebar reads
- **dashboard**: Make the popover phrasing content and expose tile tones

### Refactor

- **dashboard**: Share one tone pill, fix heading wrappers and layering
- **dashboard**: Give digest cards real headings and fix the tone cascade

## v0.44.0 (2026-10-03)

### Feat

- Select only direct readers of state data
- Add the traced selection audit probe
- Add the spawn-count liveness probe
- Add the observation-hook liveness probe
- Add the mutation-sensor liveness probe
- Commit the read tracer for the selection audit
- Resolve test scope per path in one run
- Block a tagged step that has no mutation reading
- Add the gate-liveness verdict contract and CLI
- Let footprint commands declare where runs vary
- **agents**: Point architect and planner at footprints
- **agents**: Grade footprint criteria in the verifier
- Register the measurement log and footprint registry
- **state**: Add Praxion's footprint registry
- Judge footprint criteria from the diff and log
- Add the footprint-criteria grammar contract
- **planning**: Pin shared contracts before parallel lanes
- **agents**: Write report skeletons first, marked [PARTIAL]

### Fix

- Keep code fences and spaceless step headings out of the boundary
- Keep promote_learnings fires when a payload has no cwd
- End a step's mutation-tag scan at its own section
- Record promote_learnings fires in the judged project
- Print each liveness verdict's notes
- Close the selection audit's fail-open edges
- Keep the liveness command off users' PATH
- Fail the selection audit on a collection error
- Tighten footprint command identity and inactivity
- **agents**: Gate the whole footprint phase on evidence
- Close the contract's silent-drop gaps
- **agents**: Link the planner to the spawn-budget source

### Refactor

- Own the Mutation line grammar in _step_schema
- Split the footprint contract by cohesion

## v0.43.0 (2026-10-01)

### Feat

- Record each spawn's agent id and task slug
- Mark new agent_start rows for slug attribution
- **scripts**: Add measure_selection_size.py

### Fix

- **agents**: Define the acceptance designer's context inputs
- Declare the reads five tests made unselected
- Hold the verdict for unattributed agents' resumes
- Keep spawn slugs on one line and rows on odd input
- Count spawns by the pipeline that launched them
- Resolve no log for a missing or relative cwd
- Route every log writer through locate()
- Record session rows from any checkout subdirectory
- Drop project addopts in mutation-sensor runs
- Stop the event slug at trailing punctuation

### Refactor

- Read the task slug in one shared place

## v0.42.1 (2026-10-01)

### Fix

- Let a basename pattern select only test holders
- Match slash-less wildcard literals by basename
- Stop the task-brief slug at trailing punctuation
- Widen vitest/jest pockets on a deleted module
- Guard empty placement arrays for bash 3.2

## v0.42.0 (2026-09-29)

### Feat

- **rules**: State the acceptance-design stage order
- **agents**: Verify acceptance independence
- **agents**: Plan from design plus acceptance tests
- **agents**: Add the architect spec mode
- **agents**: Give the implementer the unit tests
- **agents**: Add the test-engineer acceptance-design mode
- **spec-drift**: Count acceptance edges as dependents
- **registry**: Register the spec extract and acceptance tests
- **scripts**: Add extract_spec.py spec extractor

### Fix

- **agents**: Require a recorded skip for older pipelines
- **agents**: Tighten acceptance-independence checks
- **scripts**: Find qualified Key Signals headings
- **tests**: Make two tests hold on clean CI runners

## v0.41.0 (2026-09-29)

### Feat

- **onboard**: Install the tests capability
- **tests**: Wire /test and the scheduled test-health loop
- **onboard**: Add the tests capability templates
- **tests**: Hand non-Python pockets to their own runners
- **tests**: Derive the test selection from the code

### Fix

- **onboard**: Pass a new project with no tests yet
- **tests**: Make the shipped test surfaces work as written
- **tests**: Close the selector's silent under-selection paths
- **agents**: Run the resolver's commands and audit checkpoint failures
- **tests**: Keep a class-based test's module file in the audit
- **metrics**: Request coverage when addopts does not
- **tests**: Use a neutral foreign hook name in a fixture
- **tests**: Isolate dispatch-reworks tests in throwaway repos
- **tests**: Serialize the metrics fixture build across workers

### Refactor

- **tests**: Replace the topology checks with GL07 and an audit

## v0.40.2 (2026-09-28)

### Fix

- **planning**: give a split pipeline its own worktree
- **skills**: read indented code fences as code in link checks

## v0.40.1 (2026-09-28)

### Fix

- **install**: judge only Praxion's own cache entry and hooks

## v0.40.0 (2026-09-28)

### BREAKING CHANGE

- the external-api-docs skill (/praxion:external-api-docs) and the
context-hub (chub) CLI/MCP install are removed. Agents now verify external APIs
against official docs (llms.txt/.md first) per software-planning's cross-agent
conventions. Existing installs: run ./install.sh code in your own terminal
to remove leftover context-hub state with consent; ~/.chub is kept unless
you choose otherwise. Managed projects pick up the new
hackathon-mode block on their next onboard/promote run.

### Feat

- **skills**: retire the external-api-docs skill and context-hub integration
- **install**: replace context-hub install paths with a consent-gated legacy cleanup
- **onboarding**: discover SDK surfaces through the current-docs protocol
- **conventions**: add a provider-neutral current external API docs protocol

### Fix

- **commands**: hand /praxion-complete-* off to the terminal
- **conventions**: make the curl fallback create its target directory
- **security**: record the current-docs WebFetch grants in the permission baseline
- **install**: make the legacy cleanup self-describing and fully findable
- **agents**: give fetching agents a working path to current API docs
- **install**: route --complete-uninstall without running the shared installers

### Refactor

- **skills**: repoint cross-references to the current-docs protocol and move webhooks into api-design-craft
- **agents**: point agents at the current-docs protocol and drop the external-api-docs preload

## v0.39.0 (2026-09-27)

### Feat

- Add an --index mode that lists the probe's selected ids
- Register TD07 and document triage staleness
- Resurface a triaged row only when its window moves
- Resolve every triage stamp anchor before it is written
- Ship the /triage-debt command over the ledger triage probe
- Add the advisory ledger triage probe
- Add the state-snapshot reader for ledger triage
- Record harness helper stops as slim helper_stop rows
- Record a standard observation log by default
- add the scheduled sentinel workflow

### Fix

- Read a top-level dotfile cite in a triage stamp
- Refuse a table delimiter in rewritten notes before the write
- Keep surfacing a live row a realign moved another row onto
- Take the stamp to check from a file, never a shell argument
- Place a supersession recorded late by the cited decision's own edits
- Check a realign's new location and kept segments before the write
- Read a realign's rewritten notes from a file, not a shell argument
- Resolve only the anchor of a realign stamp, not its premise
- Let a judged row's old same-key peers go quiet
- Count a later commit that amends the row as work on it
- Place decision changes by the anchor tree, not the ADR date
- Resurface a judged row whose directory location was deleted
- Consult rename and deletion records before the shorthand match
- Resolve every stamp anchor at HEAD and check the cell it produces
- Read a terminal row still in the active ledger as a terminal peer
- Harden the triage probe's anchors and history reads
- Keep the ledger snapshot reader off PATH
- Type-check the ledger triage reader and refuse plugin-cache roots
- Close three gaps in the mutation sensor's refusal paths
- Find git hooks from a linked worktree in the readiness check
- Name an unreadable observation log in three readers
- Count scoped commit subjects in calibration coverage
- Bound the commit gate's token-count calls to its hook budget
- Make dispatch-reworks start every rework session
- **gates**: Catch ID citations staged in the same call as the commit
- **hooks**: Return before any work when the log is off
- surface the observation-log reader's error instead of a silent empty read
- Upcast only legacy rows and stream segment reads
- **gates**: Resolve hooks/ packages as first-party in GL05
- Close three gaps in the standard observation log
- **eval**: Label eval log rows by what the run actually did
- **ci**: Catch fine-grained GitHub tokens in the sentinel gate
- **pre-commit**: Run the YAML-reading hooks with PyYAML
- **hooks**: Count a committed calibration row at Stop
- **ci**: Show the sentinel's log row from the log diff alone
- **ci**: Stop the sentinel's Bun install from saving a cache
- **ci**: Publish the sentinel report only past a clear gate

### Refactor

- Read the observation log through its owner reader
- Route every observation-log write through one owner

## v0.38.0 (2026-09-26)

### Feat

- **consult**: Classify challenges with a blind reader
- **handoff**: Hand off sessions that ran outside a pipeline
- **scripts**: Count pipeline spawns and remind at Stop
- **scripts**: Make the registry own the per-tier artifact floor
- **scripts**: Share one step-document schema module
- **gates**: Catch hyphen-less ids and pipeline-doc section citations
- **eval**: Run the seeded scenarios live with praxion-evals-live
- **eval**: Build isolated live claude sessions for scenario capture

### Fix

- **eval**: Keep the observations log in the live sandbox
- **hooks**: Put the ADR and brief reminders in context
- Name why the cost section has no tables
- Fail DL06 on ADR frontmatter it cannot parse
- **hooks**: Remind only projects that keep a calibration log
- Count every spawn and scope the Stop reminder
- **scripts**: Read a status cell by its leading word only
- **scripts**: Close the verifier findings on the step readers
- **scripts**: Clear a red step by any later green run
- **scripts**: Keep the id-citation gate on the step schema
- **scripts**: Read WIP claims and test status per step
- **scripts**: Attribute shared files and read lettered step ids
- **scripts**: Tighten Files parsing and the next-action picker
- **eval**: Stop the lightweight-fix rubric requiring a test
- **skills**: Deliver typed arguments to lens-fanout and onboard-project
- **eval**: Mark a filtered live run as partial in its log row
- **eval**: Grade lightweight-fix on the agent's authored change
- **hooks**: Tell the session when rule injection is skipped
- **skills**: Match GitHub's slugs and repair five broken links
- **eval**: Define the five UI states in the judge's rubric
- **eval**: Grade the live UI step on the change it made
- **eval**: Detect only real-HOME reads as isolation breaches
- **eval**: Make the live runner's paid run trustworthy end to end
- **eval**: Harden live sessions before the first paid capture

### Refactor

- Split the cost collector by pass

## v0.37.0 (2026-09-24)

### Feat

- Give /skill-genesis a queue mode over the parked harvest

## v0.36.0 (2026-09-24)

### Feat

- Render the cost section in the metrics report
- Register the cost collector in the default registry
- Add the cost collector's aggregate pass and provenance guard
- Add the cost collector's read pass
- Name the pipeline on the committed session summary
- Add lens-isolation guard over Workflow run transcripts
- Add per-run workflow cost reader and run resolver
- Add lens-fanout skill and Workflow script

### Fix

- Root cost collection at the constructor root
- Give the SessionStart context hooks room at the compact moment
- Report every needle kind and make lens paths consistent
- Key the cost reader by run id and window helper rows
- Read the Workflow journal's type key, not event
- Mangle dots in the workflow run resolver's project directory
- Project lens rows on the fewer-than-two-survived return

### Refactor

- Restate plan-document citations inline

## v0.35.0 (2026-09-21)

### Feat

- **mutation-sensor**: per-step mutation sensor runner (Steps 1, 3)

### Fix

- **mutation-sensor**: refuse on any leftover mutants/ before self-heal; heal only a stray marker config
- **mutation-sensor**: reject a sub-floor --timeout at the CLI boundary; name a directory as not-a-file
- **mutation-sensor**: uniform run-timeout classification, is_file path pre-check, budget floor
- **mutation-sensor**: parse method trampolines, refuse missing paths and zero-mutant runs, one timeout budget

## v0.34.0 (2026-09-20)

### Feat

- **ci**: scheduled audits workflow for the model-free audit set (process-economy P3.3, lane 1)

### Fix

- **telemetry**: resolve Workflow-tool agent transcripts under subagents/workflows/<run>/ in the SubagentStop enrichment and the context guard

## v0.33.0 (2026-09-19)

### Feat

- **handoff**: /handoff composes HANDOFF.md at a phase boundary; resume reads it as Tier-3
- **guard**: context_baseline.py measures window use per agent type and pipeline
- **hooks**: SessionStart compaction orientation and PostCompact telemetry
- **handoff**: register HANDOFF.md in the artifact registry, precompact snapshot and inventory
- **pipeline**: fixed TEST_RESULTS shape and failures-only default

### Fix

- **guard**: help text names the documented baseline, not the pipeline
- **handoff**: readiness gate fails closed on any dirty tree; unreadable handoff refuses
- **p3.1**: verifier rework F4–F6, F8
- **reconciler**: read the fixed TEST_RESULTS Result line as a summary

## v0.32.0 (2026-09-14)

### Feat

- **sentinel**: P08, T02 and TT07 dispatch from the family table; Phase-3 prose collapsed
- **sentinel**: RD01, SH08, P06 and EC07 dispatch from the family table
- **sentinel**: GL02-GL06, AC14 and TD06 dispatch from the family table
- **sentinel**: adr_health serves DH01-DH06 from the family dispatch table
- **sentinel**: measure_token_budget carries the T02 envelope additively
- **sentinel**: clean_work_safety carries the P08 envelope additively
- **sentinel**: check_aac_golden_rule audit mode emits the EC07 flat envelope
- **sentinel**: check_p06_task_brief wraps its list in the P06 flat envelope
- **sentinel**: check_spec_archival_gap emits the SH08 flat envelope
- **sentinel**: check_readiness_feedback emits the RD01 flat envelope
- **sentinel**: check_metrics_freshness emits the TD06 flat envelope
- **sentinel**: check_design_checkpoint emits the AC14 flat envelope
- **sentinel**: check_gate_liveness emits the GL family envelope

### Fix

- usage_source comes from the source selector; /decisions checks decay_findings
- **hooks**: mark which transcript an agent_stop row's usage came from
- **adr-health**: name the two findings streams and filter both under --class
- **hooks**: SubagentStop enrichment reads the subagent's own transcript

## v0.31.0 (2026-09-14)

### Feat

- **calibration**: CA02 and CA03 become family checks over the enum distribution
- **check**: BC05 binds every behavioural-contract copy to the rule

### Fix

- **manifest**: rewrite doc_manifest.yaml only when the indexed set changes
- **pre-commit**: fire the sync and contract gates on every consumer

### Refactor

- **sentinel**: move F11, P03, SH07 and DL06 into the Family dispatch table
- **rules**: state each always-loaded convention once
- **canonical**: one wording of the behavioural contract

## v0.30.2 (2026-09-12)

### Feat

- **sentinel**: fold T01/T04 into the prompt-size family; every residual row now scripted
- **sentinel**: fold AC03/AC06/AC07 into the architecture-projection family
- **sentinel**: extract the artifact-conformance family (Batch G) under the family form
- **sentinel**: family row form (dec-380 amendment); Triangle meta-guards closed (td-202)
- **agents**: implementer turn cap 80 -> 100 with write-early ordering
- **scripts**: collapse Family dispatch table into one aggregator call
- **sentinel**: extract BC01/BC03/BC04 behavioral-contract family
- **sentinel**: extract the registry-projection family; consolidate family dispatch
- **sentinel**: extract HK01 into check_hackathon_graduation.py
- **sentinel**: extract the test-topology family into a script
- **sentinel**: extract F10 and the state-corpus family into scripts
- **sentinel**: extract P07 and the staleness-marker family into scripts
- **gates**: reject AI-authorship trailers at commit-msg (td-196)

### Fix

- **sentinel**: digest carries bound and withheld; family form rejects a third part; ADR summary parses
- **scripts**: EC02 counts commands, skills and docs as reference surfaces
- **scripts**: finalize_adrs numbers against origin, promotes idempotently, falls back on the default branch (td-198)
- **scripts**: path-resolution gate covers every F01 substrate; F02 cross-skill probe
- **scripts**: BC01 recognises every YAML spelling of the paths key
- **sentinel**: F02 row and canary at WARN; keyed bound for the projection family
- **sentinel**: F02 advisory, keyed bound for the projection family, byte-ceiling guard
- **sentinel**: AC04/AC05 dispatch severity, fenced-id exclusion, AC05 empty-arm canary
- **scripts**: DL03 counts on-disk ADR files, registry in append order
- **tests**: Triangle Leg 1 detects citations by invocation shape, not row type
- **tests**: import the Triangle sibling by bare name, not tests.<module>
- **sentinel**: close A0 light-review findings, split Triangle guard test file
- **scripts**: guard the hooks import in the id-citation gate
- **scripts**: stop crediting inert skillOverrides in the listing (td-197)

### Refactor

- **scripts**: extract check-envelope aggregators under the 50-line ceiling

## v0.30.1 (2026-09-11)

### Feat

- **sentinel**: extract P03 into check_agent_lifecycle_pairing.py
- **sentinel**: extract F11 doc-manifest-freshness check into check_doc_manifest_freshness.py
- **sentinel**: extract DL06 into check_adr_reciprocity.py
- **sentinel**: extract DH05 into adr_health.py's category_mix

### Fix

- **scripts**: give F11 a sixth state for an unreadable manifest
- **tests**: bound the row contract's remaining unbounded slots
- **hooks**: simplify cleanup-detection regex instead of patching quote logic
- **sentinel**: F11 signals its skip instead of a bare empty list
- **scripts**: compare DH05's verdict against the cited recent baseline
- **hooks**: apply rm's operand discipline to the find cleanup pattern
- **tests**: bound the row contract's Conditional/Invocation slots and assert the Rule budget
- **scripts**: guard capture_session import in check_agent_lifecycle_pairing (rework of Step 8a)
- **sentinel**: move P03 dispatch from LLM judgment to auto mapping rule
- **hooks**: tighten promote_learnings.py cleanup-pattern precision
- **codex**: repoint the pipeline adapter at the relocated agent roster
- **docs**: one writer for PROGRESS.md across every surface (td-193)
- **state**: ledger-gate the calibration log, make the judge cache local-only

### Refactor

- **sentinel**: collapse AC13's row to the extraction contract's four parts
- **rules**: relocate the agent roster out of always-loaded context

## v0.30.0 (2026-09-08)

### Feat

- **scripts**: table-driven skill-description diet + listing-budget guard (P1.12)

### Fix

- **phase1**: verifier quick fixes — Codex bridge drops the retired worktree-guard delegate (td-190); dec-163/180 retired by dec-379, dec-173/174/379 affected_files corrected (td-191); live docs stop naming the deleted hooks (td-192); listing ratchet no longer assumes the unverified override key (td-194); DESIGN.md EC06 note (td-195a)
- **docs**: coordination-details no longer claims a retired EC06 check keeps a deleted CLAUDE.md block in sync (P1.5 light-review F1)
- **rules**: restore the skill-genesis on-demand trigger row dropped by the coordination diet (P1.4 light-review F1)
- **hooks**: gate wrappers forward the payload with printf, not echo (td-188)
- **state**: merge driver now guards observations_summary.jsonl by session_id (td-182)
- **eval**: inheritance probe becomes a differential subagent-vs-top-level test (td-183)

### Refactor

- **skills**: name-only listing overrides for the 12 preload-only skills; listing measurement honours overrides + model-invocation flags; ratchet ceiling 11,336 -> 8,043 (P1.12)
- **commands**: disable-model-invocation on the two side-effecting commands no agent or skill names (P1.12)
- **skills**: description diet batch 3/3 (P1.12)
- **skills**: description diet batch 2/3 (P1.12)
- **skills**: description diet batch 1/3 (P1.12)
- **hooks**: retire worktree_guard.py and inject_worktree_banner.py in favour of native worktree isolation (P1.10, dec-draft-30dd031c)
- **agents**: relocate verifier rework-manifest + skill-genesis sections and architect pre-refactor procedure to software-planning references (P1.9)
- **agents**: drop memory: frontmatter from agents with no memory-write evidence (P1.8)
- **agents**: retire the PROGRESS.md per-phase write mandate; completion handshake = terminal marker + WIP.md (P1.7)
- **claude-md**: CLAUDE.md pair diet — deliverables block, contract, learning loop, layout, onboarding/Obsidian pointers; sentinel EC06 retired; token-budget history to rule-crafting (P1.5)
- **rules**: coordination-protocol diet — conditional rows to trigger sentences, agent table to paths, checkpoints to names + triggers; procedure to coordination-details.md (P1.4)
- **rules**: routing rule keeps the tier table; policy relocated; agent routing comments stripped; implementer cites staging discipline (P1.6)
- **rules**: relocate .ai-work/.ai-state trees to artifact-inventory.md (P1.3)
- **rules**: relocate ADR schema and relation protocols to adr-authoring-protocols.md; agents cite it (P1.2)
- **agents**: trim interface/agentic skill preloads to on-demand loads (P1.1)

### Perf

- **hooks**: SessionStart chain behind shell pre-checks and a cached non-shim interpreter wrapper (P1.11)

## v0.29.0 (2026-09-08)

### Feat

- **eval**: report judged token usage and estimated cost from usage
- **eval**: incremental judging with a committed verdict cache and parallel judge calls
- **eval**: inheritance-probe scenario (P0.7)
- **eval**: Family 5 token-budget stability collector (P0.7)
- **eval**: five seeded context-layer scenarios (P0.7, part 1)
- **calibration**: rewrite sentinel CA02 over the Retrospective enum distribution
- **calibration**: verifier writes the calibration verdict at Standard/Full
- **calibration**: require Retrospective enum prefix on new calibration-log rows
- **observability**: gate_fire observations from every commit gate (P0.4)
- **observability**: capture Read/Glob/Grep paths in the tool-use WAL
- **observability**: SubagentStop telemetry — tokens, duration, model per spawn (P0.4)
- **observability**: committed per-session summary WAL (P0.5)
- **onboarding**: propagate WAL untrack to already-onboarded projects
- **token-budget**: wire the ratchet into the commit-gate chain
- **token-budget**: add --ratchet mode and its committed baseline
- **token-budget**: add listing surface line item to measure_token_budget

### Fix

- **observability**: verifier findings F1, F4, F7, F8, F9, F10
- **eval**: Family 5 treats an over-ceiling estimate-basis reading as inconclusive, not FAIL
- **observability**: tolerate undecodable transcript bytes; rename in the observability diagram
- **observability**: readers degrade gracefully without the raw WAL (P0.5)
- **token-budget**: loader-model file set and byte-based ratchet trend (td-179, td-180)
- **token-budget**: fail-open ratchet gate, basis-aware baseline, guarded hook import
- **docs**: correct three inheritance/routing text drifts
- **hooks**: measure_context_surface delegates to the token-budget gate

### Refactor

- **hooks**: rename capture_memory to capture_observations (P0.4)

## v0.28.0 (2026-09-07)

### Feat

- **gate**: the id-citation checker sees DS-N and milestone criterion ids, and skips tmp/
- **onboarding**: the placement axis — --placement sidecar across the phases
- **commands**: merge-worktree runs the explicit sidecar merge-back first
- **sidecar**: merge-back, publish, absorb, remote; convergence channels; NotYetLinked
- **sidecar**: praxion-sidecar CLI — init, link, status, doctor, commit
- **state**: reconcilers run against the state mount at merge-back
- **finalize**: promote ADR drafts into the state mount, fail closed
- **dashboard**: admit the state mount's .ai-state in the artifact allowlist
- **sidecar**: shadow projection — inward relative links, exclude block first
- **sidecar**: check registry — one pure evaluation, two renderings
- **sidecar**: state mount lifecycle, branch convergence, per-mount commit lock
- **sidecar**: manifest smart constructor; resolver reads block-style roots
- **sidecar**: state-repository resolver — mount-aware placement sum type
- **hooks**: P0 hook chaining — compose Praxion git hooks with existing hook managers

### Fix

- **health**: consult gates parse the documented escape and exempt NONE tombstones and witness restores (dec-draft-fd158a05); rust-first-class consult recorded post-hoc with a RECONSTRUCTED cost (dec-draft-6754571e); /upgrade-project names its labels script and tests anchor on structure; prune_reports --family scopes sentinel and metrics callers; --coverage-timeout plus coverage_refresh staleness marker; AC12 recorded unadopted (dec-draft-6f149b5a); documentation page and deep-dive renderer decomposed (td-164, td-166)
- **codex**: model adapter keys on the routing rule's Tier column, never a Claude alias (dec-draft-41df8a7a); latency test bounds relative to a same-run subprocess floor; check_design_checkpoint gains direct canaries; dec-160 superseded by dec-draft-9095dc63
- sentinel 2026-09-04 remediation — adr_health ephemeral-path class + prior-absence reopen gate, dec-357/358 stop citing .ai-work (td-167, td-168); coverage collector reports partial and withholds line_pct under 25% artifact scope (td-169); inject_rules main() decomposed ccn 31 -> 6 (td-165); capture_session anomaly note drops the retired namespace literal
- **hooks**: the WAL records turn-limit and orchestrator-stopped subagents from the transcript and names unannounced helper stops (dec-370; sentinel I-2, S-14)
- **adr**: dec-365's summary is a quoted scalar so its frontmatter parses
- **finalize**: the cross-reference rewriter and its detector share one citation net (td-163, td-153)
- **test**: the namespace invariants gate is honest again after the upgrade-tooling and thin-wrapper changes
- **sidecar**: the blocks refresh refuses an unwritable placement instead of writing the tracked CLAUDE.md
- **sidecar**: prune states its contract, the rules example is excluded, init inherits the project identity
- **sidecar**: doctor reports every placement, init refuses to shadow a tracked path, the push policy pushes
- **placement**: block writer resolves its target through placement; --check delegates nothing; upgrade reconciles the sidecar
- **doctor**: honest hooks-chained and commit-lock rows; hooks run the CLI where the session is
- **sidecar**: link prunes stale records, repairs moved mounts, absorb restores every shadow
- **finalize**: promote drafts atomically and commit the mount first; chain scripts adopt the git runner
- **sidecar**: live-dogfood findings — hook env scrub, publish pre-checks, round trip, banner
- **hooks**: install_git_hooks.py imports on the Python 3.9 consumer floor
- **hooks**: commit P0 files left in the working tree (precommit template, onboard detection, topology)
- **gate**: pass-safe on an unparseable commit payload under the signal
- **gate**: id-citation gate cannot crash into a blocking full scan
- **gate**: id-citation hook mode never full-scans under git contention
- **gate**: make id-citation hook-mode detection deterministic under load
- **gate**: scope id-citation commit gate to the commit and prune excluded trees

### Refactor

- **sidecar**: split convergence out of the mount module; the squash probe stops writing to the project
- **sidecar**: rename the state mount to .praxion-state
- **sidecar**: fold the duplicated mount and git helpers; promote the reached-across private names

## v0.27.1 (2026-09-01)

### Fix

- **upgrade**: classify i-am-era merge-driver registrations as Praxion-managed

## v0.27.0 (2026-09-01)

### Feat

- **self-healing**: Block D repair rides the finalize chain as a fleet backstop
- **upgrade**: fold labels + AaC surfaces into upgrade_project_pins.sh; fix self-host hook classification

### Fix

- **aac**: Block D never resolved PLUGIN_ROOT — jq key-loop fix + tested reconciler

### Refactor

- **upgrade-project**: thin-wrapper rewrite; honest onboard-rerun claim; companion runbook links

## v0.26.2 (2026-08-31)

### Fix

- **release**: regenerate uv lockfiles inside the tagged bump commit

## v0.26.1 (2026-08-31)

### Fix

- **id-citation**: repo-relative worktree exclusion + loud pre-commit checker resolution

## v0.26.0 (2026-08-31)

### Feat

- **design**: advance the living-view checkpoint to dec-354
- **living-view**: Step 19 — sentinel DL04/DL06 partial-edge coverage, DH06, carve-out retired
- **adr-corpus**: convert five partial supersessions to first-class edges
- **living-view**: batch 4 — narrowing renderers, graph edges, liveness warning
- **living-view**: batch 3 — partial-supersession schema + status_edge_conflicts enforcer
- **living-view**: batch 2 — checkpoint validator, consumer wiring, propagation
- **living-view**: batch 1 — DESIGN.md navigation, loader category, checkpoint docs
- **architecture**: Q3 revision post-consult + consult bookkeeping + td-150
- **architecture**: adr-living-view stage — checkpoint design + 4 ADR drafts
- **adr-query**: affected_files-gated ADR retrieval tool
- **context**: retrieval-first ADR discovery + fetched-content hygiene
- **adr-finalize**: exclude frozen docs/independent-analysis from cross-ref sweep

### Fix

- **consult**: seal-witness points at the tombstone-bearing commit
- **living-view**: verification findings — all 5 FAILs + 4 WARNs closed

## v0.25.0 (2026-08-31)

### Feat

- **agents**: route the fleet to Claude 5 models with per-role effort

### Fix

- **state**: re-anchor DESIGN.md ci-autofix row to the onboarding skill
- **decisions**: repair decayed affected_files refs across 43 ADRs

## v0.24.0 (2026-08-31)

### Feat

- **onboarding**: retire /new-project and the onboard-project command — the skill is the single surface
- **onboard-project**: consolidate gates to 3, add capability vocabulary, hackathon teardown
- **onboard**: add scripts/onboard-project unified CLI entry
- **onboarding**: add Rust code-quality baseline to /onboard-project
- **systems-architect**: add Rust library-selection paragraph
- **cicd**: replace single-job Rust workflow with researched 5-job shape
- **project-baseline**: add Rust blocks to shipped pre-commit and dependabot templates
- **architectural-fitness-functions**: add Rust context leaf, fix Finding-1 frontmatter
- **api-documentation**: promote Rust reference from stub to full leaf
- **code-review**: populate Rust column in generic convention table
- **testing-strategy**: close Rust leaf trunk-contract gap, register Registry 1/2 rows
- **rust-first-class**: ADR draft fragments, consult ledger rows, DESIGN.md capability row
- **data-structure-design**: add Rust patterns leaf (rust-first-class step 13)
- **test-coverage**: add Rust reference leaf and language-references row
- **rust-development**: author project-scaffolding.md with evidence-appraiser reformulations
- **rust-development**: add essential-crates reference leaf
- **rust-development**: add unsafe-and-concurrency reference leaf
- **rust-development**: add toolchain-and-workspace reference leaf
- **rust-development**: author type-and-api-design reference leaf
- **rust-development**: add error-and-panic reference leaf
- **rust-development**: create the anchor skill skeleton and shipped assets
- **hooks**: wire the .rs registry row and rustfmt commit-gate branch
- **onboarding**: seed the eight beauty dimensions into every managed project
- **philosophy**: engrave the eight dimensions of beautiful code
- **philosophy**: add the Data Structures First pillar across philosophy and pipeline

### Fix

- **onboard-project**: move interaction machinery out of phase bodies
- **onboarding**: close residual stale-surface references and re-anchor the hooks block guard
- **tests**: re-anchor schema-surface tuple and regenerate AGENTS templates via the generator
- **onboarding**: seed permissions.allow baseline at scaffold time (td-130)
- **scripts**: mint dedup_key discriminator only on base-tuple collision (td-133)
- **scripts**: share boundary-index primitive between block classify/apply (td-056)
- **sentinel**: widen SH07 REQ_PATTERN to match prefixed corpus shapes
- **install**: remove legacy new-project symlink on relink/upgrade (rw-f0f05214)
- **onboard-project**: scope Phase 5b predicate to the install write-set, not Sub-step 5b.t
- **adr-finalize**: include calibration_log.md in the cross-reference walk
- **project-baseline**: disposition PM-3 for the shipped Rust pre-commit hook
- **hooks**: group staged Rust files by resolved edition in the commit gate
- **rust-development**: apply CH-04 consult disposition to toolchain-and-workspace.md
- scope 8e.2b rustfmt.toml guard to its own artifact, not whole sub-step
- **sentinel**: generalize HK01 hackathon-mode source-file probe to .py/.rs/.ts/.tsx
- **api-documentation**: route Rust to its own reference in the routing table
- point rust-development staleness sections at rendered heading text
- **coding-style**: harmonize Core Principles comment bullets with Reading Order and Narrative

### Refactor

- **onboarding**: seed phase gates become print-and-proceed previews
- **install**: re-anchor onboarding entry to scripts/onboard-project (step 21)
- **sync**: re-anchor onboarding canonical-block consumer to the skill (steps 16+18)
- **hooks**: generalize format_python into a registry-driven format_code
- **data-structure-design**: per-language reference leaves + Codex philosophy mirror

## v0.23.0 (2026-08-25)

### BREAKING CHANGE

- the plugin is now `praxion@bit-agora`. Installs on
Claude Code below v2.1.193 must re-install under the new name.

### Feat

- **upgrade**: reconcile the instantiated AaC surfaces the rename cannot reach
- **testing**: adopt the test topology with a change-driven test radius
- **gates**: close the detection gaps the sentinel audit surfaced

### Fix

- **sentinel**: four catalog amendments from the 2026-08-24 sweep
- **testing**: correct the subprocess-coverage claim; wire the test-scope resolver
- **contracts**: close the sentinel S-batch drift across agents, skills and catalogs
- **commands**: plumb declared arguments; cut a procedure-bearing description
- **hooks**: guard main() against well-formed non-dict payloads
- **eval**: make ADR reciprocity checks total over None and list references
- **test**: exempt the generated doc manifest from the namespace scan
- **adr**: walk the idea ledgers when rewriting cross-references
- **hooks**: attest start correlation on agent stop events
- **pipeline**: bind the plan schema to the path, not the author
- **sentinel**: make vacuous catalog gates assert substance

### Refactor

- **dashboard**: decompose the readiness section per the console-overhaul pattern
- **codex**: split the rules bridge into responsibility modules
- **metrics**: split report.py into an orchestration shell and three section modules
- **scripts**: publish the AaC fence patterns their consumer imports
- **plugin**: rename the plugin namespace to praxion
- **tests**: split the CI autofix hub invariants by family

## v0.22.0 (2026-08-06)

### Feat

- **gates**: identify gates by invocation, gate the verdict
- **gate**: parse and validate .ai-state/ ledgers
- gate shipped-template drift against its mirror
- **sentinel**: TD06 measures metrics staleness in commits
- **metrics**: record what state a report describes
- **gates**: flag a gate the ambient interpreter cannot load
- **scripts**: measure the always-loaded token budget
- **gates**: name the class where enforcement never runs, and detect half of it
- **commands**: disposition decision-health findings without inviting a purge
- **fitness**: enforce the judge seam the eval package states three times
- **adr**: architectural means the inventory changed, not that it was hard
- **arch**: name the shipped contract as an interface, and reconcile it
- **arch**: reconcile the design doc's components against the model
- **adr**: offer a retired decision back when its subject returns
- **adr**: retire decisions whose subject was removed, with a removal list
- **adr**: classify reference decay by cause, with a sentinel consumer
- **hooks**: rank injected decisions by session relevance, not recency

### Fix

- **state**: backfill 44 non-conforming dedup_key values
- make the Block D predicate read the same both ways
- give the pre-merge architecture gate a reader
- **install**: drop PyYAML from the rules manifest reader
- give the coverage floor check per-module input
- survive malformed ADRs in the back-link writer
- decontaminate id citations across the repo
- state GL02's golden bad-case concretely
- name a reader for ARCHITECTURE_VALIDATION.md
- table all 17 agents in the permission baseline
- bind the arguments three commands declare
- scaffold consult ledgers and allow baseline
- match gate exclusions on repo-relative paths
- render coverage fractions as percentages
- honour /co's message argument; sweep dec-225 residue
- **hooks**: let the id-citation gate's verdict actually block a commit
- **sentinel**: make the audit instrument survive its own turn limit
- **scripts**: give each report series its own retention budget
- **onboarding**: ship tmp/ in the .gitignore block; resync its four sites
- gitignore tmp/, making the always-loaded convention true
- **state**: refute td-122; file its root cause as td-123
- **decisions**: type supersedes as string | list
- **decisions**: repair decayed affected_files entries
- **adr-health**: classify a rename the decision itself performed
- **registry**: register the consult fragment
- **sentinel**: substance clauses, log row order, template markers
- **sentinel**: P07's consult clause is correct; fix the producer tier
- **skills**: note checkout fork-PR default and artifact quotas
- **skills**: correct Robinhood surface and HITL gating
- **skills**: document all 18 LikeC4 MCP tools
- **skills**: correct hook event and blocking semantics
- **skills**: mark MCP SDK v2 as the stable line
- **skills**: correct A2A guidance to protocol v1.0.1
- **sentinel**: repair the definitions that contradicted or fired on health
- **spec-drift**: import PyYAML on demand so the gate loads at all
- **adr**: withhold the vanished residual with its oracle
- **adr**: quote the frontmatter a real YAML parser rejects
- **rules**: single-source the budget basis; correct the EC06 claim
- **sentinel,template**: wire the orphaned spec-drift gate; scope the node cap
- **adr**: retire the frontmatter-parsing decision, and record the reversal in it
- **adr**: repair the reference index where the decision outlived its file
- **adr**: attribute removals to the decision that named the directory
- **adr**: resolve directory-shaped references against the git indexes
- **rules**: correct the exemption rationale; let its gate actually run
- **scripts**: resolve the chain interpreter from the project, not the shell
- **adr**: close the dangling draft-id class at finalize

### Refactor

- split finalize_adrs by responsibility
- **scripts**: extract the duplicated CLI logging scaffold
- **sentinel**: retire AC11 as subsumed by AC13
- **design**: split section 3 into structural components and capabilities

## v0.21.1 (2026-08-02)

### Fix

- **onboard**: top up a stale pre-commit hook body on re-run

## v0.21.0 (2026-08-02)

### Feat

- **gates**: enforce the CONSULT ledgers' append-only contract
- **gates**: enforce the draft-ADR-id prohibition in code

### Fix

- **tooling**: make the ruff version one decision instead of two
- **ci**: decline cleanly on a fixer crash, and keep the decline countable
- **ci**: stop root pre-commit formatting the self-contained subpackages
- **release**: restore the named consumer, lost the same way
- **release**: give the release-staleness advisory a named reader
- **adr**: stage the promoted ADR's own frontmatter rewrite, and gate it
- **state**: repair an append-only violation, close the last sentinel finding
- **state**: promote dec-310's own frontmatter, and file the gate that would have caught it

### Refactor

- **gates**: make canary coverage mean per check, not per file

## v0.20.0 (2026-07-31)

### Feat

- **consult**: record and classify the verification statistician consult
- **consult**: classify the td-081 consult, and fix G6's scope boundary
- **fitness**: gate the sealed prior register, and widen finalize again
- **consult**: add the sealed prior-list register and its four contract sites

### Fix

- **state**: correct six claims the independent verification falsified
- **fitness**: close the G6 timezone bypass and make the witness checks CI-reachable
- **consult**: close the three remaining statistician challenges
- **fitness**: G6 asserts set equality, not containment

## v0.19.0 (2026-07-31)

### Feat

- **state**: close the Wave-2 roster with zero new disciplines
- **state**: add per-consult cost series (td-071); rules(vcs): forbid bare git stash (td-078)
- attach consultants at research, warrant ideation inputs, persist dispositions
- adopt the lens-vs-consultant criterion; ship evidence-appraiser
- author the transactions design-review checklist, closing td-062

### Fix

- **consult**: key consult identity on the (task-slug, stage) triple and collapse superseded challenges
- unambiguous append-point wording in consult ledger/cost files + stray-row gate
- strip inert frontmatter from plugin agents
- give CI the history the manifest fix needs, and warn when it lacks it
- derive doc-manifest last_modified from git, not filesystem mtime
- close the PROGRESS.md isolation leak and the binding-fallback gap
- prove the research-stage attach point, and file what it found
- make round-0 isolation stage-relative, not a fixed draft list
- unblock the reference validator and stop autofix burning turns on denials
- correct AC15's currency and withdraw an unattributed claim
- **spec**: tick the 16 acceptance criteria the verifier confirmed PASS
- measure the AC15 cost envelope and record the AC13 deferral
- **state**: repair td-069 row shape and migrate it to resolved

### Refactor

- close td-060 and td-061, wire transactions into verifier review
- decompose the metrics dashboard component

## v0.18.0 (2026-07-30)

### Feat

- record discipline-gap signals for human disposition
- prove discipline-consult loop live, first ledger rows

### Fix

- settle the always-loaded budget basis and correct T02
- close verification findings and archive the spec
- widen finalize rewrite scope to the consult ledger and specs
- revise the discipline-expansion criterion after its first consult

## v0.17.0 (2026-07-30)

### Feat

- **commands**: add /consult human entry point
- extend sentinel BC03 and P07 to the discipline consultant
- document Discipline directive and wire self-nomination
- document the discipline-consultant dialogue protocol
- bind statistician into the discipline registry
- **skills**: add applied-statistics skill
- add discipline-consultant agent, registry and live invariants
- add disposition ledger and extensibility fitness test
- **state**: add identity-consultant design, ADRs and spec
- **python-development**: add curated library catalog + version idioms

### Fix

- **skills**: correct CI-overlap inference in benchmarking guidance

## v0.16.0 (2026-07-29)

### Feat

- Add dashboard Copy-as-prompt handoff feature
- Add prompting-UX touchpoints from technique research
- Add HTML authorship boundary pre-commit guard
- Add project-owned label-taxonomy manifest + reconciler
- Add cross-model INTAKE gate + shared PROJECT-PRISM
- Add P6 self-healing metrics collector
- **upgrade**: /upgrade-project resolves + forwards hub SHA (P3b Scope C)
- **upgrade**: re-point ci-autofix caller hub SHA + add cross-model caller (P3b Scope B)
- **onboard**: install cross-model review caller in 8e.8 (P3b Scope A)
- **ci**: autofix PR-check + Dependabot + fork surfaces (P3a)
- **ci**: server-side finalize workflow for web-UI merges
- **issue-autofix**: add label-gated triage-first issue autofix workflow
- **issue-autofix**: add issue_triage template-validation module
- **sidecar**: wire healing sidecar into /onboard-project + sync docs
- **sidecar**: add SessionStart hook to surface pending feedback
- **sidecar**: add /report-praxion-issue HITL command
- **sidecar**: add reporter CLI + ecosystem-defect issue template
- **sidecar**: add praxion_feedback reporter package + gitleaks fixture allowlist
- **ci**: add cross-model-review caller template + Praxion caller #1
- **ci**: add reusable-cross-model-review hub
- **onboarding**: install ci-autofix caller + policy via /onboard-project
- **ci**: refactor Praxion autofixer into hub caller #1
- **ci**: P1 group A+B — hub reusable workflow + installable templates
- **ci**: cap CI autofixer at a daily run budget

### Fix

- Add agentic-transactions-architect to the architecture diagram
- Restore calibration_log.md append-only chronological order
- Make issue-autofix read fixer_model from policy
- Make autofix JS/TS install package-manager-aware + robust
- Harden autofix fixer against terminal-state stranding + polyglot thrash
- **ci**: allowlist dependabot[bot] for the autofix fixer (P3a follow-up)
- **ci**: add daily-budget gate to the autofix-fork job (V-01)
- **state**: rewrite dangling dec-draft ref to dec-284 in calibration log
- **issue-autofix**: gh --jq lacks --arg; interpolate ISSUE_NUMBER inline
- **sidecar**: make report_praxion_issue.py runnable as a plain file
- **ci**: cross-model gate — add --force to bypass Cursor workspace-trust prompt
- **ci**: cross-model gate — explicit --api-key, .result envelope unwrap, stderr
- **ci**: unflake dsl-validate — align architect-validator gate with its protocol

### Refactor

- **finalize**: share on-main entry + strict-mode gate

## v0.15.0 (2026-07-17)

### Feat

- canonical block refresh mechanism (manifest-only)

### Refactor

- trim agent-pipeline block to pointer form

## v0.14.0 (2026-07-16)

### Feat

- wire the eval-ledger producer (append_eval_log_row)
- emit first-class skill_activation events from the WAL emitter
- evidence-bundle artifacts for the readiness LLM judge
- add Railway agent-integration recipe to skills

### Fix

- two CI-surfaced portability defects from the report-only run
- backfill re_affirmed_by ADR reciprocity (sentinel I3/DL06)
- resolve td-038/td-039 ledger id collisions (sentinel I2)
- regenerate AGENTS.md.tmpl from CLAUDE.md

## v0.13.0 (2026-07-02)

### Feat

- **dashboard**: make manifest renderer field the highest-priority resolver key
- **dashboard**: add five per-artifact renderer components
- **dashboard**: add dedicated Tutorial/HowTo/Concepts Diátaxis shells
- add install.sh --dev-link mode for plugin-cache local testing
- add commit-time calibration reminder hook with canary tests
- add calibration-log Retrospective cells as skill-genesis harvest source
- widen calibration coverage detector to any-tier task commits

### Fix

- finalize_adrs frontmatter branch strip immune to hyphenated user slugs (td-052)
- resolve td-050 aria-hidden-on-ancestor a11y defect in DiagramModal
- deterministic worktree-path briefing for spawned subagents (td-034 residual)
- **dashboard**: add secondary allowlist for documentation surface paths (td-029)
- make subprocess coverage consistent with branch mode
- unwrap updatedInput envelope in subagent context hook

### Refactor

- **hooks**: consolidate subagent prompt injection into single emitter

## v0.12.0 (2026-06-29)

### Feat

- auto-regen committed doc_manifest in the finalize chain (R12b)
- exclude volatile .ai-work from committed doc_manifest (R12b)
- give P06 a mechanical CODE-kind gate-liveness checker (EA-06)
- separate done vs in-flight slugs in dashboard workshops view (R9-dash)
- add RD01 readiness-feedback gate + document eval human-gating (R8)

### Fix

- build_doc_manifest excludes dirs by path relative to root
- content-gate the program.md ML-detection signal (R19b)
- make datetime.UTC usage portable to Python 3.9 (EA-10)

### Refactor

- clean_work_safety reads registry cleanup_policy (EA-11)

## v0.11.3 (2026-06-27)

### Feat

- split detection from production in artifact registry
- add retain-last-N report pruning (prune_reports.py)
- add the production-gate cohort (spec-archival, calibration, challenge, stale-slug)
- grow the artifact registry into a declarative production-gate spine
- raise the TASK_BRIEF floor to mandatory at Standard/Full
- bound the recovery WAL with rotation + windowed read
- conditional eval specs via ArtifactSpec activation (closes F-10 follow-up)
- stale-slug advisory for .ai-work cleanup (F-21); resolve F-22
- sentinel CA03 detects calibration-log under-logging (F-11)
- add canonical artifact registry + drift gate (F-04)
- add state-aware /clean-work safety gate

### Fix

- remove dead PRAXION_DISABLE_MEMORY_* env-var family
- close F-16 disposition gap + reconcile audit verification pass
- root-align PreCompact PIPELINE_STATE path

### Refactor

- build_doc_manifest reads the registry (R18/EA-11)
- consolidate idea ledger into one living file
- strip on-demandable fields from doc_manifest
- split always-loaded artifact inventory to a reference (F-03)

## v0.11.2 (2026-06-25)

### Fix

- remove remember() obligation from PreCompact snapshot hook
- reconcile SYSTEM_DEPLOYMENT with dec-225 memory removal

### Refactor

- complete dec-132 DESIGN.md path migration in active guidance

## v0.11.1 (2026-06-23)

### Fix

- **ci**: graceful auth fallback for security review
- **ci**: disable empty uv cache in non-uv jobs
- **ci**: normalize d2 stamp to end diagram drift

## v0.11.0 (2026-06-23)

### Feat

- add pipeline truncation recovery

## v0.10.0 (2026-06-21)

### Feat

- **observability**: per-type healthcheck guidance + agent linkage
- **dashboard**: add readiness-lean /api/health route
- **metrics**: make healthcheck detection monorepo-aware
- sharpen Service Observability Baseline — structlog #1 Python, pino #1 Node
- add typecheck + logging baseline clauses to implementer and systems-architect
- add dependabot.yml.tmpl asset and onboard-project Phase 8e.7 sub-step
- add canonical structlog logging module
- **agent-evals**: add simulation-testing reference
- **agent-evals**: add online-evals + budget-gate reference
- **skills**: add agent-runtime-guardrails discipline skill
- **skills**: add agent-failure-taxonomy classification skill
- **agent-evals**: add eval-rigor reference — calibration + split gates
- add on-demand SPECS_INDEX generator
- add per-project principles artifact (advisory/blocking gates)
- add lightweight intra-step pair-review for risky steps
- add proactive spec-drift detection (detect-and-surface)

### Fix

- **dependabot**: group updates to stop per-dependency branch sprawl
- **pre-commit**: exclude generated .ai-state reports from large-file guard + record re-measures

### Refactor

- unify commit gate into the pre-commit framework

## v0.9.2 (2026-06-20)

### Fix

- sanitize ADR slug and warn on stranded drafts at finalize

## v0.9.1 (2026-06-20)

### Feat

- add /upgrade-project to re-point version-pinned project surfaces

## v0.9.0 (2026-06-19)

### Feat

- version-aware onboarding — drift detection, manifest, cleanup
- wire pipeline agents to consume TASK_BRIEF.md
- add goal-disambiguation intake mechanism

### Fix

- harden ADR draft-id authoring; reconcile Phase 8f producer claim
- guard finalize against plugin-cache writes; widen cross-ref scope
- resolve consumer repo root in finalize-chain scripts

### Refactor

- share repo-root resolver; drop scripts/ from cross-ref sweep

## v0.8.0 (2026-06-18)

### Feat

- engrave multi-perspective deliberation primitives into pipeline
- add multi-perspective-analysis skill (composition layer)

## v0.7.1 (2026-06-17)

### Fix

- migrate Claude workflows to CLAUDE_CODE_OAUTH_TOKEN auth

## v0.7.0 (2026-06-17)

### Feat

- embed SOLID for the AI era as the Balanced Coupling principle
- add api-documentation skill, /document-api command, dashboard API rendering
- delete the in-house curated-memory subsystem
- extract ADR injection into standalone inject_decisions hook

### Fix

- preserve full tool_input in inject_subagent_context hook (td-021)
- regenerate AGENTS.md.tmpl after CLAUDE.md memory removal

### Refactor

- stop shipping memory machinery in onboarding
- remove memory as a source and proposal type from skill-genesis
- drop memory.json from reconcile and inject_rules seams

## v0.6.0 (2026-06-06)

### Feat

- integrate Nebius as a managed neocloud provider

## v0.5.0 (2026-06-06)

### Feat

- bootstrap CLAUDE.md during onboarding instead of punting
- promote prompt versioning to managed convention
- add eval leaderboard dashboard panel
- add benchmark-leakage detection + eval CI smoke-test
- wire verifier tolerance bands to EVAL_RESULTS.md
- populate eval-data-governance rule + add data-governance skill ref
- add /scores eval leaderboard command
- scaffold rules/eval namespace + register eval-ledger inventory
- add run-store backend abstraction + convention tests
- add run-ledger schema for agentic-eval storage spine
- load .env in project-metrics CLI
- dual-axis metric trend charts in dashboard
- add code-quality baselines to Phase 8e
- code-quality baseline for managed projects
- recommendations + weighting for readiness

### Fix

- align data-governance dataset_sha mismatch severity to FAIL

## v0.4.1 (2026-06-04)

## v0.4.0 (2026-06-04)

### Feat

- add agent-readiness skill, docs, and ADRs
- render agent-readiness section on the metrics dashboard
- add agent-readiness scoring engine to project-metrics
- add release-staleness advisory check

### Fix

- **ci**: repair claude-review auth and context-security-review JSON parse

## v0.3.0 (2026-06-03)

### BREAKING CHANGE

- The `/eval` slash command and the `praxion-evals list` /
`praxion-evals behavioral` subcommands are removed with no shim. To reproduce
the old behavioral verdict, invoke:

### Feat

- **agents**: harden agentic-transactions capability
- **agents**: add agentic-transactions capability
- **parallel**: ui defaults panes+none, per-session yolo override
- **parallel**: add praxion-parallel + web launcher
- **systems-architect**: add Phase 2.5 pre-refactor assessment + mini-pipeline contract
- **eval-praxion**: harden v1 against nested-Claude-Code deadlock
- add /eval-praxion v1 (Praxion self-eval framework)
- **verifier**: de-dup Phase 3a + extend T03 exception to verifier
- **sentinel**: recalibrate T03 for the irreducible Check Catalog
- add gate-canary coverage meta-test + retrofit canaries (L2)
- add sentinel Gate Liveness family + GL02 detector (L3)
- add gate-liveness principle and canary recipe (L1)
- register Python topology selector identifiers
- capture load-bearing assumptions in LEARNINGS
- gate planner on architecture completeness
- auto-suppress memory-protocol when memory MCP is off
- add agent return contract to the pipeline
- add decisions.base ADR browser + usage docs
- harden Obsidian Shape B link safety
- switch obsidian-skills install to claude plugin marketplace
- add Obsidian integration onboarding
- activate test-topology protocol (M2)
- **dashboard**: improve four surface pages
- **ci**: add autofix workflow for CI failures
- thread Conversation into philosophy + blocks
- add Conversation Checkpoints to the pipeline
- sharpen Surface Assumptions discipline
- add --hackathon flag to new_project.sh
- **hackathon**: add opt-in hackathon mode
- add test-baseline disposition contract
- invert skill-genesis to pull-driven mode
- **rework**: hybrid rework dispatch script + osascript notification hook
- Add verifier rework loop (Phase 12.5 + /resume-rework)
- **rules**: warn on blacklist YAML misuse + ceiling docs
- **rules**: defense-in-depth against stale rule symlinks
- **rules**: extend YAML blacklist to symlinked rules
- **rules**: auto-place blacklist template in target projects via SessionStart hook
- **rules**: add per-project rules blacklist mechanism
- **researcher**: add continuous-improvement loop
- **hooks**: worktree-orientation SessionStart banner (roadmap P5)
- **onboarding**: project-essentials CLAUDE.md block + thin-tier template (roadmap P2)
- **dashboard**: professional console UI overhaul
- add interface-designer agent + 4 skills
- redesign dashboard with interactive visualizations
- add TypeScript/Node polyglot skill support
- **codex**: mirror Claude shared config surfaces
- update codex bridge
- translate agent routing
- **codex**: complete canonical hook bridge
- **codex**: bridge memory and observability hooks
- **codex**: register canonical MCP servers
- **codex**: Route via AGENTS.md
- Export Codex pipeline adapter
- **codex**: export Praxion slash commands as Codex skill wrappers
- add Codex rules bridge
- export codex skill wrappers
- add native Codex project onboarding
- Add Codex AGENTS adapter
- **versioning**: drop PEP 440 dev pre-releases for SemVer-only flow
- **streamlit**: metrics_view renderer — aggregate snapshot + redirect cue
- **streamlit**: architecture_explorer renderer — three-pane tabbed view
- **streamlit**: idea_grid renderer — proposal cards + ledger status tabs
- **streamlit**: verification_report renderer — color-coded findings
- **streamlit**: how_to_shell renderer — sections TOC + quick links
- **streamlit**: explanation_shell renderer — reading-mode wrapper
- **streamlit**: reference_shell renderer — anchored TOC + sortable large tables
- **streamlit**: adr_card renderer — frontmatter chips + supersede graph + body collapse
- **streamlit**: Documentation page — manifest-driven dispatch (HTML-D)
- **streamlit**: doc-surface component library + manifest generator (HTML-B + HTML-C generator)
- **dashboard**: rework Streamlit metrics page with semantic KPIs + dark theme
- **hooks**: add SessionStart context-surface measurement for data-driven audits
- add Praxion pipeline dashboard
- integrate sentrux into metrics viewer + ship to onboarded projects
- add opt-in sentrux structural quality sensor integration
- **agents**: add token-discipline guidance
- **hooks**: state-driven finalize chain via post-{merge,commit,checkout}
- add ML/AI training project archetype
- tech-debt ledger pair (active + resolved)
- **docs**: User-facing AaC+DaC explanation essay + README/concepts/CHANGELOG
- **aac-dac**: Idea 8 — onboarding-aware AaC tier (greenfield ON, existing OFF)
- **aac-dac**: Bundle X — bidirectional REQ↔arch traceability + sentinel AC extension
- **aac-dac**: Ship v1.1 — enforcement layer + likec4 skill + Diátaxis companion
- **aac-dac**: Wire architect-validator into agent ecosystem (Phase 4)
- **aac-dac**: implement v1 foundation (Phases 0-3)
- **aac-dac**: record v1 design as ADR drafts
- **rules**: allow orchestrator as ledger writer
- Add per-project landscape watchlist
- Encode dual-toolchain convention in skill + agent prompts
- Migrate .ai-state/ARCHITECTURE.md L0 and L1 diagrams
- Migrate live docs/architecture.md L1 to LikeC4 + D2
- Migrate architecture templates to LikeC4
- Wire LikeC4 MCP server and AI tooling references
- Add diagram regeneration hook and test harness
- Adopt dual-toolchain diagram conventions
- Default merge policy to fast-forward only
- Establish test-topology protocol (trunk-only)
- **commands**: Extract canonical CLAUDE.md blocks to single source of truth
- **onboarding**: Self-host guard for plugin source repos
- Praxion-first-class enforcement + install completeness
- **onboarding**: Rebuild commands, rename, self-awareness pass
- **model-routing**: Apply post-review cleanup pack (items 6-11)
- **model-routing**: Apply post-review fix-pack (items 1-5)
- **model-routing**: Add per-agent model routing policy
- **tech-debt**: Add ledger contract to doc-engineer
- **tech-debt**: Add ledger contract to implementer
- **tech-debt**: Add ledger contract to planner
- **tech-debt**: Add ledger contract to test-engineer
- **tech-debt**: Add ledger contract to architect
- **tech-debt**: Migrate verifier to ledger writes
- **tech-debt**: Add sentinel TD dimension
- **tech-debt**: Add ledger dedupe script (GREEN)
- **tech-debt**: Create ledger and mark Built
- **tech-debt**: Register ledger schema in rule
- **tech-debt**: Draft ledger and integration ADRs
- **project-metrics**: Surface Top-N languages by SLOC in scc subsection
- **project-metrics**: Document --refresh-coverage opt-in flag
- **project-metrics**: Slim MD to executive summary; filter ecosystem dirs
- **test-coverage**: Default pythonpath="." in skill's Python reference config
- **installer**: Offer optional Python tooling install (uv + dev group)
- **verifier**: Add test-coverage discretion guidance
- **pyproject**: Adopt test-coverage skill default config
- **project-metrics**: Add --refresh-coverage opt-in flag + tests
- **commands**: Add /project-coverage thin-wrapper command
- **test-coverage**: Add skill scaffold (dispatcher+renderer, Python v1)
- **installer**: Offer optional scc install for /project-metrics
- **project-metrics**: Add /project-metrics command with trend UI
- **dev**: Add claude-dev launcher for live-edit plugin development
- **installer**: Add /praxion-complete-install for marketplace-only users
- **installer**: Add --from-local flag for uniform dev-mode install

### Fix

- **parallel**: switch /color injection to safe-mode (task wins)
- **parallel**: swatch tracks /color dropdown + auto-inject /color + project picker
- **parallel**: pre-flight HEAD check + subshell stdout leak + bytes JSON
- **parallel**: warp diagnostics + panes layout + iterm2 splits
- **eval-praxion**: scan .ai-work in working tree, fail-soft judge loop
- **eval-praxion**: load .env, default to .ai-state
- **testing-strategy**: drop vaporware go-testing.md mention
- **skills**: defuse bang-injection in skill bodies
- decouple tech-debt ledger finalize from the ADR-draft gate
- **tech-debt**: resolve td-041 — reference-clock-aware git-log window
- **tech-debt**: resolve td-035 — subagent .ai-work/ Write verified
- allow subagent Write to .ai-work via settings
- symlink Praxion pre-commit hook in install_claude.sh
- clear sentinel doc/spec/ledger findings
- capture last affected_files entry in validate_adr_references
- gate paired test model to Standard/Full tier
- repair SDD traceability quality gates
- count hook-deliver rules in context-surface measurement
- trim behavioral-contract block under token budget
- repoint eval banner off retired roadmap
- repair cross-reference validation
- resolve praxion-dashboard symlink path
- **ci**: add log sanitization and path tripwire
- **ci**: harden ci-autofix per security review
- **ci**: pin d2 and realign committed renders
- **ci**: repair Architecture workflow failures
- resolve sentinel findings I2 and S1
- **staleness**: track sections in reference files
- **web-ui-design**: repair staleness frontmatter
- **sentinel**: scope SH01 to live references
- regenerate AGENTS.md.tmpl from CLAUDE.md
- **detector**: scan extensionless bash via shebang detection (td-038)
- **tests**: fixture target_agent should be systems-architect
- **codex**: regenerate AGENTS.md.tmpl from CLAUDE.md to clear test_claude_to_agents drift
- **dashboard**: SVG sanitizer was silently stripping viewBox
- dashboard diagram rendering — markdown raw-HTML/comments, foreignObject sanitization, DiagramViewer CSS + fit-to-viewport
- praxion-dashboard start — run next start from $APP_DIR
- dashboard /adrs and /sentinel 500s — resilient ADR frontmatter parsing + sparkline client boundary
- silence sanitize-html <style> warning in dashboard SVG sanitizer
- praxion-dashboard install — survive pnpm's sharp ignored-build error
- resolve dangling ADR refs in archived SPEC
- compile codex AGENTS from project template
- normalize Codex hook context output
- Reduce Codex rule hook noise
- harden Codex adapter exports
- **coverage**: include streamlit_app in pytest testpaths
- **scripts**: route IDEA_LEDGER_*.md to idea_grid + skip HTML-comment summaries
- **install**: sentinel-wrap pre-commit hook for idempotent re-install (td-020)
- **finalize_adrs**: record branch in fragment frontmatter for unambiguous parsing (td-017)
- **finalize_adrs**: use reflog HEAD@{1} for FF-merge draft detection (td-011)
- **dashboard**: drop python3 dep + propagate PYTHONPATH
- **aac-fence-validator**: Skip code-block contents and track nested fence depth
- **skill-crafting**: Accept path-scoped skill frontmatter
- **test**: Stub merge-state dependency in TestReconcileADRNumbers
- **spec**: Rewrite dec-draft references in SPEC_diagrams to dec-NNN
- Address verifier findings — T4 contract + ADR re_affirms cleanup
- Pass workspace dir to likec4 gen; adjust T4 for lenient parse
- **docs**: Correct LikeC4 npm package name
- **ci**: Resolve test, type-check, and link-validation failures
- **metrics-ui**: Point web app at the new metrics_reports/ subdir
- **plugin**: Stop marketplace shadow-load and dev-cycle leak
- **tech-debt**: Avoid pipe collision in notes-merge separator
- **project-metrics**: Repair complexipy/pydeps + hot-spots + trends columns
- **project-metrics**: Isolate complexipy cwd to prevent stray artifact
- **finalize_adrs**: Parse multi-hyphen branches via sibling prefix

### Refactor

- **eval-praxion**: collapse /eval surface into single /eval-praxion entrypoint
- **skills**: G10 meta/individuals conformance pass
- **skills**: G9 comms/docs/security conformance pass
- **skills**: G8 ops/infra conformance pass
- **skills**: G7 language/prj-mgmt conformance pass
- **skills**: G6 quality conformance pass
- **skills**: G5 planning conformance pass
- **skills**: G4 ML/AI-training conformance pass
- **skills**: G3 AI/agent-building conformance pass
- **skills**: G2 interface/API/data conformance pass
- **skills**: G1 crafting-family conformance pass
- **skills**: dedup artifact-naming reference
- split otel_relay into layered modules
- compact skill description frontmatter
- compact agent frontmatter descriptions
- path-scope experiment-commit rule
- condense SDD format-rationale to essence
- trim always-on surface via progressive disclosure
- trim Praxion's always-on Obsidian block to a pointer
- **plugin**: consolidate likec4 MCP into plugin.json
- **skills**: trim observability description to fit listing budget
- **skills**: trim llm-training-eval description to fit listing budget
- **skills**: trim ml-training description to fit listing budget
- **skills**: trim neo-cloud-abstraction description to fit listing budget
- **skills**: trim tui-design description to fit listing budget
- **skills**: trim web-ui-design description to fit listing budget
- **skills**: trim roadmap-synthesis description to fit listing budget
- **skills**: trim api-design-craft description to fit listing budget
- **skills**: trim agentic-interface-design description to fit listing budget
- **skills**: trim experiment-tracking description to fit listing budget
- **rules**: relocate blacklist template to claude/config/
- **rules**: consolidate ts and dashboard rules
- **dashboard**: split globals.css into 6 cascade layers (td-030)
- **dashboard**: drop dead metricTone/ToneResult and activeWorkshopCount alias (td-031, td-032)
- remove legacy streamlit_app dashboard
- **rules**: P6 relocate-don't-delete pass — trim always-loaded surface
- **streamlit**: extract _render_helpers — single source for anchored body + H2 sidebar TOC
- extract send_event hook handlers (td-014)
- extract /co + /cop shared workflow to canonical block (td-006)
- token-budget pass on always-loaded rules (td-007..td-010)
- Retire ROADMAP.md; route content to TECH_DEBT_LEDGER and idea_ledgers
- **.ai-state**: Group timestamped reports into subdirs
- **tech-debt**: Drop Tech Debt section from LEARNINGS
- **dev**: Rename claude-dev → praxion-claude-dev, default to --dangerously-skip-permissions

### Perf

- bound ADR index reads (recency + grep scope)
- make verifier test-coverage load conditional
- bound implementer and planner agent returns

## v0.2.0 (2026-04-22)

### Feat

- **skills**: Add id-decontamination skill + /decontaminate-ids command
- **hooks**: Add id-citation-discipline detector + commit gate
- **sdd**: Externalize REQ/AC traceability, abolish in-code ID citations
- **onboarding**: Produce full architect+planner artifacts in seed
- **onboarding**: Add Claude.app as opt-in editor surface
- **onboarding**: Pre-launch editor + per-subagent gates + tool allowlist
- **onboarding**: Add phase gates to new-cc-project for pedagogical pacing
- **agents**: Spawn test-engineer before implementer in paired BDD/TDD
- **sentinel**: Add F10 check for git hook source-vs-installed drift
- **hooks**: Add worktree cross-boundary write guard
- **finalize**: Expand bounded walk to architecture docs and scripts/
- **concurrency**: Unified concurrency & collaboration model
- **pipeline**: Require library freshness checks across agents
- **installer**: Template global CLAUDE.md for per-user personal identifiers
- **onboarding**: Greenfield project scaffolding flow
- **chronograph**: Resolve spawn parent via PreToolUse FIFO
- **chronograph**: Fork-group clustering, agent rollups, and Phase 4 context attrs
- **chronograph**: Openinference-standard attributes (tool.id, user.id, llm.*)
- **chronograph**: Duration-correlated tool spans via PreToolUse pairing
- **eval**: Port trajectory_eval to arize-phoenix-evals 3.x API
- Add pre-impl design-synthesis capability
- **skills**: Tier-template scaffolds (FW-4)
- **rules**: Re-affirmation ADR status (FW-3)
- **rules**: Lightweight tier clauses (FW-2)
- **sentinel**: EC06 condensed-block drift (FW-1)
- **hooks**: Memory MCP unified kill switch
- **rules**: Lightweight gap closure + tier selector tree (D3+D4)
- **skills**: Add tier-templates.md parametric scaffolds (D2)
- **ecosystem**: LLM prompt engineering skill + staleness system + skill compression
- **validation**: Cross-reference validator + CI soft-launch
- **observability**: Correlate memory-MCP observations with OTel traces
- **context**: Add compaction guidance and pipeline checkpoint strategy
- **behavioral-contract**: Integrate four-behavior contract across ecosystem
- **hooks**: Per-project opt-out for memory and observability
- **agents**: Inject external-api-docs across pipeline
- **eval**: emit TODO banner on regression and capture-baseline
- **eval**: make regression diffs actually catch drift
- Phase 3 quality & automation (ROADMAP 3.1, 3.2, 3.4, 3.5, 3.6)
- Harden agent pipeline (ROADMAP Phase 2.1, 2.2, 2.4)
- Add roadmap-cartographer + lens framework
- Add SHA-pinned CI test workflow with MCP matrix
- Extract coordination procedural content to on-demand skill reference
- Add comprehensive spring cleaning ROADMAP.md
- Add path-prefix lifecycle convention to document references
- Add delegation checklists and deliverable awareness for agents
- Split architecture docs into dual-audience model (dec-021)
- Bootstrap ARCHITECTURE.md, remediate sentinel audit findings
- Add living ARCHITECTURE.md capability to agent pipeline (dec-020)
- Add batched improvement parallelism and ordered operations rules
- Auto-migrate memory.json from v1.x to v2.0 schema
- Add SYSTEM_DEPLOYMENT.md living artifact to agent pipeline
- Add Mermaid diagram conventions as rule + skill reference
- Add deployment skill with local-first Docker Compose core
- Add project-exploration skill and /explore-project command
- Add /save-changes command for persisting WIP to memory
- Add upstream stewardship skill, /report-upstream command, and issue tracker
- Add observability skill with structured logging, metrics, tracing, and alerting
- Add /review-pr command and update improvements roadmap
- Add memory metrics MCP tool
- Add lazy agent span creation for background agents
- Add hierarchical observability with git context and artifact tracking
- Add commit-time memory reminder hook
- Add memory enforcement gates to prevent empty memory.json
- Add layered duplication prevention system
- Automated .ai-state/ reconciliation for worktree merges
- Inject ADR decision context into every subagent
- Evolve memory system to v2.0 dual-layer architecture
- Implement memory system v1.3 with progressive disclosure, consolidation, and enforcement

### Fix

- **hooks**: Broaden id-citation detector; fix user-project invocation
- **onboarding**: Allow chub CLI in new-cc-project seed
- **hooks**: Honor PRAXION_DISABLE_MEMORY_MCP in commit gate
- **onboarding**: Strip frontmatter before passing command body to claude
- **reconcile**: Tighten drafts-present guard to *.md files
- **gitignore**: Recursive match for .ai-state/ lock files
- **onboarding**: Deterministic seed, pipeline-driven app, orchestrator-first mushi doc
- **tests**: sys.path prep for hook modules
- **behavioral-contract**: Deliver verifier Phase 5.5 + sentinel BC01-BC04
- Restore claude/config/CLAUDE.md (intentional user-CLAUDE mirror)
- Skip memory gate when memory system is not active
- Resolve memory metrics instrumentation gap and missing metrics tool
- Increase verifier maxTurns and add budget awareness
- Guard against string source field in memory metrics
- Resolve worktree path to main repo root for chronograph port derivation
- Increase maxTurns and add turn-budget awareness for 3 agents
- Reduce sentinel maxTurns from 150 to 100
- Prevent sentinel agent turn-budget exhaustion
- Add key-naming convention to memory protocol
- Make memory gate phase-aware and auto-write on ADD
- Add background flag to all Bg Safe agents
- Update hook-crafting docs for auto-discovery model
- Move hooks to plugin root for auto-discovery
- Quote argument-hint values in command frontmatter
- Consolidate hooks to plugin authority, make commit gate blocking
- Budget overflow in inject_memory.py obligation footer
- Inject memory context at SessionStart for main agent
- Strengthen memory gate hooks to verify remember() was called
- Remove isolation: "worktree" from agent spawning to prevent worktree proliferation
- Track observations.jsonl as persistent project intelligence
- Add hookEventName to all hook outputs for proper context injection
- Fill agent_id on all observations using session_id as fallback for main agent
- Enrich observation capture with semantic summaries and better classification
- Rename /memory command to /cajalogic and install memory hooks

### Refactor

- **tests**: Remove AC/step citations from scripts/test_*.py
- **tests**: Remove REQ/EC citations from test_cleanup_gate.py
- **tests**: Remove REQ/step citations from test_send_event.py
- **skills**: Retire github-star; inline into /star-repo
- Rename to Claude Ecosystem Learning Resources for broader scope
- Path-scope coding-style.md to code-file globs
- Derive session_count from observations; fix migration docs
- Slim coordination rules with summary-plus-pointer stubs
- Extract shared hook utils and broaden memory gate criteria
- Consolidate symlink logic and add --relink subcommand

## v0.1.0 (2026-04-03)

### Feat

- Add mandatory worktree isolation for Standard/Full pipeline tiers
- Add ADR index as discovery source for researcher, architect, and promethean
- Replace decision extraction hook with ADR reminder hook
- Add ADR index regeneration script
- Add ADR conventions rule and 8 seed decision records
- Add /test command with auto-detect framework support
- Add Python testing reference with advanced pytest patterns
- Add path-scoped testing-conventions rule for test files
- Add testing-strategy skill with language-agnostic test methodology
- Add /full-security-scan command for project-wide security audit
- Add security review Phase 4.5 to verifier agent
- Add GitHub Actions PR security review workflow
- Add context-security-review skill with diff/full-scan modes
- Add secret pattern redaction to hook event logging
- Add tool-agnostic /release command for version bumping
- Add versioning skill with tool detection and Commitizen reference
- Add GitHub Actions release workflow with Commitizen
- Add Commitizen config and align all versions to 0.0.1
- Add feedback step and align external-api-docs with upstream chub skill
- Add nested CLAUDE.md files for progressive disclosure
- Per-project chronograph ports for multi-project parallelism
- Add chronograph-ctl for dev-cycle restarts
- Add trajectory evaluation script for Phoenix traces
- Add phoenix-ctl, expand hook registration, update installer
- Expand send_event.py for all Tier 1 hook events
- Wire OTelRelay into server event handler
- Add OTel relay module for Phoenix trace export
- Add external-api-docs skill with context-hub integration
- Add hook-crafting skill for hook creation and registration
- Add code quality hooks for Python formatting and commit gating
- Add spec auto-update on decision approval
- Add /sdd-coverage command for mid-flight spec coverage checks
- Add decision tracking system with dual-path capture
- Add agent-evals skill for AI agent evaluation
- Upgrade skill-crafting with Anthropic's internal skill practices
- Add stakeholder-communications skill
- Add roadmap-planning skill
- Add performance-architecture skill
- Add api-design skill with cross-references
- Add data-modeling skill
- Add scale-adaptive process calibration with signal scoring
- Add spec delta workflow for brownfield SDD pipeline
- Add unified process calibration and cross-reference SWE artifacts
- Update pipeline agents and reference for new coordination patterns
- Add context-engineer shadowing and doc-engineer parallel execution
- Add spec-driven development skill with pipeline integration
- Add ccwt script for multi-worktree Claude sessions
- Embed BDD/TDD into the agent coordination pipeline
- Add test-engineer agent to the development crew
- Add package/module structure discipline to planner
- Add post-refactoring re-wiring verification
- Elevate doc-engineer to proactive pipeline participant
- Add native subagent features to all agents
- Generalize intra-stage parallelism for all Bg Safe agents
- Add mandatory format-and-lint step to implementer
- Add communicating-agents skill for A2A protocol
- Add agentic-sdks skill for OpenAI Agents and Claude Agent SDKs
- Add CI/CD skill and cicd-engineer agent
- Add skill-genesis agent for post-pipeline learning harvest
- Wire claude-ecosystem skill to relevant agents
- Add claude-ecosystem skill
- Add /onboard-project command
- Add /clean-work command for .ai-work/ cleanup
- Reengineer skill-crafting using official skill-creator as guide
- Migrate memory system to MCP-backed storage
- Add memory MCP server
- Add candidate selection step to promethean agent
- Update session memory with assistant identity and learnings
- Add persistent memory skill with JSON storage
- Add github-star skill and /star-repo command
- Add .ai-work/ cleanup prompt to co and cop commands
- Add artifact naming rule and rename documentation skill
- Add hybrid stdio+HTTP transport and plugin MCP registration
- Add documentation management system (skill, agent, rule update)
- Add sentinel agent with ecosystem coherence and promethean integration
- Add CLAUDE.md Structure sync to promethean agent
- Add agent observability, pipeline governance, and Task Chronograph MCP
- Add implementer agent, rename python skill, add parallel execution
- Add verifier agent and code-review skill
- Add persistent project index for efficient ideation
- Add prompt sizing, memory, and permissionMode guidance
- Register commands directory in plugin manifest
- Add naming convention guidance to command-crafting spec
- Add README section ordering guidance to skill-crafting spec
- Add promethean ideation agent
- Add .ai-work/ placement rule for agent documents
- Add /add-rules command for per-project rule distribution
- Add [CUSTOMIZE] sections to all rules
- Add [CUSTOMIZE] sections to rule-crafting
- Integrate context-engineer as full crew member
- Add software-agents-usage rule
- Split software-architect into researcher, systems-architect, and implementation-planner
- Add context-engineer agent
- Add software-architect agent with stakeholder review and execution supervision
- Add coding-style rule and slim down CLAUDE.md
- Add readme-style writing rule and /readme command
- Add rule-crafting skill for creating and managing rules
- Add mcp-server skill for MCP server development in Python
- Add cross-agent portability, content type framework, and resources to agent-skills
- Rename planning to software-planning, add contexts and phases
- Add commit commands, Desktop config, and restructure skills

### Fix

- Reset version to 0.0.1.dev0 for clean first release
- Use commitizen changelog as GitHub release body
- Reset version to 0.0.1.dev0 for first release
- Add post-release dev bump to release workflow
- Separate changelog commit to preserve version tag
- Simplify release to manual-only stable releases
- No-tag dev bumps, changelog on stable only
- Drop changelog generation from release workflow
- Use annotated tags for version releases
- Set initial dev version and fix release workflow
- Reduce terminal noise from hooks and VS Code markdownlint
- Ensure all agents discover ADRs through index, then read full files
- Make runner detection conditional — direct invocation is fine without a runner
- Enforce project runner detection in testing skill and Python reference
- Detect project runner (pixi/uv/pnpm/yarn) before invoking test framework
- Add missing testing constraints (commented-out tests, assertions, file org)
- Use OAuth token instead of API key for claude-code-action auth
- Add id-token permission for claude-code-action OIDC auth
- Add .env gitignore patterns and scope Bash in commands
- Default to dev pre-release tags in release workflow
- End agent spans immediately for real-time Phoenix visibility
- Resolve trace completeness and reliability issues
- Allow OTelRelay to create new root spans across sessions
- Use random trace IDs, deduplicate session root spans
- Default OTEL_ENABLED to false, opt-in via chronograph-ctl
- Pass session_id and project_dir to record_tool for auto-init
- Pass project_dir through to relay for subagent initialization
- End session root span immediately for Phoenix Traces visibility
- Add logging to _relay_event for observability of relay failures
- Make session span a true root for Phoenix Traces view
- Use cwd from hook payload for project directory detection
- Use openinference.project.name for Phoenix project routing, add lazy init
- Fix PID parsing in phoenix-ctl, register all Tier 1 hooks
- Change format_python hook from async to sync for feedback delivery
- Register code quality hooks in installer, remove test file
- Add quality gate to commit commands, align code quality artifacts
- Make commit-time decision review gate functional
- Align sdd-coverage command with command-crafting conventions
- Address remaining sentinel suggested findings
- Address sentinel audit findings (1 critical, 3 important)
- Correct functional bugs in researcher, plugin manifest, hooks, and verifier
- Ecosystem audit fixes and philosophy alignment
- Audit fixes for cursor-compat branch
- Remove redundant name fields from skill frontmatter
- Use installed_plugins.json for plugin detection
- Close missing quote in onboard-project plugin check
- Use correct GitHub repo name in star skill and command
- Correct repo name and add emojis in github-star skill
- Inline check code prefixes in sentinel scorecard headers
- Require root-relative paths for README.md in sentinel reports
- Resolve MCP endpoint routing and enrich hook events
- Add missing argument-hint to commit commands
- Mark name field as optional in skill-crafting spec
- Update stale agent count in software-agents-usage rule
- Update stale agent catalog in agent-crafting README
- Update stale rule catalog in rule-crafting README
- Remove stale ticker and stock-clusters entries from skills catalog
- Repair broken YAML frontmatter in readme command
- Repair broken YAML frontmatter in context-engineer agent
- Add anti-pattern for slash command refs in skills
- Modernize agent-creator skill per agent-skills spec
- Modernize slash-cmd skill per agent-skills spec
- Modernize python-prj-mgmt skill per agent-skills spec
- Modernize software-planning skill per agent-skills spec
- Modernize python skill per agent-skills spec
- Use backtick skill names in refactoring Related Skills
- Modernize refactoring skill per agent-skills spec
- Address remaining low-priority skill review items
- Modernize software-planning skill per spec and current tooling
- Add cross-references and Related Skills to refactoring skill
- Update CI action versions and clarify uv config in python-prj-mgmt
- Update python skill with fresh versions, async patterns, match/case
- Repair broken link and update model naming in slash-cmd
- Add Related Skills and expand integration example in agent-creator
- Correct skills/README.md field references and add cross-links
- Add frontmatter to slash commands and fix typos

### Refactor

- Remove old decision tracking infrastructure
- Update docs, READMEs, and project files for ADR migration
- Update skills to reference ADR files and adr-conventions rule
- Update rules to reference ADR files instead of decisions.jsonl
- Update sentinel, verifier, and skill-genesis to consume ADR files
- Update agent prompts to write ADR files instead of decisions.jsonl
- Fix language agnosticism and add context-specific progressive disclosure
- Scope .ai-work/ documents to task-slug subdirectories
- Gate PreToolUse hooks behind shell commit check
- Split decision-tracking rule to resolve token budget overshoot
- Retire custom dashboard, delegate UI to Phoenix
- Move chub CLI install to shared layer, chub MCP to ~/.claude.json
- Pass 2 voice normalization across 6 skills
- Pass 1 additive upgrade for stakeholder-communications skill
- Pass 1 additive upgrade for spec-driven-development skill
- Pass 1 additive upgrade for software-planning skill
- Pass 1 additive upgrade for roadmap-planning skill
- Pass 1 additive upgrade for refactoring skill
- Pass 1 additive upgrade for python-prj-mgmt skill
- Pass 1 additive upgrade for performance-architecture skill
- Pass 1 additive upgrade for claude-ecosystem skill
- Pass 1 additive upgrade for communicating-agents skill
- Pass 1 additive upgrade for code-review skill
- Pass 1 additive upgrade for agentic-sdks skill
- Pass 1 additive upgrade for memory skill
- Pass 1 additive upgrade for doc-management skill
- Pass 1 additive upgrade for python-development skill
- Pass 1 additive upgrade for data-modeling skill
- Pass 1 additive upgrade for mcp-crafting skill
- Pass 1 additive upgrade for agent-crafting skill
- Pass 1 additive upgrade for command-crafting skill
- Pass 1 additive upgrade for cicd skill
- Pass 1 additive upgrade for rule-crafting skill
- Extend pipeline contract for context shadowing and doc parallelism
- Optimize token budget and unify naming across ecosystem
- Unify formatting and linting across the pipeline
- Align CLAUDE.md files with development philosophy
- Rewrite CLAUDE.md philosophy and add LEARNINGS.md attribution
- split installer into router + claude/cursor config dirs
- Fix rules loading docs and restructure READMEs
- Enforce self-containment for rules and agents
- Restructure docs and add hook auto-installation
- Extract reference files for progressive disclosure in 3 skills
- Compress 3 always-loaded rules to meet token budget
- Reduce always-loaded token budget from ~14k to ~8.5k tokens
- Generalize mcp-crafting skill into language-generic core with Python context
- Make sentinel independent and timestamp report filenames
- Rename readme command and add commands README
- Rename worktree commands to kebab-case
- Standardize satellite file terminology in agent-crafting
- Standardize cross-reference format in skill READMEs
- Remove Related Skills sections from SKILL.md files
- Standardize README heading to "When to Use" across all skills
- Standardize compatibility field to "Claude Code"
- Reframe /add-rules as customization tool
- Remove auto-discovered content from CLAUDE.md
- Reorganize rules into swe/vcs subdirectory
- Move commit conventions to rules/ dir
- Rename skills to *-crafting convention
- Move shared assets to repo root for plugin distribution
- Modernize refactoring skill per agent-skills spec
- Modernize python-prj-mgmt skill per agent-skills spec
- Modernize python skill per agent-skills spec
- Rename claude-agents to agent-creator, trim per agent-skills spec
- Restructure slash-cmd skill with progressive disclosure
- Remove plan-executor agent, consolidate planning in skill
- Restructure claude-agents skill with progressive disclosure

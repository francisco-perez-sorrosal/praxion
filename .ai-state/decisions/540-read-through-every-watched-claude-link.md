---
id: dec-540
draft_id: dec-draft-f13bd19e
title: "Read through every watched Claude link, and mark a stored link whose target bytes were never recorded"
status: accepted
category: behavioral
date: 2026-12-01
summary: "The shared-state check reads the target's bytes behind a symlinked settings.json and plugin registry as it already did for CLAUDE.md; a link from a reference stored before this change is marked TargetNotRecorded by the store's decoder (an additive per-link target_recorded key, version kept at 1) and compared by its target alone, so the format change never stops a pipeline."
tags: [environment-safety, shared-state, reference-format, data-structures, evolution, claude-files]
made_by: agent
agent_type: systems-architect
branch: worktree-rework-capture-symlinked-claude
pipeline_tier: lightweight
affected_files:
  - scripts/_shared_state.py
  - scripts/_shared_state_capture.py
  - scripts/_shared_state_store.py
  - scripts/test__shared_state.py
  - scripts/test__shared_state_capture.py
  - scripts/test__shared_state_store.py
  - .ai-state/DESIGN.md
  - docs/architecture.md
---

## Context

dec-539 has the shared-state check watch three files of the Claude directory: the settings file,
the global instructions and the plugin registry. Its implementation read a link's target bytes only
for `CLAUDE.md`. A symlinked `settings.json` or `plugins/installed_plugins.json`, as a
dotfiles-managed setup has, was recorded by its target path alone, so a write behind it was never a
disturbance. A regular file at the same path was digested in full. The verifier filed this as
td-722.

The fix to capture is one line. The representation is the real question. `Link.target_digest = None`
already carried two meanings: "not read" (those two files) and "target gone" (any link whose target
had disappeared). Every pipeline keeps its reference in `reference.json` for its whole run. So once
the capture reads a digest, a reference stored before the change, holding `None` for a symlinked
`settings.json`, would show a disturbance that is only the format changing. dec-539's own reversal
trigger counts false stops.

**Relation to dec-539.** This record refines dec-539; it narrows nothing. dec-539's text, "watches
... the Claude directory's settings file, global instructions link and plugin registry", stands
unchanged. What changes is the implementation's declared limit (target bytes for `CLAUDE.md` only)
and the stored reference's evolution. No clause of dec-539 is re-decided, so no supersession edge is
recorded.

## Decision

1. **Capture reads every watched Claude link through to its target's bytes.** The result is a
   digest when the target can be read, the link with no bytes when the target is gone, and
   `Unreadable` when it exists but cannot be read. These are the rules `CLAUDE.md` already followed.
   The watched set, the detect-only judgement of Claude files (`claude-file`) and the hook and home
   links (target path only) are unchanged.
2. **"Not recorded" becomes its own value.** `Link.target_digest` is `str | None |
   TargetNotRecorded`. `None` keeps one comparison meaning, "no bytes belong to this record": a
   gone target on the Claude surface, a path-only surface elsewhere. Those two readings never meet
   in one comparison and compare the same way. `TargetNotRecorded` is built only by the store's
   decoder.
3. **The compatibility rule: a reference is compared only with what it recorded.** A reference link
   holding `TargetNotRecorded` is compared with a fresh reading by target and kind, never by bytes.
4. **Evolution is additive per link state.** Every link the encoder writes carries
   `target_recorded`. A link state without the key was written before this change. If it is on the
   Claude surface, is not `CLAUDE.md` and holds a null digest, it decodes to `TargetNotRecorded`;
   every other link decodes as written. `reference.json` stays at `"v": 1`. Because the marker lives
   in the entry's state, an acceptance of other entries carries it into the rewritten reference.

## Considered Options

### Version bump to 2, with v1 decoded by the legacy rule (runner-up)

The discriminator is explicit, and an older reader refuses a newer reference by name instead of
misreading it. Rejected for two reasons. The commit gate and the return hook run the plugin's copy,
while a checkout's step-loop driver may run its own. Under that skew, a version bump refuses every
pipeline's shell commits for every user, where the additive key affects only machines whose
settings file or registry is a link. The bump also changes an existing test. The store's docstring
already names additive keys as its evolution route.

### Keep `Optional[str]` and let `compare` consult the reference's version and the entry name

This puts format history and `CLAUDE.md`'s name into the pure core. An acceptance rewrites the
reference at the current version, so the rule would need a second site to keep the old version, or a
carried-over entry would read as "gone".

### A boolean `target_recorded` field on `Link`

It makes the pair (not recorded, digest) representable, guarded only at runtime. It also enters
`repr`, which every fingerprint reads, so an open disturbance would be renumbered across an upgrade.

### Split `None` into `TargetGone` and `PathOnly` as well

The naming is cleaner, but it changes about fifteen existing test lines and no comparison result:
the two readings never meet.

### Adopt the current bytes at the first check, or refuse the old reference

Adopting is a third way for the reference to change, the auto-accept loophole dec-539 rejected.
Refusing is a stop caused only by the format, with no way to take a new reference mid-pipeline.

## Consequences

Positive:

- A write behind a symlinked `settings.json` or plugin registry is a disturbance at every check
  point, the same as behind `CLAUDE.md` or in a regular file.
- No pipeline stops because the format changed. Every existing value, its `repr` and every
  existing test literal stay valid.
- The legacy state is typed and travels with its entry, so one rule applied at one boundary covers
  decode, acceptance and comparison.

Negative:

- Under a reference stored before the change, the bytes behind a linked settings file or registry
  go uncompared for the rest of that one pipeline. This is the pre-change behaviour, declared and
  tested, not a regression.
- `target_digest` can now hold a non-digest marker, and `None` keeps two readings fixed by surface.
  Both are stated in `Link`'s docstring.
- A linked settings target that exists but cannot be read (permission, a directory, a loop) is now
  `Unreadable`: a disturbance at every check and refused in a reference. This is fail-closed, as
  for `CLAUDE.md`.
- Under plugin and checkout skew, an older reader meeting a newer reference reads a linked settings
  file as `bytes-changed`. That is a fail-closed stop, but a misleading one.

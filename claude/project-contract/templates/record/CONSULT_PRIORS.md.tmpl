# Consultation Prior Register

Append-only, two tables written at two moments. **Single writer: the convener.** The consultant never writes this file and never reads it — it is the convener's compressed statement of the concerns it already held about the very draft the consultant's independent first round is kept away from, which is what makes "did the consult surface anything new?" answerable at all.

`## Sealed Priors` is written **and committed before the spawn** — the seal is the commit, not the working-tree write. `## Challenge Classification` is written at disposition time, alongside that consult's `CONSULT_LEDGER.md` rows.

**Blind classification begins**: YYYY-MM-DDTHH:MM:SSZ

Challenge classification for consults at or after this instant is made by a blind second reader (a `general-purpose` agent, spawned at `opus`) rather than by the convener; the convener records the reader's `novel`/`matched` call verbatim, in the same `## Challenge Classification` table below, and never overrides it. The table's shape does not change — there is no per-row marker of which regime produced a given row, so no mechanical check can prove any individual row was blind-classified. This boundary and this paragraph are the contract. The convener records no view of its own: the reader's call is the record. The packet carries each challenge's full text with its `Disposition:` and `Rationale:` lines removed.

**Append new rows as the last row of the table they belong to — never after a prose section.** No row is ever edited or deleted.

## Sealed Priors

| timestamp | task-slug | discipline | stage | prior-id | source | concern |
|---|---|---|---|---|---|---|

## Challenge Classification

| timestamp | task-slug | discipline | stage | challenge-id | classification | matched-prior-id | seal-witness | prompt-areas |
|---|---|---|---|---|---|---|---|---|

## Column Definitions

**`## Sealed Priors`** — written before the spawn:

- **timestamp** — ISO 8601 UTC of the seal write; must be *earlier* than this consult's ledger rows.
- **task-slug** / **discipline** / **stage** — the consult's identity triple; the join key to the sibling ledgers.
- **prior-id** — `P-01`, `P-02`, … unique within the triple. The reserved value `NONE` is the explicit empty declaration; when present it must be the only row for the triple.
- **source** — `lens` (surfaced by the pass over the discipline's bound skill) | `prior` (already held before that pass). Recording provenance costs one column and lets a later reader separate what the lens found from what the convener knew anyway.
- **concern** — one line naming the element of the draft and the property at issue, not the topic — specific enough that a reader can judge whether a given challenge is the same concern. **One concern = one `challenge-obligations` clause of the bound skill, failing at one identified site**: two sites failing one clause are two rows; one site failing two clauses is two rows. Escape any literal `|` as `\|`.

**`## Challenge Classification`** — written at disposition:

- **timestamp** — matches this consult's `CONSULT_LEDGER.md` rows.
- **task-slug** / **discipline** / **stage** — the same triple.
- **challenge-id** — the `### CH-NN` id; the same value the ledger row carries.
- **classification** — `novel` | `matched`. `matched` means the sealed list already held this concern.
- **matched-prior-id** — the `P-NN` when `matched`; **empty** when `novel`. Must resolve to a `Sealed Priors` row of the same triple.
- **seal-witness** — the consultant's `**Round-0 HEAD:**` sha, transcribed verbatim.
- **prompt-areas** — how many attack areas the spawn prompt explicitly enumerated; `0` when it named none. The convener writes both the spawn prompt and the sealed list, and prompt specificity moves the novelty rate without touching either — so the series records it to stratify on it rather than be silently confounded by it.

The two enums are deliberately **disjoint** (`{lens, prior}` vs `{novel, matched}`) so a `grep` can tell the two tables apart on a single cell match, with no parser.

"""The roles eligible to be switched to a lean spawn.

One literal, owned by the commit gate and held apart from everything a flip commit edits (the
adoption ledger, the agent definitions): a record that lists its own eligible roles could widen
the list in the commit that switches a role, and the list would be no rule at all. Changing the
tuple is a source change of its own; the gate refuses it beside an adoption record or a flag.

`kernel_ledger.py` judges a switched record against it; a ledger carrying an `eligible` key is
refused. The gate also reads the pin as it stood at the parent commit
(`kernel_ledger_history.parent_flip`), so a role becomes switchable only from the commit after
the one that moves it.

Eight roles: the five pilot roles, the implementer and the two writer roles (`test-engineer`,
`systems-architect`).

The tests' driver reads and rewrites the tuple by its syntax, so keep it a plain literal bound to
`ELIGIBLE_ROLES`.

No command line.
Tests: `scripts/test_kernel_ledger.py`, `scripts/test_check_kernel_manifest_flip.py`
"""

ELIGIBLE_ROLES = (
    "researcher",
    "verifier",
    "discipline-consultant",
    "skill-genesis",
    "context-engineer",
    "implementer",
    "test-engineer",
    "systems-architect",
)

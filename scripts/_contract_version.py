"""The project contract's version: a leaf that imports nothing, so the session-start check and
every row module can read it without loading the contract.

`CONTRACT_VERSION` is a plugin release number, a dotted-integer string: the release that last
changed what the contract renders. It is the next release while that release is unreleased, and
it advances exactly when `CONTRACT_DIGEST` does, which `tests/test_contract_version_bump.py`
enforces in both directions.
"""

CONTRACT_VERSION = "0.71.0"

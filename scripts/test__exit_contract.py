"""Unit tests for `_exit_contract.py` -- the exit-code contract of
`praxion-sidecar`: the five codes, the three contract exceptions and the status
each one carries, and the three-part refusal message.

Pure in-process tests: no git, no filesystem, no subprocess.
"""

from __future__ import annotations

import _exit_contract as contract
import _sidecar_cli
import pytest


def test_the_exit_codes_are_the_documented_values() -> None:
    codes = (
        contract.EXIT_OK,
        contract.EXIT_ACTIONABLE,
        contract.EXIT_USAGE,
        contract.EXIT_REFUSED,
        contract.EXIT_ENVIRONMENT,
    )

    assert codes == (0, 1, 2, 3, 4)


@pytest.mark.parametrize(
    ("error_type", "expected_status"),
    [
        (contract.UsageError, contract.EXIT_USAGE),
        (contract.Refused, contract.EXIT_REFUSED),
        (contract.EnvironmentProblem, contract.EXIT_ENVIRONMENT),
    ],
)
def test_each_contract_error_carries_the_status_its_exit_code_names(
    error_type: type[contract.ContractError], expected_status: int
) -> None:
    error = error_type("message")

    assert isinstance(error, contract.ContractError)
    assert error.status == expected_status


def test_refusal_joins_what_why_and_each_fix_on_its_own_line() -> None:
    error = contract.refusal("Refusing to run.", "Nothing was modified.", "Run:  fix-it")

    assert isinstance(error, contract.Refused)
    assert str(error) == "Refusing to run.\nNothing was modified.\nRun:  fix-it"


def test_the_sidecar_cli_hands_out_the_same_contract_objects() -> None:
    assert _sidecar_cli.UsageError is contract.UsageError
    assert _sidecar_cli.Refused is contract.Refused
    assert _sidecar_cli.EnvironmentProblem is contract.EnvironmentProblem
    assert _sidecar_cli.refusal is contract.refusal
    assert _sidecar_cli.EXIT_REFUSED == contract.EXIT_REFUSED

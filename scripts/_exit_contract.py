"""The exit-code contract of `praxion-sidecar`.

Five codes, and three exception types that each carry the code they answer
with. Every refusal in the CLI reaches the one `except` clause that reads that
code, and no verb can invent its own. A hook must tell "set up but blocked"
(`3`) from "not set up here" (`4`), which is why the codes stay separate.

A leaf module: it imports nothing from the sidecar modules, so each of them
may raise these types without an import cycle.
"""

from __future__ import annotations

from typing import ClassVar

EXIT_OK = 0
EXIT_ACTIONABLE = 1
EXIT_USAGE = 2
EXIT_REFUSED = 3
EXIT_ENVIRONMENT = 4


class ContractError(Exception):
    """An error the CLI answers with one exit code, named by `status`."""

    status: ClassVar[int]


class UsageError(ContractError):
    """Wrong arguments, wrong usage -- exit 2."""

    status = EXIT_USAGE


class Refused(ContractError):  # noqa: N818 - a refusal to act, not a failure mid-operation
    """Understood and deliberately declined on safety grounds -- exit 3.

    Constructed only through `refusal()`, so every message is three-part
    (what / why / how) and ends with a command the operator can run.
    """

    status = EXIT_REFUSED


class EnvironmentProblem(ContractError):  # noqa: N818 - see Refused
    """Praxion is not set up here, or the environment is broken -- exit 4."""

    status = EXIT_ENVIRONMENT


def refusal(what: str, why: str, *fixes: str) -> Refused:
    """Assemble the three-part refusal the error contract (sec. 4) mandates."""
    return Refused("\n".join([what, why, *fixes]))

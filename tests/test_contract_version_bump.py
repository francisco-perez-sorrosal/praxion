"""The contract version advances exactly when the contract's digest does.

A project is "behind" when the installed plugin would change something in it. The recorded
contract version is how a stamp says which release last changed what a project receives, so a
change to the digest (a template byte, a policy's element set, the stamp skeleton's key set)
that leaves the version alone would let projects read as current while holding old bytes, and a
bump that changes nothing would send every project to an upgrade that does nothing.

The (version, digest) pair below is what the last reviewed state of the contract was. While the
version is unreleased the pair is re-pinned in place when the contract changes; once the release
is cut, a changed digest needs a new version, never a re-pin.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from _contract_version import CONTRACT_VERSION  # noqa: E402
from _project_contract import load_contract  # noqa: E402

PINNED_VERSION = "0.70.0"
PINNED_DIGEST = "5bbecc76905caaf20c78c5f187fb545e85c96540f690a722b32e92f3786e95b9"


def bump_problem(pinned: tuple[str, str], current: tuple[str, str]) -> str | None:
    """What is wrong between the pinned (version, digest) pair and the current one, or `None`."""
    (pinned_version, pinned_digest), (version, digest) = pinned, current
    changed_version, changed_digest = version != pinned_version, digest != pinned_digest
    if changed_digest and not changed_version:
        return (
            f"the contract's digest changed but CONTRACT_VERSION is still {version}: bump it "
            "(or, while that version is unreleased, re-pin the digest here)"
        )
    if changed_version and not changed_digest:
        return f"CONTRACT_VERSION moved to {version} but nothing the contract renders changed"
    if changed_version and changed_digest:
        return "the version and the digest both moved: pin the new pair here"
    return None


def test_the_contract_version_advances_exactly_when_its_digest_does() -> None:
    digest = load_contract(REPO_ROOT).digest

    assert bump_problem((PINNED_VERSION, PINNED_DIGEST), (CONTRACT_VERSION, digest)) is None


def test_a_changed_digest_with_the_same_version_is_a_problem() -> None:
    problem = bump_problem(("1.0.0", "aaa"), ("1.0.0", "bbb"))

    assert problem is not None
    assert "bump it" in problem


def test_a_bumped_version_with_the_same_digest_is_a_problem() -> None:
    problem = bump_problem(("1.0.0", "aaa"), ("1.0.1", "aaa"))

    assert problem is not None
    assert "nothing the contract renders changed" in problem


def test_a_bump_and_a_digest_change_still_need_the_pin_moved() -> None:
    assert bump_problem(("1.0.0", "aaa"), ("1.0.1", "bbb")) == (
        "the version and the digest both moved: pin the new pair here"
    )


def test_an_unchanged_pair_is_fine() -> None:
    assert bump_problem(("1.0.0", "aaa"), ("1.0.0", "aaa")) is None

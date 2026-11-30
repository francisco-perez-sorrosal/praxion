"""The root default run holds the line on opt-outs and on the canary every Python pocket carries.

The census over the real tree fails on a declaration with no real reason or on more than five
declarations; a pocket whose `tests/` lacks `test_environment_canary.py` has no way to learn its
runner configuration skipped the test environment.
"""

from __future__ import annotations

import pytest

from tests.support import opt_out_census

CANARY_FILE = "test_environment_canary.py"
POCKETS = opt_out_census.python_pockets(opt_out_census.REPO_ROOT)


def test_the_opt_outs_in_the_real_tree_are_few_and_each_has_a_reason():
    census = opt_out_census.take_census()

    assert census.ok, opt_out_census.render(census)


@pytest.mark.parametrize("pocket", POCKETS, ids=lambda pocket: pocket.root)
def test_every_python_pocket_holds_its_environment_canary(pocket):
    canary = opt_out_census.REPO_ROOT / pocket.root / "tests" / CANARY_FILE

    assert canary.is_file(), f"{canary} is missing: add the pocket's canary"


def test_the_real_tree_has_the_python_pockets_the_census_reads():
    assert {pocket.root for pocket in POCKETS} >= {".", "eval", "task-chronograph-mcp"}

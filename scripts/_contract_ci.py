"""The `ci` capability of the project contract: the self-healing CI callers a project that chose
the capability carries, and the hub revision every caller is pinned to.

`ci_surfaces()` is the one entry point for the rows and `ci_template_fills(hub_sha)` the one for
what fills their templates. Each caller is a thin workflow that runs a reusable workflow of the
Praxion hub (`PRAXION_HUB`) at `HUB_SHA`, a commit pinned here at release: the tool never asks
the network which commit is current, so a plan is the same bytes wherever it is computed, and a
newer hub reaches a project only with a newer contract. `hub_sha` is a parameter for tests alone.

Every file row but one is a `Seed`, the project's own after the first write, with two duties the
contract keeps. The autofix and labels-reconcile callers carry a `HubPin`: an upgrade moves the
commit their one `uses:` line pins to `HUB_SHA`, touching no other byte, and reports a caller whose
line is not one it can move (another hub, a branch, a path in the repository, several lines). The
cross-model review caller is `declined_by` a project whose own policy sets `cross_model_gate: off`,
so it is never added there. The label manifest is a `ManagedBlock` fenced by its top-level
`baseline:` key: Praxion-owned and refreshed on every upgrade, while every other key is the
project's. The labels themselves live on GitHub, created by the reconciler the project runs: a
`Remote` row, reported and never planned. A sidecar project's repository is a team's, whose CI is not Praxion's to wire,
so every row is in-repo only.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import TypedDict

from _project_surface import (
    Capability,
    Declination,
    Fence,
    HubPin,
    Klass,
    ManagedBlock,
    Placement,
    Remote,
    Scope,
    Seed,
    SurfaceSpec,
)

PRAXION_HUB = "francisco-perez-sorrosal/praxion"
# A commit of the hub that holds every reusable workflow the callers name and the selection audit
# the scheduled test workflow fetches. Advance it at release, never to a branch or a tag.
HUB_SHA = "4c6d4fd57fbad5e3b0856564b915a7dcf6c58006"
HUB_WORKFLOWS = (
    ".github/workflows/reusable-ci-autofix.yml",
    ".github/workflows/reusable-cross-model-review.yml",
    ".github/workflows/reusable-labels-reconcile.yml",
)

RELEASE = "0.70.0"
CI_AUTOFIX = "claude/project-baseline/ci-autofix"
LABELS = "claude/project-baseline/labels"
# The workflow the autofix caller watches: the `tests` capability's, by its `name:`. GitHub reads
# `on.workflow_run.workflows` as a static list, so the policy file cannot supply it.
WATCHED_WORKFLOWS = '"Test"'

HUB_WORKFLOWS_DIR = f"{PRAXION_HUB}/.github/workflows"
AUTOFIX_POLICY_PATH = ".github/autofix-policy.yml"
# The project's own way to decline the cross-model review caller: this key of its policy file.
CROSS_MODEL_GATE = Declination(AUTOFIX_POLICY_PATH, "cross_model_gate", "off")
# The top-level key of the label manifest that Praxion owns; every other key is the project's.
LABELS_BASELINE_KEY = "baseline"
LABELS_MANIFEST_PATH = ".github/labels.yml"
LABELS_MANIFEST_TEMPLATE = f"{LABELS}/labels.yml.tmpl"
LABELS_MANIFEST_ID = "ci-labels-manifest"


def _pinned_at_hub(workflow: str) -> HubPin:
    return HubPin(f"{HUB_WORKFLOWS_DIR}/{workflow}", HUB_SHA)


class _SeedDuties(TypedDict, total=False):
    """The declared exceptions a seed may carry, as `Seed` takes them."""

    pin: HubPin
    declined_by: Declination


# (id, path in the project, template, the seed's declared duties)
SEEDED_FILES: tuple[tuple[str, str, str, _SeedDuties], ...] = (
    (
        "ci-autofix-caller",
        ".github/workflows/ci-autofix.yml",
        f"{CI_AUTOFIX}/ci-autofix.yml.tmpl",
        {"pin": _pinned_at_hub("reusable-ci-autofix.yml")},
    ),
    ("ci-autofix-policy", AUTOFIX_POLICY_PATH, f"{CI_AUTOFIX}/autofix-policy.yml.tmpl", {}),
    (
        "ci-cross-model-review-caller",
        ".github/workflows/cross-model-review.yml",
        f"{CI_AUTOFIX}/cross-model-review.yml.tmpl",
        {"declined_by": CROSS_MODEL_GATE},
    ),
    (
        "ci-labels-reconcile-caller",
        ".github/workflows/labels-reconcile.yml",
        f"{LABELS}/labels-reconcile.yml.tmpl",
        {"pin": _pinned_at_hub("reusable-labels-reconcile.yml")},
    ),
)
REMOTE_LABELS = ("ci-github-labels", "GitHub labels of the repository")

# A placeholder is `{{NAME}}`; GitHub's own `${{ expression }}` is not one.
_PLACEHOLDER = re.compile(r"(?<!\$)\{\{\s*[A-Za-z_]\w*\s*\}\}")


def ci_surfaces() -> tuple[SurfaceSpec, ...]:
    files = tuple(
        _row(surface_id, Seed(path, template, **duties))
        for surface_id, path, template, duties in SEEDED_FILES
    )
    manifest = _row(
        LABELS_MANIFEST_ID,
        ManagedBlock(
            LABELS_MANIFEST_PATH,
            LABELS_BASELINE_KEY,
            LABELS_MANIFEST_TEMPLATE,
            Fence.TOP_LEVEL_KEY,
        ),
    )
    surface_id, kind = REMOTE_LABELS
    remote = _row(surface_id, Remote(kind), scope=Scope.OUTSIDE, klass=Klass.MACHINERY)
    return (*files, manifest, remote)


def ci_template_fills(hub_sha: str = HUB_SHA) -> Mapping[str, Callable[[str], str]]:
    """Per file row, the function that fills its template's placeholders and refuses one it
    leaves."""

    def caller(text: str) -> str:
        return fill(
            text,
            {
                "PRAXION_HUB": PRAXION_HUB,
                "HUB_SHA": hub_sha,
                "WATCHED_WORKFLOWS": WATCHED_WORKFLOWS,
            },
        )

    fills = {surface_id: caller for surface_id, _, _, _ in SEEDED_FILES}
    return {**fills, LABELS_MANIFEST_ID: caller}


def fill(text: str, values: Mapping[str, str]) -> str:
    """`text` with each `{{NAME}}` of `values` replaced. Raises ValueError when a placeholder
    survives, so an unfilled template is never written."""
    for name, value in values.items():
        text = text.replace(f"{{{{{name}}}}}", value)
    left = sorted(set(_PLACEHOLDER.findall(text)))
    if left:
        raise ValueError(f"the template still holds {', '.join(left)} after filling")
    return text


def _row(
    surface_id: str,
    policy: Seed | ManagedBlock | Remote,
    *,
    scope: Scope = Scope.COMMITTED,
    klass: Klass = Klass.ASSET,
) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=scope,
        klass=klass,
        policy=policy,
        since=RELEASE,
        changed_in=RELEASE,
        capability=Capability.CI,
        placements=frozenset({Placement.IN_REPO}),
    )

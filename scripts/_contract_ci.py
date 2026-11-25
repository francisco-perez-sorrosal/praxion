"""The `ci` capability of the project contract: the self-healing CI callers a project that chose
the capability carries, and the hub revision every caller is pinned to.

`ci_surfaces()` is the one entry point for the rows and `ci_template_fills(hub_sha)` the one for
what fills their templates. Each caller is a thin workflow that runs a reusable workflow of the
Praxion hub (`PRAXION_HUB`) at `HUB_SHA`, a commit pinned here at release: the tool never asks
the network which commit is current, so a plan is the same bytes wherever it is computed, and a
newer hub reaches a project only with a newer contract. `hub_sha` is a parameter for tests alone.

Every file row is a `Seed`: the callers hold the pinned revision and the policy and the label
manifest are the project's to tune, so after the first write only presence is judged. The labels
themselves live on GitHub, created by the reconciler the project runs: a `Remote` row, reported
and never planned. A sidecar project's repository is a team's, whose CI is not Praxion's to wire,
so every row is in-repo only.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

from _project_surface import (
    Capability,
    Klass,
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

# (id, path in the project, template)
SEEDED_FILES = (
    ("ci-autofix-caller", ".github/workflows/ci-autofix.yml", f"{CI_AUTOFIX}/ci-autofix.yml.tmpl"),
    ("ci-autofix-policy", ".github/autofix-policy.yml", f"{CI_AUTOFIX}/autofix-policy.yml.tmpl"),
    (
        "ci-cross-model-review-caller",
        ".github/workflows/cross-model-review.yml",
        f"{CI_AUTOFIX}/cross-model-review.yml.tmpl",
    ),
    ("ci-labels-manifest", ".github/labels.yml", f"{LABELS}/labels.yml.tmpl"),
    (
        "ci-labels-reconcile-caller",
        ".github/workflows/labels-reconcile.yml",
        f"{LABELS}/labels-reconcile.yml.tmpl",
    ),
)
REMOTE_LABELS = ("ci-github-labels", "GitHub labels of the repository")

# A placeholder is `{{NAME}}`; GitHub's own `${{ expression }}` is not one.
_PLACEHOLDER = re.compile(r"(?<!\$)\{\{\s*[A-Za-z_]\w*\s*\}\}")


def ci_surfaces() -> tuple[SurfaceSpec, ...]:
    files = tuple(
        _row(surface_id, Seed(path, template)) for surface_id, path, template in SEEDED_FILES
    )
    surface_id, kind = REMOTE_LABELS
    return (*files, _row(surface_id, Remote(kind), scope=Scope.OUTSIDE, klass=Klass.MACHINERY))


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

    return {surface_id: caller for surface_id, _, _ in SEEDED_FILES}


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
    policy: Seed | Remote,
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

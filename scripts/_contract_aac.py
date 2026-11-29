"""The `aac` capability of the project contract: the fitness scaffold and the golden-rule check in
the commit gate of a project that keeps its architecture as code.

`aac_surfaces()` is the one entry point for the rows and `commit_gate_blocks()` returns the block
body the commit gate carries for the capability. The five fitness files are `Seed` rows copied
whole from `claude/aac-templates/`: the starters are the project's to grow past (an import
contract per boundary, a rule per invariant), so after the first write only their presence is
judged, and an untouched copy of an earlier release's template still reads stale.

The golden-rule check is a block in the composed pre-commit, after the base checks, so it may use
what the base set (`REPO_ROOT`, `PLUGIN_ROOT`, `STAGED`, `gate_did_not_run`). It stays silent
unless a staged file is a diagram, a model, or an architecture document, and never skips a
missing checker silently. The block takes the place of the fragment `precommit-block-d.sh.frag`,
which stays as it is: `reconcile_aac_surfaces.py` still repairs the copy a project onboarded
before the composed gate holds, by comparing it with that fragment.

Surfaces of the capability that are no row at all, each for a reason a row cannot say:

- The fence example appended to the architecture document is an edit inside a file a model
  writes per project, made only while that file holds no fence yet.
Other surfaces of the capability:

- The diagram kit (the style kit and example model, the regeneration command with the modules it
  imports) and the workflow that checks drift are `External` rows owned by
  `install_diagram_kit.py` (dec-441). The kit installs only beside no other `*.c4` model, as one
  set, and the workflow takes the project's diagrams directory and Python lower bound, so no
  fixed-path row can say what the installer judges. Its dry run is the check, and it has no
  uninstall. The workflow lives in the project's own CI, so it is in-repo only.
- The plugin namespace in the workflow's agent-load prompt is `reconcile_aac_surfaces.py`'s to
  repair, also an `External` row: the kit installer leaves an existing workflow as it is, so a
  workflow written under a namespace the plugin has since retired would keep naming it. The
  repair patches that one line and nothing else. The pre-commit fragment that carried the same
  token needs no row: the composed gate replaces it whole, as it does every hook this capability
  wrote.
- The empty `fitness/tests/__init__.py` has no template to copy, and the suite collects without it.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Mapping

from _contract_machinery import PRE_COMMIT_HOOK_NAME
from _project_surface import (
    EVERY_PLACEMENT,
    PROJECT,
    Capability,
    External,
    HookBlock,
    Klass,
    Placement,
    Policy,
    Scope,
    Seed,
    SurfaceSpec,
)

AAC_TEMPLATES = "claude/aac-templates"
RELEASE = "0.70.0"
# Rows whose template bytes changed after `RELEASE` was tagged: id -> the release that changed them.
CHANGED_IN = {"aac-fitness-meta-citation": "0.71.0"}
DIAGRAM_KIT_INSTALL = f"python3 scripts/install_diagram_kit.py --project-root {PROJECT}"
DIAGRAM_KIT = External(installer=DIAGRAM_KIT_INSTALL, check=f"{DIAGRAM_KIT_INSTALL} --dry-run")
_NAMESPACE_REPAIR = (
    f"python3 scripts/reconcile_aac_surfaces.py --plugin-root . --repo-root {PROJECT}"
    " --surface workflow --no-stage"
)
WORKFLOW_NAMESPACE = External(
    installer=f"{_NAMESPACE_REPAIR} --mode apply", check=f"{_NAMESPACE_REPAIR} --mode check"
)

# (id, path in the project, template under `AAC_TEMPLATES`)
FITNESS_FILES = (
    ("aac-fitness-import-linter", "fitness/import-linter.cfg", "fitness-import-linter.cfg.tmpl"),
    ("aac-fitness-readme", "fitness/README.md", "fitness-README.md.tmpl"),
    ("aac-fitness-conftest", "fitness/tests/conftest.py", "fitness-conftest.py.tmpl"),
    (
        "aac-fitness-meta-citation",
        "fitness/tests/test_meta_citation.py",
        "fitness-test-meta-citation.py.tmpl",
    ),
    ("aac-fitness-starter", "fitness/tests/test_starter.py", "fitness-test-starter.py.tmpl"),
)

# What the golden rule watches: the committed renders, the models they come from and the
# documents that carry generated fences.
_GOLDEN_RULE_BLOCK = r"""# A generated architecture artifact must be staged with the source it is generated from.
# Nothing architectural staged: nothing to check.
if printf '%s\n' "$STAGED" | grep -E '^(docs/diagrams/|.*\.c4$|.*ARCHITECTURE\.md$|docs/architecture\.md$)' >/dev/null; then
  AAC_CHECK="${REPO_ROOT}/scripts/check_aac_golden_rule.py"
  [ ! -f "$AAC_CHECK" ] && AAC_CHECK="${PLUGIN_ROOT}/scripts/check_aac_golden_rule.py"
  if [ ! -f "$AAC_CHECK" ]; then
    gate_did_not_run "its AaC golden-rule checker was not found (no scripts/ copy in this repository and no Praxion plugin registered in ~/.claude/plugins/installed_plugins.json)"
  fi
  if ! python3 "$AAC_CHECK" --repo-root "$REPO_ROOT" --mode=gate; then
    echo "pre-commit: a generated architecture artifact was edited without its source (see above)." >&2
    echo "  Fix: stage the .c4 model or the fence's source it is generated from, or justify the edit" >&2
    echo "  with a line-adjacent '# aac-override: <reason>' (or '<!-- aac-override: <reason> -->')." >&2
    echo "  To commit once without the gate: git commit --no-verify" >&2
    exit 1
  fi
fi
"""


def aac_surfaces() -> tuple[SurfaceSpec, ...]:
    files = tuple(
        _row(surface_id, Seed(path, f"{AAC_TEMPLATES}/{template}"), Scope.COMMITTED, Klass.ASSET)
        for surface_id, path, template in FITNESS_FILES
    )
    gate = _row(
        "hook-pre-commit-aac",
        HookBlock(PRE_COMMIT_HOOK_NAME, Capability.AAC.value),
        Scope.LOCAL,
        Klass.MACHINERY,
    )
    kit = _row("aac-diagram-kit", DIAGRAM_KIT, Scope.COMMITTED, Klass.ASSET)
    workflow = _row(
        "aac-architecture-workflow",
        DIAGRAM_KIT,
        Scope.COMMITTED,
        Klass.MACHINERY,
        placements=frozenset({Placement.IN_REPO}),
    )
    namespace = _row(
        "aac-workflow-namespace",
        WORKFLOW_NAMESPACE,
        Scope.COMMITTED,
        Klass.MACHINERY,
        placements=frozenset({Placement.IN_REPO}),
    )
    return (*files, gate, kit, workflow, namespace)


def commit_gate_blocks() -> Mapping[str, str]:
    """Each commit-gate block body of this capability, by the capability's name."""
    return {Capability.AAC.value: _GOLDEN_RULE_BLOCK}


def _row(
    surface_id: str,
    policy: Policy,
    scope: Scope,
    klass: Klass,
    *,
    placements: frozenset[Placement] = EVERY_PLACEMENT,
) -> SurfaceSpec:
    return SurfaceSpec(
        id=surface_id,
        scope=scope,
        klass=klass,
        policy=policy,
        since=RELEASE,
        changed_in=CHANGED_IN.get(surface_id, RELEASE),
        capability=Capability.AAC,
        placements=placements,
    )

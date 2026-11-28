"""What fills the placeholders of the contract's templates, composed once for a run that writes.

`read_template_facts(root, stacks, new_project=...)` reads at the edge the facts of the project as
the run found it, and `template_fills(facts)` is the pure map from a row's id to the function that
fills that row's template. `sidecar_id` is the name of the project's sidecar, for a project
that has one. `filled_templates(plugin_root, facts)` is the writer's reader of templates with
those fills applied; a row that has no fill is written as its template reads.

Stdlib only, and 3.9-safe: managed projects run this under a stock `python3`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from _contract_blocks import row_id
from _contract_ci import HUB_SHA, ci_template_fills
from _contract_quality import Stack
from _contract_tests import SuiteFacts, read_test_facts, tests_template_fills
from _project_apply import TemplateText, template_reader

TemplateFill = Callable[[str], str]

SIDECAR_BLOCK = row_id("sidecar-placement")
SIDECAR_ID_PLACEHOLDER = "<sidecar-id>"


@dataclass(frozen=True)
class TemplateFacts:
    """What the fills read: the facts of the project's test suite and its sidecar's name."""

    suite: SuiteFacts
    sidecar_id: str | None = None


def read_template_facts(
    root: Path, stacks: frozenset[Stack], *, new_project: bool, sidecar_id: str | None = None
) -> TemplateFacts:
    return TemplateFacts(read_test_facts(root, stacks, new_project=new_project), sidecar_id)


def template_fills(facts: TemplateFacts) -> Mapping[str, TemplateFill]:
    fills = {**tests_template_fills(facts.suite, HUB_SHA), **ci_template_fills(HUB_SHA)}
    if facts.sidecar_id is not None:
        sidecar_id = facts.sidecar_id
        fills[SIDECAR_BLOCK] = lambda text: text.replace(SIDECAR_ID_PLACEHOLDER, sidecar_id)
    return fills


def filled_templates(plugin_root: Path, facts: TemplateFacts) -> TemplateText:
    """The plain reader of the plugin's templates, each row's placeholders filled from `facts`."""
    fills = template_fills(facts)
    plain = template_reader(plugin_root)
    return lambda spec: fills.get(spec.id, _as_written)(plain(spec))


def _as_written(text: str) -> str:
    return text

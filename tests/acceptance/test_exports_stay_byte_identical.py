"""The Codex and Cursor exports are byte-identical to the base's, the checkout's location aside,
save the two hand-path skills', which match what their exporters regenerate today.

Sessions in assistants without Praxion's Claude Code hooks keep receiving exactly what they
receive today. The digests were frozen from the base's exports (`gating_readings.freeze`).
"""

from __future__ import annotations

from tests.acceptance.drivers import gating_readings as readings
from tests.acceptance.drivers import process_text_oracles as oracles

# The hand-path skills' exports may change, but only to what their exporters regenerate from
# the head sources; every other export keeps the base's digest.
REGENERATED = ("codex-skills/praxion-complete-install/SKILL.md",)


# The project lifecycle work retires, rewrites or adds these skills, so their exports move.
LIFECYCLE_SKILLS = (
    "refresh-claude-blocks",
    "upgrade-project",
    "praxion-complete-uninstall",
    "onboard-project",
    "offboard-project",
)


# No shipped file may name the retired onboarding command, and the plugin-install rule's
# `paths:` does, so that rule and its manifest entry are edited and these, its only exports, move.
PLUGIN_INSTALL_RULE_EXPORTS = (
    "cursor/swe/plugin-install-conventions.md",
    "codex-bridge/praxion/rules_manifest.json",
)


def _pinned(digests: dict) -> dict:
    return {
        k: v
        for k, v in digests.items()
        if k not in PLUGIN_INSTALL_RULE_EXPORTS
        and not any(f"/{skill}/" in f"/{k}" for skill in LIFECYCLE_SKILLS)
    }


def test_every_codex_and_cursor_export_file_is_byte_identical_to_todays(tmp_path):
    exported = _pinned(readings.export_digests(tmp_path))
    today = _pinned(oracles.fixture_json("base_exports.json"))
    missing = [k for k in REGENERATED if k not in exported]
    assert missing == [], f"the exporters no longer write {missing}"
    today.update({k: exported[k] for k in REGENERATED})

    differing = sorted(k for k in set(today) | set(exported) if today.get(k) != exported.get(k))

    assert differing == [], f"{len(differing)} export files differ: {differing[:10]}"

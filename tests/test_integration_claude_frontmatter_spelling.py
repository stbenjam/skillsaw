"""End-to-end coverage for ``claude-frontmatter-spelling``."""

import json
import shutil
from pathlib import Path

import pytest

from .cli_runner import run_cli

pytestmark = pytest.mark.integration

FIXTURE = Path(__file__).parent / "fixtures" / "claude-frontmatter-spelling"
RULE = "claude-frontmatter-spelling"
PREFIX = "Claude Code ignores this frontmatter spelling: "


def lint(repo: Path) -> dict:
    return json.loads(run_cli(["lint", str(repo), "--format", "json", "-v"]).stdout)


def findings(report: dict) -> dict:
    return {
        v["file_path"]: (v["severity"], v["line"], v["message"].removeprefix(PREFIX))
        for v in report["violations"]
        if v["rule_id"] == RULE
    }


def test_only_effective_misspellings_claude_reads_are_reported(tmp_path):
    """Skipped: Qwen's and shared skills, restated defaults, and keys also spelled correctly."""
    repo = Path(shutil.copytree(FIXTURE, tmp_path / "repo"))
    assert findings(lint(repo)) == {
        ".claude/commands/hotfix.md": ("warning", 3, "'argument_hint' (use 'argument-hint')"),
        ".claude/skills/release/SKILL.md": (
            "warning",
            4,
            "'allowed_tools' (use 'allowed-tools'), 'user_invocable' (use 'user-invocable')",
        ),
        "skills/publish/SKILL.md": ("warning", 4, "'allowedTools' (use 'allowed-tools')"),
    }


def test_plugin_skills_need_a_claude_owner(tmp_path):
    repo = Path(shutil.copytree(FIXTURE, tmp_path / "repo"))
    shutil.rmtree(repo / ".claude-plugin")
    assert "skills/publish/SKILL.md" not in findings(lint(repo))


@pytest.mark.parametrize(
    "line, reported",
    [
        ("disable_model_invocation: true", True),
        ("disable_model_invocation: false", False),
        ("userInvocable: false", True),
        ("disallowedTools: Bash", True),
        ("when_to_use: Before a release", False),
        ("allowed: Read", False),
    ],
)
def test_field_spellings(tmp_path, line, reported):
    skill = tmp_path / ".claude" / "skills" / "release" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(
        f"---\nname: release\ndescription: Cut a tagged release.\n{line}\n---\n\nTag it.\n",
        encoding="utf-8",
    )
    assert bool(findings(lint(tmp_path))) is reported

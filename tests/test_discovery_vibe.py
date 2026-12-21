"""Regression coverage for Mistral Vibe project skill discovery."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from skillsaw.context import RepositoryContext, RepositoryType
from tests.cli_runner import run_cli


def _write_skill(directory: Path, name: str = "example") -> Path:
    directory.mkdir(parents=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Organize a short list.\n---\n\n# Example\n",
        encoding="utf-8",
    )
    return directory


def test_repository_lint_reports_a_vibe_only_skill(tmp_path: Path) -> None:
    _write_skill(tmp_path / ".vibe/skills/Bad_Name", name="Bad_Name")

    result = run_cli(["lint", tmp_path, "--format", "json", "--rule", "agentskill-name"])

    assert result.returncode == 1, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert "agentskills" in report["stats"]["repo_types"]
    assert [violation["file_path"] for violation in report["violations"]] == [
        ".vibe/skills/Bad_Name/SKILL.md"
    ]


def test_vibe_discovery_checks_direct_skill_even_with_pruned_directory_name(tmp_path: Path) -> None:
    skill = _write_skill(tmp_path / ".vibe/skills/venv", name="venv")

    context = RepositoryContext(tmp_path)

    assert RepositoryType.AGENTSKILLS in context.repo_types
    assert context.skill_paths == [skill.resolve()]


@pytest.mark.skipif(os.name == "nt", reason="Requires ordinary POSIX symlinks")
def test_vibe_discovery_deduplicates_links_and_keeps_distinct_skills(tmp_path: Path) -> None:
    native = _write_skill(tmp_path / ".vibe/skills/example")
    portable = _write_skill(tmp_path / ".agents/skills/example")
    (tmp_path / ".agents/skills/native-alias").symlink_to(native, target_is_directory=True)
    _write_skill(tmp_path / ".vibe/skills/native-only", name="native-only")

    paths = RepositoryContext(tmp_path).skill_paths

    assert len(paths) == 3
    assert {path.resolve() for path in paths} == {
        native.resolve(),
        portable.resolve(),
        (tmp_path / ".vibe/skills/native-only").resolve(),
    }


@pytest.mark.skipif(os.name == "nt", reason="Requires ordinary POSIX symlinks")
def test_vibe_discovery_skips_nested_excluded_and_outside_skills(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _write_skill(repo / ".vibe/skills/group/example")
    _write_skill(repo / ".vibe/skills/ignored", name="ignored")
    outside = _write_skill(tmp_path / "outside")
    (repo / ".vibe/skills/outside").symlink_to(outside, target_is_directory=True)
    context = RepositoryContext(repo, exclude_patterns=[".vibe/skills/ignored"])

    assert RepositoryType.AGENTSKILLS not in context.repo_types
    assert context.skill_paths == []

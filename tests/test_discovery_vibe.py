"""Regression coverage for Mistral Vibe project skill discovery."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from skillsaw.context import RepositoryContext, RepositoryType


def _write_skill(directory: Path, name: str = "example") -> Path:
    directory.mkdir(parents=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Organize a short list.\n---\n\n# Example\n",
        encoding="utf-8",
    )
    return directory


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


@pytest.mark.skipif(os.name == "nt", reason="Requires ordinary POSIX symlinks")
@pytest.mark.parametrize("link_directory", [False, True])
@pytest.mark.parametrize("generated", [False, True])
def test_vibe_alias_cannot_expose_excluded_or_generated_skill(
    tmp_path: Path, link_directory: bool, generated: bool
) -> None:
    if generated:
        (tmp_path / "apm.yml").write_text(
            "name: project\nversion: 1.0.0\ntargets: [opencode]\n", encoding="utf-8"
        )
        target = _write_skill(tmp_path / ".opencode/skills/example")
        excludes = []
    else:
        target = _write_skill(tmp_path / ".private/example")
        excludes = [".private"]
    alias = tmp_path / ".vibe/skills/example"
    if link_directory:
        alias.parent.mkdir(parents=True)
        alias.symlink_to(target, target_is_directory=True)
    else:
        alias.mkdir(parents=True)
        (alias / "SKILL.md").symlink_to(target / "SKILL.md")

    context = RepositoryContext(tmp_path, exclude_patterns=excludes)

    assert context.skill_paths == []


@pytest.mark.skipif(os.name == "nt", reason="Requires ordinary POSIX symlinks")
def test_vibe_alias_honors_the_skill_packages_containment_boundary(tmp_path: Path) -> None:
    package = tmp_path / "plugins/sample"
    target = package / "skills/example"
    target.mkdir(parents=True)
    (package / "plugin.json").write_text(
        json.dumps(
            {
                "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
                "name": "sample",
            }
        ),
        encoding="utf-8",
    )
    outside_package = _write_skill(tmp_path / ".shared/example")
    (target / "SKILL.md").symlink_to(outside_package / "SKILL.md")
    alias = tmp_path / ".vibe/skills/example"
    alias.parent.mkdir(parents=True)
    alias.symlink_to(target, target_is_directory=True)

    context = RepositoryContext(tmp_path)

    assert context.agent_plugins == [package.resolve()]
    assert context.skill_paths == []

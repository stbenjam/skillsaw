"""Regression tests for scripts/bump-version.sh.

The script's inline python must reach the interpreter with quotes,
backticks, and ``$`` intact: shell-active characters in a double-quoted
inline program are word-split or command-substituted, leaving pin rewrites
silently dead at exit 0. These tests run the script end-to-end against a
tmp copy of every pinned file so a rewrite cannot go quietly inert.
"""

import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).parent.parent
SCRIPT = REPO_ROOT / "scripts" / "bump-version.sh"

OLD = "1.2.3"
NEW = "1.3.0"


def _make_repo(tmp_path: Path) -> Path:
    """Lay out a minimal repo copy carrying every pin pattern the script
    rewrites, each seeded with OLD."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, repo / "scripts" / "bump-version.sh")

    (repo / "src" / "skillsaw").mkdir(parents=True)
    (repo / "docs").mkdir()
    plugin = repo / "examples" / "plugins" / "skillsaw-example-plugin"
    plugin.mkdir(parents=True)

    (repo / "pyproject.toml").write_text(f'[project]\nname = "skillsaw"\nversion = "{OLD}"\n')
    (repo / "src" / "skillsaw" / "__init__.py").write_text(f'__version__ = "{OLD}"\n')
    (repo / "action.yml").write_text(
        "inputs:\n  version:\n    description: PyPI version or empty for checkout\n"
        "    default: ''\n"
    )
    (repo / "docs" / "ci.md").write_text(
        f"Install with `pip install skillsaw=={OLD}`.\n\n"
        f"  with:\n    version: '{OLD}'\n"
        "| `version` | PyPI version to install; empty installs the action checkout | `''` |\n"
    )
    (repo / "docs" / "pre-commit.md").write_text(f"    rev: v{OLD}\n")
    # The floor moves; prose recording the release that introduced an API
    # must not.
    (repo / "docs" / "plugins.md").write_text(
        f'Declare `"skillsaw>={OLD}"` in your plugin.\n\n'
        f"The `provenance_scope` attribute requires skillsaw {OLD} or newer.\n"
    )
    (plugin / "pyproject.toml").write_text(f'dependencies = ["skillsaw>={OLD}"]\n')
    return repo


def _run(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(repo / "scripts" / "bump-version.sh"), NEW],
        capture_output=True,
        text=True,
    )


def test_bump_moves_every_pin_site_together(tmp_path):
    repo = _make_repo(tmp_path)
    action_before = (repo / "action.yml").read_bytes()
    result = _run(repo)
    assert result.returncode == 0, result.stderr
    # A quoting break surfaces as bash `command not found` noise on stderr
    # while the script still exits 0 — any stderr is a regression.
    assert result.stderr == "", result.stderr

    assert f'version = "{NEW}"' in (repo / "pyproject.toml").read_text()
    assert f'__version__ = "{NEW}"' in (repo / "src" / "skillsaw" / "__init__.py").read_text()
    assert (repo / "action.yml").read_bytes() == action_before

    ci = (repo / "docs" / "ci.md").read_text()
    assert f"skillsaw=={NEW}" in ci
    assert f"    version: '{NEW}'" in ci
    assert (
        "| `version` | PyPI version to install; empty installs the action checkout | `''` |" in ci
    )

    assert f"rev: v{NEW}" in (repo / "docs" / "pre-commit.md").read_text()

    plugins_doc = (repo / "docs" / "plugins.md").read_text()
    assert f"skillsaw>={NEW}" in plugins_doc
    assert (
        f"requires skillsaw {OLD} or newer" in plugins_doc
    ), "API-introduction prose must keep the release it records"

    plugin_pyproject = (
        repo / "examples" / "plugins" / "skillsaw-example-plugin" / "pyproject.toml"
    ).read_text()
    assert f"skillsaw>={NEW}" in plugin_pyproject

    assert OLD not in ci
    for leftover in ("pyproject.toml", "action.yml"):
        assert OLD not in (repo / leftover).read_text()


def test_bump_defaults_to_patch_increment(tmp_path):
    repo = _make_repo(tmp_path)
    result = subprocess.run(
        ["bash", str(repo / "scripts" / "bump-version.sh")],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert 'version = "1.2.4"' in (repo / "pyproject.toml").read_text()
    assert '__version__ = "1.2.4"' in (repo / "src" / "skillsaw" / "__init__.py").read_text()


def test_bump_skips_missing_docs(tmp_path):
    """Docs get reorganized; a missing pinned doc is not an error."""
    repo = _make_repo(tmp_path)
    (repo / "docs" / "pre-commit.md").unlink()
    result = _run(repo)
    assert result.returncode == 0, result.stderr
    assert f'version = "{NEW}"' in (repo / "pyproject.toml").read_text()


def _init_git_with_tag(repo: Path, tag: str) -> None:
    env = {
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        "PATH": shutil.os.environ.get("PATH", ""),
    }
    for cmd in (
        ["git", "init", "-q"],
        ["git", "add", "."],
        ["git", "commit", "-q", "-m", f"Release {tag}"],
        ["git", "tag", tag],
    ):
        subprocess.run(cmd, cwd=repo, env=env, check=True)


def test_bump_restamps_since_on_new_rules_only(tmp_path):
    """Rules absent from v<old>:.skillsaw.yaml.example get since bumped to NEW,
    while existing rules keep their original since even if it equals OLD."""
    repo = _make_repo(tmp_path)
    builtin = repo / "src" / "skillsaw" / "rules" / "builtin"
    builtin.mkdir(parents=True)
    (repo / ".skillsaw.yaml.example").write_text(
        "version: '1.2.3'\nrules:\n  existing-rule:\n    enabled: auto\n"
    )
    existing = builtin / "existing_rule.py"
    existing.write_text(
        "class ExistingRule(Rule):\n"
        f'    since = "{OLD}"\n'
        "    @property\n"
        "    def rule_id(self):\n"
        '        return "existing-rule"\n'
    )
    _init_git_with_tag(repo, f"v{OLD}")

    new_rule = builtin / "new_rule.py"
    new_rule.write_text(
        "class NewRule(Rule):\n"
        f'    since = "{OLD}"\n'
        "    @property\n"
        "    def rule_id(self):\n"
        '        return "new-rule"\n'
    )

    result = _run(repo)
    assert result.returncode == 0, result.stderr
    assert result.stderr == "", result.stderr
    assert f'since = "{OLD}"' in existing.read_text()
    assert f'since = "{NEW}"' in new_rule.read_text()
    assert "new-rule" in result.stdout


def test_bump_fails_when_new_rule_is_missing_since(tmp_path):
    """A new rule without a matching since attribute must fail before writing
    any release metadata so retrying still sees the original baseline."""
    repo = _make_repo(tmp_path)
    builtin = repo / "src" / "skillsaw" / "rules" / "builtin"
    builtin.mkdir(parents=True)
    (repo / ".skillsaw.yaml.example").write_text(
        "version: '1.2.3'\nrules:\n  existing-rule:\n    enabled: auto\n"
    )
    _init_git_with_tag(repo, f"v{OLD}")

    valid_new = builtin / "valid_new.py"
    valid_new.write_text(
        "class ValidNewRule(Rule):\n"
        f'    since = "{OLD}"\n'
        "    @property\n"
        "    def rule_id(self):\n"
        '        return "valid-new"\n'
    )
    forgot = builtin / "forgot_since.py"
    forgot.write_text(
        "class ForgotSinceRule(Rule):\n"
        "    @property\n"
        "    def rule_id(self):\n"
        '        return "forgot-since"\n'
    )

    result = _run(repo)
    assert result.returncode == 1
    assert "forgot-since" in result.stderr
    assert "no 'since' attribute" in result.stderr
    # Nothing was rewritten on failure, so retrying still fails cleanly.
    assert f'version = "{OLD}"' in (repo / "pyproject.toml").read_text()
    assert f'__version__ = "{OLD}"' in (repo / "src" / "skillsaw" / "__init__.py").read_text()
    assert f'since = "{OLD}"' in valid_new.read_text()
    retry = _run(repo)
    assert retry.returncode == 1


def test_bump_fails_when_previous_release_tag_is_missing(tmp_path):
    """When builtin rules exist, a shallow or untagged checkout must fail
    instead of silently skipping new-rule since restamping."""
    repo = _make_repo(tmp_path)
    (repo / "src" / "skillsaw" / "rules" / "builtin").mkdir(parents=True)

    result = _run(repo)
    assert result.returncode == 1
    assert f"tag v{OLD}" in result.stderr
    assert "git fetch --tags" in result.stderr
    assert f'version = "{OLD}"' in (repo / "pyproject.toml").read_text()

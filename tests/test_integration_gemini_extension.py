"""End-to-end coverage for Gemini CLI's ``gemini-extension.json``."""

import json
import shutil
from pathlib import Path

import pytest

from skillsaw.blocks import ContentBlock, GeminiMdBlock
from skillsaw.context import RepositoryContext

from .cli_runner import run_cli

pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).parent / "fixtures" / "gemini"
RULE = "gemini-extension-valid"


def copy(name: str, tmp_path: Path) -> Path:
    return Path(shutil.copytree(FIXTURES / name, tmp_path / name))


def lint(repo: Path, *args: str) -> dict:
    result = run_cli(["lint", str(repo), "--format", "json", "-v", *args])
    return json.loads(result.stdout)


def findings(report: dict, rule: str) -> list:
    return sorted(
        (v["file_path"].removeprefix("extensions/"), v["severity"], v["message"])
        for v in report["violations"]
        if v["rule_id"] == rule
    )


def test_valid_extension_passes_every_default_rule(tmp_path):
    report = lint(copy("extension-valid", tmp_path))
    assert report["violations"] == []
    assert "gemini" in report["stats"]["repo_types"]
    assert RULE in report["stats"]["rules_run"]


def test_manifests_gemini_cannot_load_are_reported(tmp_path):
    found = findings(lint(copy("extension-invalid", tmp_path)), RULE)
    deploy, search = "deploy/gemini-extension.json", "search/gemini-extension.json"
    assert found == [
        (
            deploy,
            "error",
            "'contextFileName' must stay inside the extension: '../shared/DEPLOY.md' is ignored",
        ),
        (
            deploy,
            "error",
            "Extension name 'deploy_helper' may only contain letters, numbers and dashes — "
            "Gemini CLI does not load it otherwise",
        ),
        (
            deploy,
            "error",
            "MCP server 'deployer' has no transport — set 'command' for a local server or "
            "'url' for a remote one",
        ),
        (deploy, "error", "MCP server 'status' must be an object"),
        (deploy, "warning", "'contextFileName' points at a missing file: 'DEPLOY.md'"),
        (deploy, "warning", "'version' is not a semantic version such as 1.0.0: 'latest'"),
        (
            search,
            "error",
            "'mcpServers' must be an object mapping server names to settings",
        ),
        (
            search,
            "error",
            "Missing required 'version' — Gemini CLI does not load the extension",
        ),
    ]


def test_extension_files_reach_the_shared_rules(tmp_path):
    report = lint(copy("extension-invalid", tmp_path))
    dangerous, *_ = findings(report, "hooks-dangerous")
    assert dangerous[0] == "remote/hooks/hooks.json"
    (credential,) = findings(report, "mcp-valid-json")
    assert credential[0] == "remote/gemini-extension.json"
    assert "'httpUrl' must not contain user information" in credential[2]
    assert {name for name, *_ in findings(report, "content-weak-language")} == {"remote/TOOLS.md"}

    prohibited = findings(
        lint(tmp_path / "extension-invalid", "--rule", "mcp-prohibited"), "mcp-prohibited"
    )
    assert "remote/gemini-extension.json" in {name for name, *_ in prohibited}


@pytest.mark.parametrize(
    "text", ["{not json", "[]", '"text"', '{"name": "a", "version": "1.0.0", "x": NaN}']
)
def test_unreadable_manifest_is_one_finding(tmp_path, text):
    (tmp_path / "gemini-extension.json").write_text(text, encoding="utf-8")
    report = lint(tmp_path)
    assert [v["rule_id"] for v in report["violations"]] == [RULE]


def test_templates_installed_copies_and_excluded_manifests_are_left_alone(tmp_path):
    template = {"name": "{{name}}", "version": "${VERSION}", "contextFileName": "{{name}}.md"}
    (tmp_path / "gemini-extension.json").write_text(json.dumps(template), encoding="utf-8")
    source = FIXTURES / "extension-invalid" / "extensions"
    shutil.copytree(source / "deploy", tmp_path / ".gemini" / "extensions" / "deploy")
    shutil.copytree(source / "search", tmp_path / "excluded" / "search")
    (tmp_path / ".skillsaw.yaml").write_text('exclude: ["excluded/**"]\n', encoding="utf-8")
    assert lint(tmp_path)["violations"] == []


@pytest.mark.parametrize(
    "server, usable",
    [
        ({"command": " "}, False),
        ({"command": ["node", "server.js"]}, False),
        ({"tcp": True}, False),
        ({"tcp": 8080}, True),
        ({"url": "https://tools.example.com/sse"}, True),
    ],
)
def test_transport_must_be_a_usable_value(tmp_path, server, usable):
    manifest = {"name": "tools", "version": "1.0.0", "mcpServers": {"tools": server}}
    (tmp_path / "gemini-extension.json").write_text(json.dumps(manifest), encoding="utf-8")
    messages = [message for *_, message in findings(lint(tmp_path), RULE)]
    assert ("no transport" in " ".join(messages)) is not usable


def test_content_paths_do_not_reclassify_extension_files(tmp_path):
    repo = copy("extension-valid", tmp_path)
    context = RepositoryContext(repo, content_paths=["**/*"])
    names = {block.path.name: type(block) for block in context.lint_tree.find(ContentBlock)}
    assert names["RELEASES.md"] is GeminiMdBlock
    assert not {"gemini-extension.json", "hooks.json"} & set(names)


@pytest.mark.parametrize(
    "value, expected",
    [
        ({"path": "GEMINI.md"}, ["'contextFileName' must be a string or a list of strings"]),
        ([7], ["'contextFileName' must be a string or a list of strings"]),
        ("docs", ["'contextFileName' points at a missing file: 'docs'"]),
        (False, []),
    ],
)
def test_context_file_name_must_name_files(tmp_path, value, expected):
    (tmp_path / "docs").mkdir()
    manifest = {"name": "tools", "version": "1.0.0", "contextFileName": value}
    (tmp_path / "gemini-extension.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert [message for *_, message in findings(lint(tmp_path), RULE)] == expected

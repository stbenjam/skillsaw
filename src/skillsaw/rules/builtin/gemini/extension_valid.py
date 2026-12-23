"""
Rule: gemini-extension-valid
"""

import re
from pathlib import Path
from typing import Any, Iterator, List, Optional, Tuple

from skillsaw.blocks import GeminiExtensionBlock
from skillsaw.context import RepositoryContext, RepositoryType
from skillsaw.diagnostics import safe_display
from skillsaw.formats import gemini
from skillsaw.paths import safe_is_file
from skillsaw.rule import Rule, RuleViolation, Severity

#: The core of a semantic version, with any prerelease or build suffix.
_SEMVER = re.compile(r"v?\d+\.\d+\.\d+([-+][0-9A-Za-z.+-]+)?")

#: Marks a template variable or a value Gemini fills in at load time.
_TEMPLATE_MARKERS = ("${", "{{", "<")

_Finding = Tuple[str, Optional[Severity]]


def _is_templated(value: str) -> bool:
    return any(marker in value for marker in _TEMPLATE_MARKERS)


class GeminiExtensionValidRule(Rule):
    """Validate gemini-extension.json against Gemini CLI's extension loader"""

    since = "0.23.0"
    repo_types = frozenset({RepositoryType.GEMINI})

    @property
    def rule_id(self) -> str:
        return "gemini-extension-valid"

    @property
    def description(self) -> str:
        return "gemini-extension.json must be a manifest Gemini CLI can load"

    def default_severity(self) -> Severity:
        return Severity.ERROR

    def check(self, context: RepositoryContext) -> List[RuleViolation]:
        violations: List[RuleViolation] = []
        for block in context.lint_tree.find(GeminiExtensionBlock):
            if block.parse_error:
                violations.append(
                    self.violation(f"Invalid JSON: {block.parse_error}", file_path=block.path)
                )
                continue
            for message, severity in self._check_manifest(block.raw_data, block.path.parent):
                violations.append(self.violation(message, file_path=block.path, severity=severity))
        return violations

    def _check_manifest(self, data: Any, directory: Path) -> Iterator[_Finding]:
        """Yield each defect with its severity; ``None`` is the rule's own."""
        if not isinstance(data, dict):
            yield "Extension manifest must be a JSON object", None
            return

        for field in ("name", "version"):
            value = data.get(field)
            if not value:
                yield f"Missing required '{field}' — Gemini CLI does not load the extension", None
            elif not isinstance(value, str):
                yield f"'{field}' must be a string", None
            elif _is_templated(value):
                continue
            elif field == "name" and not gemini.EXTENSION_NAME.fullmatch(value):
                yield (
                    f"Extension name '{safe_display(value)}' may only contain letters, numbers "
                    "and dashes — Gemini CLI does not load it otherwise",
                    None,
                )
            elif field == "version" and not _SEMVER.fullmatch(value):
                yield (
                    f"'version' is not a semantic version such as 1.0.0: '{safe_display(value)}'",
                    self.scope_severity(Severity.WARNING),
                )

        yield from self._check_context_files(data, directory)
        yield from self._check_mcp_servers(data.get("mcpServers"))

    def _check_context_files(self, data: dict, directory: Path) -> Iterator[_Finding]:
        declared = data.get("contextFileName")
        # Gemini reads any falsy value as "not set" and uses the default.
        if not declared:
            return
        entries = declared if isinstance(declared, list) else [declared]
        if not all(isinstance(entry, str) for entry in entries):
            yield "'contextFileName' must be a string or a list of strings", None
        for name in gemini.context_file_names(data):
            if _is_templated(name):
                continue
            shown = safe_display(name)
            if gemini.escapes_extension(name):
                yield (
                    f"'contextFileName' must stay inside the extension: '{shown}' is ignored",
                    None,
                )
            elif not safe_is_file(directory / name):
                yield (
                    f"'contextFileName' points at a missing file: '{shown}'",
                    self.scope_severity(Severity.WARNING),
                )

    def _check_mcp_servers(self, servers: Any) -> Iterator[_Finding]:
        if servers is None:
            return
        if not isinstance(servers, dict):
            yield "'mcpServers' must be an object mapping server names to settings", None
            return
        for name, server in servers.items():
            shown = safe_display(name)
            if not isinstance(server, dict):
                yield f"MCP server '{shown}' must be an object", None
            elif not gemini.has_transport(server):
                yield (
                    f"MCP server '{shown}' has no transport — set 'command' for a local server "
                    "or 'url' for a remote one",
                    None,
                )

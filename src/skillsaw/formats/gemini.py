"""Gemini CLI extensions: ``gemini-extension.json`` and the files beside it.

Pinned to google-gemini/gemini-cli at ``2c4e541c`` (2026-12-22):
``loadExtensionConfig``, ``validateContextFilePath`` and
``loadExtensionHooks`` in ``packages/cli/src/config/extension-manager.ts``,
plus ``packages/cli/src/commands/extensions/validate.ts``.
"""

import re
from typing import Any, List

from skillsaw.paths import is_absolute_path
from skillsaw.utils import is_finite_number

EXTENSION_MANIFEST = "gemini-extension.json"
TOOL_DIR_NAME = ".gemini"
DEFAULT_CONTEXT_FILE = "GEMINI.md"

#: The loader refuses an extension whose name has any other character.
EXTENSION_NAME = re.compile(r"[a-zA-Z0-9-]+")

#: One of these must name how to reach an MCP server.
MCP_TRANSPORT_FIELDS = ("command", "url", "httpUrl", "tcp")


def has_transport(server: dict) -> bool:
    """Whether *server* names a transport Gemini can use.

    Every field takes a non-blank string, and ``tcp`` also takes a port number.
    """
    if is_finite_number(server.get("tcp")):
        return True
    values = (server.get(field) for field in MCP_TRANSPORT_FIELDS)
    return any(isinstance(value, str) and value.strip() for value in values)


def context_file_names(manifest: Any) -> List[str]:
    """Context files the manifest names, or the default when it names none."""
    declared = manifest.get("contextFileName") if isinstance(manifest, dict) else None
    if not declared:
        return [DEFAULT_CONTEXT_FILE]
    names = declared if isinstance(declared, list) else [declared]
    return [name for name in names if isinstance(name, str) and name]


def escapes_extension(name: str) -> bool:
    """Whether Gemini ignores a context path because it could leave the extension."""
    return is_absolute_path(name) or ".." in name

"""Gemini CLI extension blocks."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import ClassVar, Mapping, Optional, Tuple

from .json_config import HooksBlock, JsonConfigBlock, McpBlock, McpShapeDeferral


@dataclass(eq=False)
class GeminiExtensionBlock(JsonConfigBlock):
    """``gemini-extension.json``, the manifest at an extension's root."""

    category: str = "gemini-extension"
    # ``JSON.parse`` refuses ``NaN`` and keeps the last of two equal keys.
    strict_json: ClassVar[bool] = True
    duplicate_keys_fatal: ClassVar[bool] = False

    def tree_label(self) -> str:
        return f"{self.path.name} (gemini extension)"


@dataclass(eq=False)
class GeminiExtensionMcpBlock(McpBlock):
    """The ``mcpServers`` map of a ``gemini-extension.json``.

    Gemini infers the transport from which field is present and adds
    ``httpUrl`` and ``tcp``, so ``gemini-extension-valid`` checks the shape.
    The credential and policy rules still read every server.
    """

    allow_bare_server_map: ClassVar[bool] = False
    claude_builtins_reserved: ClassVar[bool] = False
    strict_json: ClassVar[bool] = True
    duplicate_keys_fatal: ClassVar[bool] = False
    connection_url_keys: ClassVar[Tuple[str, ...]] = ("url", "httpUrl")
    credential_maps: ClassVar[Tuple[Tuple[str, bool], ...]] = (
        ("env", False),
        ("headers", True),
        ("oauth", False),
    )
    credential_key_aliases: ClassVar[Mapping[str, str]] = MappingProxyType(
        {"clientSecret": "client_secret"}
    )
    shape_deferral: ClassVar[Optional[McpShapeDeferral]] = McpShapeDeferral(
        syntax_error_rule="gemini-extension-valid"
    )

    def tree_label(self) -> str:
        return f"{self.path.name} (gemini extension MCP)"


@dataclass(eq=False)
class GeminiExtensionHooksBlock(HooksBlock):
    """An extension's ``hooks/hooks.json``, in Claude's nested shape."""

    def tree_label(self) -> str:
        return f"{self.path.name} (gemini extension hooks)"

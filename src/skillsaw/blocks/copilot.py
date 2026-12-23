"""GitHub Copilot repository hooks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Dict, List

from .json_config import HookEventConfig, HooksBlock, parse_hooks_events


@dataclass(eq=False)
class CopilotHooksBlock(HooksBlock):
    """One file from ``.github/hooks/``, run by Copilot CLI and the cloud agent.

    Handlers sit directly under their event and ``type`` defaults to
    ``command``. Claude's nested ``{matcher, hooks: [...]}`` groups are read
    as well, because Copilot accepts them. VS Code parses the file as JSONC,
    so a comment or duplicate key must not hide a command from the scanners.
    """

    jsonc: ClassVar[bool] = True
    duplicate_keys_fatal: ClassVar[bool] = False

    def tree_label(self) -> str:
        return f"{self.path.name} (copilot hooks)"

    @property
    def events(self) -> Dict[str, List[HookEventConfig]]:
        return parse_hooks_events((self.raw_data or {}).get("hooks"), default_type="command")

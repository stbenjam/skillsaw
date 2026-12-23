"""GitHub Copilot repository hooks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Dict, List

from .json_config import HookEventConfig, HookHandler, HooksBlock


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
    #: A file shared with another host still holds handlers only Copilot reads.
    distinct_dialect: ClassVar[bool] = True

    def tree_label(self) -> str:
        return f"{self.path.name} (copilot hooks)"

    @property
    def events(self) -> Dict[str, List[HookEventConfig]]:
        hooks = (self.raw_data or {}).get("hooks")
        result: Dict[str, List[HookEventConfig]] = {}
        for event, entries in hooks.items() if isinstance(hooks, dict) else ():
            for entry in entries if isinstance(entries, list) else ():
                if not isinstance(entry, dict):
                    continue
                # Only a list makes an entry a group. Any other ``hooks`` value
                # leaves it a handler whose command still has to be scanned.
                if isinstance(entry.get("hooks"), list):
                    config = HookEventConfig.from_dict(entry, default_type="command")
                else:
                    matcher = entry.get("matcher")
                    config = HookEventConfig(
                        matcher=matcher if isinstance(matcher, str) and matcher else ".*",
                        handlers=[HookHandler.from_dict(entry, default_type="command")],
                    )
                result.setdefault(event, []).append(config)
        return result

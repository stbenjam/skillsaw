"""GitHub Copilot repository hooks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Dict, List

from skillsaw.formats import copilot

from .json_config import HookEventConfig, HookHandler, HooksBlock

_HANDLER_PAYLOAD_FIELDS = frozenset(
    key for fields in copilot.HOOK_PAYLOAD_FIELDS.values() for key in fields
)


def _normalize_copilot_handler_type(handler: HookHandler) -> None:
    if not handler.type:
        handler.type = "command"


def _entry_declares_handler(entry: dict) -> bool:
    return any(key in entry for key in _HANDLER_PAYLOAD_FIELDS)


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
                # A group can carry a ``hooks`` list alongside top-level
                # handler fields (including an empty ``hooks: []`` decoy), so
                # scan the nested handlers and any top-level payload too.
                if isinstance(entry.get("hooks"), list):
                    config = HookEventConfig.from_dict(entry, default_type="command")
                    for handler in config.handlers:
                        _normalize_copilot_handler_type(handler)
                    if config.handlers:
                        result.setdefault(event, []).append(config)
                    if not _entry_declares_handler(entry):
                        continue
                matcher = entry.get("matcher")
                handler = HookHandler.from_dict(entry, default_type="command")
                _normalize_copilot_handler_type(handler)
                result.setdefault(event, []).append(
                    HookEventConfig(
                        matcher=matcher if isinstance(matcher, str) and matcher else ".*",
                        handlers=[handler],
                    )
                )
        return result

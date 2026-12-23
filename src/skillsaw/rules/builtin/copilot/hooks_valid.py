"""
Rule: copilot-hooks-valid
"""

from typing import Any, Iterator, List, Optional, Tuple

from skillsaw.blocks import CopilotHooksBlock
from skillsaw.context import RepositoryContext, RepositoryType
from skillsaw.diagnostics import safe_display
from skillsaw.formats import copilot
from skillsaw.rule import Rule, RuleViolation, Severity

#: How many locations or names a consolidated finding lists.
_MAX_EXAMPLES = 4

_ALL_PAYLOAD_FIELDS = frozenset(
    key for fields in copilot.HOOK_PAYLOAD_FIELDS.values() for key in fields
)

_Finding = Tuple[str, Optional[Severity]]


def _examples(items: List[str]) -> str:
    shown = ", ".join(items[:_MAX_EXAMPLES])
    hidden = len(items) - _MAX_EXAMPLES
    return f"{shown} and {hidden} more" if hidden > 0 else shown


class CopilotHooksValidRule(Rule):
    """Validate the structure of .github/hooks/*.json"""

    since = "0.24.0"
    repo_types = frozenset({RepositoryType.COPILOT})

    config_schema = {
        "extra-events": {
            "type": "list",
            "default": [],
            "description": (
                "Additional hook event names to accept, for events newer than "
                "this skillsaw release"
            ),
        },
    }

    @property
    def rule_id(self) -> str:
        return "copilot-hooks-valid"

    @property
    def description(self) -> str:
        return "Copilot hook files must use known events and handlers Copilot can run"

    def default_severity(self) -> Severity:
        return Severity.ERROR

    def check(self, context: RepositoryContext) -> List[RuleViolation]:
        violations: List[RuleViolation] = []
        for block in context.lint_tree.find(CopilotHooksBlock):
            if block.parse_error:
                violations.append(
                    self.violation(f"Invalid JSON: {block.parse_error}", file_path=block.path)
                )
                continue
            for message, severity in self._check_document(block.raw_data):
                violations.append(self.violation(message, file_path=block.path, severity=severity))
        return violations

    def _check_document(self, data: Any) -> Iterator[_Finding]:
        """Yield each defect with its severity; ``None`` is the rule's own."""
        if not isinstance(data, dict):
            yield "Hook file must be a JSON object", None
            return

        if "version" not in data:
            yield (
                f"Missing 'version' — Copilot's hooks reference requires "
                f'"version": {copilot.HOOKS_VERSION}',
                self.scope_severity(Severity.INFO),
            )
        elif isinstance(data["version"], bool) or data["version"] != copilot.HOOKS_VERSION:
            yield (
                f"'version' must be the number {copilot.HOOKS_VERSION}, got "
                f"{safe_display(repr(data['version']))}",
                None,
            )

        misplaced = sorted(copilot.HOOK_EVENTS.intersection(data))
        if misplaced:
            yield (
                f"Hook event outside the 'hooks' object never runs: {_examples(misplaced)}",
                self.scope_severity(Severity.WARNING),
            )
        if "hooks" not in data:
            if not misplaced:
                yield (
                    "Missing 'hooks' object, so this file configures no hook",
                    self.scope_severity(Severity.WARNING),
                )
            return
        hooks = data["hooks"]
        if not isinstance(hooks, dict):
            yield "'hooks' must be an object mapping event names to handler arrays", None
            return

        yield from self._check_events(hooks)

    def _check_events(self, hooks: dict) -> Iterator[_Finding]:
        known = copilot.HOOK_EVENTS
        extra = self.setting("extra-events")
        if isinstance(extra, list):
            known = known.union(event for event in extra if isinstance(event, str))
        unknown = [safe_display(event) for event in hooks if event not in known]
        if unknown:
            yield (
                f"Unknown hook event {_examples(unknown)} — check the spelling or list "
                "a newer event under 'extra-events'",
                None,
            )

        not_arrays: List[str] = []
        not_objects: List[str] = []
        hybrid_entries: List[str] = []
        bad_types: List[str] = []
        no_payload: List[str] = []
        unsupported_prompts: List[str] = []
        for event, entries in hooks.items():
            name = safe_display(event)
            if not isinstance(entries, list):
                not_arrays.append(name)
                continue
            for index, entry in enumerate(entries):
                if (
                    isinstance(entry, dict)
                    and isinstance(entry.get("hooks"), list)
                    and any(key in entry for key in _ALL_PAYLOAD_FIELDS)
                ):
                    hybrid_entries.append(f"{name}[{index}]")
            for where, handler in self._handlers(name, entries):
                if not isinstance(handler, dict):
                    not_objects.append(where)
                    continue
                kind = handler.get("type", "command")
                fields = copilot.HOOK_PAYLOAD_FIELDS.get(kind) if isinstance(kind, str) else None
                if fields is None:
                    bad_types.append(f"{where} ({safe_display(repr(kind))})")
                elif not any(
                    isinstance(handler.get(key), str) and handler[key].strip() for key in fields
                ):
                    no_payload.append(f"{where} (set {' or '.join(self._suggested(kind))})")
                elif kind == "prompt" and event not in copilot.PROMPT_EVENTS:
                    unsupported_prompts.append(where)

        if not_arrays:
            yield f"Hook event must hold an array of handlers: {_examples(not_arrays)}", None
        if not_objects:
            yield f"Hook handler must be an object: {_examples(not_objects)}", None
        if hybrid_entries:
            yield (
                "Hook entry mixes a 'hooks' group with top-level handler fields: "
                f"{_examples(hybrid_entries)}",
                None,
            )
        if bad_types:
            accepted = ", ".join(copilot.HOOK_PAYLOAD_FIELDS)
            yield f"Unknown handler type, expected {accepted}: {_examples(bad_types)}", None
        if no_payload:
            yield f"Hook handler has nothing to run: {_examples(no_payload)}", None
        if unsupported_prompts:
            yield (
                "Prompt handler only runs on sessionStart, so Copilot ignores it here: "
                f"{_examples(unsupported_prompts)}",
                self.scope_severity(Severity.WARNING),
            )

    @staticmethod
    def _suggested(kind: str) -> Tuple[str, ...]:
        """The payload fields to name in a message, without the legacy ones."""
        if kind == "command":
            return ("'bash'", "'powershell'", "'command'", "'exec'")
        return tuple(f"'{key}'" for key in copilot.HOOK_PAYLOAD_FIELDS[kind])

    @staticmethod
    def _handlers(event: str, entries: list) -> Iterator[Tuple[str, Any]]:
        """Yield every handler, looking inside Claude-style matcher groups."""
        for index, entry in enumerate(entries):
            where = f"{event}[{index}]"
            if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
                for inner, handler in enumerate(entry["hooks"]):
                    yield f"{where}.hooks[{inner}]", handler
            else:
                yield where, entry

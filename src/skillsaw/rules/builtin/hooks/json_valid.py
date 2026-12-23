"""
Rule: claude-hooks-valid — the structure of a Claude Code hooks file.

Every vocabulary below is Claude Code's: the event list (``Setup``,
``InstructionsLoaded``, ``PermissionDenied``, ``TeammateIdle`` and the rest),
the handler types (``command``, ``http``, ``mcp_tool``, ``prompt``,
``agent``), and the per-handler fields (``url``, ``headers``,
``allowedEnvVars``, ``asyncRewake``, ``onFailure``, ``model``). No other
host reads that set — Codex runs only ``command`` and ``mcp_tool`` handlers on a shorter
event list, Muse Code, Cursor and Grok Build have their own — so the rule
iterates :class:`ClaudeHooksBlock` and leaves each of those to its own rule
(``codex-hooks-valid``, ``muse-hooks-valid``, ``cursor-hooks-valid``,
``grok-hooks-valid``).
"""

from typing import List

from skillsaw.rule import Rule, RuleViolation, Severity
from skillsaw.context import RepositoryContext
from skillsaw.diagnostics import safe_display
from skillsaw.formats.claude import HOOK_EVENTS
from skillsaw.utils import read_json_strict, read_text
from skillsaw.rules.builtin.content_analysis import ClaudeHooksBlock

# Valid hook handler types
_VALID_HOOK_TYPES = {"command", "http", "mcp_tool", "prompt", "agent"}

# Required fields per handler type
_TYPE_REQUIRED_FIELDS = {
    "command": {"command": str},
    "http": {"url": str},
    "mcp_tool": {"server": str, "tool": str},
    "prompt": {"prompt": str},
    "agent": {"prompt": str},
}

# Fields restricted to specific handler types (field -> set of valid types)
_TYPE_SPECIFIC_FIELDS = {
    "command": {"command"},
    "args": {"command"},
    "async": {"command"},
    "asyncRewake": {"command"},
    "shell": {"command"},
    "onFailure": {"command", "http", "mcp_tool"},
    "url": {"http"},
    "headers": {"http"},
    "allowedEnvVars": {"http"},
    "server": {"mcp_tool"},
    "tool": {"mcp_tool"},
    "input": {"mcp_tool"},
    "prompt": {"prompt", "agent"},
    "model": {"prompt", "agent"},
}

# Common optional field type validation
_OPTIONAL_FIELD_TYPES = {
    "args": list,
    "timeout": (int, float),
    "async": bool,
    "asyncRewake": bool,
    "once": bool,
    "if": str,
    "statusMessage": str,
    "shell": str,
    "headers": dict,
    "allowedEnvVars": list,
    "input": dict,
}

# Optional fields restricted to a fixed set of string values
_OPTIONAL_FIELD_CHOICES = {
    "onFailure": ("continue", "block"),
}


def _check_field_type(value, expected_type):
    """Check if value matches expected type, treating bool as distinct from int."""
    if expected_type is bool:
        return isinstance(value, bool)
    return isinstance(value, expected_type) and not isinstance(value, bool)


# JSON type names for parsed values, for messages.
_JSON_TYPE_NAMES = {
    type(None): "null",
    bool: "boolean",
    int: "number",
    float: "number",
    str: "string",
    list: "array",
    dict: "object",
}


def _format_type_name(expected_type):
    """Format expected type for error messages."""
    if isinstance(expected_type, tuple):
        return "/".join(t.__name__ for t in expected_type)
    return expected_type.__name__


class ClaudeHooksValidRule(Rule):
    """Check a Claude Code hooks.json against Claude Code's hook vocabulary.

    Iterates :class:`ClaudeHooksBlock` — a Claude plugin's
    ``hooks/hooks.json``, APM's compiled copy, and a dual-manifest
    (Claude + Codex) plugin's hooks file, whose established results are
    Claude's. Files only another host reads carry their own event names,
    handler types and fields, and are validated by that host's rule.
    """

    default_enabled = True

    aliases = ("hooks-json-valid",)

    @property
    def rule_id(self) -> str:
        return "claude-hooks-valid"

    @property
    def description(self) -> str:
        return "Claude Code hooks.json must be valid JSON with proper hook configuration structure"

    def default_severity(self) -> Severity:
        return Severity.ERROR

    def check(self, context: RepositoryContext) -> List[RuleViolation]:
        violations = []

        for block in context.lint_tree.find(ClaudeHooksBlock):
            if block.parse_error:
                violations.append(
                    self.violation(f"Invalid JSON: {block.parse_error}", file_path=block.path)
                )
                continue

            data = block.raw_data
            if data is None or not isinstance(data, dict):
                violations.append(
                    self.violation("hooks.json must be a JSON object", file_path=block.path)
                )
                continue

            # Keep the block lenient for shared command discovery. Claude's
            # parser rejects bare constants, but accepts numeric syntax such
            # as 1e400 that merely overflows Python's float. Inspect the source
            # tokens only; quoted mentions and duplicate keys remain valid.
            content = read_text(block.path) or ""
            if "NaN" in content or "Infinity" in content:
                _, token_error = read_json_strict(block.path, allow_duplicate_keys=True)
                if token_error:
                    violations.append(
                        self.violation(
                            f"Invalid JSON: {token_error} — Claude Code rejects the whole file, "
                            "so it loads no hooks",
                            file_path=block.path,
                        )
                    )
                    continue

            modules = data.get("modules", [])
            if (
                not isinstance(modules, list)
                or len(modules) > 1
                or len(block.module_paths) != len(modules)
            ):
                violations.append(
                    self.violation(
                        "'modules' must be an array with at most one non-empty path",
                        file_path=block.path,
                    )
                )
            elif "hooks" not in data and not modules:
                violations.append(
                    self.violation(
                        "hooks.json must contain a 'hooks' key or a hook module in 'modules'",
                        file_path=block.path,
                    )
                )
            if "hooks" not in data:
                continue

            raw_hooks = data["hooks"]
            if not isinstance(raw_hooks, dict):
                violations.append(
                    self.violation("'hooks' must be a JSON object", file_path=block.path)
                )
                continue

            for event_type, hook_configs in raw_hooks.items():
                if event_type not in HOOK_EVENTS:
                    violations.append(
                        self.violation(
                            f"Unknown event type '{event_type}'. Valid types: {', '.join(sorted(HOOK_EVENTS))}",
                            file_path=block.path,
                        )
                    )

                if not isinstance(hook_configs, list):
                    violations.append(
                        self.violation(
                            f"Event '{event_type}' must have an array of hook configurations",
                            file_path=block.path,
                        )
                    )
                    continue

                for idx, hook_config in enumerate(hook_configs):
                    if not isinstance(hook_config, dict):
                        violations.append(
                            self.violation(
                                f"Event '{event_type}[{idx}]' configuration must be an object",
                                file_path=block.path,
                            )
                        )
                        continue

                    if "matcher" in hook_config and not isinstance(hook_config["matcher"], str):
                        # Claude Code drops the whole entry, so none of its
                        # handlers run (`claude plugin validate`: "entry
                        # ignored at runtime"). Omit `matcher` to match all.
                        got = _JSON_TYPE_NAMES.get(type(hook_config["matcher"]), "value")
                        violations.append(
                            self.violation(
                                f"Event '{event_type}[{idx}].matcher' must be a string, "
                                f"got {got} — Claude Code ignores this entry and runs "
                                "none of its hooks",
                                file_path=block.path,
                            )
                        )

                    if "hooks" not in hook_config:
                        violations.append(
                            self.violation(
                                f"Event '{event_type}[{idx}]' must have a 'hooks' array",
                                file_path=block.path,
                            )
                        )
                        continue

                    hook_list = hook_config["hooks"]
                    if not isinstance(hook_list, list):
                        violations.append(
                            self.violation(
                                f"Event '{event_type}[{idx}].hooks' must be an array",
                                file_path=block.path,
                            )
                        )
                        continue

                    for hook_idx, hook in enumerate(hook_list):
                        if not isinstance(hook, dict):
                            violations.append(
                                self.violation(
                                    f"Event '{event_type}[{idx}].hooks[{hook_idx}]' must be an object",
                                    file_path=block.path,
                                )
                            )
                            continue

                        if "type" not in hook:
                            violations.append(
                                self.violation(
                                    f"Event '{event_type}[{idx}].hooks[{hook_idx}]' must have a 'type' field",
                                    file_path=block.path,
                                )
                            )
                            continue

                        hook_type = hook["type"]
                        hook_path = f"{event_type}[{idx}].hooks[{hook_idx}]"

                        # An unhashable ``type`` (list/dict) would raise
                        # TypeError in the set membership test — a rule
                        # crash that silences hook validation for every
                        # remaining block.
                        if not isinstance(hook_type, str) or hook_type not in _VALID_HOOK_TYPES:
                            # A dict value can carry a credentialed URL into
                            # text/JSON/SARIF output — redact like every
                            # manifest value.
                            violations.append(
                                self.violation(
                                    f"Event '{hook_path}' has invalid type "
                                    f"'{safe_display(hook_type)}'. "
                                    f"Valid types: {', '.join(sorted(_VALID_HOOK_TYPES))}",
                                    file_path=block.path,
                                )
                            )
                            continue

                        for field, expected_type in _TYPE_REQUIRED_FIELDS[hook_type].items():
                            if field not in hook:
                                violations.append(
                                    self.violation(
                                        f"Event '{hook_path}' of type '{hook_type}' "
                                        f"requires a '{field}' field",
                                        file_path=block.path,
                                    )
                                )
                            elif not _check_field_type(hook[field], expected_type):
                                type_name = _format_type_name(expected_type)
                                violations.append(
                                    self.violation(
                                        f"Event '{hook_path}' field '{field}' "
                                        f"must be a {type_name}",
                                        file_path=block.path,
                                    )
                                )

                        for field in hook:
                            if field in _TYPE_SPECIFIC_FIELDS:
                                valid_types = _TYPE_SPECIFIC_FIELDS[field]
                                if hook_type not in valid_types:
                                    violations.append(
                                        self.violation(
                                            f"Event '{hook_path}' field '{field}' "
                                            f"is only valid on types: "
                                            f"{', '.join(sorted(valid_types))}",
                                            file_path=block.path,
                                            severity=Severity.WARNING,
                                        )
                                    )

                        for field, expected_type in _OPTIONAL_FIELD_TYPES.items():
                            if field not in hook:
                                continue
                            if not _check_field_type(hook[field], expected_type):
                                type_name = _format_type_name(expected_type)
                                violations.append(
                                    self.violation(
                                        f"Event '{hook_path}' field '{field}' "
                                        f"must be a {type_name}",
                                        file_path=block.path,
                                    )
                                )

                        for field, choices in _OPTIONAL_FIELD_CHOICES.items():
                            # Claude Code ignores the field on other handler types.
                            if field not in hook or hook_type not in _TYPE_SPECIFIC_FIELDS[field]:
                                continue
                            value = hook[field]
                            if not isinstance(value, str) or value not in choices:
                                # Claude Code 2.1.357 refuses the hook on a
                                # command or http handler, but loads an
                                # mcp_tool one and ignores the value.
                                ignored = hook_type == "mcp_tool"
                                violations.append(
                                    self.violation(
                                        f"Event '{hook_path}' field '{field}' has "
                                        f"invalid value '{safe_display(value)}'. "
                                        f"Valid values: {', '.join(choices)}",
                                        file_path=block.path,
                                        severity=(
                                            self.scope_severity(Severity.WARNING)
                                            if ignored
                                            else None
                                        ),
                                    )
                                )

        return violations


# The class name this rule shipped under before 0.20.0 split it by host.
# Kept for third-party imports; the registry deduplicates by class identity,
# so binding a second name here adds no second rule.
HooksJsonValidRule = ClaudeHooksValidRule

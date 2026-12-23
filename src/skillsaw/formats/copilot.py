"""GitHub Copilot's repository hook files: ``.github/hooks/*.json``.

Read from the hooks reference on 2026-12-23
(https://docs.github.com/en/copilot/reference/hooks-configuration) and the
schema VS Code ships in ``promptSyntax/hookSchema.ts`` at ``25119fd2``.
"""

from .vscode import VSCODE_HOOK_COMMAND_FIELDS, VSCODE_HOOK_EVENTS

HOOKS_DIR_NAME = "hooks"
HOOKS_GLOB = "*.json"

#: Tooling manifests that sit beside hook scripts written in JavaScript.
NON_HOOK_FILENAMES = frozenset({"package.json", "package-lock.json", "tsconfig.json"})

HOOKS_VERSION = 1

#: Copilot's own camelCase names, then the PascalCase aliases it accepts.
HOOK_EVENTS = (
    frozenset(
        {
            "sessionStart",
            "sessionEnd",
            "userPromptSubmitted",
            "userPromptTransformed",
            "preToolUse",
            "postToolUse",
            "postToolUseFailure",
            "agentStop",
            "subagentStart",
            "subagentStop",
            "errorOccurred",
            "preCompact",
            "permissionRequest",
            "notification",
            # Undocumented, but in the hook schema of ``@github/copilot`` 1.0.60.
            "preMcpToolCall",
            "PreMcpToolCall",
            "PostToolUseFailure",
            "PermissionRequest",
            "Notification",
        }
    )
    | VSCODE_HOOK_EVENTS
)

#: The only events a ``prompt`` handler runs on.
PROMPT_EVENTS = frozenset({"sessionStart", "SessionStart"})

#: What each handler type runs or sends; one of the listed fields is required.
#: ``windows``, ``linux`` and ``osx`` come from VS Code's older Local format.
HOOK_PAYLOAD_FIELDS = {
    "command": (*VSCODE_HOOK_COMMAND_FIELDS, "exec"),
    "http": ("url",),
    "prompt": ("prompt",),
}

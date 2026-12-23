## Why

Copilot CLI and the Copilot cloud agent run the commands in
`.github/hooks/*.json` around the agent loop: when a session starts, before a
tool runs, after a tool finishes. A hook that is meant to block a dangerous
command protects nothing if Copilot cannot read it, and the mistake only shows
up at runtime.

This rule checks the shape. The commands themselves are scanned by
[`hooks-dangerous`](hooks-dangerous.md) and, when you want every hook
reviewed, [`hooks-prohibited`](hooks-prohibited.md).

## Severity

These stop a file or a hook from working and are errors:

- Invalid JSON (comments and trailing commas are accepted), or a document or `hooks` value that is not an object.
- A `version` other than the number `1`. Copilot rejects the entire file.
- An unknown event name. Its handlers never run unless the installed client supports the event.
- An event whose value is not an array, or a handler that is not an object.
- A `type` other than `command`, `http` or `prompt`. A missing `type` means
  `command`.
- A handler with nothing to run: a command handler needs `bash`, `powershell`,
  `command` or `exec`, an HTTP handler needs `url`, and a prompt handler needs
  `prompt`.

The rule warns about an event placed outside `hooks`, a file with no
`hooks` object, and a `prompt` handler on an event other than `sessionStart`.

A missing `version` is reported at `info`. Copilot's reference requires
`"version": 1`, while VS Code still reads files without it as its older hook
format.

A severity configured for the rule applies to all of these.

## Examples

**Bad**: an event outside `hooks`, and a handler with nothing to run:

```json
{
  "version": 1,
  "sessionStart": [{ "type": "command", "bash": "./scripts/setup.sh" }],
  "hooks": {
    "preToolUse": [{ "type": "command", "timeoutSec": 10 }]
  }
}
```

**Good**:

```json
{
  "version": 1,
  "hooks": {
    "sessionStart": [{ "type": "command", "bash": "./scripts/setup.sh" }],
    "preToolUse": [
      {
        "type": "command",
        "bash": "./scripts/check-tool.sh",
        "powershell": "./scripts/check-tool.ps1",
        "timeoutSec": 10
      }
    ]
  }
}
```

## How to fix

- Move every event under the top-level `hooks` object.
- Use an event name from the
  [hooks reference](https://docs.github.com/en/copilot/reference/hooks-configuration).
  If Copilot added it after this skillsaw release, list it under
  `extra-events`:

  ```yaml
  rules:
    copilot-hooks-valid:
      extra-events:
        - someNewEvent
  ```

- Give every handler the field its `type` runs.

## Scope

Only the repository root's `.github/hooks/*.json` is read, matching Copilot.
`package.json`, `package-lock.json` and `tsconfig.json` in that directory are
ignored. Matcher expressions, timeouts and hooks written inline in
`.github/copilot/settings.json` are not checked.

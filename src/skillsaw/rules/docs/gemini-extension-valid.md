## Why

`gemini-extension.json` is the manifest of a Gemini CLI extension. If it is
malformed, `gemini extensions install` fails, and an extension already linked
or installed stops loading. A context file with the wrong path is quieter: the
extension loads without its instructions and nothing says so.

The checks follow Gemini CLI's own loader and `gemini extensions validate`, so
you can catch these mistakes in CI without installing Gemini.

## Severity

Errors are defects that Gemini CLI or its validator rejects:

- The file is not a JSON object.
- `name` or `version` is missing.
- `name` has a character other than a letter, number or dash.
- `contextFileName` is not a string or a list of strings, is absolute, or
  contains `..`.
- `mcpServers` is not an object, or a server has no `command`, `url`,
  `httpUrl` or `tcp`.

Warnings are a `version` that is not a semantic version, and a
`contextFileName` that points at a missing file. The missing file is a warning
because some projects generate it before publishing.

A severity configured for the rule applies to both.

## Examples

**Bad**: an underscore in the name, no version, and a server with nothing to
start:

```json
{
  "name": "deploy_helper",
  "mcpServers": {
    "deployer": { "args": ["--region", "eu-west-1"] }
  }
}
```

**Good**:

```json
{
  "name": "deploy-helper",
  "version": "1.0.0",
  "contextFileName": "GEMINI.md",
  "mcpServers": {
    "deployer": {
      "command": "node",
      "args": ["${extensionPath}/dist/server.js", "--region", "eu-west-1"]
    }
  }
}
```

## How to fix

- Rename the extension using letters, numbers and dashes.
- Add a semantic `version`.
- Give every MCP server a `command` or a `url`.
- Correct the `contextFileName` path, which is relative to the manifest.

## Scope

Every `gemini-extension.json` in the repository is checked, except copies
installed under `.gemini/`. The context files it names, or `GEMINI.md` by
default, get the content rules, and its MCP servers and `hooks/hooks.json` get
the shared security rules. `settings`, `themes`, TOML commands and policies
are not checked.

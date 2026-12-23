## Why

An Antigravity plugin conventionally lives under a customization root at
`.agents/plugins/<name>/`, or the `.agent/`, `_agents/`, `_agent/` equivalents.
A `plugins.json` entry or inherited registry can also name a plugin elsewhere
in the repository. Both require `plugin.json`. A standalone package at the
lint root is also recognized when its manifest declares
`"$schema": "https://antigravity.google/schemas/v1/plugin.json"`.
Use `--type antigravity-plugin` to check an existing root manifest without
that declaration, including a malformed document. A collection with no root
manifest does not acquire a missing-root-manifest finding.

Measured against `agy` 1.1.25: a directory whose manifest does not parse is
not loaded as a plugin at all. Its skills, agents, commands, rules, hooks and MCP servers all go
unread, and the only trace is one line in the debug log.

That is why a type error here is an error rather than a style note: the cost
is the whole package, not the field.

The manifest is parsed as JSONC (with UTF-8 BOM stripping) into an object
with seven typed fields — `name`, `description`, `disabled`, `logo`,
`version`, `displayName` (also accepted under `display_name`) and `skills`.
Measured against `agy` 1.6.3, a wrong type in any of them fails the plugin.
Any string loads as `version`; semver is not enforced. Every other key, `$schema` and `author` included, is
discarded as unknown and the plugin still loads, so none of them is reported.

## Severity

**Errors** — the directory is not a plugin:

- `plugin.json` is missing, or is not a regular file.
- Invalid JSONC, or a non-JSON constant (`NaN`, `Infinity`, `-Infinity`).
- A non-null root that is not a JSON object.
- A type error on the effective value of any of the seven fields: `name`,
  `description`, `logo`, `version` and `displayName` / `display_name` must be
  strings, `disabled` a boolean, and `skills` a string or an array of strings. When both `displayName` and `display_name`
  are present, each key is checked independently.

**Warnings** — the plugin loads in place but cannot be installed:

- A `name` outside `[A-Za-z0-9_-]`, or one beginning with a dot.
  `agy plugin install` refuses `Bad Name`, `a/b`, `../esc` and `.hidden`;
  discovery does not.

**Info**:

- No canonical `name`. Runtime discovery falls back to the directory name.
  Add `name` for consistent behavior across consumers. The separate
  installer accepts capitalized `Name`, which the runtime ignores; this
  advisory does not claim every missing canonical name prevents installation.

## What is not reported

- **JSONC comments, trailing commas, and a UTF-8 BOM.** Since `agy` 1.5.11,
  the loader strips a leading UTF-8 BOM and accepts `//` line comments,
  `/* */` block comments, and trailing commas in `plugin.json`.
- **Duplicate keys and `displayName` beside `display_name`.** Since `agy`
  1.5.11, the loader decodes into `map[string]jsontext.Value`: for a repeated
  exact key, the last value wins; writing both `displayName` and
  `display_name` as strings also loads.
- **Unknown keys.** `$schema`, `author`, `homepage`, `license`, `keywords`,
  `icon`, `repository`, `category`, `tags`, `entrypoint` and everything else
  are discarded by the parser and cost nothing. A package written to the
  portable Agent Plugins schema and dropped into `.agents/plugins/` is
  claimed and loaded by Antigravity unchanged, and this rule says nothing
  about it.
- **A `$schema` value.** The URL the vendor tells authors to write,
  `https://antigravity.google/schemas/v1/plugin.json`, is 404, so there is
  nothing to dereference. The schema itself is published inline under
  "Full JSON Schema" at `https://antigravity.google/docs/cli/plugins/`,
  and is narrower than what `agy` loads — it lists only `name` and
  `description`, while `disabled` and `logo` load fine — so this rule
  follows the loader rather than the schema.
- **Capitalized fields.** Runtime fields match exactly: `Description`,
  `Disabled`, `Logo`, `Version` and `displayname` are unknown metadata. This
  exact-case map decoding differs from Antigravity's hooks, MCP and registry
  readers.
- **`disabled: true`.** It is the documented way to keep a plugin in the
  tree without loading it.
- **A `null` root, a `null` value, and an empty string in a string field.**
  A `null` root loads as an empty manifest, and `null` in a typed field
  decodes as its zero value, so `{"name": null}`, `{"name": ""}` and no
  `name` at all give the same finding and the same directory-name fallback.
  `disabled` is the exception — it is a boolean, and `""` there fails to
  unmarshal, so the directory is not a plugin.

## Examples

**Bad** — `name` written as a number, so nothing in the directory loads:

```json
{
  "name": 42,
  "description": "Berth allocation helpers"
}
```

**Good**:

```json
{
  "name": "berth-tools",
  "description": "Berth allocation helpers: a status command, an allocation reviewer, and the simulator MCP server.",
  "logo": "assets/berth-tools.png"
}
```

## How to fix

- Give `name` a string of letters, digits, `-` and `_`, matching the
  directory name.
- Give `description` a sentence saying when the plugin is worth loading —
  it is what a reader sees before the components.
- Write `disabled` as a boolean, not `"no"` or `0`.
- Quote `version` (`"1.2.0"`, not `1.2`) and `displayName`.

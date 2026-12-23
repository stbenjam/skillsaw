## Why

Claude Code reads `allowed-tools`, not `allowed_tools` or `allowedTools`. It
ignores a field it does not recognize and says nothing, so the mistake is easy
to miss:

- `allowed_tools` pre-approves nothing, and Claude asks for permission anyway.
- `user_invocable: false` leaves the skill in the `/` menu.
- `disable_model_invocation: true` leaves Claude free to start the skill.

Running Claude Code 2.1.354 with each of these spellings confirmed all three.
`argument-hint` and `disallowed-tools` follow its
[frontmatter reference](https://code.claude.com/docs/en/skills).

## What is checked

These fields, in an underscore or camelCase spelling Claude Code ignores:

- `allowed-tools`
- `disallowed-tools`
- `argument-hint`
- `disable-model-invocation`
- `user-invocable`

The rule reads skills and commands that Claude Code owns: those under
`.claude/`, and those in the `skills/` or `commands/` directory of a Claude
plugin. Other hosts have their own spellings. Qwen Code, for example, reads
`allowedTools`, so its skills are left alone.

There is no finding when:

- The correct spelling is also present. A skill shared with Qwen Code can carry
  both `allowed-tools` and `allowedTools`.
- The value is the default, as in `user_invocable: true`. The misspelling
  changes nothing.
- The key is `disallowedTools`, which Claude Code also reads.
- The field is `when_to_use`, which Claude Code documents with underscores.

## Examples

**Bad**:

```yaml
---
name: release
description: Cut a tagged release. Use when the release branch is ready.
allowed_tools: Bash(git tag *)
---
```

**Good**:

```yaml
---
name: release
description: Cut a tagged release. Use when the release branch is ready.
allowed-tools: Bash(git tag *)
---
```

## How to fix

Rename the field to the spelling in the message. There is no autofix, because
the rename switches on a setting that has had no effect so far. Check that the
tool list or invocation control is still what you want before you apply it.

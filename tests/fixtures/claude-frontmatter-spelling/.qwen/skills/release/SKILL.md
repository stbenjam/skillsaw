---
name: release
description: Cut a tagged release from Qwen Code. Use when the release branch is ready.
allowedTools:
  - run_shell_command(git tag)
---

# Cut a release

1. Confirm the changelog entry.
2. Tag the release commit.

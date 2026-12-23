---
name: triage
description: Triage a failing build. Use when CI is red on main.
allowed-tools: Bash(gh run view *)
allowedTools:
  - Bash(gh run view *)
user_invocable: true
disableModelInvocation: false
---

# Triage a build

1. Read the log of the first failing job.
2. Name the commit that introduced the failure.

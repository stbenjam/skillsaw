---
name: triage-flaky-test
description: Isolate an intermittent test failure. Use when CI fails and a retry passes.
---

# Triage a flaky test

1. Run the failing test alone 20 times and record the failure count.
2. Run it with its module to expose shared state.
3. Report the smallest command that reproduces the failure.

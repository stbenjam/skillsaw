---
name: deploy-check
description: Verify a Harbor release is live on every package mirror. Use after a release tag is pushed.
---
<!-- Generated from .agents. Do not edit. -->

# Deploy check

1. Read the mirror list from `config/mirrors.toml`.
2. For each mirror, fetch the package index and confirm the new version is
   listed.
3. Retry failed fetches gracefully, and then report each mirror that still
   lacks the version.

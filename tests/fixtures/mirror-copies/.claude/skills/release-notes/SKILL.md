---
name: release-notes
description: Draft release notes for a Harbor version from merged pull requests and the changelog fragments in changes/.
---
<!-- Generated from .agents. Do not edit. -->

# Release notes

1. List the pull requests merged since the previous tag with
   `git log --merges <previous-tag>..HEAD`.
2. Group the entries under the headings described in
   references/changelog-format.md.
3. Handle missing fragments gracefully and note each one in the draft.
4. Show the draft to the user before you write `CHANGELOG.md`.

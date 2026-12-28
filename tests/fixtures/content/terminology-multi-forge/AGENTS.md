# Agent Guidelines

diffguard is a static analyzer that reports dead code and duplicated logic
in changed files. It runs locally and in CI on both GitHub and GitLab.

## Workflow

- Run `cargo test --workspace` before you open a PR.
- Keep each PR focused on one change; split refactors from behavior changes.
- Update `CHANGELOG.md` in the same PR as the change it describes.

## CI integrations

The GitHub Action posts findings as review comments on the PR. The GitLab
template runs in merge request pipelines and posts the same findings as
merge request notes. Treat both integrations as first-class: a change to the
report format must land in both before release.

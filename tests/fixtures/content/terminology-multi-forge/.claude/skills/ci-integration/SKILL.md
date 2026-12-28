---
name: ci-integration
description: Set up diffguard in GitHub Actions or GitLab CI so it comments on changed files. Use when a user asks to add diffguard to their CI.
---

# CI integration

Detect the forge first: a `.github/workflows/` directory means GitHub, a
`.gitlab-ci.yml` file means GitLab.

## GitHub

1. Add the `diffguard/action` step to the workflow that runs on PR events.
2. Grant `pull-requests: write` so the action can comment on the PR.
3. Open a PR with the workflow change and confirm the first run comments.

## GitLab

1. Include the `diffguard.gitlab-ci.yml` template.
2. Restrict the job to merge request pipelines with
   `if: $CI_PIPELINE_SOURCE == "merge_request_event"`.
3. Store a project access token as `DIFFGUARD_GITLAB_TOKEN` so the job can
   post merge request notes.

Stop when the first pipeline on a test change posts a comment.

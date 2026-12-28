# diffguard

@AGENTS.md

## Reviewing changes

When asked to review a PR, run `diffguard --changed-since origin/main` and
summarize new findings only. Pre-existing findings belong in a separate
issue, not in the PR review.

## GitLab support

GitLab exposes the comparison commit as `CI_MERGE_REQUEST_DIFF_BASE_SHA`.
Read it when running in a merge request pipeline so the analysis covers the
same diff the reviewer sees. Never fall back to the default branch tip for a
merge request: it reports findings the author did not introduce.

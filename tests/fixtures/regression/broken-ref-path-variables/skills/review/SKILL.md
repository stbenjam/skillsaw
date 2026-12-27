---
name: review
description: Review a pull request by walking the review pipeline and running the lint script. Use when asked to review code changes.
---

# Review

Walk [the pipeline](${CLAUDE_SKILL_DIR}/pipeline.md) step by step, then run
[the lint script](${CLAUDE_PLUGIN_ROOT}/scripts/run.sh) on the changed files.

The [extra checklist][checklist] covers security-sensitive changes, and the
[full pipeline](${CLAUDE_SKILL_DIR}//pipeline.md) is the same file.

See [the steps](${CLAUDE_SKILL_DIR}/references/steps.md) for the detailed
walkthrough, and [the stage notes](${CLAUDE_SKILL_DIR}/notes:missing.md).

Re-read [the pipeline](${CLAUDE_SKILL_DIR}/pipline.md) before you reply.

When the findings are in, run [the triage job](${CLAUDE_SKILL_DIR}/jobs/triage.md).

[checklist]: ${CLAUDE_SKILL_DIR}/references/steps.md

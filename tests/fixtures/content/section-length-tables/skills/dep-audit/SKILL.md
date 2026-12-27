---
name: dep-audit
description: Audit a JavaScript or TypeScript workspace for unused, missing, and misplaced dependencies. Use when a user asks why the dependency audit failed, what an audit rule means, or how to clean up package.json files.
---

# Dependency audit

Run the audit from the workspace root and read the findings it prints.

1. Run `dep-audit check --format json` and collect the rule ids it reports.
2. Look up each rule id in [the rule catalogue](references/rules.md#catalogue).
3. Apply the fix the catalogue lists, then re-run the audit.
4. Stop when the audit exits 0, or ask the user before suppressing a finding.

Follow [the triage workflow](references/rules.md#triage-workflow) when a
finding looks wrong.

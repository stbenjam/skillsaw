## Why

Long, unbroken sections exceed the model's working-memory span for
a single topic. When a section runs past ~500 tokens, instructions
near its end compete with instructions near its start for the model's
attention — and the ones in the middle lose.

## What counts

The estimate covers a section's prose and lists. Code blocks and
markdown tables don't count. A table is already structured
for lookup (a rule catalogue, a flag reference), so splitting it under
more headings would make it harder to use. A section with long prose
beside a table still reports the prose estimate.

[`context-budget`](context-budget.md) includes tables in categories
with a configured limit. Set `limits.skill-ref` on that rule to budget
skill reference files.

## Examples

**Bad:**

A single `## Setup` section spanning 200 lines covering environment,
dependencies, database, Docker, and CI configuration.

**Good:**

```markdown
## Environment setup
...

## Database setup
...

## Docker
...
```

## How to fix

Split long sections into focused subsections, each under its own
heading one level deeper than the parent. Aim for roughly 10–30 lines
per subsection. A coding agent can add headings automatically.

## Tuning

Adjust the token threshold per section:

```yaml
rules:
  content-section-length:
    max-tokens: 800
```

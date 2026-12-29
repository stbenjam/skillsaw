## Why

Stating the same instruction multiple times doesn't improve model
adherence. Modern prompting guides (such as OpenAI's GPT-5.6 prompting guide)
recommend stating each instruction once clearly. Repetitive directives add
unnecessary tokens and can create conflicting nuances without improving
behavior. Every repeat also uses instruction budget that could be used for
other rules (see `content-instruction-budget`).

The rule detects three forms of repetition within a file.

- **Repeated directives** — two imperative lines that are identical or
  nearly identical after normalization (markdown stripped, lowercased).
- **Restated approval gates** — two lines that put an approval gate
  ("ask first/before", "wait for approval", "confirm before", "do not
  proceed without approval") on the same action, such as "Ask before
  force-pushing to a shared branch" and "Get explicit approval before you
  force-push a shared branch".
- **Restated policies** — two different lines that match one of your
  `extra-clusters`.

An approval gate covers the action its sentence names. The rule compares
the content words of the sentence around each gate phrase (following a
hard-wrapped sentence onto the next lines). It reports a gate only when it
shares at least half of the shorter action's words with an earlier gate,
and at least two words unless that action is a single word. Gates on
different actions ("ask before force-pushing", "wait for approval before
deleting production data") are separate gates, and keeping each one inline
at its risky step is good practice. A gate whose sentence names no action
("Wait for approval.") gates the step around it and is never compared.

Word overlap is an estimate. When both gates name inline code, they
must share at least one code span. This keeps `make lint` and `make test`
separate. When both specify numbers, such as ports, the numbers must
match too.

`min-line-distance` applies to directives and approval gates. By default,
the rule skips pairs less than four lines apart. It compares lines 1 and 5
even when they belong to the same wrapped sentence.

An `extra-clusters` entry declares that its patterns *are* the policy, so
any two lines that match one cluster are reported, whatever else the
lines say or how close they are.

Directives are compared line by line across sections within a file. All three
default to **info**. Deciding whether two similar instructions are redundant
or intentionally distinct is a developer choice, so the rule surfaces the
opportunity without failing a build. You can raise `severity` to `warning` or
`error` in `.skillsaw.yaml` for stricter enforcement; gate and cluster
restatements stay at info.

Intentional parallel structures (such as neighboring list items, parameterized code
examples, or section captions directly above code blocks) are excluded from comparison.

This differs from neighboring rules: `content-instruction-drift` compares whole sections
*across* files, whereas this rule compares individual directives *within* one file.


## Examples

**Bad (one directive stated twice, one gate stated two ways):**

```markdown
## Testing
- Run `make test` before every push.
- Run the integration suite in a clean checkout.

## Releases
- Run `make test` before every push.
- Ask before force-pushing to a shared branch.
- Record the release commit in the changelog.

## Recovery
- Get explicit approval before you force-push a shared branch.
```

**Good (each instruction stated once; one gate per risky action):**

```markdown
## Testing
- Run `make test` before every push (this covers releases too).

## Releases
- Ask before force-pushing to a shared branch.

## Cleanup
- Wait for approval before deleting production data.
```

## How to fix

1. Keep the statement in the most load-bearing location (usually the
   dedicated section) and delete the other occurrences.
2. For a restated gate, keep it at the step where the action happens.
3. If two sections genuinely need the reminder, make one of them a
   short pointer to the other instead of a restatement.

Tune the rule in `.skillsaw.yaml`:

```yaml
rules:
  content-repeated-directive:
    severity: warning            # default is info; raise it to fail a build
    similarity-threshold: 0.9    # (0-1]; higher = only near-verbatim repeats fire
    min-directive-words: 5       # ignore directives shorter than this
    min-line-distance: 4         # skip closer directives and approval gates
    similarity-max-directives: 1500  # cap on directives entering pairwise comparison
    gate-action-overlap: 0.75    # (0-1]; higher = gates must share more of their action
    extra-clusters:              # project-specific restatement clusters
      deploy-source:
        - '\b(?:deploy|ship)\s+(?:only|exclusively)\b'
```

`similarity-max-directives` caps the number of directives evaluated per file (default 1500),
and the number of approval gates compared per file. Custom policy clusters
compare each later match with the first and have no pairwise limit.
Raise this setting if you maintain exceptionally large instruction files.

Suppress an intentional repeat (e.g. a safety-critical reminder you
want in both places) with an inline directive:

```markdown
<!-- skillsaw-disable-next-line content-repeated-directive -->
- Run `make test` before every push.
```

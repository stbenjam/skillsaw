# Developing skillsaw

## Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip
- GNU Make

## Setup

```bash
make venv
```

This creates a `.venv/` virtualenv and installs skillsaw in editable mode with all dev dependencies (pytest, black, mypy).

## Running tests

```bash
make test           # full suite, parallel, no coverage
make test-coverage  # what CI's coverage job runs
```

Both targets run in parallel via pytest-xdist (`-n auto`). Tests run
against Python 3.11–3.14 in CI. Locally, your active Python version is used.

Most integration tests use `tests/cli_runner.py` to invoke the CLI in-process,
with arguments, streams, environment and working directory isolated for each call.
Tests that need import isolation, real stream encodings, TTY behavior or freshly
installed plugin discovery still launch separate interpreters.

Coverage instruments those remaining subprocesses through `[tool.coverage.run]
patch = ["subprocess"]` in `pyproject.toml` (coverage.py >=7.10). pytest-cov 7 no
longer instruments child processes automatically. No `COVERAGE_PROCESS_START` or
`sitecustomize.py` setup is needed. Coverage adds tracing overhead, so ordinary
local checks use `make test`; `make test-coverage` measures coverage explicitly.

## Formatting and linting

```bash
make format       # auto-format with black
make lint         # check formatting (CI uses this)
```

Black is configured for line-length 100 in `pyproject.toml`.

## VS Code pilot

The optional VS Code diagnostics pilot lives in `editors/vscode/`. Its
dependency-free runtime invokes the installed CLI. With Node.js 22+, run
`npm ci --ignore-scripts`, `npm run lint`, `npm test`, and
`xvfb-run -a npm run test:host` there to check the bridge and real VS Code
host; `npm run package` builds the locally installable VSIX. See the
[pilot README](editors/vscode/README.md#development-and-verification) for
the CLI override and supported limits. The publisher fixture is also covered
by the Python suite.

## Benchmarking

```bash
make benchmark                # time a lint of a synthetic repo (SCALE=tiny|small|medium|large)
make profile                  # cProfile hotspot report for the same lint
make benchmark-save           # save results to .benchmarks/baseline.json
make benchmark-compare        # re-run and fail if any phase regressed >25% vs the baseline
```

The harness lives in `benchmarks/`. It generates a deterministic synthetic
marketplace repo (plugins, skills, instruction files) and times each linting
phase — repository discovery, rule loading, lint tree construction, and rule
execution — plus per-rule wall time, so you can see exactly which rule got
slower. It uses the production linter pipeline, with cyclic GC paused during
rule execution and the separately timed tree build. Infrastructure failures
abort the run rather than becoming a successful baseline. `--repo PATH`
benchmarks a real repository instead:

```bash
.venv/bin/python3 benchmarks/bench.py --repo ../ai-helpers --repeats 5
```

Baselines record wall time, so only compare runs from the same machine.
Typical workflow when touching hot paths: `make benchmark-save` on main,
check out your branch, then `make benchmark-compare`.

## Regenerating generated files

```bash
make update       # regenerate everything: APM, example config, README docs, site content
```

**Always run `make update` before opening a PR.** This regenerates:
- `.skillsaw.yaml.example` — example config from builtin rules
- README.md — rule documentation table and Content Intelligence section
- `docs/index.md`, `docs/rules/`, `docs/cli.md`, `docs/research.md` — site
  content from rule metadata and long-form rule docs
  (`scripts/generate-site-content.py`)
- `.claude/rules/`, `.cursor/rules/`, `.github/instructions/`,
  `.github/copilot-instructions.md`, and `AGENTS.md` (codex/opencode) —
  APM-compiled instruction files for the targets in `apm.yml`
- `.agents/skills/` (shared, cross-client) and `.claude/skills/` — APM-managed
  skills. The four published product skills (`skillsaw-create-plugin`,
  `skillsaw-fix`, `skillsaw-lint`, `skillsaw-onboard`) live in top-level
  `skills/` (the plugin export) and are referenced as local-path deps in
  `apm.yml` so APM deploys them into the agent dirs — do not hand-edit or
  symlink them into `.claude/`

The `verify-update` CI check will fail if generated files are stale.

### Guarding against injected content

`make update` regenerates managed files in place but never *deletes* unmanaged
ones, so it cannot catch a PR that injects a new file into a managed agent
directory (`.claude/`, `.cursor/`, `.agents/`, `.github/instructions/`, …).
`make verify-apm` closes that gap: it regenerates the managed tree into a
throwaway scratch dir and diffs it against the working tree, failing on any
injected, hand-edited, or missing file. It is **non-destructive** — it never
writes into the working tree — so it is safe to run locally. The
`verify-update` CI job runs it after the `make update` staleness check.

## Writing new rules

See `.claude/rules/development.md` for the full guide. Key points:

- Subclass `Rule` in `src/skillsaw/rules/builtin/` — rules are discovered
  automatically; there is nothing to register (no import block, list, or
  config dict to edit)
- Defaults live on the class: `default_enabled` (`"auto"` by default, or
  `False` for opt-in; never `True` for new rules) and `default_severity()`.
  `LinterConfig.default()` is generated from these
- Set `repo_types` to control when `enabled: auto` fires
- Set `since` to the version on `main` (`src/skillsaw/__init__.py`), so configs pinned to an
  older version do not get the rule. A test rejects a later version. The release
  PR sets `since` on new rule IDs to the version that first ships them.
- Report line numbers in violations whenever possible
- Add tests in `tests/test_<category>.py`
- Run `make update` to regenerate docs

## Project structure

```
src/skillsaw/
├── __main__.py          # CLI entry point
├── config.py            # Config loading, rule enabling logic
├── context.py           # Stateful repository model and caches
├── repository_provenance.py  # Provenance/containment mixin for RepositoryContext
├── discovery/           # State-free Claude/Codex/Agent Plugins walks, detection, exclusions
├── linter.py            # Orchestration
├── rule.py              # Base Rule class
├── rules/builtin/       # All builtin rules
└── marketplace/         # Scaffolding CLI (skillsaw add)
```

## Review panel

The project includes a review panel skill for thorough PR review:

```
/skillsaw-review-panel 42             # review PR #42 (parallel by default)
/skillsaw-review-panel --serial 42    # cheaper serial mode
/skillsaw-review-panel                # review the current local branch
```

This runs 7 specialist reviewers (architecture, Python, security, QA, docs, ecosystem, slopinator) as parallel sub-agents plus an arbiter. Reviewing a PR posts a structured verdict as a PR comment; reviewing the current local branch prints the verdict instead. Use `--serial` for cheaper inline execution.

## Pre-PR checklist

1. `make test` — full test suite passes
2. `make lint` — formatting is clean
3. `make update` — generated files are current
4. `make verify-apm` — agent dirs match APM sources (no injected/unmanaged content)
5. Bump version via `scripts/bump-version.sh` (for releases)
6. Test against `openshift-eng/ai-helpers`: clone it, run `skillsaw`, ensure exit 0

### Website release notes

The site publishes GitHub releases under **Changelog**, with a page per release.
The Pages workflow refreshes these pages on site builds and when releases are
published, edited, or deleted. Local builds use the committed Markdown and need
no GitHub access. To refresh that snapshot:

```bash
gh api --paginate --slurp repos/stbenjam/skillsaw/releases > /tmp/skillsaw-releases.json
.venv/bin/python3 scripts/generate-changelog.py /tmp/skillsaw-releases.json
make build-site
```

Edit release notes on GitHub. The 0.20.0 migration guide is maintained in
`docs/includes/upgrading-0.20.md` and embedded in its release page by the generator.
The former `/upgrading-0.20/` URL redirects to that release page.

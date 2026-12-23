# APM (Agent Package Manager)

<!-- Repo-root-relative src/... and cross-reference paths below are intentionally kept as prose, not navigable links. -->
<!-- skillsaw-disable content-unlinked-internal-reference -->

## Upstream source(s)
- Repo: https://github.com/microsoft/apm — Microsoft's Agent Package Manager (npm-like
  dependency manager for AI agents).
- Docs / spec: https://microsoft.github.io/apm/

## What to check
- `apm.yml` manifest: required fields (skillsaw checks `name` and `version`, which the
  manifest reference calls "the only required fields") and any newly required keys.
- `.apm/` directory layout: primitive subdirectories skillsaw recognizes (`skills/`,
  `instructions/`, `prompts/`, `agents/`, `context/`, `memory/`, `hooks/`,
  `extensions/`) and any
  new package/primitive types (plugins, MCP servers).
- `apm.lock.yaml` lockfile shape (skillsaw does not yet validate it — note if that gains
  a required structure).

## skillsaw rules that map
Package `src/skillsaw/rules/builtin/apm/`:
- `apm-yaml-valid` — `apm/yaml_valid.py` (`apm.yml` exists + valid YAML + required fields)
- `apm-structure-valid` — `apm/structure_valid.py` (an existing `.apm/` contains a
  recognized primitive subdirectory; each `.apm/skills/*/` has a `SKILL.md`)

## Sync notes
- `yaml_valid.py` hand-copies the required-field list (`name`, `version`) and the
  non-empty-string requirement on both — re-check against the manifest spec.
  `description` is optional upstream; requiring it produced false positives
  (issue #472's sibling), so do not add it back without a spec change.
- `apm-yaml-valid` reports the first YAML anchor or alias. OpenAPM `req-mf-020`
  requires consumers to reject them, and `apm install --dry-run` 1.0.0 exits with
  "apm.yml must not use YAML anchors" (`src/apm_cli/models/manifest_io.py`). The
  same module rejects duplicate top-level keys, which skillsaw's YAML parser
  already reports. The CLI is on PyPI as `apm-cli`; probe claims in a scratch venv.
- Synced with v1.0.0 (2026-12-23). `.apm/` primitive directories are unchanged from
  v0.33.0. The singular `target:` key is deprecated with a warning from APM itself,
  so skillsaw does not repeat it.
- `structure_valid.py` hand-copies the expected `.apm/` subdirectory names — re-check
  against the current directory layout. `memory/` is absent from the user docs
  but released source (`apm_cli/primitives/discovery.py`, v0.33.0) discovers
  `.apm/memory/*.memory.md` as context primitives, so it stays recognized.
- Both rules gate on `context.has_apm`; they auto-enable only for APM repos.
- `has_apm` is true for a root `apm.yml` alone, which covers consumer manifests that
  only install dependencies. `structure_valid.py` therefore checks nothing unless an
  `.apm/` source directory exists (issue #472) — keep that distinction if the layout
  rules grow.

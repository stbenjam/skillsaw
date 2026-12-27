# Rule reference

Every rule the audit reports, grouped by workspace package. Rule ids take
the form `<package>/<rule>`; configure severities in `dep-audit.config.json`.

## Catalogue

Find the rule id from the audit output in the first column.

| Rule | Default | Detects | Fix |
|------|---------|---------|-----|
| `app/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `app` package | Remove it from `package.json` |
| `app/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `app` package | Remove it from `package.json` |
| `app/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `app` package | Add it to `dependencies` |
| `app/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `app` package | Move it to `dependencies` |
| `app/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `app` package | Keep the runtime entry and delete the other |
| `app/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `app` package | Declare the package that ships the binary |
| `app/unused-export` | warn | An exported symbol that no other module imports in the `app` package | Delete the export or mark it `@public` |
| `app/unused-file` | warn | A source file unreachable from any entry point in the `app` package | Delete the file or add it to `entry` |
| `app/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `app` package | Fix the path or the `paths` mapping |
| `app/circular-import` | warn | Two or more modules that import each other in the `app` package | Extract the shared code into a third module |
| `api/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `api` package | Remove it from `package.json` |
| `api/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `api` package | Remove it from `package.json` |
| `api/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `api` package | Add it to `dependencies` |
| `api/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `api` package | Move it to `dependencies` |
| `api/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `api` package | Keep the runtime entry and delete the other |
| `api/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `api` package | Declare the package that ships the binary |
| `api/unused-export` | warn | An exported symbol that no other module imports in the `api` package | Delete the export or mark it `@public` |
| `api/unused-file` | warn | A source file unreachable from any entry point in the `api` package | Delete the file or add it to `entry` |
| `api/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `api` package | Fix the path or the `paths` mapping |
| `api/circular-import` | warn | Two or more modules that import each other in the `api` package | Extract the shared code into a third module |
| `web/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `web` package | Remove it from `package.json` |
| `web/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `web` package | Remove it from `package.json` |
| `web/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `web` package | Add it to `dependencies` |
| `web/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `web` package | Move it to `dependencies` |
| `web/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `web` package | Keep the runtime entry and delete the other |
| `web/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `web` package | Declare the package that ships the binary |
| `web/unused-export` | warn | An exported symbol that no other module imports in the `web` package | Delete the export or mark it `@public` |
| `web/unused-file` | warn | A source file unreachable from any entry point in the `web` package | Delete the file or add it to `entry` |
| `web/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `web` package | Fix the path or the `paths` mapping |
| `web/circular-import` | warn | Two or more modules that import each other in the `web` package | Extract the shared code into a third module |
| `cli/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `cli` package | Remove it from `package.json` |
| `cli/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `cli` package | Remove it from `package.json` |
| `cli/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `cli` package | Add it to `dependencies` |
| `cli/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `cli` package | Move it to `dependencies` |
| `cli/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `cli` package | Keep the runtime entry and delete the other |
| `cli/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `cli` package | Declare the package that ships the binary |
| `cli/unused-export` | warn | An exported symbol that no other module imports in the `cli` package | Delete the export or mark it `@public` |
| `cli/unused-file` | warn | A source file unreachable from any entry point in the `cli` package | Delete the file or add it to `entry` |
| `cli/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `cli` package | Fix the path or the `paths` mapping |
| `cli/circular-import` | warn | Two or more modules that import each other in the `cli` package | Extract the shared code into a third module |
| `shared/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `shared` package | Remove it from `package.json` |
| `shared/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `shared` package | Remove it from `package.json` |
| `shared/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `shared` package | Add it to `dependencies` |
| `shared/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `shared` package | Move it to `dependencies` |
| `shared/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `shared` package | Keep the runtime entry and delete the other |
| `shared/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `shared` package | Declare the package that ships the binary |
| `shared/unused-export` | warn | An exported symbol that no other module imports in the `shared` package | Delete the export or mark it `@public` |
| `shared/unused-file` | warn | A source file unreachable from any entry point in the `shared` package | Delete the file or add it to `entry` |
| `shared/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `shared` package | Fix the path or the `paths` mapping |
| `shared/circular-import` | warn | Two or more modules that import each other in the `shared` package | Extract the shared code into a third module |
| `worker/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `worker` package | Remove it from `package.json` |
| `worker/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `worker` package | Remove it from `package.json` |
| `worker/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `worker` package | Add it to `dependencies` |
| `worker/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `worker` package | Move it to `dependencies` |
| `worker/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `worker` package | Keep the runtime entry and delete the other |
| `worker/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `worker` package | Declare the package that ships the binary |
| `worker/unused-export` | warn | An exported symbol that no other module imports in the `worker` package | Delete the export or mark it `@public` |
| `worker/unused-file` | warn | A source file unreachable from any entry point in the `worker` package | Delete the file or add it to `entry` |
| `worker/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `worker` package | Fix the path or the `paths` mapping |
| `worker/circular-import` | warn | Two or more modules that import each other in the `worker` package | Extract the shared code into a third module |
| `docs/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `docs` package | Remove it from `package.json` |
| `docs/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `docs` package | Remove it from `package.json` |
| `docs/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `docs` package | Add it to `dependencies` |
| `docs/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `docs` package | Move it to `dependencies` |
| `docs/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `docs` package | Keep the runtime entry and delete the other |
| `docs/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `docs` package | Declare the package that ships the binary |
| `docs/unused-export` | warn | An exported symbol that no other module imports in the `docs` package | Delete the export or mark it `@public` |
| `docs/unused-file` | warn | A source file unreachable from any entry point in the `docs` package | Delete the file or add it to `entry` |
| `docs/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `docs` package | Fix the path or the `paths` mapping |
| `docs/circular-import` | warn | Two or more modules that import each other in the `docs` package | Extract the shared code into a third module |
| `e2e/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `e2e` package | Remove it from `package.json` |
| `e2e/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `e2e` package | Remove it from `package.json` |
| `e2e/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `e2e` package | Add it to `dependencies` |
| `e2e/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `e2e` package | Move it to `dependencies` |
| `e2e/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `e2e` package | Keep the runtime entry and delete the other |
| `e2e/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `e2e` package | Declare the package that ships the binary |
| `e2e/unused-export` | warn | An exported symbol that no other module imports in the `e2e` package | Delete the export or mark it `@public` |
| `e2e/unused-file` | warn | A source file unreachable from any entry point in the `e2e` package | Delete the file or add it to `entry` |
| `e2e/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `e2e` package | Fix the path or the `paths` mapping |
| `e2e/circular-import` | warn | Two or more modules that import each other in the `e2e` package | Extract the shared code into a third module |
| `ui/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `ui` package | Remove it from `package.json` |
| `ui/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `ui` package | Remove it from `package.json` |
| `ui/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `ui` package | Add it to `dependencies` |
| `ui/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `ui` package | Move it to `dependencies` |
| `ui/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `ui` package | Keep the runtime entry and delete the other |
| `ui/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `ui` package | Declare the package that ships the binary |
| `ui/unused-export` | warn | An exported symbol that no other module imports in the `ui` package | Delete the export or mark it `@public` |
| `ui/unused-file` | warn | A source file unreachable from any entry point in the `ui` package | Delete the file or add it to `entry` |
| `ui/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `ui` package | Fix the path or the `paths` mapping |
| `ui/circular-import` | warn | Two or more modules that import each other in the `ui` package | Extract the shared code into a third module |
| `config/unused-dependency` | warn | A package in `dependencies` that no source file imports in the `config` package | Remove it from `package.json` |
| `config/unused-dev-dependency` | warn | A package in `devDependencies` that no script, config, or test imports in the `config` package | Remove it from `package.json` |
| `config/missing-dependency` | error | An import that resolves to a package not declared in `package.json` in the `config` package | Add it to `dependencies` |
| `config/misplaced-dev-dependency` | warn | A runtime import of a package declared only in `devDependencies` in the `config` package | Move it to `dependencies` |
| `config/duplicate-dependency` | warn | A package declared in both `dependencies` and `devDependencies` in the `config` package | Keep the runtime entry and delete the other |
| `config/unlisted-binary` | error | A `scripts` entry that calls a binary no declared package provides in the `config` package | Declare the package that ships the binary |
| `config/unused-export` | warn | An exported symbol that no other module imports in the `config` package | Delete the export or mark it `@public` |
| `config/unused-file` | warn | A source file unreachable from any entry point in the `config` package | Delete the file or add it to `entry` |
| `config/unresolved-import` | error | An import specifier the resolver cannot map to a file in the `config` package | Fix the path or the `paths` mapping |
| `config/circular-import` | warn | Two or more modules that import each other in the `config` package | Extract the shared code into a third module |

## Triage workflow

Treat every finding as real until the source proves otherwise. Open the file the
finding names, find the import or declaration it points at, and confirm the
audit read it as written before you change anything. Most reports that look
wrong come from an entry point the audit does not know about: a script that a
CI job runs directly, a config file a framework loads by convention, or a
worker that a deployment manifest starts by path. Check the `entry` list in
`dep-audit.config.json` first, and add the missing entry point there rather
than suppressing the finding, because a suppression hides the next real
problem in the same file as well.

When the entry points are complete and the finding still looks wrong, check
whether the import is dynamic. The audit follows `import()` calls with string
literals, but it cannot follow a specifier built at runtime from a variable,
so a plugin loader that reads module names from a config file will make every
plugin look unused. In that case list the plugin directory under `entry` with
a glob, and leave a comment in the config that names the loader, so the next
person who reads the config knows why the glob is there.

If a package is reported as unused but a tool loads it implicitly, such as a
Babel preset, an ESLint plugin, or a PostCSS plugin named only in a config
file, confirm that the config file is inside the audited workspace and that
its format is one the audit parses. Add the package to `ignoreDependencies`
only when the tool loads it from a location the audit cannot read, and write
the reason next to the entry. Once the audit exits 0 you are done with this
finding. Ask the user before you delete a file the audit reports as
unused when that file has commits from the last month, because recent work is
often not wired up yet rather than dead.

Workspaces add a second layer. A package that another workspace package
imports through its published name, rather than a relative path, needs a
`workspace:` range in the importing package's `package.json`; without one the
audit resolves the import against the registry and reports a missing
dependency even though the build succeeds through hoisting. Declare the
dependency explicitly instead of relying on hoisting, because a fresh install
with a stricter package manager will fail on the same import.

Report what you changed, which findings you suppressed and why, and any
finding you could not resolve, with the rule id and the file path, so the user
can decide whether to open an issue against the audit itself.

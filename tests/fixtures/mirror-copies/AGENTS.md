# Harbor CLI

Harbor is a command-line tool for publishing release artifacts to internal
package mirrors.

## Layout

- `src/` holds the CLI, one module per subcommand.
- `.agents/skills/` and `.agents/agents/` are the authored skills and
  reviewer agents. `scripts/sync-agents.sh` copies them into `.claude/` with
  a generated-file stamp; edit the `.agents/` originals, never the copies.

## Checks

Run `make test` before every push and `make lint` before opening a pull
request.

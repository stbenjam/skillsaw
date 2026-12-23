# GitHub Copilot hooks

Maps to `copilot-hooks-valid`. The vocabulary lives in `src/skillsaw/formats/copilot.py`.

## Upstream sources

- Hooks reference: <https://docs.github.com/en/copilot/reference/hooks-configuration>
- Copilot CLI changelog: <https://github.com/github/copilot-cli/blob/main/changelog.md>
- VS Code schema: `src/vs/workbench/contrib/chat/common/promptSyntax/hookSchema.ts` in
  `microsoft/vscode`

## What to check

- Compare the documented event names with `HOOK_EVENTS`.
- Compare the handler types and their required fields with `HOOK_PAYLOAD_FIELDS`.
- Check whether the format `version` is still `1`.

## Sync notes

- A missing `version` stays at `info`. The reference requires it, but 33 of 78 public files
  sampled on 2026-12-23 omit it and VS Code reads those as its older format. Raise the severity
  only with evidence that Copilot CLI or the cloud agent refuses such a file.
- Keep parsing the files as JSONC. VS Code does, and a parse error would hide the commands from
  `hooks-dangerous`.
- Matcher expressions, timeouts and hooks inline in `.github/copilot/settings.json` are left
  out on purpose.

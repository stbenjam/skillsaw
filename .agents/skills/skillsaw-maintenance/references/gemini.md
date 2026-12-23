# Gemini CLI extensions

Maps to `gemini-extension-valid`. The vocabulary lives in `src/skillsaw/formats/gemini.py`,
pinned to `google-gemini/gemini-cli` at `2c4e541c`.

## Upstream sources

- Extension reference:
  <https://github.com/google-gemini/gemini-cli/blob/main/docs/extensions/reference.md>
- Loader: `packages/cli/src/config/extension-manager.ts`, in `loadExtensionConfig`,
  `validateName` and `validateContextFilePath`
- Validator: `packages/cli/src/commands/extensions/validate.ts`

## What to check

- Compare the required fields and the name pattern with the loader.
- Compare the accepted transport fields with `MCP_TRANSPORT_FIELDS`.
- Check whether hooks still live in `hooks/hooks.json` rather than in the manifest.

## Sync notes

- A missing context file is a warning although `gemini extensions validate` fails on it. The
  loader skips the file silently, and some projects generate it before publishing.
- `httpUrl` is deprecated upstream. The rule accepts it without a finding because 32 of 48
  servers sampled on 2026-12-23 still used it.
- `settings`, `themes`, TOML commands, policies and `.gemini/settings.json` are left out on
  purpose.

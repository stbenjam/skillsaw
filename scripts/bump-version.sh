#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYPROJECT="$REPO_ROOT/pyproject.toml"
INIT_PY="$REPO_ROOT/src/skillsaw/__init__.py"

# Docs carrying an install pin that must track the released version. Historical
# "Since vX.Y.Z" lines under docs/rules/ are deliberately excluded -- only the
# pin patterns below are rewritten, never a bare version string.
PINNED_DOCS=(
    "$REPO_ROOT/README.md"
    "$REPO_ROOT/docs/ci.md"
    "$REPO_ROOT/docs/pre-commit.md"
    "$REPO_ROOT/docs/getting-started.md"
    "$REPO_ROOT/docs/plugins.md"
    "$REPO_ROOT/docs/custom-rules.md"
    "$REPO_ROOT/skills/skillsaw-create-plugin/SKILL.md"
    "$REPO_ROOT/skills/skillsaw-create-plugin/references/rule-authoring.md"
    "$REPO_ROOT/examples/plugins/skillsaw-example-plugin/pyproject.toml"
)

current_version=$(sed -n 's/^version = "\(.*\)"/\1/p' "$PYPROJECT")

if [[ -z "$current_version" ]]; then
    echo "Error: could not determine current version from $PYPROJECT" >&2
    exit 1
fi

if [[ $# -eq 1 ]]; then
    new_version="$1"
else
    IFS='.' read -r major minor patch <<< "$current_version"
    new_version="$major.$minor.$((patch + 1))"
fi

echo "Bumping version: $current_version -> $new_version"

# A rule added since the last release carries that release's version in
# `since`, because main has no later one. Move it to the version that ships
# it, so a config pinned to the old release does not get the rule.
python3 - "$REPO_ROOT" "$current_version" "$new_version" <<'PY'
import pathlib, re, subprocess, sys

root, current, new = sys.argv[1:4]
rules = pathlib.Path(root, 'src/skillsaw/rules/builtin')
since = re.compile(r'^(    since = )"' + re.escape(current) + '"', re.MULTILINE)
rule_id = re.compile(r'def rule_id\(self\)[^\n]*\n(?:\s*"""[^\n]*"""\n)?\s*return "([^"]+)"')


def git(*args):
    return subprocess.run(['git', '-C', root, *args], stdout=subprocess.DEVNULL).returncode


updates = []
for path in sorted(rules.rglob('*.py')):
    text = path.read_text(encoding='utf-8')
    if not since.search(text):
        continue
    if git('rev-parse', '-q', '--verify', f'refs/tags/v{current}'):
        sys.exit(f'Error: tag v{current} is missing; run git fetch --tags')
    classes = re.split(r'^(?=class )', text, flags=re.MULTILINE)
    for i, body in enumerate(classes):
        found = rule_id.search(body)
        if not since.search(body):
            continue
        if not found:
            sys.exit(f'Error: cannot read the rule id in {path}')
        if git('grep', '-qF', f'return "{found[1]}"', f'v{current}', '--', 'src/skillsaw/rules'):
            classes[i] = since.sub(rf'\g<1>"{new}"', body)
            print(f'  {found[1]}: since {new}')
    updates.append((path, ''.join(classes)))
for path, text in updates:
    path.write_text(text, encoding='utf-8')
PY

# Use python for portable in-place editing (works on both macOS and Linux).
# Both python programs are quoted heredocs with values passed as argv, so
# quotes, backticks, and $ in the source never reach the shell.
python3 - "$PYPROJECT" "$INIT_PY" "$current_version" "$new_version" <<'PY'
import re, sys

pyproject, init_py, current, new = sys.argv[1:5]
for path, pattern, repl in [
    (pyproject, r'^version = "' + re.escape(current) + '"', 'version = "' + new + '"'),
    (init_py, r'^__version__ = "' + re.escape(current) + '"', '__version__ = "' + new + '"'),
]:
    with open(path, encoding='utf-8') as f:
        text = f.read()
    text = re.sub(pattern, repl, text, count=1, flags=re.MULTILINE)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
PY

echo "Updated:"
echo "  $PYPROJECT"
echo "  $INIT_PY"

# Rewrite install pins in docs. Each file is optional -- docs get reorganized,
# and a missing file or absent pin is not an error.
for doc in "${PINNED_DOCS[@]}"; do
    [[ -f "$doc" ]] || continue
    python3 - "$doc" "$current_version" "$new_version" <<'PY'
import re, sys

path, current, new = sys.argv[1:4]
with open(path, encoding='utf-8') as f:
    text = original = f.read()
for pattern, repl in [
    (r'skillsaw==' + re.escape(current), 'skillsaw==' + new),
    (r"version: '" + re.escape(current) + "'", "version: '" + new + "'"),
    (r'rev: v' + re.escape(current), 'rev: v' + new),
    # Plugin dependency floors track the release so scaffolded plugins
    # never pin a version that does not exist (see test_release_metadata).
    # Prose like "requires skillsaw X or newer" is deliberately NOT
    # rewritten: it records the release that introduced an API, which
    # does not move.
    (r'skillsaw>=' + re.escape(current), 'skillsaw>=' + new),
]:
    text = re.sub(pattern, repl, text)
if text != original:
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    print('  ' + path)
PY
done

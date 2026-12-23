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
    (r'rev: v' + re.escape(current), 'rev: v' + new),
    (r"(?m)^    version: '" + re.escape(current) + "'$", "    version: '" + new + "'"),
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

# Restamp `since` on rules added since tag v<current_version> so repositories
# pinned to <current_version> do not unexpectedly enable newly shipped rules.
# Existing rule IDs keep their original `since` even when their files moved.
if [[ -d "$REPO_ROOT/src/skillsaw/rules/builtin" ]] \
    && git -C "$REPO_ROOT" rev-parse --verify "refs/tags/v${current_version}^{commit}" >/dev/null 2>&1 \
    && git -C "$REPO_ROOT" cat-file -e "v${current_version}:.skillsaw.yaml.example" 2>/dev/null; then
    python3 - "$REPO_ROOT" "$current_version" "$new_version" <<'PY'
import ast, re, subprocess, sys
from pathlib import Path

repo_root = Path(sys.argv[1])
current, new = sys.argv[2], sys.argv[3]

tagged_example = subprocess.check_output(
    ["git", "-C", str(repo_root), "show", f"v{current}:.skillsaw.yaml.example"],
    text=True,
)
released = set()
in_rules = False
for line in tagged_example.splitlines():
    if line == "rules:":
        in_rules = True
        continue
    if in_rules and line and not line[0].isspace() and not line.startswith("#"):
        in_rules = False
    if in_rules:
        m = re.match(r"^  ([a-z0-9][a-z0-9-]*):\s*$", line)
        if m:
            released.add(m.group(1))


def extract_rule_id(cls_node):
    for stmt in cls_node.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "rule_id"
                    and isinstance(stmt.value, ast.Constant)
                    and isinstance(stmt.value.value, str)
                ):
                    return stmt.value.value
        elif (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and stmt.target.id == "rule_id"
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            return stmt.value.value
        elif isinstance(stmt, ast.FunctionDef) and stmt.name == "rule_id":
            for sub in stmt.body:
                if (
                    isinstance(sub, ast.Return)
                    and isinstance(sub.value, ast.Constant)
                    and isinstance(sub.value.value, str)
                ):
                    return sub.value.value
    return None


def extract_since(cls_node):
    for stmt in cls_node.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if (
                    isinstance(target, ast.Name)
                    and target.id == "since"
                    and isinstance(stmt.value, ast.Constant)
                    and isinstance(stmt.value.value, str)
                ):
                    return stmt.lineno, stmt.value.value
        elif (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and stmt.target.id == "since"
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            return stmt.lineno, stmt.value.value
    return None, None


problems = []
builtin_dir = repo_root / "src" / "skillsaw" / "rules" / "builtin"
since_re = re.compile(r"""(['"])""" + re.escape(current) + r"""\1""")

for py in sorted(builtin_dir.rglob("*.py")):
    text = py.read_text(encoding="utf-8")
    tree = ast.parse(text, filename=str(py))
    lines = text.splitlines(keepends=True)
    updated_rules = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or not node.bases:
            continue
        rid = extract_rule_id(node)
        if rid is None or rid in released:
            continue
        lineno, since_val = extract_since(node)
        if since_val == new:
            continue
        if lineno is not None and since_val == current:
            replaced, count = since_re.subn(f'"{new}"', lines[lineno - 1], count=1)
            if count == 1:
                lines[lineno - 1] = replaced
                updated_rules.append(rid)
                continue
        rel = py.relative_to(repo_root)
        found_desc = f"since = {since_val!r}" if since_val is not None else "no 'since' attribute"
        problems.append(f"  {rid} ({rel}): has {found_desc}; expected {current!r} or {new!r}")
    if updated_rules:
        py.write_text("".join(lines), encoding="utf-8")
        print(f"  {py} (since -> {new}: {', '.join(updated_rules)})")

if problems:
    print(
        f"Error: new rule(s) added since v{current} could not be restamped to {new}:",
        file=sys.stderr,
    )
    for item in problems:
        print(item, file=sys.stderr)
    sys.exit(1)
PY
fi

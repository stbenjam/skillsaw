#!/bin/sh
# Mirror .agents/{skills,agents} into .claude/, stamping skill entry points and agents.
set -eu
for kind in skills agents; do
  rm -rf ".claude/$kind"
  mkdir -p ".claude/$kind"
  cp -R ".agents/$kind/." ".claude/$kind/"
done
find .claude/skills .claude/agents \( -name SKILL.md -o -path '.claude/agents/*.md' \) | while read -r f; do
  awk -v stamp="<!-- Generated from .agents. Do not edit. -->" \
    'NR > 1 && /^---$/ && !done { print; print stamp; done = 1; next } { print }' \
    "$f" > "$f.tmp" && mv "$f.tmp" "$f"
done

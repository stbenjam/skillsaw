"""Rule: claude-frontmatter-spelling"""

from pathlib import Path
from typing import Any, List, Optional

from skillsaw.blocks import CommandBlock, FrontmatterField, SkillBlock
from skillsaw.context import RepositoryContext, RepositoryType
from skillsaw.lint_target import SkillNode
from skillsaw.rule import Rule, RuleViolation, Severity

#: Canonical fields and the value
#: it assumes when the field is absent. From
#: https://code.claude.com/docs/en/skills; running Claude Code 2.1.354 showed
#: it ignoring other spellings of ``allowed-tools``, ``user-invocable`` and
#: ``disable-model-invocation``. ``when_to_use`` is absent
#: because its documented spelling has underscores.
_FIELDS = {
    "allowed-tools": None,
    "disallowed-tools": None,
    "argument-hint": None,
    "disable-model-invocation": False,
    "user-invocable": True,
}
# Claude Code also enforces this exact spelling on skills and commands.
_ALIASES = {"disallowedTools": "disallowed-tools"}
_BY_LETTERS = {field.replace("-", ""): field for field in _FIELDS}


def _intended_field(key: Any) -> Optional[str]:
    """The Claude Code field *key* misspells, or ``None``."""
    if not isinstance(key, str) or key in _FIELDS or key in _ALIASES:
        return None
    return _BY_LETTERS.get(key.replace("-", "").replace("_", "").lower())


def _restates_default(field: str, value: Any) -> bool:
    """Whether *value* is what Claude Code assumes anyway, so nothing is lost."""
    default = _FIELDS[field]
    if default is None:
        return False
    if value is None or (isinstance(value, str) and not value.strip()):
        return True
    # Claude Code also accepts 1/0 and the usual words for a boolean.
    spellings = {"true", "1", "yes", "on"} if default else {"false", "0", "no", "off"}
    return str(value).strip().lower() in spellings


class ClaudeFrontmatterSpellingRule(Rule):
    """Find skill and command fields Claude Code ignores because of their spelling"""

    since = "0.24.0"
    provenance_scope = "claude"
    repo_types = frozenset(
        {RepositoryType.DOT_CLAUDE, RepositoryType.SINGLE_PLUGIN, RepositoryType.MARKETPLACE}
    )

    @property
    def rule_id(self) -> str:
        return "claude-frontmatter-spelling"

    @property
    def description(self) -> str:
        return "Claude skill and command fields must use the hyphenated spelling Claude Code reads"

    def default_severity(self) -> Severity:
        return Severity.WARNING

    def check(self, context: RepositoryContext) -> List[RuleViolation]:
        violations: List[RuleViolation] = []
        for block in self.scoped_find(context, CommandBlock):
            violations.extend(self._check_block(block))
        for node in context.lint_tree.find(SkillNode):
            if self._is_claude_skill(context, node.path):
                for block in node.find(SkillBlock):
                    violations.extend(self._check_block(block))
        return violations

    @staticmethod
    def _is_claude_skill(context: RepositoryContext, skill: Path) -> bool:
        """Whether *skill* is in the ``skills/`` directory of something Claude owns.

        Stricter than ``provenance_scope``, which keeps unclaimed content:
        an unclaimed skill may belong to a host that reads another spelling.
        Check the resolved path too so ``.agents/skills/* -> .claude/skills/*``
        symlinks still validate their Claude-owned target.
        """
        for candidate in (skill, context.resolve_path(skill)):
            if candidate is None or candidate.parent.name != "skills":
                continue
            owner = candidate.parent.parent
            if owner.name == ".claude" or context.provenance(owner).claude:
                return True
        return False

    def _check_block(self, block: Any) -> List[RuleViolation]:
        frontmatter = {entry.name: entry.value for entry in block.find(FrontmatterField)}
        present = {_ALIASES.get(key, key) for key in frontmatter}
        ignored = [
            (key, field)
            for key, value in frontmatter.items()
            if (field := _intended_field(key)) is not None
            and field not in present
            and not _restates_default(field, value)
        ]
        if not ignored:
            return []
        fixes = ", ".join(f"'{key}' (use '{field}')" for key, field in ignored)
        return [
            self.violation(
                f"Claude Code ignores this frontmatter spelling: {fixes}",
                block=block,
                line=block.key_line(ignored[0][0]),
            )
        ]

"""Rule: claude-frontmatter-spelling"""

from pathlib import Path
from typing import Any, List, Optional

from skillsaw.blocks import CommandBlock, FrontmatterField, SkillBlock
from skillsaw.context import RepositoryContext, RepositoryType
from skillsaw.lint_target import SkillNode
from skillsaw.rule import Rule, RuleViolation, Severity

#: Fields Claude Code reads only in their hyphenated spelling, with the value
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
_BY_LETTERS = {field.replace("-", ""): field for field in _FIELDS}


def _intended_field(key: Any) -> Optional[str]:
    """The Claude Code field *key* misspells, or ``None``."""
    if not isinstance(key, str) or key in _FIELDS:
        return None
    return _BY_LETTERS.get(key.replace("-", "").replace("_", "").lower())


class ClaudeFrontmatterSpellingRule(Rule):
    """Find skill and command fields Claude Code ignores because of their spelling"""

    since = "0.23.0"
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
        for block in context.lint_tree.find(CommandBlock):
            violations.extend(self._check_block(context, block, block.provenance_dir()))
        for node in context.lint_tree.find(SkillNode):
            # Other hosts read their own spellings, so only a skill in the
            # ``skills/`` directory of something Claude Code owns counts.
            if node.path.parent.name != "skills":
                continue
            for block in node.find(SkillBlock):
                violations.extend(self._check_block(context, block, node.path.parent.parent))
        return violations

    def _check_block(
        self, context: RepositoryContext, block: Any, owner: Optional[Path]
    ) -> List[RuleViolation]:
        frontmatter = {entry.name: entry.value for entry in block.find(FrontmatterField)}
        ignored = [
            (key, field)
            for key, value in frontmatter.items()
            if (field := _intended_field(key)) is not None and field not in frontmatter
            # Restating the default changes nothing, however it is spelled.
            and (_FIELDS[field] is None or value is not _FIELDS[field])
        ]
        if not ignored or owner is None or not context.provenance(owner).claude:
            return []
        fixes = ", ".join(f"'{key}' (use '{field}')" for key, field in ignored)
        return [
            self.violation(
                f"Claude Code ignores this frontmatter spelling: {fixes}",
                block=block,
                line=block.key_line(ignored[0][0]),
            )
        ]

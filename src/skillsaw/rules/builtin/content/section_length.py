"""Content section length rule"""

from typing import List, Optional, Set

from skillsaw.rule import Rule, RuleViolation, Severity
from skillsaw.context import RepositoryContext
from skillsaw.rules.builtin.content_analysis import (
    gather_all_content_blocks,
)


class ContentSectionLengthRule(Rule):
    """Warn about overly long markdown sections"""

    since = "0.7.0"

    _CHARS_PER_TOKEN = 4

    config_schema = {
        "max-tokens": {
            "type": "int",
            "default": 500,
            "description": "Maximum estimated tokens per section before triggering a warning",
        },
    }

    @property
    def rule_id(self) -> str:
        return "content-section-length"

    @property
    def description(self) -> str:
        max_tokens = self.setting("max-tokens")
        return f"Warn about markdown sections longer than ~{max_tokens} tokens"

    def default_severity(self) -> Severity:
        return Severity.INFO

    @classmethod
    def _estimate_tokens(cls, text: str) -> int:
        return max(1, len(text) // cls._CHARS_PER_TOKEN)

    def check(self, context: RepositoryContext) -> List[RuleViolation]:
        max_tokens = self.setting("max-tokens")
        violations = []
        for cf in gather_all_content_blocks(context):
            body = cf.read_body()
            if not body:
                continue
            doc = cf.markdown
            # Split like the parser does, so AST line maps index these lines.
            lines = body.split("\n")
            sections: List[tuple] = []
            current_heading_line = 1
            current_heading_text = "(top of file)"
            section_start = 0

            for heading in doc.headings():
                heading_start = heading.body_line - 1  # 0-based section end
                if heading_start > section_start:
                    sections.append(
                        (current_heading_text, current_heading_line, section_start, heading_start)
                    )
                current_heading_text = heading.text
                current_heading_line = heading.body_line
                section_start = heading.body_line_end - 1

            if len(lines) > section_start:
                sections.append(
                    (current_heading_text, current_heading_line, section_start, len(lines))
                )

            # Tables are already structured for lookup: splitting one under
            # more headings degrades it, and context-budget covers its cost.
            # Measure only the rest of an over-long section, and parse tables
            # only once some section is over the limit.
            table_lines: Optional[Set[int]] = None
            for heading, heading_line, start, end in sections:
                token_count = self._estimate_tokens("\n".join(lines[start:end]))
                if token_count <= max_tokens:
                    continue
                if table_lines is None:
                    table_lines = {
                        line0
                        for table in doc.tables()
                        for line0 in range(table.body_line_start - 1, table.body_line_end)
                    }
                qualifier = ""
                if table_lines.intersection(range(start, end)):
                    kept = [lines[i] for i in range(start, end) if i not in table_lines]
                    token_count = self._estimate_tokens("\n".join(kept))
                    if token_count <= max_tokens:
                        continue
                    qualifier = " excluding tables"
                violations.append(
                    self.violation(
                        f"Section '{heading}' is ~{token_count} tokens{qualifier} "
                        f"(max recommended: {max_tokens})",
                        block=cf,
                        line=heading_line if heading_line > 0 else None,
                    )
                )
        return violations

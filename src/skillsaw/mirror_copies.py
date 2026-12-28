"""Drop findings that a mirrored copy of a file repeats.

Repositories often ship one skill, agent or rule file in several places: a
generator writes ``.claude/skills/x/SKILL.md`` from ``.agents/skills/x``, or a
release copies a packaged skill into the maintainer tree. Each copy is linted
on its own, so every finding in the original appears once per copy.

Compare files after removing a leading generator stamp. Choose the preferred
path separately for each finding, since a copy parsed as a different kind of
agent can have findings the original lacks. Reference and budget rules still
run per consumer.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

from .generated import MIRROR_COPY_RULES
from .paths import relative_to_str
from .markdown_doc import MarkdownDoc
from .utils import FRONTMATTER_RE_EMPTY_OK, has_generated_marker, read_text

if TYPE_CHECKING:
    from .context import RepositoryContext
    from .rule import RuleViolation

logger = logging.getLogger(__name__)

# A same-file line a message quotes ("restates the gate at line 54"); a
# stamp shifts it. Other numbers, such as another file's ``path:line``, must
# still match exactly.
_LINE_REFERENCE = re.compile(r"\bline (\d{1,9})\b")


@dataclass(frozen=True)
class _Mirror:
    digest: str
    stamp_line: Optional[int]
    lines: int


def _mirror(text: str) -> _Mirror:
    """Ignore one standalone banner at the start of the Markdown body."""
    header = FRONTMATTER_RE_EMPTY_OK.match(text)
    start = header.end() if header else 0
    end = text.find("\n", start)
    if end < 0:
        end = len(text)
    line = text[start:end]
    stamp_line = None
    lines = text.count("\n") + 1
    if has_generated_marker(line):
        comments = MarkdownDoc(line).html_comments()
        if len(comments) == 1 and line.strip() == f"<!--{comments[0].text}-->":
            stamp_line = text.count("\n", 0, start) + 1
            text = text[:start] + text[end + 1 :]
    digest = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
    return _Mirror(digest, stamp_line, lines)


def _canonical_order(root: Path, path: Path, mirror: _Mirror) -> tuple:
    """Prefer an unstamped file, then one outside hidden tool directories."""
    parts = path.parts[len(root.parts) :]
    hidden = any(part.startswith(".") for part in parts[:-1])
    return (mirror.stamp_line is not None, hidden, len(parts), parts)


def _groups(paths: Iterable[Path], root: Path) -> Iterator[List[Tuple[Path, _Mirror]]]:
    groups: Dict[str, List[Tuple[Path, _Mirror]]] = {}
    for path in paths:
        text = read_text(path)
        if text:
            mirror = _mirror(text)
            groups.setdefault(mirror.digest, []).append((path, mirror))
    for members in groups.values():
        if len(members) > 1:
            members.sort(key=lambda m: _canonical_order(root, m[0], m[1]))
            yield members


def authored_content_tokens(context: "RepositoryContext") -> int:
    """Use the same mirror groups for lint and badge grade density."""
    from .blocks.gather import gather_editorial_content_blocks

    tokens: Dict[Path, int] = {}
    for block in gather_editorial_content_blocks(context):
        if not block.in_suppressed_content:
            path = block.resolved_path
            tokens[path] = tokens.get(path, 0) + block.estimate_tokens()
    total = sum(tokens.values())
    for members in _groups(tokens, context.root_path):
        total -= sum(tokens[path] for path, _ in members[1:])
    return total


def drop_mirror_duplicates(
    violations: List["RuleViolation"],
    root: Path,
    resolve: Callable[[Path], Optional[Path]],
) -> List["RuleViolation"]:
    """Return *violations* without the findings a mirrored copy repeats."""
    by_path: Dict[Path, List["RuleViolation"]] = {}
    for v in violations:
        if v.file_path is not None and v.rule_id in MIRROR_COPY_RULES:
            by_path.setdefault(resolve(v.file_path) or v.file_path, []).append(v)
    if len(by_path) < 2:
        return violations

    duplicates = set()
    for members in _groups(by_path, root):
        reported: Dict[tuple, Path] = {}
        for path, mirror in members:
            for v in by_path[path]:
                key = _key(v, mirror)
                if key is None:
                    continue
                canonical_path = reported.setdefault(key, path)
                if canonical_path != path:
                    duplicates.add(id(v))
                    logger.info(
                        "Suppressed %-30s %s (repeats the finding in mirrored %s)",
                        v.rule_id,
                        v.file_path,
                        relative_to_str(canonical_path, root) or canonical_path,
                    )
    if not duplicates:
        return violations
    return [v for v in violations if id(v) not in duplicates]


def _key(v: "RuleViolation", mirror: _Mirror) -> Optional[tuple]:
    line = v.file_line
    message = v.message
    stamp = mirror.stamp_line
    if line is not None:
        if line == stamp or not 0 < line <= mirror.lines:
            return None
        if stamp and line > stamp:
            line -= 1
    if stamp:
        message = _LINE_REFERENCE.sub(
            lambda m: f"line {int(m[1]) - 1}" if int(m[1]) > stamp else m[0], message
        )
    return (v.rule_id, v.severity, line, message)

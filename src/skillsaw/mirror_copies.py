"""Drop findings that a mirrored copy of a file repeats.

Repositories often ship one skill, agent or rule file in several places: a
generator writes ``.claude/skills/x/SKILL.md`` from ``.agents/skills/x``, or a
release copies a packaged skill into the maintainer tree. Each copy is linted
on its own, so every finding in the original appears once per copy.

Files are grouped by a hash of their text with generator-stamp lines (``<!--
Generated from ... Do not edit. -->``) removed. Within a group, a finding on a
copy is dropped only when the group's canonical file reports the same finding:
same rule, severity, line (mapped across removed stamp lines) and message
(with the "line N" references a stamp shifts ignored).
Only rules whose findings the text alone decides take part
(:data:`~skillsaw.generated.MIRROR_COPY_RULES`): a relative reference resolves
against each copy's own directory, so the same broken link is a separate
defect in each. A finding unique to a copy, such as one only its parser role
produces, is kept, and once the canonical file is fixed its copies report
again until they are regenerated.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Dict, List, Optional, Tuple

from .generated import MIRROR_COPY_RULES
from .paths import relative_to_str
from .utils import has_generated_marker, read_text

if TYPE_CHECKING:
    from .rule import RuleViolation

logger = logging.getLogger(__name__)

# A same-file line a message quotes ("restates the gate at line 54"); a
# stamp shifts it. Other numbers, such as another file's ``path:line``, must
# still match exactly.
_LINE_REFERENCE = re.compile(r"\bline \d+")


@dataclass(frozen=True)
class _Mirror:
    digest: str
    stamped: bool
    # File line (1-based) -> line in the stamp-free text; stamp lines map to None.
    line_map: Tuple[Optional[int], ...]


def _mirror(text: str) -> _Mirror:
    kept: List[str] = []
    line_map: List[Optional[int]] = []
    for line in text.split("\n"):
        # The lenient stamp test only decides grouping. A wrong guess costs
        # nothing: a finding is dropped only if the canonical file has it too.
        if has_generated_marker(line):
            line_map.append(None)
        else:
            kept.append(line)
            line_map.append(len(kept))
    digest = hashlib.sha256("\n".join(kept).encode("utf-8", "surrogatepass")).hexdigest()
    return _Mirror(digest, len(kept) < len(line_map), tuple(line_map))


def _canonical_order(root: Path, path: Path, mirror: _Mirror) -> tuple:
    """Prefer an unstamped file, then one outside hidden tool directories."""
    relative = relative_to_str(path, root) or str(path)
    parts = relative.split("/")
    hidden = any(part.startswith(".") for part in parts[:-1])
    return (mirror.stamped, hidden, len(parts), relative)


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

    groups: Dict[str, List[Tuple[Path, _Mirror]]] = {}
    for path in by_path:
        text = read_text(path)
        if text:
            mirror = _mirror(text)
            groups.setdefault(mirror.digest, []).append((path, mirror))

    duplicates = set()
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda m: _canonical_order(root, m[0], m[1]))
        canonical_path, canonical = members[0]
        reported = {_key(v, canonical) for v in by_path[canonical_path]}
        for path, mirror in members[1:]:
            for v in by_path[path]:
                if _key(v, mirror) in reported:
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


def _key(v: "RuleViolation", mirror: _Mirror) -> tuple:
    line = v.file_line
    if line is not None:
        mapped = mirror.line_map[line - 1] if 0 < line <= len(mirror.line_map) else None
        # A finding on a stamp line, or past the end, has no counterpart.
        line = mapped if mapped is not None else ("unmapped", line)
    return (v.rule_id, v.severity, line, _LINE_REFERENCE.sub("line #", v.message))

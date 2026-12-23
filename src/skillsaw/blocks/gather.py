"""Helpers that gather content blocks from a repository / lint tree."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, List, Optional

from skillsaw.generated import generator_copy_paths

from .base import ContentBlock, FileContentBlock

if TYPE_CHECKING:
    from skillsaw.context import RepositoryContext


def gather_all_content_blocks(context: RepositoryContext) -> List[ContentBlock]:
    """Gather all content blocks via the lint tree."""
    return context.lint_tree.content_blocks()


def gather_editorial_content_blocks(context: RepositoryContext) -> List[ContentBlock]:
    """Keep distinct prose views for editorial aggregation across files."""
    copies = generator_copy_paths(context.lint_tree)
    blocks = [
        b
        for b in gather_all_content_blocks(context)
        if b.in_generated_copy is None and b.resolved_path not in copies
    ]
    return dedupe_editorial_views(
        blocks,
        block_of=lambda b: b,
        key=lambda b: (b.resolved_path, b.file_line(1), b.read_body(strip_code_blocks=False)),
    )


def dedupe_editorial_views(items, *, block_of, key):
    """Prefer generator sources, then native views, over identical skill aliases.

    A command and a skill may even share the same path. Use the parser role
    to identify the alias and the caller's key to preserve distinct findings.
    """
    from skillsaw.lint_target import SkillNode

    from .frontmatter import BodyContent, SkillBlock
    from .generators import is_generator_source

    def is_alias(item):
        block = block_of(item)
        return (
            isinstance(block, BodyContent)
            and isinstance(block.parent, SkillBlock)
            and isinstance(block.parent.parent, SkillNode)
            and block.parent.parent.entrypoint_alias
        )

    sources = {key(item) for item in items if is_generator_source(block_of(item))} - {None}
    if sources:
        items = [
            item
            for item in items
            if is_generator_source(block_of(item)) or key(item) not in sources
        ]
    if not any(is_alias(item) for item in items):
        return items
    originals = {key(item) for item in items if not is_alias(item)} - {None}
    return [item for item in items if not is_alias(item) or key(item) not in originals]


gather_all_content_files = gather_all_content_blocks


def gather_all_instruction_files(context: RepositoryContext) -> List[Path]:
    """Thin wrapper for backward compatibility."""
    return [block.path for block in gather_all_content_blocks(context)]


def _get_body(path: Path, *, strip_code_blocks: bool = True) -> Optional[str]:
    """Prefer ``ContentBlock.read_body()`` for new code."""
    return FileContentBlock(path=path, category="file").read_body(
        strip_code_blocks=strip_code_blocks
    )


def _get_body_from_cf(cf: ContentBlock, *, strip_code_blocks: bool = True) -> Optional[str]:
    """Backward-compat wrapper around ``ContentBlock.read_body()``."""
    return cf.read_body(strip_code_blocks=strip_code_blocks)

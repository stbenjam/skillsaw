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
    from skillsaw.paths import safe_is_symlink

    def is_symlink_view(item):
        block = block_of(item)
        return block is not None and safe_is_symlink(block.path)

    real_non_aliases = {
        key(item) for item in items if not is_alias(item) and not is_symlink_view(item)
    } - {None}
    real_aliases = {key(item) for item in items if is_alias(item) and not is_symlink_view(item)} - {
        None
    }
    symlink_only_originals = (
        {key(item) for item in items if not is_alias(item)} - real_non_aliases - {None}
    )
    # When the only non-alias view is a symlink and an alias view is the real
    # file (e.g. .claude/commands/foo.md -> ../skills/foo/SKILL.md), keep the
    # real file so autofix can edit it directly.
    prefer_real_alias = real_aliases & symlink_only_originals
    originals = ({key(item) for item in items if not is_alias(item)} - {None}) - prefer_real_alias
    return [
        item
        for item in items
        if (
            (not is_alias(item) and key(item) not in prefer_real_alias)
            or (
                is_alias(item)
                and key(item) not in originals
                and (key(item) not in prefer_real_alias or not is_symlink_view(item))
            )
        )
    ]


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

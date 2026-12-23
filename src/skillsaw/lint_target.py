"""
Base class for all nodes in the repository lint tree.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, ClassVar, Hashable, Iterator, List, Optional, Tuple, Type, TypeVar
from skillsaw.diagnostics import safe_display
from skillsaw.generated import GeneratedCopy
from skillsaw.paths import safe_resolve

T = TypeVar("T", bound="LintTarget")


@dataclass(eq=False)
class LintTarget:
    """A node in the repository lint tree."""

    path: Path
    children: List["LintTarget"] = field(default_factory=list)
    parent: Optional["LintTarget"] = field(default=None, repr=False)
    # Resolved root of the plugin directory that owns this node, recorded by
    # ``build_lint_tree`` while it attaches plugin content — ownership is
    # decided once at build time and read back by consumers,
    # never re-derived by path matching. ``None`` for
    # nodes no plugin owns.
    plugin_owner: Optional[Path] = field(default=None, repr=False)

    #: Whether this node is a compiled copy of a source the linter reads
    #: elsewhere (an APM prose primitive rendered into ``.github/`` or
    #: ``.cursor/``). Set at attach time. Content and duplication findings on
    #: a copy would double the source's, so the linter drops them — but
    #: security findings are kept, because the copy is what actually ships
    #: and a contributor can edit it without touching the source. Suppressing
    #: the whole file from the tree is what let a hand-edited compiled file
    #: smuggle instructions past every security rule.
    content_suppressed: bool = field(default=False, repr=False)
    generated_copy: Optional[GeneratedCopy] = field(default=None, repr=False)

    #: Whether this node comes from outside the repository's authorship
    #: boundary. Lock-managed skills and APM packages are the first producers;
    #: keeping provenance on the tree makes reporting policy and the autofix
    #: safety boundary independent of any particular rule. Descendants inherit
    #: it through ``in_external_source``.
    externally_sourced: bool = field(default=False, repr=False)

    #: Content this linter reads but must never rewrite. Set on node types
    #: whose text is embedded in a document of another format — a prompt
    #: string inside JSON, say — where a fix computed against the extracted
    #: body has no honest span in the file that holds it. The linter clears
    #: fixability on their violations, the same stand-down vendor-managed
    #: content gets, so nothing is advertised as fixable that ``fix`` will
    #: then decline.
    diagnostic_only: ClassVar[bool] = False

    @property
    def resolved_path(self) -> Path:
        """``path.resolve()``, cached — eq/hash are called in hot loops."""
        resolved = self.__dict__.get("_resolved_path")
        if resolved is None:
            resolved = safe_resolve(self.path) or self.path
            self.__dict__["_resolved_path"] = resolved
        return resolved

    def __eq__(self, other):
        if not isinstance(other, LintTarget):
            return NotImplemented
        return type(self) is type(other) and self.resolved_path == other.resolved_path

    def __hash__(self):
        return hash((type(self), self.resolved_path))

    def _before_walk(self) -> None:
        """Hook called when traversal reaches this node, before visiting its children.

        Subclasses with lazily-built subtrees (such as ``FrontmatteredBlock``)
        materialize child nodes here.
        """

    def walk(self) -> Iterator["LintTarget"]:
        """Yield all nodes in this subtree in pre-order.

        Uses an explicit stack instead of recursion to avoid generator frame
        overhead on large trees.
        """
        stack = [self]
        while stack:
            node = stack.pop()
            node._before_walk()
            yield node
            stack.extend(reversed(node.children))

    def find(self, target_type: Type[T]) -> List[T]:
        """Find all nodes of *target_type* in this subtree.

        Results are memoized per node — every rule re-discovers its targets
        through ``find()``, and the tree is static while rules run.  The
        cache is dropped by ``set_parents()`` (called when tree building
        completes) and by mutations that rebuild children (see
        ``FrontmatteredBlock._build_children``).
        """
        cache = self.__dict__.get("_find_cache")
        found = cache.get(target_type) if cache is not None else None
        if found is None:
            found = [n for n in self.walk() if isinstance(n, target_type)]
            # Attach cache entry only after walk completes: lazy subtrees materialized
            # during traversal may invalidate the cache during the walk.
            self.__dict__.setdefault("_find_cache", {})[target_type] = found
        return list(found)

    def find_filtered(
        self,
        target_type: Type[T],
        cache_key: Hashable,
        predicate: Callable[[T], bool],
    ) -> List[T]:
        """``find(target_type)`` narrowed by *predicate*, memoized too.

        Kept in the same cache as ``find()`` under ``(target_type,
        cache_key)``, so every path that drops the ``find()`` memo drops
        these with it. A filter re-run per rule around a memoized lookup
        hands back exactly the cost the memo exists to remove; *cache_key*
        identifies the filter, and callers must make it name everything the
        predicate depends on.
        """
        key = (target_type, cache_key)
        cache = self.__dict__.get("_find_cache")
        found = cache.get(key) if cache is not None else None
        if found is None:
            found = [n for n in self.find(target_type) if predicate(n)]
            self.__dict__.setdefault("_find_cache", {})[key] = found
        return list(found)

    def invalidate_find_cache(self) -> None:
        """Drop memoized ``find()`` results on this node and all ancestors."""
        node: Optional["LintTarget"] = self
        while node is not None:
            node.__dict__.pop("_find_cache", None)
            node.__dict__.pop("_generator_copy_paths", None)
            node = node.parent

    @property
    def in_suppressed_content(self) -> bool:
        """Whether this node or any ancestor is a compiled-copy node.

        ``content_suppressed`` is set on the attached file/container; a
        content finding attaches to a body/field child, and the token
        metrics walk the ``ContentBlock`` children, so both read the flag by
        climbing to the container. Populated by ``set_parents()``.
        """
        node: Optional["LintTarget"] = self
        while node is not None:
            if node.content_suppressed:
                return True
            node = node.parent
        return False

    @property
    def in_generated_copy(self) -> Optional[GeneratedCopy]:
        node: Optional["LintTarget"] = self
        while node is not None:
            if node.generated_copy is not None:
                return node.generated_copy
            node = node.parent
        return None

    @property
    def in_external_source(self) -> bool:
        """Whether this node or an ancestor is externally sourced."""
        node: Optional["LintTarget"] = self
        while node is not None:
            if node.externally_sourced:
                return True
            node = node.parent
        return False

    def find_parent(self, target: "LintTarget", parent_type: Type[T]) -> Optional[T]:
        """Find the nearest ancestor of ``target`` that is ``parent_type``."""
        node = target.parent
        while node is not None:
            if isinstance(node, parent_type):
                return node
            node = node.parent
        return None

    def set_parents(self) -> None:
        """Set parent back-pointers for the entire subtree."""
        self.__dict__.pop("_find_cache", None)
        for child in self.children:
            child.parent = self
            child.set_parents()

    def provenance_dir(self) -> Optional[Path]:
        """Directory whose :class:`PluginProvenance` governs this node's format.

        ``None`` means the node is not plugin-scoped content, so every
        ecosystem's format conventions stay in scope (repo-level
        instruction files, ``.apm/`` content, and so on). Overridden by
        the node types the format-scoped rules iterate — consumed only
        through ``RepositoryContext.in_format_scope``, which reads the
        cached provenance record for this directory.
        """
        return None

    def content_blocks(self) -> list:
        """Prose blocks for content-quality rules.

        Structured config files (hooks, MCP, settings JSON) are
        ``JsonConfigBlock``s, not ``ContentBlock``s, so they are
        naturally excluded — content rules must not lint JSON as if it
        were instruction text.
        """
        from .blocks import ContentBlock

        return self.find(ContentBlock)

    def file_line(self, line: int) -> int:
        """Translate a line number to a file line number. Default is identity."""
        return line

    def fingerprint_identity(self, body_line: Optional[int]) -> Optional[str]:
        """Content identifying a finding when the file line cannot.

        A baseline fingerprint normally hashes the source line, so editing
        the offending text produces a new fingerprint and the finding
        resurfaces. Content extracted from a document of another format has
        no file line to hash — the fallback is the rule ID, path and
        message, and two different payloads that produce the same message
        then share a fingerprint, so baselining the first silently
        suppresses the second. Node types in that position return something
        that distinguishes them; ``None`` keeps the established hashing.
        """
        return None

    def tree_label(self) -> str:
        return self.path.name

    def estimate_tokens(self) -> int:
        return sum(c.estimate_tokens() for c in self.children)

    def _format_tokens(self, tokens: int) -> str:
        return f"{tokens:,}"

    def print_tree(
        self, *, _prefix: str = "", _last: bool = True, root_path: Path | None = None
    ) -> str:
        lines: list[str] = []
        token_str = ""
        if getattr(self, "show_tokens", True):
            tokens = self.estimate_tokens()
            token_str = f" ({self._format_tokens(tokens)} tokens)"
        if root_path and self.path == root_path and not _prefix:
            label = f"{safe_display(self.path.name)}/{token_str}"
        else:
            # A label can carry author text — a Cursor hook event key becomes
            # part of its prompt block's label. `skillsaw tree` prints this
            # straight to the terminal, with none of the report pipeline's
            # sanitizing in front of it, so an escape sequence would execute
            # and a lone surrogate would abort the command outright.
            label = f"{safe_display(self.tree_label())}{token_str}"

        if self.generated_copy is not None:
            from skillsaw.paths import relative_to_str

            sources = ", ".join(
                safe_display((relative_to_str(p, root_path) or str(p)) if root_path else str(p))
                for p in self.generated_copy.sources
            )
            label += f" [generated by {self.generated_copy.generator} from {sources}]"

        if _prefix or not root_path:
            connector = "└── " if _last else "├── "
            lines.append(f"{_prefix}{connector}{label}")
        else:
            lines.append(label)

        child_prefix = _prefix + ("    " if _last else "│   ")
        for i, child in enumerate(self.children):
            is_last = i == len(self.children) - 1
            lines.append(child.print_tree(_prefix=child_prefix, _last=is_last, root_path=root_path))
        return "\n".join(lines)

    def print_dot(self, *, root_path: Path | None = None) -> str:
        _COLORS = {
            "LintTarget": "#e8e8e8",
            "MarketplaceConfigNode": "#fff3cd",
            "MarketplaceNode": "#f8d7da",
            "PluginNode": "#d4edda",
            "CodexPluginNode": "#d4edda",
            "SkillNode": "#cce5ff",
            "ApmConfigNode": "#fff3cd",
            "ApmNode": "#e2d9f3",
            "CodeRabbitNode": "#fde2e4",
            "PromptfooConfigNode": "#dff0d8",
            "ContentBlock": "#d1ecf1",
        }

        lines: list[str] = []
        lines.append("digraph lint_tree {")
        lines.append("    rankdir=TB;")
        lines.append('    node [shape=box, fontname="Helvetica", fontsize=10];')

        counter = [0]
        node_ids: dict[int, str] = {}

        def _node_id(node: "LintTarget") -> str:
            obj_id = id(node)
            if obj_id not in node_ids:
                node_ids[obj_id] = f"n{counter[0]}"
                counter[0] += 1
            return node_ids[obj_id]

        def _color(node: "LintTarget") -> str:
            from .blocks import ContentBlock

            if isinstance(node, ContentBlock):
                return _COLORS["ContentBlock"]
            return _COLORS.get(type(node).__name__, _COLORS["LintTarget"])

        def _dot_escape(text: str) -> str:
            """Make author text safe inside a DOT quoted string.

            Backslash first, then quote: the other order turns an authored
            ``\\"`` into ``\\\\"``, which DOT reads as one escaped backslash
            followed by a quote that closes the string — everything after it
            becomes graph syntax, so an event key ending
            ``\\" ]; evil [label=PWN]; }`` injects a node. Applied to the
            author-controlled name only, never to the whole label: the
            ``\\n`` separator below is DOT's line break and must stay one.
            """
            return text.replace("\\", "\\\\").replace('"', '\\"')

        def _dot_label(node: "LintTarget") -> str:
            if root_path and node is self and node.path == root_path:
                name = f"{node.path.name}/"
            else:
                name = safe_display(node.tree_label())
            tokens = node.estimate_tokens()
            return f"{_dot_escape(name)}\\n({node._format_tokens(tokens)} tokens)"

        def _emit(node: "LintTarget", parent_id: str | None) -> None:
            nid = _node_id(node)
            label = _dot_label(node)
            color = _color(node)
            lines.append(f'    {nid} [label="{label}" style=filled fillcolor="{color}"];')
            if parent_id:
                lines.append(f"    {parent_id} -> {nid};")
            for child in node.children:
                _emit(child, nid)

        _emit(self, None)
        lines.append("}")
        return "\n".join(lines)


@dataclass(eq=False)
class MarketplaceConfigNode(LintTarget):
    """The .claude-plugin/marketplace.json manifest file."""

    def tree_label(self) -> str:
        return "marketplace.json"


@dataclass(eq=False)
class MarketplaceNode(LintTarget):
    """A marketplace plugins directory."""

    def tree_label(self) -> str:
        return f"{self.path.name}/ [marketplace]"


@dataclass(eq=False)
class PluginNode(LintTarget):
    """A plugin directory."""

    def provenance_dir(self) -> Optional[Path]:
        return self.path

    def tree_label(self) -> str:
        return f"{self.path.name}/ [plugin]"


@dataclass(eq=False)
class CodexPluginNode(LintTarget):
    """A Codex-only plugin directory.

    This is deliberately not a ``PluginNode`` subclass: Claude plugin rules
    select ``PluginNode`` targets, while a Codex-only directory needs a
    hierarchy container without acquiring Claude semantics.
    """

    def tree_label(self) -> str:
        return f"{self.path.name}/ [codex plugin]"


@dataclass(eq=False)
class GrokPluginNode(LintTarget):
    """A Grok-only plugin directory.

    Deliberately not a ``PluginNode`` subclass, for the reason
    :class:`CodexPluginNode` documents: Claude plugin rules select
    ``PluginNode`` targets, and a Grok-only directory needs a hierarchy
    container without acquiring Claude semantics.
    """

    def tree_label(self) -> str:
        return f"{self.path.name}/ [grok plugin]"


@dataclass(eq=False)
class ZCodePluginNode(LintTarget):
    """A ZCode-only plugin directory.

    Not a ``PluginNode`` subclass, for the reason :class:`CodexPluginNode`
    documents: Claude plugin rules select ``PluginNode`` targets.
    """

    def tree_label(self) -> str:
        return f"{self.path.name}/ [zcode plugin]"


@dataclass(eq=False)
class AgentPluginNode(LintTarget):
    """A portable Agent Plugins package nested below the lint root."""

    def provenance_dir(self) -> Optional[Path]:
        return self.path

    def tree_label(self) -> str:
        return f"{self.path.name}/ [agent plugin]"


@dataclass(eq=False)
class AntigravityPluginNode(LintTarget):
    """An Antigravity-only plugin directory.

    Deliberately not a ``PluginNode`` subclass: Claude plugin rules select
    ``PluginNode`` targets, and an Antigravity-only directory needs a hierarchy
    container without acquiring Claude semantics.
    """

    def provenance_dir(self) -> Optional[Path]:
        return self.path

    def tree_label(self) -> str:
        return f"{self.path.name}/ [antigravity plugin]"


@dataclass(eq=False)
class SkillNode(LintTarget):
    """A skill directory."""

    # The same physical SKILL.md can be linked into several hosts.
    entrypoint_alias: bool = False

    def tree_label(self) -> str:
        return f"{self.path.name}/ [skill]"


@dataclass(eq=False)
class DevinSkillNode(LintTarget):
    """A Devin-native skill directory with optional frontmatter."""

    def tree_label(self) -> str:
        return f"{self.path.name}/ [devin skill]"


@dataclass(eq=False)
class CodexMarketplaceConfigNode(LintTarget):
    """The .agents/plugins/marketplace.json manifest file (OpenAI Codex).

    Codex reads its marketplace catalog from ``.agents/plugins/marketplace.json``.
    It also accepts ``.claude-plugin/marketplace.json`` for Claude
    compatibility, but that path stays owned by ``MarketplaceConfigNode`` —
    the two schemas differ (Codex has no ``owner``, and adds ``policy``,
    ``category`` and ``interface``), so linting one file against both would
    contradict itself.
    """

    def tree_label(self) -> str:
        return f"{self.path.name} [codex]"


@dataclass(eq=False)
class CodexPluginConfigNode(LintTarget):
    """A legacy Codex manifest or the selected portable OpenAI overlay.

    The node addresses the manifest rather than the plugin directory so a
    directory that is both a Claude and a Codex plugin keeps a single
    ``PluginNode`` subtree. Codex-only manifests live under a
    ``CodexPluginNode``; ``plugin_dir`` recovers the owning directory.
    An inline portable overlay uses root ``plugin.json`` as its source;
    a compatibility overlay keeps ``.codex-plugin/plugin.json``. Portable
    identity belongs to the sibling Agent Plugins node and its rules.
    """

    portable_overlay: bool = False
    inline_overlay: bool = False

    @property
    def plugin_dir(self) -> Path:
        """The plugin directory that owns this manifest."""
        return self.path.parent if self.inline_overlay else self.path.parent.parent

    def tree_label(self) -> str:
        return "plugin.json [codex]"


@dataclass(eq=False)
class GrokMarketplaceConfigNode(LintTarget):
    """A ``.grok-plugin/marketplace.json`` catalog (Grok Build).

    Grok also accepts ``.claude-plugin/marketplace.json``, and that path
    stays owned by ``MarketplaceConfigNode``: the schemas differ (Grok's
    entries carry ``category`` and two ``source`` discriminators Claude has
    no reading for), so linting one file against both would contradict
    itself. The optional ``plugin-index.json`` beside it attaches as a
    :class:`GrokMarketplaceIndexNode` child, which is what lets a parity
    check pair the two without re-probing the filesystem.
    """

    def tree_label(self) -> str:
        return f"{self.path.name} [grok]"


@dataclass(eq=False)
class GrokMarketplaceIndexNode(LintTarget):
    """An optional Grok display index, independent of installability.

    ``stray`` marks an unsupported location. A legal compatibility file may
    be ``shadowed`` by a present preferred index; it remains in the tree but
    is not compared or reported as misplaced.
    """

    stray: bool = False
    shadowed: bool = False

    def tree_label(self) -> str:
        suffix = " (not read)" if self.stray or self.shadowed else ""
        return f"{self.path.name}{suffix} [grok]"


@dataclass(eq=False)
class GrokPluginConfigNode(LintTarget):
    """A Grok plugin manifest file (Grok Build).

    The node addresses the manifest rather than the plugin directory, so a
    directory that is both a Claude and a Grok plugin keeps a single
    ``PluginNode`` subtree. Grok resolves the manifest from ``plugin.json``,
    ``.grok-plugin/plugin.json`` or ``.claude-plugin/plugin.json`` in that
    order, so :attr:`plugin_dir` reads the reserved parent rather than
    assuming a depth; when a plugin ships no manifest at all — which Grok
    permits — the path is the conventional location and does not exist.
    """

    #: Directories a manifest may sit in, as opposed to the plugin root.
    #: Literal rather than derived from ``formats.grok.MANIFEST_PATHS``, and
    #: deliberately: this module is the tree's own vocabulary and imports
    #: nothing but ``diagnostics`` and ``paths``, so every node type stays
    #: constructible without loading an ecosystem's format module.
    _MANIFEST_PARENTS: ClassVar[Tuple[str, ...]] = (".grok-plugin", ".claude-plugin")

    @property
    def plugin_dir(self) -> Path:
        """The plugin directory that owns this manifest."""
        parent = self.path.parent
        return parent.parent if parent.name in self._MANIFEST_PARENTS else parent

    def tree_label(self) -> str:
        return "plugin.json [grok]"


@dataclass(eq=False)
class ZCodeMarketplaceConfigNode(LintTarget):
    """A repository-root ``marketplace.json`` that ZCode reads as its catalog.

    ZCode prefers ``.claude-plugin/marketplace.json``, which stays owned by
    ``MarketplaceConfigNode``; this node exists only when that file is
    absent and the repository ships ZCode plugins.
    """

    def tree_label(self) -> str:
        return f"{self.path.name} [zcode]"


@dataclass(eq=False)
class ZCodePluginConfigNode(LintTarget):
    """The manifest ZCode loads for a plugin directory.

    ZCode resolves it from ``.zcode-plugin/``, ``.claude-plugin/`` or
    ``.codex-plugin/`` in that order, so :attr:`plugin_dir` is always the
    grandparent. When no manifest exists the path is the conventional
    ``.zcode-plugin/plugin.json`` and does not exist.
    """

    @property
    def plugin_dir(self) -> Path:
        """The plugin directory that owns this manifest."""
        return self.path.parent.parent

    def tree_label(self) -> str:
        return "plugin.json [zcode]"


@dataclass(eq=False)
class OpenClawPluginNode(LintTarget):
    """A native OpenClaw package container."""

    def tree_label(self) -> str:
        return f"{self.path.name}/ [openclaw plugin]"


@dataclass(eq=False)
class OpenClawConfigNode(LintTarget):
    """Structured OpenClaw metadata located at a plugin root."""

    @property
    def plugin_dir(self) -> Path:
        return self.path.parent


@dataclass(eq=False)
class OpenClawPluginConfigNode(OpenClawConfigNode):
    """The native OpenClaw manifest."""


@dataclass(eq=False)
class OpenClawPackageConfigNode(OpenClawConfigNode):
    """OpenClaw package.json runtime entry declarations."""


@dataclass(eq=False)
class AgentPluginConfigNode(LintTarget):
    """The root ``plugin.json`` manifest for a portable Agent Plugin."""

    # Set by the tree builder for a 1.1.0 manifest's root hooks.json and read
    # by ``agent-plugin-hooks-valid``: why the file cannot be read, or the
    # resolved file whose commands this plugin's root must contain.
    hooks_location_error: Optional[str] = None
    hooks_file: Optional[Path] = None

    @property
    def plugin_dir(self) -> Path:
        return self.path.parent

    def provenance_dir(self) -> Optional[Path]:
        return self.plugin_dir

    def tree_label(self) -> str:
        return "plugin.json [agent plugin]"


@dataclass(eq=False)
class AntigravityPluginConfigNode(LintTarget):
    """The root ``plugin.json`` manifest for an Antigravity plugin."""

    @property
    def plugin_dir(self) -> Path:
        return self.path.parent

    def provenance_dir(self) -> Optional[Path]:
        return self.plugin_dir

    def tree_label(self) -> str:
        return "plugin.json [antigravity]"


@dataclass(eq=False)
class ApmConfigNode(LintTarget):
    """The apm.yml manifest file."""

    def tree_label(self) -> str:
        return "apm.yml"


@dataclass(eq=False)
class ApmNode(LintTarget):
    """The .apm/ directory container."""

    def tree_label(self) -> str:
        return ".apm/"


@dataclass(eq=False)
class CodeRabbitNode(LintTarget):
    """A .coderabbit.yaml file container."""

    def tree_label(self) -> str:
        return ".coderabbit.yaml"


@dataclass(eq=False)
class PromptfooConfigNode(LintTarget):
    """A promptfoo eval config or test fragment file."""

    is_fragment: bool = False

    def tree_label(self) -> str:
        tag = "promptfoo-fragment" if self.is_fragment else "promptfoo-config"
        return f"{self.path.name} [{tag}]"

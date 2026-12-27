"""Stateful MCP Registry publisher-metadata discovery views.

The repository walk remains state-free in discovery.detect. This mixin is the
small stateful seam that filters and caches its server.json and package.json
results for RepositoryContext.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Iterator, TYPE_CHECKING, List, Optional, Set, Tuple

from .formats.mcp_registry import (
    MCP_REGISTRY_SCHEMA_PROFILES,
    MCP_REGISTRY_SCHEMA_VERSION,
    is_mcp_registry_server,
    mcp_registry_schema_version,
)
from .paths import contained_resolve, safe_is_file, safe_resolve
from .utils import read_json

if TYPE_CHECKING:
    from .discovery.detect import RepositoryScan


class RepositoryMcpRegistryMixin:
    """Cached MCP Registry discovery behavior for RepositoryContext."""

    if TYPE_CHECKING:
        root_path: Path
        _mcp_registry_paths: Optional[List[Path]]
        _mcp_registry_enabled: bool
        _mcp_registry_forced: bool

        def _repository_scan(self) -> RepositoryScan: ...

        def is_path_excluded(self, path: Path) -> bool: ...

        def resolve_path(self, path: Path) -> Optional[Path]: ...

    def _init_mcp_registry(self, repo_types: Optional[Iterable[object]]) -> None:
        """Initialize Registry state without growing the context orchestrator."""
        selected = None
        if repo_types is not None:
            selected = any(
                getattr(repo_type, "value", None) == "mcp-registry" for repo_type in repo_types
            )
        self._mcp_registry_paths = None
        self._mcp_registry_enabled = selected is not False
        self._mcp_registry_forced = selected is True

    def mcp_registry_server_paths(self) -> List[Path]:
        """Return high-confidence, contained Registry server.json documents.

        A filename alone is ambiguous. Automatic discovery requires either a
        canonical MCP Registry schema URL or the registry's distinctive
        identity plus package/remote shape. --type mcp-registry is the escape
        hatch for malformed documents that cannot identify themselves.
        """
        if not self._mcp_registry_enabled:
            return []
        if self._mcp_registry_paths is None:
            paths: List[Path] = []
            root = safe_resolve(self.root_path)
            if root is None:
                return []
            for path in self._repository_scan().mcp_registry_files:
                if self.is_path_excluded(path):
                    continue
                resolved = contained_resolve(path, root)
                if resolved is None or not safe_is_file(resolved):
                    continue
                if self._mcp_registry_forced:
                    paths.append(path)
                    continue
                data, error = read_json(resolved)
                if error is None and is_mcp_registry_server(data):
                    paths.append(path)
            self._mcp_registry_paths = paths
        return list(self._mcp_registry_paths)

    def mcp_registry_package_json_paths(self) -> List[Path]:
        """Return the package manifests a discovered server.json can relate to.

        ``mcp-registry-npm-name-match`` ties a Registry npm coordinate to a
        local package only through three kinds of evidence, so only those
        manifests are Registry npm packages: the ``package.json`` boundaries
        enclosing each server.json, any manifest whose ``name`` and
        ``version`` equal a declared package coordinate (a workspace member
        is one), and the boundaries enclosing such a manifest, which decide
        whether it is ambiguous. Every other manifest in a monorepo — test
        fixtures, examples, unrelated tools — never reaches the tree.
        """
        servers = self.mcp_registry_server_paths()
        root = safe_resolve(self.root_path)
        if not servers or root is None:
            return []
        manifests = []
        for path in self._repository_scan().package_json_files:
            if self.is_path_excluded(path):
                continue
            resolved = contained_resolve(path, root, self.resolve_path)
            if resolved is not None and safe_is_file(resolved):
                manifests.append((path, resolved))

        coordinates: Set[Tuple[str, str]] = set()
        boundaries: Set[Path] = set()
        for server in servers:
            data, _ = read_json(server)
            coordinates.update(_declared_package_coordinates(data))
            self._add_enclosing_manifests(server, root, boundaries)
        selected: Set[Path] = set()
        for path, resolved in manifests:
            data, _ = read_json(resolved)
            if not isinstance(data, dict):
                continue
            name, version = data.get("name"), data.get("version")
            # Malformed coordinates (a list, an object) are unhashable and
            # identify no package; skip them as the rule's lookup does.
            if (
                isinstance(name, str)
                and isinstance(version, str)
                and (name, version) in coordinates
            ):
                selected.add(resolved)
                self._add_enclosing_manifests(resolved, root, boundaries)
        selected |= boundaries
        return [path for path, resolved in manifests if resolved in selected]

    def _add_enclosing_manifests(self, path: Path, root: Path, found: Set[Path]) -> None:
        """Add every resolved ``package.json`` probe from *path*'s directory to *root*."""
        resolved = self.resolve_path(path)
        directory = resolved.parent if resolved is not None else None
        while directory is not None and directory.is_relative_to(root):
            manifest = self.resolve_path(directory / "package.json")
            if manifest is not None:
                found.add(manifest)
            if directory == root:
                break
            directory = directory.parent


def _declared_package_coordinates(data: object) -> Iterator[Tuple[str, str]]:
    """Yield each npm ``(identifier, version)`` a server.json package entry declares."""
    if not isinstance(data, dict):
        return
    version_key = mcp_registry_schema_version(data.get("$schema")) or MCP_REGISTRY_SCHEMA_VERSION
    profile = MCP_REGISTRY_SCHEMA_PROFILES.get(version_key)
    if profile is None:
        return
    packages = data.get("packages")
    for package in packages if isinstance(packages, list) else ():
        if isinstance(package, dict) and package.get(profile.registry_type_field) == "npm":
            identifier = package.get("identifier")
            version = package.get("version")
            if isinstance(identifier, str) and isinstance(version, str):
                yield identifier, version

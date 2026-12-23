"""Path helpers shared across formats and rule packages.

The pure predicates answer questions about a path *string* — is it
absolute, does it escape its root — without touching the filesystem.
The ``safe_*`` wrappers are their filesystem-touching companions:
``pathlib`` calls that never raise, so discovery and rules can probe
manifest-supplied paths without aborting the lint.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import AbstractSet, Callable, Optional


def is_absolute_path(path: str) -> bool:
    """True for POSIX-absolute (/x) or Windows-absolute (C:\\x, \\\\share) paths.

    ``PureWindowsPath.is_absolute()`` is False for a drive-relative path
    like ``\\Windows\\System32``: it has a root but no drive, so Windows
    resolves it against the *current* drive. That is still rooted, and
    still outside the plugin. Testing the root as well as ``is_absolute()``
    catches it on any host — linting on Linux, the backslashes would
    otherwise read as ordinary filename characters and the containment
    check would pass a path Codex resolves out of the checkout on Windows.
    """
    if PurePosixPath(path).is_absolute():
        return True
    windows = PureWindowsPath(path)
    # Three separate shapes, and ``is_absolute()`` only covers the first:
    #   C:\\x          drive + root  -> absolute
    #   \\Windows\\x   root, no drive -> current drive's root
    #   C:plugins\\x   drive, no root -> drive C's *current directory*
    # The last two resolve somewhere this repository does not control, so
    # a containment check that accepts them is not a containment check.
    return windows.is_absolute() or bool(windows.root) or bool(windows.drive)


def has_parent_traversal(path: str) -> bool:
    """True when the path contains a '..' component."""
    return ".." in path.replace("\\", "/").split("/")


def path_within_roots(path: Path, roots: AbstractSet[Path]) -> bool:
    """Whether resolved *path* equals or descends from an indexed root."""
    if not roots:
        return False  # Return early to avoid traversing parents when roots is empty
    return path in roots or any(parent in roots for parent in path.parents)


def relative_to_str(path: Path, root: Path) -> Optional[str]:
    """Return ``str(path.relative_to(root))``, or ``None`` if *path* is outside *root*.

    Both arguments must be absolute and normalized paths (e.g. from ``resolve()``).

    On POSIX systems, this uses string prefix matching to avoid the overhead of
    allocating intermediate ``Path`` objects across ancestor directories. On Windows,
    it falls back to ``pathlib`` to preserve case-insensitive path semantics.
    """
    if os.name != "posix":
        try:
            return str(path.relative_to(root))
        except ValueError:
            return None
    path_str = str(path)
    root_str = str(root)
    if path_str == root_str:
        return "."
    if root_str.endswith(os.sep):  # the filesystem root
        prefix = root_str
    else:
        prefix = root_str + os.sep
    if not path_str.startswith(prefix):
        return None
    return path_str[len(prefix) :]


def is_case_only_alias(source: Path, destination: Path) -> bool:
    """Whether destination is a spelling alias, not a separate hard-link entry.

    Case-insensitive filesystems can resolve both spellings to the same inode
    while listing only the source name. An independently listed destination
    must remain a collision, even if it shares that inode.
    """
    return (
        source.name != destination.name
        and source.name.casefold() == destination.name.casefold()
        and source.parent.samefile(destination.parent)
        and source.samefile(destination)
        and not any(child.name == destination.name for child in destination.parent.iterdir())
    )


#: Config file names ``find_config`` honors, in lookup order.
CONFIG_FILENAMES = (
    ".skillsaw.yaml",
    ".skillsaw.yml",
    ".claudelint.yaml",
    ".claudelint.yml",
)
BASELINE_FILENAME = ".skillsaw-baseline.json"


def safe_resolve(path: Path) -> Optional[Path]:
    """``path.resolve()``, or ``None`` when the path cannot be resolved.

    Discovery runs while ``RepositoryContext`` is being constructed, before
    any rule can report anything, and it resolves strings taken straight
    out of a manifest. ``Path.resolve()`` raises ``ValueError`` on an
    embedded NUL, ``OSError`` on an unreadable parent, and — on a symlink
    loop — ``RuntimeError`` before Python 3.13 but ``OSError`` from 3.13
    on. This project supports 3.11 through 3.14, so all three have to be
    caught; any of them would abort the whole lint instead of producing
    the violation the manifest deserves. Returning ``None`` drops the
    candidate from discovery and leaves the reporting to the rules.
    """
    try:
        return path.resolve()
    except (OSError, ValueError, RuntimeError):
        return None


#: The shape of :func:`safe_resolve`. Probes that realpath a plugin
#: directory and its markers accept one as ``resolve=``, so a caller that
#: asks the same directory many questions — ``RepositoryContext.provenance``
#: runs about ten probes per directory — can hand in a memoized resolver it
#: owns and invalidates, instead of each probe walking the same ancestors.
Resolver = Callable[[Path], Optional[Path]]


def contained_resolve(path: Path, root: Path, resolve: Resolver = safe_resolve) -> Optional[Path]:
    """``path`` resolved, when it stays inside *root* — else ``None``.

    The reject-a-symlink-escape idiom in one place: a resolution failure
    and a path that resolves outside *root* both yield ``None``, so a
    caller holding a resolved root can write ``if contained_resolve(p,
    root) is None: reject``.
    """
    resolved = resolve(path)
    if resolved is None or not resolved.is_relative_to(root):
        return None
    return resolved


def _safe_stat(path: Path, predicate: str) -> bool:
    """``path.<predicate>()``, or ``False`` when the path cannot be stat'd.

    ``safe_resolve`` is not enough on its own: ``Path.resolve()`` does not
    stat, so it happily returns a path that the very next ``is_dir()``
    raises on. ``pathlib`` swallows only ``ENOENT``/``ENOTDIR``/``EBADF``/
    ``ELOOP`` on Python 3.11 and 3.12, so a manifest declaring a
    4000-character path raises ``ENAMETOOLONG`` there — from inside
    ``RepositoryContext.__init__``, where the ``rule-execution-error``
    guard cannot reach it. The whole lint aborts with a traceback and
    reports nothing at all, on a repository whose only defect is one
    over-long string in a JSON file.
    """
    try:
        return bool(getattr(path, predicate)())
    except (OSError, ValueError):
        return False


def safe_is_dir(path: Path) -> bool:
    """``path.is_dir()``, or ``False`` when the path cannot be stat'd."""
    return _safe_stat(path, "is_dir")


def safe_is_file(path: Path) -> bool:
    """``path.is_file()``, or ``False`` when the path cannot be stat'd."""
    return _safe_stat(path, "is_file")


def safe_exists(path: Path) -> bool:
    """``path.exists()``, or ``False`` when the path cannot be stat'd."""
    return _safe_stat(path, "exists")


def safe_is_symlink(path: Path) -> bool:
    """``path.is_symlink()``, or ``False`` when the path cannot be stat'd."""
    return _safe_stat(path, "is_symlink")


def escapes_root(value: str, root: Path) -> bool:
    """Whether *value* resolves outside *root* once symlinks are followed.

    A path that does not exist yet cannot escape through a link, so an
    unresolvable candidate is left to the caller's existence check. ``OSError``
    (a symlink loop, an unreadable parent) counts as an escape: the linter
    cannot prove containment, and failing closed is the safe direction for a
    check whose whole purpose is keeping discovery inside the root.
    """
    try:
        resolved_root = root.resolve()
        candidate = (root / value).resolve()
    except (OSError, ValueError, RuntimeError):
        # Unreadable parent, symlink loop (OSError on 3.13+, RuntimeError
        # before), or embedded NUL: containment cannot be proven, so fail
        # closed.
        return True
    return candidate != resolved_root and not candidate.is_relative_to(resolved_root)


def marker_manifest_is_contained(
    plugin_dir: Path, marker: str, manifest: str, *, resolve: Resolver = safe_resolve
) -> bool:
    """Whether *plugin_dir* carries ``<marker>/<manifest>`` of its own.

    The authorship evidence an ecosystem's provenance claim rests on, asked
    directly of the filesystem so a ``--type`` override cannot change it.
    The marker directory and the manifest must both resolve inside the
    plugin: a ``.codex-plugin`` or a ``plugin.json`` symlinked out of the
    plugin is another plugin's manifest, and claiming on it would leave this
    directory covered by no rule at all.
    """
    root = resolve(plugin_dir)
    if root is None:
        return False
    marker_dir = plugin_dir / marker
    if contained_resolve(marker_dir, root, resolve) is None:
        return False
    manifest_path = marker_dir / manifest
    if contained_resolve(manifest_path, root, resolve) is None:
        return False
    return safe_is_file(manifest_path)


def marker_escapes(
    plugin_dir: Path, marker: str, manifest: str, *, resolve: Resolver = safe_resolve
) -> bool:
    """Whether *plugin_dir*'s *marker* directory points out of the plugin.

    The containment half of :func:`marker_manifest_is_contained`, asked
    without requiring the manifest to exist: a directory with no marker at
    all does not escape, so a catalog claim over it still stands and the
    ecosystem's manifest rule can report the missing file. A marker (or a
    manifest inside it) that resolves elsewhere is another plugin's, and no
    claim may adopt it.
    """
    root = resolve(plugin_dir)
    if root is None:
        # Containment cannot be proven, so fail closed.
        return True
    marker_dir = plugin_dir / marker
    if not (safe_exists(marker_dir) or safe_is_symlink(marker_dir)):
        return False
    if contained_resolve(marker_dir, root, resolve) is None:
        return True
    manifest_path = marker_dir / manifest
    return safe_exists(manifest_path) and contained_resolve(manifest_path, root, resolve) is None

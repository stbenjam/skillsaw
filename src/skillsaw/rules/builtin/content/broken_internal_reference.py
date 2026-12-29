"""Content broken internal reference rule"""

import difflib
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import quote, unquote

from skillsaw.rule import AutofixConfidence, AutofixResult, Rule, RuleViolation, Severity
from skillsaw.context import RepositoryContext
from skillsaw.lint_target import PluginNode, SkillNode
from skillsaw.markdown_doc import file_span, splice
from skillsaw.rules.builtin.content_analysis import (
    gather_all_content_blocks,
)
from skillsaw.paths import safe_exists, safe_resolve

# RFC 3986 scheme, but two-plus characters so ``C:/path`` stays a file path.
_URI_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+:")

# Claude Code expands these to the skill's and the plugin's directory, so a
# link that starts with one resolves from that directory, not the file's.
_SKILL_DIR_VARIABLE = "${CLAUDE_SKILL_DIR}"
_PLUGIN_ROOT_VARIABLE = "${CLAUDE_PLUGIN_ROOT}"
# markdown-it percent-encodes the braces in a reference-style definition's
# destination, so recognize each variable in both spellings.
_PATH_VARIABLE_SPELLINGS = tuple(
    (variable, spelling)
    for variable in (_SKILL_DIR_VARIABLE, _PLUGIN_ROOT_VARIABLE)
    for spelling in (variable, variable.replace("{", "%7B").replace("}", "%7D"))
)


class ContentBrokenInternalReferenceRule(Rule):
    """Detect markdown links pointing to nonexistent files"""

    autofix_confidence = AutofixConfidence.SUGGEST

    since = "0.9.0"
    repo_types = None

    _TEMPLATE_DIR_NAMES = {"template", "templates", "_template"}

    @property
    def rule_id(self) -> str:
        return "content-broken-internal-reference"

    @property
    def description(self) -> str:
        return "Detect markdown links where the target file does not exist"

    def default_severity(self) -> Severity:
        return Severity.WARNING

    def _is_in_template_dir(self, file_path: Path) -> bool:
        """Check if the file is inside a template directory."""
        for part in file_path.parts:
            if part in self._TEMPLATE_DIR_NAMES:
                return True
        return False

    def check(self, context: RepositoryContext) -> List[RuleViolation]:
        root = safe_resolve(context.root_path) or context.root_path
        # Per-run caches: walking the repo and fuzzy-matching names once per
        # broken link is O(links x files) and made large template-generated
        # marketplaces effectively unlintable. Reset per check() so each run
        # sees the current filesystem, matching the uncached behavior.
        self._paths_by_name: Optional[Dict[str, List[str]]] = None
        self._names_by_length: Dict[int, List[str]] = {}
        self._fuzzy_name_cache: Dict[str, Optional[str]] = {}
        self._variable_roots: Optional[Dict[str, Set[str]]] = None
        suggestions: Dict[Tuple[Path, str], Optional[str]] = {}
        violations = []
        for cf in gather_all_content_blocks(context):
            if self._is_in_template_dir(cf.path):
                continue
            # Usually the file's own directory, but a block whose body is
            # injected elsewhere (a Cursor prompt hook, run from the
            # workspace) resolves its relative links from a different base.
            block_dir = cf.link_base_dir(root)
            variable_dirs: Optional[Dict[str, Path]] = None
            for link in cf.markdown.links():
                target = link.href.strip()
                link_dir, variable_prefix = block_dir, ""
                # Skip anchors and anything with a URI scheme — not just
                # http(s)/mailto: Codex skills link connector apps as
                # ``app://<id>``, and editors/tools use ``vscode://`` and
                # the like. None of these name a file in the repository.
                # Two-plus characters before the colon so a Windows drive
                # path (``C:/...``) is still treated as a file path, and a
                # protocol-relative ``//host/...`` URL is a URL.
                if not target or target.startswith(("#", "//")):
                    continue
                if _URI_SCHEME.match(target):
                    continue
                if target.startswith("$"):
                    if variable_dirs is None:
                        variable_dirs = self._variable_dirs(context, cf.path)
                    owner, variable_prefix = self._expand_variable(target, variable_dirs)
                    link_dir = owner or block_dir
                # URI queries and fragments are not filesystem path text.
                # Retain exact existing filenames containing '?' on hosts
                # that permit them, just like the literal %XX fallback below.
                with_query = target[len(variable_prefix) :].split("#", 1)[0]
                target_path = with_query.split("?", 1)[0]
                if target_path != with_query and (
                    self._exists_in_repo(root, link_dir, with_query)
                    or self._exists_in_repo(root, link_dir, unquote(with_query))
                ):
                    continue
                if not target_path:
                    continue
                # Decode percent-escapes (%20 etc.) for the filesystem
                # lookup only — messages keep the original destination text.
                fs_path = unquote(target_path)
                # A file whose literal name contains %XX sequences and is
                # linked verbatim (e.g. `refs/x%20y.md` exists on disk)
                # linted clean before decoding existed — keep accepting it.
                if fs_path != target_path and self._exists_in_repo(root, link_dir, target_path):
                    continue
                # Resolve relative to the link's base directory
                resolved = safe_resolve(link_dir / fs_path)
                if resolved is None:
                    # Undecodable path (e.g. an embedded %00) cannot exist;
                    # circular symlinks and unreadable parents are likewise
                    # broken references, not paths to probe again unsafely.
                    violations.append(
                        self.violation(
                            f"Broken internal link: [{link.text}]({target}) — target does not exist",
                            block=cf,
                            line=link.body_line,
                            fixable=False,
                        )
                    )
                    continue
                # Ensure the resolved path is within the repo root
                try:
                    resolved.relative_to(root)
                except ValueError:
                    violations.append(
                        self.violation(
                            f"Broken internal link: [{link.text}]({target}) — target is outside repository",
                            block=cf,
                            line=link.body_line,
                            fixable=False,
                        )
                    )
                    continue
                if not safe_exists(resolved):
                    key = (link_dir, fs_path)
                    if key not in suggestions:
                        suggestions[key] = self._find_similar(root, link_dir, fs_path)
                    suggestion = suggestions[key]
                    msg = f"Broken internal link: [{link.text}]({target}) — target does not exist"
                    if suggestion:
                        # unquote: a reference-style definition's prefix
                        # arrives as ``$%7B...%7D``; show it as written.
                        msg += f" (did you mean '{unquote(variable_prefix)}{suggestion}'?)"
                    elif not link.has_dest_span:
                        msg += " (reference-style link — fix the definition manually)"
                    # Keep fix inputs separate from the human message.
                    fix_data = (
                        {
                            "target": target,
                            "suggestion": suggestion,
                            "prefix": variable_prefix,
                        }
                        if suggestion is not None and link.has_dest_span
                        else None
                    )
                    violations.append(
                        self.violation(
                            msg,
                            block=cf,
                            line=link.body_line,
                            fixable=fix_data is not None,
                            fix_data=fix_data,
                        )
                    )
        return violations

    def _variable_dirs(self, context: RepositoryContext, file_path: Path) -> Dict[str, Path]:
        """Each path variable's expansion for a file: its innermost skill and plugin.

        The lint tree's skill and plugin nodes say which directories those
        are, but the file is matched by containment, not tree position: a file
        that ``content-paths`` adds hangs off the tree root even when it lives
        inside a skill. The project ``.claude/`` directory gets a plugin node
        as a content container, but Claude Code sets no plugin root for it, so
        the walk stops looking for one there rather than reaching an
        enclosing plugin.
        """
        if self._variable_roots is None:
            tree = context.lint_tree
            plugins = [n.path for n in tree.find(PluginNode)]
            self._variable_roots = {
                _SKILL_DIR_VARIABLE: self._resolved_dirs(
                    context, [n.path for n in tree.find(SkillNode)]
                ),
                _PLUGIN_ROOT_VARIABLE: self._resolved_dirs(
                    context, [p for p in plugins if not context.is_project_claude_dir(p)]
                ),
            }
        dirs: Dict[str, Optional[Path]] = {}
        current = str(context.resolve_path(file_path) or file_path)
        while len(dirs) < len(self._variable_roots):
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent
            for variable, roots in self._variable_roots.items():
                if variable not in dirs and current in roots:
                    dirs[variable] = Path(current)
            if _PLUGIN_ROOT_VARIABLE not in dirs and context.is_project_claude_dir(Path(current)):
                dirs[_PLUGIN_ROOT_VARIABLE] = None
        return {variable: d for variable, d in dirs.items() if d is not None}

    @staticmethod
    def _resolved_dirs(context: RepositoryContext, paths: List[Path]) -> Set[str]:
        return {str(r) for r in map(context.resolve_path, paths) if r is not None}

    @staticmethod
    def _expand_variable(target: str, dirs: Dict[str, Path]) -> Tuple[Optional[Path], str]:
        """The directory and the prefix to strip when ``target`` starts with a variable."""
        for variable, spelling in _PATH_VARIABLE_SPELLINGS:
            if target.startswith(spelling + "/") and variable in dirs:
                rest = target[len(spelling) :].lstrip("/")
                return dirs[variable], target[: len(target) - len(rest)]
        return None, ""

    @staticmethod
    def _exists_in_repo(root: Path, link_dir: Path, rel_path: str) -> bool:
        """True when ``rel_path`` resolves inside ``root`` and exists."""
        try:
            resolved = safe_resolve(link_dir / rel_path)
            if resolved is None:
                return False
            resolved.relative_to(root)
            return safe_exists(resolved)
        except ValueError:
            return False

    def _collect_repo_paths(self, root: Path) -> List[str]:
        """Collect all file paths in the repo, relative to root."""
        paths = []
        root_str = str(root)
        for dirpath, dirnames, filenames in os.walk(root_str):
            dirnames[:] = [
                d for d in dirnames if d not in {".git", "node_modules", "__pycache__", ".venv"}
            ]
            # Derive relative directory path via string slicing rather than calling
            # Path.relative_to on each file.
            rel_dir = dirpath[len(root_str) + 1 :]
            prefix = rel_dir + os.sep if rel_dir else ""
            for f in filenames:
                paths.append(prefix + f)
        return paths

    def _path_index(self, root: Path) -> Dict[str, List[str]]:
        """Map file name -> repo-relative paths, built once per check()."""
        if self._paths_by_name is None:
            index: Dict[str, List[str]] = {}
            for p in self._collect_repo_paths(root):
                index.setdefault(os.path.basename(p), []).append(p)
            self._paths_by_name = index
            names_by_length: Dict[int, List[str]] = {}
            for name in index:
                names_by_length.setdefault(len(name), []).append(name)
            self._names_by_length = names_by_length
        return self._paths_by_name

    _FUZZY_CUTOFF = 0.6

    def _close_name(self, index: Dict[str, List[str]], target_name: str) -> Optional[str]:
        """Find the closest matching file name, memoized for repeated broken links.

        Filters candidates by length similarity first (using difflib's ratio bounds)
        before running ``get_close_matches``, reducing overhead when comparing against
        large numbers of files.
        """
        if target_name not in self._fuzzy_name_cache:
            la = len(target_name)
            cutoff = self._FUZZY_CUTOFF
            candidates: List[str] = []
            for lb, names in self._names_by_length.items():
                # Use difflib's real_quick_ratio length threshold to filter candidates
                if 2.0 * min(la, lb) / (la + lb) >= cutoff:
                    candidates.extend(names)
            close = difflib.get_close_matches(target_name, candidates, n=1, cutoff=cutoff)
            self._fuzzy_name_cache[target_name] = close[0] if close else None
        return self._fuzzy_name_cache[target_name]

    def _find_similar(self, root: Path, link_dir: Path, target_path: str) -> Optional[str]:
        """Find a similar file path in the repo using fuzzy matching.

        Suggestions are markdown destinations, so they always use forward
        slashes: ``as_posix()`` converts the ``\\`` separators that
        ``os.path.relpath`` / ``relative_to`` produce on Windows (a raw
        ``\\`` would be percent-encoded as ``%5C`` by the fixer). On POSIX
        it is a no-op — a literal ``\\`` there is part of the file name and
        must be preserved.
        """
        index = self._path_index(root)
        target_name = Path(target_path).name
        candidates = index.get(target_name, [])
        if len(candidates) == 1:
            try:
                return Path(candidates[0]).relative_to(link_dir.relative_to(root)).as_posix()
            except ValueError:
                rel = os.path.relpath(root / candidates[0], link_dir)
                return Path(rel).as_posix()
        if not candidates:
            close = self._close_name(index, target_name)
            if close is not None:
                candidates = index.get(close, [])
        if len(candidates) > 1:
            # A common basename like SKILL.md needs directory evidence.
            # Never let filesystem traversal order decide which link to write.
            parent = os.path.dirname(os.path.relpath(link_dir / target_path, root))
            matches = [p for p in candidates if os.path.dirname(p) == parent]
            if not matches:
                matches = [p for p in candidates if p.startswith(parent + os.sep)]
            if len(matches) != 1:
                named = Path(target_path).parent.name
                if named in ("", ".."):
                    return None
                matches = [p for p in candidates if os.path.basename(os.path.dirname(p)) == named]
            if len(matches) != 1:
                return None
            candidates = matches
        if candidates:
            try:
                rel = os.path.relpath(root / candidates[0], link_dir)
                return Path(rel).as_posix()
            except ValueError:
                return Path(candidates[0]).as_posix()
        return None

    def fix(
        self, context: RepositoryContext, violations: List[RuleViolation], **kwargs: object
    ) -> List[AutofixResult]:
        fixes_by_file: Dict[Path, List[tuple]] = defaultdict(list)
        for v in violations:
            if not v.file_path or not v.fix_data:
                continue
            old_target = v.fix_data.get("target")
            suggestion = v.fix_data.get("suggestion")
            prefix = v.fix_data.get("prefix", "")
            if not all(isinstance(value, str) for value in (old_target, suggestion, prefix)):
                continue
            fixes_by_file[v.file_path].append((old_target, suggestion, prefix, v))

        results: List[AutofixResult] = []
        for fpath, replacements in fixes_by_file.items():
            try:
                content = fpath.read_text(encoding="utf-8")
            except OSError:
                continue
            edits = []
            violations_fixed = []
            used_spans = set()
            for old_target, suggestion, prefix, v in replacements:
                if v.block is None or v.file_line is None:
                    continue
                # Preserve the exact query and fragment, including empty
                # delimiters, while replacing only the URI path.
                old_path = old_target.split("#", 1)[0].split("?", 1)[0]
                suffix = old_target[len(old_path) :]
                doc = v.block.markdown
                for link in doc.links():
                    if (
                        not link.has_dest_span
                        or link.file_line != v.file_line
                        or link.href.strip() != old_target
                    ):
                        continue
                    span = file_span(
                        doc,
                        content,
                        link.dest_file_line,
                        link.dest_body_line,
                        link.dest_col_start,
                        link.dest_col_end,
                    )
                    if span is None:
                        continue
                    key = (link.dest_file_line, span[0], span[1])
                    if key in used_spans:
                        continue
                    used_spans.add(key)
                    # Percent-encode the emitted destination: suggestions are
                    # raw filesystem paths, and a raw space (or paren) inside
                    # `](...)` is not parseable markdown — the link would be
                    # silently destroyed. Paths without special characters
                    # pass through unchanged.
                    dest = prefix + quote(suggestion, safe="/")
                    edits.append((link.dest_file_line, span[0], span[1], dest + suffix))
                    violations_fixed.append(v)
                    break
            fixed = splice(content, edits)
            if fixed != content:
                results.append(
                    AutofixResult(
                        rule_id=self.rule_id,
                        file_path=fpath,
                        confidence=AutofixConfidence.SUGGEST,
                        original_content=content,
                        fixed_content=fixed,
                        description=f"Fix {len(violations_fixed)} broken link(s) with likely matches",
                        violations_fixed=violations_fixed,
                    )
                )
        return results

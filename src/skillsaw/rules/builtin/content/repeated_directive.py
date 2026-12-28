"""Content repeated directive rule"""

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from skillsaw.rule import Rule, RuleViolation, Severity
from skillsaw.context import RepositoryContext
from skillsaw.markdown_doc import MarkdownDoc
from skillsaw.blocks import ContentBlock
from skillsaw.rules.builtin.content_analysis import (
    InstructionBudgetAnalyzer,
    RegexTimeout,
    SkillRefBlock,
    gather_all_content_blocks,
    patterns_matching_anywhere,
    regex_timeout,
)

# Reuse the imperative-line definition from the instruction budget so the
# two rules agree on what counts as a directive.  This rule additionally
# strips leading emphasis markers before the gate (see _LEAD_EMPHASIS_RE)
# so bold-lead bullets are recognized.
_IMPERATIVE_RE = InstructionBudgetAnalyzer._IMPERATIVE_RE

_WORD_RE = re.compile(r"[a-z0-9']+")

# Inline code span on a single line, for the parameterized-boilerplate
# check ('Only if `resources` is selected' vs 'Only if `network` ...').
_CODE_SPAN_RE = re.compile(r"`[^`\n]+`")

# "Run 2: Failed tests = [...]" — an enumeration label, not an imperative.
# The leading word only looks like a verb; lists of these are example data.
_ENUMERATION_RE = re.compile(r"^\s*(?:[-*]\s*)?\w+\s+\d+\s*:")

# Emphasis markers leading a directive ('- **Always run make test.**',
# '**Never do X**') hide the verb from the imperative gate.  Strip them
# for gating only — _normalize() is already emphasis-insensitive, so a
# bolded directive and its plain twin compare equal.  The (?=\S) guard
# keeps a bare '*' bullet marker ('- * item') from being treated as
# emphasis.  [*_]+ matches the same strings as an alternation of
# **/__/*/_ runs but linearly — the alternation form backtracks
# exponentially on long marker runs (CodeQL js/redos-style finding).
_LEAD_EMPHASIS_RE = re.compile(r"^(\s*[-*]?\s*)[*_]+(?=\S)")

# A fence marker line inside an HTML block (CommonMark parses the whole
# <Bad>```…```</Bad> region as one html_block token, so markdown-it
# reports no fence there).
_HTML_FENCE_OPEN_RE = re.compile(r"^(`{3,}|~{3,})")

# Wall-clock budget for each user-supplied cluster pattern (issue #316:
# config regexes run against untrusted bodies with a backtracking engine).
_EXTRA_PATTERN_TIMEOUT = 2.0


@dataclass(frozen=True)
class _Cluster:
    """Phrasings that express one policy.

    A *gate* cluster's phrases ("ask before", "wait for approval") name a
    check in front of an action, not a policy on their own: "ask before
    force-pushing" and "ask before deleting data" are two gates.  Its
    matches are restatements only when the actions they gate overlap.
    Any two matches of a non-gate cluster restate its one policy.
    """

    name: str
    patterns: List[re.Pattern]
    gate: bool = False


_DEFAULT_CLUSTERS: List[_Cluster] = [
    _Cluster(
        "approval",
        [
            re.compile(p, re.IGNORECASE)
            for p in (
                r"\bask\s+(?:the\s+user\s+)?(?:first|before)\b",
                r"\bask\s+for\s+(?:approval|confirmation|permission)\b",
                r"\bwait\s+for\s+(?:user\s+)?(?:approval|confirmation|permission)\b",
                # The trailing lookahead rejects incidental phrasing such
                # as troubleshooting notes ("If you get permission errors,
                # check your kubeconfig") — those describe a failure mode,
                # not an approval policy.  The lookahead follows fixed
                # literal alternations, so no backtrackable quantifier can
                # truncate into a false accept.
                r"\b(?:get|obtain|require)s?\s+(?:explicit\s+)?"
                r"(?:approval|confirmation|permission)\b"
                r"(?!\s+(?:errors?|denied|issues?|problems?)\b)",
                r"\bconfirm\s+(?:with\s+the\s+user\s+)?before\b",
                r"\bcheck\s+with\s+the\s+user\s+before\b",
                r"\bdo\s+not\s+proceed\s+without\s+(?:approval|confirmation|asking)\b",
            )
        ],
        gate=True,
    ),
]

# Where the sentence around a gate phrase ends: terminal punctuation
# (closing emphasis, quotes or brackets may follow) before whitespace, a
# spaced dash, or a table-cell pipe.  Not a colon — "Before deploying:
# ask first" keeps its action.
_CLAUSE_END_RE = re.compile(r"[.!?;][*_\"')\]]*(?=\s|$)|\s(?:—|–|--)\s|\|")

# A list marker opening a quoted clause.
_LIST_MARKER_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")

# Characters _CLAUSE_END_RE can end a clause on; inside inline code they
# belong to a command.
_CODE_PUNCTUATION = frozenset(".!?;|—–-")

# Lines of a hard-wrapped sentence read on each side of a gate phrase.
_MAX_WRAPPED_LINES = 2

# Function words and approval vocabulary carry no information about
# which action a gate covers.
_GATE_APPROVAL_WORDS = frozenset("""
    user users human approval approve approved confirmation confirm
    confirmed permission ask asking asked wait waiting
    """.split())
_GATE_STOPWORDS = _GATE_APPROVAL_WORDS | frozenset("""
    a an the and or but nor so if then than that this these those it its
    they them their there here to of in on at by for from with without
    into onto over under about as via per is are was were be been being am
    do does did done has have had having will would shall should can could
    may might must not no never always only also just again each every any
    all some such other more most both either you your we our us me my who
    which what when where how first before after explicit explicitly yes
    """.split())


def _stem(word: str) -> str:
    """Strip one common English suffix and a trailing 'e' or doubled
    consonant, keeping at least three letters."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if not word.endswith("ss"):
        for suffix in ("ing", "ed", "es", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[: -len(suffix)]
                break
    if len(word) > 3 and (word.endswith("e") or (word[-1] == word[-2] and word[-1] not in "aeiou")):
        word = word[:-1]
    return word


# Inflections of the approval vocabulary ("asks", "permissions") carry no
# more meaning than the base word, so those are matched after stemming too.
# Function words are not: the stemmer is lossy, and "note" or "theme" would
# collapse onto "not" or "them".
_GATE_APPROVAL_STEMS = frozenset(_stem(word) for word in _GATE_APPROVAL_WORDS)


@dataclass(frozen=True)
class _ClusterMatch:
    """A line matching a cluster phrase."""

    body_line: int
    phrase: str
    # Gate clusters only: the sentence around the phrase, and the stemmed
    # content words of that sentence outside the phrase — the action it
    # gates.
    clause: str = ""
    action: FrozenSet[str] = frozenset()
    code: FrozenSet[str] = frozenset()
    numbers: FrozenSet[str] = frozenset()


@dataclass
class _Directive:
    """An imperative line prepared for pairwise comparison."""

    body_line: int
    text: str
    words: List[str] = field(repr=False)
    # Words with code-span content collapsed to a placeholder: two
    # directives equal here but different in `words` differ only in their
    # code parameter and state different instructions.
    masked: tuple = field(repr=False, default=())


class ContentRepeatedDirectiveRule(Rule):
    """Detect the same directive stated more than once within a file"""

    repo_types = None  # instruction content appears in every repo type
    default_enabled = "auto"
    since = "0.17.0"

    _DEFAULT_THRESHOLD = 0.85
    _DEFAULT_MIN_WORDS = 4
    _DEFAULT_MIN_DISTANCE = 4
    # High enough that realistic large instruction files (measured: a
    # 2000-line CLAUDE.md with ~1150 directives) are still fully scanned,
    # while bounding the O(n^2) similarity stage on degenerate or
    # adversarial inputs whose word-multiset overlap defeats the
    # quick_ratio prefilter.
    _DEFAULT_MAX_DIRECTIVES = 1500
    _DEFAULT_GATE_OVERLAP = 0.5

    config_schema = {
        "similarity-threshold": {
            "type": "float",
            "default": _DEFAULT_THRESHOLD,
            "description": (
                "Similarity ratio (0-1] at or above which two directive lines "
                "in the same file are considered restatements; identical "
                "lines always fire"
            ),
        },
        "min-directive-words": {
            "type": "int",
            "default": _DEFAULT_MIN_WORDS,
            "description": (
                "Minimum number of words a directive line must contain to "
                "participate in similarity comparison (phrase clusters are "
                "not length-limited)"
            ),
        },
        "min-line-distance": {
            "type": "int",
            "default": _DEFAULT_MIN_DISTANCE,
            "description": (
                "Minimum number of lines between two directives before they "
                "are compared — neighboring similar bullets are usually "
                "intentional parallel structure, not repetition"
            ),
        },
        "similarity-max-directives": {
            "type": "int",
            "default": _DEFAULT_MAX_DIRECTIVES,
            "description": (
                "Maximum number of directives per file entering pairwise "
                "similarity comparison; directives beyond the cap are still "
                "checked for exact repeats (a linear scan) but skip the "
                "quadratic near-duplicate stage; the same cap bounds the "
                "approval gates per file compared against each other"
            ),
        },
        "gate-action-overlap": {
            "type": "float",
            "default": _DEFAULT_GATE_OVERLAP,
            "description": (
                "Share (0-1] of the shorter gated action's content words two "
                "approval gates must have in common to count as one gate "
                "stated twice. Higher values require closer wording"
            ),
        },
        "extra-clusters": {
            "type": "dict",
            "default": {},
            "description": (
                "Additional phrase clusters keyed by cluster name, each a "
                "list of regex patterns that express the same policy; any two "
                "different lines matching one cluster are flagged as "
                "restatements, whatever else the lines say"
            ),
        },
    }

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        threshold = self.config.get("similarity-threshold", self._DEFAULT_THRESHOLD)
        if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
            raise ValueError(
                f"'similarity-threshold' for rule '{self.rule_id}' must be a "
                f"number, got {type(threshold).__name__}"
            )
        if not 0 < threshold <= 1:
            raise ValueError(
                f"'similarity-threshold' for rule '{self.rule_id}' must be "
                f"greater than 0 and at most 1, got {threshold}"
            )
        self._threshold = float(threshold)

        min_words = self.config.get("min-directive-words", self._DEFAULT_MIN_WORDS)
        if not isinstance(min_words, int) or isinstance(min_words, bool):
            raise ValueError(
                f"'min-directive-words' for rule '{self.rule_id}' must be an "
                f"integer, got {type(min_words).__name__}"
            )
        if min_words < 2:
            raise ValueError(
                f"'min-directive-words' for rule '{self.rule_id}' must be at "
                f"least 2, got {min_words}"
            )
        self._min_words = min_words

        min_distance = self.config.get("min-line-distance", self._DEFAULT_MIN_DISTANCE)
        if not isinstance(min_distance, int) or isinstance(min_distance, bool):
            raise ValueError(
                f"'min-line-distance' for rule '{self.rule_id}' must be an "
                f"integer, got {type(min_distance).__name__}"
            )
        if min_distance < 1:
            raise ValueError(
                f"'min-line-distance' for rule '{self.rule_id}' must be at "
                f"least 1, got {min_distance}"
            )
        self._min_distance = min_distance

        max_directives = self.config.get("similarity-max-directives", self._DEFAULT_MAX_DIRECTIVES)
        if not isinstance(max_directives, int) or isinstance(max_directives, bool):
            raise ValueError(
                f"'similarity-max-directives' for rule '{self.rule_id}' must "
                f"be an integer, got {type(max_directives).__name__}"
            )
        if max_directives < 2:
            raise ValueError(
                f"'similarity-max-directives' for rule '{self.rule_id}' must "
                f"be at least 2, got {max_directives}"
            )
        self._max_directives = max_directives

        overlap = self.setting("gate-action-overlap")
        if not isinstance(overlap, (int, float)) or isinstance(overlap, bool):
            raise ValueError(
                f"'gate-action-overlap' for rule '{self.rule_id}' must be a "
                f"number, got {type(overlap).__name__}"
            )
        if not 0 < overlap <= 1:
            raise ValueError(
                f"'gate-action-overlap' for rule '{self.rule_id}' must be "
                f"greater than 0 and at most 1, got {overlap}"
            )
        self._gate_overlap = float(overlap)
        self._extra_clusters = self._parse_extra_clusters()

    def _parse_extra_clusters(self) -> List[_Cluster]:
        raw = self.config.get("extra-clusters")
        if raw is None:
            raw = {}
        if not isinstance(raw, dict):
            raise ValueError(
                f"'extra-clusters' for rule '{self.rule_id}' must be a mapping "
                f"of cluster name to a list of patterns, got {type(raw).__name__}"
            )
        clusters: List[_Cluster] = []
        for name, patterns in raw.items():
            if not isinstance(patterns, list) or not all(isinstance(p, str) for p in patterns):
                raise ValueError(
                    f"Cluster '{name}' for rule '{self.rule_id}' must be a "
                    f"list of pattern strings"
                )
            compiled: List[re.Pattern] = []
            for p in patterns:
                try:
                    compiled.append(re.compile(p, re.IGNORECASE))
                except re.error as err:
                    raise ValueError(
                        f"Invalid pattern {p!r} in cluster '{name}' for rule "
                        f"'{self.rule_id}': {err}"
                    ) from err
            if compiled:
                clusters.append(_Cluster(name, compiled))
        return clusters

    @property
    def rule_id(self) -> str:
        return "content-repeated-directive"

    @property
    def description(self) -> str:
        return "Detect the same directive stated more than once within a file"

    def default_severity(self) -> Severity:
        # Advice, not correctness: whether two similar directives are one
        # instruction stated twice or two deliberately-scoped rules is a
        # judgement call the linter cannot make.  Raise the severity in
        # `.skillsaw.yaml` to hold a repo to a stricter line.
        return Severity.INFO

    _REFERENCE_BLOCK_TYPES = (SkillRefBlock,)

    @staticmethod
    def _scan_body(cf: ContentBlock):
        """(prose, fence start lines) — fenced code blanked, inline code kept.

        ``read_body(strip_code_blocks=True)`` also blanks inline code
        spans, but a code span is often the only token distinguishing two
        directives ('Run `make test` …' vs 'Run `make lint` …') —
        comparing without it manufactures false duplicates.
        """
        body = cf.read_body(strip_code_blocks=False)
        if not body:
            return None, frozenset()
        lines = body.split("\n")
        fence_starts = set()
        for fence in cf.markdown.fences():
            fence_starts.add(fence.body_line_start)
            for i in range(fence.body_line_start - 1, min(fence.body_line_end, len(lines))):
                lines[i] = ""
        for start0, end0 in ContentRepeatedDirectiveRule._html_block_line_spans(cf.markdown):
            ContentRepeatedDirectiveRule._blank_html_block_fences(lines, fence_starts, start0, end0)
        return "\n".join(lines), frozenset(fence_starts)

    @staticmethod
    def _html_block_line_spans(doc) -> List[Tuple[int, int]]:
        """0-based (start, end) line spans of block-level HTML tokens.

        A fenced example wrapped in an HTML tag with no intervening blank
        line — the common <Bad>/<Good> pattern in skill-authoring docs —
        is swallowed into one ``html_block`` token, so ``fences()`` never
        reports the fence.
        """
        return doc.html_block_spans()

    @staticmethod
    def _blank_html_block_fences(
        lines: List[str], fence_starts: set, start0: int, end0: int
    ) -> None:
        """Blank fence marker and interior lines inside an HTML block.

        The quoted example text inside such a fence is illustrative, not a
        live directive.  Non-fence lines of the HTML block (tags, prose)
        keep their current treatment.
        """
        in_fence = False
        fence_char = ""
        fence_len = 0
        for i in range(start0, min(end0, len(lines))):
            stripped = lines[i].strip()
            if not in_fence:
                m = _HTML_FENCE_OPEN_RE.match(stripped)
                if m:
                    marker = m.group(1)
                    fence_char = marker[0]
                    fence_len = len(marker)
                    in_fence = True
                    fence_starts.add(i + 1)
                    lines[i] = ""
            else:
                closes = (
                    bool(stripped) and set(stripped) == {fence_char} and len(stripped) >= fence_len
                )
                lines[i] = ""
                if closes:
                    in_fence = False

    @staticmethod
    def _normalize(line: str) -> List[str]:
        return _WORD_RE.findall(line.lower())

    def _extract_directives(self, body: str, fence_starts: frozenset) -> List[_Directive]:
        directives: List[_Directive] = []
        for line_num, line in enumerate(body.splitlines(), 1):
            # Gate on a copy with leading emphasis markers stripped so
            # '- **Always run make test.**' is recognized; the original
            # line is kept for the message text and normalization.
            gate = _LEAD_EMPHASIS_RE.sub(r"\1", line)
            if not _IMPERATIVE_RE.match(gate):
                continue
            if _ENUMERATION_RE.match(gate):
                continue
            # "Add to `customizations.vscode.extensions`:" followed by a
            # fence is a caption for the code below — parallel sections
            # repeat the caption while the code (the real content) differs.
            if line.rstrip().endswith(":") and (
                line_num + 1 in fence_starts or line_num + 2 in fence_starts
            ):
                continue
            # A wholly-emphasized line ending in ':' ('**Build in
            # build.sh:**') is a pseudo-heading labelling the content
            # below, not an instruction — parallel sections repeat it by
            # design.
            if (
                gate != line
                and line.rstrip().endswith(("*", "_"))
                and gate.rstrip().rstrip("*_").rstrip().endswith(":")
            ):
                continue
            words = self._normalize(line)
            if len(words) < self._min_words:
                continue
            masked = tuple(self._normalize(_CODE_SPAN_RE.sub(" codespanparam ", line)))
            directives.append(_Directive(line_num, line.strip(), words, masked))
        return directives

    @staticmethod
    def _truncate(text: str, limit: int = 60) -> str:
        return text if len(text) <= limit else text[: limit - 1] + "…"

    def _similarity_violations(
        self, cf: ContentBlock, body: str, fence_starts: frozenset, reported: set
    ) -> List[RuleViolation]:
        directives = self._extract_directives(body, fence_starts)
        if len(directives) < 2:
            return []
        threshold = self._threshold
        violations: List[RuleViolation] = []
        # Bound the O(n^2) stage: only the first `similarity-max-directives`
        # directives enter pairwise comparison.  Directives beyond the cap
        # are still checked for exact repeats below — a linear scan — so
        # the highest-signal finding survives on degenerate inputs.
        compared = directives[: self._max_directives]
        matcher = SequenceMatcher(autojunk=False)
        for j in range(1, len(compared)):
            anchor = compared[j]
            matcher.set_seq2(anchor.words)
            anchor_len = len(anchor.words)
            for i in range(j):
                other = compared[i]
                if anchor.body_line - other.body_line < self._min_distance:
                    continue
                if other.body_line in reported:
                    continue
                other_len = len(other.words)
                # real_quick_ratio() length bound computed from stored
                # lengths — results-identical to calling ratio() directly.
                if 2.0 * min(other_len, anchor_len) / (other_len + anchor_len) < threshold:
                    continue
                matcher.set_seq1(other.words)
                if matcher.quick_ratio() < threshold:
                    continue
                if anchor.words != other.words and anchor.masked == other.masked:
                    # The pair differs only inside code spans — a
                    # parameterized template ('Only if `resources` ...' /
                    # 'Only if `network` ...'), not a restated instruction.
                    continue
                ratio = matcher.ratio()
                if ratio < threshold:
                    continue
                percent = int(ratio * 100)
                qualifier = "repeats" if ratio == 1.0 else f"restates ({percent}% similar)"
                violations.append(
                    self.violation(
                        f"Directive '{self._truncate(anchor.text)}' {qualifier} "
                        f"the directive at line {cf.file_line(other.body_line)} — "
                        f"state each instruction once",
                        block=cf,
                        line=anchor.body_line,
                        severity=(
                            Severity.INFO if isinstance(cf, self._REFERENCE_BLOCK_TYPES) else None
                        ),
                    )
                )
                reported.add(anchor.body_line)
                break
        if len(directives) > len(compared):
            violations.extend(
                self._exact_repeat_violations(cf, directives, len(compared), reported)
            )
        return violations

    def _exact_repeat_violations(
        self, cf: ContentBlock, directives: List[_Directive], cap: int, reported: set
    ) -> List[RuleViolation]:
        """Exact-repeat detection for directives past the similarity cap.

        A linear scan keyed on normalized words: each beyond-cap directive
        is compared against the earliest earlier identical directive, the
        same pair the pairwise loop would have reported first.
        """
        violations: List[RuleViolation] = []
        first_seen: Dict[tuple, _Directive] = {}
        for idx, directive in enumerate(directives):
            key = tuple(directive.words)
            if idx >= cap:
                earlier = first_seen.get(key)
                if (
                    earlier is not None
                    and directive.body_line - earlier.body_line >= self._min_distance
                    and earlier.body_line not in reported
                    and directive.body_line not in reported
                ):
                    violations.append(
                        self.violation(
                            f"Directive '{self._truncate(directive.text)}' repeats "
                            f"the directive at line {cf.file_line(earlier.body_line)} — "
                            f"state each instruction once",
                            block=cf,
                            line=directive.body_line,
                            severity=(
                                Severity.INFO
                                if isinstance(cf, self._REFERENCE_BLOCK_TYPES)
                                else None
                            ),
                        )
                    )
                    reported.add(directive.body_line)
            first_seen.setdefault(key, directive)
        return violations

    def _cluster_violations(
        self, cf: ContentBlock, body: str, reported: set
    ) -> List[RuleViolation]:
        violations: List[RuleViolation] = []
        clusters = [(c, False) for c in _DEFAULT_CLUSTERS]
        clusters += [(c, True) for c in self._extra_clusters]
        for cluster, untrusted in clusters:
            try:
                if untrusted:
                    with regex_timeout(_EXTRA_PATTERN_TIMEOUT):
                        matches = self._cluster_matches(cf, body, cluster)
                else:
                    matches = self._cluster_matches(cf, body, cluster)
            except RegexTimeout:
                violations.append(
                    self.violation(
                        f"Skipped cluster '{cluster.name}' (exceeded "
                        f"{_EXTRA_PATTERN_TIMEOUT:g}s budget — possible "
                        f"catastrophic backtracking)",
                        block=cf,
                    )
                )
                continue
            for j in range(1, len(matches)):
                match = matches[j]
                if match.body_line in reported:
                    continue
                earlier = self._restated(match, matches[:j]) if cluster.gate else matches[0]
                if earlier is None:
                    continue
                if cluster.gate:
                    message = (
                        f"'{self._truncate(match.clause)}' restates the "
                        f"{cluster.name} gate already stated at line "
                        f"{cf.file_line(earlier.body_line)} "
                        f"('{self._truncate(earlier.clause)}') — state each gate once"
                    )
                else:
                    message = (
                        f"'{match.phrase}' restates the {cluster.name} policy already "
                        f"stated at line {cf.file_line(earlier.body_line)} "
                        f"('{earlier.phrase}') — state the policy once"
                    )
                # INFO, not the rule severity: whether two statements are
                # one policy or two deliberately scoped ones is a judgement
                # call — worth a look, not a defect.
                violations.append(
                    self.violation(message, block=cf, line=match.body_line, severity=Severity.INFO)
                )
                reported.add(match.body_line)
        return violations

    def _restated(
        self, match: _ClusterMatch, earlier: List[_ClusterMatch]
    ) -> Optional[_ClusterMatch]:
        """The first earlier match that *match* restates, if any.

        A gate restates an earlier gate only when their gated actions
        share at least ``gate-action-overlap`` of the shorter action's
        words — and two of them unless that action is one word, so one
        shared incidental word ("run", "file") is not enough.  A gate whose
        sentence names no action ("Wait for approval.") is not compared:
        it gates whatever the step around it does.
        """
        action = match.action
        if not action:
            return None
        for other in earlier:
            if not other.action:
                continue
            # The shared words in "run git push" and "run git pull" do
            # not outweigh different commands or numeric identifiers.
            if match.code and other.code and match.code.isdisjoint(other.code):
                continue
            if match.numbers and other.numbers and match.numbers != other.numbers:
                continue
            shared = len(action & other.action)
            shorter = min(len(action), len(other.action))
            if shared >= min(2, shorter) and shared >= self._gate_overlap * shorter:
                return other
        return None

    def _cluster_matches(
        self,
        cf: ContentBlock,
        body: str,
        cluster: _Cluster,
    ) -> List[_ClusterMatch]:
        """One match per line — a line restating a policy twice is still
        one statement of it."""
        active = patterns_matching_anywhere(body, [(p,) for p in cluster.patterns])
        if not active:
            return []
        lines = body.split("\n")
        if cluster.gate:
            paragraphs, boundaries = self._gate_lines(cf, lines)
        matches: List[_ClusterMatch] = []
        for idx, line in enumerate(lines):
            # A heading naming a policy section ("### Require Explicit
            # Approval") is not a statement of the policy, and an HTML
            # comment (suppression directives, commented-out prose) is
            # not delivered to the agent at all.
            stripped = line.lstrip()
            if stripped.startswith("#") or stripped.startswith("<!--"):
                continue
            # The earliest phrase on the line is the gate whose action the
            # sentence names, whichever pattern matches it.
            found = [m for m in (pattern.search(line) for (pattern,) in active) if m]
            if not found:
                continue
            m = min(found, key=lambda match: match.start())
            if not cluster.gate:
                matches.append(_ClusterMatch(idx + 1, m.group()))
                continue
            before, after = self._gate_context(
                lines, boundaries, paragraphs[idx], idx, m.start(), m.end()
            )
            matches.append(self._gate_match(idx + 1, m.group(), before, after))
            if len(matches) >= self._max_directives:
                break
        return matches

    @staticmethod
    def _gate_lines(
        cf: ContentBlock, lines: List[str]
    ) -> Tuple[List[Optional[Tuple[int, int]]], List[str]]:
        """Build sentence boundaries only for blocks containing approval phrases."""
        # A wrapped sentence continues only within its own paragraph, as
        # the Markdown AST draws it (list items and blockquotes included).
        paragraphs: List[Optional[Tuple[int, int]]] = [None] * len(lines)
        for start0, end0 in cf.markdown.paragraph_spans():
            for i in range(start0, min(end0, len(lines))):
                paragraphs[i] = (start0, end0)
        # Punctuation inside inline code (`git fetch; git push`, `a | b`) is
        # part of a command, not a sentence end: find clause boundaries on a
        # copy with it blanked, column for column.
        delimiters = [list(line) for line in lines]
        for span in cf.markdown.code_spans():
            # A span wrapped across lines has no single-line columns; its
            # punctuation can still end a clause.
            if span.multiline or span.col_start is None or span.col_end is None:
                continue
            row = delimiters[span.body_line - 1]
            for col in range(span.col_start, min(span.col_end, len(row))):
                if row[col] in _CODE_PUNCTUATION:
                    row[col] = " "
        boundaries = ["".join(row) for row in delimiters]
        return paragraphs, boundaries

    @staticmethod
    def _gate_context(
        lines: List[str],
        boundaries: List[str],
        paragraph: Optional[Tuple[int, int]],
        idx: int,
        start: int,
        end: int,
    ) -> Tuple[str, str]:
        """Text of the gate phrase's sentence before and after the phrase.

        Follows a hard-wrapped sentence up to ``_MAX_WRAPPED_LINES`` lines
        each way, stopping at a sentence end or the edge of the line's
        *paragraph*; any other line is read alone. Sentence ends are found
        in *boundaries*, the lines with inline-code punctuation blanked.
        """
        first, last = paragraph if paragraph is not None else (idx, idx + 1)
        line = lines[idx]
        before = line[:start]
        ends = list(_CLAUSE_END_RE.finditer(boundaries[idx][:start]))
        if ends:
            before = before[ends[-1].end() :]
        else:
            for prev_idx in range(idx - 1, max(first, idx - _MAX_WRAPPED_LINES) - 1, -1):
                prev = lines[prev_idx]
                ends = list(_CLAUSE_END_RE.finditer(boundaries[prev_idx]))
                before = (prev[ends[-1].end() :] if ends else prev) + " " + before
                if ends:
                    break
        after = line[end:]
        m = _CLAUSE_END_RE.search(boundaries[idx][end:])
        if m:
            after = after[: m.start()]
        else:
            for nxt_idx in range(idx + 1, min(last, idx + 1 + _MAX_WRAPPED_LINES)):
                nxt = lines[nxt_idx]
                m = _CLAUSE_END_RE.search(boundaries[nxt_idx])
                after += " " + (nxt[: m.start()] if m else nxt)
                if m:
                    break
        return before, after

    @staticmethod
    def _gate_match(line: int, phrase: str, before: str, after: str) -> _ClusterMatch:
        """Keep commands and numbers separate from the stemmed action words."""
        clause = _LIST_MARKER_RE.sub("", " ".join((before + phrase + after).split())).strip("*_ ")
        action = _LIST_MARKER_RE.sub("", (before + " " + after).strip())
        code: FrozenSet[str] = frozenset()
        if "`" in action or "</" in action:
            doc = MarkdownDoc(action)
            code = frozenset(span.content for span in doc.code_spans())
            # Read paired markup as prose. Leave standalone placeholders
            # such as <branch> in plain instructions intact.
            if "</" in action:
                action = " ".join([seg.text for seg in doc.text_segments()] + list(code))
        words = set()
        numbers = set()
        for word in _WORD_RE.findall(action.lower()):
            word = word.strip("'")
            if word.isdigit():
                numbers.add(word)
                continue
            # Two-letter commands and acronyms (rm, db, s3) can distinguish gates.
            if len(word) < 2 or word in _GATE_STOPWORDS:
                continue
            stem = _stem(word)
            if stem not in _GATE_APPROVAL_STEMS:
                words.add(stem)
        return _ClusterMatch(line, phrase, clause, frozenset(words), code, frozenset(numbers))

    def check(self, context: RepositoryContext) -> List[RuleViolation]:
        violations: List[RuleViolation] = []
        for cf in gather_all_content_blocks(context):
            body, fence_starts = self._scan_body(cf)
            if not body:
                continue
            reported: set = set()
            violations.extend(self._similarity_violations(cf, body, fence_starts, reported))
            violations.extend(self._cluster_violations(cf, body, reported))
        return violations

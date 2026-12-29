"""Unit tests for dropping findings a mirrored copy repeats."""

from pathlib import Path, PureWindowsPath

import pytest

from skillsaw.mirror_copies import _canonical_order, _mirror, mirror_duplicate_ids
from skillsaw.rule import RuleViolation, Severity
from skillsaw.utils import has_generated_marker

SKILL = (
    "---\n"
    "name: release-notes\n"
    "description: Draft release notes from merged pull requests.\n"
    "---\n"
    "\n"
    "# Release notes\n"
    "\n"
    "Handle missing fragments gracefully.\n"
)
STAMP = "<!-- Generated from .agents/skills. Do not edit. -->\n"


def _stamped(text: str) -> str:
    """Insert *STAMP* after the frontmatter, as a mirroring script would."""
    head, _, body = text.partition("---\n\n")
    return f"{head}---\n{STAMP}\n{body}"


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _finding(path: Path, line, rule="content-weak-language", message=None):
    return RuleViolation(
        rule_id=rule,
        severity=Severity.INFO,
        message=message or "Weak language (vagueness): 'gracefully'",
        file_path=path,
        line=line,
    )


def _drop(violations, root):
    """(kept, dropped) for *violations*."""
    repeats = mirror_duplicate_ids(violations, root, lambda p: p.resolve())
    return [v for v in violations if id(v) not in repeats], [
        v for v in violations if id(v) in repeats
    ]


def test_byte_identical_copy_reports_once(tmp_path):
    source = _write(tmp_path, "skills/release-notes/SKILL.md", SKILL)
    copy = _write(tmp_path, ".agents/skills/release-notes/SKILL.md", SKILL)
    kept, dropped = _drop([_finding(copy, 8), _finding(source, 8)], tmp_path)
    # The copy under a hidden tool directory defers to the visible original.
    assert [v.file_path for v in kept] == [source]
    assert [v.file_path for v in dropped] == [copy]


def test_stamped_copy_maps_lines_across_the_stamp(tmp_path):
    source = _write(tmp_path, ".agents/skills/release-notes/SKILL.md", SKILL)
    copy = _write(tmp_path, ".claude/skills/release-notes/SKILL.md", _stamped(SKILL))
    assert copy.read_text().splitlines()[8] == "Handle missing fragments gracefully."
    kept, dropped = _drop([_finding(source, 8), _finding(copy, 9)], tmp_path)
    assert [v.file_path for v in kept] == [source]
    assert [v.file_path for v in dropped] == [copy]


def test_unstamped_source_wins_even_in_a_hidden_directory(tmp_path):
    source = _write(tmp_path, ".agents/skills/release-notes/SKILL.md", SKILL)
    copy = _write(tmp_path, "skills/release-notes/SKILL.md", _stamped(SKILL))
    kept, _ = _drop([_finding(copy, 9), _finding(source, 8)], tmp_path)
    assert [v.file_path for v in kept] == [source]


def test_numbers_quoted_in_messages_shift_with_the_stamp(tmp_path):
    source = _write(tmp_path, ".agents/skills/release-notes/SKILL.md", SKILL)
    copy = _write(tmp_path, ".claude/skills/release-notes/SKILL.md", _stamped(SKILL))
    rule = "content-repeated-directive"
    kept, _ = _drop(
        [
            _finding(source, 8, rule, "'ask first' restates the policy at line 6"),
            _finding(copy, 9, rule, "'ask first' restates the policy at line 7"),
        ],
        tmp_path,
    )
    assert [v.file_path for v in kept] == [source]


def test_other_numbers_in_messages_must_match(tmp_path):
    """Only same-file "line N" references are shifted by a stamp; another
    file's path and line, as content-instruction-drift quotes them, are not."""
    source = _write(tmp_path, ".agents/skills/release-notes/SKILL.md", SKILL)
    copy = _write(tmp_path, ".claude/skills/release-notes/SKILL.md", _stamped(SKILL))
    rule = "content-instruction-drift"
    kept, dropped = _drop(
        [
            _finding(source, 8, rule, "'Release notes' in docs/v1/SKILL.md:6 drifts"),
            _finding(copy, 9, rule, "'Release notes' in docs/v2/SKILL.md:6 drifts"),
        ],
        tmp_path,
    )
    assert len(kept) == 2 and dropped == []


def test_finding_unique_to_the_copy_is_kept(tmp_path):
    """A copy parsed in another role (a Claude agent) has its own findings."""
    source = _write(tmp_path, ".agents/agents/reviewer.md", SKILL)
    copy = _write(tmp_path, ".claude/agents/reviewer.md", _stamped(SKILL))
    routing = _finding(copy, 3, "content-description-routing", "Description lacks 'Use when'")
    kept, dropped = _drop([_finding(source, 8), _finding(copy, 9), routing], tmp_path)
    assert routing in kept
    assert [v.file_path for v in dropped] == [copy]


def test_finding_on_a_different_line_is_kept(tmp_path):
    source = _write(tmp_path, ".agents/skills/release-notes/SKILL.md", SKILL)
    copy = _write(tmp_path, ".claude/skills/release-notes/SKILL.md", _stamped(SKILL))
    kept, dropped = _drop([_finding(source, 8), _finding(copy, 6)], tmp_path)
    assert len(kept) == 2 and dropped == []


def test_copy_reports_again_once_the_original_is_fixed(tmp_path):
    _write(tmp_path, ".agents/skills/release-notes/SKILL.md", SKILL)
    copy = _write(tmp_path, ".claude/skills/release-notes/SKILL.md", _stamped(SKILL))
    finding = _finding(copy, 9)
    assert _drop([finding], tmp_path) == ([finding], [])


def test_edited_copy_is_not_a_mirror(tmp_path):
    source = _write(tmp_path, ".agents/skills/release-notes/SKILL.md", SKILL)
    copy = _write(
        tmp_path,
        ".claude/skills/release-notes/SKILL.md",
        SKILL.replace("missing fragments", "absent fragments"),
    )
    kept, dropped = _drop([_finding(source, 8), _finding(copy, 8)], tmp_path)
    assert len(kept) == 2 and dropped == []


@pytest.mark.parametrize(
    "rule",
    [
        # A relative reference resolves against each copy's own directory.
        "content-broken-internal-reference",
        "content-unlinked-internal-reference",
        # Each copy loads into its own consumer's context.
        "context-budget",
        "security-invisible-unicode",
    ],
)
def test_findings_the_text_alone_does_not_decide_are_kept(tmp_path, rule):
    source = _write(tmp_path, ".agents/skills/release-notes/SKILL.md", SKILL)
    copy = _write(tmp_path, ".claude/skills/release-notes/SKILL.md", SKILL)
    kept, dropped = _drop([_finding(source, 8, rule), _finding(copy, 8, rule)], tmp_path)
    assert len(kept) == 2 and dropped == []


@pytest.mark.parametrize(
    "stamp",
    [
        "<!-- Generated from .agents/skills. Do not edit. -->",
        "<!-- AUTO-GENERATED — DO NOT EDIT. Built by scripts/sync.sh -->",
        "# Code generated by mirror-skills. DO NOT EDIT.",
        "# Notice\nDo not edit. Generated from the source tree.",
        "Generated by APM CLI",
        "Do not edit manually",
    ],
)
def test_generated_marker_recognizes_common_stamps(stamp):
    assert has_generated_marker(stamp)


def test_generated_marker_ignores_prose_about_generation():
    assert not has_generated_marker("Release notes are generated from merged pull requests.")
    assert not has_generated_marker("Generated from templates.\nDo not edit the settings.")
    assert not has_generated_marker("Do not edit the settings.\nGenerated from templates.")


def test_windows_path_order_prefers_visible_then_shallow():
    root = PureWindowsPath("C:/repo")
    mirror = _mirror(SKILL)
    paths = [root / name for name in (".agents/x.md", "a/b/x.md", "z/x.md")]
    assert sorted(paths, key=lambda path: _canonical_order(root, path, mirror)) == paths[::-1]


@pytest.mark.parametrize(
    "template",
    [
        "Do not edit manually. Handle {} gracefully.\n",
        "```\nGenerated from {}. Do not edit.\n```\n",
    ],
)
def test_marker_in_prose_or_example_does_not_make_mirrors(tmp_path, template):
    files = [_write(tmp_path, name, template.format(name) + SKILL) for name in ("a.md", "b.md")]
    findings = [_finding(path, 8 + template.count("\n")) for path in files]
    assert _drop(findings, tmp_path) == (findings, [])


def test_stamp_lines_never_match(tmp_path):
    files = [
        _write(tmp_path, name, f"<!-- Generated from {name}. Do not edit. -->\n" + SKILL)
        for name in ("a.md", "b.md")
    ]
    first, second = [_finding(path, 1) for path in files]
    common, duplicate = [_finding(path, 9) for path in files]
    assert _drop([first, second, common, duplicate], tmp_path) == (
        [first, second, common],
        [duplicate],
    )


def test_preferred_path_is_chosen_per_finding(tmp_path):
    a, b, c = [_write(tmp_path, name, SKILL) for name in ("a.md", "b.md", "c.md")]
    unrelated = _finding(a, 8)
    routing = [_finding(path, 3, "content-description-routing") for path in (b, c)]
    assert _drop(routing, tmp_path) == ([routing[0]], [routing[1]])
    assert _drop([unrelated, *routing], tmp_path) == ([unrelated, routing[0]], [routing[1]])

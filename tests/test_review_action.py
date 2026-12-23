"""Which pull request, if any, the ``review`` action comments on."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from skillsaw.utils import read_yaml_commented

ROOT = Path(__file__).resolve().parents[1]
TESTED = "a" * 40
NEWER = "b" * 40

pytestmark = pytest.mark.skipif(
    os.name == "nt" or not shutil.which("jq"), reason="Runs the action's shell step, which uses jq"
)


def run_step(tmp_path, *, head=None, artifact_sha=TESTED):
    """Run the action's post step for a run of fork/web:feature at TESTED."""
    action, error, _ = read_yaml_commented(ROOT / "review" / "action.yml")
    assert error is None
    (script,) = [s["run"] for s in action["runs"]["steps"] if s["name"] == "Post PR review"]
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    (downloads / "report.json").write_text("{}")
    (downloads / "skillsaw-pr-number").write_text("7")
    (downloads / "skillsaw-head-sha").write_text(artifact_sha)
    script = script.replace("/tmp/skillsaw-review", str(downloads))
    script = script.replace("${{ github.action_path }}", str(ROOT / "review"))

    pr_head = {"sha": TESTED, "ref": "feature", "repo": {"full_name": "fork/web"}, **(head or {})}
    (tmp_path / "pr.json").write_text(json.dumps({"number": 7, "head": pr_head}))
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    stubs = {
        "gh": f'[ "$*" = "api repos/acme/web/pulls/7" ] && cat "{tmp_path}/pr.json"',
        "python3": 'echo "posted to #$PR_NUMBER at $HEAD_SHA"',
    }
    for name, body in stubs.items():
        (fake_bin / name).write_text(f"#!/bin/sh\n{body}\n")
        (fake_bin / name).chmod(0o755)
    return subprocess.run(
        ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", script],
        env={
            **os.environ,
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
            "GITHUB_REPOSITORY": "acme/web",
            "EVENT_HEAD_SHA": TESTED,
            "EVENT_HEAD_REPO": "fork/web",
            "EVENT_HEAD_BRANCH": "feature",
        },
        capture_output=True,
        text=True,
        timeout=10,
    )


def test_a_fork_pull_request_gets_its_review(tmp_path):
    result = run_step(tmp_path)
    assert (result.returncode, result.stdout) == (0, f"posted to #7 at {TESTED}\n")


def test_a_replaced_commit_is_skipped(tmp_path):
    result = run_step(tmp_path, head={"sha": NEWER})
    assert result.returncode == 0
    assert result.stdout == "PR #7 has moved on from the tested commit; nothing to post.\n"


@pytest.mark.parametrize(
    "case",
    [
        {"head": {"ref": "other"}},
        {"head": {"repo": {"full_name": "acme/web"}}},
        {"head": {"repo": None}},
        {"head": {"sha": NEWER, "ref": "other"}},
        {"artifact_sha": NEWER},
    ],
    ids=["other-branch", "other-repo", "deleted-fork", "moved-other-pr", "artifact-commit"],
)
def test_a_mismatch_is_refused(tmp_path, case):
    result = run_step(tmp_path, **case)
    assert result.returncode == 1
    assert "refusing to post" in result.stdout and "posted" not in result.stdout

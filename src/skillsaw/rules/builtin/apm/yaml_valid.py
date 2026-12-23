"""
Rule: apm-yaml-valid
"""

from pathlib import Path
from typing import List, Optional, Tuple

import yaml
from yaml.tokens import AliasToken, AnchorToken

from skillsaw.rule import Rule, RuleViolation, Severity
from skillsaw.context import RepositoryContext
from skillsaw.diagnostics import safe_display
from skillsaw.lint_target import ApmConfigNode
from skillsaw.rules.builtin.utils import commented_key_line, read_yaml_commented
from skillsaw.utils import _SAFE_LOADER, read_text


def _first_anchor(path: Path) -> Optional[Tuple[str, int]]:
    """The first YAML anchor or alias in *path*, as ``(spelling, line)``."""
    content = read_text(path) or ""
    if "&" not in content and "*" not in content:
        return None
    try:
        for token in yaml.scan(content, Loader=_SAFE_LOADER):
            if isinstance(token, (AnchorToken, AliasToken)):
                sigil = "&" if isinstance(token, AnchorToken) else "*"
                return f"{sigil}{token.value}", token.start_mark.line + 1
    except yaml.YAMLError:
        # The file parsed already, so only the two parsers disagree here.
        return None
    return None


class ApmYamlValidRule(Rule):
    """Validate that apm.yml exists and has required fields"""

    repo_types = None  # runs when enabled; auto-enable via config + has_apm check

    since = "0.7.0"

    @property
    def rule_id(self) -> str:
        return "apm-yaml-valid"

    @property
    def description(self) -> str:
        return "apm.yml must exist with valid YAML and required fields (name, version)"

    def default_severity(self) -> Severity:
        return Severity.ERROR

    def check(self, context: RepositoryContext) -> List[RuleViolation]:
        if not context.has_apm:
            return []

        config_nodes = context.lint_tree.find(ApmConfigNode)
        if not config_nodes:
            return [
                self.violation(
                    "Missing apm.yml at repository root (required for APM repos)",
                )
            ]

        violations = []
        apm_yml = config_nodes[0].path

        data, error, error_line = read_yaml_commented(apm_yml)
        if error:
            violations.append(
                self.violation(
                    f"Invalid YAML in apm.yml: {error}",
                    file_path=apm_yml,
                    line=error_line,
                )
            )
            return violations

        anchor = _first_anchor(apm_yml)
        if anchor is not None:
            # APM 1.0.0 refuses the manifest before any command touches the
            # project (OpenAPM req-mf-020). It names the first one only too.
            spelling, line = anchor
            violations.append(
                self.violation(
                    f"apm.yml uses YAML anchor or alias '{safe_display(spelling)}', which "
                    "APM refuses; write the value out in full wherever it is used",
                    file_path=apm_yml,
                    line=line,
                )
            )

        if not isinstance(data, dict):
            violations.append(
                self.violation(
                    "apm.yml must be a YAML mapping",
                    file_path=apm_yml,
                )
            )
            return violations

        # Required fields. Per the microsoft/apm manifest schema, only
        # `name` and `version` are required at parse time; every other
        # field (including `description`) is optional. Requiring
        # `description` here produced false positives on valid manifests.
        for field in ("name", "version"):
            if field not in data:
                violations.append(
                    self.violation(
                        f"Missing required field '{field}' in apm.yml",
                        file_path=apm_yml,
                    )
                )
                continue
            value = data[field]
            if not isinstance(value, str):
                violations.append(
                    self.violation(
                        f"Field '{field}' must be a string in apm.yml",
                        file_path=apm_yml,
                        line=commented_key_line(data, field),
                    )
                )
            elif not value.strip():
                # "name and version are the only required fields. Both must
                # be non-empty strings" — an empty value is a missing
                # identifier, not a formatting nit, and `apm install`
                # rejects the manifest outright.
                violations.append(
                    self.violation(
                        f"Required field '{field}' is an empty string in apm.yml",
                        file_path=apm_yml,
                        line=commented_key_line(data, field),
                    )
                )

        # Optional string fields: not required, but must be strings when present.
        for field in ("description",):
            if field in data and not isinstance(data[field], str):
                violations.append(
                    self.violation(
                        f"Field '{field}' must be a string in apm.yml",
                        file_path=apm_yml,
                        line=commented_key_line(data, field),
                    )
                )

        return violations

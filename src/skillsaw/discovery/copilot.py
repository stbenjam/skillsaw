"""State-free discovery of GitHub Copilot repository hook files."""

from pathlib import Path
from typing import List

from skillsaw.formats import copilot
from skillsaw.paths import safe_is_file


def hook_files(root: Path) -> List[Path]:
    """Files Copilot reads as hooks: ``.github/hooks/*.json`` at *root* only."""
    try:
        matches = sorted((root / ".github" / copilot.HOOKS_DIR_NAME).glob(copilot.HOOKS_GLOB))
    except OSError:
        return []
    return [
        path
        for path in matches
        if path.name not in copilot.NON_HOOK_FILENAMES and safe_is_file(path)
    ]

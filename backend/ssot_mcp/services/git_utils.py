from __future__ import annotations

import subprocess
from pathlib import Path


def git_head(source: Path) -> str | None:
    if not (source / ".git").exists():
        return None
    try:
        p = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(source),
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        return p.stdout.strip() or None
    except (subprocess.CalledProcessError, OSError, subprocess.TimeoutExpired):
        return None

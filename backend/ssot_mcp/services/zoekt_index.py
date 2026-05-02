from __future__ import annotations

import logging
import shutil
import subprocess
import time

from ssot_mcp.paths import repo_source_dir, zoekt_shard_dir
from ssot_mcp.services.zoekt_bins import zoekt_git_index_bin

_logger = logging.getLogger(__name__)


def build_zoekt_index(org: str, repo: str, *, git_provider: str = "github") -> Path:
    source = repo_source_dir(org, repo, git_provider=git_provider)
    git_dir = source / ".git"
    if not git_dir.is_dir():
        raise FileNotFoundError(f"missing git checkout: {source}")
    out = zoekt_shard_dir(org, repo, git_provider=git_provider)
    if out.is_dir():
        _logger.info(f"zoekt: removing existing shard dir {out}")
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    cmd = [zoekt_git_index_bin(), "-index", str(out), str(git_dir)]
    _logger.info(f"zoekt: {org}/{repo} running {' '.join(cmd)} (timeout 3600s)…")
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "zoekt-git-index failed").strip()
        _logger.error(f"zoekt: {org}/{repo} failed after {elapsed:.1f}s: {msg[:2000]}")
        raise RuntimeError(msg[:8000])
    tail = (proc.stderr or proc.stdout or "").strip()
    if tail:
        _logger.info(f"zoekt: {org}/{repo} subprocess output (tail): {tail[-1500:]}")
    _logger.info(f"zoekt: {org}/{repo} index built in {elapsed:.1f}s → {out}")
    return out

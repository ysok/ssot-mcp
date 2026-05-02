"""Zoekt CLI names (override via env for non-PATH installs)."""

from __future__ import annotations

import os


def zoekt_git_index_bin() -> str:
    return os.environ.get("ZOEKT_GIT_INDEX_BIN", "zoekt-git-index")


def zoekt_search_bin() -> str:
    return os.environ.get("ZOEKT_SEARCH_BIN", "zoekt")

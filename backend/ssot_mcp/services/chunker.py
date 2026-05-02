"""Parse repository into embedding-oriented chunks with metadata."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from pathlib import Path

from ssot_mcp.paths import chunk_manifest_path, head_marker_path, repo_source_dir, semantic_dir
from ssot_mcp.services.git_utils import git_head

TEXT_EXTENSIONS: dict[str, str] = {
    ".py": "python",
    ".rs": "rust",
    ".go": "go",
    ".js": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".jsx": "jsx",
    ".java": "java",
    ".kt": "kotlin",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".scala": "scala",
    ".md": "markdown",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".sql": "sql",
    ".sh": "shell",
}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".mypy_cache", "target"}

_logger = logging.getLogger(__name__)


def _chunk_id(org: str, repo: str, rel: str, idx: int, block: str) -> str:
    h = hashlib.sha256(f"{org}/{repo}/{rel}:{idx}:{block[:200]}".encode()).hexdigest()[:24]
    raw = f"{org}_{repo}_{rel}_{idx}_{h}".replace("/", "_").replace("\\", "_")
    return raw[:512]


def _language_for_path(path: Path) -> str:
    suf = path.suffix.lower()
    if path.name == "Dockerfile":
        return "dockerfile"
    return TEXT_EXTENSIONS.get(suf, "text")


def _iter_source_files(root: Path) -> list[Path]:
    files: list[Path] = []
    if not root.is_dir():
        return files
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            p = Path(dirpath) / name
            suf = p.suffix.lower()
            if suf in TEXT_EXTENSIONS or name == "Dockerfile":
                files.append(p)
    return sorted(files)


def _split_with_lines(text: str, max_chars: int = 2000) -> list[tuple[str, int, int]]:
    """Return (block, start_line_1based, end_line_1based)."""
    lines = text.splitlines(keepends=True)
    if not lines:
        return []
    blocks: list[tuple[str, int, int]] = []
    buf: list[str] = []
    start = 1
    cur_line = 1
    char_count = 0
    for line in lines:
        if len(line) > max_chars:
            if buf:
                block = "".join(buf)
                blocks.append((block, start, cur_line - 1))
                buf = []
                start = cur_line
                char_count = 0
            for j in range(0, len(line), max_chars):
                piece = line[j : j + max_chars]
                blocks.append((piece, cur_line, cur_line))
            cur_line += 1
            continue
        if char_count + len(line) > max_chars and buf:
            block = "".join(buf)
            blocks.append((block, start, cur_line - 1))
            buf = [line]
            start = cur_line
            char_count = len(line)
        else:
            buf.append(line)
            char_count += len(line)
        cur_line += 1
    if buf:
        block = "".join(buf)
        blocks.append((block, start, cur_line - 1))
    return blocks


def write_chunks(org: str, repo: str, *, git_provider: str = "github") -> Path:
    root = repo_source_dir(org, repo, git_provider=git_provider)
    out_dir = semantic_dir(org, repo, git_provider=git_provider)
    out_dir.mkdir(parents=True, exist_ok=True)
    head = git_head(root)
    if head:
        head_marker_path(org, repo, git_provider=git_provider).write_text(head, encoding="utf-8")
    _logger.info(f"chunk: {org}/{repo} scanning sources under {root}")
    t0 = time.perf_counter()
    chunks: list[dict] = []
    n_files = 0
    for path in _iter_source_files(root):
        n_files += 1
        rel = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        lang = _language_for_path(path)
        for idx, (block, start_ln, end_ln) in enumerate(_split_with_lines(text)):
            block = block.strip()
            if not block:
                continue
            cid = _chunk_id(org, repo, rel, idx, block)
            chunks.append(
                {
                    "chunk_id": cid,
                    "repository": f"{org}/{repo}",
                    "org": org,
                    "repo": repo,
                    "file_path": str(path),
                    "relative_path": rel,
                    "language": lang,
                    "start_line": start_ln,
                    "end_line": end_ln,
                    "text": block,
                }
            )
        if n_files > 0 and n_files % 800 == 0:
            _logger.info(
                f"chunk: {org}/{repo} progress {n_files} source files, {len(chunks)} chunks so far "
                f"({time.perf_counter() - t0:.0f}s)"
            )
    out = chunk_manifest_path(org, repo, git_provider=git_provider)
    with out.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    _logger.info(
        f"chunk: {org}/{repo} wrote {len(chunks)} chunks from {n_files} files in {time.perf_counter() - t0:.1f}s → {out}"
    )
    return out

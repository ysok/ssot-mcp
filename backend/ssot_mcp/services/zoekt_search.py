from __future__ import annotations

import subprocess
from dataclasses import dataclass

from ssot_mcp.paths import zoekt_shard_dir
from ssot_mcp.services.zoekt_bins import zoekt_search_bin


@dataclass
class LexicalHit:
    repository: str
    file: str
    line: int | None
    snippet: str


def lexical_search(org: str, repo: str, query: str, limit: int = 20, *, git_provider: str = "github") -> list[LexicalHit]:
    shard = zoekt_shard_dir(org, repo, git_provider=git_provider)
    if not shard.is_dir() or not any(shard.iterdir()):
        return []
    cmd = [zoekt_search_bin(), f"-index_dir={shard}", "-num", str(limit), query]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        return []
    if proc.returncode != 0:
        return []
    return _parse_zoekt_output(f"{org}/{repo}", proc.stdout, limit)


def _parse_zoekt_output(repo_label: str, stdout: str, limit: int) -> list[LexicalHit]:
    hits: list[LexicalHit] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Typical: file:line:content or file: content
        file_part = line
        ln: int | None = None
        if ":" in line:
            left, rest = line.split(":", 1)
            if left.count("/") or "." in left:
                file_part = left.strip()
                rest_stripped = rest.lstrip()
                if rest_stripped[:1].isdigit():
                    num, _, tail = rest.partition(":")
                    try:
                        ln = int(num.strip())
                    except ValueError:
                        ln = None
                    snippet = tail.strip() if tail else rest_stripped
                else:
                    snippet = rest_stripped
            else:
                snippet = line
        else:
            snippet = line
        hits.append(LexicalHit(repository=repo_label, file=file_part, line=ln, snippet=snippet[:2000]))
        if len(hits) >= limit:
            break
    return hits

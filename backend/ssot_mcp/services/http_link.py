"""RFC 5988-style ``Link`` header helpers for REST pagination."""

from __future__ import annotations


def link_header_next_url(link_header: str) -> str | None:
    """Return the URL for ``rel="next"`` from a comma-separated ``Link`` header, or ``None``."""
    for part in (link_header or "").split(","):
        section = part.strip()
        if 'rel="next"' not in section:
            continue
        start = section.find("<")
        end = section.find(">", start + 1)
        if start >= 0 and end > start:
            return section[start + 1 : end]
    return None

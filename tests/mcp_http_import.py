"""Helpers for MCP Streamable HTTP tests.

``FastMCP.streamable_http_app()`` reuses a single ``StreamableHTTPSessionManager``; its ``run()``
context is single-use. Importing a fresh ``ssot_mcp.api.main`` after ``importlib.reload`` on
``ssot_mcp.mcp.server`` rebuilds the FastMCP app and session manager. We **reload** (not pop) the
MCP server module so other tests that imported ``ssot_mcp.mcp.server`` at collection time keep a
valid ``__globals__`` binding to the updated module dict.
"""

from __future__ import annotations

import importlib
import sys
import types


def import_fresh_api_main() -> types.ModuleType:
    for key in list(sys.modules):
        if key.startswith("ssot_mcp.api.routers"):
            sys.modules.pop(key, None)
    sys.modules.pop("ssot_mcp.api.main", None)
    srv = sys.modules.get("ssot_mcp.mcp.server")
    if srv is not None:
        importlib.reload(srv)
    return importlib.import_module("ssot_mcp.api.main")

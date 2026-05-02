"""Exercise ``python -m ssot_mcp.mcp`` entrypoint for coverage."""

from __future__ import annotations

import runpy
from unittest.mock import patch


def test_mcp_main_module_runs_server_main() -> None:
    with patch("ssot_mcp.mcp.server.main") as m:
        runpy.run_module("ssot_mcp.mcp.__main__", run_name="__main__")
    m.assert_called_once()

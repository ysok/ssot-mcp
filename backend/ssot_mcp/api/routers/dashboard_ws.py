from __future__ import annotations

from typing import Any

from fastapi import APIRouter, WebSocket

from ssot_mcp.api.auth_core import validate_token_string
from ssot_mcp.api.common import repository_row_dict
from ssot_mcp.api.websocket_hub import websocket_loop
from ssot_mcp.config import get_settings
from ssot_mcp.models.db import SessionLocal
from ssot_mcp.services import repository_state

router = APIRouter(tags=["websocket"])


async def fetch_rows_for_ws(sub: Any) -> tuple[list[dict[str, Any]], int]:
    db = SessionLocal()
    try:
        if getattr(sub, "list_all", False):
            rows, total = repository_state.list_all_page(
                db, sub.page, sub.page_size, search=getattr(sub, "search", None)
            )
            return [repository_row_dict(r) for r in rows], total
        rows, total = repository_state.list_org_page(
            db, sub.org, sub.page, sub.page_size, search=getattr(sub, "search", None)
        )
        return [repository_row_dict(r) for r in rows], total
    finally:
        db.close()


@router.websocket("/ws/status")
async def ws_status(websocket: WebSocket) -> None:
    s = get_settings()
    if s.ssot_mcp_ui_auth_enabled:
        tok = (websocket.query_params.get("token") or "").strip()
        if not validate_token_string(tok, s):
            await websocket.close(code=4401, reason="invalid or missing token")
            return
    await websocket_loop(websocket, fetch_rows_for_ws, poll_interval=2.0)

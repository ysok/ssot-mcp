"""Single WebSocket per client: poll only that client's subscription (no fan-out to other subscribers)."""

from __future__ import annotations

import asyncio
import copy
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException, WebSocket
from starlette.websockets import WebSocketDisconnect

from ssot_mcp.api.deps import require_org_scope


def _repo_key(org: str, name: str) -> str:
    return f"{org}/{name}"


@dataclass
class Subscriber:
    websocket: WebSocket
    org: str
    page: int
    page_size: int
    list_all: bool = False
    search: str = ""
    last_snapshot: dict[str, dict[str, Any]] = field(default_factory=dict)


class DashboardHub:
    def __init__(self) -> None:
        self._subs: list[Subscriber] = []
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> Subscriber:
        await ws.accept()
        sub = Subscriber(websocket=ws, org="", page=1, page_size=50, list_all=False)
        async with self._lock:
            self._subs.append(sub)
        return sub

    async def disconnect(self, sub: Subscriber) -> None:
        async with self._lock:
            if sub in self._subs:
                self._subs.remove(sub)

    async def set_subscription(
        self,
        sub: Subscriber,
        org: str,
        page: int,
        page_size: int,
        *,
        list_all: bool,
        search: str | None = None,
    ) -> None:
        sub.list_all = list_all
        sub.org = org.strip() if not list_all else ""
        sub.page = max(1, page)
        sub.page_size = min(50, max(1, page_size))
        sub.search = (search or "").strip()[:512]
        sub.last_snapshot.clear()

    def _diff(self, sub: Subscriber, rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
        changed: list[dict[str, Any]] = []
        page_keys: set[str] = set()
        for row in rows:
            key = _repo_key(row["org"], row["name"])
            page_keys.add(key)
            prev = sub.last_snapshot.get(key)
            # Store a copy so nothing (e.g. serializers) can mutate the snapshot in place and
            # confuse the next diff (prev == row) or client payloads.
            sub.last_snapshot[key] = copy.deepcopy(row)
            if prev != row:
                changed.append(row)
        if sub.list_all:
            stale = [k for k in list(sub.last_snapshot) if k not in page_keys]
        else:
            prefix = f"{sub.org}/"
            stale = [k for k in list(sub.last_snapshot) if k not in page_keys and k.startswith(prefix)]
        for k in stale:
            sub.last_snapshot.pop(k, None)
        incremental = 0 < len(changed) < len(rows)
        return changed, incremental

    async def refresh_subscriber(
        self,
        sub: Subscriber,
        fetch_rows: Callable[[Subscriber], Awaitable[tuple[list[dict[str, Any]], int]]],
    ) -> None:
        if not sub.list_all and not sub.org:
            return
        try:
            page_rows, total = await fetch_rows(sub)
            changed, incremental = self._diff(sub, page_rows)
            await sub.websocket.send_json(
                {
                    "type": "batch",
                    "org": sub.org,
                    "list_all": sub.list_all,
                    "page": sub.page,
                    "page_size": sub.page_size,
                    "total": total,
                    "items": page_rows,
                    "delta": changed if incremental else page_rows,
                    "incremental": incremental,
                }
            )
        except Exception:
            return


hub = DashboardHub()


async def websocket_loop(
    websocket: WebSocket,
    fetch_rows: Callable[[Subscriber], Awaitable[tuple[list[dict[str, Any]], int]]],
    poll_interval: float = 2.0,
) -> None:
    sub = await hub.connect(websocket)
    poll_task: asyncio.Task | None = None

    async def _poll() -> None:
        while True:
            await hub.refresh_subscriber(sub, fetch_rows)
            await asyncio.sleep(poll_interval)

    try:
        while True:
            try:
                raw = await websocket.receive_text()
            except WebSocketDisconnect:
                break
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                try:
                    await websocket.send_json({"type": "error", "message": "invalid JSON"})
                except WebSocketDisconnect:
                    break
                continue
            action = msg.get("action")
            if action == "ping":
                try:
                    await websocket.send_json({"type": "pong"})
                except WebSocketDisconnect:
                    break
                continue
            if action == "subscribe":
                page = int(msg.get("page", 1))
                page_size = int(msg.get("page_size", 50))
                q_raw = msg.get("q")
                if q_raw is None:
                    q_raw = msg.get("search")
                q_str = str(q_raw).strip()[:512] if q_raw is not None else ""
                # JSON booleans decode to True/False; accept any truthy "all" from older clients.
                if bool(msg.get("all")):
                    await hub.set_subscription(sub, "", page, page_size, list_all=True, search=q_str)
                else:
                    raw_org = str(msg.get("org", "")).strip()
                    if not raw_org:
                        try:
                            await websocket.send_json(
                                {"type": "error", "message": "org is required unless all is true"}
                            )
                        except WebSocketDisconnect:
                            break
                        continue
                    try:
                        gp = str(msg.get("git_provider", "github")).strip().lower() or "github"
                        org = require_org_scope(raw_org, git_provider=gp)
                    except HTTPException as e:
                        try:
                            await websocket.send_json({"type": "error", "message": str(e.detail)})
                        except WebSocketDisconnect:
                            break
                        continue
                    await hub.set_subscription(sub, org, page, page_size, list_all=False, search=q_str)
                if poll_task is not None:
                    poll_task.cancel()
                    try:
                        await poll_task
                    except asyncio.CancelledError:
                        pass
                poll_task = asyncio.create_task(_poll())
                continue
            try:
                await websocket.send_json({"type": "error", "message": "use subscribe or ping"})
            except WebSocketDisconnect:
                break
    except asyncio.CancelledError:
        raise
    finally:
        if poll_task is not None:
            poll_task.cancel()
            try:
                await poll_task
            except asyncio.CancelledError:
                pass
        await hub.disconnect(sub)

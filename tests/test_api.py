from __future__ import annotations

import importlib
import os
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient


def test_health(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_list_repositories_empty(client: TestClient):
    r = client.get("/repositories", params={"org": "acme"})
    assert r.status_code == 200
    assert r.json()["total"] == 0


def test_list_repositories_all_without_org(client: TestClient):
    r = client.get("/repositories", params={"page": 1, "page_size": 50})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 0
    assert body["items"] == []


def test_search_rejects_empty_query(client: TestClient):
    r = client.post("/search", json={"query": "   ", "org": "acme", "scope": "org", "mode": "semantic"})
    assert r.status_code == 400


def test_import_org_rejects_unsupported_git_host(client: TestClient):
    r = client.post("/import-org", json={"org": "https://unknown-git-host.example/foo"})
    assert r.status_code == 400


def test_git_providers_list(client: TestClient):
    r = client.get("/git-providers")
    assert r.status_code == 200
    body = r.json()
    slugs = {p["slug"] for p in body["providers"]}
    assert slugs == {"github", "gitlab", "bitbucket", "gitea"}
    gh = next(p for p in body["providers"] if p["slug"] == "github")
    assert gh["aliases"] == ["gh"]
    assert gh["supports_url_import"] is True
    assert gh["force_github_org_client_parse"] is True


def test_import_org_rejects_unknown_git_provider(client: TestClient):
    r = client.post("/import-org", json={"org": "acme", "git_provider": "nosuch"})
    assert r.status_code == 400


def test_import_org_parse_github(client: TestClient):
    r = client.post("/import-org/parse", json={"org": "https://github.com/acme-corp"})
    assert r.status_code == 200
    assert r.json() == {"org": "acme-corp", "git_provider": "github"}


def test_import_org_parse_force_gitlab_self_hosted(client: TestClient):
    r = client.post(
        "/import-org/parse",
        json={"org": "https://gitlab.example.com/releng", "git_provider": "gitlab"},
    )
    assert r.status_code == 200
    assert r.json() == {"org": "releng", "git_provider": "gitlab"}


def test_import_repo_parse(client: TestClient):
    r = client.post(
        "/import-repo/parse",
        json={"url": "https://github.com/ysok/article-summarizer"},
    )
    assert r.status_code == 200
    assert r.json() == {"org": "ysok", "repo": "article-summarizer", "git_provider": "github"}


def test_import_repo_parse_explicit_gitlab(client: TestClient):
    r = client.post(
        "/import-repo/parse",
        json={"url": "https://gitlab.com/acme/subgroup/my-proj", "git_provider": "gitlab"},
    )
    assert r.status_code == 200
    assert r.json() == {
        "org": "acme/subgroup",
        "repo": "my-proj",
        "git_provider": "gitlab",
    }


def test_import_repo_from_url_triggers_flow(monkeypatch: pytest.MonkeyPatch, client: TestClient):
    monkeypatch.setattr(
        "ssot_mcp.api.routers.repo_import.fetch_github_repo",
        AsyncMock(return_value={"archived": False, "name": "article-summarizer"}),
    )
    trigger = AsyncMock(return_value="flow-run-test-id")
    mock_tr = MagicMock()
    mock_tr.trigger_process_repository = trigger
    monkeypatch.setattr("ssot_mcp.api.routers.repo_import.get_trigger", lambda: mock_tr)

    r = client.post(
        "/import-repo-from-url",
        json={"url": "https://github.com/ysok/article-summarizer"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["org"] == "ysok"
    assert body["repo"] == "article-summarizer"
    assert body["flow_run_id"] == "flow-run-test-id"
    assert body["status"] == "pending"
    trigger.assert_awaited_once_with("ysok", "article-summarizer")


def test_list_repositories_accepts_github_org_url(client: TestClient):
    r = client.get("/repositories", params={"org": "https://github.com/acme-corp"})
    assert r.status_code == 200
    assert r.json()["total"] == 0


def test_list_repositories_q_filters_org_name_and_url(client: TestClient):
    from ssot_mcp.models.db import SessionLocal
    from ssot_mcp.services import repository_state

    db = SessionLocal()
    try:
        repository_state.upsert_pending(db, "acme-corp", "widget")
        repository_state.upsert_pending(db, "other-io", "unrelated")
    finally:
        db.close()

    r = client.get("/repositories", params={"q": "acme"})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["items"][0]["org"] == "acme-corp"
    assert body["items"][0]["name"] == "widget"
    # API emits UTC with Z so browsers do not parse naive ISO as local time.
    assert body["items"][0]["created_at"].endswith("Z")
    assert body["items"][0]["queued_at"].endswith("Z")

    r2 = client.get("/repositories", params={"q": "https://github.com/acme-corp/widget"})
    assert r2.status_code == 200
    assert r2.json()["total"] == 1

    r3 = client.get("/repositories", params={"org": "other-io", "q": "no-such-repo-fragment-xyz"})
    assert r3.status_code == 200
    assert r3.json()["total"] == 0

    r4 = client.get("/repositories", params={"org": "other-io", "q": "unrel"})
    assert r4.status_code == 200
    assert r4.json()["total"] == 1


def test_delete_repository_calls_prefect_cancel_first(monkeypatch: pytest.MonkeyPatch, client: TestClient):
    from ssot_mcp.models.db import SessionLocal
    from ssot_mcp.models.repository import WorkflowStep
    from ssot_mcp.services import repository_state

    run_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    db = SessionLocal()
    try:
        repository_state.upsert_pending(db, "acme", "zap")
        repository_state.set_flow_run_id(db, "acme", "zap", run_id)
        repository_state.mark_running(db, "acme", "zap", WorkflowStep.embed)
    finally:
        db.close()

    mock_cancel = AsyncMock()
    monkeypatch.setattr("ssot_mcp.api.routers.repositories.cancel_repository_flow_run", mock_cancel)

    r = client.delete("/repositories/zap", params={"org": "acme"})
    assert r.status_code == 200
    assert r.json() == {"org": "acme", "repo": "zap", "deleted": True}
    mock_cancel.assert_awaited_once_with(run_id)

    db2 = SessionLocal()
    try:
        assert repository_state.get_by_org_repo(db2, "acme", "zap") is None
    finally:
        db2.close()


def test_internal_cross_deps_missing_returns_404(client: TestClient):
    r = client.get("/internal/cross-deps", params={"org": "acme", "repo": "svc"})
    assert r.status_code == 404


def test_internal_cross_deps_empty_repo_param(client: TestClient):
    r = client.get("/internal/cross-deps", params={"org": "acme", "repo": "  "})
    assert r.status_code == 400


def test_internal_cross_deps_rejects_dot_repo(client: TestClient):
    r = client.get("/internal/cross-deps", params={"org": "acme", "repo": "."})
    assert r.status_code == 400


def test_internal_cross_deps_returns_json(monkeypatch: pytest.MonkeyPatch, tmp_path):
    import json

    d = tmp_path / "d"
    d.mkdir()
    monkeypatch.setenv("DATA_ROOT", str(d))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/cross_deps_api.sqlite")
    monkeypatch.setenv("CHROMA_PATH", str(d / "chroma"))
    monkeypatch.setenv("SSOT_MCP_NO_PREFECT", "1")
    monkeypatch.setenv("SSOT_MCP_DISABLE_RESUME", "1")

    from ssot_mcp.config import get_settings

    get_settings.cache_clear()
    from ssot_mcp.models.db import init_db

    init_db()

    from ssot_mcp.paths import cross_deps_dir

    org, repo = "acme", "svc-a"
    out = cross_deps_dir(org, repo)
    out.mkdir(parents=True)
    payload = {"org": org, "repo": repo, "git_head": "abc", "sibling_repos_scanned": [], "edges": []}
    (out / "edges.json").write_text(json.dumps(payload), encoding="utf-8")

    monkeypatch.setenv("SSOT_MCP_HTTP_ENABLED", "0")
    get_settings.cache_clear()
    for key in list(sys.modules):
        if key.startswith("ssot_mcp.api.routers"):
            sys.modules.pop(key, None)
    modname = "ssot_mcp.api.main"
    if modname in sys.modules:
        importlib.reload(sys.modules[modname])
    else:
        importlib.import_module(modname)
    app = sys.modules[modname].app

    with TestClient(app) as c:
        r = c.get("/internal/cross-deps", params={"org": org, "repo": repo})
    assert r.status_code == 200
    assert r.json()["org"] == org
    assert r.json()["edges"] == []


def test_ws_status_subscribe_then_delete_still_lists_remaining(client: TestClient):
    """Regression: dashboard WS must keep returning rows after a delete (incremental + full batches)."""
    from ssot_mcp.models.db import SessionLocal
    from ssot_mcp.services import repository_state

    db = SessionLocal()
    try:
        repository_state.upsert_pending(db, "acme", "keep")
        repository_state.upsert_pending(db, "acme", "gone")
    finally:
        db.close()

    with client.websocket_connect("/ws/status") as ws:
        ws.send_json({"action": "subscribe", "all": True, "page": 1, "page_size": 50, "q": ""})
        m1 = ws.receive_json()
        assert m1["type"] == "batch"
        assert m1["total"] == 2
        assert len(m1["items"]) == 2
        assert m1["incremental"] is False

        r = client.delete("/repositories/gone", params={"org": "acme"})
        assert r.status_code == 200

        m2 = ws.receive_json()
        assert m2["type"] == "batch"
        assert m2["total"] == 1
        assert len(m2["items"]) == 1
        assert m2["items"][0]["name"] == "keep"
        assert m2["incremental"] is False

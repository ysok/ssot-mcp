from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

_HIT = SimpleNamespace(org="acme", repo="svc", file="f.py", score=1.0, snippet="x")


@pytest.mark.parametrize(
    "scope,mode,extra,patch_target,fake",
    [
        ("org", "semantic", {}, "semantic_org_search", lambda *a, **k: [_HIT]),
        ("org", "lexical", {}, "lexical_org_search", lambda *a, **k: [_HIT]),
        ("repo", "semantic", {"repo": "svc"}, "semantic_repo_search", lambda *a, **k: [_HIT]),
        ("repo", "lexical", {"repo": "svc"}, "lexical_repo_search", lambda *a, **k: [_HIT]),
    ],
)
def test_search_router_modes(
    client: TestClient,
    scope: str,
    mode: str,
    extra: dict,
    patch_target: str,
    fake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ssot_mcp.api.routers.search as mod

    monkeypatch.setattr(mod, patch_target, fake)
    body = {"query": "hello", "org": "acme", "scope": scope, "mode": mode, "git_provider": "github", **extra}
    r = client.post("/search", json=body)
    assert r.status_code == 200
    assert r.json()[0]["file"] == "f.py"


def test_search_repo_scope_requires_repo(client: TestClient) -> None:
    r = client.post(
        "/search",
        json={"query": "x", "org": "acme", "scope": "repo", "mode": "semantic", "repo": ""},
    )
    assert r.status_code == 400

"""Section A3 - API surface: docs (CM-044), admin endpoints (CM-002, decision D5),
retrieval scope (CM-010, decision D2)."""
import importlib
import os

import pytest
from fastapi.testclient import TestClient

from conftest import QDRANT_MOCK, evidence


@pytest.fixture
def app_with_env():
    """Rebuild app.main with the given environment (the app reads it at import)."""
    import app.main as main_mod
    from app.config import get_settings
    keys = ("ENABLE_DOCS",)
    saved = {k: os.environ.get(k) for k in keys}

    def _make(**env):
        for k in keys:
            os.environ.pop(k, None)
        os.environ.update(env)
        get_settings.cache_clear()  # the app reads config.py when it is built
        return TestClient(importlib.reload(main_mod).app, base_url="http://localhost", raise_server_exceptions=False)

    yield _make
    for k, v in saved.items():
        os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    get_settings.cache_clear()
    importlib.reload(main_mod)


# ------------------------------------------------------------------ CM-044
@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_docs_are_off_by_default(path, app_with_env):
    assert app_with_env().get(path).status_code == 404


def test_docs_can_be_enabled(app_with_env):
    c = app_with_env(ENABLE_DOCS="1")
    assert c.get("/docs").status_code == 200 and c.get("/openapi.json").status_code == 200


# ------------------------------------------------------------------ CM-002
def test_create_collection_endpoint_is_removed(client):
    assert client.post("/create-collection").status_code in (404, 405)


@pytest.mark.parametrize("env,header", [(None, None), (None, "anything"), ("s3cret-admin-token", None),
                                        ("s3cret-admin-token", "wrong"), ("s3cret-admin-token", "")])
def test_delete_collection_needs_the_admin_token(env, header, client, monkeypatch):
    if env is None:
        monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    else:
        monkeypatch.setenv("ADMIN_TOKEN", env)
    QDRANT_MOCK.reset_mock()
    headers = {} if header is None else {"X-Admin-Token": header}
    r = client.delete("/delete-collection", headers=headers)
    evidence("cm002-delete", admin_token_set=env is not None, header=header, status=r.status_code)
    assert r.status_code == 403 and QDRANT_MOCK.delete_collection.call_count == 0


def test_delete_collection_with_the_admin_token(client, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret-admin-token")
    QDRANT_MOCK.reset_mock()
    r = client.delete("/delete-collection", headers={"X-Admin-Token": "s3cret-admin-token"})
    assert r.status_code == 200 and QDRANT_MOCK.delete_collection.call_count == 1
    assert "s3cret-admin-token" not in r.text


# ------------------------------------------------------------------ CM-010
@pytest.mark.parametrize("path", ["/search", "/ask"])
def test_repo_name_is_required(path, client, monkeypatch):
    from app.api import repo_api
    called = []
    monkeypatch.setattr(repo_api, "generate_embedding", lambda q, **_kw: called.append(q) or [0.0])
    r = client.get(path, params={"query": "x"})
    evidence("cm010-required", path=path, status=r.status_code, body=r.text[:100])
    assert r.status_code == 400 and "all_repos" in r.text and not called


@pytest.mark.parametrize("path", ["/search", "/ask"])
def test_invalid_repo_name_is_refused(path, client):
    assert client.get(path, params={"query": "x", "repo_name": "../x"}).status_code == 400


@pytest.mark.parametrize("path", ["/search", "/ask"])
def test_repo_filter_or_explicit_all_repos(path, client, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    from app.api import repo_api
    from app.services import repo_service
    seen = []

    def fake_search(_embedding, repo_name=None):
        seen.append(repo_name)
        return []

    monkeypatch.setattr(repo_api, "generate_embedding", lambda q, **_kw: [0.0])
    monkeypatch.setattr(repo_service, "generate_embedding", lambda q, **_kw: [0.0])
    monkeypatch.setattr(repo_api, "search_similar_chunks", fake_search)
    monkeypatch.setattr(repo_service, "search_similar_chunks", fake_search)
    monkeypatch.setattr(repo_api, "generate_response", lambda q, c, **kw: "ok")
    assert client.get(path, params={"query": "x", "repo_name": "legit"}).status_code == 200
    assert client.get(path, params={"query": "x", "all_repos": "true"}).status_code == 200
    assert seen == ["legit", None]

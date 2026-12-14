"""Fix batch 1 - localhost-only hardening of backend/app/main.py.

CM-011 / CM-075: CORS origins (default localhost + 127.0.0.1 on :3000, env CORS_ORIGINS, no vercel).
CM-073: TrustedHostMiddleware (default localhost, 127.0.0.1; env ALLOWED_HOSTS) against DNS rebinding.
CM-074: non-GET requests with an Origin header outside the allowed origins are rejected.

Apps with a non-default environment are built by reloading app.main after setting the
variables; the fixture restores the environment and reloads the default app afterwards.
"""
import importlib
import os

import pytest
from fastapi.testclient import TestClient

from conftest import evidence

BASE = "http://localhost"
ENV_KEYS = ("CORS_ORIGINS", "ALLOWED_HOSTS")


@pytest.fixture
def make_client():
    import app.main as main_mod
    from app.config import get_settings
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    clients = []

    def _make(**env):
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        os.environ.update(env)
        get_settings.cache_clear()  # the app reads config.py when it is built
        mod = importlib.reload(main_mod)
        c = TestClient(mod.app, base_url=BASE, raise_server_exceptions=False)
        clients.append(c)
        return c

    yield _make
    for c in clients:
        c.close()
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    get_settings.cache_clear()
    importlib.reload(main_mod)


def preflight(c, origin):
    return c.options("/clone-repo", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})


# ------------------------------------------------------------- 1. CORS (CM-011, CM-075)
@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:3000"])
def test_cors_default_allows_local_frontend(origin, make_client):
    r = preflight(make_client(), origin)
    evidence("cors-default-allowed", origin=origin, status=r.status_code,
             acao=r.headers.get("access-control-allow-origin"))
    assert r.status_code == 200 and r.headers.get("access-control-allow-origin") == origin


@pytest.mark.parametrize("origin", ["https://codebase-rag-assistant.vercel.app", "https://x.vercel.app",
                                    "http://evil.example", "http://localhost:3001"])
def test_cors_default_rejects_other_origins(origin, make_client):
    r = preflight(make_client(), origin)
    evidence("cors-default-rejected", origin=origin, status=r.status_code,
             acao=r.headers.get("access-control-allow-origin"))
    assert r.status_code == 400 and "access-control-allow-origin" not in r.headers


def test_cors_origins_env_var(make_client):
    c = make_client(CORS_ORIGINS="http://localhost:5173, http://127.0.0.1:5173")
    ok, old = preflight(c, "http://127.0.0.1:5173"), preflight(c, "http://localhost:3000")
    evidence("cors-env", custom=ok.status_code, default_origin=old.status_code)
    assert ok.status_code == 200 and old.status_code == 400


def test_no_vercel_origins_in_main():
    src = open(os.path.join(os.path.dirname(__file__), "..", "..", "..", "backend", "app", "main.py"),
               encoding="utf-8").read()
    assert "vercel" not in src.lower()


# ------------------------------------------------- 2. DNS rebinding / Host header (CM-073)
@pytest.mark.parametrize("host", ["localhost", "localhost:8000", "127.0.0.1", "127.0.0.1:8000"])
def test_trusted_hosts_default_allowed(host, make_client):
    r = make_client().get("/", headers={"Host": host})
    evidence("host-allowed", host=host, status=r.status_code)
    assert r.status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8000", "localhost.evil.example",
                                  "127.0.0.1.nip.io", "0.0.0.0:8000"])
def test_untrusted_host_rejected(host, make_client):
    r = make_client().get("/", headers={"Host": host})
    evidence("host-rejected", host=host, status=r.status_code, body=r.text[:40])
    assert r.status_code == 400


def test_untrusted_host_rejected_before_routes(make_client):
    """A rebinding page would target state-changing routes; they must not run."""
    r = make_client().post("/clone-repo", params={"repo_url": "x"}, headers={"Host": "evil.example"})
    evidence("host-rejected-post", status=r.status_code, body=r.text[:60])
    assert r.status_code == 400 and "Invalid GitHub" not in r.text


def test_allowed_hosts_env_var(make_client):
    c = make_client(ALLOWED_HOSTS="codemind.localhost")
    new, old = c.get("/", headers={"Host": "codemind.localhost:8000"}), c.get("/", headers={"Host": "localhost"})
    evidence("host-env", custom=new.status_code, default_host=old.status_code)
    assert new.status_code == 200 and old.status_code == 400


# ------------------------------------------- 3. Cross-site non-GET requests (CM-074)
# POST /clone-repo with repo_url "x" is always refused by the route itself (400 "Invalid GitHub
# repository URL"), so "reached the route" is visible without any clone or side effect.
REACHED = "Only https://github.com/"  # 400 from clone URL validation = the route ran


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3000/"])
def test_non_get_with_allowed_origin_passes(origin, make_client):
    r = make_client().post("/clone-repo", params={"repo_url": "x"}, headers={"Origin": origin})
    evidence("origin-allowed", origin=origin, status=r.status_code, body=r.text[:60])
    assert r.status_code == 400 and REACHED in r.text


def test_non_get_without_origin_passes(make_client):
    """Scripts, curl and same-origin tools send no Origin header; they stay allowed."""
    r = make_client().post("/clone-repo", params={"repo_url": "x"})
    evidence("origin-missing", status=r.status_code, body=r.text[:60])
    assert r.status_code == 400 and REACHED in r.text


@pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://localhost:3001",
                                    "https://localhost:3000", "https://codebase-rag-assistant.vercel.app"])
def test_non_get_with_foreign_origin_rejected(origin, make_client):
    r = make_client().post("/clone-repo", params={"repo_url": "x"}, headers={"Origin": origin})
    evidence("origin-rejected", origin=origin, status=r.status_code, body=r.text[:60])
    assert r.status_code == 403 and REACHED not in r.text


def test_delete_with_foreign_origin_rejected(make_client):
    from conftest import QDRANT_MOCK
    QDRANT_MOCK.reset_mock()
    r = make_client().delete("/delete-collection", headers={"Origin": "http://evil.example"})
    evidence("origin-rejected-delete", status=r.status_code, qdrant_calls=len(QDRANT_MOCK.mock_calls))
    assert r.status_code == 403 and QDRANT_MOCK.delete_collection.call_count == 0


@pytest.mark.parametrize("method", ["GET", "HEAD", "OPTIONS"])
def test_safe_methods_and_origin_check(method, make_client):
    """Since A3 (CM-074) a foreign Origin is refused on GET/HEAD too; preflights stay
    with CORSMiddleware."""
    headers = {"Origin": "http://evil.example"}
    if method == "OPTIONS":
        headers["Access-Control-Request-Method"] = "POST"
    r = make_client().request(method, "/" if method != "OPTIONS" else "/clone-repo", headers=headers)
    evidence("origin-safe-method", method=method, status=r.status_code)
    assert (r.status_code != 403) if method == "OPTIONS" else (r.status_code == 403)


def test_origin_check_follows_cors_origins_env(make_client):
    c = make_client(CORS_ORIGINS="http://127.0.0.1:5173")
    ok = c.post("/clone-repo", params={"repo_url": "x"}, headers={"Origin": "http://127.0.0.1:5173"})
    bad = c.post("/clone-repo", params={"repo_url": "x"}, headers={"Origin": "http://localhost:3000"})
    evidence("origin-env", custom=ok.status_code, default_origin=bad.status_code)
    assert ok.status_code == 400 and bad.status_code == 403

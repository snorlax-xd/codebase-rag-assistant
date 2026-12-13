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
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    clients = []

    def _make(**env):
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        os.environ.update(env)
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

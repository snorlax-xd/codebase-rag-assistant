"""Section C1 - the app runs without a Gemini key (CM-037) and reports its health (CM-045).

On 334fd2b llm_service raised at import when GOOGLE_API_KEY was missing, so the whole API
(including `/`) was down. Since C1 the Gemini client is created on first use; routes that
need it answer 503 with a clear message. GET /health reports Qdrant reachability, whether
the collection exists, whether a key is configured and the models in effect; it never
calls Gemini.
"""
import os
import subprocess
import sys

import pytest

from conftest import BACKEND, QDRANT_MOCK, evidence


@pytest.fixture
def no_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from app.config import get_settings
    get_settings.cache_clear()
    from app.services import llm_service
    monkeypatch.setattr(llm_service, "client", None)


def test_backend_imports_without_a_key(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "GOOGLE_API_KEY"}
    env["QDRANT_PORT"] = "1"
    code = "import sys; sys.path.insert(0, sys.argv[1]); from app.main import app; print('IMPORTED', len(app.routes))"
    r = subprocess.run([sys.executable, "-I", "-c", code, str(BACKEND)], capture_output=True, text=True,
                       env=env, cwd=str(tmp_path), timeout=120)
    evidence("cm037-import", rc=r.returncode, out=r.stdout.strip()[:80], err=r.stderr.strip()[-200:])
    assert r.returncode == 0 and "IMPORTED" in r.stdout


@pytest.mark.parametrize("path", ["/search", "/ask"])
def test_gemini_routes_answer_503_without_a_key(path, no_key, client, ws):  # ws: a cloned repository, required since CM-102
    r = client.get(path, params={"query": "x", "repo_name": "legit"})
    evidence("cm037-503", path=path, status=r.status_code, body=r.text[:120])
    assert r.status_code == 503 and "GOOGLE_API_KEY" in r.json()["detail"]


def test_other_routes_work_without_a_key(ws, no_key, client):
    assert client.get("/").status_code == 200
    assert client.get("/repo-files", params={"repo_name": "legit"}).status_code == 200


def test_indexing_without_a_key_fails_cleanly(ws, no_key, client):
    from app.services import index_status
    index_status.clear()
    assert client.post("/index-repo", params={"repo_name": "legit"}).status_code == 200
    s = client.get("/index-status", params={"repo_name": "legit"}).json()
    evidence("cm037-index", status=s)
    assert s["state"] == "failed" and "GOOGLE_API_KEY" in s["error"]
    index_status.clear()


def test_health_reports_everything_and_never_calls_gemini(client, monkeypatch):
    from google import genai
    genai.Client.reset_mock()
    QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)
    QDRANT_MOCK.collection_exists.return_value = True
    r = client.get("/health")
    body = r.json()
    evidence("cm045-health", body=body)
    assert r.status_code == 200 and body["status"] == "ok"
    assert body["qdrant"] == {"reachable": True, "collection_exists": True}
    assert body["gemini"]["key_configured"] is True
    assert body["gemini"]["generation_model"] and body["gemini"]["embedding_model"]
    assert genai.Client.call_count == 0
    assert "dummy-not-a-real-key" not in r.text


def test_health_is_degraded_when_qdrant_is_down(client):
    QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)
    QDRANT_MOCK.collection_exists.side_effect = ConnectionError("refused")
    try:
        body = client.get("/health").json()
    finally:
        QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)
    assert body["status"] == "degraded" and body["qdrant"]["reachable"] is False
    assert "Qdrant" in " ".join(body["problems"])


def test_health_is_degraded_without_a_key(no_key, client):
    QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)
    body = client.get("/health").json()
    assert body["status"] == "degraded" and body["gemini"]["key_configured"] is False
    assert "GOOGLE_API_KEY" in " ".join(body["problems"])


def test_config_lists_effective_settings_without_secrets(client, monkeypatch):
    """Decision D3 / CM-056: the Settings page shows the backend's real settings, read-only.
    The allow-list never includes keys, tokens or URLs."""
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-gemini-key-config-test-000000")
    monkeypatch.setenv("ADMIN_TOKEN", "fake-admin-token-config-test")
    monkeypatch.setenv("QDRANT_API_KEY", "fake-qdrant-key-config-test")
    monkeypatch.setenv("SEARCH_LIMIT", "7")
    monkeypatch.setenv("CHUNK_MAX_CHARS", "1500")
    from app.config import get_settings
    get_settings.cache_clear()
    response = client.get("/config")
    assert response.status_code == 200
    body = response.json()
    text = response.text
    for secret in ("fake-gemini-key", "fake-admin-token", "fake-qdrant-key", "googleapis.com"):
        assert secret not in text
    values = {item["env"]: item["value"] for item in body["settings"]}
    evidence("d3-config", keys=sorted(values), key_configured=body["gemini_key_configured"])
    assert values["SEARCH_LIMIT"] == 7 and values["CHUNK_MAX_CHARS"] == 1500
    assert body["gemini_key_configured"] is True
    assert not any(k in values for k in ("GOOGLE_API_KEY", "ADMIN_TOKEN", "QDRANT_API_KEY", "GEMINI_BASE_URL"))

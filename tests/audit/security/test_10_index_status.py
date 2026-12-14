"""Fix batch 2 part 2 - indexing status (audit/07_FUNCTIONAL_TEST.md F2, F6).

CM-043: /index-repo refuses a repo that is not cloned (404) instead of "indexing" nothing.
CM-013: GET /index-status reports the real state of a background index run
        (queued / running / done / failed / unknown) with file progress and chunk counts.
CM-085: a rejected Gemini key is detected: indexing stops at the first chunk and the
        status says so; /search and /ask answer 502 with a readable message.
        Error text in the status never contains the API key.

Uses the shared harness (mocked Qdrant + Gemini, no network) from conftest.py.
"""
from types import SimpleNamespace

import pytest

from conftest import evidence, repo_service

from app.services import embedding_service, index_status
from app.services.embedding_service import EmbeddingAuthError


@pytest.fixture(autouse=True)
def _clear_status():
    index_status.clear()
    yield
    index_status.clear()


@pytest.fixture
def multi(ws):
    """repositories/multi with 3 functions -> 3 chunks."""
    repo = ws.repos / "multi"
    repo.mkdir()
    (repo / "funcs.py").write_text(
        "def a():\n    return 1\n\n\ndef b():\n    return 2\n\n\ndef c():\n    return 3\n",
        encoding="utf-8")
    return repo


def status(client, name):
    r = client.get("/index-status", params={"repo_name": name})
    assert r.status_code == 200
    return r.json()


# ------------------------------------------------------------------ CM-043
def test_index_repo_rejects_repo_that_is_not_cloned(ws, client, captured):
    r = client.post("/index-repo", params={"repo_name": "does-not-exist"})
    evidence("cm043", status=r.status_code, body=r.text[:200])
    assert r.status_code == 404
    assert "not cloned" in r.json()["detail"]
    assert captured.embedded == []
    assert status(client, "does-not-exist")["state"] == "unknown"


# ------------------------------------------------------------------ CM-013
def test_unknown_repo_status_is_unknown(client):
    assert status(client, "never-indexed") == {"repo": "never-indexed", "state": "unknown"}


def test_successful_index_reports_done_with_counts(ws, multi, client, captured):
    r = client.post("/index-repo", params={"repo_name": "multi"})
    assert r.status_code == 200 and r.json()["status"] == "indexing_started"
    # TestClient runs BackgroundTasks before returning.
    s = status(client, "multi")
    evidence("cm013-done", status=s)
    assert s["state"] == "done"
    assert s["indexed_chunks"] == 3 and s["skipped_chunks"] == 0
    assert s["total_files"] == 1 and s["processed_files"] == 1
    assert s["error"] is None
    assert s["started_at"] and s["finished_at"]


def test_all_chunks_failing_reports_failed(ws, multi, client, captured, monkeypatch):
    def flaky(_text):
        raise Exception("Gemini API Error 500: upstream exploded")

    monkeypatch.setattr(repo_service, "embed_texts", lambda texts, task_type: [flaky(t) for t in texts])
    client.post("/index-repo", params={"repo_name": "multi"})
    s = status(client, "multi")
    evidence("cm013-failed", status=s)
    assert s["state"] == "failed"
    assert s["indexed_chunks"] == 0 and s["skipped_chunks"] == 3
    # CM-009: details stay in the log; the status carries a generic message and an error id.
    assert "upstream exploded" not in s["error"] and "error id" in s["error"]


def test_repo_without_indexable_code_is_done_with_zero_chunks(ws, client, captured):
    empty = ws.repos / "empty"
    empty.mkdir()
    client.post("/index-repo", params={"repo_name": "empty"})
    s = status(client, "empty")
    assert s["state"] == "done" and s["indexed_chunks"] == 0
    assert "No indexable code" in s["error"]


def test_second_index_while_running_is_409(ws, multi, client, captured):
    assert index_status.try_start("multi")
    r = client.post("/index-repo", params={"repo_name": "multi"})
    assert r.status_code == 409
    assert captured.embedded == []


# ------------------------------------------------------------------ CM-085
def test_rejected_key_stops_indexing_at_first_chunk(ws, multi, client, captured, monkeypatch):
    calls = []

    def rejected(text):
        calls.append(text)
        raise EmbeddingAuthError("Gemini API key rejected (HTTP 400)")

    monkeypatch.setattr(repo_service, "embed_texts", lambda texts, task_type: [rejected(t) for t in texts])
    client.post("/index-repo", params={"repo_name": "multi"})
    s = status(client, "multi")
    evidence("cm085-index", status=s, embed_calls=len(calls))
    assert len(calls) == 1
    assert s["state"] == "failed"
    assert "API key" in s["error"]


def test_status_error_never_contains_the_key(ws, multi, client, captured, monkeypatch):
    def leaky(_text):
        raise Exception("Network error: https://generativelanguage.googleapis.com/x?key=SECRET-KEY-123&alt=json")

    monkeypatch.setattr(repo_service, "embed_texts", lambda texts, task_type: [leaky(t) for t in texts])
    client.post("/index-repo", params={"repo_name": "multi"})
    s = status(client, "multi")
    assert "SECRET-KEY-123" not in str(s)
    assert "error id" in s["error"]


def _fake_post(status_code, text):
    return lambda *a, **k: SimpleNamespace(status_code=status_code, text=text, json=lambda: {})


@pytest.mark.parametrize("code,text", [
    (400, '{"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT", "details": [{"reason": "API_KEY_INVALID"}]}}'),
    (401, '{"error": {"code": 401}}'),
    (403, '{"error": {"code": 403, "status": "PERMISSION_DENIED"}}'),
])
def test_embedding_maps_key_rejection_to_auth_error(code, text, monkeypatch):
    monkeypatch.setattr(embedding_service.requests, "post", _fake_post(code, text))
    monkeypatch.setattr(embedding_service.time, "sleep", lambda _s: None)
    with pytest.raises(EmbeddingAuthError):
        embedding_service.generate_embedding("hello")


def test_embedding_other_400_is_not_an_auth_error(monkeypatch):
    monkeypatch.setattr(embedding_service.requests, "post", _fake_post(400, '{"error": {"message": "text too long"}}'))
    monkeypatch.setattr(embedding_service.time, "sleep", lambda _s: None)
    with pytest.raises(Exception) as exc:
        embedding_service.generate_embedding("hello")
    assert not isinstance(exc.value, EmbeddingAuthError)


@pytest.mark.parametrize("path", ["/search", "/ask"])
def test_search_and_ask_report_rejected_key_as_502(path, client, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    def rejected(_text, **_kw):
        raise EmbeddingAuthError("Gemini API key rejected (HTTP 400)")

    monkeypatch.setattr(repo_service, "generate_embedding", rejected)
    from app.api import repo_api
    monkeypatch.setattr(repo_api, "generate_embedding", rejected)
    r = client.get(path, params={"query": "hello", "repo_name": "legit"}, headers={"Origin": "http://localhost:3000"})
    evidence("cm085-502", path=path, status=r.status_code, body=r.text[:200])
    assert r.status_code == 502
    assert "API key" in r.json()["detail"]
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"

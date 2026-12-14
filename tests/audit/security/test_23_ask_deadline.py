"""Section C1 - /ask has one overall deadline, shorter than the UI's timeout (CM-028).

On 334fd2b the UI aborted /ask after 45 s while the backend's retry chains could run for
minutes in a shared 4-worker executor. Since C1, ASK_DEADLINE_SECONDS (default 40) bounds
the whole request: the query embedding and the generation get the remaining time and stop
retrying when it is used up; the route answers 504 shortly after the deadline. The UI's
abort (45 s) stays longer than the backend deadline, so the backend gives up first.
"""
import re
import time
from types import SimpleNamespace

import pytest

from conftest import REPO_ROOT, evidence

from app.services import embedding_service, gemini_errors, llm_service


def test_ask_passes_its_deadline_to_embedding_and_generation(client, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    from app.api import repo_api
    seen = {}

    def fake_embed(query, task_type=embedding_service.QUERY, deadline_seconds=None):
        seen["embed"] = deadline_seconds
        return [0.0]

    def fake_generate(query, chunks, deadline_seconds=None):
        seen["generate"] = deadline_seconds
        return "ok"

    monkeypatch.setenv("ASK_DEADLINE_SECONDS", "30")
    monkeypatch.setattr(repo_api, "generate_embedding", fake_embed)
    monkeypatch.setattr(repo_api, "search_similar_chunks", lambda e, repo_name=None: [])
    monkeypatch.setattr(repo_api, "generate_response", fake_generate)
    assert client.get("/ask", params={"query": "x", "repo_name": "legit"}).status_code == 200
    evidence("cm028-deadlines", seen=seen)
    assert 0 < seen["embed"] <= 30 and 0 < seen["generate"] <= 30


def test_generation_stops_retrying_at_the_deadline(monkeypatch):
    state = SimpleNamespace(now=0.0, calls=0)

    def sleep(s):
        state.now += s

    def generate_content(**kw):
        state.calls += 1
        from google.genai import errors
        raise errors.ServerError(503, {"error": {"code": 503}})

    monkeypatch.setattr(llm_service.time, "sleep", sleep)
    monkeypatch.setattr(llm_service.time, "monotonic", lambda: state.now)
    monkeypatch.setattr(llm_service, "client", SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    monkeypatch.setenv("GENERATION_MAX_RETRIES", "20")
    with pytest.raises(gemini_errors.GeminiError):
        llm_service.generate_response("q", ["c"], deadline_seconds=5)
    evidence("cm028-generation", calls=state.calls, waited=state.now)
    assert state.calls < 20 and state.now <= 5


def test_embedding_respects_a_shorter_deadline(monkeypatch):
    state = SimpleNamespace(now=0.0, calls=0)
    monkeypatch.setattr(embedding_service.time, "sleep", lambda s: setattr(state, "now", state.now + s))
    monkeypatch.setattr(embedding_service.time, "monotonic", lambda: state.now)

    def post(*a, **k):
        state.calls += 1
        return SimpleNamespace(status_code=503, json=lambda: {}, text="", headers={})

    monkeypatch.setattr(embedding_service.requests, "post", post)
    monkeypatch.setenv("EMBEDDING_RETRY_ATTEMPTS", "50")
    with pytest.raises(gemini_errors.GeminiUnavailable):
        embedding_service.generate_embedding("q", deadline_seconds=3)
    assert state.now <= 3


def test_route_answers_504_soon_after_the_deadline(client, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    from app.api import repo_api
    monkeypatch.setenv("ASK_DEADLINE_SECONDS", "0.3")
    monkeypatch.setattr(repo_api, "_ask_sync", lambda *a, **k: time.sleep(5))
    started = time.monotonic()
    r = client.get("/ask", params={"query": "x", "repo_name": "legit"})
    took = time.monotonic() - started
    evidence("cm028-route", status=r.status_code, took=round(took, 2), body=r.text[:120])
    assert r.status_code == 504 and took < 4


def test_ui_timeout_is_longer_than_the_backend_deadline():
    page = (REPO_ROOT / "frontend" / "codemind-ai" / "src" / "app" / "chat" / "page.tsx").read_text(encoding="utf-8")
    ui_ms = int(re.search(r"const ASK_TIMEOUT_MS = (\d+);", page).group(1))
    from app.config import Settings
    backend_s = Settings().ask_deadline_seconds
    assert ui_ms >= (backend_s + 3) * 1000

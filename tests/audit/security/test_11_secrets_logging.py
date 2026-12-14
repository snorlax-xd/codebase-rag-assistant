"""Section A2 - secrets in transit and in logs (CM-007, CM-008).

The conftest sets GOOGLE_API_KEY=dummy-not-a-real-key; every assertion checks that this
value (and the chunk text / answers) never appears in a URL, a log line or a response.
"""
import logging
import re
import sys
from types import SimpleNamespace

import pytest

from conftest import BACKEND, evidence, repo_service

from app import logging_setup
from app.services import embedding_service, llm_service

KEY = "dummy-not-a-real-key"


# ------------------------------------------------------------------ CM-007
def test_embedding_key_travels_in_a_header_not_the_url(monkeypatch):
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, headers=headers)
        return SimpleNamespace(status_code=200, json=lambda: {"embeddings": [{"values": [0.1]}]}, text="", headers={})

    monkeypatch.setattr(embedding_service.requests, "post", fake_post)
    monkeypatch.setattr(embedding_service.time, "sleep", lambda _s: None)
    assert embedding_service.generate_embedding("hello") == [0.1]
    evidence("cm007-request", url=seen["url"], header_names=sorted(seen["headers"]))
    assert "key=" not in seen["url"] and KEY not in seen["url"]
    assert seen["headers"]["x-goog-api-key"] == KEY


def test_gemini_error_text_is_short_and_has_no_key(monkeypatch):
    body = {"error": {"message": f"bad request for key={KEY} " + "x" * 500}}
    monkeypatch.setattr(embedding_service.requests, "post", lambda *a, **k: SimpleNamespace(
        status_code=400, json=lambda: body, text=str(body)))
    monkeypatch.setattr(embedding_service.time, "sleep", lambda _s: None)
    with pytest.raises(Exception) as exc:
        embedding_service.generate_embedding("hello")
    assert KEY not in str(exc.value) and len(str(exc.value)) < 260


# ------------------------------------------------------------------ CM-008
def test_formatter_redacts_messages_and_tracebacks():
    fmt = logging_setup.RedactingFormatter("%(message)s")
    try:
        raise RuntimeError(f"GET https://x.example/v1?key={KEY}&alt=json")
    except RuntimeError:
        record = logging.LogRecord("t", logging.ERROR, __file__, 1, "failed with %s", (KEY,), sys.exc_info())
    out = fmt.format(record)
    evidence("cm008-formatter", out=out.splitlines()[0])
    assert KEY not in out and "<redacted>" in out


def test_header_values_are_redacted():
    assert KEY not in logging_setup.redact(f"headers={{'x-goog-api-key': '{KEY}'}}")


def test_no_print_calls_in_backend_app():
    offenders = []
    for path in (BACKEND / "app").rglob("*.py"):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.match(r"\s*print\(", line):
                offenders.append(f"{path.relative_to(BACKEND)}:{n}")
    assert offenders == []


def test_indexing_logs_paths_not_chunk_content(ws, monkeypatch, caplog):
    (ws.repos / "legit" / "notes.md").write_text("SECRET-CHUNK-CONTENT-77\n", encoding="utf-8")

    def failing_embed(text):
        raise Exception(f"upstream said no for key={KEY}: {text}")

    monkeypatch.setattr(repo_service, "embed_texts", lambda texts, task_type: [failing_embed(t) for t in texts])
    with caplog.at_level(logging.DEBUG):
        repo_service.index_repository("repositories/legit")
    messages = [r.getMessage() for r in caplog.records]
    evidence("cm008-index-log", lines=messages[:4])
    assert not any("SECRET-CHUNK-CONTENT-77" in m or KEY in m for m in messages)
    assert any("notes.md" in m for m in messages)


def test_generation_does_not_log_the_answer(monkeypatch, caplog):
    fake_client = SimpleNamespace(models=SimpleNamespace(
        generate_content=lambda **kw: SimpleNamespace(text="SECRET-ANSWER-TEXT-99")))
    monkeypatch.setattr(llm_service, "client", fake_client)
    with caplog.at_level(logging.DEBUG):
        assert llm_service.generate_response("q", ["ctx"]) == "SECRET-ANSWER-TEXT-99"
    assert all("SECRET-ANSWER-TEXT-99" not in r.getMessage() for r in caplog.records)


def test_uvicorn_formatters_keep_working_and_are_redacted():
    """configure_logging() wraps uvicorn's formatters instead of replacing them: their
    custom fields (%(levelprefix)s, access-log fields) must still format."""
    from uvicorn.logging import AccessFormatter, DefaultFormatter
    record = logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, "key=%s", (KEY,), None)
    out = logging_setup.RedactingWrapper(DefaultFormatter("%(levelprefix)s %(message)s", use_colors=False)).format(record)
    assert KEY not in out and "INFO" in out
    access = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                               ("127.0.0.1:1", "GET", f"/x?key={KEY}", "1.1", 200), None)
    out = logging_setup.RedactingWrapper(AccessFormatter(use_colors=False)).format(access)
    assert KEY not in out and "200" in out

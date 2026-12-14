"""Section C1 - Gemini calls: typed errors, retry policy, batched embeddings (CM-039, CM-034).

API facts checked against the Gemini API reference (2026-12-14): batch endpoint
`POST /v1beta/models/{model}:batchEmbedContents` with body {"requests": [{model, content,
taskType}]} and response {"embeddings": [{"values": [...]}]} in request order; taskType
RETRIEVAL_DOCUMENT for indexed chunks, RETRIEVAL_QUERY for questions. Everything here is
mocked: requests.post, time.sleep / monotonic, and the genai client.
"""
from types import SimpleNamespace

import pytest

from conftest import evidence, repo_service

from app.services import embedding_service, gemini_errors, llm_service
from app.services.embedding_service import EmbeddingAuthError


def resp(status, body=None, headers=None):
    body = body if body is not None else {}
    return SimpleNamespace(status_code=status, json=lambda: body, text=str(body), headers=headers or {})


def ok_for(payload):
    return resp(200, {"embeddings": [{"values": [float(i)]} for i, _ in enumerate(payload["requests"])]})


@pytest.fixture
def clock(monkeypatch):
    """Fake time: sleep advances monotonic; records the sleeps."""
    state = SimpleNamespace(now=1000.0, sleeps=[])

    def sleep(s):
        state.sleeps.append(s)
        state.now += s

    monkeypatch.setattr(embedding_service.time, "sleep", sleep)
    monkeypatch.setattr(embedding_service.time, "monotonic", lambda: state.now)
    return state


@pytest.fixture
def post(monkeypatch, clock):
    calls = []

    def install(*responses):
        seq = list(responses)

        def fake_post(url, json=None, headers=None, timeout=None):
            calls.append(SimpleNamespace(url=url, json=json, headers=headers, timeout=timeout))
            r = seq.pop(0) if len(seq) > 1 else seq[0]
            if isinstance(r, Exception):
                raise r
            return r(json) if callable(r) else r

        monkeypatch.setattr(embedding_service.requests, "post", fake_post)
        return calls

    return install


# ---------------------------------------------------------------- request shape
def test_batch_request_shape_and_document_task_type(post):
    calls = post(ok_for)
    vectors = embedding_service.embed_texts(["a", "b", "c"], "RETRIEVAL_DOCUMENT")
    c = calls[0]
    evidence("cm034-batch", url=c.url, requests=len(c.json["requests"]))
    assert c.url.endswith("/models/gemini-embedding-001:batchEmbedContents")
    assert c.headers["x-goog-api-key"] == "dummy-not-a-real-key" and "key=" not in c.url
    assert [r["content"]["parts"][0]["text"] for r in c.json["requests"]] == ["a", "b", "c"]
    assert {r["taskType"] for r in c.json["requests"]} == {"RETRIEVAL_DOCUMENT"}
    assert {r["model"] for r in c.json["requests"]} == {"models/gemini-embedding-001"}
    assert vectors == [[0.0], [1.0], [2.0]]


def test_query_embedding_uses_retrieval_query(post):
    calls = post(ok_for)
    assert embedding_service.generate_embedding("where is main?") == [0.0]
    assert calls[0].json["requests"][0]["taskType"] == "RETRIEVAL_QUERY"


def test_batches_are_split_by_configured_size(post, monkeypatch):
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "2")
    calls = post(ok_for)
    assert len(embedding_service.embed_texts(list("abcde"), "RETRIEVAL_DOCUMENT")) == 5
    assert [len(c.json["requests"]) for c in calls] == [2, 2, 1]


def test_no_fixed_sleep_before_every_call(post, clock):
    post(ok_for)
    embedding_service.embed_texts(["a"], "RETRIEVAL_DOCUMENT")
    embedding_service.embed_texts(["b"], "RETRIEVAL_DOCUMENT")
    assert clock.sleeps == []


def test_configured_rate_limit_spaces_calls(post, clock, monkeypatch):
    monkeypatch.setenv("EMBEDDING_RATE_LIMIT_SECONDS", "0.5")
    post(ok_for)
    embedding_service.embed_texts(["a"], "RETRIEVAL_DOCUMENT")
    embedding_service.embed_texts(["b"], "RETRIEVAL_DOCUMENT")
    assert clock.sleeps and abs(sum(clock.sleeps) - 0.5) < 1e-6


# ---------------------------------------------------------------- retry policy
@pytest.mark.parametrize("first", [resp(429), resp(500), resp(503)])
def test_retryable_status_then_success(first, post, clock):
    calls = post(first, ok_for)
    assert embedding_service.embed_texts(["a"], "RETRIEVAL_DOCUMENT") == [[0.0]]
    assert len(calls) == 2 and len(clock.sleeps) == 1 and 0 < clock.sleeps[0] <= 20


def test_network_errors_and_timeouts_are_retried(post, clock):
    import requests
    calls = post(requests.ConnectionError("reset"), requests.Timeout("slow"), ok_for)
    assert embedding_service.embed_texts(["a"], "RETRIEVAL_DOCUMENT") == [[0.0]]
    assert len(calls) == 3


def test_backoff_is_capped_jittered_and_honours_retry_after(post, clock, monkeypatch):
    monkeypatch.setenv("EMBEDDING_RETRY_ATTEMPTS", "6")
    monkeypatch.setenv("EMBEDDING_DEADLINE_SECONDS", "1000")
    post(resp(429, headers={"Retry-After": "7"}), resp(503), resp(503), resp(503), resp(503), ok_for)
    embedding_service.embed_texts(["a"], "RETRIEVAL_DOCUMENT")
    evidence("cm039-backoff", sleeps=[round(s, 2) for s in clock.sleeps])
    assert 7 <= clock.sleeps[0] <= 20, "Retry-After honoured, within the cap"
    assert all(s <= 20 for s in clock.sleeps), "capped"
    assert len({round(s, 6) for s in clock.sleeps[1:]}) > 1, "jittered"


@pytest.mark.parametrize("status,error", [(429, gemini_errors.GeminiRateLimited),
                                          (503, gemini_errors.GeminiUnavailable)])
def test_retries_stop_after_the_configured_attempts(status, error, post, monkeypatch):
    monkeypatch.setenv("EMBEDDING_RETRY_ATTEMPTS", "3")
    calls = post(resp(status))
    with pytest.raises(error):
        embedding_service.embed_texts(["a"], "RETRIEVAL_DOCUMENT")
    assert len(calls) == 3


def test_overall_deadline_stops_retrying(post, clock, monkeypatch):
    monkeypatch.setenv("EMBEDDING_RETRY_ATTEMPTS", "50")
    monkeypatch.setenv("EMBEDDING_DEADLINE_SECONDS", "10")
    calls = post(resp(503))
    with pytest.raises(gemini_errors.GeminiUnavailable):
        embedding_service.embed_texts(["a"], "RETRIEVAL_DOCUMENT")
    evidence("cm039-deadline", calls=len(calls), waited=round(sum(clock.sleeps), 2))
    assert sum(clock.sleeps) <= 10 and len(calls) < 50


@pytest.mark.parametrize("status,body,error", [
    (400, {"error": {"message": "text too long"}}, gemini_errors.GeminiBadRequest),
    (400, {"error": {"message": "API key not valid", "details": [{"reason": "API_KEY_INVALID"}]}}, EmbeddingAuthError),
    (403, {"error": {"code": 403}}, EmbeddingAuthError),
])
def test_non_retryable_errors_are_not_retried(status, body, error, post):
    calls = post(resp(status, body))
    with pytest.raises(error):
        embedding_service.embed_texts(["a"], "RETRIEVAL_DOCUMENT")
    assert len(calls) == 1


# ---------------------------------------------------------------- HTTP mapping
@pytest.mark.parametrize("error,status", [
    (gemini_errors.GeminiRateLimited(), 429), (gemini_errors.GeminiUnavailable(), 503),
    (gemini_errors.GeminiTimeout(), 504), (gemini_errors.GeminiBadRequest("x"), 502),
    (EmbeddingAuthError(), 502),
])
@pytest.mark.parametrize("path", ["/search", "/ask"])
def test_gemini_errors_map_to_http_statuses(error, status, path, client, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    from app.api import repo_api

    def boom(_q, **_kw):
        raise error

    monkeypatch.setattr(repo_api, "generate_embedding", boom)
    monkeypatch.setattr(repo_service, "generate_embedding", boom)
    r = client.get(path, params={"query": "x", "repo_name": "legit"})
    assert r.status_code == status and r.json()["detail"] == str(error)


# ---------------------------------------------------------------- generation (CM-039)
class FakeModels:
    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), 0

    def generate_content(self, **kw):
        self.calls += 1
        o = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(o, Exception):
            raise o
        return SimpleNamespace(text=o)


def genai_error(code):
    from google.genai import errors
    cls = errors.ClientError if code < 500 else errors.ServerError
    return cls(code, {"error": {"code": code, "message": f"status {code}"}})


@pytest.fixture
def gen(monkeypatch, clock):
    monkeypatch.setattr(llm_service.time, "sleep", embedding_service.time.sleep)
    monkeypatch.setattr(llm_service.time, "monotonic", embedding_service.time.monotonic)

    def install(*outcomes):
        models = FakeModels(*outcomes)
        monkeypatch.setattr(llm_service, "client", SimpleNamespace(models=models))
        return models

    return install


def test_generation_retries_server_errors_then_succeeds(gen):
    models = gen(genai_error(503), "answer")
    assert llm_service.generate_response("q", ["c"]) == "answer" and models.calls == 2


@pytest.mark.parametrize("code,error", [(400, gemini_errors.GeminiBadRequest), (403, EmbeddingAuthError),
                                        (404, gemini_errors.GeminiBadRequest)])
def test_generation_does_not_retry_client_errors(code, error, gen):
    models = gen(genai_error(code))
    with pytest.raises(error):
        llm_service.generate_response("q", ["c"])
    assert models.calls == 1


def test_generation_gives_up_with_a_typed_error(gen, monkeypatch):
    monkeypatch.setenv("GENERATION_MAX_RETRIES", "3")
    models = gen(genai_error(429))
    with pytest.raises(gemini_errors.GeminiRateLimited):
        llm_service.generate_response("q", ["c"])
    assert models.calls == 3


# ---------------------------------------------------------------- indexer batching
def test_indexer_embeds_in_batches_of_documents(ws, monkeypatch, captured):
    monkeypatch.setenv("EMBEDDING_BATCH_SIZE", "2")
    repo = ws.repos / "batched"
    repo.mkdir()
    (repo / "funcs.py").write_text("def a():\n    return 1\n\n\ndef b():\n    return 2\n\n\ndef c():\n    return 3\n",
                                   encoding="utf-8")
    result = repo_service.index_repository(str(repo))
    evidence("cm034-index-batches", batches=captured.batches)
    assert [len(b) for b in captured.batches] == [2, 1] and result["indexed_chunks"] == 3
    assert captured.task_types == {"RETRIEVAL_DOCUMENT"}


# ---------------------------------------------------------------- generation client (D3)
@pytest.mark.parametrize("error,expected", [
    (genai_error(401), EmbeddingAuthError),
    (genai_error(400), gemini_errors.GeminiBadRequest),
    (genai_error(429), gemini_errors.GeminiRateLimited),
    (genai_error(500), gemini_errors.GeminiUnavailable),
    (__import__("httpx").ReadTimeout("slow"), gemini_errors.GeminiTimeout),
    (__import__("httpx").ConnectError("down"), gemini_errors.GeminiUnavailable),
    (ValueError("odd"), gemini_errors.GeminiBadRequest),
    (gemini_errors.GeminiTimeout(), gemini_errors.GeminiTimeout),
])
def test_generation_errors_are_classified(error, expected):
    assert type(llm_service._classify(error)) is expected


def test_key_rejected_by_message_is_an_auth_error():
    from google.genai import errors
    err = errors.ClientError(400, {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key."}})
    assert isinstance(llm_service._classify(err), EmbeddingAuthError)


def test_client_is_built_once_with_the_key_and_timeout(monkeypatch):
    built = []

    class FakeClient:
        def __init__(self, api_key, http_options):
            built.append((api_key, http_options.timeout))

    monkeypatch.setattr(llm_service, "client", None)
    monkeypatch.setattr(llm_service.genai, "Client", FakeClient)
    monkeypatch.setenv("GOOGLE_API_KEY", "fake-key-for-client-test-000000")
    monkeypatch.setenv("GENERATION_TIMEOUT_SECONDS", "12.5")
    first = llm_service.get_client()
    assert llm_service.get_client() is first
    assert built == [("fake-key-for-client-test-000000", 12500)]


def test_client_without_key_is_not_configured(monkeypatch):
    monkeypatch.setattr(llm_service, "client", None)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(gemini_errors.GeminiNotConfigured):
        llm_service.get_client()

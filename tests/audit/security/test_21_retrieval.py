"""Section C1 - retrieval limits, score threshold, de-duplication, context budget (CM-035).

On 334fd2b the top-5 limit was hard-coded, there was no minimum score, identical chunks
(re-indexed duplicates, CM-012) filled the results, and the prompt builder stopped at the
first chunk that did not fit the context budget. Qdrant is the conftest mock.
"""
from types import SimpleNamespace

import pytest

from conftest import QDRANT_MOCK, evidence

from app.services import llm_service, qdrant_service


def point(path, content, score):
    return SimpleNamespace(score=score, payload={"path": path, "content": content, "repo_name": "r"})


@pytest.fixture
def qdrant_returns():
    def install(points):
        QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)
        QDRANT_MOCK.collection_exists.return_value = True
        QDRANT_MOCK.query_points.return_value = SimpleNamespace(points=points)
    yield install
    QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)


def test_limit_comes_from_config(monkeypatch, qdrant_returns):
    monkeypatch.setenv("SEARCH_LIMIT", "3")
    qdrant_returns([point(f"f{i}.py", f"c{i}", 0.9 - i / 100) for i in range(10)])
    hits = qdrant_service.search_similar_chunks([0.0], repo_name="r")
    kwargs = QDRANT_MOCK.query_points.call_args.kwargs
    evidence("cm035-limit", requested=kwargs["limit"], returned=len(hits))
    assert len(hits) == 3 and kwargs["limit"] >= 3


def test_score_threshold_from_config(monkeypatch, qdrant_returns):
    monkeypatch.setenv("SEARCH_SCORE_THRESHOLD", "0.5")
    qdrant_returns([point("a.py", "a", 0.8), point("b.py", "b", 0.4)])
    hits = qdrant_service.search_similar_chunks([0.0], repo_name="r")
    assert [h.payload["path"] for h in hits] == ["a.py"]
    assert QDRANT_MOCK.query_points.call_args.kwargs["score_threshold"] == 0.5


def test_no_threshold_by_default(qdrant_returns):
    qdrant_returns([point("a.py", "a", 0.1)])
    assert len(qdrant_service.search_similar_chunks([0.0], repo_name="r")) == 1
    assert QDRANT_MOCK.query_points.call_args.kwargs.get("score_threshold") is None


def test_identical_chunks_are_deduplicated_keeping_the_best_score(qdrant_returns):
    qdrant_returns([point("a.py", "same", 0.9), point("a.py", "same", 0.88), point("b.py", "same", 0.85),
                    point("a.py", "other", 0.7)])
    hits = qdrant_service.search_similar_chunks([0.0], repo_name="r")
    evidence("cm035-dedupe", hits=[(h.payload["path"], h.payload["content"], h.score) for h in hits])
    assert [(h.payload["path"], h.payload["content"], h.score) for h in hits] == [
        ("a.py", "same", 0.9), ("b.py", "same", 0.85), ("a.py", "other", 0.7)]


def test_context_builder_skips_an_oversized_chunk_instead_of_stopping(monkeypatch):
    monkeypatch.setenv("MAX_CONTEXT_CHARS", "100")
    chunks = [{"path": "a.py", "content": "A" * 40}, {"path": "huge.py", "content": "H" * 500},
              {"path": "b.py", "content": "B" * 40}]
    prompt = llm_service.build_prompt("q", chunks)
    assert "A" * 40 in prompt and "B" * 40 in prompt and "H" * 500 not in prompt


def test_sources_carry_relative_path_line_range_and_full_content():
    """CM-026 (UI part), CM-089: /ask and /search return the same shape, with the path
    inside the repository, the piece's line range and the whole piece (no 1000-char cut)."""
    from app.services.repo_service import format_source

    payload = {"path": "repositories\\owner__repo\\src\\app.py", "repo_name": "owner__repo",
               "file_name": "app.py", "language": "Python", "content": "x" * 1800,
               "parsed": {"type": "method", "name": "App.run", "start_line": 40, "end_line": 75}}
    source = format_source(payload, 0.81)
    evidence("cm026-source", **{k: v for k, v in source.items() if k != "content"})
    assert source["relative_path"] == "src/app.py" and source["path"] == "repositories/owner__repo/src/app.py"
    assert (source["start_line"], source["end_line"]) == (40, 75)
    assert (source["chunk_type"], source["chunk_name"]) == ("method", "App.run")
    assert len(source["content"]) == 1800 and source["score"] == 0.81


def test_search_endpoint_returns_whole_pieces(client, qdrant_returns, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    (ws.repos / "r").mkdir()
    from app.services import repo_service

    monkeypatch.setattr(repo_service, "generate_embedding", lambda *a, **k: [0.0])
    qdrant_returns([SimpleNamespace(score=0.7, payload={
        "path": "repositories/r/a.py", "repo_name": "r", "file_name": "a.py", "language": "Python",
        "content": "y" * 1500, "parsed": {"start_line": 1, "end_line": 30}})])
    response = client.get("/search", params={"query": "q", "repo_name": "r"})
    assert response.status_code == 200, response.text
    hit = response.json()["results"][0]
    assert len(hit["content"]) == 1500 and hit["relative_path"] == "a.py" and hit["end_line"] == 30


@pytest.mark.parametrize("path", ["/search", "/ask"])
def test_missing_repository_is_refused_before_any_gemini_call(path, client, ws, monkeypatch):
    """CM-102: a repository that is not cloned answers 404 'not cloned' without embedding
    the question (on 334fd2b..D the embedding call ran first: cost, rate limit, and a
    misleading 502 with an invalid key)."""
    from app.api import repo_api
    from app.services import repo_service

    calls = []
    def spy(*args, **kwargs):
        calls.append(args)
        return [0.0]
    monkeypatch.setattr(repo_service, "generate_embedding", spy)
    monkeypatch.setattr(repo_api, "generate_embedding", spy)
    response = client.get(path, params={"query": "q", "repo_name": "no_such_repo"})
    evidence(f"cm102{path.replace('/', '-')}", status=response.status_code, detail=response.json().get("detail"),
             embedding_calls=len(calls))
    assert response.status_code == 404 and "not cloned" in response.json()["detail"]
    assert calls == []

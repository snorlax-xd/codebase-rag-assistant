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

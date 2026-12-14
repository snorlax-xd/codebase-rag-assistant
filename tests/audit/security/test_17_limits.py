"""Section A3 - request limits on cost-bearing routes (CM-004).

In-process limiter (one local backend process): per route group a concurrency cap and a
per-minute cap, both from config; over a limit -> 429 with Retry-After. Indexing runs one
job at a time across all repositories (409). Gemini/Qdrant are mocked.
"""
import os

import pytest

from conftest import evidence, repo_service

from app import limits
from app.services import index_status


@pytest.fixture
def cheap_ask(monkeypatch):
    from app.api import repo_api
    monkeypatch.setattr(repo_api, "generate_embedding", lambda q, **_kw: [0.0])
    monkeypatch.setattr(repo_service, "generate_embedding", lambda q, **_kw: [0.0])
    monkeypatch.setattr(repo_api, "search_similar_chunks", lambda e, repo_name=None: [])
    monkeypatch.setattr(repo_service, "search_similar_chunks", lambda e, repo_name=None: [])
    monkeypatch.setattr(repo_api, "generate_response", lambda q, c, **kw: "ok")


@pytest.mark.parametrize("path,env", [("/ask", "ASK_PER_MINUTE"), ("/search", "SEARCH_PER_MINUTE")])
def test_per_minute_cap(path, env, client, cheap_ask, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    monkeypatch.setenv(env, "2")
    codes = [client.get(path, params={"query": "x", "repo_name": "legit"}) for _ in range(3)]
    evidence("cm004-rate", path=path, codes=[r.status_code for r in codes], retry=codes[-1].headers.get("retry-after"))
    assert [r.status_code for r in codes] == [200, 200, 429]
    assert int(codes[-1].headers["retry-after"]) >= 1 and "per minute" in codes[-1].json()["detail"]


@pytest.mark.parametrize("path,group,env", [("/ask", "ask", "ASK_MAX_CONCURRENT"),
                                            ("/search", "search", "SEARCH_MAX_CONCURRENT")])
def test_concurrency_cap(path, group, env, client, cheap_ask, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    monkeypatch.setenv(env, "1")
    limits.acquire(group)  # one request already in flight
    try:
        r = client.get(path, params={"query": "x", "repo_name": "legit"})
        assert r.status_code == 429 and r.headers.get("retry-after")
    finally:
        limits.release(group)
    assert client.get(path, params={"query": "x", "repo_name": "legit"}).status_code == 200


def test_slot_is_released_after_an_error(client, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    from app.api import repo_api

    def boom(_q, **_kw):
        raise RuntimeError("upstream down")

    monkeypatch.setattr(repo_api, "generate_embedding", boom)
    monkeypatch.setattr(repo_service, "generate_embedding", boom)
    assert client.get("/search", params={"query": "x", "repo_name": "legit"}).status_code == 500
    assert limits.active("search") == 0


def test_clone_per_minute_cap(ws, client, monkeypatch):
    monkeypatch.setenv("CLONE_PER_MINUTE", "1")

    def fake_clone(url, dest, timeout):
        os.makedirs(dest)

    monkeypatch.setattr(repo_service, "_run_git_clone", fake_clone)
    first = client.post("/clone-repo", params={"repo_url": "https://github.com/o/a"})
    second = client.post("/clone-repo", params={"repo_url": "https://github.com/o/b"})
    assert (first.status_code, second.status_code) == (200, 429)


def test_one_indexing_job_at_a_time(ws, client, captured):
    index_status.clear()
    assert index_status.try_start("other_repo")
    r = client.post("/index-repo", params={"repo_name": "legit"})
    evidence("cm004-index", status=r.status_code, body=r.text[:120])
    assert r.status_code == 409 and "Another repository" in r.json()["detail"]
    index_status.clear()


def test_zero_disables_a_cap(client, cheap_ask, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    monkeypatch.setenv("SEARCH_PER_MINUTE", "0")
    codes = {client.get("/search", params={"query": "x", "repo_name": "legit"}).status_code for _ in range(40)}
    assert codes == {200}

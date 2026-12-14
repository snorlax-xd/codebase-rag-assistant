"""Fix batch 2 - broken behaviour found in the functional pass (audit/07_FUNCTIONAL_TEST.md).

CM-083: an unhandled backend error must still reach the browser: JSON body, CORS header,
        no internal detail (exception text) in the response.
CM-025: the Qdrant collection is created when missing (before indexing); searching a
        missing collection returns no results instead of an error.
CM-029: GET /collection-info answers in every state (missing, present, Qdrant down).

Uses the shared harness (mocked Qdrant + Gemini, no network) from conftest.py.
"""
from types import SimpleNamespace

import pytest

from conftest import QDRANT_MOCK, SAFE_COLLECTION, evidence, qdrant_service, repo_service

ORIGIN = "http://localhost:3000"


@pytest.fixture(autouse=True)
def _fresh_qdrant_mock():
    QDRANT_MOCK.reset_mock(return_value=True, side_effect=True)
    yield
    QDRANT_MOCK.reset_mock(return_value=True, side_effect=True)


# ------------------------------------------------------------------ CM-083
def test_unhandled_error_is_json_with_cors_and_no_detail(client, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    def boom(_text):
        raise Exception("Gemini API Error 400: secret-internal-detail C:\\Users\\x")

    monkeypatch.setattr(repo_service, "generate_embedding", boom)
    r = client.get("/search", params={"query": "hello", "repo_name": "legit"}, headers={"Origin": ORIGIN})
    evidence("cm083-500", status=r.status_code, ct=r.headers.get("content-type"),
             acao=r.headers.get("access-control-allow-origin"), body=r.text[:120])
    assert r.status_code == 500
    assert r.headers.get("access-control-allow-origin") == ORIGIN
    assert r.headers.get("content-type", "").startswith("application/json")
    body = r.json()
    # CM-009: generic message plus an error id; the traceback is only in the log under that id.
    assert body["detail"] == "Internal server error" and set(body) == {"detail", "error_id"}
    assert len(body["error_id"]) == 12 and body["error_id"].isalnum()
    assert "secret-internal-detail" not in r.text


def test_http_errors_keep_their_status_and_detail(client):
    r = client.get("/repo-files", params={"repo_name": "nope"}, headers={"Origin": ORIGIN})
    assert r.status_code == 404
    assert r.headers.get("access-control-allow-origin") == ORIGIN
    assert "not cloned" in r.json()["detail"]


# ------------------------------------------------------------------ CM-025
def test_index_creates_missing_collection(ws, captured):
    QDRANT_MOCK.collection_exists.return_value = False
    repo_service.index_repository("repositories/legit")
    created = [c for c in QDRANT_MOCK.mock_calls if c[0] == "create_collection"]
    evidence("cm025-create", calls=[str(c) for c in created])
    assert len(created) == 1
    assert created[0].kwargs["collection_name"] == SAFE_COLLECTION


def test_index_does_not_recreate_existing_collection(ws, captured):
    QDRANT_MOCK.collection_exists.return_value = True
    repo_service.index_repository("repositories/legit")
    assert not QDRANT_MOCK.create_collection.called


def test_search_on_missing_collection_returns_no_results():
    QDRANT_MOCK.collection_exists.return_value = False
    assert qdrant_service.search_similar_chunks([0.0] * 8, repo_name="legit") == []
    assert not QDRANT_MOCK.query_points.called


def test_search_endpoint_on_missing_collection_is_empty_200(client, monkeypatch, ws):  # ws: a cloned repository, required since CM-102
    QDRANT_MOCK.collection_exists.return_value = False
    monkeypatch.setattr(repo_service, "generate_embedding", lambda _t: [0.0] * 8)
    r = client.get("/search", params={"query": "hello", "repo_name": "legit"})
    assert r.status_code == 200
    assert r.json()["results"] == []


# ------------------------------------------------------------------ CM-029
def test_collection_info_missing_collection(client):
    QDRANT_MOCK.collection_exists.return_value = False
    r = client.get("/collection-info")
    evidence("cm029-missing", status=r.status_code, body=r.text[:200])
    assert r.status_code == 200
    assert r.json() == {"exists": False, "points_count": 0, "indexed_vectors_count": 0, "status": None}


def test_collection_info_existing_collection(client):
    QDRANT_MOCK.collection_exists.return_value = True
    # qdrant-client 1.18 CollectionInfo has no `vectors_count` attribute any more.
    QDRANT_MOCK.get_collection.return_value = SimpleNamespace(
        points_count=7, indexed_vectors_count=0, status="green")
    r = client.get("/collection-info")
    evidence("cm029-existing", status=r.status_code, body=r.text[:200])
    assert r.status_code == 200
    assert r.json() == {"exists": True, "points_count": 7, "indexed_vectors_count": 0, "status": "green"}


def test_collection_info_qdrant_down(client):
    QDRANT_MOCK.collection_exists.side_effect = ConnectionError("connection refused")
    r = client.get("/collection-info", headers={"Origin": ORIGIN})
    evidence("cm029-down", status=r.status_code, body=r.text[:200])
    assert r.status_code == 503
    assert r.json() == {"detail": "Vector store unavailable"}
    assert r.headers.get("access-control-allow-origin") == ORIGIN

"""Section C1 - re-indexing (CM-012, CM-042, CM-031).

CM-012: point ids are deterministic (uuid5 of repo id, path, chunk position, content hash)
        and a repository's points are deleted before it is indexed again, so counts do not
        grow on re-index.
CM-042: a cloned repository is refreshed (shallow fetch + reset) before re-indexing; a
        failed refresh keeps the existing copy and says so in the status.
CM-031: /index-status lists the skipped files with their reason.
Qdrant is the conftest mock; git runs are faked at subprocess.Popen.
"""
import pytest

from conftest import QDRANT_MOCK, evidence, repo_service

from app.services import index_status, qdrant_service


@pytest.fixture
def two_funcs(ws):
    repo = ws.repos / "twice"
    repo.mkdir()
    (repo / "funcs.py").write_text("def a():\n    return 1\n\n\ndef b():\n    return 2\n", encoding="utf-8")
    return repo


def test_point_ids_are_deterministic():
    one = qdrant_service.point_id("r", "repositories/r/a.py", 0, "def a(): pass")
    assert one == qdrant_service.point_id("r", "repositories/r/a.py", 0, "def a(): pass")
    assert one != qdrant_service.point_id("r", "repositories/r/a.py", 1, "def a(): pass")
    assert one != qdrant_service.point_id("r", "repositories/r/a.py", 0, "def a(): return 2")
    assert one != qdrant_service.point_id("other", "repositories/r/a.py", 0, "def a(): pass")


def test_reindex_does_not_grow_the_point_count(two_funcs, captured):
    store: dict = {}
    for _ in range(2):
        captured.ids.clear()
        repo_service.index_repository(str(two_funcs))
        store.update({i: True for i in captured.ids})
    evidence("cm012-reindex", ids_per_run=len(captured.ids), distinct=len(store))
    assert len(captured.ids) == 2 and None not in store and len(store) == 2


def test_repo_points_are_deleted_before_indexing(two_funcs, captured):
    QDRANT_MOCK.reset_mock()
    repo_service.index_repository(str(two_funcs))
    deletes = QDRANT_MOCK.delete.call_args_list
    assert len(deletes) == 1
    condition = deletes[0].kwargs["points_selector"].filter.must[0]
    assert condition.key == "repo_name" and condition.match.value == "twice"


# ---------------------------------------------------------------- CM-042
@pytest.fixture
def fake_git(monkeypatch):
    state = type("S", (), {"calls": [], "fail_on": None})()

    class P:
        def __init__(self, argv, **kwargs):
            self.argv, self.pid = argv, 1
            state.calls.append(argv)
            self.returncode = 1 if state.fail_on and state.fail_on in argv else 0

        def communicate(self, timeout=None):
            return b"", (b"fatal: could not read from remote" if self.returncode else b"")

    monkeypatch.setattr(repo_service.subprocess, "Popen", P)
    return state


def test_clones_are_refreshed_before_reindexing(ws, two_funcs, fake_git, client, captured):
    (two_funcs / ".git").mkdir()
    index_status.clear()
    client.post("/index-repo", params={"repo_name": "twice"})
    fetch = [c for c in fake_git.calls if "fetch" in c]
    reset = [c for c in fake_git.calls if "reset" in c]
    evidence("cm042-refresh", fetch=fetch, reset=reset)
    assert fetch and reset and fake_git.calls.index(fetch[0]) < fake_git.calls.index(reset[0])
    assert "--depth" in fetch[0] and "origin" in fetch[0]
    assert "--hard" in reset[0] and "FETCH_HEAD" in reset[0]
    for argv in fake_git.calls:
        assert "core.symlinks=false" in argv and "protocol.allow=never" in argv
    assert client.get("/index-status", params={"repo_name": "twice"}).json()["state"] == "done"
    index_status.clear()


def test_folders_without_git_are_not_refreshed(ws, two_funcs, fake_git, client, captured):
    index_status.clear()
    client.post("/index-repo", params={"repo_name": "twice"})
    assert fake_git.calls == []
    index_status.clear()


def test_failed_refresh_keeps_the_copy_and_says_so(ws, two_funcs, fake_git, client, captured):
    (two_funcs / ".git").mkdir()
    fake_git.fail_on = "fetch"
    index_status.clear()
    client.post("/index-repo", params={"repo_name": "twice"})
    s = client.get("/index-status", params={"repo_name": "twice"}).json()
    evidence("cm042-refresh-failed", status=s)
    assert s["state"] == "done" and s["indexed_chunks"] == 2
    assert "could not be updated" in (s.get("notice") or "")
    index_status.clear()


# ---------------------------------------------------------------- CM-031
def test_status_lists_skipped_files_with_reasons(ws, client, captured):
    repo = ws.repos / "skips"
    repo.mkdir()
    (repo / "ok.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    (repo / "big.md").write_bytes(b"z" * 250_001)
    (repo / "latin1.md").write_bytes("caf\xe9".encode("latin-1"))
    (repo / ".env").write_text("A=1\n", encoding="utf-8")
    index_status.clear()
    client.post("/index-repo", params={"repo_name": "skips"})
    s = client.get("/index-status", params={"repo_name": "skips"}).json()
    evidence("cm031-skips", skipped=s.get("skipped_list"))
    reasons = {x["path"].split("/")[-1]: x["reason"] for x in s["skipped_list"]}
    assert reasons == {"big.md": "too large", "latin1.md": "not UTF-8", ".env": "sensitive file"}
    index_status.clear()


def test_pipeline_scan_chunk_embed_store_writes_one_point_per_piece(two_funcs, monkeypatch):
    """Section D3 (CM-049): the indexing pipeline end to end with only Gemini replaced:
    scan -> chunk (CM-033) -> embed (fake vectors) -> the real store_embedding -> Qdrant
    upsert (mock). Each piece becomes one point with its own id, path and line range."""
    monkeypatch.setattr(repo_service, "embed_texts", lambda texts, task: [[float(len(t))] for t in texts])
    QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)
    result = repo_service.index_repository(str(two_funcs))
    upserts = [c.kwargs for c in QDRANT_MOCK.upsert.call_args_list]
    QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)
    points = [p for call in upserts for p in call["points"]]
    evidence("d3-pipeline", result=result, points=[(p.payload["parsed"], p.id) for p in points])
    assert {call["collection_name"] for call in upserts} == {qdrant_service.COLLECTION_NAME}
    assert [p.payload["parsed"]["name"] for p in points] == ["a", "b"]
    assert [(p.payload["parsed"]["start_line"], p.payload["parsed"]["end_line"]) for p in points] == [(1, 2), (5, 6)]
    assert all(p.payload["repo_name"] == "twice" and p.payload["path"].replace("\\", "/").endswith("twice/funcs.py")
               for p in points)
    assert [p.vector for p in points] == [[float(len("def a():\n    return 1"))], [float(len("def b():\n    return 2"))]]
    assert len({p.id for p in points}) == 2
    assert points[0].id == qdrant_service.point_id("twice", points[0].payload["path"], 1, points[0].payload["content"])

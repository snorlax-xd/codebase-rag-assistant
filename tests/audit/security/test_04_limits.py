"""Test 4 - limits on clone / scan / index (CM-005). Synthetic trees of safe size in tmp only."""
import inspect
import os
import re

import pytest

from conftest import BACKEND, evidence, file_service, repo_service


def test_code_clone_call_has_no_timeout_or_size_limit():
    src = inspect.getsource(repo_service.clone_repository)
    call = re.search(r"Repo\.clone_from\((.*?)\)", src, re.S).group(1)
    import git
    from git.repo.base import Repo
    sig = str(inspect.signature(Repo.clone_from))
    exec_sig = str(inspect.signature(git.cmd.Git.execute))
    evidence("clone-call", clone_from_args=" ".join(call.split()), gitpython=git.__version__,
             clone_from_signature=sig, execute_has_kill_after_timeout="kill_after_timeout" in exec_sig)
    # Facts at 334fd2b: only depth=1 is passed; no kill_after_timeout, no --filter, no size check.
    assert "kill_after_timeout" not in call and "timeout" not in call
    assert "filter" not in call and "max" not in call.lower()


def test_config_limits_exist_and_are_read_through_get_settings():
    cfg = (BACKEND / "app" / "config.py").read_text(encoding="utf-8")
    users = []
    for root, _, files in os.walk(BACKEND / "app"):
        for f in files:
            if f.endswith(".py") and f != "config.py":
                text = open(os.path.join(root, f), encoding="utf-8").read()
                if re.search(r"GIT_CLONE_TIMEOUT_SECONDS|MAX_SCAN_FILES|get_settings|app\.config", text):
                    users.append(f)
    # e.g. `max_scan_files = _int_env("MAX_SCAN_FILES", 5000)` (config.py:74, :82)
    names = re.findall(r'_int_env\("((?:GIT_CLONE_TIMEOUT_SECONDS|MAX_SCAN_FILES))",\s*([\d_]+)\)', cfg)
    evidence("config-limits", defined_in_config_py=names, referenced_by=users)
    # On 334fd2b nothing imported config.py (CM-015). Since Section A1 the repository
    # helpers read their limits through get_settings(); behaviour is asserted elsewhere.
    assert names and users


def test_scan_has_a_file_count_cap(ws, monkeypatch):
    """CM-005 (fixed in A1; was xfail on 334fd2b: no file-count cap)."""
    monkeypatch.setenv("MAX_SCAN_FILES", "1000")
    repo = ws.repos / "many"
    repo.mkdir()
    n = 3000
    for i in range(n):
        (repo / f"f{i:04d}.md").write_text(f"x{i}\n", encoding="utf-8")
    with pytest.raises(file_service.RepoTooLarge) as exc:
        file_service.scan_repository(str(repo))
    evidence("file-count", created=n, error=str(exc.value))
    assert "1000" in str(exc.value)


def test_scan_has_a_total_size_cap(ws, client, monkeypatch):
    """CM-005 (fixed in A1; was xfail on 334fd2b: no total-size cap)."""
    monkeypatch.setenv("MAX_REPO_BYTES", "10000000")
    repo = ws.repos / "bulky"
    repo.mkdir()
    per_file = 240_000  # just under MAX_TEXT_FILE_BYTES (250 000)
    count = 60          # ~14.4 MB total
    line = ("y" * 99 + "\n").encode()
    for i in range(count):
        (repo / f"b{i:02d}.md").write_bytes(line * (per_file // len(line)))
    with pytest.raises(file_service.RepoTooLarge):
        file_service.scan_repository(str(repo))
    r = client.get("/scan-repo", params={"repo_name": "bulky"})
    evidence("total-size", status=r.status_code, body=r.text[:120], scan_repo_response_bytes=len(r.content))
    assert r.status_code == 413 and len(r.content) < 1000


def test_per_file_size_cap_exists(ws):
    repo = ws.repos / "onebig"
    repo.mkdir()
    (repo / "big.md").write_bytes(b"z" * 250_001)
    (repo / "edge.md").write_bytes(b"z" * 250_000)
    files = {f["file_name"]: f for f in file_service.scan_repository(str(repo))}
    evidence("per-file-cap", big_has_content="content" in files["big.md"],
             edge_has_content="content" in files["edge.md"], limit=file_service.MAX_TEXT_FILE_BYTES)
    assert "content" not in files["big.md"] and "content" in files["edge.md"]


def test_index_has_a_chunk_cap(ws, captured, monkeypatch):
    """CM-005 (fixed in A1; was xfail on 334fd2b: every chunk embedded): an over-limit repo
    is refused before any embedding call."""
    monkeypatch.setenv("MAX_SCAN_FILES", "100")
    repo = ws.repos / "chunky"
    repo.mkdir()
    for i in range(500):
        (repo / f"c{i:03d}.md").write_text(f"chunk {i}\n", encoding="utf-8")
    with pytest.raises(file_service.RepoTooLarge):
        repo_service.index_repository(os.path.join("repositories", "chunky"))
    evidence("index-chunks", embed_calls=len(captured.embedded))
    assert captured.embedded == []


def test_scan_depth_limit(ws, monkeypatch):
    monkeypatch.setenv("MAX_SCAN_DEPTH", "3")
    repo = ws.repos / "deep"
    d = repo
    for i in range(6):
        d = d / f"d{i}"
    d.mkdir(parents=True)
    (d / "deep.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "top.py").write_text("y = 1\n", encoding="utf-8")
    result = file_service.scan_repo(str(repo))
    evidence("depth", files=[f["file_name"] for f in result.files], skipped=result.skipped)
    assert [f["file_name"] for f in result.files] == ["top.py"]
    assert any(s["reason"] == "too deep" for s in result.skipped)


def test_non_utf8_and_oversized_files_are_reported(ws):
    repo = ws.repos / "mixed"
    repo.mkdir()
    (repo / "latin1.md").write_bytes("caf\xe9".encode("latin-1"))
    (repo / "big.md").write_bytes(b"z" * 250_001)
    reasons = {s["path"].split(os.sep)[-1]: s["reason"] for s in file_service.scan_repo(str(repo)).skipped}
    assert reasons == {"latin1.md": "not UTF-8", "big.md": "too large"}

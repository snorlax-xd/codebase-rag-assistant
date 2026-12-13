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


@pytest.mark.xfail(reason="CM-005 confirmed on 334fd2b: no file-count cap in scan_repository", strict=True)
def test_scan_has_a_file_count_cap(ws):
    repo = ws.repos / "many"
    repo.mkdir()
    n = 3000
    for i in range(n):
        (repo / f"f{i:04d}.md").write_text(f"x{i}\n", encoding="utf-8")
    files = file_service.scan_repository(str(repo))
    evidence("file-count", created=n, returned=len(files))
    assert len(files) < n


@pytest.mark.xfail(reason="CM-005 confirmed on 334fd2b: no total-size cap (per-file cap only)", strict=True)
def test_scan_has_a_total_size_cap(ws, client):
    repo = ws.repos / "bulky"
    repo.mkdir()
    per_file = 240_000  # just under MAX_TEXT_FILE_BYTES (250 000)
    count = 60          # ~14.4 MB total
    line = ("y" * 99 + "\n").encode()
    for i in range(count):
        (repo / f"b{i:02d}.md").write_bytes(line * (per_file // len(line)))
    files = file_service.scan_repository(str(repo))
    total_read = sum(len(f.get("content", "")) for f in files)
    r = client.get("/scan-repo", params={"repo_name": "bulky"})
    evidence("total-size", files=len(files), bytes_read=total_read, scan_repo_response_bytes=len(r.content))
    assert total_read < 10_000_000


def test_per_file_size_cap_exists(ws):
    repo = ws.repos / "onebig"
    repo.mkdir()
    (repo / "big.md").write_bytes(b"z" * 250_001)
    (repo / "edge.md").write_bytes(b"z" * 250_000)
    files = {f["file_name"]: f for f in file_service.scan_repository(str(repo))}
    evidence("per-file-cap", big_has_content="content" in files["big.md"],
             edge_has_content="content" in files["edge.md"], limit=file_service.MAX_TEXT_FILE_BYTES)
    assert "content" not in files["big.md"] and "content" in files["edge.md"]


@pytest.mark.xfail(reason="CM-005 confirmed on 334fd2b: index_repository embeds every chunk, no cap", strict=True)
def test_index_has_a_chunk_cap(ws, captured):
    repo = ws.repos / "chunky"
    repo.mkdir()
    for i in range(500):
        (repo / f"c{i:03d}.md").write_text(f"chunk {i}\n", encoding="utf-8")
    result = repo_service.index_repository(os.path.join("repositories", "chunky"))
    evidence("index-chunks", result=result, embed_calls=len(captured.embedded))
    assert len(captured.embedded) < 500

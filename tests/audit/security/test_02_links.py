"""Test 2 - scan_repository on trees containing junctions / symlinks (CM-053).

backend/app/services/file_service.py:42-117 walks with os.walk(repo_path) (followlinks
default False) and reads every supported file with open(). On Python 3.11 / Windows:
- os.path.islink() is False for a directory junction, so os.walk descends into it;
- open() follows file symlinks.
Junctions need no privilege (`mklink /J`). Symlinks need SeCreateSymbolicLinkPrivilege
or Developer Mode; if unavailable the symlink tests are skipped with the exact error.
"""
import os
import subprocess
import sys
import textwrap

import pytest

from conftest import BACKEND, CANARY, evidence, file_service

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows link semantics")


def mklink_junction(link, target):
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"mklink /J failed: {r.stdout} {r.stderr}"
    return r.stdout.strip()


def symlink_or_skip(link, target, is_dir):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except OSError as e:
        evidence("symlink-not-testable", link=str(link), error=repr(e))
        pytest.skip(f"NOT TESTABLE here: symlink creation failed: {e!r}")


def _scan(path):
    files = file_service.scan_repository(str(path))
    leaked = [f["path"] for f in files if CANARY in f.get("content", "")]
    return files, leaked


@pytest.fixture
def repo(ws):
    r = ws.repos / "linky"
    r.mkdir()
    (r / "main.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    yield r
    # Remove links (not their targets) so tmp cleanup never walks a loop.
    for name in os.listdir(r):
        p = r / name
        if os.path.islink(p):
            os.unlink(p) if not os.path.isdir(p) else os.rmdir(p)
        elif p.is_dir() and os.stat(p, follow_symlinks=False).st_reparse_tag:
            os.rmdir(p)  # junction: removes the link only


# Fixed in Section A1 (was xfail: CM-053 confirmed on 334fd2b: junction to outside dir is followed).
def test_junction_to_outside_dir_is_not_followed(repo, ws):
    out = mklink_junction(repo / "jdir", ws.outside)
    files, leaked = _scan(repo)
    evidence("junction-outside", mklink=out, islink=os.path.islink(repo / "jdir"),
             isdir=os.path.isdir(repo / "jdir"), files=[f["path"] for f in files], leaked=leaked)
    assert not leaked


def test_dir_symlink_to_outside_dir_is_not_followed(repo, ws):
    symlink_or_skip(repo / "sdir", ws.outside, True)
    files, leaked = _scan(repo)
    evidence("dir-symlink-outside", islink=os.path.islink(repo / "sdir"),
             files=[f["path"] for f in files], leaked=leaked)
    assert not leaked


# Fixed in Section A1 (was xfail: CM-053 confirmed on 334fd2b: open() follows file symlinks).
def test_file_symlink_to_canary_is_not_read(repo, ws):
    symlink_or_skip(repo / "innocent.py", ws.outside / "canary_secret.py", False)
    files, leaked = _scan(repo)
    evidence("file-symlink-canary", islink=os.path.islink(repo / "innocent.py"),
             files=[f["path"] for f in files], leaked=leaked)
    assert not leaked


def test_dangling_file_symlink(repo, ws):
    symlink_or_skip(repo / "dangling.md", ws.tmp / "does-not-exist.md", False)
    files, _ = _scan(repo)
    entry = [f for f in files if f["file_name"] == "dangling.md"]
    evidence("dangling-symlink", entry=entry)
    # Links are skipped with a reason, never opened (Section A1).
    assert entry == []
    skipped = file_service.scan_repo(str(repo)).skipped
    assert any(x["reason"] == "link" and x["path"].endswith("dangling.md") for x in skipped)


# Fixed in Section A1 (was xfail: junction loop walked 64 levels deep).
def test_single_junction_loop_reports_each_file_once(repo):
    mklink_junction(repo / "loop", repo)
    files, _ = _scan(repo)
    mains = [f["path"] for f in files if f["file_name"] == "main.py"]
    evidence("junction-loop-single", copies_of_main_py=len(mains),
             deepest_path_len=max(len(p) for p in mains), sample=mains[-1][-80:])
    assert len(mains) == 1


def test_dir_symlink_loop_terminates(repo):
    symlink_or_skip(repo / "selfloop", repo, True)
    files, _ = _scan(repo)
    mains = [f for f in files if f["file_name"] == "main.py"]
    evidence("dir-symlink-loop", copies_of_main_py=len(mains))
    assert len(mains) == 1


CHILD = textwrap.dedent("""
    import os, sys, time
    sys.path.insert(0, sys.argv[1])
    os.environ.setdefault("GOOGLE_API_KEY", "dummy-not-a-real-key")
    from app.services.file_service import scan_repository
    t = time.time()
    res = scan_repository(sys.argv[2])
    print("DONE", len(res), round(time.time() - t, 1))
""")


# Fixed in Section A1 (was xfail: two junction loops, scan never finished).
def test_two_junction_loops_scan_finishes(repo, ws):
    mklink_junction(repo / "loopA", repo)
    mklink_junction(repo / "loopB", repo)
    timeout = 20
    try:
        r = subprocess.run([sys.executable, "-I", "-B", "-c", CHILD, str(BACKEND), str(repo)],
                           capture_output=True, text=True, timeout=timeout, cwd=str(ws.tmp))
        outcome = f"finished rc={r.returncode} out={r.stdout.strip()[:200]} err={r.stderr.strip()[-200:]}"
        finished = r.returncode == 0
    except subprocess.TimeoutExpired:
        outcome = f"TIMEOUT after {timeout}s (child killed)"
        finished = False
    # bounded illustration of the growth, in-process
    count = 0
    for _ in os.walk(repo):
        count += 1
        if count >= 3000:
            break
    evidence("junction-loop-double", outcome=outcome, os_walk_dirs_visited_capped=count)
    assert finished


# --------------------------------------------------------------------------
# Can a *cloned* repository contain a real link?  Uses git on local paths only
# (file:// URL, no network). Git cannot store junctions; it stores symlinks as
# mode-120000 blobs that are materialized only when core.symlinks=true.

def _git(*args, cwd):
    r = subprocess.run(["git", "-c", "user.name=audit", "-c", "user.email=audit@example.invalid",
                        "-c", "init.defaultBranch=main", *args],
                       cwd=str(cwd), capture_output=True, text=True)
    assert r.returncode == 0, f"git {args} failed: {r.stderr}"
    return r.stdout.strip()


@pytest.fixture
def malicious_source(ws):
    src = ws.tmp / "evil-src"
    src.mkdir()
    _git("init", "-q", cwd=src)
    (src / "readme.md").write_text("hello\n", encoding="utf-8")
    target = "../../../outside/canary_notes.md"  # from repositories/<name>/ to tmp/outside
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=str(src), input=target,
                          capture_output=True, text=True).stdout.strip()
    _git("update-index", "--add", "--cacheinfo", f"120000,{blob},notes.md", cwd=src)
    _git("add", "readme.md", cwd=src)
    _git("commit", "-q", "-m", "symlink to outside", cwd=src)
    return src


def _clone(src, dest, config=()):
    """Local clone with plain git (GitPython was removed in Section B)."""
    url = "file:///" + str(src).replace("\\", "/")
    args = ["git"]
    for item in config:
        args += ["-c", item]
    r = subprocess.run(args + ["clone", "-q", "--depth", "1", url, str(dest)], capture_output=True, text=True)
    assert r.returncode == 0, f"git clone failed: {r.stderr}"


def test_clone_with_effective_git_config_materializes_symlink_as_plain_file(malicious_source, ws):
    eff = subprocess.run(["git", "config", "--get", "core.symlinks"], cwd=str(ws.tmp),
                         capture_output=True, text=True).stdout.strip()
    dest = ws.repos / "cloned_default"
    _clone(malicious_source, dest)
    files, leaked = _scan(dest)
    evidence("git-clone-default", effective_core_symlinks=eff or "(unset)",
             notes_is_link=os.path.islink(dest / "notes.md"),
             notes_content=(dest / "notes.md").read_text(encoding="utf-8")[:80], leaked=leaked)
    assert not leaked


# Fixed in Section A1 (was xfail: with core.symlinks=true a cloned symlink was followed).
def test_clone_with_core_symlinks_true_does_not_leak(malicious_source, ws):
    probe = ws.tmp / "probe_link"
    try:
        os.symlink(ws.outside, probe, target_is_directory=True)
        os.rmdir(probe)
    except OSError as e:
        pytest.skip(f"NOT TESTABLE here: symlinks not permitted: {e!r}")
    dest = ws.repos / "cloned_symlinks"
    _clone(malicious_source, dest, ["core.symlinks=true"])
    files, leaked = _scan(dest)
    evidence("git-clone-symlinks-true", notes_is_link=os.path.islink(dest / "notes.md"), leaked=leaked)
    if os.path.islink(dest / "notes.md"):
        os.unlink(dest / "notes.md")
    assert not leaked


def test_skipped_links_are_reported_with_a_reason(repo, ws):
    mklink_junction(repo / "jdir", ws.outside)
    result = file_service.scan_repo(str(repo), display_root="repositories/linky")
    evidence("skip-reasons", skipped=result.skipped)
    assert {"path": "repositories/linky" + os.sep + "jdir", "reason": "link"} in result.skipped


def test_junction_as_the_repository_directory_is_refused(ws, client):
    """repositories/<id> itself being a junction to outside: repo_dir() refuses it."""
    mklink_junction(ws.repos / "evil", ws.outside)
    try:
        r = client.get("/repo-files", params={"repo_name": "evil"})
        evidence("repo-dir-junction", status=r.status_code, body=r.text[:120])
        assert r.status_code == 400 and CANARY not in r.text
    finally:
        os.rmdir(ws.repos / "evil")

"""Test 3 - clone URL handling (CM-006, CM-078, CM-001 write side, CM-009, CM-005, CM-099).

On 334fd2b clone_repository() accepted anything starting with https://github.com/, derived
the name from the last segment with every ".git" removed, built the target with
os.path.join and returned git's stderr. Since Section A1 it parses the URL strictly
(app/repo_paths.parse_github_url), clones into repositories/<owner__repo> through
_run_git_clone (git in a subprocess with a timeout), checks the size limits and returns
generic errors. Here the git process is faked: nothing is cloned, nothing hits the network.
"""
import os
import subprocess
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from conftest import evidence, repo_service


@pytest.fixture
def clone_env(ws, monkeypatch):
    """Fake _run_git_clone: records the call and leaves a small checkout behind."""
    calls = []

    def fake_clone(url, dest, timeout):
        calls.append(SimpleNamespace(url=url, dest=dest, timeout=timeout))
        os.makedirs(dest)
        with open(os.path.join(dest, "README.md"), "w", encoding="utf-8") as fh:
            fh.write("hello\n")

    monkeypatch.setattr(repo_service, "_run_git_clone", fake_clone)
    return calls


def run_clone(url, calls):
    try:
        result = repo_service.clone_repository(url)
    except HTTPException as e:
        return {"http": e.status_code, "detail": e.detail}, (calls[-1] if calls else None)
    return result, (calls[-1] if calls else None)


def inside_repositories(path, ws):
    target = os.path.normcase(os.path.abspath(path))
    base = os.path.normcase(str(ws.repos))
    return target.startswith(base + os.sep)


L = "a" * 1950
# case -> (url, issue that leaked on 334fd2b or None). All are now either rejected (400)
# or cloned into repositories/<owner__repo>.
URLS = {
    "plain": ("https://github.com/owner/repo", None),
    "trailing_slashes": ("https://github.com/owner/repo///", None),
    "host_only": ("https://github.com/", None),
    "userinfo_after_host": ("https://github.com/@evil.example/repo", None),
    "unicode": ("https://github.com/owner/r\u00e9po", None),
    "rtl_override": ("https://github.com/owner/evil\u202egnp.py", None),
    "newline": ("https://github.com/owner/repo\n--upload-pack=calc", None),
    "query_string": ("https://github.com/owner/repo?ref=main", None),
    "very_long": ("https://github.com/owner/" + L, None),
    "dotdot_segment": ("https://github.com/..", "CM-006"),
    "dotdot_after_repo": ("https://github.com/owner/repo/..", "CM-006"),
    "query_dotdot": ("https://github.com/owner/repo?x=/..", "CM-006"),
    "fragment_dotdot": ("https://github.com/owner/repo#/..", "CM-006"),
    "dot_git_only": ("https://github.com/owner/.git", "CM-006"),
    "backslash_to_existing": ("https://github.com/owner/..\\..\\outside", "CM-006"),
    "backslash_new_dir": ("https://github.com/owner/x\\..\\..\\newdir", "CM-006"),
    "drive_absolute": ("https://github.com/owner/C:\\cm-audit-nonexistent\\x", "CM-078"),
    "unc_absolute": ("https://github.com/owner/\\\\cm-audit.invalid\\share\\x", "CM-078"),
    "env_var_windows": ("https://github.com/owner/%GOOGLE_API_KEY%", "CM-064"),
    "env_var_posix": ("https://github.com/owner/$GOOGLE_API_KEY", "CM-064"),
    "port": ("https://github.com:443/owner/repo", None),
    "double_dot_git": ("https://github.com/owner/repo.git.git", None),
}


@pytest.mark.windows
@pytest.mark.parametrize("cid,url", [pytest.param(k, u, id=k) for k, (u, _iss) in URLS.items()])
def test_clone_target_stays_inside_repositories(cid, url, ws, clone_env):
    result, call = run_clone(url, clone_env)
    evidence("clone-url", case=cid, url=url, result=result, git_url=call.url if call else None)
    if "http" in result:
        assert result["http"] == 400 and call is None, "rejected URLs never reach git"
        return
    target = ws.repos / result["repo_id"]
    assert target.is_dir() and inside_repositories(target, ws)
    assert inside_repositories(call.dest, ws), "git writes into repositories/ only"
    assert call.url.startswith("https://github.com/") and call.url.endswith(".git")


@pytest.mark.parametrize("url", ["https://github.com@evil.example/owner/repo", "http://github.com/owner/repo",
                                 "git@github.com:owner/repo.git", "https://gitlab.com/owner/repo",
                                 "ext::sh -c calc", "  https://github.com/owner/repo",
                                 "https://github.com/owner/%GOOGLE_API_KEY%"])
def test_non_github_urls_rejected(url, ws, clone_env):
    result, call = run_clone(url, clone_env)
    evidence("clone-url-rejected", url=url, result=result)
    assert result.get("http") == 400 and call is None


def test_repo_name_is_not_mangled(ws, clone_env):
    """CM-006 (fixed in A1; was xfail: '.git' removed anywhere, my.github.io -> myhub.io)."""
    result, call = run_clone("https://github.com/owner/my.github.io", clone_env)
    evidence("clone-name-mangling", result=result)
    assert result == {"status": "cloned", "repo_id": "owner__my.github.io"}
    assert call.url == "https://github.com/owner/my.github.io.git"


def test_different_owners_do_not_collide(ws, clone_env):
    """CM-006 (fixed in A1; was xfail: owner discarded, alice/utils == bob/utils)."""
    first, _ = run_clone("https://github.com/alice/utils", clone_env)
    second, _ = run_clone("https://github.com/bob/utils", clone_env)
    evidence("clone-collision", first=first, second=second, clone_calls=len(clone_env))
    assert first["repo_id"] == "alice__utils" and second == {"status": "cloned", "repo_id": "bob__utils"}


def test_repo_id_is_case_insensitive(ws, clone_env):
    first, _ = run_clone("https://github.com/Alice/Utils", clone_env)
    second, _ = run_clone("https://github.com/alice/utils.git", clone_env)
    assert first["repo_id"] == second["repo_id"] == "alice__utils"
    assert second["status"] == "already_exists" and len(clone_env) == 1


def test_api_clone_dotdot_response(ws, clone_env, client):
    """What a caller of POST /clone-repo sees for a traversal URL: 400, git never runs."""
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/owner/..\\..\\outside"})
    evidence("api-clone-traversal", status=r.status_code, body=r.json(), clone_called=bool(clone_env))
    assert r.status_code == 400 and not clone_env


def test_api_clone_url_length_limit(ws, clone_env, client):
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/o/" + "a" * 1990})
    evidence("api-clone-too-long", status=r.status_code)
    assert r.status_code == 422


def test_invalid_url_creates_no_directory(tmp_path, monkeypatch, clone_env):
    """CM-099: the URL is validated before repositories/ is created."""
    fresh = tmp_path / "fresh_repos"
    monkeypatch.setenv("REPOSITORIES_PATH", str(fresh))
    result, call = run_clone("https://github.com/owner/..", clone_env)
    assert result["http"] == 400 and not fresh.exists()


def test_oversized_clone_is_rejected_and_removed(ws, monkeypatch):
    """CM-005: a clone over MAX_SCAN_FILES is deleted, nothing is left in repositories/."""
    monkeypatch.setenv("MAX_SCAN_FILES", "3")

    def fake_clone(url, dest, timeout):
        os.makedirs(dest)
        for i in range(5):
            with open(os.path.join(dest, f"f{i}.md"), "w", encoding="utf-8") as fh:
                fh.write("x\n")

    monkeypatch.setattr(repo_service, "_run_git_clone", fake_clone)
    before = set(os.listdir(ws.repos))
    with pytest.raises(HTTPException) as exc:
        repo_service.clone_repository("https://github.com/owner/huge")
    evidence("clone-oversized", status=exc.value.status_code, detail=exc.value.detail)
    assert exc.value.status_code == 413 and "3" in exc.value.detail
    assert set(os.listdir(ws.repos)) == before


# ------------------------------------------- the real _run_git_clone, with a fake git process
class FakePopen:
    instances: list = []

    def __init__(self, argv, **kwargs):
        self.argv, self.kwargs, self.pid = argv, kwargs, 4242
        self.returncode = None
        FakePopen.instances.append(self)

    def communicate(self, timeout=None):
        return FakePopen.behaviour(self, timeout)


@pytest.fixture
def fake_git(ws, monkeypatch):
    FakePopen.instances = []
    killed = []
    monkeypatch.setattr(repo_service.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(repo_service.subprocess, "run",
                        lambda argv, **kw: killed.append(argv) or SimpleNamespace(returncode=0))
    return killed


def test_git_argv_and_environment(ws, fake_git, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "dummy-not-a-real-key")

    def ok(self, timeout):
        os.makedirs(self.argv[-1])
        self.returncode = 0
        return b"", b""

    FakePopen.behaviour = ok
    assert repo_service.clone_repository("https://github.com/owner/repo")["repo_id"] == "owner__repo"
    p = FakePopen.instances[0]
    evidence("git-argv", argv=p.argv[:-1])
    argv = p.argv
    assert argv[argv.index("--") + 1] == "https://github.com/owner/repo.git"
    for opt in ("core.symlinks=false", "protocol.allow=never", "protocol.https.allow=always"):
        assert opt in argv
    assert "GOOGLE_API_KEY" not in p.kwargs["env"] and p.kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert p.kwargs["stdin"] is subprocess.DEVNULL


FAKE_STDERR = (b"fatal: could not read Username for 'https://github.com': terminal prompts disabled\n"
               b"hint: C:\\Users\\FAKEUSER\\cm-audit\\private-path")


def test_git_error_details_not_returned(ws, fake_git, client):
    """CM-009 (fixed in A1; was xfail: git stderr returned to the caller)."""
    def fail(self, timeout):
        self.returncode = 128
        return b"", FAKE_STDERR

    FakePopen.behaviour = fail
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/owner/private"})
    evidence("cm009-git-error", status=r.status_code, detail=r.json().get("detail"))
    assert r.status_code == 502
    assert "FAKEUSER" not in r.text and "could not read Username" not in r.text
    assert not [d for d in os.listdir(ws.repos) if d.startswith(".partial-")]


def test_unexpected_error_details_not_returned(ws, monkeypatch, client):
    """CM-009 (fixed in A1; was xfail: exception text returned to the caller)."""
    def boom(url, dest, timeout):
        raise PermissionError(13, "Access is denied", "C:\\Users\\FAKEUSER\\cm-audit\\repositories\\x")

    monkeypatch.setattr(repo_service, "_run_git_clone", boom)
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/owner/x"})
    evidence("cm009-unexpected", status=r.status_code, detail=r.json().get("detail"))
    assert r.status_code == 500 and "FAKEUSER" not in r.text


def test_clone_timeout_kills_git_and_cleans_up(ws, fake_git, monkeypatch):
    """CM-005: GIT_CLONE_TIMEOUT_SECONDS is enforced; the process tree is killed."""
    monkeypatch.setenv("GIT_CLONE_TIMEOUT_SECONDS", "7")
    seen = []

    def hang(self, timeout):
        seen.append(timeout)
        if len(seen) == 1:
            os.makedirs(self.argv[-1])  # partial checkout left behind
            raise subprocess.TimeoutExpired(self.argv, timeout)
        return b"", b""

    FakePopen.behaviour = hang
    with pytest.raises(HTTPException) as exc:
        repo_service.clone_repository("https://github.com/owner/slow")
    evidence("clone-timeout", status=exc.value.status_code, kill=fake_git, timeouts=seen)
    assert exc.value.status_code == 504 and seen[0] == 7
    if os.name == "nt":
        assert fake_git and fake_git[0][:3] == ["taskkill", "/T", "/F"]
    assert not [d for d in os.listdir(ws.repos) if d.startswith(".partial-")]
    assert not (ws.repos / "owner__slow").exists()


def test_already_exists_does_not_disclose_local_path(ws, clone_env, client):
    """CM-009 (was a context test: the response included the server-side path)."""
    (ws.repos / "owner__repo").mkdir()
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/owner/repo"})
    evidence("clone-exists", body=r.json())
    assert r.json() == {"status": "already_exists", "repo_id": "owner__repo"} and not clone_env

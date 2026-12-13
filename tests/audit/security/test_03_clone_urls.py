"""Test 3 - clone URL handling (CM-006, CM-001 write side, CM-009). Repo.clone_from is mocked: no clone.

backend/app/services/repo_service.py:19-77 (clone_repository):
    if not repo_url.startswith("https://github.com/"): 400
    repo_name = repo_url.rstrip("/").split("/")[-1].replace(".git", "")
    local_path = os.path.join("repositories", repo_name)
    if os.path.exists(local_path): return already_exists
    Repo.clone_from(repo_url, local_path, depth=1)
os.path.exists is guarded: only paths inside the test's tmp dir are really checked, so
absolute / UNC targets are never touched on disk or on the network.
"""
import os
from unittest import mock

import pytest
from fastapi import HTTPException
from git.exc import GitCommandError

from conftest import evidence, repo_service

_real_exists = os.path.exists


@pytest.fixture
def clone_env(ws, monkeypatch):
    fake_repo = mock.MagicMock(name="Repo")
    monkeypatch.setattr(repo_service, "Repo", fake_repo)
    probed = []
    tmp = os.path.normcase(str(ws.tmp))

    def guarded_exists(p):
        ap = os.path.normcase(os.path.abspath(p))
        if ap.startswith(tmp):
            return _real_exists(p)
        probed.append(p)
        return False

    monkeypatch.setattr(repo_service.os.path, "exists", guarded_exists)
    return fake_repo, probed


def run_clone(url, fake_repo):
    try:
        result = repo_service.clone_repository(url)
        status = result["status"]
    except HTTPException as e:
        return {"http": e.status_code, "detail": e.detail}, None, None
    call = fake_repo.clone_from.call_args
    return result, call, status


def inside_repositories(path, ws):
    target = os.path.normcase(os.path.abspath(path))
    base = os.path.normcase(str(ws.repos))
    return target.startswith(base + os.sep)


L = "a" * 1950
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
    "drive_absolute": ("https://github.com/owner/C:\\cm-audit-nonexistent\\x", "CM-006"),
    "unc_absolute": ("https://github.com/owner/\\\\cm-audit.invalid\\share\\x", "CM-006"),
}


@pytest.mark.windows
@pytest.mark.parametrize(
    "cid,url",
    [pytest.param(k, u, id=k, marks=[pytest.mark.xfail(reason=f"{iss} confirmed on 334fd2b: clone target "
                                                            "outside repositories/", strict=True)] if iss else [])
     for k, (u, iss) in URLS.items()],
)
def test_clone_target_stays_inside_repositories(cid, url, ws, clone_env):
    fake_repo, probed = clone_env
    result, call, status = run_clone(url, fake_repo)
    path = result.get("path") if isinstance(result, dict) else None
    evidence("clone-url", case=cid, url=url, result=result,
             clone_from_args=(call.args, call.kwargs) if call else None,
             resolved=os.path.abspath(path) if path else None, probed_outside_tmp=probed)
    if "http" in result:
        return  # rejected: secure
    assert inside_repositories(path, ws), f"clone target {path!r} is not a subfolder of repositories/"


@pytest.mark.parametrize("url", ["https://github.com@evil.example/owner/repo", "http://github.com/owner/repo",
                                 "git@github.com:owner/repo.git", "https://gitlab.com/owner/repo",
                                 "ext::sh -c calc", "  https://github.com/owner/repo"])
def test_non_github_urls_rejected(url, ws, clone_env):
    result, call, _ = run_clone(url, clone_env[0])
    evidence("clone-url-rejected", url=url, result=result)
    assert result.get("http") == 400 and call is None


@pytest.mark.xfail(reason="CM-006 confirmed on 334fd2b: '.git' removed anywhere (my.github.io -> myhub.io)", strict=True)
def test_repo_name_is_not_mangled(ws, clone_env):
    result, call, _ = run_clone("https://github.com/owner/my.github.io", clone_env[0])
    evidence("clone-name-mangling", result=result)
    assert os.path.basename(result["path"]) in ("my.github.io", "owner__my.github.io")


@pytest.mark.xfail(reason="CM-006 confirmed on 334fd2b: owner discarded, alice/utils == bob/utils", strict=True)
def test_different_owners_do_not_collide(ws, clone_env):
    fake_repo, _ = clone_env
    first, _, _ = run_clone("https://github.com/alice/utils", fake_repo)
    os.makedirs(first["path"])  # what a successful clone leaves behind
    second, _, _ = run_clone("https://github.com/bob/utils", fake_repo)
    evidence("clone-collision", first=first, second=second, clone_calls=fake_repo.clone_from.call_count)
    assert second["status"] == "cloned" and second["path"] != first["path"]


def test_api_clone_dotdot_response(ws, clone_env, client):
    """What a caller of POST /clone-repo actually sees for a traversal URL."""
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/owner/..\\..\\outside"})
    evidence("api-clone-traversal", status=r.status_code, body=r.json(),
             clone_called=clone_env[0].clone_from.called)
    assert r.status_code in (200, 400)


def test_api_clone_url_length_limit(ws, clone_env, client):
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/o/" + "a" * 1990})
    evidence("api-clone-too-long", status=r.status_code)
    assert r.status_code == 422


# ----------------------------------------------------------------- CM-009
FAKE_STDERR = ("fatal: could not read Username for 'https://github.com': terminal prompts disabled\n"
               "hint: C:\\Users\\FAKEUSER\\cm-audit\\private-path")


@pytest.mark.xfail(reason="CM-009 confirmed on 334fd2b: git stderr returned to the caller", strict=True)
def test_git_error_details_not_returned(ws, clone_env, client, capsys):
    clone_env[0].clone_from.side_effect = GitCommandError(
        ["git", "clone", "-v", "--depth=1", "--", "https://github.com/owner/private", "repositories\\private"],
        128, stderr=FAKE_STDERR)
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/owner/private"})
    out = capsys.readouterr().out
    evidence("cm009-gitcommanderror", status=r.status_code, detail=r.json().get("detail"),
             stdout_logged_command="COMMAND:" in out, stdout_excerpt=out.strip().splitlines()[:6])
    assert "FAKEUSER" not in r.text and "could not read Username" not in r.text


@pytest.mark.xfail(reason="CM-009 confirmed on 334fd2b: exception text returned to the caller", strict=True)
def test_unexpected_error_details_not_returned(ws, clone_env, client):
    clone_env[0].clone_from.side_effect = PermissionError(
        13, "Access is denied", "C:\\Users\\FAKEUSER\\cm-audit\\repositories\\x")
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/owner/x"})
    evidence("cm009-unexpected", status=r.status_code, detail=r.json().get("detail"))
    assert "FAKEUSER" not in r.text


def test_already_exists_discloses_local_path(ws, clone_env, client):
    """Context for CM-009: the success/exists responses include the server-side path."""
    (ws.repos / "repo").mkdir()
    r = client.post("/clone-repo", params={"repo_url": "https://github.com/owner/repo"})
    evidence("clone-exists-path", body=r.json())
    assert r.json()["path"] == os.path.join("repositories", "repo")

"""Test 6 - GitPython advisories and the app's clone call (CM-064).

On 334fd2b the app called Repo.clone_from(repo_url, local_path, depth=1), so GitPython's
URL handling (GHSA-rwj8: %VAR% / $VAR expansion into git's argv) was reachable. Since
Section A1 the app no longer uses GitPython to clone: the URL is parsed strictly
(repo_paths.parse_github_url) and git runs in a subprocess with a fixed argv. These tests
capture that argv at subprocess.Popen (nothing runs). The library-level tests at the end
still exercise GitPython itself and stay xfail until Section B (CM-064) upgrades or removes it.
Per-advisory reachability analysis is in audit/06_SEC_REPO_HANDLING.md section 7.
"""
import git
import pytest

from conftest import evidence, repo_service


class Captured(Exception):
    pass


@pytest.fixture
def capture_git_argv(ws, monkeypatch):
    seen = []

    def fake_popen(argv, **kwargs):
        seen.append(list(argv))
        raise Captured("git not executed (audit stub)")

    monkeypatch.setattr(repo_service.subprocess, "Popen", fake_popen)
    return seen


def _clone_argv(url, seen):
    try:
        repo_service.clone_repository(url)
    except Captured:
        outcome = "git started"
    except Exception as e:  # HTTPException for rejected URLs
        outcome = getattr(e, "detail", repr(e))
    else:
        outcome = "returned"
    clone_cmds = [c for c in seen if "clone" in c]
    return (clone_cmds[-1] if clone_cmds else None), outcome


@pytest.mark.parametrize("token", ["%CM_AUDIT_FAKE_ENV%", "$CM_AUDIT_FAKE_ENV", "${CM_AUDIT_FAKE_ENV}"])
def test_clone_url_env_vars_not_expanded(token, capture_git_argv, monkeypatch):
    """GHSA-rwj8 (fixed for the app in A1; was xfail: expanded by Git.polish_url)."""
    monkeypatch.setenv("CM_AUDIT_FAKE_ENV", "FAKE-ENV-SECRET-123")
    argv, outcome = _clone_argv(f"https://github.com/{token}/repo", capture_git_argv)
    evidence("clone-expandvars", token=token, git_argv=argv, app_outcome=outcome)
    assert argv is None, "a URL with an environment-variable token never reaches git"


def test_api_key_env_var_never_reaches_git_argv(capture_git_argv):
    """Was a context test on 334fd2b showing the backend key inside git's argv."""
    argv, outcome = _clone_argv("https://github.com/%GOOGLE_API_KEY%/repo", capture_git_argv)
    evidence("clone-expandvars-apikey", git_argv=argv, app_outcome=outcome)
    assert argv is None


def test_url_is_passed_after_double_dash_and_no_caller_options(capture_git_argv):
    argv, outcome = _clone_argv("https://github.com/owner/repo --upload-pack=calc", capture_git_argv)
    assert argv is None, "URLs with spaces are rejected"
    argv, _ = _clone_argv("https://github.com/owner/repo", capture_git_argv)
    evidence("clone-argv-shape", git_argv=argv[:-1])
    i = argv.index("--")
    assert argv[i + 1] == "https://github.com/owner/repo.git"
    assert not any(a.startswith(("--upload-pack", "-u", "--config", "--template", "--separate-git-dir"))
                   for a in argv[:i])


def test_backslash_urls_are_rejected(capture_git_argv):
    argv, outcome = _clone_argv("https://github.com/owner/x\\..\\..\\newdir", capture_git_argv)
    evidence("clone-backslash", git_argv=argv, app_outcome=outcome)
    assert argv is None


@pytest.mark.xfail(reason="CM-064 confirmed: GitPython 3.1.50 < 3.2.1 (minimum version fixing all "
                          "33 GHSA advisories listed by OSV on 2026-12-13)", strict=True)
def test_gitpython_version_has_no_known_advisories():
    from packaging.version import Version
    evidence("gitpython-version", installed=git.__version__, minimum_fixed="3.2.1")
    assert Version(git.__version__) >= Version("3.2.1")


# GHSA-239g-whfq-7xj9: Repo.__init__ (called at the end of _clone) can pick tracked
# root files (HEAD, objects/, refs/) as the git dir. Real local clone, file:// only.
@pytest.mark.xfail(reason="CM-064 / GHSA-239g-whfq-7xj9 reachable on 334fd2b: clone_from's Repo() adopts the "
                          "working tree as git_dir (code-exec sink - hooks - not used by the app)", strict=True)
def test_cloned_repo_git_dir_is_the_real_dot_git(ws):
    import subprocess
    from git import Repo

    src = ws.tmp / "impersonator"
    src.mkdir()
    g = ["git", "-c", "user.name=audit", "-c", "user.email=audit@example.invalid", "-c", "init.defaultBranch=main"]
    subprocess.run(g + ["init", "-q"], cwd=src, check=True)
    (src / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    for d in ("objects", "refs"):
        (src / d).mkdir()
        (src / d / "keep").write_text("x\n", encoding="utf-8")
    (src / "readme.md").write_text("hi\n", encoding="utf-8")
    subprocess.run(g + ["add", "-A"], cwd=src, check=True)
    subprocess.run(g + ["commit", "-q", "-m", "fake git dir at root"], cwd=src, check=True)
    dest = ws.repos / "impersonated"
    outcome = "ok"
    try:
        repo = Repo.clone_from("file:///" + str(src).replace("\\", "/"), str(dest), depth=1)
        git_dir = repo.git_dir
    except Exception as e:  # what the app would turn into a 500
        outcome, git_dir = f"{type(e).__name__}: {str(e)[:160]}", None
    evidence("gitpython-gitdir-impersonation", outcome=outcome, git_dir=git_dir,
             expected=str(dest / ".git"))
    assert git_dir is not None and git_dir.endswith(".git")

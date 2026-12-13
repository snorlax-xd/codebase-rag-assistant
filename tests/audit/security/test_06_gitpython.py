"""Test 6 - GitPython advisories and the app's clone call (CM-064).

On 334fd2b the app called Repo.clone_from(repo_url, local_path, depth=1), so GitPython's
URL handling (GHSA-rwj8: %VAR% / $VAR expansion into git's argv) was reachable. Since
Section A1 the app no longer uses GitPython to clone: the URL is parsed strictly
(repo_paths.parse_github_url) and git runs in a subprocess with a fixed argv. These tests
capture that argv at subprocess.Popen (nothing runs). The library-level tests at the end
were removed with GitPython in Section B (CM-064).
Per-advisory reachability analysis is in audit/06_SEC_REPO_HANDLING.md section 7.
"""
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


def test_gitpython_is_not_a_dependency():
    """CM-064 (Section B, user decision 2026-12-13): the app clones with a git subprocess
    (Section A1), so GitPython was removed instead of upgraded; none of its 30+ advisories
    can apply. The two library-level xfail tests that exercised GitPython 3.1.50 went with it."""
    import importlib.util
    from conftest import BACKEND
    requirements = (BACKEND / "requirements.txt").read_text(encoding="utf-8").lower()
    assert "gitpython" not in requirements
    assert importlib.util.find_spec("git") is None
    app_sources = "".join(p.read_text(encoding="utf-8") for p in (BACKEND / "app").rglob("*.py"))
    assert "from git " not in app_sources and "import git" not in app_sources

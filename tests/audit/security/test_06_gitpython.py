"""Test 6 - GitPython 3.1.50 advisories reachable through the app's clone call (CM-064).

The app calls Repo.clone_from(repo_url, local_path, depth=1) (repo_service.py:48-52).
Here the *real* GitPython code runs; only git.cmd.Git.execute (the process launch) is
replaced by a stub that records the argv and raises. No git process, no network.
Per-advisory reachability analysis is in audit/06_SEC_REPO_HANDLING.md section 6.
"""
import git
import pytest

from conftest import evidence, repo_service


class Captured(Exception):
    pass


@pytest.fixture
def capture_git_argv(ws, monkeypatch):
    seen = []

    def fake_execute(self, command, *args, **kwargs):
        seen.append(list(command))
        raise Captured("git not executed (audit stub)")

    monkeypatch.setattr(git.cmd.Git, "execute", fake_execute)
    return seen


def _clone_argv(url, seen):
    try:
        repo_service.clone_repository(url)
    except Exception as e:  # clone_repository wraps everything in HTTPException
        outcome = getattr(e, "detail", repr(e))
    else:
        outcome = "returned"
    clone_cmds = [c for c in seen if "clone" in c]
    return (clone_cmds[-1] if clone_cmds else None), outcome


@pytest.mark.xfail(reason="CM-064 / GHSA-rwj8-pgh3-r573 reachable on 334fd2b: env vars in the clone URL "
                          "are expanded by Git.polish_url (git/cmd.py:921)", strict=True)
@pytest.mark.parametrize("token", ["%CM_AUDIT_FAKE_ENV%", "$CM_AUDIT_FAKE_ENV", "${CM_AUDIT_FAKE_ENV}"])
def test_clone_url_env_vars_not_expanded(token, capture_git_argv, monkeypatch):
    monkeypatch.setenv("CM_AUDIT_FAKE_ENV", "FAKE-ENV-SECRET-123")
    argv, outcome = _clone_argv(f"https://github.com/{token}/repo", capture_git_argv)
    evidence("gitpython-expandvars", token=token, git_argv=argv, app_outcome=outcome)
    assert argv is not None
    assert "FAKE-ENV-SECRET-123" not in " ".join(argv)


def test_api_key_env_var_reaches_git_argv(capture_git_argv):
    """The backend process holds GOOGLE_API_KEY (dummy here). Show where it would go."""
    argv, outcome = _clone_argv("https://github.com/%GOOGLE_API_KEY%/repo", capture_git_argv)
    evidence("gitpython-expandvars-apikey", git_argv=argv, app_outcome=outcome)
    assert argv is not None and "dummy-not-a-real-key" in " ".join(argv)


def test_url_is_passed_after_double_dash_and_no_unsafe_options(capture_git_argv):
    argv, _ = _clone_argv("https://github.com/owner/repo --upload-pack=calc", capture_git_argv)
    evidence("gitpython-argv-shape", git_argv=argv)
    i = argv.index("--")
    assert argv[i + 1].startswith("https://github.com/")
    assert not any(a.startswith(("--upload-pack", "-u", "--config", "-c", "--template",
                                 "--separate-git-dir")) for a in argv[:i])


def test_backslashes_in_url_become_slashes_but_target_path_keeps_them(capture_git_argv):
    argv, _ = _clone_argv("https://github.com/owner/x\\..\\..\\newdir", capture_git_argv)
    i = argv.index("--")
    evidence("gitpython-polish", url_sent_to_git=argv[i + 1], target_path=argv[i + 2])
    assert "\\" not in argv[i + 1] and argv[i + 2].endswith("x\\..\\..\\newdir")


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

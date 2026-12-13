"""Repository ids, GitHub clone URLs, and the ONLY way to turn an id into a directory.

Every route and service that touches `repositories/` goes through `repo_dir()` (CM-001).
A repository id is one path component from a fixed character set; the canonical id for a
GitHub repository is `owner__repo` in lower case (CM-006). GitHub owner names cannot
contain `_`, so the double underscore is unambiguous.

Checks (all of them, every time):
- id charset `[A-Za-z0-9._-]`, first character alphanumeric, at most 141 characters;
  no `..`, no trailing dot or space, no reserved Windows device name;
  so no separators, drive letters, UNC prefixes or alternate-stream colons can appear;
- the candidate `<root>/<id>` must not be a link or junction (reparse point), and
  its realpath must be a direct child of the realpath of the repositories root
  (compared with normcase, i.e. case-insensitively on Windows).
"""
from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from app.config import get_settings


class InvalidRepoId(ValueError):
    """The value is not an acceptable repository id."""


class RepoNotFound(LookupError):
    """The id is valid but no such repository directory exists."""


class InvalidRepoPath(ValueError):
    """A file path inside a repository is not acceptable."""


class InvalidRepoUrl(ValueError):
    """The clone URL is not https://github.com/<owner>/<repo>."""


MAX_ID_LENGTH = 141  # 39 (owner) + 2 + 100 (repo)
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,%d}" % (MAX_ID_LENGTH - 1))
# GitHub: owner = alphanumerics and single inner hyphens, at most 39; repo = [A-Za-z0-9._-], at most 100.
_OWNER_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}")
_REPO_RE = re.compile(r"[A-Za-z0-9._-]{1,100}")
_RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{dev}{n}" for dev in ("COM", "LPT") for n in (*"123456789", "¹", "²", "³")
}
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def validate_repo_id(value: object) -> str:
    """Return the id unchanged if acceptable, else raise InvalidRepoId."""
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise InvalidRepoId("Invalid repository id.")
    if ".." in value or value.endswith((".", " ")):
        raise InvalidRepoId("Invalid repository id.")
    if value.split(".", 1)[0].upper() in _RESERVED:
        raise InvalidRepoId("Invalid repository id.")
    return value


def repositories_root() -> Path:
    """Real path of the repositories directory (it may not exist yet)."""
    return Path(os.path.realpath(get_settings().repositories_path))


def is_link(path: str | os.PathLike[str]) -> bool:
    """True for symlinks and for any reparse point (directory junctions included).

    os.path.islink() is False for junctions on Python 3.11 and os.path.isjunction()
    only exists from 3.12, so the reparse-point attribute is checked directly.
    """
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & _REPARSE_POINT)


def _is_direct_child(root: str, candidate: str) -> bool:
    root_n = os.path.normcase(root)
    cand_n = os.path.normcase(candidate)
    try:
        if os.path.commonpath([root_n, cand_n]) != root_n:
            return False
    except ValueError:  # different drives
        return False
    return os.path.dirname(cand_n) == root_n


def repo_dir(repo_id: object, *, must_exist: bool = True) -> Path:
    """Directory for a repository id, after every containment check."""
    rid = validate_repo_id(repo_id)
    root = str(repositories_root())
    candidate = os.path.join(root, rid)
    if is_link(candidate):
        raise InvalidRepoId("Repository directory is a link.")
    resolved = os.path.realpath(candidate)
    if not _is_direct_child(root, resolved):
        raise InvalidRepoId("Invalid repository id.")
    if must_exist and not os.path.isdir(resolved):
        raise RepoNotFound(rid)
    return Path(resolved)


_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def resolve_repo_file(repo_root: Path, rel_path: str) -> tuple[Path, str]:
    """Validate a relative file path inside a repository directory (CM-032).

    Every component must be a plain name: no empty, '.', '..', drive or ':' parts, no
    trailing dot or space, no reserved device name, no control characters. No component
    may be a link or junction, and the realpath must stay inside repo_root.
    Returns the file path and its '/'-separated relative form.
    """
    if not rel_path or ":" in rel_path or _CONTROL.search(rel_path) or rel_path[0] in "/\\":
        raise InvalidRepoPath("Invalid file path.")
    parts = re.split(r"[\\/]", rel_path)
    for part in parts:
        if (not part or part in (".", "..") or part.endswith((".", " "))
                or part.split(".", 1)[0].upper() in _RESERVED):
            raise InvalidRepoPath("Invalid file path.")
    current = str(repo_root)
    for part in parts:
        current = os.path.join(current, part)
        if is_link(current):
            raise InvalidRepoPath("Links are not followed.")
    resolved = os.path.realpath(current)
    root_n = os.path.normcase(os.path.realpath(repo_root))
    try:
        inside = os.path.commonpath([root_n, os.path.normcase(resolved)]) == root_n
    except ValueError:
        inside = False
    if not inside or os.path.normcase(resolved) == root_n:
        raise InvalidRepoPath("Invalid file path.")
    return Path(resolved), "/".join(parts)


@dataclass(frozen=True)
class GitHubRepo:
    owner: str
    name: str
    repo_id: str
    clone_url: str


def parse_github_url(url: object) -> GitHubRepo:
    """Strictly parse https://github.com/<owner>/<repo>[.git][/] (CM-006, CM-078).

    No other scheme, host, port, user info, query, fragment, percent-encoding,
    backslash, whitespace or non-ASCII character is accepted, so nothing in the URL can
    reach git as an option, an environment variable (GHSA-rwj8: %VAR%) or a path.
    """
    if not isinstance(url, str) or not url or not url.isascii():
        raise InvalidRepoUrl("Only https://github.com/<owner>/<repo> URLs are supported.")
    if any(ch in url for ch in "%\\?#@ ") or any(ord(ch) < 0x21 or ord(ch) == 0x7F for ch in url):
        raise InvalidRepoUrl("Only https://github.com/<owner>/<repo> URLs are supported.")
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != "github.com":
        raise InvalidRepoUrl("Only https://github.com/<owner>/<repo> URLs are supported.")
    path = parts.path[:-1] if parts.path.endswith("/") else parts.path
    segments = path.split("/")
    if len(segments) != 3 or segments[0] != "":
        raise InvalidRepoUrl("Only https://github.com/<owner>/<repo> URLs are supported.")
    owner, name = segments[1], segments[2]
    if name.endswith(".git"):
        name = name[: -len(".git")]
    if (not _OWNER_RE.fullmatch(owner) or not _REPO_RE.fullmatch(name)
            or name in (".", "..") or name.endswith(".")):
        raise InvalidRepoUrl("Only https://github.com/<owner>/<repo> URLs are supported.")
    repo_id = f"{owner}__{name}".lower()
    validate_repo_id(repo_id)
    return GitHubRepo(owner=owner, name=name, repo_id=repo_id,
                      clone_url=f"https://github.com/{owner}/{name}.git")

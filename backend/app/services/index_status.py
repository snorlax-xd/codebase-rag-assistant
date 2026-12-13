"""In-memory status of background index runs, one entry per repo name (CM-013, CM-085).

Single local backend process (localhost-only scope), so a process-local dict is enough;
after a backend restart every repo reads as "unknown" and the UI offers a re-index.

States: queued -> running -> done | failed.  Never indexed (in this process): unknown.
"""
import threading
from datetime import datetime, timezone

from app.logging_setup import redact as _redact

ACTIVE_STATES = frozenset({"queued", "running"})
MAX_ERROR_CHARS = 300

_lock = threading.Lock()
_status: dict[str, dict] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def redact(text: str) -> str:
    """Remove keys and configured secrets from error text (shared rule, CM-007), capped."""
    return _redact(text)[:MAX_ERROR_CHARS]


def get(repo: str) -> dict:
    with _lock:
        entry = _status.get(repo)
        return dict(entry) if entry else {"repo": repo, "state": "unknown"}


def active_repos() -> list[str]:
    with _lock:
        return [r for r, e in _status.items() if e.get("state") in ACTIVE_STATES]


def try_start(repo: str) -> bool:
    """Mark a run as queued; False if any repository is queued or running (one job at a
    time across all repositories, CM-004)."""
    with _lock:
        if any(e.get("state") in ACTIVE_STATES for e in _status.values()):
            return False
        _status[repo] = {
            "repo": repo,
            "state": "queued",
            "total_files": 0,
            "processed_files": 0,
            "indexed_chunks": 0,
            "skipped_chunks": 0,
            "secret_chunks": 0,
            "skipped_files": {},
            "skipped_list": [],
            "notice": None,
            "error": None,
            "started_at": _now(),
            "finished_at": None,
        }
        return True


def update(repo: str, **fields) -> None:
    with _lock:
        entry = _status.setdefault(repo, {"repo": repo})
        if "error" in fields and fields["error"] is not None:
            fields["error"] = redact(fields["error"])
        if fields.get("state") in ("done", "failed"):
            fields.setdefault("finished_at", _now())
        entry.update(fields)


def clear() -> None:
    with _lock:
        _status.clear()

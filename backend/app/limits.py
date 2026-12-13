"""In-process request limits for the cost-bearing routes (CM-004).

The backend is one local process (localhost-only, single user), so counters in memory are
enough. Each route group has a concurrency cap and a per-minute cap, read from config on
every request (0 disables a cap). Over a limit the request gets 429 with Retry-After.
Indexing is limited separately: one job at a time across all repositories (index_status).
"""
import threading
import time
from collections import deque

from fastapi import HTTPException

from app.config import get_settings

_lock = threading.Lock()
_active: dict[str, int] = {}
_recent: dict[str, deque] = {}


def _caps(group: str) -> tuple[int, int]:
    s = get_settings()
    return {
        "ask": (s.ask_max_concurrent, s.ask_per_minute),
        "search": (s.search_max_concurrent, s.search_per_minute),
        "clone": (s.clone_max_concurrent, s.clone_per_minute),
    }[group]


def acquire(group: str) -> None:
    max_concurrent, per_minute = _caps(group)
    now = time.monotonic()
    with _lock:
        recent = _recent.setdefault(group, deque())
        while recent and now - recent[0] >= 60:
            recent.popleft()
        if per_minute > 0 and len(recent) >= per_minute:
            retry = max(1, int(60 - (now - recent[0])) + 1)
            raise HTTPException(status_code=429, headers={"Retry-After": str(retry)},
                                detail=f"Too many {group} requests: at most {per_minute} per minute.")
        if max_concurrent > 0 and _active.get(group, 0) >= max_concurrent:
            raise HTTPException(status_code=429, headers={"Retry-After": "2"},
                                detail=f"Too many {group} requests at once (at most {max_concurrent}).")
        recent.append(now)
        _active[group] = _active.get(group, 0) + 1


def release(group: str) -> None:
    with _lock:
        _active[group] = max(0, _active.get(group, 0) - 1)


def active(group: str) -> int:
    with _lock:
        return _active.get(group, 0)


def limited(group: str):
    """FastAPI dependency: hold one slot of `group` for the duration of the request."""
    def _dependency():
        acquire(group)
        try:
            yield
        finally:
            release(group)
    return _dependency


def reset() -> None:
    with _lock:
        _active.clear()
        _recent.clear()

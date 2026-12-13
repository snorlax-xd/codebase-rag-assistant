"""In-memory status of background index runs, one entry per repo name (CM-013, CM-085).

Single local backend process (localhost-only scope), so a process-local dict is enough;
after a backend restart every repo reads as "unknown" and the UI offers a re-index.

States: queued -> running -> done | failed.  Never indexed (in this process): unknown.
"""
import os
import re
import threading
from datetime import datetime, timezone

ACTIVE_STATES = frozenset({"queued", "running"})
MAX_ERROR_CHARS = 300

_lock = threading.Lock()
_status: dict[str, dict] = {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def redact(text: str) -> str:
    """Remove the Gemini key from error text (it travels in the URL query, CM-007)."""
    text = re.sub(r"(key=)[^&\s'\"]+", r"\1<redacted>", str(text))
    key = os.getenv("GOOGLE_API_KEY")
    if key:
        text = text.replace(key, "<redacted>")
    return text[:MAX_ERROR_CHARS]


def get(repo: str) -> dict:
    with _lock:
        entry = _status.get(repo)
        return dict(entry) if entry else {"repo": repo, "state": "unknown"}


def try_start(repo: str) -> bool:
    """Mark a run as queued; False if one is already queued or running for this repo."""
    with _lock:
        if _status.get(repo, {}).get("state") in ACTIVE_STATES:
            return False
        _status[repo] = {
            "repo": repo,
            "state": "queued",
            "total_files": 0,
            "processed_files": 0,
            "indexed_chunks": 0,
            "skipped_chunks": 0,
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

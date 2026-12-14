"""Logging for the backend: one redaction function and a formatter that applies it (CM-007, CM-008).

Rules for log calls in this app: log paths, ids, counts, status codes and exception
types; never chunk content, prompts, answers or keys. As a second line of defence the
formatter scrubs every formatted record (message and traceback) of:
- `key=<value>` query parameters (the Gemini key used to travel in URLs),
- `x-goog-api-key` header values,
- the current values of GOOGLE_API_KEY, QDRANT_API_KEY and ADMIN_TOKEN.
"""
import logging
import os
import re

from app.config import get_settings

SECRET_ENV_VARS = ("GOOGLE_API_KEY", "QDRANT_API_KEY", "ADMIN_TOKEN", "CM_REAL_KEY")
_KEY_QUERY = re.compile(r"(key=)[^&\s'\"]+", re.IGNORECASE)
_KEY_HEADER = re.compile(r"(x-goog-api-key['\"]?\s*[:=]\s*['\"]?)[^'\"\s,}]+", re.IGNORECASE)
_MIN_SECRET_LEN = 6  # never "redact" trivially short values such as an empty or 1-char setting


def redact(text: object) -> str:
    """Remove API keys and configured secrets from text meant for logs or clients."""
    out = _KEY_HEADER.sub(r"\1<redacted>", _KEY_QUERY.sub(r"\1<redacted>", str(text)))
    for name in SECRET_ENV_VARS:
        value = os.getenv(name)
        if value and len(value) >= _MIN_SECRET_LEN:
            out = out.replace(value, "<redacted>")
    return out


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


class RedactingWrapper(logging.Formatter):
    """Redact the output of an existing formatter (keeps uvicorn's custom fields working)."""

    def __init__(self, inner: logging.Formatter) -> None:
        super().__init__()
        self.inner = inner

    def format(self, record: logging.LogRecord) -> str:
        return redact(self.inner.format(record))


def configure_logging() -> None:
    """Install one redacting stderr handler on the root logger (idempotent)."""
    root = logging.getLogger()
    if any(getattr(h, "_codemind", False) for h in root.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler._codemind = True  # type: ignore[attr-defined]
    root.addHandler(handler)
    root.setLevel(get_settings().log_level)
    # uvicorn's loggers have their own handlers and formatters (with custom fields such
    # as %(levelprefix)s): wrap them so their output is redacted too.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        for h in logging.getLogger(name).handlers:
            if not isinstance(h.formatter, RedactingWrapper):
                h.setFormatter(RedactingWrapper(h.formatter or logging.Formatter()))

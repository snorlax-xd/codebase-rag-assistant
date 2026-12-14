"""Gemini embeddings over REST (CM-007, CM-034, CM-039, CM-085).

- One `batchEmbedContents` call embeds up to EMBEDDING_BATCH_SIZE texts; taskType is
  RETRIEVAL_DOCUMENT for indexed chunks and RETRIEVAL_QUERY for questions.
- The key travels in the x-goog-api-key header, never in the URL.
- Only 429, 5xx, network errors and timeouts are retried, with capped, jittered
  exponential backoff (Retry-After honoured), at most EMBEDDING_RETRY_ATTEMPTS calls and
  never past EMBEDDING_DEADLINE_SECONDS. Other failures raise a typed GeminiError at once.
- Calls are spaced by EMBEDDING_RATE_LIMIT_SECONDS (0 = no spacing); no fixed sleeps.
"""
import logging
import random
import threading
import time
from typing import Any

import requests

from app.config import get_settings
from app.logging_setup import redact
from app.services.gemini_errors import (
    RETRYABLE,
    GeminiAuthError,
    GeminiBadRequest,
    GeminiError,
    GeminiNotConfigured,
    GeminiRateLimited,
    GeminiTimeout,
    GeminiUnavailable,
)

logger = logging.getLogger("app.embedding")

DOCUMENT = "RETRIEVAL_DOCUMENT"
QUERY = "RETRIEVAL_QUERY"


class EmbeddingAuthError(GeminiAuthError):
    """Gemini rejected the API key: retrying or embedding more chunks cannot succeed (CM-085)."""


_rate_lock = threading.Lock()
_last_call = [0.0]


def _is_key_rejection(status_code: int, body: str) -> bool:
    if status_code in (401, 403):
        return True
    return status_code == 400 and ("API_KEY_INVALID" in body or "API key not valid" in body)


def _error_message(response) -> str:
    """Gemini's short error message only (never the request or the whole body)."""
    try:
        message = response.json().get("error", {}).get("message", "")
    except ValueError:
        message = ""
    return redact(str(message))[:200] or "no message"


def _retry_after(response) -> float | None:
    try:
        value = float((getattr(response, "headers", None) or {}).get("Retry-After", ""))
    except ValueError:
        return None
    return value if value >= 0 else None


def _respect_rate_limit(spacing: float) -> None:
    if spacing <= 0:
        return
    with _rate_lock:
        wait = _last_call[0] + spacing - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.monotonic()


def _backoff(attempt: int, base: float, cap: float, retry_after: float | None) -> float:
    delay = min(cap, base * (2 ** (attempt - 1))) * random.uniform(0.5, 1.0)
    if retry_after is not None:
        delay = max(delay, min(cap, retry_after))
    return delay


def _post_batch(texts: list[str], task_type: str, key: str, deadline_seconds: float | None = None) -> list[list[float]]:
    s = get_settings()
    url = f"{s.gemini_base_url}/{s.embedding_model}:batchEmbedContents"
    payload: dict[str, Any] = {
        "requests": [
            {"model": s.embedding_model, "content": {"parts": [{"text": t[: s.max_embedding_chars]}]},
             "taskType": task_type}
            for t in texts
        ]
    }
    headers = {"Content-Type": "application/json", "x-goog-api-key": key}
    budget = s.embedding_deadline_seconds
    if deadline_seconds is not None:
        budget = min(budget, deadline_seconds)
    deadline = time.monotonic() + budget
    attempt = 0
    while True:
        attempt += 1
        _respect_rate_limit(s.embedding_rate_limit_seconds)
        remaining = deadline - time.monotonic()
        retry_after = None
        try:
            response = requests.post(url, json=payload, headers=headers,
                                     timeout=max(1.0, min(s.embedding_timeout_seconds, remaining)))
        except requests.exceptions.Timeout:
            error: GeminiError = GeminiTimeout()
        except requests.exceptions.RequestException as exc:
            logger.warning("Gemini embedding network error (%s)", type(exc).__name__)
            error = GeminiUnavailable()
        else:
            if response.status_code == 200:
                data = response.json()
                vectors = [e.get("values") for e in data.get("embeddings", [])]
                if len(vectors) != len(texts) or any(v is None for v in vectors):
                    raise GeminiBadRequest("Gemini returned an incomplete embedding batch.")
                return vectors
            if _is_key_rejection(response.status_code, response.text):
                raise EmbeddingAuthError()
            if response.status_code == 429:
                error, retry_after = GeminiRateLimited(), _retry_after(response)
            elif response.status_code >= 500:
                error, retry_after = GeminiUnavailable(), _retry_after(response)
            else:
                raise GeminiBadRequest(
                    f"Gemini rejected the embedding request (HTTP {response.status_code}): {_error_message(response)}")
        if attempt >= s.embedding_retry_attempts:
            raise error
        delay = _backoff(attempt, s.embedding_backoff_base_seconds, s.embedding_backoff_cap_seconds, retry_after)
        if time.monotonic() + delay >= deadline:
            raise error
        logger.warning("Gemini embedding %s, retrying in %.1fs (attempt %d/%d)",
                       type(error).__name__, delay, attempt, s.embedding_retry_attempts)
        time.sleep(delay)


def embed_texts(texts: list[str], task_type: str, deadline_seconds: float | None = None) -> list[list[float]]:
    """Embeddings for `texts` in order, in batches of EMBEDDING_BATCH_SIZE."""
    s = get_settings()
    key = s.google_api_key
    if not key:
        raise GeminiNotConfigured()
    cleaned = [t.strip() for t in texts]
    if any(not t for t in cleaned):
        raise GeminiBadRequest("Cannot embed empty text.")
    size = max(1, s.embedding_batch_size)
    vectors: list[list[float]] = []
    for start in range(0, len(cleaned), size):
        vectors.extend(_post_batch(cleaned[start:start + size], task_type, key, deadline_seconds))
    return vectors


def generate_embedding(text: str, task_type: str = QUERY, deadline_seconds: float | None = None) -> list[float]:
    """One embedding; RETRIEVAL_QUERY by default (questions and searches)."""
    return embed_texts([text], task_type, deadline_seconds)[0]


__all__ = ["DOCUMENT", "QUERY", "RETRYABLE", "EmbeddingAuthError", "embed_texts", "generate_embedding"]

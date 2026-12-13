import logging
import os
import time

import requests

from app.logging_setup import redact

logger = logging.getLogger("app.embedding")


GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY")

# Correct embedding model
EMBEDDING_MODEL = "models/gemini-embedding-001"

# Correct API endpoint
BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class EmbeddingAuthError(Exception):
    """Gemini rejected the API key: retrying or embedding more chunks cannot succeed (CM-085)."""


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


def generate_embedding(text: str):

    if not GEMINI_API_KEY:
        raise Exception(
            "GOOGLE_API_KEY environment variable not found"
        )

    # Clean and limit input size
    text = text.strip()

    if not text:
        raise Exception("Cannot generate embedding for empty text")

    # Gemini embedding endpoint
    url = (
        f"{BASE_URL}/"
        f"{EMBEDDING_MODEL}:embedContent"
    )

    payload = {
        "model": EMBEDDING_MODEL,
        "content": {
            "parts": [
                {
                    # Stay well within token limits
                    "text": text[:8000]
                }
            ]
        }
    }

    # The key travels in a header, never in the URL (CM-007).
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY,
    }

    # Free-tier rate limiting safety
    time.sleep(0.7)

    for attempt in range(7):

        try:

            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=60
            )

            # SUCCESS
            if response.status_code == 200:

                data = response.json()

                if "values" not in data.get("embedding", {}):
                    raise Exception("Gemini response has no embedding values")

                return data["embedding"]["values"]

            # RETRYABLE ERRORS
            if response.status_code in [
                429,
                500,
                502,
                503,
                504
            ]:

                wait_time = (attempt + 1) * 15

                logger.warning("Gemini embedding HTTP %s, retrying in %ss (%s/7)",
                               response.status_code, wait_time, attempt + 1)

                time.sleep(wait_time)

                continue

            # PERMANENT ERRORS
            if _is_key_rejection(response.status_code, response.text):
                raise EmbeddingAuthError(
                    f"Gemini API key rejected (HTTP {response.status_code})"
                )

            raise Exception(
                f"Gemini API Error {response.status_code}: {_error_message(response)}"
            )

        except requests.exceptions.RequestException as error:

            wait_time = (attempt + 1) * 10

            logger.warning("Gemini embedding network error (%s), retrying in %ss (%s/7)",
                           type(error).__name__, wait_time, attempt + 1)

            time.sleep(wait_time)

    raise Exception(
        "Gemini embedding failed after 7 retries"
    )
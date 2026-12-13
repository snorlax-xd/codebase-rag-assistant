"""Typed Gemini errors with the HTTP status and message the API returns for them (CM-037, CM-039).

str(error) is the client-facing message; it never contains a key or request content.
"""


class GeminiError(Exception):
    """Base class. `status_code` is what the API answers."""

    status_code = 502
    message = "Gemini request failed."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)


class GeminiNotConfigured(GeminiError):
    status_code = 503
    message = "Gemini API key not configured: set GOOGLE_API_KEY and restart the backend."


class GeminiAuthError(GeminiError):
    status_code = 502
    message = "Gemini API key rejected. Check GOOGLE_API_KEY and restart the backend."


class GeminiRateLimited(GeminiError):
    status_code = 429
    message = "Gemini is rate limiting requests (quota). Try again in a minute."


class GeminiUnavailable(GeminiError):
    status_code = 503
    message = "Gemini is temporarily unavailable. Try again shortly."


class GeminiTimeout(GeminiError):
    status_code = 504
    message = "Gemini did not answer in time. Try again or ask a narrower question."


class GeminiBadRequest(GeminiError):
    """Gemini refused this particular request (not retryable)."""

    status_code = 502


RETRYABLE = (GeminiRateLimited, GeminiUnavailable, GeminiTimeout)

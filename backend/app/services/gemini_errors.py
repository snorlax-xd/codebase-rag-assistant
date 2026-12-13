"""Typed Gemini errors with the HTTP status and message the API returns for them (CM-037, CM-039)."""


class GeminiError(Exception):
    """Base class. `status_code` is what the API answers; str(error) is safe to show."""

    status_code = 502


class GeminiNotConfigured(GeminiError):
    status_code = 503

    def __init__(self) -> None:
        super().__init__("Gemini API key not configured: set GOOGLE_API_KEY and restart the backend.")

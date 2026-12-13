"""Localhost-only request policy: allowed CORS origins, Host headers and cross-site writes.

Values come from environment variables (comma-separated) and are read when the app is built.
"""
import os

from starlette.responses import PlainTextResponse

DEFAULT_CORS_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
DEFAULT_ALLOWED_HOSTS = "localhost,127.0.0.1"


def _csv_env(name: str, default: str) -> list[str]:
    return [item.strip().rstrip("/") for item in os.getenv(name, default).split(",") if item.strip()]


def cors_origins() -> list[str]:
    """Origins allowed by CORS. Env: CORS_ORIGINS."""
    return _csv_env("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)


def allowed_hosts() -> list[str]:
    """Host header values (without port) the backend answers to. Env: ALLOWED_HOSTS.

    Rejecting other Host values blocks DNS-rebinding pages from reaching the API.
    """
    return _csv_env("ALLOWED_HOSTS", DEFAULT_ALLOWED_HOSTS)


class OriginCheckMiddleware:
    """Reject non-GET requests whose Origin header is present and not an allowed origin.

    CORS only stops a page from *reading* a response; a cross-site POST/DELETE still runs.
    Browsers always send Origin on cross-site POST/DELETE, so a foreign or "null" Origin is
    refused with 403. Requests without Origin (curl, scripts) and GET/HEAD/OPTIONS pass
    through unchanged; CORS preflights stay with CORSMiddleware.
    """

    SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

    def __init__(self, app, allowed_origins: list[str]):
        self.app = app
        self.allowed = {o.rstrip("/") for o in allowed_origins}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] not in self.SAFE_METHODS:
            origins = [v.decode("latin-1").strip().rstrip("/")
                       for k, v in scope.get("headers", []) if k == b"origin"]
            if any(o not in self.allowed for o in origins):
                response = PlainTextResponse("Cross-origin request rejected", status_code=403)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)

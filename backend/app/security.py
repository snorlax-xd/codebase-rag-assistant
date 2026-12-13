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
    """Refuse cross-site browser requests on every route except OPTIONS (CM-074).

    CORS only stops a page from *reading* a response; the request itself still runs.
    - A foreign or "null" Origin header -> 403, on every method (browsers send Origin on
      cross-origin fetches even where they do not send Sec-Fetch-Site).
    - `Sec-Fetch-Site: cross-site` -> 403 unless the Origin is one of the app's own
      origins (a UI on 127.0.0.1:3000 calling localhost:8000 is cross-site to a browser).
      This also covers requests that carry no Origin, such as <img> or <form> GETs.
    Requests without these headers (curl, scripts) pass; OPTIONS preflights stay with
    CORSMiddleware. DNS rebinding is handled by the Host allow-list, not here.
    """

    def __init__(self, app, allowed_origins: list[str]):
        self.app = app
        self.allowed = {o.rstrip("/") for o in allowed_origins}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] != "OPTIONS":
            headers = scope.get("headers", [])
            origins = [v.decode("latin-1").strip().rstrip("/") for k, v in headers if k == b"origin"]
            sites = [v.decode("latin-1").strip().lower() for k, v in headers if k == b"sec-fetch-site"]
            message = None
            if any(o not in self.allowed for o in origins):
                message = "Cross-origin request rejected"
            elif "cross-site" in sites and not origins:
                message = "Cross-site request rejected"
            if message:
                response = PlainTextResponse(message, status_code=403)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)

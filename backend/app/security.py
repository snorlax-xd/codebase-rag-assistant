"""Localhost-only request policy: allowed CORS origins and Host headers.

Values come from environment variables (comma-separated) and are read when the app is built.
"""
import os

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

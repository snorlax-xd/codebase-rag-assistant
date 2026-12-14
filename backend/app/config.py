import os
from functools import lru_cache


def _csv_env(name: str, default: str) -> list[str]:
    return [
        item.strip()
        for item in os.getenv(name, default).split(",")
        if item.strip()
    ]


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc


def _float_env(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a number") from exc


class Settings:
    """Backend settings, read from the environment when the object is created.

    get_settings() caches one instance; tests call get_settings.cache_clear() after
    changing environment variables.
    """

    def __init__(self) -> None:
        # Resolved against the backend's working directory at use time (repo_paths).
        self.repositories_path = os.getenv("REPOSITORIES_PATH", "repositories")
        # Localhost-only request policy (CM-011, CM-073, CM-074): the UI origins allowed by
        # CORS and the Origin check, and the Host header values the backend answers to.
        self.cors_origins = [o.rstrip("/") for o in _csv_env("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")]
        self.allowed_hosts = _csv_env("ALLOWED_HOSTS", "localhost,127.0.0.1")
        # API docs (/docs, /redoc, /openapi.json) only when ENABLE_DOCS=1 (CM-044).
        self.enable_docs = os.getenv("ENABLE_DOCS") == "1"
        self.log_level = os.getenv("LOG_LEVEL", "INFO").upper()
        # Secrets: never logged (logging_setup redacts them) and never returned by /config.
        self.admin_token = os.getenv("ADMIN_TOKEN") or ""
        self.qdrant_api_key = os.getenv("QDRANT_API_KEY") or None

        self.qdrant_host = os.getenv("QDRANT_HOST", "localhost")
        self.qdrant_port = _int_env("QDRANT_PORT", 6333)
        self.qdrant_collection = os.getenv("QDRANT_COLLECTION", "codebase_chunks")
        self.embedding_dim = _int_env("EMBEDDING_DIM", 3072)
        self.search_limit = _int_env("SEARCH_LIMIT", 5)
        # Minimum similarity score for a retrieved chunk; 0 = no threshold (CM-035).
        self.search_score_threshold = _float_env("SEARCH_SCORE_THRESHOLD", 0.0)

        self.google_api_key = os.getenv("GOOGLE_API_KEY")
        self.embedding_model = os.getenv(
            "GEMINI_EMBEDDING_MODEL",
            "models/gemini-embedding-001",
        )
        self.generation_model = os.getenv("GEMINI_GENERATION_MODEL", "gemini-2.5-flash")
        self.gemini_base_url = os.getenv(
            "GEMINI_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta",
        )
        self.embedding_timeout_seconds = _int_env("EMBEDDING_TIMEOUT_SECONDS", 60)
        self.embedding_retry_attempts = _int_env("EMBEDDING_RETRY_ATTEMPTS", 5)
        self.embedding_rate_limit_seconds = _float_env("EMBEDDING_RATE_LIMIT_SECONDS", 0)
        self.max_embedding_chars = _int_env("MAX_EMBEDDING_CHARS", 8000)
        # Retry policy and batching (CM-034, CM-039).
        self.embedding_batch_size = _int_env("EMBEDDING_BATCH_SIZE", 50)
        self.embedding_deadline_seconds = _float_env("EMBEDDING_DEADLINE_SECONDS", 90)
        self.embedding_backoff_base_seconds = _float_env("EMBEDDING_BACKOFF_BASE_SECONDS", 1.0)
        self.embedding_backoff_cap_seconds = _float_env("EMBEDDING_BACKOFF_CAP_SECONDS", 20.0)
        self.generation_timeout_seconds = _float_env("GENERATION_TIMEOUT_SECONDS", 30)
        # Overall budget of one /ask (embedding + search + generation), CM-028. The UI aborts
        # at 45 s (chat/page.tsx ASK_TIMEOUT_MS), so the backend gives up first.
        self.ask_deadline_seconds = _float_env("ASK_DEADLINE_SECONDS", 40)

        self.max_context_chars = _int_env("MAX_CONTEXT_CHARS", 12000)
        # Chunking (CM-033): piece size and the lines shared by consecutive windows.
        self.chunk_max_chars = _int_env("CHUNK_MAX_CHARS", 2000)
        self.chunk_overlap_lines = _int_env("CHUNK_OVERLAP_LINES", 2)
        self.generation_max_retries = _int_env("GENERATION_MAX_RETRIES", 3)
        self.generation_max_output_tokens = _int_env("GENERATION_MAX_OUTPUT_TOKENS", 1024)

        # Repository limits (CM-005): enforced on clone and on every scan.
        self.max_text_file_bytes = _int_env("MAX_TEXT_FILE_BYTES", 250_000)
        self.max_scan_files = _int_env("MAX_SCAN_FILES", 5000)
        self.max_repo_bytes = _int_env("MAX_REPO_BYTES", 50_000_000)
        self.max_scan_depth = _int_env("MAX_SCAN_DEPTH", 20)
        self.ignore_directories = set(
            _csv_env(
                "IGNORE_DIRECTORIES",
                ".git,node_modules,__pycache__,venv,.venv,dist,build,.next,coverage",
            )
        )

        self.clone_timeout_seconds = _int_env("GIT_CLONE_TIMEOUT_SECONDS", 120)

        # Request limits (CM-004); 0 disables a cap.
        self.ask_max_concurrent = _int_env("ASK_MAX_CONCURRENT", 2)
        self.ask_per_minute = _int_env("ASK_PER_MINUTE", 30)
        self.search_max_concurrent = _int_env("SEARCH_MAX_CONCURRENT", 2)
        self.search_per_minute = _int_env("SEARCH_PER_MINUTE", 30)
        self.clone_max_concurrent = _int_env("CLONE_MAX_CONCURRENT", 1)
        self.clone_per_minute = _int_env("CLONE_PER_MINUTE", 10)
        self.index_workers = _int_env("INDEX_WORKERS", 4)


@lru_cache
def get_settings() -> Settings:
    return Settings()

import hmac
import logging
import os

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query
from fastapi import HTTPException
from pathlib import Path
import asyncio
import time

from app.services.repo_service import (
    clone_repository,
    refresh_clone,
    index_repository,
    search_repository,
    executor
)
from app.config import get_settings
from app.services.file_service import SUPPORTED_EXTENSIONS, RepoTooLarge, scan_repo
from app.services.imports import extract_imports
from app.services.secret_filter import IGNORED_DIRECTORIES, redact_secrets, sensitive_reason
from app.services import index_status
from app.services.gemini_errors import GeminiError, GeminiTimeout
from app.services import qdrant_service
from app.services.qdrant_service import search_similar_chunks
from app.services.embedding_service import generate_embedding
from app.services.llm_service import generate_response
from app.errors import new_error_id
from app.limits import limited
from app.repo_paths import InvalidRepoId, InvalidRepoPath, RepoNotFound, repo_dir, resolve_repo_file, validate_repo_id


router = APIRouter()
logger = logging.getLogger("app.index")

NOT_CLONED = "Repository is not cloned on the backend. Add or re-index it first."
INVALID_ID = "Invalid repository id."


def _existing_repo(repo_name: str) -> Path:
    """Validated directory of a cloned repository; the only way routes build paths (CM-001)."""
    try:
        return repo_dir(repo_name)
    except InvalidRepoId:
        raise HTTPException(status_code=400, detail=INVALID_ID) from None
    except RepoNotFound:
        raise HTTPException(status_code=404, detail=NOT_CLONED) from None


def _retrieval_scope(repo_name: str | None, all_repos: bool) -> str | None:
    """Repository to search in (CM-010, decision D2): repo_name is required unless the
    caller explicitly asks for every indexed repository with all_repos=true."""
    if repo_name is None:
        if all_repos:
            return None
        raise HTTPException(
            status_code=400,
            detail="Choose a repository (repo_name) or set all_repos=true to search every indexed repository.",
        )
    try:
        return validate_repo_id(repo_name)
    except InvalidRepoId:
        raise HTTPException(status_code=400, detail=INVALID_ID) from None


def _display_root(repo_id: str) -> str:
    """Path prefix shown to clients and stored in payloads (never the absolute path)."""
    return f"repositories/{repo_id}"


@router.post("/clone-repo", dependencies=[Depends(limited("clone"))])
def clone_repo(repo_url: str = Query(..., min_length=1, max_length=2000)):
    result = clone_repository(repo_url)
    return result


@router.get("/repo-files")
def repo_files(repo_name: str = Query(..., min_length=1, max_length=200)):
    """File list of a repository: path, language, size, lines, imports; no content (CM-032)."""
    repo_path = _existing_repo(repo_name)
    try:
        scan = scan_repo(str(repo_path), display_root=_display_root(repo_name))
    except RepoTooLarge as error:
        raise HTTPException(status_code=413, detail=str(error)) from None
    files = []
    for f in scan.files:
        content = f.get("content", "")
        files.append({
            "file_name": f["file_name"],
            "language": f["language"],
            "path": f["path"].replace("\\", "/"),
            "size": f.get("size", 0),
            "lines": content.count("\n") + (1 if content and not content.endswith("\n") else 0),
            "imports": extract_imports(content, f["language"]),
        })
    return {
        "repository": repo_name,
        "total_files": len(files),
        "files": files,
        "skipped": [{"path": s["path"].replace("\\", "/"), "reason": s["reason"]} for s in scan.skipped],
    }


@router.get("/repo-file")
def repo_file(
    repo_name: str = Query(..., min_length=1, max_length=200),
    path: str = Query(..., min_length=1, max_length=500),
):
    """One file of a repository, validated and with secrets redacted (CM-032)."""
    root = _existing_repo(repo_name)
    try:
        target, rel = resolve_repo_file(root, path)
    except InvalidRepoPath:
        raise HTTPException(status_code=400, detail="Invalid file path.") from None
    if any(part in IGNORED_DIRECTORIES for part in rel.split("/")[:-1]) or sensitive_reason(target.name):
        raise HTTPException(status_code=403, detail="This file is not available.")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    extension = os.path.splitext(target.name)[1]
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Not a supported text file.")
    size = target.stat().st_size
    if size > get_settings().max_text_file_bytes:
        raise HTTPException(status_code=413, detail="File is too large to show (MAX_TEXT_FILE_BYTES).")
    try:
        content = target.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=415, detail="File is not UTF-8 text.") from None
    content, _ = redact_secrets(content)
    return {"path": rel, "language": SUPPORTED_EXTENSIONS[extension], "size": size, "content": content}


@router.post("/index-repo")
async def index_repo(
    background_tasks: BackgroundTasks,
    repo_name: str = Query(..., min_length=1, max_length=200),
):
    repo_path = str(_existing_repo(repo_name))
    if not index_status.try_start(repo_name):
        running = index_status.active_repos()
        detail = ("Indexing is already running for this repository." if repo_name in running
                  else "Another repository is being indexed; try again when it finishes.")
        raise HTTPException(status_code=409, detail=detail)
    background_tasks.add_task(_run_index, repo_name, repo_path)
    return {
        "status": "indexing_started",
        "repo": repo_name,
        "message": "Indexing is running in the background. Query /search once complete."
    }


def _run_index(repo_name: str, repo_path: str):
    """Background index run; records progress and the outcome in index_status (CM-013)."""
    index_status.update(repo_name, state="running")
    if (Path(repo_path) / ".git").is_dir():
        notice = refresh_clone(repo_path)  # pull the latest commit first (CM-042)
        if notice:
            index_status.update(repo_name, notice=notice)
    try:
        result = index_repository(
            repo_path,
            on_progress=lambda **counts: index_status.update(repo_name, **counts),
        )
    except GeminiError as error:
        # Missing/rejected key, quota or outage: the message says what to do (CM-039).
        logger.warning("Indexing %s stopped: %s", repo_name, type(error).__name__)
        index_status.update(repo_name, state="failed", error=str(error))
        return
    except RepoTooLarge as error:
        index_status.update(repo_name, state="failed", error=str(error))
        return
    except Exception:
        error_id = new_error_id()
        logger.exception("Indexing %s failed (error id %s)", repo_name, error_id)
        index_status.update(repo_name, state="failed",
                            error=f"Indexing failed (error id {error_id}). See the backend log.")
        return

    indexed, skipped = result["indexed_chunks"], result["skipped_chunks"]
    logger.info("Indexing %s finished: %d indexed, %d skipped, %d withheld (secrets), skipped files %s",
                repo_name, indexed, skipped, result["secret_chunks"], result["skipped_files"])
    if indexed == 0 and skipped > 0:
        error_id = new_error_id()
        logger.warning("Indexing %s stored no chunk (error id %s); last error: %s",
                       repo_name, error_id, result["last_error"])
        index_status.update(
            repo_name, state="failed",
            error=f"No chunk could be embedded or stored (error id {error_id}). See the backend log.")
    elif indexed == 0:
        index_status.update(repo_name, state="done", error="No indexable code found in this repository.")
    else:
        index_status.update(repo_name, state="done", error=None)


@router.get("/index-status")
def get_index_status(repo_name: str = Query(..., min_length=1, max_length=200)):
    try:
        validate_repo_id(repo_name)
    except InvalidRepoId:
        raise HTTPException(status_code=400, detail=INVALID_ID) from None
    return index_status.get(repo_name)


@router.get("/search", dependencies=[Depends(limited("search"))])
def search_code(
    query: str = Query(..., min_length=1, max_length=2000),
    repo_name: str | None = Query(None, min_length=1, max_length=200),
    all_repos: bool = Query(False),
):
    repo_name = _retrieval_scope(repo_name, all_repos)
    try:
        results = search_repository(query, repo_name=repo_name)
    except GeminiError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from None
    return {
        "query": query,
        "repo_name": repo_name,
        "results": results
    }


def _ask_sync(query: str, repo_name: str | None = None, deadline_seconds: float | None = None):
    budget = deadline_seconds if deadline_seconds is not None else get_settings().ask_deadline_seconds
    started = time.monotonic()
    query_embedding = generate_embedding(query, deadline_seconds=budget)
    search_results = search_similar_chunks(query_embedding, repo_name=repo_name)

    context_chunks = []
    formatted_results = []

    for result in search_results:
        payload = result.payload
        content = payload.get("content", "")
        parsed = payload.get("parsed") or {}
        # Path and line range go into the prompt so answers can cite them (CM-026).
        context_chunks.append({
            "path": str(payload.get("path") or "unknown").replace("\\", "/"),
            "start_line": parsed.get("start_line", 0),
            "end_line": parsed.get("end_line", 0),
            "content": content,
        })
        formatted_results.append({
            "score": result.score,
            "file_name": payload.get("file_name"),
            "language": payload.get("language"),
            "repo_name": payload.get("repo_name"),
            "path": payload.get("path"),
            "content": content
        })

    remaining = budget - (time.monotonic() - started)
    if remaining <= 0:
        raise GeminiTimeout()
    final_answer = generate_response(query, context_chunks, deadline_seconds=remaining)

    return {
        "query": query,
        "repo_name": repo_name,
        "answer": final_answer,
        "sources": formatted_results
    }


@router.get("/ask", dependencies=[Depends(limited("ask"))])
async def ask_question(
    query: str = Query(..., min_length=1, max_length=2000),
    repo_name: str | None = Query(None, min_length=1, max_length=200),
    all_repos: bool = Query(False),
):
    repo_name = _retrieval_scope(repo_name, all_repos)
    loop = asyncio.get_event_loop()
    deadline = get_settings().ask_deadline_seconds
    try:
        # The worker stops on its own at the deadline; this is the hard stop for the request.
        result = await asyncio.wait_for(
            loop.run_in_executor(executor, _ask_sync, query, repo_name, deadline), timeout=deadline + 2)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail=str(GeminiTimeout())) from None
    except GeminiError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from None
    return result


@router.delete("/delete-collection")
def delete_collection(x_admin_token: str | None = Header(default=None)):
    """Drop every indexed chunk. Requires X-Admin-Token == ADMIN_TOKEN (CM-002); refused
    when ADMIN_TOKEN is not set. /create-collection was removed: indexing creates it."""
    expected = os.getenv("ADMIN_TOKEN") or ""
    if not expected or not x_admin_token or not hmac.compare_digest(x_admin_token.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="Admin token required.")
    qdrant_service.client.delete_collection(qdrant_service.COLLECTION_NAME)
    return {"status": "deleted", "collection": qdrant_service.COLLECTION_NAME}


@router.get("/health")
def health():
    """Readiness without side effects (CM-045): Qdrant reachable, collection present, key
    configured, models in effect. Never calls Gemini (no cost, no rate limit)."""
    settings = get_settings()
    problems = []
    try:
        collection_exists = bool(qdrant_service.client.collection_exists(qdrant_service.COLLECTION_NAME))
        reachable = True
    except Exception:  # noqa: BLE001 - any failure here means "Qdrant not reachable"
        reachable, collection_exists = False, False
        problems.append("Qdrant is not reachable: start it (audit\\local\\start-all.ps1).")
    key_configured = bool(settings.google_api_key)
    if not key_configured:
        problems.append("GOOGLE_API_KEY is not set: indexing, search and chat are unavailable.")
    return {
        "status": "ok" if not problems else "degraded",
        "problems": problems,
        "qdrant": {"reachable": reachable, "collection_exists": collection_exists},
        "gemini": {
            "key_configured": key_configured,
            "generation_model": settings.generation_model,
            "embedding_model": settings.embedding_model,
        },
    }


# Effective, non-secret settings for the read-only Settings page (decision D3, CM-056).
# An explicit allow-list: API keys, tokens and URLs are never listed.
_PUBLIC_SETTINGS = (
    ("Models", "Chat model", "GEMINI_GENERATION_MODEL", "generation_model"),
    ("Models", "Embedding model", "GEMINI_EMBEDDING_MODEL", "embedding_model"),
    ("Retrieval", "Pieces per question", "SEARCH_LIMIT", "search_limit"),
    ("Retrieval", "Minimum score (0 = off)", "SEARCH_SCORE_THRESHOLD", "search_score_threshold"),
    ("Retrieval", "Context budget (characters)", "MAX_CONTEXT_CHARS", "max_context_chars"),
    ("Indexing", "Piece size (characters)", "CHUNK_MAX_CHARS", "chunk_max_chars"),
    ("Indexing", "Overlap between windows (lines)", "CHUNK_OVERLAP_LINES", "chunk_overlap_lines"),
    ("Indexing", "Embeddings per request", "EMBEDDING_BATCH_SIZE", "embedding_batch_size"),
    ("Indexing", "Pause between embedding requests (s)", "EMBEDDING_RATE_LIMIT_SECONDS", "embedding_rate_limit_seconds"),
    ("Indexing", "Vector collection", "QDRANT_COLLECTION", "qdrant_collection"),
    ("Time limits", "Answer deadline (s)", "ASK_DEADLINE_SECONDS", "ask_deadline_seconds"),
    ("Time limits", "Generation request timeout (s)", "GENERATION_TIMEOUT_SECONDS", "generation_timeout_seconds"),
    ("Time limits", "Embedding deadline (s)", "EMBEDDING_DEADLINE_SECONDS", "embedding_deadline_seconds"),
    ("Time limits", "Clone timeout (s)", "GIT_CLONE_TIMEOUT_SECONDS", "clone_timeout_seconds"),
    ("Repository limits", "Files per repository", "MAX_SCAN_FILES", "max_scan_files"),
    ("Repository limits", "Repository size (bytes)", "MAX_REPO_BYTES", "max_repo_bytes"),
    ("Repository limits", "File size (bytes)", "MAX_TEXT_FILE_BYTES", "max_text_file_bytes"),
    ("Repository limits", "Folder depth", "MAX_SCAN_DEPTH", "max_scan_depth"),
    ("Request limits", "Questions per minute", "ASK_PER_MINUTE", "ask_per_minute"),
    ("Request limits", "Searches per minute", "SEARCH_PER_MINUTE", "search_per_minute"),
    ("Request limits", "Clones per minute", "CLONE_PER_MINUTE", "clone_per_minute"),
)


@router.get("/config")
def effective_config():
    """Settings in effect, read-only (decision D3). Change them with the environment
    variable shown and restart the backend; no secret is ever returned."""
    settings = get_settings()
    return {
        "gemini_key_configured": bool(settings.google_api_key),
        "settings": [
            {"group": group, "label": label, "env": env, "value": getattr(settings, attr)}
            for group, label, env, attr in _PUBLIC_SETTINGS
        ],
    }


@router.get("/collection-info")
def collection_info():
    try:
        if not qdrant_service.client.collection_exists(qdrant_service.COLLECTION_NAME):
            return {"exists": False, "points_count": 0, "indexed_vectors_count": 0, "status": None}
        info = qdrant_service.client.get_collection(qdrant_service.COLLECTION_NAME)
    except Exception:  # noqa: BLE001 - any Qdrant failure is reported as unavailable
        raise HTTPException(status_code=503, detail="Vector store unavailable") from None
    # qdrant-client >= 1.13 dropped CollectionInfo.vectors_count; points_count is the stored chunk count.
    return {
        "exists": True,
        "points_count": info.points_count or 0,
        "indexed_vectors_count": info.indexed_vectors_count or 0,
        "status": str(getattr(info.status, "value", info.status))
    }

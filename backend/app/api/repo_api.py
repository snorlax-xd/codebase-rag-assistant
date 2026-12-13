import logging

from fastapi import APIRouter, BackgroundTasks, Query
from fastapi import HTTPException
from pathlib import Path
import asyncio

from app.services.repo_service import (
    clone_repository,
    index_repository,
    search_repository,
    executor
)
from app.services.file_service import RepoTooLarge, scan_repository
from app.services import index_status
from app.services.embedding_service import EmbeddingAuthError
from app.services.qdrant_service import create_collection, search_similar_chunks
from app.services.embedding_service import generate_embedding
from app.services.llm_service import generate_response
from app.errors import new_error_id
from app.repo_paths import InvalidRepoId, RepoNotFound, repo_dir, validate_repo_id


router = APIRouter()
logger = logging.getLogger("app.index")

KEY_REJECTED = "Gemini API key rejected. Check GOOGLE_API_KEY and restart the backend."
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


def _display_root(repo_id: str) -> str:
    """Path prefix shown to clients and stored in payloads (never the absolute path)."""
    return f"repositories/{repo_id}"


@router.post("/clone-repo")
def clone_repo(repo_url: str = Query(..., min_length=1, max_length=2000)):
    result = clone_repository(repo_url)
    return result


@router.get("/scan-repo")
def scan_repo(repo_name: str = Query(..., min_length=1, max_length=200)):
    repo_path = _existing_repo(repo_name)
    try:
        scanned_files = scan_repository(str(repo_path), display_root=_display_root(repo_name))
    except RepoTooLarge as error:
        raise HTTPException(status_code=413, detail=str(error)) from None
    return {
        "repository": repo_name,
        "total_files": len(scanned_files),
        "files": scanned_files
    }


@router.post("/create-collection")
def create_qdrant_collection():
    return create_collection()


@router.post("/index-repo")
async def index_repo(
    repo_name: str = Query(..., min_length=1, max_length=200),
    background_tasks: BackgroundTasks = None
):
    repo_path = str(_existing_repo(repo_name))
    if not index_status.try_start(repo_name):
        raise HTTPException(
            status_code=409,
            detail="Indexing is already running for this repository."
        )
    background_tasks.add_task(_run_index, repo_name, repo_path)
    return {
        "status": "indexing_started",
        "repo": repo_name,
        "message": "Indexing is running in the background. Query /search once complete."
    }


def _run_index(repo_name: str, repo_path: str):
    """Background index run; records progress and the outcome in index_status (CM-013)."""
    index_status.update(repo_name, state="running")
    try:
        result = index_repository(
            repo_path,
            on_progress=lambda **counts: index_status.update(repo_name, **counts),
        )
    except EmbeddingAuthError:
        index_status.update(repo_name, state="failed", error=KEY_REJECTED)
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


@router.get("/search")
def search_code(
    query: str = Query(..., min_length=1, max_length=2000),
    repo_name: str | None = Query(None, min_length=1, max_length=200)
):
    try:
        results = search_repository(query, repo_name=repo_name)
    except EmbeddingAuthError:
        raise HTTPException(status_code=502, detail=KEY_REJECTED)
    return {
        "query": query,
        "repo_name": repo_name,
        "results": results
    }


def _ask_sync(query: str, repo_name: str | None = None):
    query_embedding = generate_embedding(query)
    search_results = search_similar_chunks(query_embedding, repo_name=repo_name)

    context_chunks = []
    formatted_results = []

    for result in search_results:
        payload = result.payload
        content = payload.get("content", "")
        context_chunks.append(content)
        formatted_results.append({
            "score": result.score,
            "file_name": payload.get("file_name"),
            "language": payload.get("language"),
            "repo_name": payload.get("repo_name"),
            "path": payload.get("path"),
            "content": content
        })

    final_answer = generate_response(query, context_chunks)

    return {
        "query": query,
        "repo_name": repo_name,
        "answer": final_answer,
        "sources": formatted_results
    }


@router.get("/ask")
async def ask_question(
    query: str = Query(..., min_length=1, max_length=2000),
    repo_name: str | None = Query(None, min_length=1, max_length=200)
):
    loop = asyncio.get_event_loop()
    try:
        result = await loop.run_in_executor(executor, _ask_sync, query, repo_name)
    except EmbeddingAuthError:
        raise HTTPException(status_code=502, detail=KEY_REJECTED)
    return result


@router.delete("/delete-collection")
def delete_collection():
    from app.services.qdrant_service import client, COLLECTION_NAME
    client.delete_collection(COLLECTION_NAME)
    return {"status": "deleted", "collection": COLLECTION_NAME}


@router.get("/collection-info")
def collection_info():
    from app.services.qdrant_service import client, COLLECTION_NAME
    try:
        if not client.collection_exists(COLLECTION_NAME):
            return {"exists": False, "points_count": 0, "indexed_vectors_count": 0, "status": None}
        info = client.get_collection(COLLECTION_NAME)
    except Exception:
        raise HTTPException(status_code=503, detail="Vector store unavailable")
    # qdrant-client >= 1.13 dropped CollectionInfo.vectors_count; points_count is the stored chunk count.
    return {
        "exists": True,
        "points_count": info.points_count or 0,
        "indexed_vectors_count": info.indexed_vectors_count or 0,
        "status": str(getattr(info.status, "value", info.status))
    }

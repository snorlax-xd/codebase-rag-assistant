import logging
import os
import shutil
import stat
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import HTTPException

from app.config import get_settings
from app.errors import new_error_id
from app.repo_paths import InvalidRepoId, InvalidRepoUrl, parse_github_url, repo_dir, repositories_root
from app.services.embedding_service import DOCUMENT, embed_texts, generate_embedding
from app.services.file_service import RepoTooLarge, scan_repo
from app.services.gemini_errors import GeminiBadRequest, GeminiError
from app.services.qdrant_service import (
    create_collection,
    delete_repo_points,
    point_id,
    search_similar_chunks,
    store_embedding,
)
from app.services.secret_filter import contains_redaction

logger = logging.getLogger("app.clone")

# INDEX_WORKERS threads run indexing jobs and blocking Gemini calls off the event loop.
executor = ThreadPoolExecutor(max_workers=max(1, get_settings().index_workers))

# Never handed to git (defence in depth; the URL is validated before git runs).
_SECRET_ENV = ("GOOGLE_API_KEY", "QDRANT_API_KEY", "ADMIN_TOKEN", "CM_REAL_KEY")
CLONE_FAILED = ("Git clone failed: the repository may not exist, may be private, "
                "or GitHub could not be reached.")


class CloneFailed(Exception):
    """git exited with an error; details are logged, never returned."""


class CloneTimeout(Exception):
    """git did not finish within GIT_CLONE_TIMEOUT_SECONDS."""


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill git and its helpers (git-remote-https) so nothing keeps writing."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                       capture_output=True, check=False)
    else:
        try:
            os.killpg(proc.pid, 9)
        except OSError:
            proc.kill()
    try:
        proc.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


_GIT_SAFE = [
    "git",
    "-c", "core.symlinks=false",          # links become plain files (CM-053)
    "-c", "core.protectNTFS=true",
    "-c", "protocol.allow=never",         # only https, no ext::, file::, ssh
    "-c", "protocol.https.allow=always",
]


def _run_git_clone(clone_url: str, dest: str, timeout: int) -> None:
    """Shallow clone with a hard timeout (GitPython cannot time out on Windows: its
    kill_after_timeout is unsupported there) and without GitPython's %VAR% expansion."""
    _run_git(["clone", "--depth", "1", "--single-branch", "--no-tags", "--quiet", "--", clone_url, dest],
             cwd=None, timeout=timeout)


def refresh_clone(repo_path: str) -> str | None:
    """Update a clone to the remote's latest commit before re-indexing (CM-042).

    Shallow fetch of the cloned branch, then a hard reset to it. Returns None on success,
    or a notice when the clone could not be updated (the existing copy is indexed).
    """
    timeout = get_settings().clone_timeout_seconds
    try:
        _run_git(["fetch", "--depth", "1", "--no-tags", "--quiet", "origin"], cwd=repo_path, timeout=timeout)
        _run_git(["reset", "--hard", "--quiet", "FETCH_HEAD"], cwd=repo_path, timeout=timeout)
    except (CloneFailed, CloneTimeout, OSError) as error:
        logger.warning("Refreshing %s failed: %s", os.path.basename(repo_path), type(error).__name__)
        return "The clone could not be updated from GitHub; the existing copy was indexed."
    return None


def _run_git(args: list[str], cwd: str | None, timeout: int) -> None:
    """Run git with the hardened settings above, a clean environment and a hard timeout."""
    argv = _GIT_SAFE + args
    env = {k: v for k, v in os.environ.items() if k not in _SECRET_ENV}
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    windows = sys.platform == "win32"
    proc = subprocess.Popen(
        argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0,
        start_new_session=not windows,
    )
    try:
        _, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        raise CloneTimeout() from None
    if proc.returncode != 0:
        first = (err or b"").decode("utf-8", "replace").strip().splitlines()[:1]
        logger.warning("git %s failed (exit %s): %s", args[0], proc.returncode, first[0] if first else "")
        raise CloneFailed()


def _remove_tree(path: str) -> None:
    """Delete a directory tree; .git objects are read-only on Windows."""
    def _force(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)
    if os.path.lexists(path):
        shutil.rmtree(path, onerror=_force)


def clone_repository(repo_url: str) -> dict:
    """Clone https://github.com/<owner>/<repo> into repositories/<owner__repo> (CM-006, CM-078).

    The URL is parsed strictly before anything touches the disk (CM-099); the clone runs
    into a temporary directory that is checked against the size limits (CM-005) and only
    then renamed into place; any partial directory is removed. Error responses are
    generic; details go to the log only (CM-009).
    """
    try:
        repo = parse_github_url(repo_url)
        target = repo_dir(repo.repo_id, must_exist=False)
    except (InvalidRepoUrl, InvalidRepoId) as error:
        raise HTTPException(status_code=400, detail=str(error)) from None

    if target.exists():
        return {"status": "already_exists", "repo_id": repo.repo_id}

    root = repositories_root()
    root.mkdir(parents=True, exist_ok=True)
    partial = os.path.join(str(root), f".partial-{uuid.uuid4().hex}")
    settings = get_settings()
    try:
        _run_git_clone(repo.clone_url, partial, settings.clone_timeout_seconds)
        scan_repo(partial, read_content=False)  # raises RepoTooLarge
        os.replace(partial, target)
    except CloneTimeout:
        raise HTTPException(
            status_code=504,
            detail=f"Clone timed out after {settings.clone_timeout_seconds} s (GIT_CLONE_TIMEOUT_SECONDS).",
        ) from None
    except RepoTooLarge as error:
        raise HTTPException(status_code=413, detail=str(error)) from None
    except CloneFailed:
        raise HTTPException(status_code=502, detail=CLONE_FAILED) from None
    except OSError:
        error_id = new_error_id()
        logger.exception("Clone of %s failed (error id %s)", repo.repo_id, error_id)
        raise HTTPException(status_code=500, detail=f"Clone failed (error id {error_id}).") from None
    finally:
        _remove_tree(partial)

    return {"status": "cloned", "repo_id": repo.repo_id}


def _paths(batch: list[tuple[str, dict, str]]) -> str:
    """Files a batch came from, for log lines (paths only, never content)."""
    paths = sorted({payload["path"] for _, payload, _ in batch})
    return ", ".join(paths[:3]) + (f" and {len(paths) - 3} more" if len(paths) > 3 else "")


def index_repository(repo_path: str, on_progress=None):
    """Embed and store every chunk of a cloned repo, in batches (CM-034).

    on_progress(**counts) is called after the scan and after each file with
    total_files, processed_files, indexed_chunks, skipped_chunks (CM-013).
    A missing or rejected key, rate limiting or an outage stops the run with a typed
    GeminiError (CM-037, CM-039, CM-085); a batch Gemini refuses is skipped.
    """

    repo_name = os.path.basename(os.path.normpath(repo_path))
    # A fresh Qdrant has no collection; without it every upsert fails (CM-025).
    create_collection()
    scan = scan_repo(repo_path, display_root=f"repositories/{repo_name}")
    scanned_files = scan.files
    skipped_files: dict[str, int] = {}
    for item in scan.skipped:
        skipped_files[item["reason"]] = skipped_files.get(item["reason"], 0) + 1
    batch_size = max(1, get_settings().embedding_batch_size)

    counts = {"indexed": 0, "skipped": 0, "secret": 0}
    skipped_list = [{"path": item["path"].replace("\\", "/"), "reason": item["reason"]}
                    for item in scan.skipped][:200]
    deleted = [False]  # the repo's old points are removed just before the first new ones are stored
    last_error = None
    total_files = len(scanned_files)
    pending: list[tuple[str, dict, str]] = []  # (text, payload, point id) waiting for a batch

    def report(processed_files):
        if on_progress:
            on_progress(
                total_files=total_files,
                processed_files=processed_files,
                indexed_chunks=counts["indexed"],
                skipped_chunks=counts["skipped"],
                secret_chunks=counts["secret"],
                skipped_files=skipped_files,
                skipped_list=skipped_list,
            )

    def clear_old_points():
        if not deleted[0]:
            delete_repo_points(repo_name)  # re-index replaces, never appends (CM-012)
            deleted[0] = True

    def flush():
        nonlocal last_error
        if not pending:
            return
        batch = pending[:]
        pending.clear()
        try:
            vectors = embed_texts([text for text, _, _ in batch], DOCUMENT)
            clear_old_points()
            # strict: one vector per text, anything else is a bug and must not be hidden.
            for (_, payload, pid), vector in zip(batch, vectors, strict=True):
                store_embedding(payload, vector, point_id=pid)
                counts["indexed"] += 1
            logger.debug("Indexed %d chunks (total %d)", len(batch), counts["indexed"])
        except GeminiBadRequest as error:
            # Gemini refused this batch only: skip it and keep going.
            last_error = str(error)[:200]
            counts["skipped"] += len(batch)
            logger.warning("Skipping %d chunks from %s: %s", len(batch), _paths(batch), type(error).__name__)
        except GeminiError:
            # Missing/rejected key, quota or outage: no later batch can do better.
            raise
        except Exception as error:  # noqa: BLE001 - e.g. Qdrant upsert failure; counted, logged
            last_error = f"{type(error).__name__}: {str(error)[:200]}"
            counts["skipped"] += len(batch)
            logger.warning("Skipping %d chunks from %s: %s", len(batch), _paths(batch), type(error).__name__)

    report(0)

    for file_index, file_data in enumerate(scanned_files, start=1):
        position = 0  # piece number within the file, part of the point id
        for chunk in file_data.get("chunks", []):  # already sized by the chunker (CM-033)
            for text_chunk in [chunk["content"]]:
                if contains_redaction(text_chunk):
                    # The chunk contained a secret-looking value: never embedded (CM-030).
                    counts["secret"] += 1
                    continue
                position += 1
                pending.append((text_chunk, {
                    "file_name": file_data["file_name"],
                    "language": file_data["language"],
                    "repo_name": repo_name,
                    "path": file_data["path"],
                    "content": text_chunk,
                    # Piece metadata without the content (it is stored once, above).
                    "parsed": {k: chunk[k] for k in ("type", "name", "start_line", "end_line")},
                }, point_id(repo_name, file_data["path"], position, text_chunk)))
                if len(pending) >= batch_size:
                    flush()
        report(file_index)
    flush()
    if counts["indexed"] == 0 and counts["skipped"] == 0:
        clear_old_points()  # nothing indexable any more: do not keep stale points
    report(total_files)

    return {
        "status": "indexed",
        "total_files": total_files,
        "indexed_chunks": counts["indexed"],
        "skipped_chunks": counts["skipped"],
        "secret_chunks": counts["secret"],
        "skipped_files": skipped_files,
        "last_error": last_error,
    }


def format_source(payload: dict, score: float) -> dict:
    """One retrieved piece as /ask and /search return it (CM-026, CM-089).

    `relative_path` is the file's path inside its repository with "/" separators;
    `start_line`/`end_line` are the piece's own range (CM-033). The content is the whole
    piece: pieces are at most CHUNK_MAX_CHARS, so nothing is cut here.
    """
    parsed = payload.get("parsed") or {}
    repo = str(payload.get("repo_name") or "")
    path = str(payload.get("path") or "").replace("\\", "/")
    prefix = f"repositories/{repo}/"
    return {
        "score": score,
        "file_name": payload.get("file_name"),
        "language": payload.get("language"),
        "repo_name": repo,
        "path": path,
        "relative_path": path[len(prefix):] if repo and path.startswith(prefix) else path,
        "start_line": parsed.get("start_line"),
        "end_line": parsed.get("end_line"),
        "chunk_type": parsed.get("type"),
        "chunk_name": parsed.get("name"),
        "content": payload.get("content", ""),
    }


def search_repository(query, repo_name=None):
    query_embedding = generate_embedding(query)
    results = search_similar_chunks(query_embedding, repo_name=repo_name)
    return [format_source(result.payload or {}, result.score) for result in results]

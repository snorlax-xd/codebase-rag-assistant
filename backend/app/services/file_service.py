import os
import stat
from dataclasses import dataclass, field
from typing import Any

from app.config import get_settings
from app.services.chunker import chunk_file
from app.services.secret_filter import IGNORED_DIRECTORIES, redact_secrets, sensitive_reason

_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)

IGNORE_DIRECTORIES = {
    ".git",
    "node_modules",
    "__pycache__",
    "venv"
}

MAX_TEXT_FILE_BYTES = 250_000

SUPPORTED_EXTENSIONS = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".cpp": "C++",
    ".c": "C",
    ".h": "C/C++ Header",
    ".hpp": "C++ Header",
    ".go": "Go",
    ".rs": "Rust",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".json": "JSON",
    ".md": "Markdown",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".gradle": "Gradle",
    ".kt": "Kotlin"
}


class RepoTooLarge(Exception):
    """The repository exceeds a configured limit (CM-005). The message is safe to show."""


@dataclass
class ScanResult:
    files: list[dict[str, Any]] = field(default_factory=list)
    # One entry per skipped item: {"path": <display path>, "reason": <why>} (CM-053, CM-031).
    skipped: list[dict[str, str]] = field(default_factory=list)


def _entry_is_link(entry: os.DirEntry) -> bool:
    """Symlink or any reparse point, junctions included (os.path.islink misses junctions on 3.11)."""
    if entry.is_symlink():
        return True
    try:
        st = entry.stat(follow_symlinks=False)
    except OSError:
        return True
    return bool(getattr(st, "st_file_attributes", 0) & _REPARSE_POINT)


def scan_repo(repo_path: str, display_root: str | None = None, read_content: bool = True) -> ScanResult:
    """Walk a repository without ever following links or junctions, within the limits.

    `path` in each result is `display_root/<relative path>` when display_root is given,
    so absolute server paths never reach clients or stored payloads.
    Raises RepoTooLarge when the file count or total size limit is exceeded.
    read_content=False only applies the limits (used to check a fresh clone).
    """
    settings = get_settings()
    max_files = settings.max_scan_files
    max_total = settings.max_repo_bytes
    max_file = settings.max_text_file_bytes
    max_depth = settings.max_scan_depth
    ignored = IGNORE_DIRECTORIES | IGNORED_DIRECTORIES | settings.ignore_directories

    result = ScanResult()
    file_count = 0
    total_bytes = 0

    def shown(full: str) -> str:
        return os.path.join(display_root, os.path.relpath(full, repo_path)) if display_root else full

    stack: list[tuple[str, int]] = [(repo_path, 0)]
    while stack:
        directory, depth = stack.pop()
        try:
            with os.scandir(directory) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError:
            result.skipped.append({"path": shown(directory), "reason": "unreadable directory"})
            continue
        subdirs = []
        for entry in entries:
            if _entry_is_link(entry):
                result.skipped.append({"path": shown(entry.path), "reason": "link"})
                continue
            if entry.is_dir(follow_symlinks=False):
                if entry.name in ignored:
                    if entry.name != ".git":
                        result.skipped.append({"path": shown(entry.path), "reason": "ignored directory"})
                    continue
                if depth + 1 > max_depth:
                    result.skipped.append({"path": shown(entry.path), "reason": "too deep"})
                    continue
                subdirs.append((entry.path, depth + 1))
                continue
            if not entry.is_file(follow_symlinks=False):
                result.skipped.append({"path": shown(entry.path), "reason": "not a regular file"})
                continue

            file_count += 1
            if file_count > max_files:
                raise RepoTooLarge(f"Repository has more than {max_files} files (MAX_SCAN_FILES).")
            size = entry.stat(follow_symlinks=False).st_size
            total_bytes += size
            if total_bytes > max_total:
                raise RepoTooLarge(f"Repository is larger than {max_total} bytes (MAX_REPO_BYTES).")

            reason = sensitive_reason(entry.name)
            if reason:
                # Never read: keys, env files, credential stores, lockfiles (CM-030).
                result.skipped.append({"path": shown(entry.path), "reason": reason})
                continue

            file_extension = os.path.splitext(entry.name)[1]
            if not read_content or file_extension not in SUPPORTED_EXTENSIONS:
                continue

            file_data: dict[str, Any] = {
                "file_name": entry.name,
                "language": SUPPORTED_EXTENSIONS[file_extension],
                "path": shown(entry.path),
                "size": size,
            }
            if size > max_file:
                file_data["chunks"] = []
                result.skipped.append({"path": file_data["path"], "reason": "too large"})
                result.files.append(file_data)
                continue
            try:
                with open(entry.path, "r", encoding="utf-8-sig") as source_file:
                    source_code = source_file.read()
            except UnicodeDecodeError:
                file_data["chunks"] = []
                result.skipped.append({"path": file_data["path"], "reason": "not UTF-8"})
                result.files.append(file_data)
                continue
            except OSError:
                file_data["chunks"] = []
                result.skipped.append({"path": file_data["path"], "reason": "unreadable"})
                result.files.append(file_data)
                continue

            # Secret-looking values never leave this function (CM-030).
            source_code, secrets = redact_secrets(source_code)
            if secrets:
                file_data["secrets_redacted"] = secrets
            file_data["content"] = source_code
            # Pieces per language with their own line ranges (CM-033).
            file_data["chunks"] = chunk_file(source_code, file_data["language"], entry.name)
            result.files.append(file_data)
        # Depth-first, in name order.
        stack.extend(reversed(subdirs))
    return result


def scan_repository(repo_path: str, display_root: str | None = None) -> list[dict[str, Any]]:
    """Files of a repository (see scan_repo); kept for existing callers."""
    return scan_repo(repo_path, display_root=display_root).files

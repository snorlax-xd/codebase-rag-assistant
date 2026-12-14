"""Keep secrets in cloned repositories away from Gemini, Qdrant and API responses (CM-030).

1. Files skipped by name (never read): environment files, keys and certificates,
   credential stores, lockfiles (they embed registry tokens and add nothing to retrieval).
2. Every other file is redacted when read: values matching known secret formats are
   replaced with REDACTED. The indexer never embeds a chunk that contains REDACTED.

The patterns aim at real-looking secrets, not at every word "token": an assignment is
only treated as a secret when its value is a literal of 8+ characters that contains a
digit and is not a call, an index, an attribute or a ${...}/{{...}} placeholder.
"""
from __future__ import annotations

import re

REDACTED = "[REDACTED-SECRET]"

_SENSITIVE_NAMES = {
    ".env", ".npmrc", ".pypirc", ".netrc", "_netrc", ".git-credentials", ".htpasswd",
    "credentials", "credentials.json", "credentials.yml", "credentials.yaml",
    "secrets.json", "secrets.yml", "secrets.yaml", "service-account.json",
}
_SENSITIVE_PREFIXES = (".env.", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519")
_SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore", ".jks", ".ppk", ".kdbx")
_LOCKFILES = {
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb",
    "poetry.lock", "pipfile.lock", "uv.lock", "composer.lock", "cargo.lock", "go.sum", "gemfile.lock",
}
# Build output and vendored code: never useful for retrieval, often huge.
IGNORED_DIRECTORIES = {
    ".git", "node_modules", "__pycache__", "venv", ".venv", "env", "dist", "build", "out",
    ".next", "target", "vendor", "third_party", "bower_components", "coverage",
    ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".gradle", ".idea",
}


def sensitive_reason(file_name: str) -> str | None:
    """'sensitive file' or 'lockfile' when a file must not be read, else None."""
    name = file_name.lower()
    if name in _LOCKFILES:
        return "lockfile"
    if (name in _SENSITIVE_NAMES or name.startswith(_SENSITIVE_PREFIXES)
            or name.endswith(_SENSITIVE_SUFFIXES)):
        return "sensitive file"
    return None


_NAME = (
    r"[\w.-]*(?:api[_-]?key|apikey|secret|token|passw(?:or)?d|pwd|private[_-]?key"
    r"|access[_-]?key|client[_-]?secret)[\w.-]*"
)
_LITERAL = r"(?=[^\s'\"]*\d)(?!\$\{|\{\{|<)[^\s'\"#()\[\]{},;]{8,}"

# (pattern, group to replace: 0 = whole match, "v" = the value only)
_PATTERNS: list[tuple[re.Pattern[str], int | str]] = [
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.S), 0),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), 0),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), 0),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{22,}\b"), 0),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"), 0),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b"), 0),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), 0),
    # credentials inside a URL: scheme://user:password@host
    (re.compile(r"(?P<pre>\b[a-z][a-z0-9+.-]*://[^/\s:@]+:)(?P<v>[^/\s@]+)(?=@)", re.I), "v"),
    # tokens in query strings
    (re.compile(r"[?&](?:token|access_token|api_key|apikey|key|secret|password|sig)=(?P<v>[^&\s'\"]{6,})", re.I), "v"),
    # quoted assignment: api_key = "abc123...", "password": "x1y2..."
    (re.compile(rf"(?i)\b{_NAME}['\"]?\s*[:=]\s*(?P<q>['\"])(?P<v>{_LITERAL})(?P=q)"), "v"),
    # unquoted key: value / KEY=value at the end of a line (YAML, .ini, shell)
    (re.compile(rf"(?im)^\s*{_NAME}\s*[:=]\s*(?P<v>{_LITERAL})\s*$"), "v"),
]


def redact_secrets(text: str) -> tuple[str, int]:
    """Text with secret-looking values replaced by REDACTED, and how many were replaced."""
    count = 0
    for pattern, group in _PATTERNS:
        def _sub(m: re.Match[str], group: int | str = group) -> str:  # bind this pattern's group
            nonlocal count
            count += 1
            if group == 0:
                return REDACTED
            start, end = m.span(group)
            return m.group(0)[: start - m.start()] + REDACTED + m.group(0)[end - m.start():]
        text = pattern.sub(_sub, text)
    return text, count


def contains_redaction(text: str) -> bool:
    return REDACTED in text

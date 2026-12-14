"""Shared harness for the Step 6 repository-handling security tests.

Guarantees (asserted where possible):
- No network: any socket connect to a non-loopback address, or to the real
  Qdrant/backend ports, raises; `requests` is disabled (the embedding service uses it).
- Qdrant and Gemini clients are mocks; the Qdrant collection name is replaced
  with SAFE_COLLECTION and every test asserts `codebase_chunks` was never used.
- Every test runs with cwd = a pytest tmp_path, so the app's relative
  `repositories/` directory and all canaries live in temp directories.

Convention: a test asserts the *secure* behaviour. Where app code at 334fd2b
is vulnerable the test is marked xfail(strict=True) with the issue ID, so the
suite is green today, and an XPASS (fixed) fails loudly until the marker is
removed - at which point it is a regression test.
"""
import os
import socket
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND = REPO_ROOT / "backend"
sys.dont_write_bytecode = True
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

os.environ["GOOGLE_API_KEY"] = "dummy-not-a-real-key"
os.environ["QDRANT_HOST"] = "127.0.0.1"
os.environ["QDRANT_PORT"] = "1"
os.environ["GIT_TERMINAL_PROMPT"] = "0"

SAFE_COLLECTION = "cm_audit_step6_never_real"
FORBIDDEN_COLLECTION = "codebase_chunks"
CANARY = "CANARY-OUTSIDE-7f3a9c"
PARENT_CANARY = "PARENT-DIR-CANARY-41b2"

# ---------------------------------------------------------------- no network
_BLOCKED_LOCAL_PORTS = {3000, 6333, 6334, 8000}
_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex


def _check(address):
    if isinstance(address, tuple):
        host, port = address[0], address[1]
        if host not in ("127.0.0.1", "::1", "localhost") or port in _BLOCKED_LOCAL_PORTS:
            raise RuntimeError(f"network blocked in audit tests: {address!r}")


def _guarded_connect(self, address):
    _check(address)
    return _real_connect(self, address)


def _guarded_connect_ex(self, address):
    _check(address)
    return _real_connect_ex(self, address)


socket.socket.connect = _guarded_connect
socket.socket.connect_ex = _guarded_connect_ex

import requests  # noqa: E402


def _no_requests(*a, **k):
    raise RuntimeError("requests disabled in audit tests (no Gemini calls)")


requests.Session.request = _no_requests

# ------------------------------------------------- mock Qdrant + Gemini clients
import qdrant_client  # noqa: E402
from google import genai  # noqa: E402

QDRANT_MOCK = mock.MagicMock(name="QdrantClient()")
qdrant_client.QdrantClient = mock.MagicMock(name="QdrantClient", return_value=QDRANT_MOCK)
genai.Client = mock.MagicMock(name="genai.Client")

from app.main import app  # noqa: E402
from app.api import repo_api  # noqa: E402
from app.services import file_service, qdrant_service, repo_service  # noqa: E402

assert qdrant_service.client is QDRANT_MOCK, "Qdrant client must be the mock"
qdrant_service.COLLECTION_NAME = SAFE_COLLECTION


def evidence(label, **fields):
    """Print one machine-greppable evidence line (run pytest with -s to see it)."""
    parts = " | ".join(f"{k}={v!r}" for k, v in fields.items())
    print(f"\nEVIDENCE | {label} | {parts}")


@pytest.fixture(autouse=True)
def _fresh_limits():
    """Request limits are process-wide counters; every test starts with none used."""
    from app import limits
    limits.reset()
    yield
    limits.reset()


@pytest.fixture(autouse=True)
def _fresh_settings():
    """Settings are read from the environment once per get_settings() cache; tests that
    monkeypatch.setenv() a limit get a fresh Settings object."""
    from app.config import get_settings
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _qdrant_guard():
    QDRANT_MOCK.reset_mock()
    yield
    for call in QDRANT_MOCK.mock_calls:
        flat = [str(a) for a in call.args] + [str(v) for v in call.kwargs.values()]
        assert FORBIDDEN_COLLECTION not in flat, f"test touched {FORBIDDEN_COLLECTION}: {call}"
    assert qdrant_service.COLLECTION_NAME == SAFE_COLLECTION


@pytest.fixture
def ws(tmp_path, monkeypatch):
    """tmp/work (cwd) -> repositories/legit ; tmp/outside/canary_secret.py."""
    work = tmp_path / "work"
    repos = work / "repositories"
    legit = repos / "legit"
    legit.mkdir(parents=True)
    (legit / "app.py").write_text("def hello():\n    return 'legit'\n", encoding="utf-8")
    other = repos / "other_repo"
    other.mkdir()
    (other / "other.md").write_text("OTHER-REPO-CONTENT\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "canary_secret.py").write_text(f"SECRET = '{CANARY}'\n", encoding="utf-8")
    # Non-Python file: indexed as one raw chunk (module-level .py code is dropped, CM-033).
    (outside / "canary_notes.md").write_text(f"notes {CANARY}\n", encoding="utf-8")
    (work / "parent_note.md").write_text(PARENT_CANARY + "\n", encoding="utf-8")
    monkeypatch.chdir(work)
    return SimpleNamespace(tmp=tmp_path, work=work, repos=repos, legit=legit, outside=outside)


@pytest.fixture
def captured(monkeypatch):
    """Mock embedding + Qdrant store used by index_repository; capture payloads."""
    calls = SimpleNamespace(embedded=[], stored=[], batches=[], task_types=set(), ids=[])

    def fake_embed(text):
        calls.embedded.append(text)
        return [0.0] * 8

    def fake_embed_texts(texts, task_type):
        """Batched embeddings used by index_repository (Section C1)."""
        calls.batches.append(list(texts))
        calls.task_types.add(task_type)
        return [fake_embed(t) for t in texts]

    def fake_store(payload, embedding, point_id=None):
        calls.stored.append(payload)
        calls.ids.append(point_id)
        return {"status": "stored"}

    monkeypatch.setattr(repo_service, "generate_embedding", fake_embed)
    monkeypatch.setattr(repo_service, "embed_texts", fake_embed_texts)
    monkeypatch.setattr(repo_service, "store_embedding", fake_store)
    return calls


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as c:
        yield c

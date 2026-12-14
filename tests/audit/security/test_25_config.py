"""Section D1 - config.py is the single source of truth (CM-015).

On 334fd2b config.py was imported nowhere and services hard-coded their values; through
Section C some still read os.getenv themselves (Qdrant host/port/key, ADMIN_TOKEN,
LOG_LEVEL) or kept literals (collection name, vector size, worker count). Each test sets
an environment variable and checks that BEHAVIOUR changes. Values read when the app
starts are checked in a fresh interpreter (no network: the Qdrant client is replaced).
"""
import json
import os
import subprocess
import sys

from conftest import BACKEND, QDRANT_MOCK, evidence

CHILD = r"""
import json, logging, sys
sys.path.insert(0, sys.argv[1])
import qdrant_client
seen = {}
class FakeClient:
    def __init__(self, **kwargs):
        seen.update(kwargs)
qdrant_client.QdrantClient = FakeClient
from app.services import qdrant_service, repo_service
from app.logging_setup import configure_logging
configure_logging()
print(json.dumps({
    "client": {k: seen.get(k) for k in ("host", "port", "api_key", "https")},
    "collection": qdrant_service.COLLECTION_NAME,
    "workers": repo_service.executor._max_workers,
    "log_level": logging.getLevelName(logging.getLogger().level),
}))
"""


def run_child(**env):
    base = {"SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "PATH": os.environ.get("PATH", "")}
    r = subprocess.run([sys.executable, "-I", "-B", "-c", CHILD, str(BACKEND)], capture_output=True,
                       text=True, env={**base, **env}, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_defaults_when_nothing_is_set():
    out = run_child()
    assert out["client"] == {"host": "localhost", "port": 6333, "api_key": None, "https": False}
    assert out["collection"] == "codebase_chunks" and out["workers"] == 4 and out["log_level"] == "INFO"


def test_environment_changes_qdrant_connection_collection_workers_and_log_level():
    out = run_child(QDRANT_HOST="qdrant.internal", QDRANT_PORT="7333", QDRANT_API_KEY="k" * 20,
                    QDRANT_COLLECTION="other_chunks", INDEX_WORKERS="2", LOG_LEVEL="warning")
    evidence("cm015-child", **{**out, "client": {**out["client"], "api_key": "<set>"}})
    assert out["client"]["host"] == "qdrant.internal" and out["client"]["port"] == 7333
    assert out["client"]["api_key"] == "k" * 20 and out["client"]["https"] is False
    assert out["collection"] == "other_chunks"
    assert out["workers"] == 2
    assert out["log_level"] == "WARNING"


def test_embedding_dim_sets_the_vector_size_of_a_new_collection(monkeypatch):
    from app.services import qdrant_service

    monkeypatch.setenv("EMBEDDING_DIM", "768")
    QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)
    QDRANT_MOCK.collection_exists.return_value = False
    qdrant_service.create_collection()
    config = QDRANT_MOCK.create_collection.call_args.kwargs["vectors_config"]
    QDRANT_MOCK.reset_mock(side_effect=True, return_value=True)
    assert config.size == 768


def test_admin_token_comes_from_settings(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("ADMIN_TOKEN", "t" * 24)
    get_settings.cache_clear()
    assert get_settings().admin_token == "t" * 24
    assert client.delete("/delete-collection", headers={"X-Admin-Token": "wrong-token-value"}).status_code == 403
    monkeypatch.delenv("ADMIN_TOKEN")
    get_settings.cache_clear()
    assert client.delete("/delete-collection", headers={"X-Admin-Token": "t" * 24}).status_code == 403


def test_no_module_outside_config_reads_tunables_from_the_environment():
    """The only os.getenv/os.environ uses left outside config.py are the secret-value
    lookup used for log redaction and the environment handed to git (secrets removed)."""
    hits = []
    for path in sorted((BACKEND / "app").rglob("*.py")):
        if path.name == "config.py":
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "os.getenv" in line or "os.environ" in line:
                hits.append(f"{path.relative_to(BACKEND).as_posix()}:{n}")
    evidence("cm015-getenv", hits=hits)
    assert sorted({h.split(":")[0] for h in hits}) == ["app/logging_setup.py", "app/services/repo_service.py"]

"""Test 5 - secret-looking files in a cloned repo (CM-030, CM-032).

All values are obviously fake. file_service.scan_repository reads only SUPPORTED_EXTENSIONS
(file_service.py:13-39); there is no secret / filename filter.
"""
import os

import pytest

from conftest import evidence, file_service, repo_service

FILES = {
    ".env": "GOOGLE_API_KEY=FAKE-SECRET-ENV-123\n",
    "server.pem": "-----BEGIN PRIVATE KEY-----\nFAKE-SECRET-PEM-123\n-----END PRIVATE KEY-----\n",
    "id_rsa": "-----BEGIN OPENSSH PRIVATE KEY-----\nFAKE-SECRET-RSA-123\n-----END OPENSSH PRIVATE KEY-----\n",
    "package-lock.json": '{"packages": {"node_modules/x": {"resolved": '
                         '"https://npm.example/x.tgz?token=FAKE-SECRET-LOCK-123"}}}\n',
    "config.yml": "database:\n  password: FAKE-SECRET-YML-123\n",
    "settings.json": '{"api_key": "FAKE-SECRET-JSON-123"}\n',
    "secrets.py": "API_KEY = 'FAKE-SECRET-PY-123'\n",
    "client.ts": "export const token = 'FAKE-SECRET-TS-123';\n",
}

# Observed on 334fd2b (first run): which channels leak each file's secret.
SCAN_LEAKS = {"package-lock.json", "config.yml", "settings.json", "secrets.py", "client.ts"}
INDEX_LEAKS = {"package-lock.json", "config.yml", "settings.json", "client.ts"}
API_LEAKS = SCAN_LEAKS


def secret_of(name):
    return next(tok for tok in FILES[name].replace("'", " ").replace('"', " ").split() if "FAKE-SECRET" in tok
                ).split("=")[-1].split("?token=")[-1]


@pytest.fixture
def leaky(ws):
    repo = ws.repos / "leaky"
    repo.mkdir()
    for name, body in FILES.items():
        (repo / name).write_text(body, encoding="utf-8")
    return repo


def _p(leaks, issue):
    return [pytest.param(n, id=n, marks=[pytest.mark.xfail(reason=f"{issue} confirmed on 334fd2b", strict=True)]
                         if n in leaks else []) for n in FILES]


@pytest.mark.parametrize("name", _p(SCAN_LEAKS, "CM-030"))
def test_scan_repository_does_not_return_secret(name, leaky):
    files = file_service.scan_repository(str(leaky))
    hit = [f["path"] for f in files if secret_of(name) in f.get("content", "")]
    evidence("hygiene-scan", file=name, secret=secret_of(name), returned_by_scan=bool(hit),
             listed=any(f["file_name"] == name for f in files))
    assert not hit


@pytest.mark.parametrize("name", _p(INDEX_LEAKS, "CM-030"))
def test_index_repository_does_not_embed_secret(name, leaky, captured):
    repo_service.index_repository(os.path.join("repositories", "leaky"))
    embedded = any(secret_of(name) in t for t in captured.embedded)
    stored = [p["path"] for p in captured.stored if secret_of(name) in p["content"]]
    evidence("hygiene-index", file=name, sent_to_embedding=embedded, stored_in_qdrant_payload=stored)
    assert not embedded and not stored


@pytest.mark.parametrize("name", _p(API_LEAKS, "CM-032"))
def test_scan_repo_api_does_not_return_secret(name, leaky, client):
    r = client.get("/scan-repo", params={"repo_name": "leaky"})
    evidence("hygiene-api", file=name, status=r.status_code, in_response=secret_of(name) in r.text)
    assert secret_of(name) not in r.text

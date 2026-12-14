"""Test 5 - secret-looking files in a cloned repo (CM-030, CM-032).

All values are obviously fake. On 334fd2b there was no secret / filename filter (CM-030).
Since Section A2 sensitive files and lockfiles are skipped by name, secret-looking values are
redacted when a file is read, and chunks that contained one are never embedded.
"""
import os

import pytest

from conftest import evidence, file_service, repo_service


# Secret-shaped fixtures are assembled at runtime from fragments, so the source files never
# contain a string that a secret scanner (e.g. GitHub push protection) matches; the code
# under test still receives the full, correctly shaped (fake) value.
def _pem(kind: str, body: str) -> str:
    return "-----" + "BEGIN " + kind + "PRIVATE " + "KEY-----\n" + body + "\n-----" + "END " + kind + "PRIVATE " + "KEY-----"


FAKE_GOOGLE_KEY = "".join(["AI", "za", "Sy", "A", "1234567890", "abcdefghij", "klmnopqrstuv"])
FAKE_GITHUB_TOKEN = "".join(["gh", "p_", "abcdefghijklmnopqrstuvwxyz", "0123456789"])
FAKE_AWS_KEY_ID = "".join(["AK", "IA", "ABCDEFGHIJKLMNOP"])

FILES = {
    ".env": "GOOGLE_API_KEY=FAKE-SECRET-ENV-123\n",
    "server.pem": _pem("", "FAKE-SECRET-PEM-123") + "\n",
    "id_rsa": _pem("OPENSSH ", "FAKE-SECRET-RSA-123") + "\n",
    "package-lock.json": '{"packages": {"node_modules/x": {"resolved": '
                         '"https://npm.example/x.tgz?token=FAKE-SECRET-LOCK-123"}}}\n',
    "config.yml": "database:\n  password: FAKE-SECRET-YML-123\n",
    "settings.json": '{"api_key": "FAKE-SECRET-JSON-123"}\n',
    "secrets.py": "API_KEY = 'FAKE-SECRET-PY-123'\n",
    "client.ts": "export const token = 'FAKE-SECRET-TS-123';\n",
}

# Observed on 334fd2b (first run): which channels leaked each file's secret (all fixed in A2).
LEAKED_ON_334FD2B = {"scan": {"package-lock.json", "config.yml", "settings.json", "secrets.py", "client.ts"},
                     "index": {"package-lock.json", "config.yml", "settings.json", "client.ts"}}
SCAN_LEAKS: set = set()
INDEX_LEAKS: set = set()
API_LEAKS: set = set()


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
    r = client.get("/repo-files", params={"repo_name": "leaky"})
    evidence("hygiene-api", file=name, status=r.status_code, in_response=secret_of(name) in r.text)
    assert secret_of(name) not in r.text


def test_sensitive_files_and_lockfiles_are_skipped_with_a_reason(leaky):
    result = file_service.scan_repo(str(leaky))
    reasons = {x["path"].split(os.sep)[-1]: x["reason"] for x in result.skipped}
    evidence("hygiene-skips", reasons=reasons)
    for name in (".env", "server.pem", "id_rsa"):
        assert reasons.get(name) == "sensitive file"
    assert reasons.get("package-lock.json") == "lockfile"
    assert all(f["file_name"] != "package-lock.json" for f in result.files)


def test_index_status_counts_withheld_chunks_and_skipped_files(ws, leaky, client, captured):
    from app.services import index_status
    index_status.clear()
    r = client.post("/index-repo", params={"repo_name": "leaky"})
    assert r.status_code == 200
    s = client.get("/index-status", params={"repo_name": "leaky"}).json()
    evidence("hygiene-status", status=s)
    assert s["secret_chunks"] >= 3            # config.yml, settings.json, client.ts (+ secrets.py)
    assert s["skipped_files"]["sensitive file"] == 3 and s["skipped_files"]["lockfile"] == 1


@pytest.mark.parametrize("code", [
    "token = get_token()\n",
    "api_key = settings.api_key\n",
    "password = os.environ['DB_PASSWORD']\n",
    "const secret = process.env.SECRET;\n",
    "def tokenize(text):\n    return text.split()\n",
    "url: ${API_URL}\npassword: ${DB_PASSWORD}\n",
])
def test_ordinary_code_is_not_redacted(code):
    from app.services.secret_filter import redact_secrets
    assert redact_secrets(code) == (code, 0)


@pytest.mark.parametrize("text", [
    "aws_key = '" + FAKE_AWS_KEY_ID + "'",
    "key: " + FAKE_GOOGLE_KEY,
    "gh = '" + FAKE_GITHUB_TOKEN + "'",
    "DATABASE_URL=postgres://user:hunter22@db.example/x",
    "curl https://api.example/x?access_token=abc123def456",
    _pem("RSA ", "MIIEabc"),
])
def test_known_secret_formats_are_redacted(text):
    from app.services.secret_filter import REDACTED, redact_secrets
    out, n = redact_secrets(text)
    assert n >= 1 and REDACTED in out

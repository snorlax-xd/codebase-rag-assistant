"""Section A2 / decision D3 - /scan-repo replaced by /repo-files and /repo-file (CM-032).

/repo-files lists files (path, language, size, lines, imports) without any content.
/repo-file returns ONE file, after validating the relative path like a repo id:
no absolute/drive/UNC/'..' parts, no link or junction on the way, contained in the
repository, a regular supported UTF-8 file within the size cap, not a sensitive file;
secret-looking values are redacted.
"""
import os
import subprocess
import sys

import pytest

from conftest import CANARY, evidence


@pytest.fixture
def repo(ws):
    r = ws.repos / "files"
    (r / "src").mkdir(parents=True)
    (r / "src" / "main.py").write_text("from utils import helpers\nimport os\n\ndef run():\n    return 1\n",
                                       encoding="utf-8")
    (r / "web").mkdir()
    (r / "web" / "app.ts").write_text('import x from "./lib/x";\nconst y = require("y-pkg");\n', encoding="utf-8")
    (r / "config.yml").write_text("db:\n  password: FAKE-PASS-12345\n", encoding="utf-8")
    (r / ".env").write_text("TOKEN=FAKE-ENV-999\n", encoding="utf-8")
    (r / "big.md").write_bytes(b"z" * 250_001)
    (r / "latin1.md").write_bytes("caf\xe9".encode("latin-1"))
    (r / "image.png").write_bytes(b"\x89PNG")
    return r


def test_scan_repo_route_is_gone(repo, client):
    assert client.get("/scan-repo", params={"repo_name": "files"}).status_code == 404


def test_repo_files_lists_without_content(repo, client):
    r = client.get("/repo-files", params={"repo_name": "files"})
    body = r.json()
    evidence("repo-files", status=r.status_code, files=body.get("files"))
    assert r.status_code == 200
    by_path = {f["path"]: f for f in body["files"]}
    assert set(by_path) == {"repositories/files/big.md", "repositories/files/config.yml",
                            "repositories/files/latin1.md", "repositories/files/src/main.py",
                            "repositories/files/web/app.ts"}
    assert all("content" not in f and "parsed" not in f for f in body["files"])
    main = by_path["repositories/files/src/main.py"]
    assert main["language"] == "Python" and main["lines"] == 5 and main["size"] > 0
    assert main["imports"] == ["utils.helpers", "os"]
    assert by_path["repositories/files/web/app.ts"]["imports"] == ["./lib/x", "y-pkg"]
    assert "FAKE-PASS-12345" not in r.text
    assert {"path": "repositories/files/.env", "reason": "sensitive file"} in body["skipped"]


def test_repo_file_returns_one_file(repo, client):
    r = client.get("/repo-file", params={"repo_name": "files", "path": "src/main.py"})
    assert r.status_code == 200
    assert r.json() == {"path": "src/main.py", "language": "Python", "size": os.path.getsize(repo / "src" / "main.py"),
                        "content": (repo / "src" / "main.py").read_text(encoding="utf-8")}


def test_repo_file_redacts_secrets(repo, client):
    r = client.get("/repo-file", params={"repo_name": "files", "path": "config.yml"})
    assert r.status_code == 200 and "FAKE-PASS-12345" not in r.text and "REDACTED" in r.text


@pytest.mark.parametrize("path", [
    "../files/src/main.py", "..\\files\\src\\main.py", "src/../../files/src/main.py", "src/../main.py",
    "/etc/passwd", "C:\\Windows\\win.ini", "C:src\\main.py", "\\\\host\\share\\x", "\\\\?\\C:\\x",
    "src/main.py:stream", "src/main.py::$DATA", "src/main.py.", "src/main.py ", "NUL", "src/CON.py",
    "", ".", "src//main.py", "src/./main.py", "a" * 600,
])
def test_repo_file_rejects_hostile_paths(path, repo, client):
    r = client.get("/repo-file", params={"repo_name": "files", "path": path})
    evidence("repo-file-hostile", path=path[:60], status=r.status_code, body=r.text[:80])
    assert r.status_code in (400, 422) and "def run" not in r.text


@pytest.mark.parametrize("path,status", [
    (".env", 403), ("big.md", 413), ("latin1.md", 415), ("image.png", 415), ("missing.py", 404),
])
def test_repo_file_refuses_unavailable_files(path, status, repo, client):
    r = client.get("/repo-file", params={"repo_name": "files", "path": path})
    evidence("repo-file-refused", path=path, status=r.status_code, body=r.text[:80])
    assert r.status_code == status and "FAKE-ENV-999" not in r.text


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are Windows-only")
def test_repo_file_does_not_follow_a_junction_inside_the_repo(repo, ws, client):
    link = repo / "jdir"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(ws.outside)], capture_output=True, check=True)
    try:
        r = client.get("/repo-file", params={"repo_name": "files", "path": "jdir/canary_notes.md"})
        evidence("repo-file-junction", status=r.status_code, body=r.text[:80])
        assert r.status_code == 400 and CANARY not in r.text
    finally:
        os.rmdir(link)


def test_import_extraction_per_language():
    from app.services.imports import extract_imports
    py = "from . import a, b as c\nfrom x.y import *\nfrom m import (p,\n q)\nimport os, sys\n"
    assert extract_imports(py, "Python") == [".a", ".b", "x.y", "m.p", "m.q", "os", "sys"]
    js = "import a from './a';\nimport './side.css';\nexport { b } from \"../b\";\nconst c = require('c');\nawait import('./d');\n"
    assert extract_imports(js, "TypeScript") == ["./a", "./side.css", "../b", "c", "./d"]
    assert extract_imports("import x", "Markdown") == []

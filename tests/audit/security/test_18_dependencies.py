"""Section B - dependency guard (CM-019, CM-064, CM-065, CM-066, CM-018).

Fails when requirements drift from what Section B established: exact pins, a hash-checked
lockfile that matches the installed venv, patched minimum versions, removed packages
staying removed, and qdrant-client matching the Qdrant server version start-all.ps1 accepts.
"""
import re
from importlib.metadata import PackageNotFoundError, version

import pytest
from packaging.version import Version

from conftest import BACKEND, REPO_ROOT

REQ = (BACKEND / "requirements.txt").read_text(encoding="utf-8")
LOCK = (BACKEND / "requirements.lock").read_text(encoding="utf-8")
LOCKED = {k.lower().replace("_", "-"): v for k, v in re.findall(r"(?m)^([A-Za-z0-9_.-]+)==([^\s\\]+)", LOCK)}


def _lines(text):
    return [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]


def test_direct_dependencies_are_pinned_exactly():
    bad = [l for l in _lines(REQ) if not re.fullmatch(r"[A-Za-z0-9_.-]+==[A-Za-z0-9_.+-]+", l)]
    assert bad == []


def test_lockfile_has_hashes_for_every_package():
    blocks = re.split(r"(?m)^(?=[A-Za-z0-9_.-]+==)", LOCK)[1:]
    assert blocks and all("--hash=sha256:" in b for b in blocks)


def test_direct_dependencies_are_in_the_lockfile_at_the_same_version():
    for line in _lines(REQ):
        name, ver = line.split("==")
        assert LOCKED.get(name.lower().replace("_", "-")) == ver, line


def test_installed_venv_matches_the_lockfile():
    mismatched = []
    for name, ver in LOCKED.items():
        try:
            installed = version(name)
        except PackageNotFoundError:
            mismatched.append((name, ver, None))
            continue
        if installed != ver:
            mismatched.append((name, ver, installed))
    assert mismatched == []


@pytest.mark.parametrize("name,minimum", [
    ("starlette", "1.3.1"), ("urllib3", "2.8.0"), ("anyio", "4.14.2"), ("h2", "4.4.1"),
    ("hpack", "4.2.0"), ("certifi", "2026.10.18"), ("protobuf", "5.29.6"),
    ("pip", "26.2"), ("setuptools", "84.1.0"),
])
def test_patched_minimum_versions(name, minimum):
    assert Version(version(name)) >= Version(minimum)


@pytest.mark.parametrize("name", [
    "langchain", "langchain-core", "langgraph", "langgraph-sdk", "langgraph-checkpoint", "langsmith",
    "networkx", "python-dotenv", "GitPython", "gitdb", "smmap", "orjson", "grpcio-status",
])
def test_removed_packages_stay_removed(name):
    assert name.lower() not in LOCKED
    with pytest.raises(PackageNotFoundError):
        version(name)


def test_qdrant_client_matches_the_server_version_start_all_accepts():
    script = (REPO_ROOT / "audit" / "local" / "start-all.ps1").read_text(encoding="utf-8")
    expected = re.search(r"\$ExpectedQdrant = '(\d+)\.(\d+)\.'", script).groups()
    client = Version(version("qdrant-client"))
    assert (str(client.major), str(client.minor)) == expected

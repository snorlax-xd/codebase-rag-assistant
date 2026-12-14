"""Fix batch 1 - repository configuration for localhost-only use (no Docker is built or run).

CM-052: compose must publish ports on 127.0.0.1 only.
CM-024: compose must not carry the unused OLLAMA_HOST / ollama_data.
CM-054: the unused root requirements.txt must be gone.
"""
import yaml

from conftest import evidence

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _compose():
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))


def test_compose_ports_bound_to_loopback():
    published = {name: svc.get("ports", []) for name, svc in _compose()["services"].items()}
    evidence("compose-ports", published=published)
    for name, ports in published.items():
        for p in ports:
            assert str(p).startswith("127.0.0.1:"), f"{name} publishes {p!r} on all interfaces"


def test_compose_has_no_ollama_leftovers():
    c = _compose()
    env = {name: svc.get("environment", []) for name, svc in c["services"].items()}
    volumes = list((c.get("volumes") or {}).keys())
    evidence("compose-ollama", environment=env, volumes=volumes)
    assert not any("OLLAMA" in str(e) for e in env.values())
    assert "ollama_data" not in volumes


def test_root_requirements_txt_removed():
    assert not (ROOT / "requirements.txt").exists()
    assert (ROOT / "backend" / "requirements.txt").exists()  # the real one stays


# ---------------------------------------------------------- 5. .env.example (CM-079)
import re
import subprocess

import pytest

ENV_EXAMPLES = {
    "backend/.env.example": {"GOOGLE_API_KEY", "QDRANT_HOST", "QDRANT_PORT", "CORS_ORIGINS", "ALLOWED_HOSTS"},
    "frontend/codemind-ai/.env.example": {"NEXT_PUBLIC_API_URL"},
}
PLACEHOLDER_KEY = "your-gemini-api-key-here"


def _git_ignored(rel):
    # exit 0 = ignored, 1 = not ignored; --no-index also checks paths that are tracked
    return subprocess.run(["git", "check-ignore", "-q", "--no-index", rel], cwd=ROOT).returncode == 0


@pytest.mark.parametrize("rel", list(ENV_EXAMPLES))
def test_env_example_lists_variables_with_safe_values(rel):
    path = ROOT / rel
    assert path.exists(), f"{rel} missing"
    pairs = dict(re.findall(r"^([A-Z_][A-Z0-9_]*)=(.*)$", path.read_text(encoding="utf-8"), re.M))
    evidence("env-example", file=rel, names=sorted(pairs))
    assert ENV_EXAMPLES[rel] <= set(pairs)
    if "GOOGLE_API_KEY" in pairs:
        assert pairs["GOOGLE_API_KEY"] == PLACEHOLDER_KEY
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"AIza[0-9A-Za-z_-]{20,}", text)  # no real-looking Google key


@pytest.mark.parametrize("rel", list(ENV_EXAMPLES))
def test_env_example_is_not_git_ignored(rel):
    assert not _git_ignored(rel), f"{rel} would not be committed"


@pytest.mark.parametrize("rel", [".env", ".env.local", "backend/.env", "backend/.env.local",
                                 "frontend/codemind-ai/.env", "frontend/codemind-ai/.env.local"])
def test_real_env_files_are_git_ignored(rel):
    ignored = _git_ignored(rel)
    evidence("env-ignored", path=rel, ignored=ignored)
    assert ignored


# -------------------------------------------------- 6. Run-locally documentation (CM-080)
def test_run_locally_doc_covers_scripts_key_and_scope():
    doc = ROOT / "docs" / "RUN_LOCALLY.md"
    assert doc.exists(), "docs/RUN_LOCALLY.md missing"
    text = doc.read_text(encoding="utf-8")
    required = ["audit\\local\\start-all.ps1", "audit\\local\\stop-all.ps1", "audit\\local\\status.ps1",
                "CM_REAL_KEY", "GOOGLE_API_KEY", "localhost only", "http://localhost:3000"]
    missing = [r for r in required if r not in text]
    evidence("run-locally-doc", missing=missing)
    assert not missing
    assert not re.search(r"AIza[0-9A-Za-z_-]{20,}", text)
    for script in ("start-all.ps1", "stop-all.ps1", "status.ps1"):
        assert (ROOT / "audit" / "local" / script).exists()  # the doc points at real files


def test_compose_passes_the_gemini_key_from_the_environment():
    """CM-038 (config part): the backend service receives GOOGLE_API_KEY from the host
    environment / .env next to the compose file, never a literal value in the file.
    (Running Docker is out of scope; this checks the file.)"""
    env = _compose()["services"]["backend"]["environment"]
    entries = env if isinstance(env, list) else [f"{k}={v}" for k, v in env.items()]
    key = [e for e in entries if e.startswith("GOOGLE_API_KEY=")]
    evidence("cm038-compose-key", entry=key)
    assert key == ["GOOGLE_API_KEY=${GOOGLE_API_KEY:-}"]


def _config_env_names():
    src = (ROOT / "backend/app/config.py").read_text(encoding="utf-8")
    return sorted(set(re.findall(r'(?:_int_env|_float_env|_csv_env|os\.getenv)\(\s*"([A-Z0-9_]+)"', src)))


@pytest.mark.parametrize("doc", ["backend/.env.example", "docs/RUN_LOCALLY.md"])
def test_every_backend_setting_is_documented(doc):
    """CM-015: every variable config.py reads is listed in .env.example and RUN_LOCALLY.md."""
    names = _config_env_names()
    text = (ROOT / doc).read_text(encoding="utf-8")
    missing = [n for n in names if not re.search(rf"\b{n}\b", text)]
    evidence(f"cm015-doc-{Path(doc).name}", total=len(names), missing=missing)
    assert len(names) > 30 and missing == []


LOCAL_ARTEFACTS = [
    "backend/.venv/Scripts/python.exe", ".venv/x", "venv/x", ".mypy_cache/x", ".ruff_cache/x",
    ".pytest_cache/x", ".coverage", "htmlcov/index.html", "backend/coverage.xml",
    "frontend/codemind-ai/coverage/lcov.info", "frontend/codemind-ai/AGENTS.md",
    "frontend/codemind-ai/tsconfig.tsbuildinfo", "backend/repositories/o__r/a.py",
]


def test_local_artefacts_are_ignored_by_the_committed_gitignore(tmp_path):
    """CM-076, CM-021: judged with the committed .gitignore only, in a fresh repository, so
    a clone's own .git/info/exclude cannot hide a missing entry."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
    missing = [p for p in LOCAL_ARTEFACTS
               if subprocess.run(["git", "check-ignore", "-q", "--no-index", p], cwd=tmp_path).returncode != 0]
    evidence("cm076-gitignore", missing=missing)
    assert missing == []

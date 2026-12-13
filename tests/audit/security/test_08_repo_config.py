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

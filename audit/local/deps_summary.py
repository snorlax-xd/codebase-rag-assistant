"""Summary table for audit-deps.ps1: advisory counts from pip-audit and npm audit JSON.

pip-audit reports no severity, so Python rows show unique advisories (GHSA/PYSEC id,
de-duplicated), how many have no fixed release, and the highest fix version.
npm rows show npm's own severity. Usage: python deps_summary.py <out-dir>
"""
import json
import sys
from pathlib import Path


def pip_rows(path: Path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = []
    for dep in data.get("dependencies", []):
        vulns = dep.get("vulns") or []
        if not vulns:
            continue
        ids = set()
        for v in vulns:
            aliases = [v["id"], *v.get("aliases", [])]
            ghsa = [a for a in aliases if a.startswith("GHSA")]
            ids.add(ghsa[0] if ghsa else v["id"])
        fixes = sorted({f for v in vulns for f in v.get("fix_versions", [])})
        no_fix = len({v["id"] for v in vulns if not v.get("fix_versions")})
        rows.append((dep["name"], dep["version"], len(ids), no_fix, fixes[-1] if fixes else "-"))
    return rows


def main(out: Path):
    for name in ("pip-audit-requirements.json", "pip-audit-venv.json"):
        f = out / name
        if not f.exists():
            print(f"{name}: missing")
            continue
        rows = pip_rows(f)
        total = sum(r[2] for r in rows)
        print(f"{name}: {total} unique advisories in {len(rows)} packages")
        print(f"  {'package':24} {'version':12} {'adv':>4} {'no-fix':>6}  highest fix")
        for r in rows:
            print(f"  {r[0]:24} {r[1]:12} {r[2]:>4} {r[3]:>6}  {r[4]}")
        print()

    f = out / "npm-audit.json"
    if f.exists():
        data = json.loads(f.read_text(encoding="utf-8-sig"))
        meta = data["metadata"]["vulnerabilities"]
        print("npm audit: " + ", ".join(f"{k} {meta[k]}" for k in
                                      ("critical", "high", "moderate", "low", "info", "total")))
        print(f"  {'package':36} {'severity':9} {'direct':6}  fix")
        for pkg, v in sorted(data["vulnerabilities"].items()):
            fa = v["fixAvailable"]
            if isinstance(fa, dict):
                fa = f"{fa['name']}@{fa['version']}" + (" (MAJOR)" if fa.get("isSemVerMajor") else "")
            print(f"  {pkg:36} {v['severity']:9} {str(v['isDirect']):6}  {fa}")
    pc = out / "pip-check.txt"
    if pc.exists():
        print("\npip check: " + pc.read_text(encoding="utf-8-sig").strip().splitlines()[0])


if __name__ == "__main__":
    main(Path(sys.argv[1]))

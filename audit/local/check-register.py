"""Check the issue register (audit/ISSUES.md) for completeness (Section D closeout).

    python audit\\local\\check-register.py [--list]

Fails (exit 1) if any CM row
  - has no final status: the Status cell must start with fixed, partially fixed, deferred,
    not-applicable, duplicate or accepted (audit/FIX_RULES.md section 3);
  - lacks a severity or a type: the Severity cell must read "<Critical|High|Medium|Low> ·
    <confirmed vulnerability|potential vulnerability|weakness|bug|recommendation> ...";
    a duplicate row instead names the row it duplicates ("duplicate of CM-xxx");
  - is fixed or partially fixed without a commit hash (`abc1234`) in its Status;
  - is accepted without a date (YYYY-MM-DD) in its Status.
--list prints every partially fixed, deferred and accepted row with its reason.
"""
import re
import sys
from pathlib import Path

REGISTER = Path(__file__).resolve().parents[1] / "ISSUES.md"
STATUSES = ("partially fixed", "fixed", "deferred", "not-applicable", "duplicate", "accepted")
SEVERITIES = ("Critical", "High", "Medium", "Low")
TYPES = ("confirmed vulnerability", "potential vulnerability", "weakness", "bug", "recommendation")
HASH = re.compile(r"`[0-9a-f]{7,40}`")
DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")


def rows(text: str) -> list[dict[str, str]]:
    lines = text.splitlines()
    header = next(line for line in lines if line.startswith("| ID "))
    names = [c.strip() for c in header.strip("|").split("|")]
    out = []
    for line in lines:
        if line.startswith("| CM-"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            out.append(dict(zip(names, cells, strict=False)))
    return out


def problems(row: dict[str, str]) -> list[str]:
    status, severity = row.get("Status", ""), row.get("Severity", "")
    found = []
    kind = next((s for s in STATUSES if status.lower().startswith(s)), None)
    if kind is None:
        found.append(f"no final status ({status[:40] or 'empty'})")
    if kind == "duplicate" or severity.startswith("—"):
        if not re.search(r"duplicate of CM-\d{3}", status + " " + severity):
            found.append("duplicate without the row it duplicates")
    else:
        level = next((s for s in SEVERITIES if severity.startswith(s)), None)
        if level is None:
            found.append(f"no severity ({severity[:30] or 'empty'})")
        rest = severity.split("·", 1)[1].strip() if "·" in severity else ""
        if not any(rest.startswith(t) for t in TYPES):
            found.append(f"no type ({rest[:30] or 'empty'})")
    if kind in ("fixed", "partially fixed") and not HASH.search(status):
        found.append("fixed without a commit hash")
    if kind == "accepted" and not DATE.search(status):
        found.append("accepted without a date")
    return found


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]  # "·" on Windows consoles
    register = rows(REGISTER.read_text(encoding="utf-8"))
    failures = [(r["ID"], p) for r in register for p in problems(r)]
    counts: dict[str, int] = {}
    for r in register:
        kind = next((s for s in STATUSES if r.get("Status", "").lower().startswith(s)), "open")
        counts[kind] = counts.get(kind, 0) + 1
    print(f"{len(register)} rows: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    if "--list" in sys.argv:
        for r in register:
            status = r.get("Status", "")
            if status.lower().startswith(("partially fixed", "deferred", "accepted")):
                print(f"  {r['ID']} [{r.get('Severity', '')}] {status}")
    for row_id, problem in failures:
        print(f"FAIL {row_id}: {problem}")
    print("REGISTER OK" if not failures else f"REGISTER INCOMPLETE: {len(failures)} problem(s)")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())

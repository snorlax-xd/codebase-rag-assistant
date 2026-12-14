"""Line coverage of backend/app with the standard library only (Section D3, CM-049).

The coverage / pytest-cov packages are not installed in this environment, so this runs
pytest in-process under a line tracer limited to files inside backend/app.

    backend\\.venv\\Scripts\\python.exe audit\\local\\pycoverage.py <report.md> [pytest args]

Measured: every line of backend/app executed by the tests in this interpreter, including
worker threads. Not measured: code run in child interpreters (a few tests start a fresh
Python on purpose). Executable lines are the line numbers of every compiled code object,
the same basis coverage.py uses, so numbers are close to but not identical with it.
Exit code: pytest's.
"""
import os
import sys
import threading
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "backend" / "app"
TESTS = REPO / "tests" / "audit" / "security"
APP_PREFIX = os.path.normcase(str(APP))

executed: dict[str, set[int]] = {}


def _local(frame, event, _arg):
    if event == "line":
        executed.setdefault(frame.f_code.co_filename, set()).add(frame.f_lineno)
    return _local


def _global(frame, event, _arg):
    if event == "call" and os.path.normcase(frame.f_code.co_filename).startswith(APP_PREFIX):
        executed.setdefault(frame.f_code.co_filename, set()).add(frame.f_lineno)
        return _local
    return None


def executable_lines(path: Path) -> set[int]:
    lines: set[int] = set()
    stack = [compile(path.read_text(encoding="utf-8"), str(path), "exec")]
    while stack:
        code = stack.pop()
        lines.update(line for _, _, line in code.co_lines() if line is not None)
        stack.extend(c for c in code.co_consts if isinstance(c, types.CodeType))
    return lines


def _ranges(numbers: list[int]) -> str:
    out, start, prev = [], None, None
    for n in numbers + [None]:
        if start is not None and (n is None or n != prev + 1):
            out.append(str(start) if start == prev else f"{start}-{prev}")
            start = None
        if n is not None and start is None:
            start = n
        prev = n
    return ", ".join(out)


def report(out: Path) -> list[tuple[str, int, int]]:
    by_norm = {os.path.normcase(k): v for k, v in executed.items()}
    rows = []
    missing: dict[str, str] = {}
    for path in sorted(APP.rglob("*.py")):
        wanted = executable_lines(path)
        if not wanted:
            continue
        hit = wanted & by_norm.get(os.path.normcase(str(path)), set())
        rows.append((path.relative_to(REPO / "backend").as_posix(), len(hit), len(wanted)))
        missing[rows[-1][0]] = _ranges(sorted(wanted - hit))
    total_hit, total = sum(r[1] for r in rows), sum(r[2] for r in rows)
    lines = [
        "# Backend line coverage (audit/local/pycoverage.py)",
        "",
        f"Total: **{total_hit}/{total} lines = {100 * total_hit / total:.1f} %** "
        "(in-process tests; child-interpreter tests not counted)",
        "",
        "| Module | Lines hit | Lines | Coverage | Lines not run |",
        "|---|---:|---:|---:|---|",
    ]
    for name, hit, n in sorted(rows, key=lambda r: r[1] / r[2]):
        lines.append(f"| `{name}` | {hit} | {n} | {100 * hit / n:.1f} % | {missing[name]} |")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"backend coverage {100 * total_hit / total:.1f} % ({total_hit}/{total} lines) -> {out}")
    print("weakest:", ", ".join(f"{n} {100 * h / t:.0f}%" for n, h, t in sorted(rows, key=lambda r: r[1] / r[2])[:5]))
    return rows


def main() -> int:
    out = Path(sys.argv[1]).resolve()
    args = sys.argv[2:] or ["-q", "-p", "no:cacheprovider"]
    os.chdir(TESTS)
    sys.path.insert(0, str(TESTS))
    import pytest

    threading.settrace(_global)
    sys.settrace(_global)
    try:
        code = pytest.main(args)
    finally:
        sys.settrace(None)
        threading.settrace(None)  # type: ignore[arg-type]
    report(out)
    return int(code)


if __name__ == "__main__":
    sys.exit(main())

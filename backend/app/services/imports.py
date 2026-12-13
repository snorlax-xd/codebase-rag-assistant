"""Import targets per file, extracted on the backend so /repo-files never ships content (CM-032).

Raw targets in order of appearance, de-duplicated (e.g. "utils", "os", "./lib/x", "y-pkg");
the Architecture graph resolves them. Only Python and JavaScript/TypeScript are parsed.
"""
import re

MAX_IMPORTS_PER_FILE = 200

# Names: one line, or a parenthesised list that may span lines.
_PY_FROM = re.compile(r"^[ \t]*from[ \t]+(\.*[\w.]*)[ \t]+import[ \t]+(?:\(([^)]*)\)|([\w*][\w \t,*]*))", re.M)
_PY_IMPORT = re.compile(r"^[ \t]*import[ \t]+([\w.]+(?:[ \t]*,[ \t]*[\w.]+)*)", re.M)
_JS_FROM = re.compile(r"""^\s*(?:import|export)\b[^'"`;]*?\bfrom\s*['"]([^'"\s]+)['"]""", re.M)
_JS_SIDE_EFFECT = re.compile(r"""^\s*import\s*['"]([^'"\s]+)['"]""", re.M)
_JS_REQUIRE = re.compile(r"""\b(?:require|import)\s*\(\s*['"]([^'"\s]+)['"]\s*\)""")


def extract_imports(content: str, language: str) -> list[str]:
    found: list[tuple[int, str]] = []
    if language == "Python":
        # "from pkg import a, b as c" -> "pkg.a", "pkg.b" (a name may be a submodule);
        # "from pkg import *" -> "pkg"; "from . import x" -> ".x".
        for m in _PY_FROM.finditer(content):
            module = m.group(1)
            for raw in (m.group(2) or m.group(3) or "").split(","):
                name = raw.split(" as ")[0].strip()
                if not name:
                    continue
                target = module if name == "*" else (module + name if module.endswith(".") else f"{module}.{name}")
                found.append((m.start(), target))
        for m in _PY_IMPORT.finditer(content):
            found += [(m.start(), name.strip()) for name in m.group(1).split(",")]
    elif language in ("JavaScript", "TypeScript"):
        for pattern in (_JS_FROM, _JS_SIDE_EFFECT, _JS_REQUIRE):
            found += [(m.start(), m.group(1)) for m in pattern.finditer(content)]
    seen: list[str] = []
    for _, target in sorted(found):
        if target not in seen:
            seen.append(target)
    return seen[:MAX_IMPORTS_PER_FILE]

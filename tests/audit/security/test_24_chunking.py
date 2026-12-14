"""Section C2 - chunking per language (CM-033, decision D4).

On 334fd2b Python kept only functions/classes (module code dropped, def-less files gave 0
chunks, methods stored twice), other languages were one whole-file chunk, and line ranges
were not per piece. Since C2 services/chunker.py cuts each file into pieces by language
(tree-sitter for Python, JavaScript, TypeScript, Java; line windows otherwise), each piece
with its own line range, sized by CHUNK_MAX_CHARS with CHUNK_OVERLAP_LINES of overlap.
Invariant checked everywhere: a piece's content is exactly lines start..end of the file.
"""
import pytest

from conftest import evidence

from app.services.chunker import chunk_file

PY = '''"""Module docstring."""
import os

CONSTANT = 3


@decorator
def top(a):
    def inner():
        return a
    return inner()


class Service:
    """A service."""
    retries = 2

    def __init__(self):
        self.x = 1

    @property
    def value(self):
        return self.x


if __name__ == "__main__":
    print(top(1))
'''

JS = '''import x from './x';

/** Adds. */
export function add(a, b) {
  return a + b;
}

const double = (n) => n * 2;

class Box {
  constructor(v) { this.v = v; }
  get() { return this.v; }
}

console.log(add(1, 2));
'''

TS = '''export interface Shape { area(): number }

type Id = string;

export class Square implements Shape {
  constructor(private side: number) {}
  area(): number { return this.side * this.side; }
}

export const unit = (): Square => new Square(1);
'''

JAVA = '''package demo;

import java.util.List;

public class Greeter {
    private final String name;

    public Greeter(String name) { this.name = name; }

    @Override
    public String toString() { return "Hello " + name; }
}
'''


def check_ranges(source, chunks):
    lines = source.splitlines()
    for c in chunks:
        expected = "\n".join(lines[c["start_line"] - 1:c["end_line"]])
        assert c["content"] == expected, (c["name"], c["start_line"], c["end_line"])


def names(chunks):
    return [(c["type"], c["name"]) for c in chunks]


def test_python_module_code_classes_and_methods_once():
    chunks = chunk_file(PY, "Python")
    evidence("cm033-python", chunks=[(c["type"], c["name"], c["start_line"], c["end_line"]) for c in chunks])
    check_ranges(PY, chunks)
    assert names(chunks) == [("module", "module"), ("function", "top"), ("class", "Service"),
                             ("method", "Service.__init__"), ("method", "Service.value"), ("module", "module")]
    by_name = {c["name"]: c for c in chunks if c["type"] != "module"}
    assert by_name["top"]["content"].startswith("@decorator") and "def inner" in by_name["top"]["content"]
    assert "def __init__" not in by_name["Service"]["content"] and "retries = 2" in by_name["Service"]["content"]
    assert by_name["Service.value"]["content"].lstrip().startswith("@property")
    module_text = "\n".join(c["content"] for c in chunks if c["type"] == "module")
    assert "CONSTANT = 3" in module_text and "__main__" in module_text


def test_python_without_functions_still_has_chunks():
    chunks = chunk_file("X = 1\nY = 2\n", "Python")
    assert names(chunks) == [("module", "module")] and chunks[0]["content"] == "X = 1\nY = 2"


def test_javascript_declarations():
    chunks = chunk_file(JS, "JavaScript")
    check_ranges(JS, chunks)
    assert ("function", "add") in names(chunks) and ("function", "double") in names(chunks)
    assert ("class", "Box") in names(chunks) and ("method", "Box.get") in names(chunks)
    add = next(c for c in chunks if c["name"] == "add")
    assert add["content"].startswith("/** Adds. */")


def test_typescript_declarations():
    chunks = chunk_file(TS, "TypeScript")
    check_ranges(TS, chunks)
    for expected in [("type", "Shape"), ("type", "Id"), ("class", "Square"), ("method", "Square.area"),
                     ("function", "unit")]:
        assert expected in names(chunks), expected


def test_java_declarations():
    chunks = chunk_file(JAVA, "Java")
    check_ranges(JAVA, chunks)
    assert ("class", "Greeter") in names(chunks)
    assert ("method", "Greeter.Greeter") in names(chunks) and ("method", "Greeter.toString") in names(chunks)
    to_string = next(c for c in chunks if c["name"] == "Greeter.toString")
    assert to_string["content"].lstrip().startswith("@Override")


def test_other_languages_use_line_windows(monkeypatch):
    monkeypatch.setenv("CHUNK_MAX_CHARS", "40")
    monkeypatch.setenv("CHUNK_OVERLAP_LINES", "1")
    text = "\n".join(f"line {i:02d}" for i in range(1, 11))
    chunks = chunk_file(text, "Markdown")
    check_ranges(text, chunks)
    assert chunks[0]["start_line"] == 1 and chunks[-1]["end_line"] == 10
    assert all(len(c["content"]) <= 40 for c in chunks)
    for a, b in zip(chunks, chunks[1:]):
        assert b["start_line"] == a["end_line"], "one line of overlap"


def test_big_function_is_split_with_accurate_ranges(monkeypatch):
    monkeypatch.setenv("CHUNK_MAX_CHARS", "200")
    monkeypatch.setenv("CHUNK_OVERLAP_LINES", "0")
    body = "\n".join(f"    x{i} = {i}" for i in range(60))
    src = f"def big():\n{body}\n    return 0\n"
    chunks = chunk_file(src, "Python")
    check_ranges(src, chunks)
    assert len(chunks) > 1 and {c["name"] for c in chunks} == {"big"}
    assert chunks[0]["start_line"] == 1 and chunks[-1]["end_line"] == 62


def test_huge_single_line(monkeypatch):
    monkeypatch.setenv("CHUNK_MAX_CHARS", "100")
    src = "x = '" + "a" * 950 + "'"
    chunks = chunk_file(src, "Python")
    assert len(chunks) >= 10 and all(len(c["content"]) <= 100 for c in chunks)
    assert {(c["start_line"], c["end_line"]) for c in chunks} == {(1, 1)}
    assert "".join(c["content"] for c in chunks) == src


def test_empty_and_blank_files():
    assert chunk_file("", "Python") == [] and chunk_file("\n\n  \n", "JavaScript") == []


@pytest.mark.parametrize("language,src", [
    ("Python", "def ok():\n    return 1\n\ndef broken(:\n    pass\n"),
    ("JavaScript", "function ok() { return 1 }\nfunction broken( {\n"),
])
def test_syntax_errors_still_index_the_whole_file(language, src):
    chunks = chunk_file(src, language)
    covered = set()
    for c in chunks:
        covered.update(range(c["start_line"], c["end_line"] + 1))
    nonblank = {i + 1 for i, l in enumerate(src.splitlines()) if l.strip()}
    assert nonblank <= covered and any(c["name"] == "ok" for c in chunks)

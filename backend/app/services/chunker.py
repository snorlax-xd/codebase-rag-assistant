"""Cut a source file into retrieval chunks, per language (CM-033, decision D4).

Python, JavaScript, TypeScript and Java are parsed with the installed tree-sitter grammars:
- top-level functions (decorators / annotations and an immediately preceding comment included);
- each class (or interface/enum/type) as its header and non-method lines, then each method
  once, named `Class.method`; nested functions stay inside their parent;
- every other top-level statement (imports, constants, `if __name__ == ...`, code that
  does not parse) as "module" pieces, so no line of the file is lost.
Other languages, and files whose parse yields nothing, use line windows.
Every piece is then sized: at most CHUNK_MAX_CHARS characters, CHUNK_OVERLAP_LINES lines
shared between consecutive windows of one piece, a single over-long line cut into slices.
Each chunk is {type, name, content, start_line, end_line} and `content` is exactly lines
start_line..end_line of the file (except slices of one over-long line).
"""
from __future__ import annotations

import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

from app.config import get_settings

_GRAMMARS = {
    "Python": tree_sitter_python.language,
    "JavaScript": tree_sitter_javascript.language,
    "TypeScript": tree_sitter_typescript.language_typescript,
    "TSX": tree_sitter_typescript.language_tsx,
    "Java": tree_sitter_java.language,
}
_parsers: dict[str, Parser] = {}

_FUNCTION_TYPES = {"function_definition", "function_declaration", "generator_function_declaration"}
_CLASS_TYPES = {"class_definition", "class_declaration", "abstract_class_declaration", "record_declaration"}
_TYPE_TYPES = {"interface_declaration", "type_alias_declaration", "enum_declaration"}
_METHOD_TYPES = {"function_definition", "method_definition", "method_declaration", "constructor_declaration"}
_FUNCTION_VALUES = {"arrow_function", "function_expression", "function", "generator_function"}

Span = tuple[str, str, int, int]  # (type, name, start_line, end_line), 1-based inclusive


def _parser(grammar: str) -> Parser:
    if grammar not in _parsers:
        _parsers[grammar] = Parser(Language(_GRAMMARS[grammar]()))
    return _parsers[grammar]


def _text(node: Node | None) -> str:
    return node.text.decode("utf-8", "replace") if node is not None and node.text is not None else ""


def _lines(node: Node) -> tuple[int, int]:
    return node.start_point[0] + 1, node.end_point[0] + 1


def _unwrap(node: Node) -> Node:
    """The declaration inside `export ...` or a Python `decorated_definition`."""
    if node.type == "decorated_definition":
        return node.child_by_field_name("definition") or node
    if node.type == "export_statement":
        decl = node.child_by_field_name("declaration")
        if decl is not None:
            return decl
        for child in node.named_children:
            if child.type in _FUNCTION_TYPES | _CLASS_TYPES | _TYPE_TYPES | {"lexical_declaration"}:
                return child
    return node


def _function_variable(decl: Node) -> str | None:
    """`const f = () => ...` / `let g = function () {}` -> the variable name."""
    if decl.type not in ("lexical_declaration", "variable_declaration"):
        return None
    for declarator in decl.named_children:
        if declarator.type == "variable_declarator":
            value = declarator.child_by_field_name("value")
            if value is not None and value.type in _FUNCTION_VALUES:
                return _text(declarator.child_by_field_name("name")) or None
    return None


def _class_spans(node: Node, decl: Node, lines: list[str]) -> list[Span]:
    name = _text(decl.child_by_field_name("name")) or "class"
    start, end = _lines(node)
    body = decl.child_by_field_name("body")
    methods: list[Span] = []
    if body is not None:
        for member in body.named_children:
            inner = _unwrap(member)
            if inner.type in _METHOD_TYPES:
                m_start, m_end = _lines(member)
                methods.append(("method", f"{name}.{_text(inner.child_by_field_name('name')) or 'method'}",
                                m_start, m_end))
    covered = {line for _, _, s, e in methods for line in range(s, e + 1)}
    spans: list[Span] = []
    run: list[int] = []
    for line in range(start, end + 2):
        if line <= end and line not in covered:
            run.append(line)
            continue
        while run and not lines[run[-1] - 1].strip():
            run.pop()
        # Header and attributes; a run that is only closing braces adds nothing.
        if run and "".join(lines[i - 1] for i in run).strip().strip("}]);") != "":
            spans.append(("class", name, run[0], run[-1]))
        run = []
    return sorted(spans + methods, key=lambda s: s[2])


def _spans(source: str, grammar: str, lines: list[str]) -> list[Span]:
    root = _parser(grammar).parse(source.encode("utf-8")).root_node
    spans: list[Span] = []
    module: list[tuple[int, int]] = []
    pending_comment: tuple[int, int] | None = None

    def flush_module() -> None:
        if module:
            spans.append(("module", "module", module[0][0], module[-1][1]))
            module.clear()

    for node in root.named_children:
        start, end = _lines(node)
        if node.type == "comment":
            if pending_comment is not None:
                module.append(pending_comment)
            pending_comment = (start, end)
            continue
        decl = _unwrap(node)
        kind, name = None, None
        if decl.type in _FUNCTION_TYPES:
            kind, name = "function", _text(decl.child_by_field_name("name")) or "function"
        elif decl.type in _CLASS_TYPES or decl.type in _TYPE_TYPES:
            kind = "class" if decl.type in _CLASS_TYPES else "type"
            name = _text(decl.child_by_field_name("name")) or kind
        else:
            fn = _function_variable(decl)
            if fn:
                kind, name = "function", fn
        if kind is None:
            if pending_comment is not None:
                module.append(pending_comment)
                pending_comment = None
            module.append((start, end))
            continue
        flush_module()
        if pending_comment is not None:
            if pending_comment[1] == start - 1:
                start = pending_comment[0]  # a doc comment right above belongs to the declaration
            else:
                spans.append(("module", "module", *pending_comment))
            pending_comment = None
        if kind == "class":
            class_spans = _class_spans(node, decl, lines)
            if class_spans and class_spans[0][0] == "class":
                first = class_spans[0]
                class_spans[0] = (first[0], first[1], min(start, first[2]), first[3])
            spans.extend(class_spans)
        else:
            spans.append((kind, name or kind, start, end))
    if pending_comment is not None:
        module.append(pending_comment)
    flush_module()
    return sorted(spans, key=lambda s: s[2])


def _size(lines: list[str], kind: str, name: str, start: int, end: int,
          max_chars: int, overlap: int) -> list[dict]:
    """Split lines start..end into windows of at most max_chars (with overlap)."""
    def piece(s: int, e: int, content: str | None = None) -> dict:
        text = "\n".join(lines[s - 1:e]) if content is None else content
        return {"type": kind, "name": name, "content": text, "start_line": s, "end_line": e}

    while start <= end and not lines[start - 1].strip():
        start += 1
    while end >= start and not lines[end - 1].strip():
        end -= 1
    if start > end:
        return []
    if len("\n".join(lines[start - 1:end])) <= max_chars:
        return [piece(start, end)]
    out: list[dict] = []
    s = start
    while s <= end:
        if len(lines[s - 1]) > max_chars:  # one over-long line: cut it into slices
            line = lines[s - 1]
            out.extend(piece(s, s, line[i:i + max_chars]) for i in range(0, len(line), max_chars))
            s += 1
            continue
        e, size = s, len(lines[s - 1])
        while e < end and size + 1 + len(lines[e]) <= max_chars and len(lines[e]) <= max_chars:
            size += 1 + len(lines[e])
            e += 1
        out.append(piece(s, e))
        if e >= end:
            break
        s = max(s + 1, e - overlap + 1)
    return out


def chunk_file(source: str, language: str, file_name: str = "") -> list[dict]:
    if not source.strip():
        return []
    settings = get_settings()
    max_chars = max(10, settings.chunk_max_chars)
    overlap = max(0, settings.chunk_overlap_lines)
    lines = source.splitlines()
    grammar = "TSX" if file_name.lower().endswith(".tsx") else language
    spans: list[Span] = []
    if grammar in _GRAMMARS:
        spans = _spans(source, grammar, lines)
    if not spans:
        spans = [("text", file_name or "file", 1, len(lines))]
    chunks: list[dict] = []
    for kind, name, start, end in spans:
        chunks.extend(_size(lines, kind, name, start, end, max_chars, overlap))
    return chunks

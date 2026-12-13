import os
from app.parsers.tree_sitter_parser import parse_python_code

IGNORE_DIRECTORIES = {
    ".git",
    "node_modules",
    "__pycache__",
    "venv"
}

MAX_TEXT_FILE_BYTES = 250_000

SUPPORTED_EXTENSIONS = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".cpp": "C++",
    ".c": "C",
    ".h": "C/C++ Header",
    ".hpp": "C++ Header",
    ".go": "Go",
    ".rs": "Rust",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".json": "JSON",
    ".md": "Markdown",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".gradle": "Gradle",
    ".kt": "Kotlin"
}


def scan_repository(repo_path: str, display_root: str | None = None):
    """Scan a repository directory.

    `path` in each result is `display_root/<relative path>` when display_root is given,
    so absolute server paths never reach clients or stored payloads.
    """

    scanned_files = []

    for root, dirs, files in os.walk(repo_path):

        dirs[:] = [
            d for d in dirs
            if d not in IGNORE_DIRECTORIES
        ]

        for file in files:

            file_extension = os.path.splitext(file)[1]

            if file_extension in SUPPORTED_EXTENSIONS:

                full_path = os.path.join(root, file)
                shown_path = (
                    os.path.join(display_root, os.path.relpath(full_path, repo_path))
                    if display_root else full_path
                )

                file_data = {
                    "file_name": file,
                    "language": SUPPORTED_EXTENSIONS[file_extension],
                    "path": shown_path
                }

                try:
                    if os.path.getsize(full_path) > MAX_TEXT_FILE_BYTES:
                        file_data["parsed"] = {
                            "functions": [],
                            "classes": []
                        }
                        scanned_files.append(file_data)
                        continue

                    with open(full_path, "r", encoding="utf-8") as source_file:
                        source_code = source_file.read()
                    file_data["content"] = source_code
                    
                    if file_extension == ".py":
                        # Deep parse: extract individual functions and classes
                        parsed_output = parse_python_code(source_code)
                        file_data["parsed"] = parsed_output

                    else:
                        # For all other languages: store the raw file content
                        # as a single chunk so it gets embedded and indexed
                        file_data["parsed"] = {
                            "functions": [
                                {
                                    "type": "raw",
                                    "name": file,
                                    "content": source_code,
                                    "start_line": 1,
                                    "end_line": source_code.count("\n") + 1
                                }
                            ],
                            "classes": []
                        }

                except UnicodeDecodeError:
                    # Binary or non-UTF-8 file — skip silently
                    file_data["parsed"] = {
                        "functions": [],
                        "classes": []
                    }

                except Exception as error:
                    file_data["parsed"] = {
                        "error": str(error),
                        "functions": [],
                        "classes": []
                    }

                scanned_files.append(file_data)

    return scanned_files

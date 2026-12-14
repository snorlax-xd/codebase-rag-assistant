# CodeMind AI

Ask questions about a GitHub repository and get answers that cite its code.
CodeMind clones a repository to your machine, splits its source into functions, classes
and other pieces, stores their embeddings in a local Qdrant database, and answers
questions with Google Gemini using the most relevant pieces as context.

> **Localhost only, single user.** There is no login. Every service binds to `127.0.0.1`
> and the backend refuses foreign `Host` headers and cross-site requests. Do not expose it
> on a network or deploy it as it is. See [Security model and limits](#security-model-and-limits).

## Features

- **Repositories:** add a public repository by its `https://github.com/<owner>/<repo>` URL; it is cloned, indexed in the background with live progress, and refreshed on re-index. Skipped files are listed with the reason.
- **Chat:** questions about the active repository. Every answer lists all retrieved sources with path, line range, function/class name and similarity score, and shows each piece in a read-only editor numbered like the file.
- **Files:** a file explorer for the repository and semantic search over its pieces.
- **Architecture:** a graph of directories, files and their imports (Python, JavaScript, TypeScript), resolved relative to the importing file.
- **History:** past chat sessions in your browser (questions, answers and source references, never the retrieved code); can be switched off.
- **Settings:** the backend's effective configuration (read-only, no secrets) and two browser preferences.
- **Status:** the backend's health (Qdrant reachable, Gemini key set, models in use) is shown in the sidebar and in Chat.

## How it works

```
Browser (Next.js 16, React 19)  ──HTTP──>  Backend (FastAPI, Python 3.11)  ──>  Qdrant 1.20 (vectors)
   localhost:3000                              localhost:8000              └──>  Gemini API (embeddings, answers)
```

1. **Clone:** `POST /clone-repo` accepts only `https://github.com/<owner>/<repo>`; the repository goes to `backend/repositories/<owner>__<repo>` with size, file-count and time limits; links are never followed.
2. **Scan and chunk:** supported files are read (secrets redacted) and split per language: tree-sitter for Python, JavaScript, TypeScript and Java (functions, classes, each method once, module-level code), line windows for everything else. Each piece keeps its line range.
3. **Embed and store:** pieces are embedded in batches with Gemini (`RETRIEVAL_DOCUMENT`), retried only on rate limits, server and network errors, and stored in Qdrant with deterministic ids; a re-index replaces the repository's points.
4. **Ask:** the question is embedded (`RETRIEVAL_QUERY`), the closest pieces are retrieved for that repository only, and Gemini answers from them within an overall deadline (40 s). Errors map to 429 / 502 / 503 / 504 with a readable message.

API: `/health`, `/config`, `/clone-repo`, `/index-repo`, `/index-status`, `/repo-files`, `/repo-file`, `/search`, `/ask`, `/collection-info`, `/delete-collection` (admin token). Interactive docs only with `ENABLE_DOCS=1`.

## Run locally in 5 steps (Windows, PowerShell)

Prerequisites: Python 3.11 with [uv](https://docs.astral.sh/uv/), Node.js 24, Git, and the Qdrant 1.20.3 Windows binary at `C:\qdrant\qdrant.exe`.

1. **Backend dependencies** (hash-checked lock file):
   ```powershell
   uv venv --python 3.11 backend\.venv
   ```
   ```powershell
   uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.lock
   ```
   ```powershell
   uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements-dev.txt
   ```
2. **Frontend dependencies:**
   ```powershell
   npm ci --prefix frontend\codemind-ai
   ```
3. **Gemini key** (optional; without it the app runs and says what is missing). Set it for this PowerShell session only:
   ```powershell
   $env:CM_REAL_KEY = Read-Host 'Gemini API key'
   ```
4. **Start** Qdrant, the backend and the frontend:
   ```powershell
   powershell -ExecutionPolicy Bypass -File audit\local\start-all.ps1
   ```
5. **Open http://localhost:3000**, add a repository, and ask. Stop everything with:
   ```powershell
   powershell -ExecutionPolicy Bypass -File audit\local\stop-all.ps1
   ```

Every setting, the Qdrant API key, harmless log messages and troubleshooting are in [docs/RUN_LOCALLY.md](docs/RUN_LOCALLY.md).

## Tests

All checks at once (backend tests with coverage, ruff, mypy, frontend tests with coverage, tsc, ESLint, build, pip-audit, npm audit), with a pass/fail summary:

```powershell
powershell -ExecutionPolicy Bypass -File audit\local\test-all.ps1
```

Or separately:

```powershell
backend\.venv\Scripts\python.exe -m pytest tests\audit\security -q
```
```powershell
npm test --prefix frontend\codemind-ai
```

The backend tests replace Gemini and Qdrant and make no network calls. A live check of the running stack: `audit\local\smoke.ps1`; the cross-site and DNS-rebinding probes: `audit\local\adversarial.ps1`.

## Security model and limits

There is no authentication: anything that can reach `127.0.0.1:8000` can use the API. This is an accepted risk for local, single-user use and must be revisited before any deployment. In its place:

- cross-site requests (foreign `Origin` or `Sec-Fetch-Site: cross-site`) are refused, and only `Host: localhost` / `127.0.0.1` is answered (DNS rebinding);
- Qdrant runs with a generated API key on `127.0.0.1` only;
- repository content is treated as hostile: strict GitHub URLs, ids that cannot leave `backend/repositories`, no link following, size and time limits, secrets skipped or redacted before anything goes to Gemini, retrieved code marked as untrusted in the prompt;
- request limits per route and one indexing job at a time; `DELETE /delete-collection` needs `ADMIN_TOKEN`;
- secrets never appear in logs, API responses or the browser's storage.

Not protected: other programs running as you on the same PC, and anything on the network if you bind to an address other than `127.0.0.1`.

## Known issues

- Answers with a real Gemini key were not part of the automated audit; retrieval settings (`SEARCH_SCORE_THRESHOLD`, `EMBEDDING_BATCH_SIZE`) may need tuning on real use.
- Repositories indexed before the chunking change must be re-indexed.
- The Docker setup (`docker-compose.yml`, Dockerfiles) is not verified and not hardened; use the local scripts.
- React pages have no automated component tests; they are checked by hand.

The full list, with severity and status, is in [audit/ISSUES.md](audit/ISSUES.md); the audit summary is in [audit/FINAL_REPORT.md](audit/FINAL_REPORT.md).

## Project structure

```
backend/
  app/
    api/repo_api.py        HTTP routes
    services/              clone + scan, chunker, embeddings, Gemini answers, Qdrant, index status, secret filter
    config.py              every setting (environment variables, see backend/.env.example)
    security.py, limits.py localhost request policy, request limits
    repo_paths.py          repository ids and safe paths
  requirements.txt / requirements.lock / requirements-dev.txt / pyproject.toml (ruff, mypy)
frontend/codemind-ai/
  src/app/                 pages: chat, repositories, architecture, semantic-search (Files), history, settings, 404
  src/components/          app shell (sidebar, topbar), file explorer, code editor, architecture graph, UI parts
  src/lib/                 API client, config, sources, import graph, chat history, preferences, health, repo ids
  tests/                   Node test runner tests for src/lib
tests/audit/security/      backend tests (pytest)
audit/                     audit reports, issue register, local run and check scripts (audit/local)
docs/RUN_LOCALLY.md        setup, configuration, security model
```

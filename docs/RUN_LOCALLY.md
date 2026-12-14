# Run locally (Windows, no Docker)

> **This app is for localhost only.** It has no authentication. Every service binds to `127.0.0.1`. The backend rejects foreign `Host` headers (DNS rebinding) and cross-site POST/DELETE requests. Do not expose it on a network or deploy it.

## One-time setup
The setup is done once, from the repo root; details and versions are in `audit/03c_LOCAL_BASELINE.md`.
- **Python 3.11 venv** in `backend\.venv`, installed from the hash-checked lockfile: `uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.lock`. For tests, also `-r backend\requirements-dev.txt`. (`backend\requirements.txt` lists only the direct dependencies; see its header for regenerating the lockfile.)
- **Frontend dependencies:** `npm ci` in `frontend\codemind-ai`.
- **Qdrant 1.20.3** for Windows at `C:\qdrant\qdrant.exe` (`start-all.ps1` refuses other versions than 1.20.x: the server must match `qdrant-client` 1.20.x, CM-018). Its data goes to `C:\cm-local\qdrant\storage`.

## Start, check, stop
From the repo root in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File audit\local\start-all.ps1
```
```powershell
powershell -ExecutionPolicy Bypass -File audit\local\status.ps1
```
```powershell
powershell -ExecutionPolicy Bypass -File audit\local\stop-all.ps1
```

Then open **http://localhost:3000**. `http://127.0.0.1:3000` also works.

How the scripts behave:
- `start-all.ps1` starts Qdrant (6333/6334), the backend (8000) and the frontend (3000), all on `127.0.0.1`.
- It refuses to start if one of these ports is already in use.
- `stop-all.ps1` stops only the processes that `start-all.ps1` started (it tracks them through PID files in `C:\cm-local\pids`).
- Logs are in `C:\cm-local\logs`.

### Harmless messages (CM-077)
These appear in a normal local run and need no action:
- **Qdrant log:** `Config file not found` (it runs on defaults plus the environment set by `start-all.ps1`), `Filesystem type check is not supported` (Windows), and a missing Web UI `./static` folder (the dashboard is not installed; the API works).
- **`localhost` vs `127.0.0.1`:** every service listens on IPv4 `127.0.0.1` only. A client that tries `::1` first for `localhost` may wait a moment before falling back; use `127.0.0.1` if a request seems slow to start.
- **Log files look garbled** (e.g. `â€”` for `—`) in Windows PowerShell 5.1: the logs are UTF-8. Read them with `Get-Content <file> -Encoding UTF8`.
- **Process IDs:** the backend's `python.exe` and `next dev` start child processes, so the PID listening on a port differs from the one in `C:\cm-local\pids`. `stop-all.ps1` stops the whole process tree (`taskkill /T`), so nothing is left behind.
- **Next.js writes `frontend/codemind-ai/AGENTS.md`** on every `next dev` start. It is git-ignored.

## Gemini API key
The backend reads the key from the `GOOGLE_API_KEY` environment variable. It does not read `.env` files. `start-all.ps1` takes the key from `CM_REAL_KEY` and passes it only to the backend process, so it is never written to disk.

Set it in the same PowerShell window, before `start-all.ps1`, without echoing it:

```powershell
$s = Read-Host 'Gemini key' -AsSecureString; $env:CM_REAL_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)); Remove-Variable s
```

Without `CM_REAL_KEY`, the backend starts with a dummy key. The UI loads, but any call that reaches Gemini (indexing, search, ask) fails. Never put the key in a file that is committed. `backend/.env.example` lists the variable names with placeholders only.

## Configuration
Every backend setting is an environment variable of the backend process, read by `backend/app/config.py` (template with all of them: `backend/.env.example`). The Settings page shows the values in effect (`GET /config`, secrets excluded). Change a value, then restart the backend.

| Variable | Default | Purpose |
|---|---|---|
| **Gemini** | | |
| `GOOGLE_API_KEY` | unset | Gemini API key (`start-all.ps1` passes `$env:CM_REAL_KEY` or a dummy). Unset: the backend starts, `/health` says so, indexing/search/chat answer 503. |
| `GEMINI_GENERATION_MODEL` / `GEMINI_EMBEDDING_MODEL` | `gemini-2.5-flash` / `models/gemini-embedding-001` | Models used for answers and for embeddings. |
| `GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta` | Gemini REST endpoint for embeddings. |
| `EMBEDDING_DIM` | `3072` | Vector size of a new collection; must match the embedding model. |
| **Qdrant** | | |
| `QDRANT_HOST` / `QDRANT_PORT` | `localhost` / `6333` | Qdrant location. |
| `QDRANT_COLLECTION` | `codebase_chunks` | Collection holding every repository's pieces. |
| `QDRANT_API_KEY` | set by `start-all.ps1` | Qdrant API key. `start-all.ps1` creates 256 random bits once in `C:\cm-local\qdrant-api-key.txt` (readable only by your user, never in the repository, never printed) and gives it to Qdrant (`QDRANT__SERVICE__API_KEY`) and to the backend. Delete the file to rotate the key (then restart). |
| **Request policy** | | |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Browser origins allowed to call the API. Requests with any other `Origin` are rejected with 403. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | `Host` header values the backend answers to. Any other value gets 400 (DNS rebinding). |
| `ENABLE_DOCS` | unset | Set to `1` to serve `/docs`, `/redoc` and `/openapi.json`. |
| `ADMIN_TOKEN` | unset | Required in the `X-Admin-Token` header by `DELETE /delete-collection` (drops every indexed piece). Unset = the endpoint always answers 403. |
| `LOG_LEVEL` | `INFO` | Backend log level (secrets are redacted from every log line). |
| **Repositories** | | |
| `REPOSITORIES_PATH` | `repositories` | Folder for clones, relative to the backend's working directory. |
| `GIT_CLONE_TIMEOUT_SECONDS` | `120` | Clone and refresh time limit; the git process tree is killed after it. |
| `MAX_SCAN_FILES` / `MAX_REPO_BYTES` / `MAX_TEXT_FILE_BYTES` / `MAX_SCAN_DEPTH` | `5000` / `50000000` / `250000` / `20` | Repository limits, checked after clone and on every scan; bigger files are skipped and listed. |
| `IGNORE_DIRECTORIES` | `.git,node_modules,__pycache__,venv,.venv,dist,build,.next,coverage` | Folders never scanned. |
| **Indexing** | | |
| `CHUNK_MAX_CHARS` / `CHUNK_OVERLAP_LINES` | `2000` / `2` | Piece size and lines shared by consecutive windows. Re-index after changing. |
| `EMBEDDING_BATCH_SIZE` / `EMBEDDING_RATE_LIMIT_SECONDS` / `EMBEDDING_TIMEOUT_SECONDS` | `50` / `0` / `60` | Texts per `batchEmbedContents` call, pause between calls, per-call timeout. |
| `EMBEDDING_RETRY_ATTEMPTS` / `EMBEDDING_BACKOFF_BASE_SECONDS` / `EMBEDDING_BACKOFF_CAP_SECONDS` / `EMBEDDING_DEADLINE_SECONDS` | `5` / `1.0` / `20.0` / `90` | Retries on 429, 5xx and network errors only: attempts, capped jittered backoff, overall deadline. |
| `MAX_EMBEDDING_CHARS` | `8000` | Longest text sent for one embedding. |
| `INDEX_WORKERS` | `4` | Threads for indexing and blocking Gemini calls. |
| **Retrieval and answers** | | |
| `SEARCH_LIMIT` / `SEARCH_SCORE_THRESHOLD` | `5` / `0` | Pieces per question; minimum similarity (`0` = none). |
| `MAX_CONTEXT_CHARS` | `12000` | Characters of retrieved code in one prompt; an oversized piece is skipped. |
| `GENERATION_TIMEOUT_SECONDS` / `GENERATION_MAX_RETRIES` / `GENERATION_MAX_OUTPUT_TOKENS` | `30` / `3` / `1024` | Answer request timeout, retries (429/5xx/timeouts only), answer length. |
| `ASK_DEADLINE_SECONDS` | `40` | Overall budget of one `/ask`; kept below the UI's 45 s so the backend answers 504 first. |
| **Request limits** | | |
| `ASK_MAX_CONCURRENT` / `ASK_PER_MINUTE` | `2` / `30` | Limits for `/ask` (429 with `Retry-After`; `0` disables a cap). |
| `SEARCH_MAX_CONCURRENT` / `SEARCH_PER_MINUTE` | `2` / `30` | Same for `/search`. |
| `CLONE_MAX_CONCURRENT` / `CLONE_PER_MINUTE` | `1` / `10` | Same for `/clone-repo`. Indexing always runs one job at a time (409 otherwise). |

The frontend reads one variable, in `src/lib/config.ts`: `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). Next.js builds it into the bundle, so restart `next dev` or rebuild after changing it. See `frontend/codemind-ai/.env.example`.

## Tests
Every check at once, with a pass/fail summary (reports in `C:\cm-local\reports`):

```powershell
powershell -ExecutionPolicy Bypass -File audit\local\test-all.ps1
```

It runs the backend tests with line coverage, ruff, mypy, the frontend tests with coverage, `tsc`, ESLint, `next build`, pip-audit and npm audit (the last two query the package registries; add `-SkipAudits` to leave them out). The backend tests alone:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; backend\.venv\Scripts\python.exe -m pytest tests\audit\security -q
```

They replace Gemini and Qdrant and make no network calls; there are no expected failures. With the stack running, `audit\local\smoke.ps1` checks the live API and `audit\local\adversarial.ps1` repeats the cross-site and DNS-rebinding probes.

## Security model (localhost-only, single user)

There is no login: anything that can send HTTP requests to `127.0.0.1:8000` can use the API.
This is an accepted risk for local use (CM-003, accepted 2026-12-13); it must be revisited
before the app is ever deployed. What stands in for authentication:

| Threat | Protection |
|---|---|
| A web page you visit sends requests to `localhost:8000` (CSRF) | Requests with `Sec-Fetch-Site: cross-site` or a foreign `Origin` are refused (403) on every route; only the app's own origins pass (`CORS_ORIGINS`). |
| DNS rebinding (a page re-points its own hostname to `127.0.0.1`) | The backend answers only `Host: localhost` / `127.0.0.1` (`ALLOWED_HOSTS`); Qdrant requires the API key from `start-all.ps1`. |
| A malicious repository | Strict GitHub URLs, repo ids that cannot leave `backend\repositories`, links and junctions never followed, size/time limits, secrets skipped or redacted before anything is sent to Gemini, retrieved code marked as untrusted in the prompt. |
| Cost / resource abuse | Per-route request limits (`ASK_*`, `SEARCH_*`, `CLONE_*`), one indexing job at a time. |
| Destroying the index | `DELETE /delete-collection` needs `ADMIN_TOKEN`. |

What is **not** protected: other programs running as you on this PC (they can call the API and
read `C:\cm-local`), and anyone on the network if you bind to anything other than `127.0.0.1`.


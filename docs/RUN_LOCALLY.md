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

## Gemini API key
The backend reads the key from the `GOOGLE_API_KEY` environment variable. It does not read `.env` files. `start-all.ps1` takes the key from `CM_REAL_KEY` and passes it only to the backend process, so it is never written to disk.

Set it in the same PowerShell window, before `start-all.ps1`, without echoing it:

```powershell
$s = Read-Host 'Gemini key' -AsSecureString; $env:CM_REAL_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)); Remove-Variable s
```

Without `CM_REAL_KEY`, the backend starts with a dummy key. The UI loads, but any call that reaches Gemini (indexing, search, ask) fails. Never put the key in a file that is committed. `backend/.env.example` lists the variable names with placeholders only.

## Configuration
These are optional environment variables for the backend process (see `backend/.env.example`):

| Variable | Default | Purpose |
|---|---|---|
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Browser origins allowed to call the API. POST/DELETE requests with any other `Origin` are rejected with 403 |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | `Host` header values the backend answers to. Any other value gets 400 |
| `QDRANT_HOST` / `QDRANT_PORT` | `localhost` / `6333` | Qdrant location |
| `ASK_MAX_CONCURRENT` / `ASK_PER_MINUTE` | `2` / `30` | Request limits for `/ask` (429 with `Retry-After` when exceeded; `0` disables a cap). |
| `SEARCH_MAX_CONCURRENT` / `SEARCH_PER_MINUTE` | `2` / `30` | Same for `/search`. |
| `CLONE_MAX_CONCURRENT` / `CLONE_PER_MINUTE` | `1` / `10` | Same for `/clone-repo`. Indexing always runs one job at a time (409 otherwise). |
| `ADMIN_TOKEN` | unset | Required in the `X-Admin-Token` header by `DELETE /delete-collection` (drops every indexed chunk). Unset = the endpoint always answers 403. |
| `ENABLE_DOCS` | unset | Set to `1` to serve `/docs`, `/redoc` and `/openapi.json` (off by default). |
| `QDRANT_API_KEY` | set by `start-all.ps1` | Qdrant API key. `start-all.ps1` creates 256 random bits once in `C:\cm-local\qdrant-api-key.txt` (readable only by your user, never in the repository, never printed) and gives it to Qdrant (`QDRANT__SERVICE__API_KEY`) and to the backend. Delete the file to rotate the key (then restart). |

The frontend reads `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). See `frontend/codemind-ai/.env.example`.

## Security regression tests

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; backend\.venv\Scripts\python.exe -m pytest tests\audit\security -q
```
These tests mock Gemini and Qdrant and make no network calls. Expected failures (xfail) are known, still-open issues; their IDs are listed in `audit/ISSUES.md`.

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


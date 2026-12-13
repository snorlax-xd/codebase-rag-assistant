# 03c — Local baseline (Windows, no Docker, loopback only)

Date: 2026-12-13 · Branch `audit/local-setup` (from `claude/quirky-pasteur-cn2qr7` @ `1656d1a`) · App code verified identical to `334fd2b`: `git diff 334fd2b --stat -- backend frontend docker-compose.yml` → empty.
Scope per Decisions 1 and 3 in `STATE.md`: localhost-only, single user. Companion to `03_BASELINE.md` (Linux sandbox); that file is unchanged.
**No file under `backend/` or `frontend/` was modified.** No real Gemini key was used (`CM_REAL_KEY` unset → `GOOGLE_API_KEY=dummy-not-a-real-key`); **no request that reaches Gemini was made** (`/ask`, `/search`, `/index-repo` not called) and no repository was cloned.

## 1. Environment and versions

| Item | Value |
|---|---|
| OS / shell | Windows 11 Home 10.0.26200 · Windows PowerShell 5.1.26100.10068 · no Docker |
| Python | **3.11.16** — standalone CPython installed with `uv python install 3.11` (user-approved; the machine had only 3.15.0 and a uv-managed 3.14.7). venv `backend\.venv`, pip 24.0 |
| Node / npm | v24.15.0 / 11.12.1 (Dockerfile uses node 20; `>=20` required) |
| git | 2.47.1.windows.1 |
| Qdrant | **1.20.3** (build `0e7061a7`). Asset `qdrant-x86_64-pc-windows-msvc.zip` from the latest GitHub release (v1.20.3, published 2026-12-01), 32,497,528 bytes, SHA-256 `209ccb4f18e78d3b04f8b180658a6b9977261f4745a0f2bafc1425fe400c99b5` = GitHub's published asset digest → extracted to `C:\qdrant\qdrant.exe` |
| Key backend packages | fastapi 0.136.1, starlette 1.0.0, uvicorn 0.47.0, qdrant-client 1.18.0, GitPython 3.1.50, google-genai 1.16.1, tree-sitter 0.25.2 |
| Frontend | Next.js 16.2.6 (Turbopack, `next dev`) |

## 2. Commands run (abridged)

```powershell
git fetch origin; git switch -c audit/local-setup
uv python install 3.11
& "$env:APPDATA\uv\python\cpython-3.11-windows-x86_64-none\python.exe" -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt   # exit 0
backend\.venv\Scripts\python.exe -m pip check                                  # No broken requirements found.
cd frontend\codemind-ai; npm ci                                                 # exit 0, 461 packages, ~2 min
powershell -ExecutionPolicy Bypass -File audit\local\start-all.ps1
# probes: Invoke-WebRequest against 127.0.0.1:6333 / 127.0.0.1:8000 / localhost:3000; netstat -ano | findstr LISTENING
powershell -ExecutionPolicy Bypass -File audit\local\stop-all.ps1
```

Service launch (from `audit/local/start-all.ps1`):

| Service | Command | Working dir | Env (process-scoped; caller's env restored after launch) |
|---|---|---|---|
| Qdrant | `C:\qdrant\qdrant.exe` | `C:\cm-local\qdrant` | `QDRANT__SERVICE__HOST=127.0.0.1`, `QDRANT__STORAGE__STORAGE_PATH=C:\cm-local\qdrant\storage`, `QDRANT__STORAGE__SNAPSHOTS_PATH=C:\cm-local\qdrant\snapshots`, `QDRANT__TELEMETRY_DISABLED=true` |
| Backend | `backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` | `backend\` (same as Docker `WORKDIR`; clones would go to `backend\repositories\`, which is gitignored) | `GOOGLE_API_KEY` (dummy, or `$env:CM_REAL_KEY` if set; never printed), `QDRANT_HOST=localhost`, `QDRANT_PORT=6333`, `PYTHONUNBUFFERED=1` |
| Frontend | `node node_modules\next\dist\bin\next dev -H 127.0.0.1 -p 3000` | `frontend\codemind-ai` | `NEXT_PUBLIC_API_URL=http://localhost:8000`, `NEXT_TELEMETRY_DISABLED=1` |

The telemetry opt-outs (Qdrant, Next) are additions for privacy and don't change app behaviour.

## 3. Pass / fail

| # | Check | Result | Notes |
|---|---|---|---|
| L1 | App code = `334fd2b` | **PASS** | diff stat empty |
| L2 | Preflight: Python 3.11 | **FAIL → resolved** | not installed; 3.11.16 installed via uv (user-approved) |
| L3 | Preflight: node ≥20, npm, git; ports 3000/6333/8000 free | **PASS** | |
| L4 | Qdrant download + SHA-256 | **PASS** | matches GitHub's published digest |
| L5 | `pip install -r requirements.txt` (Py 3.11, Windows) | **PASS** | resolver printed "This is taking longer than usual … backtracking" (CM-019); pulls Windows-only `pywin32` via `portalocker` |
| L6 | `pip check` | **PASS** | "No broken requirements found." |
| L7 | `npm ci` | **PASS** | npm reports 21 vulnerabilities (1 low, 9 moderate, 9 high, 2 critical) = CM-062/CM-063 |
| L8 | Qdrant `GET /healthz` | **PASS** | 200 `healthz check passed`; `GET /` → version 1.20.3 |
| L9 | Backend `GET /` | **PASS** | 200 `{"message":"Codebase RAG Backend Running"}` (static, CM-045) |
| L10 | Backend `GET /openapi.json` | **PASS** | 200, OpenAPI 3.1.0, title "FastAPI" 0.1.0; 9 paths: `/clone-repo`[post] `/scan-repo`[get] `/create-collection`[post] `/index-repo`[post] `/search`[get] `/ask`[get] `/delete-collection`[delete] `/collection-info`[get] `/`[get]. No `/index-status` or `/settings` → this is `main`, not FNP. `/docs` 200 (CM-044) |
| L11 | Backend `GET /collection-info` | **FAIL (known: CM-029, CM-025)** | 500, empty body. Backend log: `qdrant_client.http.exceptions.UnexpectedResponse: Unexpected Response: 404 (Not Found)` / `Collection 'codebase_chunks' doesn't exist!` raised at `repo_api.py:125` (`client.get_collection`). Fresh Qdrant; collection never auto-created. Same as 03 row 10 |
| L12 | Frontend pages, GET via `http://localhost:3000` | **PASS** | all 200: `/` 4.5 s (first compile), `/chat` 1.3 s, `/repositories` 0.7 s, `/history` 0.6 s, `/semantic-search` 0.6 s, `/architecture` 1.6 s, `/settings` 0.6 s. HTTP status only; not rendered in a browser |
| L13 | CORS preflight `OPTIONS /ask`, Origin `http://localhost:3000` | **PASS** | 200, `Access-Control-Allow-Origin: http://localhost:3000`, `Allow-Credentials: true`, `Allow-Methods: DELETE, GET, HEAD, OPTIONS, PATCH, POST, PUT`, `Allow-Headers: content-type`, `Vary: Origin` |
| L14 | CORS preflight, Origin `http://127.0.0.1:3000` | **FAIL** | 400, no ACAO (see W3) |
| L15 | CORS preflight, Origin `http://evil.example` | **PASS (rejected)** | 400, no ACAO |
| L16 | Loopback-only binding (`netstat -ano \| findstr LISTENING`) | **PASS** | `127.0.0.1:3000` (node), `127.0.0.1:6333` and `127.0.0.1:6334` (qdrant REST/gRPC), `127.0.0.1:8000` (python). No `0.0.0.0` or `[::]` entries. `QDRANT__SERVICE__HOST` took effect (Qdrant log: `listening on: 127.0.0.1:6333`; its default is 0.0.0.0) |
| L17 | Key not in logs | **PASS** | neither the key string nor `key=` appears in any log. No Gemini call was made, so CM-007/CM-008 were not exercised |
| L18 | Stop: ports free, all started PIDs (incl. children) gone | **PASS** | netstat shows none of 3000/6333/6334/8000; a second `stop-all.ps1` run is a no-op |

## 4. Warnings and new observations (not yet in `ISSUES.md`)

These are candidates for the register. IDs get assigned when `ISSUES.md` is next updated; it wasn't edited in this task.

- **W1 — No Host-header validation, so DNS rebinding reaches the backend and Qdrant.** `GET http://127.0.0.1:8000/` with `Host: evil.example` → 200; `GET http://127.0.0.1:6333/collections` with `Host: evil.example` → 200. Binding to loopback doesn't stop a rebinding page in the user's own browser. Qdrant has no API key (cf. CM-052), so such a page could read or delete the vector store; through the backend it could call any route (CM-002/CM-003). In scope under Decision 3. Evidence: runtime probe, not a full browser rebinding test.
- **W2 — Cross-site "simple" requests aren't blocked.** `GET /` with `Origin: http://evil.example` → 200, with no ACAO header. The page can't read the response, but the request still runs. CORS only blocks *reading*, so GET routes with cost or side effects (`/ask`, `/search`, `/scan-repo`) can be triggered from any site the user visits (CSRF). Evidence: this probe plus inference; not exercised against `/ask`.
- **W3 — Opening the app at `http://127.0.0.1:3000` breaks every API call.** `next dev -H 127.0.0.1` prints `Local: http://127.0.0.1:3000`, but the backend's CORS list only contains `http://localhost:3000`, so a preflight from `127.0.0.1:3000` gets 400. **Use `http://localhost:3000`.** Evidence: preflight probe; not tested in a browser.
- **W4 — `backend/.venv` isn't gitignored.** The root `.gitignore` has `venv/` only. Worked around locally with `.git/info/exclude`, which is clone-local and not committed.
- **W5 — Qdrant client/server version mismatch (CM-018 reproduced locally).** The first backend→Qdrant call logs `UserWarning: Qdrant client version 1.18.0 is incompatible with server version 1.20.3`.
- **W6 — Cosmetic Qdrant warnings:** `Config file not found: config/config` (expected: defaults plus env vars are used), `Filesystem type check is not supported on this platform`, and `Static content folder for Web UI './static' does not exist` (the zip has no dashboard, so `/dashboard` isn't available).
- **W7 — `localhost` vs `127.0.0.1`.** The backend connects to Qdrant at `localhost` and the frontend calls `http://localhost:8000`, while the servers bind IPv4 `127.0.0.1` only. This worked here via IPv4 fallback; a client that tries `::1` first may see a small connect delay.
- **W8 — Log encoding.** `frontend.out.log` is UTF-8. PowerShell 5.1's `Get-Content` shows mojibake (`â–²`) unless you pass `-Encoding UTF8`. Cosmetic.
- Process note: `backend\.venv\Scripts\python.exe` is a launcher that starts the real interpreter as a child process, so the listening PID differs from the recorded one; `next dev` does the same. That's why `stop-all.ps1` runs `taskkill /T` on the recorded PID.

## 5. How to run

One-time setup is done (venv, `node_modules`, `C:\qdrant`). From the repo root:

```powershell
powershell -ExecutionPolicy Bypass -File audit\local\start-all.ps1
```
Then open **http://localhost:3000**. Don't use 127.0.0.1 (see W3).

```powershell
powershell -ExecutionPolicy Bypass -File audit\local\status.ps1
```
```powershell
powershell -ExecutionPolicy Bypass -File audit\local\stop-all.ps1
```

To use a real Gemini key (optional), set it in the same PowerShell window before `start-all.ps1`, without echoing it:
```powershell
$s = Read-Host 'Gemini key' -AsSecureString; $env:CM_REAL_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)); Remove-Variable s
```
The key goes only into the backend process environment. Without it the backend starts with the dummy key, and any call that reaches Gemini will fail.

Files:
- Logs: `C:\cm-local\logs\{qdrant,backend,frontend}.{out,err}.log`, overwritten on each start.
- PID files: `C:\cm-local\pids\*.pid`, format `<pid>|<start time ISO-8601>`. `stop-all.ps1` only kills a PID whose start time still matches, so it never touches a reused PID.
- Qdrant data: `C:\cm-local\qdrant\storage`.

`start-all.ps1` refuses to start if any of 3000/6333/6334/8000 is already in use.

## 6. Not verified here
- Pages rendered in a real browser, and any API call made from the UI.
- `/clone-repo`, `/index-repo`, `/search`, `/ask` (need a network clone or a real Gemini key).
- Windows Defender Firewall behaviour: no prompt appeared (loopback-only listeners normally don't trigger one). No firewall settings were changed.

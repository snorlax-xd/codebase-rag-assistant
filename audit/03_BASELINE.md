# 03 — Baseline (what runs, what fails, as committed)

Date: 2026-12-12 · Code under test: tag `pre-audit` (`334fd2b` = `main`), exported with `git archive` into the scratchpad (`…/scratchpad/baseline/src` and a second pristine copy `…/src_clean`). The repository working tree was not used for any install/build; `git status` stays clean. **Nothing was fixed.**

Environment: Linux x86_64 cloud sandbox, 4 vCPU / 15 GB. Python 3.11.18 (matches `backend/Dockerfile`), Node v22.23.5 / npm 10.9.9 (Dockerfile uses node 20), Docker Engine 29.9.3 + Compose v5.7.1 (daemon started by me for this step). Outbound network only via an allowlisting HTTPS proxy that **containers cannot use** — this blocks Docker image builds (see §4).

Secrets: no real credentials were used. The backend was started with `GOOGLE_API_KEY=dummy-not-a-real-key`. **No request that reaches Gemini was made** (`/ask`, `/search`, `/index-repo` not called). Qdrant used was a disposable container (`--rm`, no volume, `127.0.0.1:16333`) and, for compose, a throwaway project `auditclean` removed with `down -v`.

---

## 1. Pass / fail summary

| # | Check | Command (abridged) | Result | Evidence |
|---|---|---|---|---|
| 1 | Backend deps install (Py 3.11) | `python3.11 -m venv … && pip install -r backend/requirements.txt` | **PASS** (12 s) — pip warned the resolver was backtracking ("taking longer than usual") | §2.1 |
| 2 | Backend dep consistency | `pip check` | **PASS** — "No broken requirements found." | §2.1 |
| 3 | Backend import without `GOOGLE_API_KEY` | `python -c "import app.main"` | **FAIL** — `Exception: GOOGLE_API_KEY environment variable missing` (`llm_service.py:15`) | §2.2 |
| 4 | Backend startup, key set, **no Qdrant** | `uvicorn app.main:app` | **PASS (starts)** — warns it can't get Qdrant version; `/` still reports "Running" | §2.3 |
| 5 | `GET /` | curl | **PASS** 200 `{"message":"Codebase RAG Backend Running"}` — static; does not check Qdrant/Gemini (200 even with Qdrant down) | §2.3 |
| 6 | `GET /docs`, `/redoc`, `/openapi.json` | curl | **PASS** 200 (publicly served) | §2.3 |
| 7 | `GET /health`, `/healthz` | curl | **N/A** — 404, no such endpoints exist | §2.3 |
| 8 | `GET /collection-info`, Qdrant down | curl | **FAIL** 500 — `ResponseHandlingException: [Errno 111] Connection refused` | §2.3 |
| 9 | Backend startup with Qdrant 1.20.3 | `uvicorn …` (`QDRANT_PORT=16333`) | **PASS (starts)** with `UserWarning: Qdrant client version 1.18.0 is incompatible with server version 1.20.3` | §2.4 |
| 10 | `GET /collection-info`, fresh Qdrant (no collection) | curl | **FAIL** 500 — `UnexpectedResponse: 404 … Collection 'codebase_chunks' doesn't exist!` (unhandled) | §2.4 |
| 11 | `POST /create-collection` (disposable Qdrant) | curl ×2 | **PASS** 200 `created`, then 200 `already_exists` | §2.4 |
| 12 | `GET /collection-info` after collection exists | curl | **FAIL** 500 — `AttributeError: 'CollectionInfo' object has no attribute 'vectors_count'` (`repo_api.py:127`) — **endpoint is broken in all states** | §2.4 |
| 13 | `GET /scan-repo?repo_name=does-not-exist` | curl | **PASS** 404 with intended message | §2.4 |
| 14 | CORS preflight | `OPTIONS /ask` with 4 origins | **PARTIAL** — `localhost:3000` and `codebase-rag-assistant.vercel.app` allowed; any other `*.vercel.app` (e.g. preview deploys) → **400**, so the `"https://*.vercel.app"` entry matches nothing | §2.5 |
| 15 | Frontend clean install | `npm ci` | **PASS** — 462 packages, 10 s, 0 warnings | §3.1 |
| 16 | Frontend production build | `next build` | **PASS** — compiled + TypeScript OK, 10 static routes | §3.2 |
| 17 | Frontend type check | `tsc --noEmit` | **PASS** (exit 0) | §3.3 |
| 18 | Frontend lint (existing `npm run lint`) | `eslint` | **FAIL** — exit 1, **2 errors, 2 warnings** | §3.3 |
| 19 | Frontend serve | `next start` | **PASS** — `/`, `/chat`, `/repositories`, `/architecture`, `/semantic-search`, `/history`, `/settings` → 200; unknown → 404 | §3.4 |
| 20 | Compose file validity | `docker compose config -q` | **PASS** | §4 |
| 21 | `docker compose up --build` — backend image | `docker compose build` | **UNVERIFIED (blocked by sandbox)** — `apt-get update` can't resolve `deb.debian.org` from the build container | §4.1 |
| 22 | `docker compose up --build` — frontend image | `docker compose build frontend` (pristine copy) | **UNVERIFIED (blocked by sandbox)** — in-container `npm install` can't reach the registry; see also defect in row 23 | §4.2 |
| 23 | Frontend image build when `node_modules` exists locally | `docker compose build` (copy after `npm ci`) | **FAIL (reproducible project defect)** — 570 MB context incl. host `node_modules` + `.next` is copied in (misplaced `.dockerignore`); glibc SWC binary fails on Alpine | §4.3 |
| 24 | Compose `qdrant` service alone | `docker compose up -d qdrant` | **PASS** — `/healthz` passed, `/readyz` all shards ready, version 1.20.3 (untagged `latest`) | §4.4 |
| 25 | Backend tests | search + `python -m pytest` | **N/A** — 0 test files; pytest not in requirements (`No module named pytest`) | §5 |
| 26 | Frontend tests | `npm test` | **N/A** — `npm error Missing script: "test"`; 0 test/config files | §5 |
| 27 | End-to-end ingest / ask with Gemini | — | **NOT RUN** — would require a real key and real Gemini calls; deferred to mocked tests | — |

Legend: PASS = worked as intended · FAIL = project problem reproduced · UNVERIFIED = could not be exercised here, reason given · N/A = nothing to run.

---

## 2. Backend detail

### 2.1 Install
```
Successfully installed GitPython-3.1.50 … fastapi-0.136.1 … google-genai-1.16.1 … qdrant-client-1.18.0 … starlette-1.0.0 … tree-sitter-java-0.23.5 tree-sitter-javascript-0.25.0 tree-sitter-python-0.25.0 tree-sitter-typescript-0.23.2 … langchain-1.3.0 … langgraph-1.2.0 …
real 0m11.915s
INFO: This is taking longer than usual. You might need to provide the dependency resolver with stricter constraints …
$ pip check
No broken requirements found.
```
Unpinned packages resolved today to: tree-sitter-java 0.23.5, -javascript 0.25.0, -python 0.25.0, -typescript 0.23.2, grpcio-status 1.62.3, protobuf 4.25.9. These can change on any rebuild (not reproducible).

### 2.2 Import without key
```
  File ".../backend/app/api/repo_api.py", line 15, in <module>
    from app.services.llm_service import generate_response
  File ".../backend/app/services/llm_service.py", line 15, in <module>
    raise Exception(
Exception: GOOGLE_API_KEY environment variable missing
import exit (no key)=1
```
Effect: the whole API (incl. `/`, `/docs`, `/scan-repo`) is down if the key is missing, not just LLM routes. `docker-compose.yml` does not pass `GOOGLE_API_KEY` to the backend, so `docker compose up` as committed would produce a crash-looping/exited backend unless the variable is injected some other way (inferred from this result; the image itself could not be built here — row 21).

### 2.3 Startup without Qdrant
```
qdrant_remote.py:290: UserWarning: Failed to obtain server version. Unable to check client-server compatibility.
INFO:     Application startup complete.
/                  200 {"message":"Codebase RAG Backend Running"}
/docs              200
/openapi.json      200 {"openapi":"3.1.0","info":{"title":"FastAPI","version":"0.1.0"},…
/redoc             200
/collection-info   500 Internal Server Error
/health            404 {"detail":"Not Found"}
/healthz           404 {"detail":"Not Found"}
log: qdrant_client.http.exceptions.ResponseHandlingException: [Errno 111] Connection refused
```

### 2.4 Startup with disposable Qdrant (1.20.3)
```
UserWarning: Qdrant client version 1.18.0 is incompatible with server version 1.20.3. Major versions should match and minor version difference must not exceed 1.
GET  /                                    200 {"message":"Codebase RAG Backend Running"}
GET  /collection-info                     500 Internal Server Error
     → qdrant_client.http.exceptions.UnexpectedResponse: Unexpected Response: 404 (Not Found)
       Raw response content: b'{"status":{"error":"Not found: Collection `codebase_chunks` doesn\'t exist!"},…}'
GET  /scan-repo?repo_name=does-not-exist  404 {"detail":"Repository is not cloned on the backend. Add or re-index it first."}
POST /create-collection                   200 {"status":"created","collection":"codebase_chunks"}
POST /create-collection                   200 {"status":"already_exists","collection":"codebase_chunks"}
GET  /collection-info                     500 Internal Server Error
     → AttributeError: 'CollectionInfo' object has no attribute 'vectors_count'
```
The untagged `qdrant/qdrant` image resolves today to **1.20.3**, outside the supported skew for the pinned `qdrant-client==1.18.0` (client's own warning). Production's Qdrant version is unknown.

Methodology note (transparency): my first "with Qdrant" probe run accidentally hit the still-running no-Qdrant server (the new uvicorn failed with `[Errno 98] address already in use`). I detected it from the log, stopped both processes I had started, restarted, and re-ran; only the second run's results are reported above.

### 2.5 CORS preflight (`OPTIONS /ask`, `Access-Control-Request-Method: GET`)
```
http://localhost:3000                      200 allow-origin: http://localhost:3000, allow-credentials: true
https://codebase-rag-assistant.vercel.app  200 allow-origin: https://codebase-rag-assistant.vercel.app, allow-credentials: true
https://evil-preview.vercel.app            400 (no allow-origin)
https://evil.example                       400 (no allow-origin)
```
Confirms `"https://*.vercel.app"` in `main.py:14` is treated as a literal and matches nothing → Vercel preview deployments cannot call the API. (`config.py`'s `CORS_ORIGIN_REGEX` would handle this but is unused.) Not a vulnerability in itself — exact-origin matching is the safe direction — but a functional defect.

---

## 3. Frontend detail

### 3.1 `npm ci`
```
added 462 packages in 10s
npm ci exit=0   (0 "npm warn" lines)
```

### 3.2 `next build` (no `NEXT_PUBLIC_API_URL` set)
```
▲ Next.js 16.2.6 (Turbopack)
✓ Compiled successfully in 3.8s
  Finished TypeScript in 2.5s ...
✓ Generating static pages using 3 workers (10/10) in 231ms
Route (app): ○ / ○ /_not-found ○ /architecture ○ /chat ○ /history ○ /repositories ○ /semantic-search ○ /settings
build exit=0
```
Without `NEXT_PUBLIC_API_URL` the bundle hard-codes `localhost:8000` (found in `.next/static/chunks/*.js`). Expected behaviour for `NEXT_PUBLIC_*`, noted so deployments set it at build time. (The first build ran with Next.js telemetry enabled by default; later commands set `NEXT_TELEMETRY_DISABLED=1`.)

### 3.3 Lint and types
```
$ npm run lint      → exit 1
src/app/architecture/page.tsx
   83:9   warning  'router' is assigned a value but never used          @typescript-eslint/no-unused-vars
src/app/history/page.tsx
   92:5   error    Calling setState synchronously within an effect …    react-hooks/set-state-in-effect
src/components/layout/Topbar.tsx
   67:3   warning  'showRepoPills' is assigned a value but never used   @typescript-eslint/no-unused-vars
  130:5   error    This value cannot be modified (window.location.href) react-hooks/immutability
✖ 4 problems (2 errors, 2 warnings)

$ npx tsc --noEmit  → exit 0
```
The `next build` log contains no lint step (§3.2), so the build passes despite these lint errors.

### 3.4 `next start`
All 7 app routes return 200, unknown path 404. Pages are static shells; their data comes from client-side calls to the backend (not exercised).

---

## 4. Docker Compose detail

`docker compose config -q` → exit 0.

### 4.1 Backend image — UNVERIFIED (sandbox network)
```
#15 [backend 3/6] RUN apt-get update && apt-get install -y git
#15 7.184 Err:1 http://deb.debian.org/debian trixie InRelease
#15 7.184   Could not resolve 'deb.debian.org'
#15 7.205 E: Unable to locate package git
target backend: failed to solve: … exit code: 100
```
Cause: build containers in this sandbox have no DNS/egress, and `deb.debian.org` is not on the session allowlist. Making it work would require editing the Dockerfile (proxy + CA layer), which is out of scope for a baseline. Side observation: `python:3.11-slim` now resolves to Debian **trixie** (base image not pinned by digest).

### 4.2 Frontend image from a pristine copy — UNVERIFIED (sandbox network)
```
#7 transferring context: 2.83kB
#9 [4/6] RUN npm install
#9 71.42 npm error Exit handler never called!
#9 DONE 71.4s                          ← npm exited 0 despite failing
#11 [6/6] RUN npm run build
#11 0.295 sh: next: not found
#11 ERROR: … exit code: 127
```
Cause: no registry access from the build container. Observation worth keeping: the `npm install` step **reported success while installing nothing** (npm "Exit handler never called" exits 0), so the failure surfaces one step later. `npm ci` would not change this npm behaviour, but the Dockerfile ignores the lockfile (`npm install`) and copies `package*.json` before a full `COPY . .`.

### 4.3 Frontend image after a local `npm ci` — FAIL (project defect, reproducible)
```
#12 [frontend internal] load build context
#12 transferring context: 569.93MB 3.5s done        ← host node_modules (611 MB) + .next (22 MB)
#11 0.850 ⚠ Attempted to load @next/swc-linux-x64-gnu, but an error occurred: Error loading shared library ld-linux-x86-64.so.2 …
#11 0.857 ⨯ Failed to load SWC binary for linux/x64
#11 0.858 > Build error occurred
```
Root cause: `frontend/.dockerignore` sits one level above the build context `frontend/codemind-ai`, so it is ignored; `COPY . .` overwrites the image's `node_modules` with the host's (glibc) one, which cannot load on `node:20-alpine` (musl). Any developer who has run `npm install` locally and then `docker compose up --build` should hit this. The same misplacement exists for the backend (`backend/app/.dockerignore` vs context `backend/`) — e.g. a local `backend/repositories/` or venv would be baked into the image (inferred, not built here).

### 4.4 Compose `qdrant` service alone — PASS
```
docker compose -p auditclean up -d qdrant   → exit 0
healthz: healthz check passed · readyz: all shards are ready
{"title":"qdrant - vector search engine","version":"1.20.3",…}
qdrant running 0.0.0.0:6333->6333/tcp, 6334/tcp     ← published on all interfaces, no API key
docker compose -p auditclean down -v        → exit 0 (throwaway volume removed)
```

---

## 5. Tests
- No test files of any kind (`test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`, `conftest.py`, jest/vitest/playwright configs): **0 found**.
- `npm test` → `npm error Missing script: "test"` (exit 1).
- `python -m pytest` → `No module named pytest` (not a dependency).
- There is therefore **no automated safety net**; every later change must bring its own tests (Gemini mocked, isolated Qdrant collection).

---

## 6. Things this baseline could not establish
- Full `docker compose up --build` end-to-end (rows 21–22): blocked by sandbox egress for containers. Needs a machine with normal Docker networking.
- Behaviour of `/clone-repo` (needs GitHub egress through the sandbox proxy — possible, deferred to the security/stabilization step with a tiny public repo), `/index-repo`, `/search`, `/ask` (need Gemini; to be tested with a mock).
- Production state on Railway/Vercel (which branch, Qdrant version, env vars) — not accessible from here.

## 7. Clean-up
- Stopped every process I started (2× uvicorn on 18000, `next start`/`next-server` on 13000), the `audit-qdrant-baseline` container, and the `auditclean` compose project (`down -v`). `docker ps -a` → 0 containers; no audit volumes remain.
- Left running: the Docker daemon I started (for later steps) and the scratchpad venv/node_modules/logs under `/tmp/claude-0/s/137588288337/scratchpad/baseline/` (full logs in `logs/`). No project images were produced (all image builds failed); only `qdrant/qdrant:latest` and build-cache layers remain in the local Docker cache.

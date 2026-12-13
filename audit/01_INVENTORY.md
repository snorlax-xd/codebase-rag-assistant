# 01 — Repository Inventory (read-only)

Date: 2026-12-12 · Branch: `audit/phase0` · Baseline: `pre-audit` = `334fd2b` (= `main` = `origin/main`)
Method: `git ls-files`, `cat`/`grep` on every tracked source/config file, `git log`, `git ls-remote`. Nothing was executed, installed or modified.

---

## 1. Top-level layout (69 tracked files incl. `audit/`)

```
.gitignore
CONTEXT.txt            project notes (241 lines)
arch.txt               copy-paste dump of frontend source (2,445 lines)          — listed in .gitignore but TRACKED
backend_arch.txt       copy-paste dump of an OLDER backend source (501 lines)    — listed in .gitignore but TRACKED
frontend_1.md          dump of `.next/` build output (37,686 lines, ~2.3 MB)
requirements.txt       root; 1 line: google-generativeai==0.8.6 (not used by any Dockerfile or code)
docker-compose.yml
backend/
  Dockerfile
  requirements.txt
  app/.dockerignore    (note: inside app/, not next to Dockerfile — see §8)
  app/main.py
  app/config.py
  app/api/repo_api.py
  app/parsers/tree_sitter_parser.py
  app/services/{embedding,file,llm,qdrant,repo}_service.py
frontend/
  .dockerignore        (note: in frontend/, but compose builds frontend/codemind-ai — see §8)
  codemind-ai/         Next.js app (package.json, package-lock.json, Dockerfile, src/, public/)
audit/                 this audit
```

Backend: 9 Python files, 991 lines. Frontend: 32 TS/TSX files under `src/`, ~4,400 lines.
No `__init__.py` files (works as implicit namespace packages when run from `backend/`).

## 2. Services

| Service | Defined in | Runtime | Port |
|---|---|---|---|
| Qdrant | `docker-compose.yml:2-7` | image `qdrant/qdrant` (**untagged → `latest`**) | 6333 published to host |
| Backend | `docker-compose.yml:9-20`, `backend/Dockerfile` | Python 3.11-slim, uvicorn, FastAPI | 8000 |
| Frontend | `docker-compose.yml:22-29`, `frontend/codemind-ai/Dockerfile` | node:20-alpine, `next build` + `next start` | 3000 |
| Gemini | external | `generativelanguage.googleapis.com` (REST for embeddings, `google-genai` SDK for generation) | — |

Deployment (from `CONTEXT.txt:4-33`, **not verified**): frontend on Vercel (root dir `frontend/codemind-ai`), backend + Qdrant on Railway (Docker). No Vercel/Railway config files are in the repo.

## 3. Entry points

- Backend: `uvicorn app.main:app --host 0.0.0.0 --port 8000` (`backend/Dockerfile:13`). App object: `backend/app/main.py:5`. FastAPI's default `/docs`, `/redoc`, `/openapi.json` are enabled (no override).
- Frontend: `npm start` → `next start` (`frontend/codemind-ai/Dockerfile:11`); scripts `dev`, `build`, `start`, `lint` (`package.json:5-10`).
- Import-time side effects (matter for tests / startup):
  - `llm_service.py:12-17` raises at import if `GOOGLE_API_KEY` is unset → the whole app fails to start without it.
  - `llm_service.py:20` creates a Gemini client at import.
  - `qdrant_service.py:8-11` creates a Qdrant client at import.
  - `repo_service.py:16` creates a module-level `ThreadPoolExecutor(max_workers=4)`.

## 4. Backend API routes (all in `backend/app/api/repo_api.py` unless noted)

No route has authentication, authorization, or rate limiting.

| Method | Path | Params | Handler → effect | Used by frontend? |
|---|---|---|---|---|
| GET | `/` | — | `main.py:22` health message | no |
| POST | `/clone-repo` | `repo_url` (query, 1–2000) | `:21` → `repo_service.clone_repository` → `git clone --depth 1` into `repositories/<name>` | yes (`client.ts:35`) |
| GET | `/scan-repo` | `repo_name` (query, 1–200) | `:27` → walks `repositories/<repo_name>`, **returns full file contents** | yes (`client.ts:53`, `FileExplorer.tsx:141`) |
| POST | `/create-collection` | — | `:43` → creates Qdrant collection `codebase_chunks` | wrapper exists (`client.ts:65`), no caller found |
| POST | `/index-repo` | `repo_name` (query, 1–200) | `:48` → background `index_repository("repositories/<repo_name>")` (embeds each chunk via Gemini, upserts to Qdrant) | yes (`client.ts:44`) |
| GET | `/search` | `query` (1–2000), `repo_name?` | `:62` → embed query, Qdrant top-5 | yes (`client.ts:27`) |
| GET | `/ask` | `query` (1–2000), `repo_name?` | `:105` → embed, top-5, Gemini generate; returns answer + sources | yes (`client.ts:15`) |
| DELETE | `/delete-collection` | — | `:115` → **drops the entire `codebase_chunks` collection** | no |
| GET | `/collection-info` | — | `:122` → Qdrant collection stats | no |

Plus FastAPI defaults: `/docs`, `/redoc`, `/openapi.json`.

## 5. Frontend routes and API usage

Pages (`src/app/`): `/` (redirect to `/chat` or `/repositories` based on localStorage), `/chat`, `/repositories`, `/architecture`, `/semantic-search`, `/history`, `/settings` (+ `settings/layouts.tsx` — filename is `layouts`, not Next's `layout`, so it is not applied as a layout).

API base: `process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"` in `src/lib/api/client.ts:1` and duplicated in `src/components/layout/FileExplorer.tsx:28`.

All client state is in `localStorage` (keys: `codemind_repos`, `codemind_active_repo`, `codemind_prefill_query`, plus history/session keys in `chat/page.tsx` and `history/page.tsx`). No server-side persistence of repos or chat history; no user accounts.

## 6. Configuration and environment variables (names only)

There is **no `.env.example` / env template** in the repo. `.env*` is git-ignored (`.gitignore:17-18`, `frontend/codemind-ai/.gitignore:34`).

Variables actually read by running code:

| Name | Where read | Notes |
|---|---|---|
| `GOOGLE_API_KEY` | `llm_service.py:12`, `embedding_service.py:6` | required; app won't import without it |
| `QDRANT_HOST`, `QDRANT_PORT` | `qdrant_service.py:9-10` | set in compose |
| `NEXT_PUBLIC_API_URL` | `client.ts:1`, `FileExplorer.tsx:28` | set in compose; baked into the client bundle at build time |

Variables defined in `backend/app/config.py` but **never read** (config.py is imported nowhere — `grep get_settings|app.config` finds only its definition): `APP_NAME`, `REPOSITORIES_PATH`, `CORS_ORIGINS`, `CORS_ORIGIN_REGEX`, `QDRANT_COLLECTION`, `EMBEDDING_DIM`, `SEARCH_LIMIT`, `GEMINI_EMBEDDING_MODEL`, `GEMINI_GENERATION_MODEL`, `GEMINI_BASE_URL`, `EMBEDDING_TIMEOUT_SECONDS`, `EMBEDDING_RETRY_ATTEMPTS`, `EMBEDDING_RATE_LIMIT_SECONDS`, `MAX_EMBEDDING_CHARS`, `MAX_CONTEXT_CHARS`, `GENERATION_MAX_RETRIES`, `GENERATION_MAX_OUTPUT_TOKENS`, `MAX_TEXT_FILE_BYTES`, `MAX_SCAN_FILES`, `IGNORE_DIRECTORIES`, `GIT_CLONE_TIMEOUT_SECONDS`, `INDEX_WORKERS` (also `QDRANT_HOST/PORT`, `GOOGLE_API_KEY`). The services hard-code their own values instead.

Set in compose but unused by code: `OLLAMA_HOST` (`docker-compose.yml:16`); volume `ollama_data` declared but unused (`:33`).

Doc/code mismatch: `CONTEXT.txt:33` names the key `GEMINI_API_KEY`; code reads `GOOGLE_API_KEY`. `CONTEXT.txt` also describes "Gemini 1.5 Flash via REST, NOT the SDK"; code uses the `google-genai` SDK with `gemini-2.5-flash` (`llm_service.py:4,25`).

Hard-coded values of note: CORS origins in `main.py:11-15` (`allow_credentials=True`, a literal `"https://*.vercel.app"` entry); collection name `codebase_chunks` and dim 3072 (`qdrant_service.py:13-14`); embedding model + base URL (`embedding_service.py:9,12`); clone base `repositories` (relative to CWD) in `repo_service.py:14` and `repo_api.py:29,53`.

Hard-coded secrets: regex scan of the working tree and full history of `main` and `origin/feature-next-phase` for Google/OpenAI/GitHub-style key patterns returned **0 matches**. No `.env`-like file has ever been committed (`git log --all --name-only`). This covers known patterns only; it is not proof that no secret exists.

## 7. Dependency manifests and lockfiles

- `backend/requirements.txt`: 63 lines, mostly pinned (`fastapi==0.136.1`, `starlette==1.0.0`, `uvicorn==0.47.0`, `qdrant-client==1.18.0`, `GitPython==3.1.50`, `google-genai==1.16.1`, `requests==2.34.2`, `tree-sitter==0.25.2` …). **Unpinned**: `tree-sitter-javascript`, `tree-sitter-typescript`, `tree-sitter-java`, `tree-sitter-python`, `grpcio>=1.62.0`, `grpcio-status>=1.62.0`, `protobuf>=3.20.0,<5.0.0`. `httpx==0.28.1` listed twice. Includes `langchain`, `langgraph`, `langsmith`, `networkx`, `numpy`, `colorama` (Windows), none imported by app code. No Python lockfile / hashes.
- Root `requirements.txt`: `google-generativeai==0.8.6` — not used by Dockerfile or code.
- `frontend/codemind-ai/package.json` + `package-lock.json` (lockfileVersion 3, 531 packages, `next` 16.2.6, `react` 19.2.4). Most deps use `^` ranges. Frontend Dockerfile uses `npm install`, not `npm ci`.
- No `pyproject.toml`, no Dependabot/Renovate config.

## 8. Docker / Compose

- `backend/Dockerfile`: `python:3.11-slim`, apt `git`, `pip install -r requirements.txt`, `COPY . .`, runs as **root**, no `HEALTHCHECK`. The `.dockerignore` is at `backend/app/.dockerignore`, but the build context is `backend/` → that file is **not applied** (Docker reads `.dockerignore` only at the context root).
- `frontend/codemind-ai/Dockerfile`: `node:20-alpine`, `npm install`, `next build`, runs as root, single stage (dev deps in final image). The `.dockerignore` is at `frontend/.dockerignore`, but compose context is `frontend/codemind-ai` → **not applied**.
- `docker-compose.yml`: Qdrant untagged and published on host port 6333 with no API key; backend has no `GOOGLE_API_KEY` entry (must come from shell/env — not documented); bind mount `./backend/repositories:/app/repositories`; no healthchecks, no restart policy, no resource limits.

## 9. CI / scripts / tests / docs

- CI workflows: **none** (`.github/` absent). No pre-commit config.
- Scripts: none (no `Makefile`, `*.sh`, `Procfile`).
- Tests: **none** — no test files, no pytest/jest/playwright config, no `test` script in `package.json`.
- Lint: `eslint.config.mjs` + `npm run lint` exist (not run in this step — unverified).
- Docs: `frontend/codemind-ai/README.md` (create-next-app boilerplate), `CONTEXT.txt` (project notes; partly out of date, see §6), `arch.txt` / `backend_arch.txt` (stale source dumps), `frontend_1.md` (dump of `.next/` build output and source maps; contains **4 occurrences of the developer's local Windows home path including the OS username** — not reproduced here).

## 10. Git branches and history

- Local: `main`, `claude/quirky-pasteur-cn2qr7`, `audit/phase0` (new). Tag `pre-audit` (new, local).
- Remote (`git ls-remote`): `main`, **`feature-next-phase`**.
  - `origin/feature-next-phase` (tip `f729968`, 2026-06-12) is **2 commits ahead of `main`** and 0 behind, touching 9 files (+903/−476) incl. `repo_api.py`, `repo_service.py`, `embedding_service.py`, `config.py`, `client.ts`, settings page. Not audited in this step. **Which branch is deployed on Railway/Vercel is unknown.**
- `main` history: 42 commits (2026-05-21 → 2026-06-11), authors: 1 human committer, 1 "Claude". Last three commits are "Fixing some bugs" (`fd7b1a9`, 17 files), its revert (`b95d6e1`), then "Restore config.py and repositories.ts" (`334fd2b`) — i.e. two files were re-added from the reverted commit; `config.py` came back but nothing imports it.
- Uploaded archive `codebase-rag-assistant-main.zip`: extracted to scratchpad and `diff -rq` against the checkout (excluding `.git`, `audit/`) → **no differences**. It is identical to `main`.

## 11. Observations to examine in later steps (NOT yet classified or verified)

These are pointers noticed while inventorying. None has been tested; severity/classification will be assigned in the relevant step.

1. `repo_name` is concatenated into a filesystem path with no validation in `/scan-repo` (`repo_api.py:29`) and `/index-repo` (`:53`), and `/scan-repo` returns file contents → path-traversal candidate.
2. `/delete-collection` and `/create-collection` are unauthenticated destructive/admin endpoints exposed publicly (`repo_api.py:43,115`).
3. No auth / rate limit on `/clone-repo`, `/index-repo`, `/ask`, `/search` → cost and resource abuse candidates (Gemini spend, disk fill, unbounded clone size; clone timeout setting unused).
4. Clone validation is `startswith("https://github.com/")` only (`repo_service.py:24`); repo name derived from last URL segment → name collisions between owners, odd names (e.g. `.git` stripping via `replace`).
5. Embedding requests put the API key in the URL query (`embedding_service.py:32`); error paths print `response.text` and raise messages containing the response — logging/leak candidate.
6. Error details (git stderr, Gemini errors) returned to clients (`repo_service.py:65,76`).
7. All tenants share one Qdrant collection; `repo_name` filter is optional on `/ask` and `/search` → cross-repo retrieval when omitted.
8. CORS: credentials enabled; `"https://*.vercel.app"` in `allow_origins` is a literal string (Starlette doesn't wildcard-match it) — behaviour to verify.
9. Indexing: random UUID point IDs → re-indexing duplicates chunks; no status endpoint, frontend marks repo "synced" as soon as the background task is *queued* (`repositories/page.tsx:211-225`).
10. Retrieved repository content is inserted verbatim into the LLM prompt (`llm_service.py:65-90`) → prompt-injection surface.
11. `config.py` is dead code; settings drift between it and the services.
12. Containers run as root; `.dockerignore` files misplaced; Qdrant image untagged; unpinned / unused Python deps.
13. `frontend_1.md` leaks a local username/path and bloats the repo; `arch.txt`/`backend_arch.txt` tracked despite `.gitignore`.

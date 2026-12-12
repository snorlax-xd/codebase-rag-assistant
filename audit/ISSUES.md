# CodeMind — Issue Register (single source of truth)

Base ref: **`main` @ `334fd2b`** (audit target recommended in `03b_BRANCH_DELTA.md` §3; not objected to). Items marked **[FNP]** exist only on `origin/feature-next-phase` (`f729968`) and are tracked for when fixes are ported.

**Status** — `unconfirmed`: from code reading/inference, not yet demonstrated · `confirmed`: demonstrated by running the code, by a tool, or a deterministic code fact (see Evidence) · `fixed` · `accepted` (risk accepted by user).
**Evidence** — `runtime` (observed executing the app) · `tool` (analyzer output, see 04/05) · `code` (direct reading; deterministic) · `logic` (pure logic reproduced in isolation, not the app) · `inference` (reasoned, not demonstrated) · `unverified` (could not be run here).
**Severity** — intentionally blank; classification (confirmed vulnerability / potential vulnerability / weakness / recommendation + severity) is a later step.
**Source** — `01§11.n` = 01_INVENTORY §11 item n · `02 sN` / `02§3` = 02_ARCHITECTURE stage N / §3 table · `03 rN` = 03_BASELINE row N · `03b` = 03b_BRANCH_DELTA · `04`/`05` = this step's tool runs.

Last updated: Step 5 (2026-12-12). 71 issues (CM-001…CM-072; CM-036 unused).

## A. Security / access control

| ID | Title | Component | File:line | Source | Evidence | Status | Severity | Related |
|---|---|---|---|---|---|---|---|---|
| CM-001 | Client `repo_name` concatenated into filesystem path without validation (`/scan-repo`, `/index-repo`); `/scan-repo` returns file contents → path-traversal candidate | backend API | `backend/app/api/repo_api.py:29`, `:53` | 01§11.1, 02 s4/s6 | code | unconfirmed | | CM-032, CM-058 |
| CM-002 | Destructive/admin endpoints unauthenticated: `DELETE /delete-collection` drops all data; `POST /create-collection` | backend API | `repo_api.py:43-45`, `:115-119` | 01§11.2, 02§3 | runtime (create, 03 r11); code (delete — not exercised) | confirmed | | CM-003 |
| CM-003 | No authentication or authorization on any route; no per-user identity or isolation | backend API | `backend/app/main.py:5-19`, `repo_api.py` (all routes) | 01§4, 02§4 | runtime (all probes in 03 answered without credentials) + code | confirmed | | CM-010 |
| CM-004 | No rate limiting / quota on cost-bearing endpoints (`/ask`, `/search`, `/index-repo` → Gemini spend; `/clone-repo` → disk) | backend API | `repo_api.py:21,48,62,105` | 01§11.3 | code | unconfirmed | | CM-003, CM-005 |
| CM-005 | Clone has no timeout, size or file-count limit; `GIT_CLONE_TIMEOUT_SECONDS`/`MAX_SCAN_FILES` defined but unused | backend clone | `backend/app/services/repo_service.py:48-52`; `config.py:74,82` | 01§11.3, 02 s3 | code | unconfirmed | | CM-015 |
| CM-006 | Clone URL validation is `startswith("https://github.com/")` only; repo name = last segment with every `.git` removed; owner discarded → collisions (`alice/utils` = `bob/utils`), mangling (`user.github.io`→`userhub.io`), name `..` | backend clone | `repo_service.py:24-37` | 01§11.4, 02 s2 | logic (transcribed, 02) | unconfirmed | | CM-022, CM-001 |
| CM-007 | Gemini API key sent in URL query string (`?key=`) | backend embedding | `backend/app/services/embedding_service.py:29-33` | 01§11.5, 02 s8 | code | confirmed | | CM-008 |
| CM-008 | Verbose stdout logging of upstream responses, git command/stderr, and every LLM answer | backend | `embedding_service.py:93-100,117-121`; `repo_service.py:56-61,70-72`; `llm_service.py:138-150` | 01§11.5, 02 s3/s8/s13 | code | confirmed | | CM-007, CM-009 |
| CM-009 | Internal error details returned to clients (git stderr, exception text) | backend clone | `repo_service.py:65`, `:76` | 01§11.6, 02 s3 | code | confirmed | | CM-008 |
| CM-010 | Single shared Qdrant collection for all repos/users; `repo_name` filter optional → omitted filter searches every repo | backend retrieval | `qdrant_service.py:65-83`; `repo_api.py:65,108` | 01§11.7, 02 s11, 02§4 | code | confirmed | | CM-003 |
| CM-014 | Repository content (and user query) inserted verbatim into LLM prompt → prompt-injection surface | backend LLM | `backend/app/services/llm_service.py:65-90` | 01§11.10, 02 s12 | code | unconfirmed | | |
| CM-020 | `frontend_1.md` (dump of `.next/` output) contains the developer's local Windows home path incl. OS username (4×) and bloats repo (~2.3 MB) | repo hygiene | `frontend_1.md` (4 occurrences) | 01§11.13, 01§9 | code (grep) | confirmed | | CM-061 |
| CM-030 | Indexer ignore-list minimal; lockfiles, `dist/`, `build/`, `.venv/` and config files (`.json/.yml/.md`) are indexed; no secret filtering before sending to Gemini/Qdrant | backend ingest | `backend/app/services/file_service.py:4-39` | 02 s6 | code | unconfirmed | | CM-015 |
| CM-032 | `/scan-repo` returns full content of every file (+ parse) to any caller; called by 4 frontend components | backend API | `file_service.py:76-78`; `repo_api.py:27-40` | 02 s6, 02 "Other consumers" | code | confirmed | | CM-001, CM-003 |
| CM-041 | Full chat transcripts incl. retrieved source code persisted in browser `localStorage` (50 sessions) | frontend | `frontend/codemind-ai/src/app/chat/page.tsx:60-95` (`:88`) | 02 s15 | code | confirmed | | |
| CM-044 | FastAPI `/docs`, `/redoc`, `/openapi.json` publicly served | backend | `main.py:5` | 03 r6 | runtime | confirmed | | CM-003 |
| CM-052 | Compose publishes Qdrant on `0.0.0.0:6333` without API key | infra | `docker-compose.yml:4-5` | 03 r24 | runtime | confirmed | | CM-018 |
| CM-061 | Next.js build secrets committed to **public** repo history: preview-mode signing + encryption keys (`.next/cache/.previewinfo`) and RSC/server-action encryption keys (`.rscinfo`, 2 builds) | repo hygiene / secrets | `frontend_1.md:17107` (2 keys), `:17115`, `:36017`; introduced in commit `3da31c0` | 04 (gitleaks) | tool (gitleaks `generic-api-key` ×4, values redacted) + code | confirmed | | CM-020 |

## B. Dependencies (known vulnerabilities)

| ID | Title | Component | File:line | Source | Evidence | Status | Severity | Related |
|---|---|---|---|---|---|---|---|---|
| CM-062 | `next@16.2.6` (direct) has 25 published advisories incl. 2 rated critical by npm (fixed in `next@16.5.1`). Applicability to this app (client-only pages, no middleware/server actions/image optimization use found) **not yet assessed** | frontend deps | `frontend/codemind-ai/package.json:24` | 04 (npm audit) | tool | confirmed (present) | | CM-063 |
| CM-063 | 20 further npm advisories in transitive deps (dompurify via monaco-editor, postcss, sharp, brace-expansion, cross-spawn, js-yaml, nanoid, browserslist, source-map-js, zod, minimatch, @babel/core, typescript-eslint, baseline-browser-mapping); many dev/build-time only | frontend deps | `frontend/codemind-ai/package-lock.json` | 04 (npm audit) | tool | confirmed (present) | | CM-062 |
| CM-064 | `GitPython==3.1.50`: 30 unique advisories (incl. clone option-injection guard bypasses, RCE in `check_unsafe_options`, submodule/config handling); fixed in `3.2.1`. Relevant: app calls `Repo.clone_from()` with a user-supplied URL | backend deps | `backend/requirements.txt:11`; used at `repo_service.py:48` | 04 (pip-audit) | tool | confirmed (present) | | CM-006 |
| CM-065 | `starlette==1.0.0`: 5 advisories (Host-header URL reconstruction, request-path validation, form limits, Windows StaticFiles, method dispatch); fixed in `1.3.1` | backend deps | `backend/requirements.txt:47` | 04 (pip-audit) | tool | confirmed (present) | | |
| CM-066 | Other Python advisories: `urllib3` 2.7.0 (3), `anyio` 4.13.0 (2), `h2` 4.3.0, `hpack` 4.1.0, `certifi` 2026.4.22, `protobuf` 4.25.9, `orjson` 3.11.9 (3, no fix published), and unused `langchain`/`langgraph-*`/`langsmith` (5); plus `pip 24.0`/`setuptools 79.0.1` in the venv | backend deps | `backend/requirements.txt` | 04 (pip-audit) | tool | confirmed (present) | | CM-019 |

## C. Correctness / reliability

| ID | Title | Component | File:line | Source | Evidence | Status | Severity | Related |
|---|---|---|---|---|---|---|---|---|
| CM-011 | CORS `"https://*.vercel.app"` is treated as a literal and matches nothing; preview deployments get 400 on preflight | backend | `main.py:14` | 01§11.8, 03 r14 | runtime | confirmed | | CM-015 |
| CM-012 | Re-indexing appends duplicate points (random `uuid4` IDs, no delete-by-repo) | backend storage | `qdrant_service.py:41` | 01§11.9, 02 s9 | code | confirmed | | CM-033 |
| CM-013 | No indexing status; frontend marks repo "synced" when indexing is merely queued | backend + frontend | `repo_api.py:48-59`; `repositories/page.tsx:211-225`, `:277-292` | 01§11.9, 02 s4, 02§3 | code | confirmed | | CM-043, CM-060 |
| CM-022 | Frontend and backend derive repo name differently (`.git` suffix vs anywhere) → mismatched names → 404 / empty index | frontend + backend | `repositories/page.tsx:61-66`; `repo_service.py:31-35` | 02§3 | logic | unconfirmed | | CM-006 |
| CM-023 | Frontend accepts GitLab and `git@github.com:` URLs; backend rejects them → guaranteed failure | frontend | `repositories/page.tsx:110-116` | 02 s1, 02§3 | code | confirmed | | |
| CM-025 | Qdrant collection never auto-created; on a fresh Qdrant every upsert fails and is silently counted "skipped" | backend ingest | `qdrant_service.py:16-30` (only caller `repo_api.py:45`); `repo_service.py:156-164` | 02 s5, 02§3 | runtime (03 r10: collection absent on fresh Qdrant) + code | confirmed | | |
| CM-026 | Prompt receives chunk text only (no file name/path/lines) → model cannot ground file citations; UI shows 3 of 5 sources and drops path/lines | backend LLM + frontend | `repo_api.py:85,95`; `llm_service.py:35-92`; `chat/page.tsx:426-442` | 02 s12/s14/s15, 02§3 | code | confirmed | | CM-027 |
| CM-027 | Placeholder UI: static "AI Reasoning" panel; fallback `result.py`/`python`; fake score-bar widths | frontend | `chat/page.tsx:165,188-195`, `:225`, `:436-439` | 02 s15 | code | confirmed | | CM-026 |
| CM-028 | Frontend aborts `/ask` at 45 s while backend retry chains can run minutes, occupying a 4-worker shared executor | frontend + backend | `chat/page.tsx:46,420`; `embedding_service.py:52-123`; `repo_service.py:16` | 02 s10, 02§3 | code | unconfirmed | | CM-034 |
| CM-029 | `GET /collection-info` returns 500 in every state (connection refused / unhandled 404 / `AttributeError: vectors_count`) | backend API | `repo_api.py:122-130` (`:127`) | 02§3, 03 r8/r10/r12 | runtime | confirmed | | CM-018 |
| CM-031 | Files > 250 kB and non-UTF-8 files silently produce no chunks | backend ingest | `file_service.py:68-74,101-106` | 02 s6 | code | confirmed | | |
| CM-033 | Chunking: Python keeps only functions/classes (module-level code dropped; def-less files → 0 chunks; methods stored twice); other languages = whole file; line ranges not per sub-chunk | backend ingest | `tree_sitter_parser.py:28-65` (`:64`); `file_service.py:80-99`; `repo_service.py:85-103` | 02 s7 | code | confirmed | | CM-012 |
| CM-034 | Embedding: fixed `sleep(0.7)` before every call, strictly sequential; up to 7 retries waiting 15–105 s; no `taskType` | backend embedding | `embedding_service.py:52`, `:54-123` | 02 s8; 04 (semgrep `arbitrary-sleep`) | code + tool | confirmed | | CM-028 |
| CM-035 | Retrieval: top-5 hard-coded, no minimum score; context budget stops at first overflowing chunk | backend retrieval | `qdrant_service.py:81`; `llm_service.py:52-56` | 02 s11/s12 | code | confirmed | | |
| CM-037 | App fails at import without `GOOGLE_API_KEY` → entire API (incl. `/`, `/docs`) down | backend | `llm_service.py:14-17` | 02 s13, 03 r3 | runtime | confirmed | | CM-038 |
| CM-038 | `docker-compose.yml` does not pass `GOOGLE_API_KEY` to backend | infra | `docker-compose.yml:13-16` | 03 r3 | code (runtime effect inferred) | confirmed | | CM-037, CM-047 |
| CM-039 | Gemini generation retries every exception (incl. non-retryable 4xx); final error re-raised as bare `Exception` → generic 500 | backend LLM | `llm_service.py:111-165` | 02 s13 | code | confirmed | | |
| CM-040 | Language names like `C++`, `C/C++ Header` lower-cased and passed to Monaco as language IDs (likely no highlighting) | frontend | `chat/page.tsx:439` | 02 s15 | unverified | unconfirmed | | |
| CM-042 | Existing clone is never refreshed (`already_exists` returned forever) | backend clone | `repo_service.py:40-44` | 02 s3 | code | confirmed | | CM-006 |
| CM-043 | `/index-repo` does not check the repo exists; wrong name "indexes" 0 chunks silently in background | backend API | `repo_api.py:53-54` | 02 s4 | code | confirmed | | CM-013 |
| CM-045 | `/` is a static message (200 even with Qdrant down); no real health/readiness endpoint | backend | `main.py:22-24` | 03 r5/r7 | runtime | confirmed | | |
| CM-053 | Symlinks inside cloned repos: handling by `os.walk`/`open` not verified | backend ingest | `file_service.py:46-77` | 02§5 | unverified | unconfirmed | | CM-001 |
| CM-056 | Settings page is entirely placeholder: model selector (GPT-4o / Claude 3.5 Sonnet / Llama 3.1), temperature, indexing depth, ignore patterns, custom instructions — none wired to backend | frontend | `frontend/codemind-ai/src/app/settings/page.tsx:20-22,40,47,58,124` | 03b F3 | code | confirmed | | CM-059 |
| CM-067 | mypy: 7 type errors (e.g. `file_data["parsed"] = dict` where dict typed `dict[str,str]`; `background_tasks: BackgroundTasks = None`) | backend | `file_service.py:69,88,103,109`; `repo_api.py:51`; `embedding_service.py:60`; `tree_sitter_parser.py:16` | 04 (mypy) | tool | confirmed | | |
| CM-068 | Error-handling quality: blind `except Exception` (4), raising bare `Exception` (10), `raise` without `from` in except (B904 ×2), `os.getenv` with int default (PLW1508), function-local imports | backend | `repo_service.py:63,68,74,156`; `file_service.py:108`; `llm_service.py:144`; `qdrant_service.py:10`; `repo_api.py:117,124` | 04 (ruff) | tool | confirmed | | CM-039 |

## D. Configuration / build / infra / maintainability

| ID | Title | Component | File:line | Source | Evidence | Status | Severity | Related |
|---|---|---|---|---|---|---|---|---|
| CM-015 | `config.py` (23 settings, `get_settings`) is imported nowhere; services hard-code their own values | backend | `backend/app/config.py:1-88` | 01§6, 01§11.11, 02§3 | tool (vulture: all 23 attrs + `get_settings` unused) + code | confirmed | | CM-024 |
| CM-016 | Both containers run as root (no `USER`) | infra | `backend/Dockerfile:13`; `frontend/codemind-ai/Dockerfile:11` | 01§8, 01§11.12 | tool (semgrep `missing-user` ×2) | confirmed | | CM-051 |
| CM-017 | `.dockerignore` files misplaced (not at build-context root) → host `node_modules`/`.next` (570 MB) copied into image; frontend image build fails when local `node_modules` exists | infra | `frontend/.dockerignore`; `backend/app/.dockerignore` | 01§8, 01§11.12, 03 r23 | runtime | confirmed | | CM-047 |
| CM-018 | Qdrant image untagged (`latest` = 1.20.3 today) vs pinned `qdrant-client==1.18.0` → client warns "incompatible" | infra | `docker-compose.yml:3`; `backend/requirements.txt:42` | 01§11.12, 03 r9 | runtime | confirmed | | CM-029 |
| CM-019 | Python deps partly unpinned (tree-sitter grammars, grpcio, protobuf), duplicated (`httpx`), and include unused heavy packages (`langchain`, `langgraph*`, `langsmith`, `networkx`, `numpy`, `colorama`); no lockfile | backend deps | `backend/requirements.txt` | 01§7, 01§11.12, 03 r1 | code + runtime (resolver backtracking) | confirmed | | CM-066, CM-071 |
| CM-021 | `arch.txt`, `backend_arch.txt` tracked although listed in `.gitignore` (stale source dumps) | repo hygiene | `.gitignore:44-45` | 01§1, 01§11.13 | code | confirmed | | |
| CM-024 | Compose sets unused `OLLAMA_HOST` and declares unused `ollama_data` volume | infra | `docker-compose.yml:16`, `:33` | 01§6, 02§3 | code | confirmed | | |
| CM-046 | `npm run lint` fails (2 errors: setState-in-effect `history/page.tsx:92`, immutability `Topbar.tsx:130`; 2 warnings); `next build` doesn't lint | frontend | `src/app/history/page.tsx:92`; `src/components/layout/Topbar.tsx:130`, `:67`; `src/app/architecture/page.tsx:83` | 03 r18; 04 (ESLint) | runtime + tool | confirmed | | |
| CM-047 | `docker compose up --build` end-to-end not verified (sandbox build containers have no egress) — **pending user run** | infra | `docker-compose.yml` | 03 r21/r22 | unverified | unconfirmed | | CM-017, CM-038 |
| CM-048 | Frontend Dockerfile uses `npm install` (ignores lockfile); observed npm exiting 0 after failing, deferring the error | infra | `frontend/codemind-ai/Dockerfile:6` | 03 r22 | runtime | confirmed | | |
| CM-049 | No automated tests of any kind on any ref; no test tooling | repo | — | 01§9, 03 r25/r26, 03b §2 | runtime + code | confirmed | | |
| CM-050 | `NEXT_PUBLIC_API_URL` defaults to `http://localhost:8000` when unset at build time (baked into bundle) | frontend | `src/lib/api/client.ts:1`; `FileExplorer.tsx:28` | 03 r16 | runtime | confirmed | | CM-055 |
| CM-051 | Base images not pinned by digest (`python:3.11-slim` → Debian trixie now; `node:20-alpine`); apt without `--no-install-recommends`/cache cleanup | infra | `backend/Dockerfile:1,5`; `frontend/codemind-ai/Dockerfile:1` | 03 §4.1; 04 (semgrep ×5) | tool | confirmed | | CM-016 |
| CM-054 | Root `requirements.txt` (`google-generativeai==0.8.6`) unused and inconsistent with backend deps | repo | `requirements.txt:1` | 01§7 | code | confirmed | | |
| CM-055 | Duplicated API access: `FileExplorer` re-declares `BASE_URL` and calls `fetch` directly instead of `client.ts` | frontend | `src/components/layout/FileExplorer.tsx:28,141` | 01§5, 02 "Other consumers" | code | confirmed | | CM-050 |
| CM-057 | **[FNP]** `/ask` raises `TypeError` on every call (passes `repo_name=` to unchanged `generate_response`) | backend API | FNP `repo_api.py` `_ask_sync` | 03b B7 | runtime (stubs) | confirmed | | |
| CM-058 | **[FNP]** Short-name → `owner__repo` suffix resolution is ambiguous across owners (`utils` → first `*__utils` found) | backend | FNP `repo_service.py:76-81,227-245` | 03b B2/B6 | runtime (stubs) | confirmed | | CM-006 |
| CM-059 | **[FNP]** `/settings` reports limits (4096 tokens, top-8, 20 000 chars) that services do not use | backend API | FNP `repo_api.py` `get_backend_settings` | 03b B8 | runtime (stubs) | confirmed | | CM-015, CM-056 |
| CM-060 | **[FNP]** `/index-status` is in-memory (lost on restart / multi-replica) and reports `done` even when 0 chunks indexed | backend API | FNP `repo_api.py` `_run_and_track` | 03b B5 | code | confirmed | | CM-013 |
| CM-069 | Dead frontend files: `settings/layouts.tsx` (misnamed, never applied), `GlassCard.tsx`, `GlowButton.tsx`, `Shimmer.tsx`, `lib/constants/code-samples.ts`, `lib/utils/repositories.ts` | frontend | see 05 §2 | 04/05 (knip + grep) | tool + code | confirmed | | 05 |
| CM-070 | Unused frontend deps: `@radix-ui/react-scroll-area`, `-select`, `-separator`, `-slider`; unused exports (`createCollection`, `buttonVariants`, `setStoredActiveRepo`, 4 motion presets, 3 types) | frontend deps | `package.json:14-17`; see 05 §2 | 04/05 (knip, depcheck) | tool + code | confirmed | | CM-069 |
| CM-071 | Unused backend packages installed in image (`langchain`, `langgraph`, `langgraph-*`, `langsmith`, `networkx`, `numpy`, `colorama`, 3 unused tree-sitter grammars) — duplicate detail of CM-019 | backend deps | `backend/requirements.txt` | 05 | code (grep of imports) | confirmed | | **dup of CM-019** |
| CM-072 | Unused / unreached backend endpoints from the UI: `/create-collection`, `/delete-collection`, `/collection-info` (no frontend caller) | backend API | `repo_api.py:43,115,122`; `client.ts:65-71` | 05 | code (grep) | confirmed | | CM-002, CM-029 |

### Duplicate / cross-reference map
- 02§3 "Repo identity" → CM-006 + CM-022 · "Allowed hosts" → CM-023 · "Config" → CM-015 + CM-024 · "Collection lifecycle" → CM-025 + CM-002 · "Status" → CM-013 · "Re-index" → CM-012 · "Citations" → CM-026 · "Timeouts" → CM-028 · "`/collection-info`" → CM-029.
- 03_BASELINE FAIL/UNVERIFIED rows → r3 CM-037 · r8/r10/r12 CM-029 · r9 CM-018 · r14 CM-011 · r18 CM-046 · r21/r22 CM-047 (+CM-048) · r23 CM-017 · r25/r26 CM-049 · r27 (E2E not run) → covered by CM-047/CM-049. N/A rows: r7 → CM-045.
- Tool findings that duplicate existing items: vulture `config.py` → CM-015 · semgrep `arbitrary-sleep` → CM-034 · semgrep `missing-user` → CM-016 · semgrep `dockerfile-source-not-pinned` → CM-051 · ESLint → CM-046 · pip-audit langchain family → CM-066/CM-019 · gitleaks file → CM-061 (related CM-020).
- IDs CM-036 (context-budget break) was folded into CM-035 before publication and is intentionally unused.

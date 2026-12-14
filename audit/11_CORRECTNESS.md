# 11 — Correctness, reliability and UI behaviour (Section C)

Branch `fix/section-c-correctness` (rebuilt on the Section B tip). Rules: `audit/FIX_RULES.md`.
Decisions: `audit/STATE.md` → Decisions 5 (C: D1–D4).

## Batch C1 — backend pipeline

| Commit | Issues | Change |
|---|---|---|
| `82c3cc7` | CM-037, CM-045 | Lazy Gemini client: the backend starts and serves without `GOOGLE_API_KEY`; `/search`, `/ask` → 503 with a clear message; indexing stops with it. `GET /health`: Qdrant reachable, collection exists, key configured, models in effect; never calls Gemini. |
| `e065621` | CM-039, CM-034 | Typed `GeminiError`s mapped to 429/502/503/504. Embeddings via `batchEmbedContents` (`EMBEDDING_BATCH_SIZE` 50), `RETRIEVAL_DOCUMENT` for chunks and `RETRIEVAL_QUERY` for questions; only 429/5xx/network/timeouts retried, capped jittered backoff, `Retry-After`, attempt cap and overall deadline; fixed `sleep(0.7)` removed (`EMBEDDING_RATE_LIMIT_SECONDS`). Generation: 4xx not retried, typed errors, request timeout. |
| `15269e2` | CM-035 | `SEARCH_LIMIT`, `SEARCH_SCORE_THRESHOLD` (0 = off), de-duplicated results, context budget skips an oversized chunk. |
| `450210a` | CM-012, CM-042, CM-031 | Deterministic point ids (uuid5 of repo, path, position, content hash); the repo's points are replaced on re-index (deleted just before the first new batch is stored); clones refreshed (shallow fetch + reset, hardened git, timeout) with a notice when that fails; `/index-status` lists skipped files with reasons. |
| `49435c0` | CM-028 | `ASK_DEADLINE_SECONDS` (40) bounds `/ask`; embedding and generation get the remaining budget; route stops at deadline + 2 s with 504; UI aborts at 45 s. |
| `19e6b4c` | CM-067, CM-068 | mypy 0 errors; ruff B904/BLE001/TRY002/PLW1508/E722/B023/PLC0415 clean (two deliberate catch-alls with reasoned `noqa`); latent closure bug in `secret_filter` fixed. |

Gemini API facts checked against the official reference on 2026-12-14: `POST /v1beta/models/{model}:batchEmbedContents`, body `{"requests": [{model, content, taskType}]}`, response `{"embeddings": [{"values"}]}` in order; task types include `RETRIEVAL_DOCUMENT`, `RETRIEVAL_QUERY`, `CODE_RETRIEVAL_QUERY`; key in `x-goog-api-key`. No batch-size limit is stated there (hence the conservative default). Existing indexes must be re-indexed (task types changed).

Checks after C1: backend suite **398 passed** (new: `test_19`–`test_23`); frontend 35 pass, tsc clean, lint 0 errors, build OK; `audit/local/smoke.ps1` all ok; live: `/health` ok/degraded, backend without any key serves `/` and answers 503 on `/search`.
Not verified: real Gemini behaviour (dummy key); `SEARCH_SCORE_THRESHOLD` and `EMBEDDING_BATCH_SIZE` need tuning with a real key (optional C4).

## Batch C2 — chunking (decision D4)

| Commit | Issue | Change |
|---|---|---|
| `1acf301` | CM-033 | `services/chunker.py`: tree-sitter pieces for Python, JavaScript, TypeScript/TSX, Java (functions with decorators and doc comment; class header + each method once; module-level code kept); line windows for other languages; `CHUNK_MAX_CHARS` 2000, `CHUNK_OVERLAP_LINES` 2; a single huge line sliced; syntax errors still index every line. |

Tests: `test_24_chunking.py` (11): per-language fixtures, boundaries, no duplicates, exact line ranges, module-level code, huge single line, empty file, syntax errors. Also run over 139 files of this repository (Python, TS/TSX, JS, Markdown): 2,415 chunks, every range exact, no oversized chunk, no non-blank line lost. Backend suite 409 passed. Existing indexes must be re-indexed.

## Batch C3 — frontend (decisions D1, D2, D3)

| Commit | Issues | Change |
|---|---|---|
| `cd694c5` | CM-099 | `app/not-found.tsx` (HTTP 404 inside the app shell, links to every page); a title per route via segment `layout.tsx` and the template "%s · CodeMind AI"; misnamed `settings/layouts.tsx` → `layout.tsx`. |
| `a74f569` | CM-023, CM-087, CM-086 | `checkGithubUrl` = backend `parse_github_url` rule in the browser (GitLab, SSH, http, ports, credentials, queries refused before any request); GitHub-only copy; Add dialog with `role="dialog"`, `aria-modal`, label/description, Escape, Tab trap, focus restore; URLs stored and shown with `https://`. |
| `c62b2c7` | CM-091, CM-098, CM-095 (topbar, D1) | `lib/importGraph`: imports resolved per language from the importing file (JS/TS relative paths and `@/` from the nearest `src/`, Python packages from the file's directory upwards, relative imports); cap announced; directories counted like Chat. Overlays: centred error-aware status, controls bottom centre, dark minimap, `fitView` padded with `minZoom` 0.1, wider grid. Topbar: RUN ANALYSIS rescans, context toggle, settings link; bell and "JD" avatar removed. |
| `c750a6e` | CM-096 (D2) | Sidebar identity ("Lead Developer", "Pro Plan") and quota ("650k / 1M") removed; Backend card with status and models from `GET /health`; one shared 30 s poll (`lib/useHealth`). |
| `12db122` | CM-056 (D1, D3) | Settings: placeholder controls and Save removed; new `GET /config` (allow-list of non-secret effective settings with their variable names; never keys, tokens or URLs); browser preferences saved on change: editor font size, chat history on/off. |
| `311a505` | CM-026 (UI), CM-027, CM-040, CM-089, CM-095 (Chat, Files) | `/ask` and `/search` return one source shape (relative path, line range, piece name, score, whole piece). Chat lists every source with its real values; the editor numbers lines from the piece's first line and uses a language table for Monaco; reasoning panel, fake bars, fallbacks, GEMINI-1.5-FLASH, TRACE, paperclip removed; status bar from `/health`. History keeps references only. Files: Enter obeys the disabled button, unique keys, whole pieces, fake buttons removed. |
| `19b1d45` | CM-038 (config part) | `docker-compose.yml` passes `GOOGLE_API_KEY=${GOOGLE_API_KEY:-}` from the environment (test_08); running Docker stays out of scope. |

Tests added: backend `test_19` (+1, `/config` returns no secret), `test_21` (+2, source shape), `test_08` (+1); frontend `sources`, `health`, `importGraph`, `preferences` (new), `repoId` (+3), `chatHistory` (+1).
Each C3 commit was exported with `git archive` and type-checked and unit-tested on its own (tsc 0 errors at every commit).

Live pass (local stack, dummy key; no Gemini call): titles on every page and a real 404; Settings shows the backend values and saves preferences; sidebar and Chat status "Ready" with the backend's models; context toggle; five stubbed `/ask` sources (stub in the page only) listed with path, lines, name and score, editor lines from 40, font size applied; GitLab and SSH URLs refused with no `/clone-repo` request; Escape closes the dialog and focus returns; Enter sends no search without a repository; Architecture on the local clone: 58 files, 3 directories, 73 import links, no node under a panel; backend log: 0 errors.

## Already-fixed rows, re-verified at the end of Section C

| Rows | How |
|---|---|
| CM-011, CM-075 | test_07 (full suite) |
| CM-013, CM-085 | test_10, indexing.test.mjs |
| CM-025, CM-029, CM-083 | test_09 |
| CM-043 | test_01, test_10 |
| CM-084 | client.test.mjs |
| CM-088 | fileTree.test.mjs |
| CM-092 | repoSummary.test.mjs; Chat error bubble kept in the C3 rewrite |
| CM-082 | live: topbar switch on Architecture → exactly one `/repo-files` request |
| CM-090 | live: topbar menu shows the backend's error for a repository that is not cloned |
| CM-093 | live: History shows "Clear all" and per-session delete (nothing deleted) |
| CM-094 | live: Files and Repositories load with no hydration error in the console |
| CM-097 | live at 375 px: no horizontal overflow, drawer opens and closes on navigation |

CM-022 verified fixed by `4e51ea1` (backend-only id derivation, test_03; frontend uses the returned `repo_id`). CM-026 backend part (prompt) verified by test_13.

## Section C result

All 27 in-scope rows are fixed (CM-038: config part; its Docker part is out of scope). Final checks: backend 413 passed (2 known deprecation warnings, CM-101); mypy 0; ruff (CM-068 rules) clean; frontend 53 tests pass, tsc clean, lint 0 errors / 1 warning (`showRepoPills`, CM-046, Section D), build OK.
Not verified: real Gemini behaviour (C4 not run: no real key was provided); re-index of existing data is required after CM-033/CM-034.

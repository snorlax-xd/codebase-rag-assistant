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

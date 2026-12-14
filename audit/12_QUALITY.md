# 12 — Quality gates (Section D3)

Branch `fix/section-d-cleanup`. One command runs every automated check:

```powershell
powershell -ExecutionPolicy Bypass -File audit\local\test-all.ps1
```

Steps: backend tests with line coverage (`audit/local/pycoverage.py`), ruff, mypy, frontend tests with coverage (Node's built-in `--experimental-test-coverage`), `tsc --noEmit` (strict), ESLint, `next build`, pip-audit on `backend/requirements.lock`, npm audit. It prints a PASS/FAIL table and exits 0 only if every step passed; reports go to `C:\cm-local\reports`. `-SkipAudits` leaves out the two registry queries; `-SkipBuild` the build.

Result on 2026-12-14: **ALL 8 STEPS PASSED** (build run separately: PASS).

| Gate | Configuration | Result |
|---|---|---|
| Backend tests | `tests/audit/security` (pytest 9.2) | 435 passed (433 at the coverage run, +2 for CM-102) |
| ruff | `backend/pyproject.toml`: E, F, W, I, B, BLE, UP, RUF, PLC0415, TRY002, PLW1508; line length 120; one justified exception (E402 in `main.py`: logging is configured before the app is imported) | clean |
| mypy | `backend/pyproject.toml`: `check_untyped_defs`, no implicit Optional, unused-ignore warnings; tree-sitter grammars (untyped) ignored | 0 errors in 18 files |
| Frontend tests | `node --test` (Node 24) | 55 passed |
| tsc | `strict: true` | 0 errors |
| ESLint | `eslint-config-next` | 0 errors, 0 warnings |
| Build | `next build` | OK, 8 routes |
| pip-audit | `requirements.lock` with hashes | no known vulnerabilities |
| npm audit | `package-lock.json` | 0 vulnerabilities |

## Coverage

Backend: the `coverage` / `pytest-cov` packages are not installed and could not be downloaded in this session, so `audit/local/pycoverage.py` measures line coverage with the standard library (a line tracer limited to `backend/app`, executable lines from compiled code objects, as coverage.py does). Tests that start a fresh interpreter on purpose (start-up configuration, link handling) are not counted, so the real figure is slightly higher.

Backend total: **1528/1599 lines = 95.6 %** (in-process tests; child-interpreter tests not counted)

| Module | Lines hit | Lines | Coverage | Lines not run |
|---|---:|---:|---:|---|
| `app/services/file_service.py` | 123 | 136 | 90.4 % | 66-67, 99-101, 110, 118-119, 158-162 |
| `app/repo_paths.py` | 105 | 113 | 92.9 % | 60, 89-91, 104, 137-138, 140 |
| `app/services/chunker.py` | 159 | 170 | 93.5 % | 65-67, 126, 142-143, 151, 162, 175, 177, 179 |
| `app/services/repo_service.py` | 203 | 214 | 94.9 % | 52-55, 58-59, 119-120, 235-237 |
| `app/logging_setup.py` | 38 | 40 | 95.0 % | 62-63 |
| `app/config.py` | 78 | 82 | 95.1 % | 19-20, 29-30 |
| `app/api/repo_api.py` | 248 | 260 | 95.4 % | 167-175, 197-198, 244 |
| `app/services/embedding_service.py` | 108 | 112 | 96.4 % | 56-57, 120, 149 |
| `app/errors.py` | 28 | 29 | 96.6 % | 46 |
| `app/services/imports.py` | 29 | 30 | 96.7 % | 28 |
| `app/services/llm_service.py` | 101 | 104 | 97.1 % | 85, 155, 169 |
| `app/limits.py` | 49 | 50 | 98.0 % | 36 |
| `app/main.py` | 28 | 28 | 100.0 % |  |
| `app/security.py` | 28 | 28 | 100.0 % |  |
| `app/services/gemini_errors.py` | 27 | 27 | 100.0 % |  |
| `app/services/index_status.py` | 50 | 50 | 100.0 % |  |
| `app/services/qdrant_service.py` | 80 | 80 | 100.0 % |  |
| `app/services/secret_filter.py` | 46 | 46 | 100.0 % |  |

Before D3 the total was 93.9 % and the weakest modules were `qdrant_service.py` (81 %) and `llm_service.py` (87 %). What changed and what is still not run:
- `qdrant_service.py`, `llm_service.py`: before D3 the store step (`store_embedding`) and the generation client (`get_client`, error classification) were never executed because the harness replaces them. D3 added an end-to-end indexing test (scan → chunk → fake embeddings → the real `store_embedding` → Qdrant mock: one point per piece with its id, path and line range) and tests for every error branch and the client's key/timeout. `qdrant_service.py` is now fully covered; in `llm_service.py` three defensive lines remain.
- `file_service.py`, `repo_paths.py`: OS error branches (unreadable directory, link checks that only fail on some filesystems).
- `chunker.py`: fallbacks for grammar node shapes the fixtures do not contain.

The core pipeline (clone, scan, chunk, embed with Gemini replaced, store, retrieve, prompt, every API route) is covered by tests.

Frontend: 94.4 % lines / 88.3 % branches / 90.0 % functions of the `src/lib` modules the Node tests load (weakest: `repoId.ts` 79.8 %, `client.ts` 88.0 %, `preferences.ts` 89.1 %). React components and pages have no automated tests (no component test runner is installed); they were checked by hand in the browser after every batch (`audit/07`, `audit/11`, Section D regression).

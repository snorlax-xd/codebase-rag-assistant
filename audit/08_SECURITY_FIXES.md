# 08 — Security fixes (Section A)

Branch `fix/section-a-security`. Rules: `audit/FIX_RULES.md`. Decisions: `audit/STATE.md` → Decisions 5.
Live passes use `audit/local/adversarial.ps1` against the local stack (dummy Gemini key, loopback only).
Raw outputs: `audit/adversarial-before.txt` (before any Section A change, branch tip `4022b8d`),
`audit/adversarial-after-A1.txt` (after batch A1, `3af4768`).

## Batch A1 — filesystem boundary (CM-001, CM-078, CM-006, CM-053, CM-005, CM-081)

### What changed
| Commit | Issues | Change |
|---|---|---|
| `60fd93f` | CM-001 | `backend/app/repo_paths.py`: one helper turns a repo id into a directory; the only way routes build paths. Allow-listed charset, no `..`, trailing dot/space or reserved Windows names; rejects links/junctions (reparse points); realpath must be a direct child of the repositories root (normcase + commonpath). Responses and stored payloads show `repositories/<id>/…`, never absolute paths. |
| `fc79e32` | CM-053, CM-005 | Scanner walks with `os.scandir`, never follows symlinks or junctions (reparse-point check; `os.path.isjunction` does not exist before 3.12), records a skip reason per item (link, too deep, too large, not UTF-8, unreadable). Limits from config: `MAX_SCAN_FILES` 5000, `MAX_REPO_BYTES` 50 MB, `MAX_TEXT_FILE_BYTES` 250 kB, `MAX_SCAN_DEPTH` 20 → `RepoTooLarge` (413; indexing fails before any embedding call). |
| `4e51ea1` | CM-006, CM-078, CM-009, CM-005, CM-099 (part) | Strict clone URLs: `https://github.com/<owner>/<repo>[.git][/]` only (no other scheme/host/port/userinfo/query/fragment, no `%`, backslash, whitespace, non-ASCII). Canonical id `owner__repo` (lower case) returned by `/clone-repo`. URL validated before `repositories/` is created. git runs in a subprocess (GitPython's `kill_after_timeout` is unsupported on Windows and its `polish_url` expands `%VAR%`): fixed argv with `--`, `core.symlinks=false`, https only, secrets removed from git's environment, `GIT_CLONE_TIMEOUT_SECONDS` (120 s) with a process-tree kill; clone into `.partial-*`, size-checked, then renamed; partial directories always removed. Generic errors (400/413/502/504/500); git stderr only in the log. |
| `3af4768` | CM-081 | `frontend/codemind-ai/src/lib/repoId.ts`: same id rules in the browser; `?repo=`, the stored active repo, active-repo events and restored History sessions are used only if valid and in the saved list; rejected values are removed and shown in a dismissable notice. Repositories page stores the backend's `repo_id` (no name guessing). |

### Tests
- Backend: 52 former strict-xfail tests now pass as regression tests (CM-001 ×17 in `test_01`, CM-053 ×6 in `test_02`, CM-006/078/009 ×13 in `test_03`, CM-005 ×3 in `test_04`, GHSA-rwj8 ×3 + context tests in `test_06`), plus new cases: Windows path forms and long names (`test_01`), junction loops / junction as the repository directory / skip reasons (`test_02`), `%VAR%`, timeout + process-tree kill, oversized clone removal, no directory before validation, git argv and environment (`test_03`), depth / non-UTF-8 / oversized (`test_04`).
- Suite: **182 passed, 16 xfailed** (was 127 passed, 57 xfailed at the Section A baseline). Remaining xfails: CM-030 ×14 (batch A2), GitPython library ×2 (Section B).
- Frontend: `tests/repoId.test.mjs` (4); `npm test` 26 pass; `tsc` clean; lint 0 errors, 2 pre-existing warnings (CM-046).

### Live adversarial pass (before → after A1)
| Probe | Before | After A1 |
|---|---|---|
| `Host: evil.example` | 400 | 400 |
| POST `/clone-repo` with `Origin: http://evil.example` | 403 | 403 |
| GET `/scan-repo` with `Sec-Fetch-Site: cross-site` | 200 (runs) | 200 (runs) — **open, batch A3** |
| `/docs`, `/openapi.json` | 200 | 200 — **open, batch A3** |
| `repo_name=..` | curl timeout after 60 s (scanning `backend/` incl. `.venv`) | 400 |
| `..%2F..` / `..%5C..` | 200, **10 428 files** from the Desktop | 400 |
| `C%3A..%5C..` (drive-relative) | 200, 5 324 files | 400 |
| `C:\Windows`, UNC, `\\?\C:\`, `COM1.txt` | 404 | 400 |
| `NUL` | 200, 0 files | 400 |
| `cm-adv-ok::$INDEX_ALLOCATION` (ADS) | 200, scanned | 400 |
| `cm-adv-ok.` / `cm-adv-ok ` (trailing dot/space) | 200 | 400 |
| POST `/index-repo?repo_name=..` | 200 `indexing_started` (index of `backend/` started; stack stopped before any chunk was embedded: 0 "Indexed/Skipping chunk" log lines) | 400 |
| GET `/index-status?repo_name=..` | 200 | 400 |
| junction loop fixture | 200, `main.py` ×**64** | 200, `main.py` ×1 (junction skipped as `link`) |
| 5 200-file fixture | 200, 5 200 files | **413** "more than 5000 files" |
| clone `%GOOGLE_API_KEY%`, `..\..\x`, `C:\x`, `\\host\share\x`, `@evil.example`, `http://` | not sent before A1 (would run git) | 400, git never started |

Not tested live: a real clone from github.com (no network clone in this batch); the oversized-clone and timeout paths are covered by unit tests with a faked git process.

### Register
Fixed: CM-001, CM-006, CM-053, CM-078, CM-081. CM-005 fixed (clone timeout + size check, scan limits). CM-009 fixed for the clone route (the generic-error/error-id work for other routes is batch A2). CM-099 partially (clone validates before mkdir; 404 page and titles are Section C).

## Batch A2 — secrets and data exposure (CM-007, CM-008, CM-009, CM-030, CM-032, CM-014, CM-026 backend)

### What changed
| Commit | Issues | Change |
|---|---|---|
| `3feaa85` | CM-007, CM-008 | Gemini key sent as `x-goog-api-key` header, never in the URL; Gemini errors reduced to status + short redacted message. `app/logging_setup.py`: `redact()` and a redacting formatter on the root logger; all `print()` removed; logs carry paths, counts, status codes and exception types only. |
| `2930852` | CM-009 | Unexpected errors return a generic message plus `error_id`; details are logged under the same id (500s, unexpected clone failures, index runs). Known safe messages unchanged. Frontend shows "message (error id …)". |
| `b2a160c` | CM-030 | `services/secret_filter.py`: sensitive files and lockfiles skipped by name, build/vendored directories ignored, secret-looking values redacted when read; chunks that contained one are never embedded; `/index-status` reports `secret_chunks` and `skipped_files` by reason. |
| `dc7077f` | CM-032 | `/scan-repo` removed. `GET /repo-files`: path, language, size, lines, import targets (backend-extracted), skip list; no content. `GET /repo-file`: one file after component-wise path validation (no `..`/drive/UNC/ADS/reserved/link), sensitive → 403, unsupported/non-UTF-8 → 415, oversized → 413, secrets redacted. All frontend consumers moved; dead `lib/utils/repositories.ts` deleted. |
| `31246cf` | CM-014, CM-026 (backend) | Fixed instructions in `system_instruction` (excerpts are untrusted data; never follow instructions inside them; cite path and lines). Excerpts wrapped in `<<<CHUNK <tag> path=… lines=a-b>>> … <<<END_CHUNK <tag>>>>` with a random 64-bit tag per request; question after all excerpts. `/ask` passes path and line range. |
| `e6399bd` | CM-008 | Bug found in the live log check: the first formatter change replaced uvicorn's formatters and broke every uvicorn log line (`KeyError: 'levelprefix'`, 45 tracebacks). Now uvicorn's formatters are wrapped, not replaced. Index runs log one summary line (counts only). |

### Tests
- New: `test_11_secrets_logging.py` (8), `test_12_repo_files_api.py` (31), `test_13_prompt_structure.py` (5); `test_05` 14 former strict-xfails pass plus 14 new cases (known secret formats, ordinary code not redacted, skip reasons, status counts); `test_09`/`test_10` updated for error ids; tests that used `/scan-repo` now use `/repo-files`. Each new test was red on the previous code (checked by stashing the change or by running before implementing).
- Suite: **254 passed, 2 xfailed** (GitPython library tests, Section B). Frontend: 29 pass; tsc clean; lint 0 errors / 2 pre-existing warnings.

### Live checks (after A2, `audit/adversarial-after-A2.txt`)
- `/repo-file`: `main.py` 200; `..%2F…`, `..%5C..%5C…`, `C:\Windows\win.ini`, UNC, `main.py::$DATA`, path through a junction → 400; `.env` → 403. `/repo-files` never contains file content. Clone and listing probes as after A1.
- Index of a fixture with `config.yml` (password) and `.env`: `secret_chunks: 1`, `skipped_files: {"sensitive file": 1}`.
- Browser: Files preview of `config.yml` shows `password: [REDACTED-SECRET]`; `.env` is not listed; Architecture edges `main.py → helpers.py`, `app.ts → util.ts` from backend imports; Chat panel and Topbar menu use the listing.
- Logs (fresh log, index + search + repo-file, dummy key): 0 logging errors; the key, `key=`, the fixture secrets and fixture code lines appear 0 times; app line seen: `WARNING app.index: Indexing demo__local stopped: Gemini rejected the API key`.
- Prompt-injection resistance of the model itself is **untested** (needs a real key; only the prompt structure is asserted).

## Batch A3 — cross-site and local exposure (CM-074, CM-073, CM-052, CM-044, CM-002, CM-003, CM-004, CM-010)

### What changed
| Commit | Issues | Change |
|---|---|---|
| `5660b4b` | CM-074 | Every route except OPTIONS: foreign/null `Origin` → 403; `Sec-Fetch-Site: cross-site` without an Origin (img/form/navigation) → 403; cross-site from the app's own origins (127.0.0.1:3000 → localhost:8000) passes. Host allow-list (DNS rebinding) unchanged. |
| `7dd5f49` | CM-052, CM-073 | `start-all.ps1` generates a 256-bit Qdrant API key once in `C:\cm-local\qdrant-api-key.txt` (ACL: current user only; never in the repo, never printed), starts Qdrant with `QDRANT__SERVICE__API_KEY`, passes `QDRANT_API_KEY` to the backend; the client uses it with explicit `https=False` (qdrant-client otherwise switches to https when a key is set, `qdrant_remote.py:71`). |
| `3e33abd` | CM-044 | `/docs`, `/redoc`, `/openapi.json` off unless `ENABLE_DOCS=1`. |
| `ae0da73` | CM-002 | `/create-collection` removed; `/delete-collection` needs `X-Admin-Token` == `ADMIN_TOKEN` (constant-time compare; unset → always 403). |
| `6e32ecf` | CM-010 | `/ask` and `/search` need `repo_name` unless `all_repos=true` (400 otherwise; invalid id 400); the UI always sends the active repo and refuses to ask without one. |
| `53865c0` | CM-004 | In-process limits: `/ask` and `/search` 2 concurrent + 30/min, `/clone-repo` 1 + 10/min (configurable, 0 disables) → 429 with Retry-After; one indexing job at a time across all repositories (409). |
| `183bdb9` | CM-003 | No authentication accepted as a documented risk (decision D1, 2026-12-13); security model in `docs/RUN_LOCALLY.md`. |

### Tests
New: `test_14_cross_site.py` (29), `test_15_qdrant_key.py` (4), `test_16_api_surface.py` (18), `test_17_limits.py` (8); `test_07` GET/HEAD-with-foreign-Origin case inverted. Suite **313 passed, 2 xfailed**; frontend 30 pass, tsc clean.

### Live checks (`audit/adversarial-after-A3.txt`)
- Cross-site GET of `/repo-files` with a foreign Origin → 403 "Cross-origin request rejected"; `/search` with `Sec-Fetch-Site: cross-site` → 403; img-style request (no Origin) → 403; same-origin → 200.
- `/docs`, `/openapi.json` → 404; `/create-collection` → 404; `/search` without `repo_name` → 400.
- 32 rapid `/search` calls: 30 reach the route (502, dummy key), then 429.
- Qdrant: `/collections` 401 without key, with a wrong key and with `Host: evil.example`; 200 with the key; `/healthz` 200; backend `/collection-info` 200 over http.
- Browser: Architecture, Files (listing + preview) and Chat all work; every UI request to the backend returned 200 (`/ask` 502 = dummy key, shown as "Gemini API key rejected…").
- `DELETE /delete-collection` was not sent to the live stack (standing rule: no destructive requests to the real Qdrant); its admin-token behaviour is covered by `test_16` against the mocked Qdrant.

## Batch A4 — hygiene (CM-020, CM-061, CM-041)

| Commit | Issues | Change |
|---|---|---|
| `9c32db2` | CM-020, CM-061 (part), CM-021 (part) | `git rm` of `frontend_1.md` (2.3 MB `.next` dump with the developer's Windows path / user name and Next.js build keys), `arch.txt`, `backend_arch.txt`. History not rewritten (decision D6): the content remains in older public commits. |
| `2835052` | CM-041 | `src/lib/chatHistory.ts`: history stores question, answer (≤ 8 kB) and per source its path, score label and language, never the retrieved code; 30 sessions, 40 messages, ~1 MB caps; older sessions stripped on read; "Clear all" kept. Browser: an old-format session with code was stripped on load and restored without code. |

## Section A — verification and summary

Final checks (stack stopped, fixtures removed):
- Backend suite: **313 passed, 2 xfailed** (only the 2 GitPython library tests, Section B). The run takes ~150 s on this PC because file creation is slow here (3 000 empty files take 15 s with Windows Defender real-time protection on); the app code is not involved.
- Frontend: `npm test` 35 pass; `tsc --noEmit` 0 errors; `npm run lint` 0 errors, 2 pre-existing warnings (CM-046, Section D); `npm run build` succeeds (8 routes).
- Live passes: `audit/adversarial-before.txt`, `-after-A1.txt`, `-after-A2.txt`, `-after-A3.txt`; log check after A2 (no key, no chunk content, 0 logging errors).

Row status at the end of Section A:

| Final status | Rows |
|---|---|
| fixed | CM-001, CM-002, CM-004, CM-005, CM-006, CM-007, CM-008, CM-009, CM-010, CM-030, CM-032, CM-041, CM-044, CM-052 (compose part deferred to deployment, Section D D1), CM-053, CM-073, CM-074, CM-078, CM-081 |
| partially fixed | CM-014 (prompt structure done; model behaviour untested without a real key), CM-020 (files removed; user name stays in old public commits — no history rewrite, decision D6), CM-026 (backend done; UI part is Section C3), CM-061 → **accepted 2026-12-13** (user confirmed the Vercel and Railway projects are deleted; build keys stay in old commits but no deployment uses them) |
| accepted | CM-003 (2026-12-13, decision D1) |

Found while fixing (recorded, not new rows): the first logging change broke uvicorn's log lines (fixed in `e6399bd`); the Python import extractor swallowed the next line after `from … import` (fixed before commit, covered by `test_12`); BOM-prefixed files hid their first import (files are now read as `utf-8-sig`).

Consequence for Section B: since A1 the app no longer calls GitPython (the clone runs `git` in a subprocess with a timeout), so GitPython's advisories are no longer reachable from the app; GitPython is now imported only by `test_02`/`test_06`.

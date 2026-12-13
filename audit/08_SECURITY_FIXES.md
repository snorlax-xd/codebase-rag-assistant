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

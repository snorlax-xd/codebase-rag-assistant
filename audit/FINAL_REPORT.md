# CodeMind AI — final audit report

Repository `snorlax-xd/codebase-rag-assistant`, audited from `main` (application code at `334fd2b`).
Scope: **localhost-only, single user** (Windows, no Docker). Threat model: malicious repository content, malicious web pages reaching localhost (cross-site requests, DNS rebinding), secret leakage, vulnerable dependencies. Out of scope: public deployment and Docker builds.
Rules: `audit/FIX_RULES.md` (one issue per commit, a failing test first, register updated with every fix). Register: `audit/ISSUES.md` (101 rows). Date: 2026-12-14. Nothing has been merged, pushed or tagged.

## 1. Before and after

Register by severity. "Open at baseline" counts rows that were not fixed when the fix rules were set (`554a8a2`); CM-100, CM-101 and CM-102 were found during the work.

| Severity | Rows | Open at baseline | Fixed | Partially fixed | Accepted | Deferred | Not applicable | Duplicate | Open now |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Critical | 1 | 1 | 1 | – | – | – | – | – | 0 |
| High | 13 | 11 | 12 | – | – | – | 1 | – | 0 |
| Medium | 48 | 38 | 43 | 1 | 2 | – | 2 | – | 0 |
| Low | 38 | 30 | 30 | 1 | – | 6 | 1 | – | 0 |
| (duplicate) | 1 | 1 | – | – | – | – | – | 1 | 0 |
| **Total** | **101** | **81** | **86** | **2** | **2** | **6** | **4** | **1** | **0** |

By type: 52 bugs, 20 weaknesses, 13 confirmed vulnerabilities, 5 potential vulnerabilities, 10 recommendations.
`audit/local/check-register.py` passes: every row has a severity, a type and a final status, and every fixed row names its commit.

| Measure | Baseline (`03c`, `09` before) | Now |
|---|---|---|
| Automated tests | none (CM-049) | 435 backend (pytest) + 55 frontend (Node test runner), 0 expected failures |
| Backend line coverage | — | 95.6 % (`audit/12_QUALITY.md`) |
| ESLint | 2 errors, 2 warnings | 0 errors, 0 warnings |
| tsc (strict) | — | clean |
| mypy / ruff | 7 mypy errors, unconfigured | configured in `backend/pyproject.toml`, both clean |
| pip-audit | 52 advisories (requirements) / 60 (installed venv) | 0 (hash-checked `requirements.lock`) |
| npm audit | 21 (2 critical, 9 high, 9 moderate, 1 low) | 0 |
| Every route called once, live (`audit/endpoints-after-D.txt`) | — | 14/14 as expected after the CM-102 fix (before it, `/search` on a missing repository called Gemini: 502) |
| Adversarial pass (cross-site, rebinding, traversal, links, limits, clone URLs) | `adversarial-before.txt` (after `fix/localhost-only`): cross-site GETs answered, API docs public, traversal ids (`..`, `NUL`, ADS, trailing dot/space) and an oversized repo scanned with 200, index/status on `..` accepted | 37/37 probes refused or contained, identical to Section A3 (`adversarial-after-D.txt`) |

## 2. What was fixed, per branch

| Branch (in order) | Rows | What |
|---|---|---|
| `fix/localhost-only` | CM-011, 024, 054, 075, 079, 080 | Localhost CORS without Vercel, env templates, run-locally docs, compose and requirements leftovers. |
| `fix/broken-behaviour` | CM-013, 025, 029, 043, 082, 083, 084, 085, 088, 090, 092, 093, 094, 097 (+ CM-046 errors) | Index status and progress, collection auto-creation, `/collection-info`, missing-repo 404, event loop in Architecture, JSON errors inside CORS, readable API errors, invalid-key detection, File Explorer, topbar menu, chat errors, History, hydration, mobile drawer. |
| `fix/section-a-security` (`audit/08`) | CM-001, 002, 004–010, 014 (partial), 020 (partial), 022, 030, 032, 041, 044, 052, 053, 072, 073, 074, 078, 081 | Path traversal and repo ids, links/junctions, clone URL parsing (no git option or `%VAR%` injection), size/time limits, request limits, secret redaction before Gemini and in logs, prompt structure, Host allow-list, cross-site refusal, Qdrant API key, admin token, API docs off, file endpoints without content leaks, chat-history caps. |
| `fix/section-b-deps` (`audit/09`) | CM-018, 019, 062, 063, 064, 065, 066, 100 | Hash-locked Python dependencies, GitPython removed, Qdrant client/server aligned, Next.js/React and Monaco (bundled locally) updated, dompurify override, unused packages removed. |
| `fix/section-c-correctness` (`audit/11`) | CM-012, 022 (verified), 023, 026, 027, 028, 031, 033, 034, 035, 037, 038 (config part), 039, 040, 042, 045, 056, 067, 068, 086, 087, 089, 091, 095, 096, 098, 099 | Lazy Gemini client and `/health`, typed errors and bounded retries, batched embeddings with task types, configurable retrieval, deterministic ids and re-index, clone refresh, `/ask` deadline, per-language chunking with line ranges, Chat sources with path/lines/score, `/config` and real Settings, accessible Repositories dialog, import-aware Architecture graph, 404 page and titles. |
| `fix/section-d-cleanup` (`audit/12`) | CM-015, 021, 046, 049, 050, 055, 069, 070, 076, 077, 102 | Every setting from `config.py` (45 variables documented), one frontend config module, dead code removed, `.gitignore` for local artefacts, lint zero, ruff/mypy configured, `test-all.ps1`, coverage, register check, README / CONTEXT / RUN_LOCALLY rewritten; `/search` and `/ask` check the repository before calling Gemini (CM-102, found by the live endpoint probe). |

## 3. Accepted risks (signed off in chat)

| Row | Risk | Reason and compensating controls |
|---|---|---|
| CM-003 (Medium) | No authentication on the API. | Accepted 2026-12-13 for local single-user use. Host allow-list (rebinding), Origin + `Sec-Fetch-Site` checks (cross-site), Qdrant API key, admin token for destructive calls, request limits. Must be revisited before any deployment. |
| CM-061 (Medium) | Next.js build keys remain in old public commits. | Accepted 2026-12-13 after the user confirmed the Vercel and Railway projects are deleted; the file is gone from the branch; history not rewritten (decision D6). |

Partially fixed, for sign-off: **CM-014** (prompt injection: structure fixed and tested; the model's behaviour with a real key was not tested) and **CM-020** (the user name/path remains in older public commits; no history rewrite, decision D6).

## 4. Deferred to the deployment phase

| Row | Item |
|---|---|
| CM-016 | Containers run as root. |
| CM-017 | `.dockerignore` files are not at the build-context roots. |
| CM-047 | `docker compose up --build` was never run. |
| CM-048 | Frontend Dockerfile uses `npm install` instead of `npm ci`. |
| CM-051 | Base images not pinned by digest; apt packages unpinned. |
| CM-101 | Starlette's TestClient deprecation warning (needs a new dev package; no runtime effect). |

CM-057…060 exist only on `feature-next-phase` and are not applicable to `main` (decision D2).

## 5. Never tested

- **Real Gemini calls.** Section C4 was not run (no real key provided). Embedding and answer behaviour, rate limits, the score threshold and batch size, and the model's resistance to prompt injection in retrieved code (CM-014) were tested only against fakes and recorded API shapes. The dummy-key runs reached Gemini only to be refused.
- **Docker** (see section 4).
- **React components** have no automated tests; every page was checked by hand in the browser after each batch and in the final regression (all seven pages, titles, status, no overflow, 404).
- **A clean install of the backend from PyPI.** In the final regression the frontend was installed from the lock file in a clean clone (`npm ci`, offline from the npm cache) and passed tests, type check, lint and build; the backend's locked packages are not in the local uv cache and downloads were not permitted, so the clean clone's backend tests ran in the existing venv, which `test_18` checks against `requirements.lock`.
- **knip** (dead-code proof) could not be downloaded; removals were proven with grep, tsc and the build.

## 6. Recommended next phase

1. **Real-key evaluation** (Section C4 caps: one repository under 15 files, at most 60 embedding calls and 5 questions): tune `SEARCH_SCORE_THRESHOLD` and `EMBEDDING_BATCH_SIZE`, check answer quality and prompt-injection resistance; revoke the key afterwards.
2. **CI:** run `audit/local/test-all.ps1`'s steps on every pull request (Windows runner, or a Linux port of the script) plus `check-register.py`.
3. **Deployment hardening** before anything leaves localhost: authentication (CM-003), TLS, per-user data separation, secrets in a manager, rate limits per user.
4. **Docker:** the deferred rows (non-root users, `.dockerignore`, `npm ci`, pinned images), then an end-to-end `docker compose` run.
5. Component tests for the React pages (e.g. Vitest + Testing Library) and coverage with `coverage.py` once the packages can be installed.

## 7. Branches and merge plan (proposal — nothing merged, pushed or tagged)

```
origin/main (cdb3d91, an empty merge of f8e2645)
  └─ fix/localhost-only        12 commits  (e0a4ce4)
      └─ fix/broken-behaviour  19          (554a8a2)
          └─ fix/section-a-security  26    (9b848c3)
              └─ fix/section-b-deps  11    (e789ef2)
                  └─ fix/section-c-correctness  21  (97008d4)
                      └─ fix/section-d-cleanup  12+ (this report)
```

Each branch is a strict descendant of the one before (checked with `git merge-base --is-ancestor`); in total about 100 commits ahead of `origin/main`. `origin/main` has one commit outside the chain, `cdb3d91`, an empty merge whose tree equals `f8e2645` (already in the chain), so `main` cannot be fast-forwarded, but merging `fix/section-d-cleanup` into `main` is conflict-free (`git merge-tree`).

Options:
- **A. One pull request per section, stacked** (recommended): six PRs (`fix/localhost-only` → `main`, then each next branch onto the previous after it merges). Reviewable in the order the work was done; each section's report (`audit/08`, `09`, `11`, `12`) is its PR description. Merge each with a merge commit so the per-issue commits and hashes in the register stay valid.
- **B. One pull request** from `fix/section-d-cleanup` into `main` with a merge commit: fastest; the per-issue commits remain visible.

Do not squash: the register cites individual commit hashes. Pushing the branches and opening the PRs needs your go-ahead.

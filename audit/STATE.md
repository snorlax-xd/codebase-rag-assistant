# CodeMind Audit — STATE

Phase: 0 — Audit, security & stabilization only (no rebrand, redesign, new features, stack changes, or large rewrites).

## Current step
**Fix batch 2 "broken behaviour" parts 1–2 DONE (2026-12-13) on local branch `fix/broken-behaviour` (from `fix/localhost-only` @ `e0a4ce4`; not pushed): part 1 CM-083, CM-025, CM-029, CM-084, CM-082; part 2 (indexing status) CM-043, CM-013, CM-085 fixed, CM-086 partially. Part 3 (UI dead ends) CM-097, CM-088, CM-094, CM-090, CM-092, CM-093 fixed. Next = user's choice (remaining: CM-095/096 placeholders, CM-089, CM-091, CM-098, CM-099, security items).** Functional test pass: `audit/07_FUNCTIONAL_TEST.md`. Fix batch 1 "localhost-only hardening" is done and still awaiting the user's review on local branch **`fix/localhost-only`** (based on `audit/step6-security-tests` @ `11d3928` by user choice; **not pushed**). Step 6 is done (`audit/06_SEC_REPO_HANDLING.md`, pushed as `audit/step6-security-tests`).

**Base ref:** the app code of `main` at commit **`334fd2b`**. `origin/main` is now `cdb3d91` only because PR #1 merged the audit files into `main`; the app code is unchanged — verified 2026-12-13: `git diff 334fd2b origin/main --stat -- backend frontend docker-compose.yml` → empty.

**Rollback point:** remote tag **`stable-post-recovery`** → `334fd2bd8063ff748eb540af7e8ef1f95828beac`. The local-only `pre-audit` tag from the cloud session no longer exists (it was never pushed; push was blocked with 403).

## Working model
One local Claude Code session on the user's Windows PC (`<repo>`, branch `claude/quirky-pasteur-cn2qr7`; Step 6 work on `audit/step6-security-tests`, branched from it at `45f3b44`). The earlier cloud session (container paths `/home/user/…`, `/tmp/claude-0/…`, branch `audit/phase0`) is **retired**; its scratchpad tools and exports are gone. Audit commits are pushed to `origin/claude/quirky-pasteur-cn2qr7` as fast-forwards only, never forced.

## Decisions
Recorded 2026-12-13 from the user.
1. **Scope: localhost-only, single user.** The project will not be deployed anywhere for now; all Vercel/Railway/Docker work is out of scope.
2. **Audit base is `main`** (app code at commit `334fd2b`). Fixes from `feature-next-phase` and the reverted commit `fd7b1a9` are ported one at a time with tests, never merged wholesale.
3. **Threat model:** only the user's own machine reaches the app. Still defend against: malicious repository content (path traversal, symlinks, prompt injection, huge repos); cross-site requests from the user's browser to localhost (CSRF, DNS rebinding); secret leakage (API key in URLs/logs); vulnerable dependencies. Severities in `audit/ISSUES.md` are to be re-rated under this model later.
4. The user's old Desktop folder "Codebase RAG Assistant" is parked; do not touch it.
5. **Section decisions** (user: "Accept all" then "Yes, all sections", 2026-12-13) — all recommendations as presented:
   - **A:** D1 CM-003 no authentication → **accepted 2026-12-13** as a documented risk (Host allow-list + Origin + Sec-Fetch-Site checks + Qdrant API key). D2 `repo_name` mandatory on `/ask` and `/search` unless `all_repos=true`. D3 `/scan-repo` replaced by `GET /repo-files` (path, language, size, lines, imports) and `GET /repo-file` (one validated file). D4 chat history stores answers + source path/score/lines only; caps 30 sessions, 40 messages, 8 kB per answer, ~1 MB total; existing sessions stripped on load; Clear all kept. D5 `/create-collection` removed; `/delete-collection` needs `X-Admin-Token` = `ADMIN_TOKEN` (403 when unset). D6 `git rm` frontend_1.md, arch.txt, backend_arch.txt, no history rewrite; **CM-061 stays open until the user confirms the Vercel and Railway projects are deleted** (not yet confirmed). Defaults: repo id `owner__repo`; limits 5 000 files, 50 MB, 250 kB/file, depth 20, clone timeout 120 s; /ask and /search 2 concurrent + 30/min, /clone-repo 1 + 10/min, one indexing job at a time.
   - **B (added 2026-12-13, user: "Remove GitPython"):** GitPython is removed instead of upgraded — since Section A1 the app clones with a git subprocess; tests build fixtures with plain git.
   - **B:** B1 remove unused `grpcio-status` + `googleapis-common-protos`, protobuf → 6.33.x. B2 bundle Monaco locally (`loader.config({ monaco })`), `monaco-editor@0.58.0`, npm `overrides` dompurify 3.5.x (fixes CM-100). B3 order of work: sections run A → B → C → D, each on the previous tip.
   - **C:** D1 implement RUN ANALYSIS (rescan), Right Contextual Intelligence (panel toggle), topbar settings icon (link); remove bell, TRACE, paperclip, Semantic Match / Latest Commit; Save replaced by live preferences. D2 remove fake identity/quota labels; model badge and status from `/health`. D3 read-only effective backend config + localStorage preferences (editor font size, chat history on/off); delete controls that cannot work. D4 chunking per language with tree-sitter, line ranges, size/overlap in config; re-index required (data disposable).
6. **Section D decisions** (user: "Accept all", 2026-12-13): D1 Docker items CM-016, 017, 047, 048, 051 → deferred to the deployment phase (localhost port binding stays); D2 CM-057…060 (feature-next-phase only) → not-applicable to main; D3 delete `frontend/codemind-ai/src/lib/utils/repositories.ts` (0 importers), rewrite `CONTEXT.txt` as short current project notes, replace the create-next-app `frontend/codemind-ai/README.md` with a pointer to the top-level README plus frontend commands.

## Fix-work rules and test baseline (recorded 2026-12-13)
All fix work follows `audit/FIX_RULES.md`. **Section A DONE (2026-12-13) on `fix/section-a-security`; Section B DONE (2026-12-14) on `fix/section-b-deps` (rebuilt on the A tip; not pushed): pip-audit 52/60 → 0, npm audit 21 → 0, see `audit/09_DEPS.md`. Section C in progress on `fix/section-c-correctness` (rebuilt on the B tip, `76431af`): C1 done so far — CM-037/045 (`82c3cc7`), CM-039/034 (`e065621`), CM-035 (`15269e2`), CM-012/042/031 (`450210a`), CM-028 (`49435c0`), CM-067/068 (`19e6b4c`); C1 recorded in `audit/11_CORRECTNESS.md`. C2: CM-033 (`1acf301`). C3: CM-099 (`cd694c5`), CM-023/087/086 (`a74f569`), CM-091/098/095 (`c62b2c7`), CM-096 (`c750a6e`), CM-056 (`12db122`), CM-026/027/040/089/095 (`311a505`), CM-038 config (`19b1d45`). **Section C DONE (2026-12-14), not pushed; C4 (real key) not run.** Final: backend 413 passed; frontend 53; tsc clean; lint 0 errors / 1 warning (CM-046); build OK. **Section D DONE (2026-12-14) on `fix/section-d-cleanup` (rebuilt on the C tip; not pushed): D1 config (CM-015, 050, 055), D2 dead code and hygiene (CM-069, 070, 021, 076, 077; CM-072 verified), D3 gates (CM-046, 049; ruff/mypy config; `audit/local/test-all.ps1` all 8 steps PASS; coverage 95.6 %), D4 docs (README, CONTEXT.txt, frontend README, RUN_LOCALLY); closeout: `check-register.py` REGISTER OK, regression (clean clone, adversarial 37/37 = A3, live pages), `audit/FINAL_REPORT.md` with the merge plan.** Live probe of every route (approved run) found CM-102, fixed in `5fc7d13`. Not done: knip (download refused), clean backend install from PyPI (download); merge plan chosen 2026-12-14: one PR `fix/section-d-cleanup` → `main` (merge commit, no squash; description `audit/PR_DESCRIPTION.md`); user said "Not yet" to pushing, so **resume point: push and open the PR only when the user says so**; history scan of origin/main..HEAD (2026-12-14): no real secrets; fake secret-shaped fixtures now built at runtime (531673a) but still literal in older commits (b2a160c not yet on GitHub, so push protection may refuse the push; no bypass link without the user); user name in 3 commits already public elsewhere, user decision: leave history as is; still waiting: sign-off of partially fixed/deferred/accepted rows (nothing merged, pushed or tagged). Test baseline now: backend 435 passed; frontend 55; tsc clean; lint 0/0; build OK. Test baseline: backend 341 passed; frontend 35; tsc clean; lint 0 errors / 2 warnings; build OK.** Test baseline now: backend 313 passed / 2 xfailed; frontend 35 pass; tsc clean; lint 0 errors / 2 warnings; build OK.

Test baseline on `fix/broken-behaviour` @ `1d4d9e9` (clean tree; `fix/localhost-only` is an ancestor):

| Check | Command | Result |
|---|---|---|
| Backend audit suite | `cd tests/audit/security; ../../../backend/.venv/Scripts/python.exe -m pytest -q` | 127 passed, 57 xfailed (strict), 0 failed, 1 warning |
| Frontend unit tests | `npm test` (frontend/codemind-ai) | 22 tests: 22 pass, 0 fail |
| Typecheck | `npx tsc --noEmit` | exit 0, 0 errors |
| Lint | `npm run lint` | exit 0: 0 errors, 2 warnings (unused `router` in architecture/page.tsx:83, unused `showRepoPills` in Topbar.tsx:75; both CM-046) |

## Baseline (recorded 2026-12-12T23:18Z)
- Repo: `snorlax-xd/codebase-rag-assistant`, working dir `/home/user/codebase-rag-assistant`
- Branch at start: `claude/quirky-pasteur-cn2qr7`
- `git status` at start:
  ```
  On branch claude/quirky-pasteur-cn2qr7
  nothing to commit, working tree clean
  ```
- Baseline commit: `334fd2bd8063ff748eb540af7e8ef1f95828beac` ("Restore config.py and repositories.ts")
  - Same commit as `main` and `origin/main`.
- Existing branches (untouched): `main`, `claude/quirky-pasteur-cn2qr7`, `origin/main`, `origin/claude/quirky-pasteur-cn2qr7`
- Existing tags before audit: none locally. Remote has tag `stable-post-recovery` → `334fd2b` (seen on `git fetch` 2026-12-12; same commit as `pre-audit`).
- Remote branches at start (`git ls-remote`): `main` (`334fd2b`), `feature-next-phase` (`f729968`). `claude/quirky-pasteur-cn2qr7` did **not** exist on the remote (the local `origin/claude/…` ref was stale).

## Done
- [x] Step 1: verified clean tree; created local tag `pre-audit` → `334fd2b`; created local branch `audit/phase0` from `334fd2b`; created `audit/STATE.md`. No application code touched.
- [x] Step 2: read-only inventory written to `audit/01_INVENTORY.md` (structure, services, entry points, 9 API routes, env var names, Docker/compose, deps, CI/tests (none), docs, branches/history). Nothing executed or modified.
- [x] Step 3: code-derived architecture written to `audit/02_ARCHITECTURE.md` (15-stage trace, 4 Mermaid diagrams, inconsistencies, auth/isolation). Static reading + 1 standalone string-logic reproduction; no app code run.
- [x] Step 4: baseline written to `audit/03_BASELINE.md` (27-row pass/fail table). Ran on `git archive pre-audit` copies in scratchpad; dummy Gemini key, no Gemini calls; disposable Qdrant only. Nothing fixed.
- [x] Push (user-approved): branch → `claude/quirky-pasteur-cn2qr7`; tag push blocked (403), hash recorded.
- [x] Step 4.5: `audit/03b_BRANCH_DELTA.md` + full diff `audit/03b_feature-next-phase.diff`. Read-only; feature branch exercised on a scratch export with Gemini/Qdrant stubbed. Nothing merged or modified.
- [x] Step 5: `audit/ISSUES.md` (71 issues, CM-001…CM-072, severity blank), `audit/04_STATIC_ANALYSIS.md`, `audit/05_DEAD_CODE_AND_DEPS.md`. Tools ran on a scratch export; gitleaks on all refs. No app code changed, nothing deleted.
- [x] Local baseline (2026-12-13, user's Windows PC, PowerShell 5.1, no Docker): `audit/03c_LOCAL_BASELINE.md` + scripts `audit/local/{start-all,stop-all,status,common}.ps1`. Branch `audit/local-setup` from `claude/quirky-pasteur-cn2qr7` @ `1656d1a`; app code verified = `334fd2b`. Python 3.11.16 (uv), Qdrant 1.20.3 (SHA-256 verified) at `C:\qdrant`, all services bound to 127.0.0.1 only (netstat-verified). Dummy key, no Gemini calls, no clones. Nothing under `backend/`/`frontend/` modified. New candidate findings W1–W8 in 03c §4 (notably **W1 DNS rebinding: no Host-header check on backend or Qdrant**, W2 cross-site simple GETs, W3 `127.0.0.1:3000` origin rejected by CORS, W4 `.venv` not gitignored). Fast-forwarded into `claude/quirky-pasteur-cn2qr7` on 2026-12-13.
- [x] Housekeeping (2026-12-13, docs only): W1–W8 added to `ISSUES.md` as CM-073…CM-077 (W5 linked to CM-018; W6–W8 + process note combined into CM-077); STATE updated for the Windows working model.
- [x] Fix batch 1 (2026-12-13, branch `fix/localhost-only`, not pushed; test-first, one commit per change): `bb2e5e2` CORS from `CORS_ORIGINS`, default localhost:3000 + 127.0.0.1:3000, vercel removed (CM-011, CM-075) · `a22ab30` TrustedHostMiddleware, `ALLOWED_HOSTS` (CM-073, backend part) · `5c8f50d` 403 for non-GET requests with a foreign `Origin` (CM-074, non-GET part) · `1e9a692` compose ports on 127.0.0.1, OLLAMA leftovers and unused root `requirements.txt` removed (CM-024, CM-052, CM-054; Docker not built or run) · `e3e2242` `.env.example` for backend and frontend (CM-079) · `a4e96d3` `docs/RUN_LOCALLY.md` (CM-080). New code: `backend/app/security.py`; `backend/app/main.py` wiring. Tests: `tests/audit/security/test_07_localhost_hardening.py`, `test_08_repo_config.py`; full suite 104 passed, 57 xfailed (no XPASS). Local stack check via `audit/local` passed (loopback-only listeners; live probes: foreign Host 400, foreign Origin POST 403, preflight from 127.0.0.1:3000 200). Still open: Qdrant Host check/API key (CM-073, CM-052), cross-site GET routes (CM-074), unused `config.py` still lists vercel CORS defaults (CM-015).
- [x] Step 6 (2026-12-13, branch `audit/step6-security-tests`): runtime security tests for repository handling, run on this PC against app code `334fd2b` → `audit/06_SEC_REPO_HANDLING.md`; pytest suite `tests/audit/security/` (57 passed, 57 strict-xfailed = confirmed issues; becomes the regression suite); test tooling in `backend/requirements-dev.txt` (pytest 9.2.0, httpx 0.28.1) installed into `backend\.venv`. Gemini and Qdrant fully mocked, no network, collection name patched (never `codebase_chunks`), all files in pytest tmp. Verdicts: CM-001, 005, 006, 009, 030, 032, 064 **confirmed**; CM-053 **partial** (junctions/file symlinks followed + junction-loop DoS; cloned symlinks only with `core.symlinks=true`); new **CM-078** (Windows clone target escapes `repositories/` incl. absolute/UNC). Nothing fixed; no `backend/app` or `frontend/` change.
- [x] Functional test pass (2026-12-13, branch `fix/localhost-only`, not pushed): every page, control and endpoint exercised live with the dummy key → `audit/07_FUNCTIONAL_TEST.md` (49-control table, endpoint table, not-tested list). 19 new issues CM-081…CM-099; 9 existing issues re-confirmed at runtime. No GitHub download, no destructive Qdrant call; 6-file fixture repo used and deleted; no app code changed.
- [x] Fix batch 2 part 1 (2026-12-13, branch `fix/broken-behaviour`, not pushed; test-first, one commit per change): `210a74a` CM-083 JSON 500 with CORS · `23ecd78` CM-025 collection created before indexing, empty search when missing · `c803b66` CM-029 `/collection-info` in every state · `6226835`+`3a34163` CM-084 readable client errors + `npm test` (Node built-in runner, no new packages) · `a1d7bed` CM-082 Architecture request loop (43 → 1, browser-verified). Backend suite 113 passed / 57 xfailed; frontend 6 passed. Stack restarted with dummy key; live: `/collection-info` 200, `/search` + `/ask` 500 JSON with CORS, Chat shows "Error: Internal server error".
- [x] Fix batch 2 part 2, indexing status (2026-12-13, branch `fix/broken-behaviour`, not pushed): `a795c17` CM-043 404 for an uncloned repo · `2518483` CM-013/CM-085 `GET /index-status`, 409 on concurrent run, `EmbeddingAuthError` stops indexing at the first chunk, `/search` + `/ask` 502 on a rejected key, redacted errors · `4d28989` CM-013/CM-086/CM-085 Repositories cards poll the real status, Remove button, filter message, race-free start. Backend suite 127 passed / 57 xfailed; frontend 15 passed. Live (dummy key): stuck card → "status unknown, re-index"; uncloned → "not cloned"; 2-function fixture → Indexing → "Gemini API key rejected" after 1 embedding call; fixture deleted.

## Open findings
**Single source of truth: `audit/ISSUES.md`** (98 issues, CM-001…CM-099; fix-batch-1 items marked fixed / partially fixed with commit hashes; status confirmed/unconfirmed; severity not yet classified). Highlights:
- **CM-073 DNS rebinding: no Host-header check on backend or Qdrant** · CM-074 cross-site simple requests not blocked (CSRF) · CM-075 app unusable when opened at `127.0.0.1:3000` (CORS).
- CM-003 no auth/isolation anywhere · CM-002 unauthenticated `/delete-collection` · **CM-001 path traversal confirmed at runtime** (`/scan-repo` reads and `/index-repo` sends to Gemini any directory reachable by `..` from `backend\`) · CM-078 clone target escape / UNC probe · CM-053 junction follow + loop DoS · CM-030/032 secrets in supported files embedded and returned.
- **CM-061 Next.js build secrets (preview-mode + RSC encryption keys) in public repo history** (`frontend_1.md`, commit `3da31c0`; gitleaks). Removal from history = user decision.
- CM-062 `next@16.2.6` 25 advisories (2 critical per npm; applicability unassessed) · CM-064 GitPython 3.1.50, 33 advisories, 2 reachable via `clone_from` (GHSA-rwj8 env-var expansion of the URL, GHSA-239g), fix ≥ 3.2.1 · CM-065 Starlette 1.0.0, 5 advisories.
- CM-037/038 import-time crash without key + compose doesn't pass it · CM-029 `/collection-info` always 500 · CM-025 collection never auto-created · CM-013 fake "synced" · CM-026 ungrounded citations.
- Functional pass (07): **CM-082 Architecture page fires ~43 `/scan-repo` calls per repo switch** · **CM-081 `?repo=` URL param trusted (same-origin path into CM-001)** · CM-083 every backend 500 shows as "Failed to fetch" (no CORS on errors) · CM-085 invalid key never detected · CM-086 repo stuck in "Indexing" forever · CM-095 nine controls do nothing · CM-096 hard-coded user/plan/token/model labels · CM-097 no navigation below 1024 px.
- CM-057 **[FNP]** `/ask` TypeError on feature-next-phase.
- Dead code: 12 groups certainly dead, 13 need decision (`05_DEAD_CODE_AND_DEPS.md`).

## Notes / unverified
- **Push (user-approved, after Step 4):** `git push origin audit/phase0:claude/quirky-pasteur-cn2qr7` → created remote branch `claude/quirky-pasteur-cn2qr7` at `90b023d` (new branch, no force). Later audit commits are pushed the same way, fast-forward only, never forced.
- **Tag push blocked:** `git push origin refs/tags/pre-audit` → `HTTP 403` (session policy). Not retried. **Rollback commit = `334fd2bd8063ff748eb540af7e8ef1f95828beac`** = remote tag `stable-post-recovery`. The local `pre-audit` tag existed only in the retired cloud container and is gone.
- Uploaded zip `c8ed07f5-codebase-rag-assistant-main.zip` compared with `diff -rq` → identical to `main` (Step 2).
- Remote branch `origin/feature-next-phase` is 2 commits ahead of `main` (9 files changed). Audit targets `main`. User (2026-12-12): **deployed branch is unknown** ("not sure").
- Docker image builds (backend + frontend) UNVERIFIED: build containers have no egress in this sandbox (`deb.debian.org` unresolvable, npm registry unreachable).

## Pending user actions
Reminders for the user (outside the repo; Claude does not do these):
- [x] **Undeploy** the app on **Vercel** and **Railway** (Decision 1: not deployed) — user confirmed both deleted, 2026-12-13.
- [ ] **Revoke Vercel's and Railway's GitHub app access** to the repository (GitHub → Settings → Applications / Integrations).
- [ ] **Replace the Gemini API key** (create a new one, revoke the old one); use it only via `$env:CM_REAL_KEY` as described in `03c_LOCAL_BASELINE.md` §5.

Earlier items:
- [x] Local Windows run (PowerShell 5.1, no Docker) → `audit/03c_LOCAL_BASELINE.md`, `audit/local/`; merged into `claude/quirky-pasteur-cn2qr7` 2026-12-13.
- [~] *Superseded by Decision 1 (no Docker):* ~~User to run `docker compose up --build` on their own machine~~ and share the result (exit status + errors). Expected from static analysis/baseline: backend exits at import unless `GOOGLE_API_KEY` is supplied; frontend image may fail if a local `node_modules` exists (misplaced `.dockerignore`). Record outcome in `03_BASELINE.md` rows 21–22.
- [~] *Superseded by Decision 1 (not deployed):* ~~Confirm which branch/commit is deployed on Railway and Vercel~~ (dashboards show the commit SHA; or check whether the backend's public `/openapi.json` lists `/index-status` → indicates `feature-next-phase`). If it is `feature-next-phase`, production chat is returning 500s.
- [x] Decide audit target → Decision 2 (`main` + selective ports).
- Static-analysis limits: semgrep registry packs blocked (`semgrep.dev` 403) → used github.com/semgrep/semgrep-rules @ `8eb1ac1`; advisory reachability not assessed; no taint/inter-file analysis.
- Not yet exercised: a real network clone via `/clone-repo`, `/search`, `/ask` with real Gemini, Monaco language IDs. Done in Step 6 with mocks: `/index-repo`, `/scan-repo`, clone URL handling, symlinks/junctions in repos and local clones.

## How to resume (Windows PC)
1. Repo: `<repo>` (public `snorlax-xd/codebase-rag-assistant`), branch `claude/quirky-pasteur-cn2qr7`. Run `git status` (expect clean) and `git fetch origin`.
2. Read this file, then `audit/ISSUES.md`; continue with the step the user specifies (Step 6 done; next not yet specified).
   - Security regression suite: `$env:PYTHONDONTWRITEBYTECODE='1'; backend\.venv\Scripts\python.exe -m pytest tests\audit\security -s -rA` (needs `pip install -r backend\requirements-dev.txt`; ~70 s; expect 57 passed, 57 xfailed).
3. Local stack (all bound to 127.0.0.1; details in `03c_LOCAL_BASELINE.md` §5), from the repo root in PowerShell:
   - Start: `powershell -ExecutionPolicy Bypass -File audit\local\start-all.ps1`
   - Status: `powershell -ExecutionPolicy Bypass -File audit\local\status.ps1`
   - Stop: `powershell -ExecutionPolicy Bypass -File audit\local\stop-all.ps1` (stops only processes it started, via pid files)
   - **Open the app at `http://localhost:3000`.** On `fix/localhost-only` and later, `http://127.0.0.1:3000` works too (CM-075 fixed); on older branches it does not.
   - Run guide for non-auditors: `docs/RUN_LOCALLY.md` (on `fix/localhost-only`).
4. Components:
   - Backend venv: `backend\.venv` (Python 3.11.16 from `uv python install 3.11`; `backend\.venv\Scripts\python.exe`). Excluded via `.git/info/exclude` only (CM-076).
   - Frontend deps: `frontend\codemind-ai\node_modules` (`npm ci`).
   - Qdrant 1.20.3: `C:\qdrant\qdrant.exe`; data in `C:\cm-local\qdrant\storage`.
   - Logs: `C:\cm-local\logs\{qdrant,backend,frontend}.{out,err}.log`; pid files: `C:\cm-local\pids\`.
   - Gemini key: dummy by default; a real key only via `$env:CM_REAL_KEY` in the launching shell (never committed, never printed).
5. Rollback point for everything: tag `stable-post-recovery` (= `334fd2b`). `git diff 334fd2b -- backend frontend docker-compose.yml` shows any app-code change.

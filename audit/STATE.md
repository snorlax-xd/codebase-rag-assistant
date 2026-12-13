# CodeMind Audit — STATE

Phase: 0 — Audit, security & stabilization only (no rebrand, redesign, new features, stack changes, or large rewrites).

## Current step
**Step 5 — Issue register + static analysis: COMPLETE.** **Local Windows baseline (03c): COMPLETE** on branch `audit/local-setup` (not pushed). Waiting for instruction to begin Step 6.
Base ref used: `main` @ `334fd2b` (per 03b recommendation; user referred to it as the "agreed base ref").

## Decisions
Recorded 2026-12-13 from the user.
1. **Scope: localhost-only, single user.** The project will not be deployed anywhere for now; all Vercel/Railway/Docker work is out of scope.
2. **Audit base is `main`** (app code at commit `334fd2b`). Fixes from `feature-next-phase` and the reverted commit `fd7b1a9` are ported one at a time with tests, never merged wholesale.
3. **Threat model:** only the user's own machine reaches the app. Still defend against: malicious repository content (path traversal, symlinks, prompt injection, huge repos); cross-site requests from the user's browser to localhost (CSRF, DNS rebinding); secret leakage (API key in URLs/logs); vulnerable dependencies. Severities in `audit/ISSUES.md` are to be re-rated under this model later.
4. The user's old Desktop folder "Codebase RAG Assistant" is parked; do not touch it.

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
- [x] Local baseline (2026-12-13, user's Windows PC, PowerShell 5.1, no Docker): `audit/03c_LOCAL_BASELINE.md` + scripts `audit/local/{start-all,stop-all,status,common}.ps1`. Branch `audit/local-setup` from `claude/quirky-pasteur-cn2qr7` @ `1656d1a`; app code verified = `334fd2b`. Python 3.11.16 (uv), Qdrant 1.20.3 (SHA-256 verified) at `C:\qdrant`, all services bound to 127.0.0.1 only (netstat-verified). Dummy key, no Gemini calls, no clones. Nothing under `backend/`/`frontend/` modified. New candidate findings W1–W8 in 03c §4 (notably **W1 DNS rebinding: no Host-header check on backend or Qdrant**, W2 cross-site simple GETs, W3 `127.0.0.1:3000` origin rejected by CORS, W4 `.venv` not gitignored) — to be added to `ISSUES.md`.

## Open findings
**Single source of truth: `audit/ISSUES.md`** (71 issues; status confirmed/unconfirmed; severity not yet classified). Highlights:
- CM-003 no auth/isolation anywhere · CM-002 unauthenticated `/delete-collection` · CM-001 path-traversal candidate (unconfirmed; needs runtime test).
- **CM-061 Next.js build secrets (preview-mode + RSC encryption keys) in public repo history** (`frontend_1.md`, commit `3da31c0`; gitleaks). Removal from history = user decision.
- CM-062 `next@16.2.6` 25 advisories (2 critical per npm; applicability unassessed) · CM-064 GitPython 3.1.50, 30 advisories, `clone_from(<user URL>)` · CM-065 Starlette 1.0.0, 5 advisories.
- CM-037/038 import-time crash without key + compose doesn't pass it · CM-029 `/collection-info` always 500 · CM-025 collection never auto-created · CM-013 fake "synced" · CM-026 ungrounded citations.
- CM-057 **[FNP]** `/ask` TypeError on feature-next-phase.
- Dead code: 12 groups certainly dead, 13 need decision (`05_DEAD_CODE_AND_DEPS.md`).

## Notes / unverified
- **Push (user-approved, after Step 4):** `git push origin audit/phase0:claude/quirky-pasteur-cn2qr7` → created remote branch `claude/quirky-pasteur-cn2qr7` at `90b023d` (new branch, no force). Later audit commits are pushed the same way, fast-forward only, never forced.
- **Tag push blocked:** `git push origin refs/tags/pre-audit` → `HTTP 403` (session policy). Not retried. **Rollback commit = `334fd2bd8063ff748eb540af7e8ef1f95828beac`** (also remote tag `stable-post-recovery` and `main`). Local tag `pre-audit` still exists in this container only.
- Uploaded zip `c8ed07f5-codebase-rag-assistant-main.zip` compared with `diff -rq` → identical to `main` (Step 2).
- Remote branch `origin/feature-next-phase` is 2 commits ahead of `main` (9 files changed). Audit targets `main`. User (2026-12-12): **deployed branch is unknown** ("not sure").
- Docker image builds (backend + frontend) UNVERIFIED: build containers have no egress in this sandbox (`deb.debian.org` unresolvable, npm registry unreachable).

## Pending user actions
- [x] Local Windows run (PowerShell 5.1, no Docker) on branch `audit/local-setup` → `audit/03c_LOCAL_BASELINE.md`, `audit/local/`. Committed locally, **not pushed** (user to decide push/merge).
- [~] *Superseded by Decision 1 (no Docker):* ~~User to run `docker compose up --build` on their own machine~~ and share the result (exit status + errors). Expected from static analysis/baseline: backend exits at import unless `GOOGLE_API_KEY` is supplied; frontend image may fail if a local `node_modules` exists (misplaced `.dockerignore`). Record outcome in `03_BASELINE.md` rows 21–22.
- [~] *Superseded by Decision 1 (not deployed):* ~~Confirm which branch/commit is deployed on Railway and Vercel~~ (dashboards show the commit SHA; or check whether the backend's public `/openapi.json` lists `/index-status` → indicates `feature-next-phase`). If it is `feature-next-phase`, production chat is returning 500s.
- [x] Decide audit target → Decision 2 (`main` + selective ports).
- Static-analysis limits: semgrep registry packs blocked (`semgrep.dev` 403) → used github.com/semgrep/semgrep-rules @ `8eb1ac1`; advisory reachability not assessed; no taint/inter-file analysis.
- Not yet exercised (need GitHub egress / mocked Gemini): `/clone-repo`, `/index-repo`, `/search`, `/ask`. Remaining runtime checks queued: symlinks in clones, odd clone URLs (`..`, query strings), Monaco language IDs.

## How to resume
**Local Windows PC (current, `C:\Users\Lenovo\Desktop\cm-test`):** `git checkout audit/local-setup`; start with `powershell -ExecutionPolicy Bypass -File audit\local\start-all.ps1`, open `http://localhost:3000`, stop with `audit\local\stop-all.ps1` (details: `03c_LOCAL_BASELINE.md` §5). The container paths below (`/home/user/…`, `/tmp/claude-0/…`, local tag `pre-audit`) belonged to the earlier cloud session and do not exist on this PC; rollback point remains `334fd2b` (remote tag `stable-post-recovery`).

Earlier cloud session:
1. `cd /home/user/codebase-rag-assistant && git checkout audit/phase0`
2. Rollback point for everything: commit `334fd2b` (`git checkout 334fd2b`, or `pre-audit` / `stable-post-recovery` tag where present). `git diff 334fd2b` shows all audit changes.
3. Read this file, then continue with the next step the user specifies.
4. Feature-branch scratch export: `/tmp/claude-0/s/137588288337/scratchpad/feat/` (probe script `scratchpad/scripts/feat_probe.py`).
5. Static-analysis tools (scratchpad): `/tmp/claude-0/s/137588288337/scratchpad/sa/` — `tools/` venv (ruff, mypy, bandit, semgrep, vulture, pip-audit), `bin/gitleaks` 8.30.1, `rules/` semgrep-rules clone, `logs/` raw outputs.
6. Reusable test env (scratchpad, may be wiped): `/tmp/claude-0/s/137588288337/scratchpad/baseline/` — `venv311/` (backend deps), `src/` (export with node_modules), `logs/`. Recreate with `git archive pre-audit | tar -x -C <dir>`. Docker daemon was started manually (`dockerd`); restart it if `docker info` fails. Disposable Qdrant: `docker run -d --rm --name audit-qdrant -p 127.0.0.1:16333:6333 qdrant/qdrant`.

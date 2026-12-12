# CodeMind Audit — STATE

Phase: 0 — Audit, security & stabilization only (no rebrand, redesign, new features, stack changes, or large rewrites).

## Current step
**Step 4.5 — Branch reconciliation: COMPLETE.** Waiting for instruction to begin Step 5. Proposed audit target: `main` (`334fd2b`); port fixes from `feature-next-phase`/`fd7b1a9` individually with tests (pending user decision).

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

## Open findings
None formally classified yet (classification happens in the security/stabilization steps). Unverified observations: `01_INVENTORY.md` §11 and `02_ARCHITECTURE.md` stage tables + §3.
Key Step 3 facts (code-read unless noted):
- **No authentication and no per-user isolation** on any route; single shared Qdrant collection + shared clone dir; `repo_name` is client-chosen and optional (omitted → searches all repos).
- Collection is never auto-created → fresh deploy indexes nothing, silently (all upserts "skipped").
- Frontend marks repo "synced" when indexing is merely queued; backend has no status.
- FE/BE derive repo names differently; owner discarded → collisions [reproduced with transcribed logic].
- Prompt receives chunk text only (no file names) → model can't ground citations; UI drops path/lines; "AI Reasoning" panel is static placeholder text.
- Python chunking drops module-level code and duplicates methods; non-Python = whole file; re-index duplicates points (uuid4 IDs).
- Gemini key in URL query; verbose error/response logging; long retry stalls vs 45 s FE timeout.

Step 4 reproduced (runtime evidence, `03_BASELINE.md`):
- Backend won't import without `GOOGLE_API_KEY`; compose doesn't pass it.
- `/collection-info` 500 in every state (no collection → unhandled 404; with collection → `AttributeError vectors_count`).
- `/` health is static (200 with Qdrant down); no real health endpoint; `/docs` public.
- Qdrant `latest` = 1.20.3 vs client 1.18.0 → client warns incompatible.
- CORS `*.vercel.app` literal matches nothing (preview deploys get 400).
- `npm run lint` fails: 2 errors, 2 warnings. `next build` and `tsc` pass.
- Misplaced `.dockerignore` → 570 MB context incl. host node_modules → Alpine image build fails (SWC glibc).
- Zero tests exist.

Step 4.5 (`03b_BRANCH_DELTA.md`):
- `origin/feature-next-phase` (`f729968`): **`/ask` raises `TypeError` on every call** (passes `repo_name=` to unchanged `llm_service.generate_response`) [reproduced, stubs]. Settings page depends on broken `/collection-info`. `/settings` reports limits not in effect [reproduced]. Short-name → `owner__repo` suffix matching is ambiguous across owners [reproduced]. Lint 3 errors / 4 warnings.
- Valuable on that branch: strict GitHub URL normaliser, path-containment guard (blocks `../etc` etc. [reproduced]), collection auto-create, 404 for missing repo, `/index-status` + UI polling.
- Reverted commit `fd7b1a9` (in main's history, not at any tip) holds: lazy `@lru_cache` Gemini client factory (503 instead of import crash), config wiring incl. CORS `allow_origin_regex`, capped embedding back-off, Qdrant dim check, `MAX_SCAN_FILES`, repo-relative paths. No revert rationale recorded.
- No test files on any ref or in history (49 commits, not shallow). No stashes; reflog is clone-local only.

## Notes / unverified
- **Push (user-approved, after Step 4):** `git push origin audit/phase0:claude/quirky-pasteur-cn2qr7` → created remote branch `claude/quirky-pasteur-cn2qr7` at `90b023d` (new branch, no force). Later audit commits are pushed the same way, fast-forward only, never forced.
- **Tag push blocked:** `git push origin refs/tags/pre-audit` → `HTTP 403` (session policy). Not retried. **Rollback commit = `334fd2bd8063ff748eb540af7e8ef1f95828beac`** (also remote tag `stable-post-recovery` and `main`). Local tag `pre-audit` still exists in this container only.
- Uploaded zip `c8ed07f5-codebase-rag-assistant-main.zip` compared with `diff -rq` → identical to `main` (Step 2).
- Remote branch `origin/feature-next-phase` is 2 commits ahead of `main` (9 files changed). Audit targets `main`. User (2026-12-12): **deployed branch is unknown** ("not sure").
- Docker image builds (backend + frontend) UNVERIFIED: build containers have no egress in this sandbox (`deb.debian.org` unresolvable, npm registry unreachable).

## Pending user actions
- [ ] **User to run `docker compose up --build` on their own machine** and share the result (exit status + errors). Expected from static analysis/baseline: backend exits at import unless `GOOGLE_API_KEY` is supplied; frontend image may fail if a local `node_modules` exists (misplaced `.dockerignore`). Record outcome in `03_BASELINE.md` rows 21–22.
- [ ] Confirm which branch/commit is deployed on Railway and Vercel (dashboards show the commit SHA; or check whether the backend's public `/openapi.json` lists `/index-status` → indicates `feature-next-phase`). If it is `feature-next-phase`, production chat is returning 500s.
- [ ] Decide audit target (recommendation in `03b_BRANCH_DELTA.md` §3: `main` + selective ports).
- Not yet exercised (need GitHub egress / mocked Gemini): `/clone-repo`, `/index-repo`, `/search`, `/ask`. Remaining runtime checks queued: symlinks in clones, odd clone URLs (`..`, query strings), Monaco language IDs.

## How to resume
1. `cd /home/user/codebase-rag-assistant && git checkout audit/phase0`
2. Rollback point for everything: commit `334fd2b` (`git checkout 334fd2b`, or `pre-audit` / `stable-post-recovery` tag where present). `git diff 334fd2b` shows all audit changes.
3. Read this file, then continue with the next step the user specifies.
4. Feature-branch scratch export: `/tmp/claude-0/s/137588288337/scratchpad/feat/` (probe script `scratchpad/scripts/feat_probe.py`).
5. Reusable test env (scratchpad, may be wiped): `/tmp/claude-0/s/137588288337/scratchpad/baseline/` — `venv311/` (backend deps), `src/` (export with node_modules), `logs/`. Recreate with `git archive pre-audit | tar -x -C <dir>`. Docker daemon was started manually (`dockerd`); restart it if `docker info` fails. Disposable Qdrant: `docker run -d --rm --name audit-qdrant -p 127.0.0.1:16333:6333 qdrant/qdrant`.

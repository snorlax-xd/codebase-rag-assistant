# CodeMind Audit — STATE

Phase: 0 — Audit, security & stabilization only (no rebrand, redesign, new features, stack changes, or large rewrites).

## Current step
**Step 3 — Architecture reconstruction: COMPLETE.** Waiting for instruction to begin Step 4.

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
- Existing tags before audit: none

## Done
- [x] Step 1: verified clean tree; created local tag `pre-audit` → `334fd2b`; created local branch `audit/phase0` from `334fd2b`; created `audit/STATE.md`. No application code touched.
- [x] Step 2: read-only inventory written to `audit/01_INVENTORY.md` (structure, services, entry points, 9 API routes, env var names, Docker/compose, deps, CI/tests (none), docs, branches/history). Nothing executed or modified.
- [x] Step 3: code-derived architecture written to `audit/02_ARCHITECTURE.md` (15-stage trace, 4 Mermaid diagrams, inconsistencies, auth/isolation). Static reading + 1 standalone string-logic reproduction; no app code run.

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

## Notes / unverified
- Tag `pre-audit` and branch `audit/phase0` are **local only**; not pushed. (This session's push permission is limited to `claude/quirky-pasteur-cn2qr7`; pushing the tag/branch requires explicit user approval.)
- Uploaded zip `c8ed07f5-codebase-rag-assistant-main.zip` compared with `diff -rq` → identical to `main` (Step 2).
- Remote branch `origin/feature-next-phase` is 2 commits ahead of `main` (9 files changed). Audit targets `main`; **which branch is deployed is unknown** — needs user confirmation.
- Lint, build, and runtime not exercised yet (unverified). Runtime checks queued: `/collection-info` `vectors_count` attr, CORS `*.vercel.app` literal, symlinks in clones, odd clone URLs (`..`, query strings), Monaco language IDs.

## How to resume
1. `cd /home/user/codebase-rag-assistant && git checkout audit/phase0`
2. Rollback point for everything: `git checkout pre-audit` (or `git diff pre-audit` to see all audit changes).
3. Read this file, then continue with the next step the user specifies.

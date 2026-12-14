# Audit fixes: localhost hardening, security, dependencies, correctness, cleanup

Merges the whole audit chain into `main` (decision: one PR, 2026-12-14). Branch `fix/section-d-cleanup` contains every earlier fix branch: `fix/localhost-only` → `fix/broken-behaviour` → `fix/section-a-security` → `fix/section-b-deps` → `fix/section-c-correctness` → `fix/section-d-cleanup` (110 commits, one issue per commit).

**Please merge with a merge commit, not squash:** `audit/ISSUES.md` cites the individual commit hashes.

## Summary

- **Scope:** CodeMind AI as a localhost-only, single-user app (Windows, no Docker). Threat model: malicious repository content, malicious web pages reaching localhost, secret leakage, vulnerable dependencies.
- **Register:** 101 issues. At the baseline 81 were open; now 86 are fixed, 2 partially fixed, 2 accepted, 6 deferred to a deployment phase, 4 not applicable, 1 duplicate, 0 open. `audit/local/check-register.py` passes.
- **Full report:** [`audit/FINAL_REPORT.md`](audit/FINAL_REPORT.md). Per section: [`08_SECURITY_FIXES`](audit/08_SECURITY_FIXES.md), [`09_DEPS`](audit/09_DEPS.md), [`11_CORRECTNESS`](audit/11_CORRECTNESS.md), [`12_QUALITY`](audit/12_QUALITY.md).

## What changes

- **Security:** path traversal and repo ids, links and junctions, strict GitHub clone URLs, size/time and request limits, secret redaction before Gemini and in logs, prompt structure for untrusted code, Host allow-list (DNS rebinding), cross-site request refusal, Qdrant API key, admin token, API docs off by default.
- **Dependencies:** hash-locked Python requirements, GitPython removed, Qdrant client/server aligned, Next.js/React and Monaco (bundled locally) updated; pip-audit and npm audit both report 0.
- **Correctness:** Gemini errors typed and retried only when retryable, batched embeddings, per-language chunking with line ranges, deterministic ids and clean re-index, `/health` and `/config`, `/ask` deadline, repository check before any Gemini call; Chat shows real sources with path, lines and score; real Settings; accessible Repositories dialog; import-aware Architecture graph; 404 page and titles.
- **Cleanup:** every setting in `backend/app/config.py` (45 variables documented), dead code removed, ruff/mypy configured, lint at zero, new README.

## Checks (local, 2026-12-14)

- `audit/local/test-all.ps1`: all 8 steps pass. That is 435 backend + 55 frontend tests, ruff, mypy, tsc, ESLint, build, pip-audit 0, npm audit 0. Backend line coverage is 95.6 %.
- Adversarial pass: 37/37 probes refused or contained (`audit/adversarial-after-D.txt`).
- Every API route was called once live (`audit/endpoints-after-D.txt`); all seven pages were checked in a browser.

## Not tested / for reviewers

- **No real Gemini key** was used (Section C4 not run). Retrieval tuning and prompt-injection behaviour need a real-key check.
- **Docker** is not verified; those items are deferred (CM-016, 017, 047, 048, 051).
- **Old commits still contain the local Windows user name.** They were already public on other branches; the current files are clean (no history rewrite, CM-020).
- **Fake secrets in the tests.** `tests/audit/security` contains fake keys and fake private keys as fixtures for the secret filter. GitHub secret scanning may flag the Google-key-shaped one; it is a false positive.
- **Accepted risk:** no authentication (CM-003, localhost-only). Revisit before any deployment.

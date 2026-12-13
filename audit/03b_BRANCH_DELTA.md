# 03b — Branch delta: `main` vs `origin/feature-next-phase` (read-only)

Date: 2026-12-12 · Nothing was merged, checked out onto a branch, or modified. Code was inspected with `git diff` / `git show` and, where noted, exercised on a `git archive` export in the scratchpad with Gemini and Qdrant **stubbed** (no network, dummy key).

- `main` = `334fd2b` (= `pre-audit`, = remote tag `stable-post-recovery`)
- `origin/feature-next-phase` = `f729968`, **2 commits ahead of main, 0 behind** (fast-forwardable), both by the project author:
  - `75a4fb6` 2026-06-12 00:27 +0530 "Improve repository settings and frontend configuration"
  - `f729968` 2026-06-12 20:45 +0530 "Fix embedding service: use settings for API key, remove unused os import"
- Full diff (`git diff main...origin/feature-next-phase`, 2,124 lines, secret-pattern scan: 0 hits) saved as **`audit/03b_feature-next-phase.diff`**. Stat: 9 files, +903 / −476.

Evidence labels: **[diff]** read from the diff · **[reproduced]** executed on the export with stubs (script `scratchpad/scripts/feat_probe.py`) · **[built]** frontend tsc/lint/build on the export.

---

## 1. Change-by-change explanation and assessment

### Backend

| # | File / change | Plain-language explanation | Addresses audit item? | New risks / problems |
|---|---|---|---|---|
| B1 | `repo_service.py` **`normalize_repo_url()`** (new) | Parses the URL properly: must be `https` + host exactly `github.com`, path must be exactly `owner/repo` (regex `[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+`), strips query/fragment, rebuilds a canonical clone URL, and names the folder **`owner__repo`**. | **Yes** — 01 §11.4, 02 stage 2 (startswith-only check, owner discarded, `.git` mangling). **[reproduced]**: `user.github.io` → `user__user.github.io` (no mangling); `a/b/c`, `gitlab.com`, `git@…`, `user:pw@github.com`, `http://` → 400; query/fragment dropped. | Owner `..`/repo `..` still pass the regex (`https://github.com/../..` → folder `..__..`, clone URL `https://github.com/../...git`) — harmless literal folder name, but sloppy **[reproduced]**. Frontend still accepts GitLab/SSH (§1 F2) → still guaranteed 400s. |
| B2 | `repo_service.py` **`resolve_repository_path()`** (new) | Maps a client-supplied name to a folder under the repositories root and **rejects anything that resolves outside it**. Lookup order: exact → any folder ending in `__<name>` → case-insensitive exact → canonical. | **Yes** — 01 §11.1 / 02 stage 4 (raw `repo_name` concatenated into a path in `/scan-repo` and `/index-repo`). **[reproduced]**: `../etc`, `..`, `/etc`, `x/../../etc` → 400 "Invalid repository name." (Whether `main` is actually exploitable is still to be verified in the security step.) | **Ambiguous suffix match**: with `alice__utils` and `bob__utils` on disk, `utils` resolves to whichever `iterdir()` returns first (here `bob__utils`) **[reproduced]** — the cross-owner collision from 02 §3 moves from *write* time to *read* time. Frontend stores and sends the **short** name as the active repo (`repositories/page.tsx:285` on the branch), so chat/search/scan hit this path routinely. Two full directory scans per call. |
| B3 | `repo_service.py` `clone_repository` | Uses B1/B2; clone adds `--filter=blob:none` and `--config=core.longpaths=true`; response now includes `repo_name` (= `owner__repo`). | Partly — consistent naming. Still no clone timeout / size limit; still returns git stderr to client; still never refreshes an existing clone. | `core.longpaths` is a Windows-only git setting (no effect on Linux/Railway). `--filter=blob:none` makes a partial clone (blobs for HEAD are still fetched at checkout; later git operations in that dir could fetch lazily). Low risk. |
| B4 | `repo_service.py` `index_repository` | Raises `FileNotFoundError` if the folder is missing; **calls `create_collection()` before indexing**; if a file produced no function/class chunks but has content, indexes the whole file as one "raw" chunk; stores `repo_name` = folder name. | **Yes** — 02 stage 5 (collection never auto-created → silent zero indexing); 02 stage 7 partially (Python files with no defs were dropped entirely). | Python files *with* defs still lose module-level code; methods still duplicated; uuid4 IDs still duplicate on re-index. Existing data indexed by `main` used short `repo_name`s, new data uses `owner__repo` → mixed naming in one collection (handled only by the fallback in B6). |
| B5 | `repo_api.py` `/index-repo` + **new `GET /index-status`** | `/index-repo` now 404s if the repo isn't cloned, and wraps indexing in a tracker that records `indexing` / `done` / `error` in an **in-process dict**; `/index-status?repo_name=` returns it. | **Yes** — 02 stage 4 / 01 §11.9 (no status; FE "synced" on enqueue). | State is in memory: lost on restart/redeploy, wrong with >1 worker/replica. `total` is only known at the end (progress % never shows while running). **`done` is reported even if every chunk was skipped** (e.g. Gemini key invalid → indexed 0, skipped N → "done"). Exception text (`str(e)`) is returned to any caller. New unauthenticated endpoint. No guard against concurrent indexing of the same repo. |
| B6 | `repo_service.py` `_resolve_qdrant_repo_name()`, `search_repository`; `repo_api.py` `_ask_sync` | Before filtering Qdrant, translates a short name (`react`) to the folder name (`facebook__react`), falling back to the raw name. | Works around the naming change in B1. | Same ambiguity as B2 **[reproduced]** (`utils` → `bob__utils`). If no folder matches (e.g. container redeployed and clones wiped while Qdrant persists), falls back to raw name, which won't match `owner__repo` payloads → empty results. |
| B7 | `repo_api.py` `_ask_sync` → `generate_response(query, context_chunks, repo_name=repo_name)` | Intends to pass the repo name into the prompt. | — | **REGRESSION — `/ask` is broken on every call.** `llm_service.py` is **unchanged** on this branch (`git diff --quiet main origin/feature-next-phase -- backend/app/services/llm_service.py` → identical) and `generate_response(query, context_chunks)` accepts no `repo_name`. **[reproduced]**: `TypeError: generate_response() got an unexpected keyword argument 'repo_name'` (raised before any Gemini call) → FastAPI 500 for every chat question. The core product feature does not work on this branch. |
| B8 | `repo_api.py` **new `GET /settings`** | Returns model names, token limit, temperature, search limit, context size, embedding dim, collection name, ignore dirs, max scan files from `config.py`. | Intends to fix the fake Settings page (main's page offers "GPT-4o / Claude 3.5 Sonnet / Llama 3.1" selectors that do nothing). | **Reports values that are not in effect** **[reproduced]**: `/settings` says tokens 4096, search_limit 8, context 20000; the services actually use `max_output_tokens=1024` (`llm_service.py`), `limit=5` (`qdrant_service.py`), `MAX_CONTEXT_CHARS=12000` — those modules still ignore `config.py`. New unauthenticated info endpoint (no secrets; low sensitivity). |
| B9 | `config.py` | Defaults changed: `APP_NAME` "CodeMind AI Backend", `SEARCH_LIMIT` 5→8, `MAX_CONTEXT_CHARS` 12000→20000, `GENERATION_MAX_OUTPUT_TOKENS` 1024→4096, new `GENERATION_TEMPERATURE` 0.2. | Partly addresses 01 §6 / §11.11 (config.py dead): it is now **imported** by `repo_api.py`, `repo_service.py`, `embedding_service.py`. | Only `google_api_key`, `repositories_path`, `index_workers` and the B8 echo are actually consumed; the changed defaults (8 / 20000 / 4096 / temperature) **have no effect** (see B8). `REPOSITORIES_PATH` is now honoured (absolute, `.resolve()`d at import) — changes where clones live if the env var is set on Railway. |
| B10 | `embedding_service.py` | Reads the key from `get_settings().google_api_key` instead of `os.getenv`; comments removed; error text changed. | Cosmetic for 02 stage 8. | None new. Still: key in URL query, fixed `sleep(0.7)`, 7 retries of 15–105 s, `print(response.text)`. |
| B11 | root `requirements.txt` | `google-generativeai==0.8.6` → `google-genai==2.8.0`. | No — root file isn't used by the backend Dockerfile. | Now disagrees with `backend/requirements.txt` (`google-genai==1.16.1`). If Railway ever builds from the repo root with a buildpack it would install only this one package (deployment config unknown — unverified). |
| — | `llm_service.py`, `qdrant_service.py`, `file_service.py`, `main.py`, Dockerfiles, compose | **Unchanged.** | — | Everything in 03_BASELINE about these still applies: import-time crash without key, `/collection-info` `AttributeError`, CORS literal wildcard, static `/` health, hard-coded limits, ignore-list, misplaced `.dockerignore`. |

### Frontend

| # | File / change | Plain-language explanation | Addresses audit item? | New risks / problems |
|---|---|---|---|---|
| F1 | `lib/api/client.ts` | Shared `handleResponse()` (falls back to `HTTP <status>` when the body isn't JSON); `withRepoParam` chooses `?`/`&` correctly; typed responses; new `getIndexStatus`, `getBackendSettings`, `getCollectionInfo`. | Robustness: main's `(await res.json()).detail` threw a JSON parse error on non-JSON 500s. | None significant. `FileExplorer.tsx` still has its own duplicate `fetch` + `BASE_URL`. |
| F2 | `app/repositories/page.tsx` | Uses `repo_name` returned by clone as a **canonical name**; calls `/index-repo` with it; **polls `/index-status` every 3 s** (`:205`) and marks the repo `synced` only on `done`, `error` on `error`; resumes polling after page reload. | **Yes** — 02 stage 4 "synced on enqueue". | Inherits B5 weaknesses (`done` with 0 indexed; status lost on backend restart → stays `unknown`/"indexing" forever). Active repo is still set to the **short** name (`:285`), feeding B2/B6 ambiguity. Still accepts GitLab and `git@github.com:` (`:123-127`) which the backend rejects. **Lint**: new warning `:213` (ref in effect cleanup). |
| F3 | `app/settings/page.tsx` | Replaces placeholder selectors with a read-only view loaded from `/settings` + `/collection-info` via `Promise.all`. | Yes in intent — removes fake controls (01/02 placeholder logic). | `/collection-info` returns 500 in every state (03_BASELINE rows 8/10/12), so `Promise.all` rejects and **the whole Settings page shows the error state** (inferred from code + baseline; not run in a browser). When it does render it shows the wrong numbers (B8). **Lint**: new **error** `:100` (setState in effect) and warning `:11` (unused import). |
| F4 | `lib/utils/repositories.ts` | Trims names before accepting; SSR guard in `setActiveRepo`; doc comment. | Minor hardening. | Doc comment claims it returns "files AND the canonical name"; the function still returns only files (comment is inaccurate). |

**[built]** Frontend on the branch: `tsc --noEmit` exit 0 · `next build` exit 0 · `npm run lint` exit 1 with **3 errors, 4 warnings** (main: 2 errors, 2 warnings). Lockfile identical to main.

### Summary of the branch
- **Fixes (real, valuable):** strict GitHub URL parsing + `owner__repo` naming (B1), path-containment guard (B2), 404 before indexing a missing repo (B5), collection auto-create (B4), whole-file fallback for def-less Python files (B4), real indexing status + UI polling (B5/F2), safer response handling (F1), removal of fake Settings controls (F3).
- **Breaks:** `/ask` → `TypeError` on every request (B7, **reproduced**) — chat is non-functional. Settings page fails because it depends on the already-broken `/collection-info` (F3).
- **Misleads:** `/settings` reports limits that aren't applied (B8/B9); `index-status: done` with zero chunks (B5).
- **New weaknesses:** ambiguous short-name → folder resolution across owners (B2/B6, **reproduced**); in-memory status; two new unauthenticated endpoints (`/index-status`, `/settings`); lint regressions.
- **Untouched:** authentication/isolation (none), `/delete-collection`, API key in URL, verbose logging, Docker/compose issues, no tests.

---

## 2. Search of all refs, stashes and reflog for work not on `main`

Scope searched: every ref (`git for-each-ref`: `main`, `audit/phase0`, `claude/quirky-pasteur-cn2qr7`, `origin/main`, `origin/feature-next-phase`, `origin/claude/quirky-pasteur-cn2qr7`, tags `pre-audit`, `stable-post-recovery`), all 49 commits (`git rev-list --all`; repository confirmed **not shallow**), `git stash list` (empty), `git reflog --all`, `git fsck --unreachable --no-reflogs` (nothing), plus the tracked text dumps (`CONTEXT.txt`, `arch.txt`, `backend_arch.txt`, `frontend_1.md`) and the uploaded zip (identical to `main`, Step 2).

Caveat: stashes and reflog are **local to a clone**. This container's clone is fresh (reflog starts 2026-12-12 23:15 with the clone itself), so the author's own stashes/reflog on their machine are **not visible** and could hold more. Remote branches other than `main` and `feature-next-phase` do not exist (`git ls-remote`).

| Item | Exists? | Where | Detail |
|---|---|---|---|
| **Test files** (`git log --all -- '*test*'`, also `*spec*`, `conftest.py`, `pytest.ini`) | **No** | — | No commit on any ref ever added a test/spec file or test config; no `pytest`/`def test_` in the dumps. |
| **Lazy API-key initialisation** | **Yes — but reverted** | commit **`fd7b1a9`** "Fixing some bugs" (2026-06-11 20:14 +0530), `backend/app/services/llm_service.py:13-20` | `get_genai_client()` builds the Gemini client on first use and raises **HTTP 503** if `GOOGLE_API_KEY` is missing — instead of crashing the whole app at import (03_BASELINE row 3). `embedding_service.py` in the same commit also returns 503 instead of a generic exception. **Reverted by `b95d6e1`** the same day; **not** on `main` and **not** on `feature-next-phase`. |
| **`@lru_cache` client factory** | **Yes — but reverted** | same commit **`fd7b1a9`**, `llm_service.py:13` (`@lru_cache def get_genai_client()`) | Exactly the factory pattern asked about. Separately, `config.py`'s `@lru_cache def get_settings()` exists on `main` (restored by `334fd2b`) and on `feature-next-phase` — that is a settings factory, not a client factory. No Qdrant client factory exists anywhere (Qdrant client is module-level on every ref). |
| **GitPython longpaths workaround** | **Yes** | **`origin/feature-next-phase`** `backend/app/services/repo_service.py:117` (`multi_options=["--filter=blob:none", "--config=core.longpaths=true"]`); originally in reverted **`fd7b1a9`** `repo_service.py:81` | Not on `main`. |

### What else `fd7b1a9` contained (reverted, not on any branch tip)
`fd7b1a9` is a broad config-wiring commit (17 files, +1123/−547). Backend parts **not** carried into `feature-next-phase`:
- `main.py`: CORS from `settings.cors_origins` + **`allow_origin_regex`** (would fix the `*.vercel.app` literal, 03_BASELINE row 14); `FastAPI(title=settings.app_name)`.
- `qdrant_service.py`: host/port/collection/dim/`search_limit` from config; **vector-size mismatch check → HTTP 409**; `create_collection()` before upsert and before search.
- `embedding_service.py`: model, base URL, max chars, timeout, retry count from config; **no fixed 0.7 s sleep by default** (`EMBEDDING_RATE_LIMIT_SECONDS=0`); **shorter capped back-off** (`min(5·n, 30)` s / `min(3·n, 15)` s instead of up to 105 s).
- `file_service.py`: ignore-dirs / max-file-size / **`MAX_SCAN_FILES`** from config; stores **repo-relative paths** instead of `repositories/<name>/…`.
- `llm_service.py`: lazy cached client (above); model, tokens, retries, context size from config.
- `repo_service.py`: the B1 normaliser and a **stricter** `resolve_repository_path` (containment check only, no suffix guessing); `search_repository` validated the name via that resolver — which `feature-next-phase`'s own comment says caused "404s for every search when the short name didn't match exactly", i.e. a plausible reason for the revert.
- Plus large frontend changes (architecture/chat/history/semantic-search pages, `ArchitectureFlow`, `FileExplorer`, `Topbar`).

**No revert rationale is recorded** (commit messages of `b95d6e1`/`334fd2b` are boilerplate; nothing in `CONTEXT.txt`). The relative-path change and strict resolver are the most likely breakers (the frontend derives directory names by finding `"repositories"` in `path`, `chat/page.tsx` sidebar code), but this is an **inference, unverified**.

---

## 3. Recommendation: which ref should the rest of the audit target?

**Recommendation: keep `main` (`334fd2b`) as the audit target, and treat `feature-next-phase` and the reverted `fd7b1a9` as a catalogue of candidate fixes to port one at a time, each with tests — not a wholesale merge.**

Reasons:
1. **`feature-next-phase` breaks the core feature.** `/ask` raises `TypeError` on every call (B7, reproduced). Targeting it would mean auditing a build whose main user flow is down, and any "stabilization" would start by fixing a regression the branch itself introduced.
2. **`main` is the author's declared recovery point** — it is tagged `stable-post-recovery` on the remote and is the commit the uploaded zip matches. Steps 01–03 and the baseline are all measured against it, so findings stay comparable.
3. **The branch's value is concentrated in a few separable hunks** (B1 URL normaliser, B2 containment guard, B4 collection auto-create / missing-repo check, B5 status endpoint + F2 polling, F1 response handling). Several of them are already better-formed in `fd7b1a9` (config wiring, CORS regex, lazy client, capped back-off), and some branch additions are themselves flawed (B2/B6 ambiguous suffix matching, B8 misreporting, in-memory status). Porting deliberately lets each change be reviewed against the audit findings, fixed where weak, and covered by a test — which matters because **there are zero tests** on any ref.
4. **A merge would carry known defects** (B7 TypeError, F3 broken Settings page, +1 lint error) and change the on-disk/Qdrant naming scheme (`owner__repo`) without a migration for data already indexed under short names.
5. **Deployment is unknown.** If production runs `feature-next-phase`, production chat is currently failing with 500s; if it runs `main`, the path/naming issues of `main` are live. This decides whether B7 is an incident. Suggested check for you (I have not contacted production): the Railway/Vercel dashboards show the deployed commit SHA; alternatively the backend's public `/openapi.json` lists `/index-status` and `/settings` only if `feature-next-phase` (or later) is deployed.

Caveat on this recommendation: if you confirm production runs `feature-next-phase`, the security findings should be re-checked against it as well, since B2 changes the path-handling surface.

---

## 4. Not verified in this step
- Behaviour of the feature branch against a real Qdrant/Gemini, real `git clone` with `--filter=blob:none`, and the Settings/Repositories pages in a browser (F2/F3 inferred from code + baseline).
- Whether `main`'s raw `repo_name` path handling is exploitable (B2 only shows the branch blocks it) — deferred to the security step.
- Author-local stashes/reflog (not in this clone).

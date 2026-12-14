# 09 — Dependencies (Section B)

Branch `fix/section-b-deps` (from `fix/section-a-security` @ `48405b3`). Rules: `audit/FIX_RULES.md`.
Rows: CM-062, CM-063, CM-064, CM-065, CM-066; related CM-018, CM-019, CM-070, CM-071 (dup of CM-019); new CM-100.

## 1. Before-state (2026-12-13)

Raw outputs: `audit/deps/before/` (regenerate with `audit\local\audit-deps.ps1 -OutDir audit\deps\before`).
Audit tools run from their own venv `C:\cm-local\tools\venv` (pip-audit 2.10.1, pipdeptree 4.2.21), never the app venv.

| Scope | Result |
|---|---|
| pip-audit `backend/requirements.txt` (resolved, 72 records) | **52 unique advisories in 13 packages** |
| pip-audit installed venv (`pip freeze --all`, exact versions) | **60 unique advisories in 15 packages** (adds `pip 24.0` ×6, `setuptools 79.0.1` ×2) |
| npm audit | **21 packages: 2 critical, 9 high, 9 moderate, 1 low** |
| pip check | No broken requirements |
| npm ls --depth=0 | clean |

pip-audit reports no severity; Python counts are unique GHSA/PYSEC ids. GitPython: pip-audit lists 30; the OSV query in `06 §7` found 33 (all fixed by 3.2.1).

## 2. Reachability — Python

App facts used as evidence:
- Git: the only GitPython call is `Repo.clone_from(url, path, depth=1)` (`backend/app/services/repo_service.py:48`).
- HTTP out: `requests.post` to Gemini embeddings (`embedding_service.py:68`, non-streaming); `google-genai` client for generation (`llm_service.py:20`, httpx sync); `qdrant-client` over REST (`qdrant_service.py:8`, no `prefer_grpc`; its httpx client does not enable HTTP/2).
- Server: uvicorn + h11 (HTTP/1.1); routes take query parameters only — no forms, no `StaticFiles`, no `HTTPEndpoint`; `TrustedHostMiddleware` allow-lists Host (`main.py:26`).
- Never imported by the app: `langchain*`, `langgraph*`, `langsmith`, `networkx`, `python-dotenv`, `grpcio-status`, `protobuf` (grep of `backend/app`).

| Package (installed) | Advisory | Reachable | Evidence | Min fixed | In current major? | Runtime / dev |
|---|---|---|---|---|---|---|
| GitPython 3.1.50 | GHSA-rwj8-pgh3-r573 (env-var expansion in clone URL) | **reachable** | `%GOOGLE_API_KEY%` in a pasted URL reaches git argv (`06 §7`, runtime) | 3.1.52 | yes (3.x) | runtime |
| GitPython | GHSA-239g-whfq-7xj9 (git-dir impersonation) | reachable, no sink | app never reuses the Repo (`06 §7`) | 3.1.60 | yes | runtime |
| GitPython | GHSA-284h-m62q-gf8w (config re-serialisation) | unknown | config write in `_clone` (`06 §7`) | 3.1.59 | yes | runtime |
| GitPython | 27 others (option-guard bypasses, submodules, index/tag/diff/archive/pull/blame APIs, actor ReDoS) | not reachable | per-advisory table in `06 §7`: no caller-controlled options, APIs unused | ≤ 3.2.1 | yes | runtime |
| starlette 1.0.0 | GHSA-86qp-5c8j-p5mr (Host header in `request.url`) | not reachable | Host allow-listed before routing (`main.py:26`); app never uses `request.url` | 1.0.1 | yes (1.x) | runtime |
| starlette | GHSA-jp82-jpqv-5vv3 (path not validated in `request.url`) | not reachable | same; only FastAPI's slash redirect builds URLs, from an allow-listed Host | 1.3.0 | yes | runtime |
| starlette | GHSA-wqp7-x3pw-xc5r (Windows `StaticFiles` UNC) | not reachable | no `StaticFiles` mounted | 1.1.0 | yes | runtime |
| starlette | GHSA-x746-7m8f-x49c (`HTTPEndpoint` method dispatch) | not reachable | no `HTTPEndpoint` classes | 1.1.0 | yes | runtime |
| starlette | GHSA-82w8-qh3p-5jfq (form limits ignored for urlencoded) | not reachable | no `request.form()` | 1.3.1 | yes | runtime |
| urllib3 2.7.0 | GHSA-vxq7-64xx-v4gw, GHSA-gh4c-6fx4-qh6g (streaming decompression) | not reachable | `requests.post` without `stream=True` | 2.8.0 | yes (2.x) | runtime |
| urllib3 | GHSA-8988-9cw3-xx77 (HTTPS-proxy TLS settings) | not reachable unless an HTTPS proxy is configured in the environment | no proxy config in app | 2.8.0 | yes | runtime |
| anyio 4.13.0 | GHSA-82r6-8w77-94w6 (TLS with IDN hostnames) | not reachable | sync clients only; hosts are ASCII (`generativelanguage.googleapis.com`, `localhost`) | 4.14.2 | yes (4.x) | runtime |
| anyio | GHSA-5p39-cfhj-2xmp (process-pool stderr pipe) | not reachable | no anyio process pools | 4.14.2 | yes | runtime |
| h2 4.3.0 | GHSA-6hr6-w5qg-qmwg (multiple Host headers, server side) | not reachable | server is uvicorn/h11, no HTTP/2; h2 only via `httpx[http2]` extra for qdrant-client, not enabled | 4.4.1 | yes (4.x) | runtime |
| hpack 4.1.0 | GHSA-8v8h-hg4w-mvq2 (unbounded integer decode) | not reachable | only used by h2 (above) | 4.2.0 | yes (4.x) | runtime |
| certifi 2026.4.22 | GHSA-6q48-6c7w-9gw2 (distrusted emSign root) | **reachable in principle** | trust store for TLS to Gemini and github.com via requests/httpx; exploit needs a network attacker with a mis-issued cert | 2026.10.18 | yes (calendar versions) | runtime |
| protobuf 4.25.9 | GHSA-7gcm-g887-7qv7 (`json_format.ParseDict` recursion DoS) | not reachable | app never calls protobuf; qdrant-client uses REST | 5.29.6 / 6.33.5 | **no (4 → 5/6)** | runtime (imported by qdrant-client) |
| orjson 3.11.9 | GHSA-xx49-6mph-j9xm, GHSA-8w9h-qcf8-jg86, GHSA-x24x-6cph-g679 | not reachable | required only by `langsmith`, `langgraph-sdk` (pipdeptree) — removed in step 2a | **no fix** | — | runtime (unused) |
| langchain 1.3.0 | GHSA-gr75-jv2w-4656 | not reachable | never imported; removed in 2a | 1.3.9 | yes | unused |
| langgraph-checkpoint 4.1.0 | GHSA-fjqc-hq36-qh5p | not reachable | never imported; removed in 2a | 4.1.1 | yes | unused |
| langgraph-sdk 0.3.14 | GHSA-w39p-vh2g-g8g5, GHSA-fvww-7h3r-vfhp | not reachable | never imported; removed in 2a | 0.3.15 / 0.4.4 | 0.x | unused |
| langsmith 0.8.4 | GHSA-f4xh-w4cj-qxq8 | not reachable | never imported; removed in 2a | 0.8.18 | 0.x | unused |
| pip 24.0 | 6 advisories (tar/wheel extraction, entry points, URL handling, self-update import) | dev-only | install-time tool in the venv, not used by the app | 26.2 | calendar-style versions; user asked to update | dev |
| setuptools 79.0.1 | GHSA-h35f-9h28-mq5c, GHSA-xmj3-9gf7-h52w | dev-only | build/install-time only | 84.1.0 | user asked to update | dev |

Dependency facts for step 2a (pipdeptree `-r`, `audit/deps/before/pipdeptree.txt`):
- `colorama` is required by `click` (→ uvicorn), `pytest`, `tqdm` → **keep**.
- `numpy` is required by `qdrant-client` → **keep**.
- `networkx`, `python-dotenv`: nothing requires them → remove.
- langchain family plus what only it needs: `langchain-core`, `langchain-protocol`, `langgraph-checkpoint`, `langgraph-prebuilt`, `langgraph-sdk`, `jsonpatch`, `jsonpointer`, `ormsgpack`, `orjson`, `requests-toolbelt`, `tenacity`, `uuid_utils`, `xxhash`, `zstandard` → remove (each re-checked with pipdeptree before removal).
- `protobuf` is held below 5 by our own `protobuf<5.0.0` line; `grpcio-status 1.62.3` (unused, listed directly) and its `googleapis-common-protos` are the only other users besides `qdrant-client (>=3.20)` → see decision B1.
- Qdrant server in `C:\qdrant` is **1.20.3**; `qdrant-client==1.18.0` (minor difference 2, CM-018) → bump the client to 1.20.x (same major).

## 3. Reachability — npm

App facts: `next.config.ts` is empty (no rewrites, images, i18n); no `next/image`, `next/og`, `"use server"`, `"use cache"`, middleware/proxy, Edge runtime or cookies in `src/` (grep). The app runs with `next dev` on 127.0.0.1:3000 (`audit/local/start-all.ps1:81`) on Windows. Monaco: `@monaco-editor/react` 4.7.0 → `@monaco-editor/loader` 1.7.0, which loads the editor at runtime **from `https://cdn.jsdelivr.net/npm/monaco-editor@0.55.1/min/vs`** (`node_modules/@monaco-editor/loader/lib/es/config/index.js:3`); the npm `monaco-editor@0.55.1` (with `dompurify@3.2.7`) is installed but is not what runs.

| Package | Advisory | Reachable | Evidence | Min fixed | In current major? | Runtime / dev |
|---|---|---|---|---|---|---|
| next 16.2.6 | GHSA-p293-qw3h-jr36 (unauthenticated RCE on Windows-hosted servers) | **unknown** | Windows host; the dev server is loopback-only, but any web page can send requests to `localhost:3000` | 16.3.3 | yes (16.x) | runtime (dev server) |
| next | GHSA-39w2-rjm5-chcv (dev server MCP endpoint disclosure) | **reachable** (low) | the app runs `next dev` | 16.3.8 | yes | runtime (dev server) |
| next | GHSA-2xp9-vwfh-vxw4, GHSA-2464-fhr4-w9xw, GHSA-q8wf-6r8g-63ch, GHSA-cjq9-62q9-8jv4, GHSA-7qx7-33qx-rqx2 (Image Optimization) | not reachable | no `next/image`, no `images` config | ≤ 16.4.5 | yes | runtime |
| next | GHSA-vcvr-r3jv-pc5j (`next/og`) | not reachable | no `next/og` | 16.3.6 | yes | runtime |
| next | GHSA-m99w-x7hq-7vfj, GHSA-89xv-2m56-2m9x, GHSA-4c39-4ccg-62r3, GHSA-955p-x3mx-jcvp, GHSA-p3m5-59mp-jv5r (Server Actions / functions) | not reachable | no `"use server"` | ≤ 16.4.1 | yes | runtime |
| next | GHSA-673q-mjm6-r5xr, GHSA-vc7v-qv4w-wrv8, GHSA-rhh4-g77r-r9qj (`use cache`) | not reachable | no `"use cache"` | ≤ 16.4.5 | yes | runtime |
| next | GHSA-6gpp-xcg3-4w24 (middleware bypass), GHSA-p9j2-gv94-2wf4 (rewrites SSRF), GHSA-f3mh-rxg3-f5g2 (Edge cookies), GHSA-f87g-xv8r-7p7x (metadata image routes) | not reachable | no middleware, rewrites, Edge routes, metadata images | ≤ 16.4.5 | yes | runtime |
| next | GHSA-68g3-v927-f742, GHSA-4633-3j49-mh5q, GHSA-4jqv-mc3x-m676, GHSA-mcj8-r9mp-w47p, GHSA-pc58-hwjq-p385 (cache confusion / SSG-ISR poisoning / response forwarding) | not reachable | dev server, single user, no ISR/revalidate, no fetch forwarding | ≤ 16.4.5 | yes | runtime |
| postcss (via next and `@tailwindcss/postcss`) | GHSA-qx2v-qp2m-jg93, GHSA-6g55-p6wh-862q, GHSA-fxqj-rqcc-2cmp, GHSA-r28c-9q8g-f849 | not reachable | processes only the app's own CSS at build/dev time | 8.5.23 (via next 16.5.1) | yes | build/dev |
| sharp (optional, via next) | GHSA-f88m-g3jw-g9cj, GHSA-rgj7-g3m4-5g8c, GHSA-wq5f-xc86-pv6w | not reachable | used only by Image Optimization (unused) | 0.35.5 (via next 16.5.1) | yes | runtime (unused) |
| dompurify 3.2.7 (via monaco-editor) | 24 advisories, highest GHSA-hrxw-jjj6-2g2j (high, `<3.5.0`) | **unknown** | Monaco sanitises markdown hovers with DOMPurify; its TypeScript worker renders JSDoc from **untrusted repo code** shown in the editor. Most advisories need IN_PLACE / SAFE_FOR_TEMPLATES / custom hooks (Monaco's config not verified). An XSS on `localhost:3000` would be same-origin to the backend and bypass the cross-site checks. **The running copy comes from the CDN** (above), so an npm upgrade alone does not change it | 3.5.0 | dompurify yes (3.x); newest Monaco 0.58.0 ships 3.4.17, so **no Monaco release fixes all** | runtime (browser) |
| monaco-editor 0.55.1 | via dompurify | as above | | 0.56.0 fixes part | 0.x minor = semver-major | runtime |
| cross-spawn 7.0.x | GHSA-ghv9-86vm-4v8m (critical), GHSA-m6qr-m48x-3xhh, GHSA-w3gc-668g-rf8f (Windows command/argument injection) | not reachable | used by eslint/next tooling with fixed commands; no attacker input | 7.1.1 | yes | dev |
| brace-expansion, minimatch, @typescript-eslint/*, typescript-eslint | ReDoS / DoS on glob patterns | not reachable | lint/build tooling on the project's own globs | via `npm audit fix` | yes | dev |
| js-yaml 4.x | 4 CPU DoS advisories | not reachable | config parsing by tooling (eslint) | 4.3.2 | yes | dev |
| browserslist, baseline-browser-mapping | memory growth / crash on custom stats | not reachable | build tooling, project's own config | via `npm audit fix` | yes | dev |
| source-map-js | indexed source-map DoS | not reachable | build tooling, own source maps | 1.2.2 | yes | dev |
| nanoid | infinite loop with size ≤ 0 | not reachable | called by tooling with fixed sizes | 3.3.18 | yes | dev |
| zod | memory exhaustion on oversized collections | not reachable | used by build tooling (eslint/next config), not by app code | 4.6.6 | yes | dev |
| @babel/core | GHSA-4x5r-pxfx-6jf8 (file read via sourceMappingURL) | not reachable | compiles the project's own sources | via `npm audit fix` | yes | dev |

## 4. Needs a decision (major jump or no fix)

- **B1 protobuf** 4.25.9 → fix only in 5.29.6 / 6.33.5 (major). Not reachable.
- **B2 dompurify / Monaco**: no Monaco release ships dompurify ≥ 3.5.0; Monaco 0.55 → 0.58 is a 0.x minor (semver-major); the runtime editor comes from a CDN (new **CM-100**).
- **orjson**: no fix published; resolved by removing the langchain family (2a). No decision needed.

## 5. After-state (2026-12-14)

Raw outputs: `audit/deps/after/` (`audit\local\audit-deps.ps1 -OutDir audit\deps\after`).

| Scope | Before | After |
|---|---|---|
| pip-audit `backend/requirements.txt` | 52 advisories in 13 packages | **0** |
| pip-audit installed venv (incl. pip, setuptools) | 60 advisories in 15 packages | **0** |
| npm audit | 21 packages (2 critical, 9 high, 9 moderate, 1 low) | **0** |
| pip check | clean | clean |

### What changed (one group at a time; after each: full backend suite + `audit/local/smoke.ps1`, or npm test + tsc + lint + build + 7-page browser check)
| Commit | Change |
|---|---|
| `30ef5e3` | Removed langchain family (+ jsonpatch, jsonpointer, orjson, ormsgpack, requests-toolbelt, tenacity, uuid_utils, xxhash, zstandard), networkx, python-dotenv, **GitPython + gitdb + smmap** (user decision: the app clones with a git subprocess since A1), grpcio-status (+ googleapis-common-protos, decision B1), distro, jiter, sniffio, tqdm, duplicate httpx. pipdeptree: nothing outside the set required them. Kept colorama (click, pytest) and numpy (qdrant-client). PyYAML moved to requirements-dev.txt (test_08). |
| `c50b79b` | starlette 1.0.0 → 1.3.1 (FastAPI 0.136.1 requires `starlette>=0.46.0`, no bump needed). |
| `0bd0832` | urllib3 2.8.0, anyio 4.14.2, h2 4.4.1, hpack 4.2.0, certifi 2026.10.18, protobuf 4.25.9 → 6.33.5 (B1). |
| `ced4257` | Direct dependencies pinned exactly in requirements.txt; `requirements.lock` from `uv pip compile --generate-hashes` (770 hashes; also records google-auth, cryptography, cffi, pyasn1, websockets, pywin32 that were installed but never listed); qdrant-client 1.18.0 → 1.20.1 for the Qdrant 1.20.3 server (start-all.ps1 refuses a non-1.20.x server; the "incompatible" warning is gone); venv pip 26.2, setuptools 84.1.0; docs install from the lock; `test_18_dependencies.py` guards all of this. |
| `c928d3c` | Four unused @radix-ui packages removed. |
| `818bbff` | next / eslint-config-next 16.2.6 → 16.5.1 (release notes 16.4/16.5 checked; nothing affecting dev flags, fonts or tsconfig). |
| `f17f39a` | `npm audit fix` without `--force` (lockfile only). |
| `4a60597` | monaco-editor 0.58.0 bundled locally via `loader.config({ monaco })` (no CDN, CM-100); `overrides: { dompurify: 3.5.1 }`. Browser: editor renders and highlights, 0 requests to cdn.jsdelivr.net. |

`npm ci` from clean `node_modules` (git-archive copy in a temp folder): installs, 35 tests pass, build OK, 0 vulnerabilities.

### Remaining advisories
None reported by pip-audit or npm audit. Notes:
- One built chunk still contains the string `cdn.jsdelivr.net`: it is `@monaco-editor/loader`'s default config, replaced at runtime by `loader.config({ monaco })`; verified no request is made.
- New: starlette 1.3 deprecates httpx in `TestClient` (test-only warning) — CM-101.
- Not verified: Docker image builds (deferred to the deployment phase); the compose file now names `qdrant/qdrant:v1.20.3` but was not run.

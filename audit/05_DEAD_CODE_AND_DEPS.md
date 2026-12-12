# 05 — Dead code and dependencies

Date: 2026-12-12 · Base ref: **`main` @ `334fd2b`** · **Nothing was deleted or changed.** This is a decision list.

Every item was checked twice: once by a tool (vulture / knip / depcheck) and once by `grep` across `src/` or `backend/app/` (and, where relevant, other refs). Each item is marked:
- **certainly dead** — no reference anywhere in the base ref, no framework convention that would load it implicitly, and nothing on `feature-next-phase` or in the reverted `fd7b1a9` that depends on it. Safe to remove when you approve.
- **needs user decision** — unused today, but either intended for future use, part of a refactor that may be ported (03b), a library convention, or a product/data decision.
- **false positive** — tool flagged it but it is used.

Issue links: CM-015, CM-019, CM-021, CM-024, CM-054, CM-069, CM-070, CM-071, CM-072.

---

## 1. Backend code (`backend/app`)

vulture (`--min-confidence 0`) reported 33 items, all at 60 % confidence.

| Item | Location | Tool | Verification | Verdict |
|---|---|---|---|---|
| Route handlers `clone_repo`, `scan_repo`, `create_qdrant_collection`, `index_repo`, `search_code`, `ask_question`, `collection_info` | `repo_api.py:21,27,43,48,62,105,122` | vulture | Registered via `@router.*` decorators; called by FastAPI | **false positive** |
| `delete_collection` handler | `repo_api.py:116` | (not flagged) | Route exists; **no frontend caller** (grep `delete-collection` in `src/`: 0) | **needs user decision** — admin operation; keep, protect, or remove (CM-002, CM-072) |
| `/create-collection` + `client.ts` `createCollection()` | `repo_api.py:43-45`; `src/lib/api/client.ts:65-71` | knip (export) | No caller of `createCollection` in `src/`; endpoint is the only way to create the collection (CM-025) | **needs user decision** — likely superseded by auto-create (as on `feature-next-phase`) |
| `/collection-info` | `repo_api.py:122-130` | — | No caller on `main`; broken in every state (CM-029); used by Settings page on `feature-next-phase` | **needs user decision** |
| `config.py`: `Settings` (23 attributes) + `get_settings()` | `backend/app/config.py:34-88` | vulture (24 items) | `grep -rn "get_settings\|app.config" backend/` → only its own definition. **But** `feature-next-phase` and reverted `fd7b1a9` both wire it in | **needs user decision** — dead on `main`, but it is the intended config layer; recommended to *wire in*, not delete (CM-015) |

No other unused backend functions found: every function in `services/` and `parsers/` has a caller (checked by grep).

## 2. Frontend code (`frontend/codemind-ai/src`)

| Item | Location | Tool | Verification | Verdict |
|---|---|---|---|---|
| `settings/layouts.tsx` | `src/app/settings/layouts.tsx` | knip | Not imported; Next.js only loads files named `layout.tsx`, so this is never applied (and it's a pass-through `<>{children}</>`) | **certainly dead** |
| `GlassCard.tsx` | `src/components/ui/GlassCard.tsx` (1 line re-export of `card`) | knip | 0 importers | **certainly dead** |
| `GlowButton.tsx` | `src/components/ui/GlowButton.tsx` (1 line re-export of `button`) | knip | 0 importers | **certainly dead** |
| `Shimmer.tsx` (`ShimmerLine`) + its CSS `.shimmer-line` | `src/components/ui/Shimmer.tsx`; `src/app/globals.css:268`, `:346` | knip + grep | Component has 0 importers; the CSS class is used only by this component | **certainly dead** |
| `lib/constants/code-samples.ts` | `src/lib/constants/code-samples.ts` | knip | 0 importers; hard-coded demo snippets (placeholder content) | **certainly dead** |
| `lib/utils/repositories.ts` | `src/lib/utils/repositories.ts` (67 lines) | knip | 0 importers on `main` and on `feature-next-phase`. It was created in reverted `fd7b1a9` (imported there by `architecture`, `chat`, `FileExplorer`, `Topbar`) and **re-added alone** by `334fd2b` "Restore config.py and repositories.ts" → orphan | **needs user decision** — was deliberately restored; belongs to the refactor that may be ported |
| Exports `fadeUp`, `fadeIn`, `staggerContainer`, `hoverLift` | `src/lib/motion/presets.ts:3,9,15,21` | knip | 0 references (only `easePremium`, `glowPulse` are used) | **certainly dead** (exports only; the module stays) |
| Export `buttonVariants` | `src/components/ui/button.tsx` | knip | Used inside the file; not imported elsewhere | **needs user decision** — shadcn/ui convention to export it; harmless |
| Types `BadgeProps`, `ButtonProps` | `src/components/ui/badge.tsx`, `button.tsx` | knip | Not imported elsewhere | **needs user decision** — shadcn/ui convention |
| Type `BreadcrumbItem` | `src/lib/types/navigation.ts:10` | knip | 0 references | **certainly dead** |
| Export keyword on `setStoredActiveRepo` | `src/components/layout/Topbar.tsx:57` | knip | Used inside `Topbar.tsx:117`; only the `export` is unnecessary | **certainly dead (export only)** — function itself is live |
| `public/file.svg`, `globe.svg`, `next.svg`, `vercel.svg`, `window.svg` | `frontend/codemind-ai/public/` | grep | 0 references in `src/`; create-next-app defaults | **certainly dead** (unreferenced; still publicly served at `/<name>.svg`) |
| Duplicate API base + raw `fetch` in `FileExplorer` | `src/components/layout/FileExplorer.tsx:28,141` | review | Duplicates `client.ts` `scanRepo` | not dead — **maintainability** (CM-055) |
| `README.md` (create-next-app boilerplate) | `frontend/codemind-ai/README.md` | review | Describes generic Next.js, not this app | **needs user decision** (docs) |

## 3. Python dependencies (`backend/requirements.txt`)

Imports actually used by app code (`grep` of all `import`/`from` in `backend/app`): `fastapi`, `git` (GitPython), `google.genai`, `qdrant_client`, `requests`, `tree_sitter`, `tree_sitter_python` (+ stdlib). `uvicorn` is used as the server command.

| Package(s) | Imported by app? | Required by another needed package? (`pip show`) | Verdict |
|---|---|---|---|
| `networkx`, `colorama`, `python-dotenv` | no | no (`Required-by:` empty) | **certainly dead** — note: `python-dotenv` is not called (`load_dotenv` absent), so `.env` files are *not* loaded by the app |
| `langchain` (+ its tree: `langchain-core`, `langchain-protocol`, `langgraph`, `langgraph-checkpoint`, `langgraph-prebuilt`, `langgraph-sdk`, `langsmith`, `jsonpatch`, `jsonpointer`, `ormsgpack`, `xxhash`, `uuid_utils`, `zstandard`, `requests-toolbelt`, `orjson`, `PyYAML`, `tenacity`) | no | only by each other (`langchain` itself `Required-by:` empty) | **needs user decision** — unused now and carries 5 advisories + `orjson` (3, no fix) (CM-066); may have been intended for a future agent feature |
| `tree-sitter-javascript`, `tree-sitter-typescript`, `tree-sitter-java` (unpinned) | no (only `tree_sitter_python` is imported) | no | **needs user decision** — unused today but they are what proper JS/TS/Java chunking would need (CM-033) |
| `numpy`, `httpx`, `grpcio`, `grpcio-status`, `protobuf`, `portalocker`, `h2`/`hpack`/`hyperframe` | no (directly) | yes — `qdrant-client`, `google-genai` | keep (transitive); listed explicitly only because the file is a `pip freeze`-style dump |
| `httpx` listed twice | — | — | duplicate line (CM-019) |
| Root `requirements.txt` (`google-generativeai==0.8.6`) | no — no code imports `google.generativeai`; backend Dockerfile uses `backend/requirements.txt` | — | **needs user decision** — unused by Docker build; confirm Railway doesn't build from repo root before removing (CM-054) |

## 4. Frontend dependencies (`frontend/codemind-ai/package.json`)

| Package | Tool | Verification | Verdict |
|---|---|---|---|
| `@radix-ui/react-scroll-area`, `@radix-ui/react-select`, `@radix-ui/react-separator`, `@radix-ui/react-slider` | knip + depcheck | 0 imports in `src/` | **certainly dead** (CM-070) |
| `@tailwindcss/postcss`, `tailwindcss` (devDeps) | depcheck "unused" | Used by `postcss.config.mjs` (plugin key `"@tailwindcss/postcss"`) and `globals.css:1` (`@import "tailwindcss"`) | **false positive** |
| `@types/node` (devDep) | depcheck "unused" | Type package used implicitly by TS/Next tooling | **false positive** |
| `postcss` "unlisted" | knip | Not imported by project code; provided transitively (`postcss@8.5.14` via `@tailwindcss/postcss`; Next bundles its own `8.4.31`) | **false positive** for code; optional: list explicitly for clarity |

## 5. Repository files / config

| Item | Location | Verification | Verdict |
|---|---|---|---|
| `OLLAMA_HOST` env + `ollama_data` volume | `docker-compose.yml:16`, `:33` | No code reads `OLLAMA_HOST`; volume not mounted by any service | **certainly dead** (CM-024) |
| `frontend_1.md` (2.3 MB `.next` dump; contains local username path and Next.js build keys) | repo root | Not referenced by code/build | **needs user decision** — deleting from the tree does not remove it from public history (CM-020, CM-061) |
| `arch.txt`, `backend_arch.txt` (stale source dumps; in `.gitignore` but tracked) | repo root | Not referenced by code/build; content differs from current code | **needs user decision** (CM-021) |
| `CONTEXT.txt` | repo root | Project notes, partly outdated (01 §6) | **needs user decision** (docs — update rather than delete) |
| `backend/app/.dockerignore`, `frontend/.dockerignore` | misplaced | Not applied by Docker (03 r23) | not dead — **move** rather than delete (CM-017) |

## 6. Summary

| Verdict | Count | Items |
|---|---|---|
| certainly dead | 12 groups | `settings/layouts.tsx`, `GlassCard.tsx`, `GlowButton.tsx`, `Shimmer.tsx` (+2 CSS rules), `code-samples.ts`, 4 motion-preset exports, `BreadcrumbItem` type, `setStoredActiveRepo` export keyword, 5 `public/*.svg`, 4 `@radix-ui/*` packages, `networkx`/`colorama`/`python-dotenv`, `OLLAMA_HOST` + `ollama_data` |
| needs user decision | 13 groups | `config.py` (wire in), `repositories.ts` (port or drop), `/delete-collection`, `/create-collection` + `createCollection`, `/collection-info`, `buttonVariants`/shadcn types, langchain family, extra tree-sitter grammars, root `requirements.txt`, `frontend_1.md`, `arch.txt`/`backend_arch.txt`, `CONTEXT.txt`, frontend `README.md` |
| false positive | 11 items | 7 FastAPI route handlers (vulture), `@tailwindcss/postcss`, `tailwindcss`, `@types/node` (depcheck), `postcss` unlisted (knip) |

Removal of any of these is deferred to a later step and only with your approval.

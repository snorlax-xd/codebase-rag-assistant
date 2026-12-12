# 02 — Architecture as implemented (reconstructed from code)

Date: 2026-12-12 · Branch `audit/phase0` · Code baseline `pre-audit` = `334fd2b` (= `main`).
Source of truth: the code only. `CONTEXT.txt`, `arch.txt`, `backend_arch.txt` and the README were **not** used as evidence (they disagree with the code — see `01_INVENTORY.md` §6).
Method: static reading. Two small logic points were reproduced by transcribing the pure string logic into a standalone `python3 -I` snippet (no app code imported/run) — marked **[reproduced]**. Everything else is from reading and is marked **[code-read]**. Nothing was executed against Qdrant or Gemini.

Labels in the "Issues" columns are *observations* for later steps, not yet classified as vulnerabilities.

---

## 0. Big picture

```mermaid
flowchart LR
  subgraph Browser["Browser (Next.js client components, Vercel)"]
    UI["Pages: /repositories /chat /semantic-search<br/>/architecture /history"]
    LS[("localStorage<br/>repos, active repo,<br/>chat history")]
    UI <--> LS
  end

  subgraph Backend["FastAPI backend (Railway, single process)"]
    API["repo_api.py<br/>9 routes, no auth"]
    RS["repo_service.py<br/>clone / index / search"]
    FS["file_service.py<br/>scan + filter"]
    TS["tree_sitter_parser.py<br/>Python only"]
    ES["embedding_service.py<br/>REST, requests"]
    LLM["llm_service.py<br/>google-genai SDK"]
    QS["qdrant_service.py"]
    DISK[("./repositories/&lt;name&gt;<br/>local disk")]
  end

  GH[("github.com<br/>public repos")]
  Q[("Qdrant<br/>ONE collection<br/>codebase_chunks")]
  G[("Gemini API<br/>embed + generate")]

  UI -- "fetch, no credentials,<br/>NEXT_PUBLIC_API_URL" --> API
  API --> RS & FS & QS & ES & LLM
  RS -- "git clone --depth 1" --> GH
  RS --> DISK
  FS --> DISK
  FS --> TS
  RS --> ES --> G
  LLM --> G
  RS --> QS --> Q
```

Key facts:
- **No authentication, no authorization, no user identity anywhere** (§12).
- One Qdrant collection for every repository from every user; isolation is a client-supplied, optional `repo_name` filter.
- All user-level state (repo list, active repo, chat history) is in the browser's `localStorage`; the backend is stateless apart from the clone directory and Qdrant.
- `backend/app/config.py` is not imported by anything; every value below is a hard-coded literal in the service modules.

---

## 1. Ingestion flow (Add repository)

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant FE as repositories/page.tsx
  participant API as repo_api.py
  participant RS as repo_service.py
  participant FS as file_service.py
  participant ES as embedding_service.py
  participant Q as Qdrant
  participant G as Gemini

  U->>FE: paste URL
  FE->>FE: isValidGitUrl() github/gitlab/git@github<br/>getRepoNameFromUrl() strips trailing .git
  FE->>API: POST /clone-repo?repo_url=...
  API->>RS: clone_repository(url)
  RS->>RS: startswith("https://github.com/")<br/>name = last segment .replace(".git","")
  alt repositories/<name> exists
    RS-->>FE: 200 {status: already_exists}  (no pull)
  else
    RS->>RS: Repo.clone_from(depth=1), no timeout, no size limit
    RS-->>FE: 200 {status: cloned, path}
  end
  FE->>FE: save repo in localStorage (status "indexing")
  FE->>API: POST /index-repo?repo_name=<frontend name>
  API-->>FE: 200 {status: indexing_started}  (immediately)
  FE->>FE: mark repo "synced"  ← before any chunk is indexed
  par background task (same process)
    API->>RS: index_repository("repositories/<repo_name>")
    RS->>FS: scan_repository(path)
    loop every file → every function/class/raw chunk → every 2000-char piece (sequential)
      RS->>ES: generate_embedding(text)  sleep 0.7s, up to 7 retries
      ES->>G: POST models/gemini-embedding-001:embedContent?key=…
      G-->>ES: 3072-d vector
      RS->>Q: upsert(id=uuid4, vector, payload)
      Note over RS,Q: any exception → print + skipped_count++
    end
    RS-->>RS: return {indexed, skipped}  → discarded (no status API)
  end
```

### Stage table — ingestion

| # | Stage | Implemented in | Input → Output | Placeholder / missing / inconsistent |
|---|---|---|---|---|
| 1 | **URL entry & client validation** | `frontend/.../repositories/page.tsx` `handleAddRepo` (:150), `isValidGitUrl` (:110-116), `getRepoNameFromUrl` (:61-66) | user string → `url`, `repoName` | Client accepts `https://gitlab.com/` and `git@github.com:`; **backend rejects both** (stage 2) → guaranteed failure for those inputs. Client name strips `.git` only as a suffix (regex `/\.git$/i`); backend strips it anywhere — see stage 2. **[code-read]** |
| 2 | **Server validation** | `backend/app/services/repo_service.py` `clone_repository` (:19-37) | `repo_url` query param (1–2000 chars, `repo_api.py:22`) → `repo_name`, `local_path = repositories/<repo_name>` | Only check is `startswith("https://github.com/")` (:24). No parsing of owner/repo, no rejection of query strings, fragments, extra path segments, `..`. Name = last path segment with **every** `.git` substring removed (:31-35). **[reproduced]**: `.../user.github.io` → backend `userhub.io` vs frontend `user.github.io`; `.../a/.gitignore-templates` → `ignore-templates` vs `.gitignore-templates`; `https://github.com/x/..` → name `..`. Owner is discarded: `alice/utils` and `bob/utils` both map to `utils` **[reproduced]**. |
| 3 | **Clone** | `repo_service.py` `clone_repository` (:39-82) via GitPython `Repo.clone_from(..., depth=1)` | URL → working tree on local disk under CWD-relative `repositories/` | If the directory already exists → returns `already_exists` and **never updates** (stale forever, or a different owner's repo — stage 2). No clone timeout (`GIT_CLONE_TIMEOUT_SECONDS` defined only in unused `config.py:82`), no repo-size / file-count limit, no cleanup. Clone runs **synchronously inside a sync route** (threadpool worker). Git stderr is returned to the client in the 400 detail (:65) and full command printed (:56-61). Frontend treats an error containing `already_exists` as success (:174), but backend never raises that — dead branch. **[code-read]** |
| 4 | **Index trigger** | `repo_api.py` `index_repo` (:48-59) → `BackgroundTasks.add_task(index_repository, "repositories/<repo_name>")` | `repo_name` → 200 immediately | No check that the directory exists: a wrong/mismatched name walks nothing and "indexes" 0 chunks silently. No job ID, no status endpoint, result dict discarded. Frontend sets status **"synced" as soon as this 200 arrives** (`repositories/page.tsx:211-225`; re-index `:277-292`) — UI status is not tied to real indexing. No guard against concurrent indexing of the same repo. **[code-read]** |
| 5 | **Collection existence** | `qdrant_service.py` `create_collection` (:16-30) | — | Only reachable via `POST /create-collection`; **nothing in the ingestion path or the frontend calls it** (grep: only `repo_api.py:45`; `client.ts:65` wrapper has no caller). On a fresh Qdrant every upsert fails, each failure is caught and counted as "skipped" (`repo_service.py:156-164`) → **indexing silently stores nothing** unless someone manually calls the admin endpoint. **[code-read]** |
| 6 | **File walk & filtering** | `file_service.py` `scan_repository` (:42-117) | dir path → list of `{file_name, language, path, content?, parsed}` | Ignore list hard-coded (:4-9): `.git, node_modules, __pycache__, venv` only (config's longer list unused) → `dist/`, `build/`, `.next/`, `.venv/`, vendored code, lockfiles (`*.json`) are indexed. Allow-list by extension (:13-39) — `.json`, `.md`, `.yml` included, so `package-lock.json` and `.env.example`-style files are candidates; no secret filtering. Files > 250 000 bytes are kept with empty chunks (silently not indexed). Non-UTF-8 → silently empty. No max file count (`MAX_SCAN_FILES` unused). `os.walk` follows the repo tree; symlink handling not addressed (to test later). **The same function serves `/scan-repo`, which returns every file's full `content` to the browser.** **[code-read]** |
| 7 | **Chunking** | `file_service.py` (:80-99) + `tree_sitter_parser.py` `parse_python_code` / `extract_nodes` (:10-64) + `repo_service.py` `split_text` (:85-103) | file → chunks → ≤~2000-char pieces | **Python**: only `function_definition` and `class_definition` nodes are kept; module-level code (imports, constants, `if __name__ == "__main__"`, top-level scripts) is **dropped entirely**; a Python file with no defs yields **0 chunks**. Recursion is unconditional (:64), so every **method is stored twice** (inside its class chunk and as its own function chunk); decorators are excluded from the function text. **Other languages** (JS/TS/Java/Go/…): one "raw" chunk = the whole file, despite JS/TS/Java tree-sitter grammars being installed (`requirements.txt`) and unused. `split_text` splits on line boundaries at 2000 chars; a single line > 2000 chars becomes one oversized piece. Line numbers (`start_line`/`end_line`) describe the whole function/file, not the split piece. **[code-read]** |
| 8 | **Embedding** | `embedding_service.py` `generate_embedding` (:15-127) | text → `list[float]` (3072-d, model `models/gemini-embedding-001`) | Raw `requests` to `…/v1beta/models/gemini-embedding-001:embedContent?key=<GOOGLE_API_KEY>` — **key in URL query string** (:29-33). Text truncated to 8000 chars (:41). No `taskType` (same embedding mode for documents and queries). Fixed `sleep(0.7)` before **every** call (:52) and strictly sequential loop → ingestion speed ≤ ~1.4 chunks/s. Up to 7 retries with waits 15…105 s (429/5xx) or 10…70 s (network) → one chunk can stall ~7 min. Logs `response.text` on errors (:100) and embeds API response bodies in exception messages (:72, :78, :108-111). Model/URL/limits hard-coded; config equivalents unused. **[code-read]** |
| 9 | **Storage** | `qdrant_service.py` `store_embedding` (:33-62); client at import (:8-11) | vector + payload → 1 point | Collection `codebase_chunks`, size 3072, cosine (:13-14, hard-coded). Point ID `uuid4()` → **re-indexing appends duplicates**; there is no delete-by-repo step. One upsert per chunk (no batching). Payload: `file_name, language, repo_name, path, content, parsed` — `parsed` repeats the whole function/class/file text (so a large class is stored once per split piece). `path` is the server-relative path `repositories/<name>/…`. No payload index on `repo_name`. No Qdrant API key / TLS options in client config. **[code-read]** |

---

## 2. Query flow (Chat)

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant FE as chat/page.tsx
  participant API as repo_api.py /ask
  participant EX as ThreadPoolExecutor(4)
  participant ES as embedding_service
  participant Q as Qdrant
  participant L as llm_service
  participant G as Gemini

  U->>FE: question
  FE->>FE: repoName = localStorage["codemind_active_repo"] (may be null)<br/>AbortController 45 s
  FE->>API: GET /ask?query=…&repo_name=…
  API->>EX: run_in_executor(_ask_sync)
  EX->>ES: generate_embedding(query)
  ES->>G: embedContent?key=…
  EX->>Q: query_points(limit=5, filter repo_name if given)
  Q-->>EX: 5 points (no score threshold)
  EX->>L: generate_response(query, [content…])  ← contents only, no file names
  L->>G: generate_content(gemini-2.5-flash, temp 0.2, 1024 tokens)
  G-->>L: text
  L-->>EX: answer (first 500 chars printed to stdout)
  EX-->>FE: {query, repo_name, answer, sources[5] full content}
  FE->>FE: render answer as plain text,<br/>top-3 sources as tabs in read-only Monaco,<br/>static "AI Reasoning" panel
  FE->>FE: saveSession → localStorage (whole messages incl. code)
```

### Stage table — retrieval & answer

| # | Stage | Implemented in | Input → Output | Placeholder / missing / inconsistent |
|---|---|---|---|---|
| 10 | **Query embedding** | `repo_api.py` `_ask_sync` (:75-76) → `generate_embedding` | `query` (1–2000 chars) → vector | Same issues as stage 8 (0.7 s sleep per question, long retry stalls). Backend may keep working for minutes after the browser has aborted at 45 s (`chat/page.tsx:46,420`); the executor has only 4 workers shared by all users (`repo_service.py:16`). **[code-read]** |
| 11 | **Retrieval** | `qdrant_service.py` `search_similar_chunks` (:65-83) | vector, optional `repo_name` → up to 5 `ScoredPoint` | `limit=5` hard-coded (config `SEARCH_LIMIT` unused). **No minimum score** → irrelevant chunks are always passed as "context". **If `repo_name` is absent the search spans every repository in the collection** (frontend sends null when no active repo). Duplicate points from re-indexing / method duplication can fill the 5 slots with the same text. If the collection doesn't exist → unhandled exception → 500. **[code-read]** |
| 12 | **Context assembly** | `repo_api.py` `_ask_sync` (:79-93) + `llm_service.py` `build_prompt` (:35-92) | points → `context_chunks: list[str]` → prompt string | **Only `payload["content"]` is passed to the prompt** — file name, path, language, line numbers are *not* (:85, :95). The prompt asks the model to "mention relevant files/classes/functions" (:71) but gives it no file identifiers → the model **cannot produce grounded file citations**; any file name it states is inferred from code text or invented. Budget 12 000 chars (hard-coded), stops at the first chunk that overflows (`break`, :56) rather than skipping it. Repository text is pasted verbatim between `====` banners with no delimiting/escaping → prompt-injection surface (to assess later). User query is inserted verbatim too. **[code-read]** |
| 13 | **Gemini generation** | `llm_service.py` `generate_response` (:99-165); client created at import (:20-22) | prompt → `str` | Model `gemini-2.5-flash`, temp 0.2, top_p 0.8, top_k 40, 1024 output tokens — all hard-coded (config unused). Module **raises at import** if `GOOGLE_API_KEY` missing (:14-17) → whole API down, not just `/ask`. 3 attempts, sleeping 3 s/6 s, retries **every** exception (incl. non-retryable 400/403). Prints the first 500 chars of every answer and full error strings to stdout (:138-150). No safety-settings handling; `response.text` empty (e.g. blocked) is treated as an error and retried. Final error re-raised as generic `Exception` → FastAPI 500 with no detail. **[code-read]** |
| 14 | **Response & citations** | `repo_api.py` `_ask_sync` (:97-102) | → `{query, repo_name, answer, sources:[{score, file_name, language, repo_name, path, content}]}` | "Citations" = the raw top-5 retrieval hits returned **alongside** the answer; they are not linked to statements in the answer and are not filtered to the ones the model used. `content` is untruncated here, whereas `/search` truncates to 1000 chars (`repo_service.py:191`) — duplicated logic (`_ask_sync` re-implements `search_repository`). No line numbers in the response (they exist only inside the stored `parsed` payload). **[code-read]** |
| 15 | **Frontend rendering** | `chat/page.tsx` `send` (:407-470), `AiMessage` (:137-290); `CodeEditor.tsx` (read-only Monaco) | JSON → UI | Answer rendered as **plain text** (`whitespace-pre-wrap`, :244) — no Markdown rendering; no `dangerouslySetInnerHTML` anywhere in `src/` (grep). Only the **top 3** of 5 sources are shown (:428); shown fields are `file_name` and score — **`path`, `repo_name` and line numbers are dropped**, so two `index.ts` files are indistinguishable. Placeholders: missing `file_name` → `"result.py"`, missing language → `"python"` (:436-439); the **"AI Reasoning: Analyzing context & logic" panel and its three steps are static hard-coded text** (:165, :188-195), not derived from the backend; score bars fall back to fake widths `90 - i*15 %` when score ≤ 0 (:225). Language names like `C++`, `C/C++ Header` are lower-cased and passed to Monaco as language IDs (likely unrecognised → no highlighting; unverified). Whole conversation incl. retrieved code saved to `localStorage` (:60-95, max 50 sessions). **[code-read]** |

### Semantic search (side path)
`semantic-search/page.tsx` `runSearch` (:106-122) → `GET /search` → `repo_service.search_repository` (:173-194): same embedding + top-5, no generation, content truncated to 1000 chars; page shows `file_name`, `path`, score, content. "Ask AI" pastes the first 300 chars of a hit into the chat input via `localStorage` (:135-139).

### Other consumers of `/scan-repo`
`chat/page.tsx:313` (sidebar), `Topbar.tsx:107`, `architecture/page.tsx:109`, `FileExplorer.tsx:141` (direct `fetch`, duplicating `BASE_URL`). Each call re-walks and re-reads the whole clone and ships every file's content (+ tree-sitter parse of every `.py`) to the browser. The **architecture graph** (`ArchitectureFlow.tsx`) is computed **client-side** from those contents with a regex over `import`/`from` statements (:70-73) — there is no backend architecture analysis.

---

## 3. Cross-cutting inconsistencies

| Area | Evidence | Effect |
|---|---|---|
| Repo identity | Name derived independently in FE (`page.tsx:61`) and BE (`repo_service.py:31`); owner discarded; `.git` handling differs **[reproduced]** | Mismatched names → `/scan-repo` 404, `/index-repo` silently indexes nothing; different owners' repos collide on disk and in Qdrant |
| Allowed hosts | FE allows GitLab + SSH; BE only `https://github.com/` | Clone always fails for inputs the UI accepts |
| Config | `config.py` unused; values duplicated as literals across 5 modules | Env vars documented in config have no effect; compose's `OLLAMA_HOST` unused |
| Collection lifecycle | No automatic `create_collection`; `/delete-collection` drops everything | Fresh deploy can't index; one call wipes all users' data |
| Status | FE "synced" on enqueue; BE has no status | User told indexing is done when it hasn't started / failed completely |
| Re-index | uuid4 IDs, no delete | Duplicates accumulate per re-index; degrades retrieval |
| Citations | Prompt lacks file identifiers; FE drops path/lines | Answers can't cite reliably; displayed "sources" are just retrieval hits |
| Timeouts | FE 45 s abort vs BE retry chains of minutes | Orphaned backend work occupying 4 shared workers |
| `/collection-info` | Reads `info.vectors_count` (`repo_api.py:127`) | That attribute may not exist in qdrant-client 1.18 → possible 500 — **unverified**, needs a runtime check |

---

## 4. Authentication and per-user isolation

```mermaid
flowchart TB
  subgraph Anyone["Any client on the Internet (CORS only restricts browsers)"]
    A1[User A browser]
    A2[User B browser]
    A3[curl / script]
  end
  A1 & A2 & A3 -->|no token, no session, no API key| API[FastAPI routes]
  API --> DISK[("repositories/&lt;name&gt; — shared by all")]
  API --> Q[("codebase_chunks — shared by all<br/>filter = optional repo_name string")]
  API --> G[("Gemini — billed to one server key")]
  A1 -.->|chat history, repo list| L1[("A's localStorage")]
  A2 -.-> L2[("B's localStorage")]
```

**Authentication: none.** **[code-read]** No auth dependency, middleware, token check, session, cookie or API key on any route (`main.py`, `repo_api.py` — the only middleware is CORS, `main.py:9-19`). The frontend sends no credentials or auth headers (`client.ts`, `FileExplorer.tsx:141`). There is no login page or user model. FastAPI `/docs` is public.

**Per-user isolation: none.** **[code-read]**
- There is no concept of a user on the backend. Every repository cloned by anyone lives in the same `repositories/` directory and the same Qdrant collection.
- The only partitioning is the `repo_name` string, which the **client chooses**; anyone who knows or guesses a repo name can `/scan-repo` it (full source), `/search` it, `/ask` about it, or `/index-repo` it again (adding duplicates and spending Gemini quota).
- Omitting `repo_name` on `/ask` or `/search` searches **all** repositories.
- Admin operations (`/create-collection`, `/delete-collection`, `/collection-info`) are equally open.
- CORS (`allow_credentials=True`, explicit origin list) is **not** an access control: it only limits which browser origins can read responses; non-browser clients are unaffected. Whether the literal `"https://*.vercel.app"` entry matches anything is to be verified at runtime (Starlette treats `allow_origins` entries as exact strings).
- "Private" per-user data (repo list, chat history) exists only in each browser's `localStorage`; it is per-browser, not per-user, and is not protected server-side because it is not on the server.
- Clones are unauthenticated, so in practice only public GitHub repos can be indexed — unless the host has git credentials configured (not visible in repo; unverified).

---

## 5. What this step did not verify
- No runtime: Qdrant behaviour (missing collection, `vectors_count`), Gemini responses, Monaco language mapping, CORS wildcard behaviour, symlink handling in `os.walk`, git behaviour with odd URLs (`..`, query strings) — all **unverified**, to be exercised with isolated test collections and a mocked Gemini in later steps.
- `origin/feature-next-phase` was not traced; this document describes `main` only.

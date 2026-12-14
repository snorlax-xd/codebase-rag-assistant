# 07 — Functional test pass (every page, control and endpoint)

Date: 2026-12-13 · Branch: `fix/localhost-only` (fix batch 1 applied, not pushed) · Stack: `audit/local/start-all.ps1` (Qdrant 1.20.3, backend, `next dev`, all on 127.0.0.1) · Browser: Claude desktop built-in browser at `http://localhost:3000`, 1024×768, plus 375×812 for mobile.

**Key:** the backend ran with the **dummy key** (`dummy-not-a-real-key`). No real Gemini key was used, so every Gemini call failed with `400 API key not valid`. This pass therefore tests the UI, the API wiring and the failure paths. The success path of indexing, search and chat is **not** tested (see §13).

**No GitHub download:** the clone flow was exercised only with URLs the backend rejects. To test scan, explorer and graph, a 6-file fixture repo was written to `backend/repositories/demo-local/` (git-ignored) and deleted afterwards.

**Nothing destructive:** `/delete-collection` and `/create-collection` were not called. The live Qdrant still has no collections, as before.

New issues: **CM-081 … CM-099** in `ISSUES.md`. Existing issues re-confirmed live: CM-013, CM-023, CM-025, CM-027, CM-029, CM-043, CM-044, CM-045, CM-056.

## 1. Method

1. Read every page and component under `frontend/codemind-ai/src` and listed each control, the API call behind it, and each hard-coded value.
2. Clicked or typed into each control in the running app. After each action I checked the DOM, `localStorage`, the network entries (`performance.getEntriesByType`) and the backend access log.
3. Called each backend route with `curl.exe`, sending `Origin: http://localhost:3000`, and recorded the status, latency, content type and CORS header.
4. Seeded `localStorage` with test repos: `Hello-World` (not cloned), `ghost-repo` (stuck in "indexing") and `demo-local` (the fixture). These keys were cleared at the end.

## 2. Control inventory and result

| # | Page / area | Control | Result | Issue |
|---|---|---|---|---|
| 1 | Topbar | Repo pill → dropdown | Opens and lists repos. With no repo it shows placeholder "main-repo" and "Files in main-repo". "Loading files..." never ends on error. | CM-090 |
| 2 | Topbar | Repo in dropdown | Switches the active repo. Other open pages follow via the event (Files explorer does not, see CM-088). | — |
| 3 | Topbar | File in dropdown | Pre-fills chat with "Explain main.py in demo-local" through a full page reload. Shows 8 files at most. | CM-090 |
| 4 | Topbar | Bell, settings icon | Do nothing. | CM-095 |
| 5 | Topbar | "Right Contextual Intelligence" (Chat) | Does nothing. The panel it suggests exists only at ≥1280 px. | CM-095, CM-092 |
| 6 | Topbar | RUN ANALYSIS (Architecture) | Does nothing (0 requests): `onRunAnalysis` is never passed. | CM-095 |
| 7 | Topbar | Avatar "JD" | Static. | CM-096 |
| 8 | Topbar | Menu (mobile) | Toggles an empty drawer, so there is no navigation below 1024 px. | CM-097 |
| 9 | Sidebar | 6 nav links | Work. | — |
| 10 | Sidebar | "Lead Developer / Pro Plan", Token Usage 650k/1M 65 % | Hard-coded. | CM-096 |
| 11 | Repositories | Add Repository (header, card, floating +) | All three open the modal. | — |
| 12 | Repositories | Modal: empty / "not a url" | Submit disabled when empty; invalid text gives "Please enter a valid GitHub or GitLab HTTPS URL." | — |
| 13 | Repositories | Modal: `https://gitlab.com/…` | Passes the frontend check, then the backend returns 400 → "Clone failed: Invalid GitHub repository URL". | CM-023, CM-087 |
| 14 | Repositories | Modal: `git@github.com:octocat/Hello-World.git` | Same 400 as GitLab. | CM-023, CM-087 |
| 15 | Repositories | Modal: Try Again / Close / ✕ / backdrop | Work. Try Again keeps the URL. | — |
| 16 | Repositories | Modal: Escape | Does not close (idle or error state). No dialog role, no focus trap. | CM-087 |
| 17 | Repositories | Search filter | Filters. With no match the grid is empty and shows no message. | CM-086 |
| 18 | Repositories | RE-INDEX on a never-cloned repo | `POST /index-repo` → 200; the card turns "Synced" with a new timestamp; nothing was indexed. | CM-013, CM-043, CM-086 |
| 19 | Repositories | RE-INDEX on an "indexing" repo | Disabled. With no remove action, the repo is stuck for good. | CM-086 |
| 20 | Repositories | Progress bar | Always 0 %. | CM-086 |
| 21 | Repositories | Card click | Opens `/architecture?repo=<name>`. | — |
| 22 | Repositories | Page load with stored repos | Hydration-mismatch error. | CM-094 |
| 23 | Architecture | Load with an un-cloned repo | 404 message shown, but "Scanning repository for signals..." stays; the banner overlaps the panels. | CM-098 |
| 24 | Architecture | Load with the fixture repo | Graph of 10 nodes / 8 edges. One import edge is wrong and one is missing. Metrics show 4 directories (incl. "root"). | CM-091 |
| 25 | Architecture | Repo switch (topbar) | **43 nested events and 43 parallel `/scan-repo` calls per switch.** | CM-082 |
| 26 | Architecture | `?repo=not-in-my-list` | Accepted, stored as the active repo, scanned. | CM-081 |
| 27 | Architecture | Rescan Repo | Rescans. | — |
| 28 | Architecture | Zoom controls / minimap | Controls overlap the Language Mix panel; the minimap is a white box. | CM-098 |
| 29 | Files | Explorer repo switcher | Changes the active repo; the explorer tree stays on the old repo. | CM-088 |
| 30 | Files | Explorer Refresh | Reloads the repo read at mount, not the current one. | CM-088 |
| 31 | Files | Explorer ⋮ | Does nothing. | CM-095 |
| 32 | Files | Click a file | Runs a semantic search for "main.py" (the file name), not an "open file". | CM-088 |
| 33 | Files | Search / Enter | Backend 500 → UI shows "Failed to fetch". Enter works even with no repo, while the button is disabled. | CM-083, CM-089 |
| 34 | Files | Clear ✕ | Works. | — |
| 35 | Files | Semantic Match / Latest Commit, Ask AI, result pills | Not reachable without results (dummy key). From the code: the first two have no handler; pills use duplicate keys. | CM-095, CM-089 |
| 36 | Files | Explore Architecture card | Links to `/architecture`. | — |
| 37 | Chat | Suggestion chips | Fill the input. | — |
| 38 | Chat | Send (Enter, button) | Empty or whitespace input is blocked. Sending → backend 500 → "Error: Failed to fetch" under a static "AI Reasoning … Generated contextual answer" panel. | CM-083, CM-092, CM-027 |
| 39 | Chat | TRACE, paperclip | Do nothing (no file input exists). | CM-095 |
| 40 | Chat | New Chat | Clears and starts a new session id. | — |
| 41 | Chat | Status bar | "Ready", "GEMINI-1.5-FLASH" are hard-coded; the backend model is `gemini-2.5-flash`. | CM-096 |
| 42 | Chat | Right panel (≥1280 px) | Summary, tech stack and top dirs come from the scan. "Primary languages" is in first-seen order. Says "not indexed yet" when the scan fails. | CM-092 |
| 43 | History | Session card | Reopens the chat and restores the repo of that session. | — |
| 44 | History | Delete | No confirm. The current session id is left dangling. | CM-093 |
| 45 | History | Refresh | Works. | — |
| 46 | History | Saved sessions | Failed exchanges are saved as sessions. | CM-092 |
| 47 | Settings | Every field + Save Changes | Nothing is saved (0 requests, `localStorage` unchanged, values reset on reload). | CM-056, CM-095 |
| 48 | `/` | Redirect | → `/chat` if repos are stored, else `/repositories`. Works. | — |
| 49 | `/does-not-exist` | 404 | Default Next.js page, no app shell. | CM-099 |

## 3. F1 — Shell (Topbar, Sidebar)

- The repo menu is the only place to switch repos on Chat, History and Settings. On mobile it is hidden (CM-097).
- To list 8 file names, the menu calls `/scan-repo`, which returns full contents and parse trees (CM-032).
- The menu shows "Loading files..." both while loading and after an error, so a failure is never shown (CM-090).
- Hard-coded identity and usage data: CM-096.

## 4. F2 — Repositories

- Repos exist only in `localStorage`. The backend has no list endpoint, so the page cannot show what is really cloned or indexed.
- The status lifecycle is invented by the client: "synced" means `/index-repo` answered 200 (CM-013).
- When `/index-repo` fails, the card is stuck in "indexing" with no way out (CM-086).
- The modal copy and the frontend URL check promise GitLab and SSH; the backend rejects both (CM-023, CM-087).

## 5. F3 — Files (semantic search + File Explorer)

- `FileExplorer` reads `codemind_active_repo` once, in a `useState` initializer. This causes both the stale repo after a switch (CM-088) and a hydration mismatch (CM-094).
- With the fixture repo, the tree nests correctly. Clicking a file searches its name.

## 6. F4 — API client and backend endpoints

All requests sent with `Origin: http://localhost:3000`. "ACAO" means the response carried an `Access-Control-Allow-Origin` header.

| Request | Status | Time | ACAO | Body / note |
|---|---|---|---|---|
| `GET /` | 200 | 43 ms | yes | static message (CM-045) |
| `GET /docs`, `/openapi.json` | 200 | ~50 ms | yes | served (CM-044) |
| `GET /health` | 404 | 46 ms | yes | no health route (CM-045) |
| `GET /scan-repo` | 422 | 62 ms | yes | array `detail` → "[object Object]" in the UI (CM-084) |
| `GET /scan-repo?repo_name=nope` | 404 | 60 ms | yes | "Repository is not cloned…" |
| `GET /scan-repo?repo_name=demo-local` | 200 | — | yes | 6 files; paths mix `/` and `\` (`repositories/demo-local\src\main.py`) |
| `GET /search?query=` | 422 | 48 ms | yes | |
| `GET /search?query=hello` | **500** | 1067 ms | **no** | `text/plain`; Gemini 400 → bare exception (CM-083, CM-039) |
| `GET /ask?query=hello` | **500** | 1401 ms | **no** | same (CM-083) |
| `POST /index-repo?repo_name=nope` | 200 | 59 ms | yes | "indexing_started" for a repo that does not exist (CM-043) |
| `POST /clone-repo?repo_url=https://gitlab.com/a/b` | 400 | 45 ms | yes | "Invalid GitHub repository URL" |
| `GET /clone-repo` | 405 | 54 ms | yes | |
| `GET /collection-info` | **500** | 2103 ms | **no** | collection `codebase_chunks` does not exist (CM-029, CM-025) |

- Every 500 is `text/plain` with no CORS header. The browser blocks the response, and the UI can only say "Failed to fetch" (CM-083).
- Even with readable bodies, `client.ts` would throw a JSON `SyntaxError` on the plain-text 400, 403 and 500 responses. It also turns a 422 array into "[object Object]" (CM-084).
- On this live Qdrant, nothing ever creates the collection. With a valid key, `/search` and `/ask` would still return 500 until someone calls `POST /create-collection`, and indexing would drop every chunk (CM-025).

## 7. F5 — Architecture

- **Event loop (CM-082).** `loadArchitecture()` dispatches `codemind-active-repo-change`. The page's own listener sees a name different from its stale `repoName` and calls `loadArchitecture()` again. One switch measured 43 events and 43 `/scan-repo` requests; the backend log shows 43, 44 and 89 calls for three switches. With a real repo, each call returns every file's content.
- **Untrusted `?repo=` (CM-081).** The URL parameter becomes the active repo with no check against the stored list. The app itself then sends the request, so the Origin check from fix batch 1 does not apply. Chained with CM-001 (traversal in `repo_name`), a link could make the user's browser list a directory outside `repositories/`. The traversal form was **not** exercised.
- **Graph accuracy (CM-091).** Fixture edges: `main.py → helpers.ts` (wrong: the Python file was linked to the TypeScript file of the same stem) and `index.ts → helpers.ts` (right). `test_main.py → main.py` is missing because `src.main` is not split on dots.
- **Layout (CM-098).** Controls overlap the Language Mix panel (controls x 275–301, panel x 284–508, overlapping y). Nodes sit under the overlay panels. The minimap is white.

## 8. F6 — Indexing with an invalid key

`POST /index-repo?repo_name=demo-local` returned 200. The background task logged `Skipping chunk from <file>: Gemini API Error 400` for all 7 chunks; `index_repository()` returns `indexed_chunks: 0, skipped_chunks: 7`, but nothing reads that value. The UI would show "Synced". The app never checks the key at startup or reports it as invalid (CM-085).

## 9. F7 — Chat

- Send → `GET /ask` → 500 → "Error: Failed to fetch".
- The error bubble still carries the hard-coded reasoning steps, including "Generated contextual answer" (CM-092, CM-027).
- The failed exchange is saved as a History session.
- The 45 s abort timer (CM-028) was not reached; the dummy key fails within about 1.4 s.
- The answer rendering (Monaco code blocks, score bars, "Last Retrieved Files") needs a successful answer and was not tested.

## 10. F8 — History

- Open, refresh and delete work.
- Deleting has no confirm or undo, and the current-session pointer is left dangling.
- Sessions are kept in `localStorage` with full transcripts (CM-041).

## 11. F9 — Settings

All controls are local React state only. Save sends nothing and writes nothing, and the values reset on reload (CM-056, CM-095). The model list offers GPT-4o, Claude and Llama; the backend only calls Gemini.

## 12. F10 / F11 — Layout and minor items

- **375×812:**
  - No navigation: the drawer's `Sidebar` is `hidden lg:flex`.
  - No repo switcher (`hidden md:flex`).
  - On Architecture, Notifications and Settings are off-screen.
  - No horizontal page overflow on any page.
- **1024×768:**
  - Files search input is 146 px.
  - Chat right panel hidden (needs `xl`).
- 404 page is the Next.js default. Every page has the same `<title>`.
- `POST /clone-repo` creates `repositories/` before validating the URL (CM-099).

## 13. Not tested, and why

| Area | Reason | How to test later |
|---|---|---|
| Real clone from GitHub | Downloads from the internet; needs your OK. | Add a tiny public repo through the UI. |
| Successful index / search / ask, answer rendering, Monaco, score bars, "Ask AI" from a result, result pills | Needs a real Gemini key and an existing collection. | Restart with `CM_REAL_KEY` (see `docs/RUN_LOCALLY.md`) after the collection exists (CM-025). |
| `/create-collection`, `/delete-collection` | Change or destroy the live Qdrant data. | In the test suite against the mocked client, or on a disposable Qdrant. |
| CM-081 traversal chain | Would read outside `repositories/`. | Regression test with the mocked stack (`tests/audit/security`). |
| 45 s chat timeout (CM-028) | Needs a slow backend. | Mock a slow `/ask`. |

## 14. Clean-up done

- Deleted the fixture `backend/repositories/demo-local/`. The `repositories/` folder itself was created by the backend (CM-099) and is git-ignored.
- Cleared the `codemind_*` keys from the browser pane's `localStorage`.
- Viewport reset to desktop.
- The local stack is still running.

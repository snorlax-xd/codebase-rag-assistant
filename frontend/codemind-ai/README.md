# CodeMind AI - frontend

Next.js 16 (App Router) + React 19 + TypeScript (strict). Part of CodeMind AI; start with the
[top-level README](../../README.md) and [docs/RUN_LOCALLY.md](../../docs/RUN_LOCALLY.md).

## Commands (from this folder)

```powershell
npm ci
```
```powershell
npm run dev
```
```powershell
npm test
```
```powershell
npm run lint
```
```powershell
npm run build
```

`npm run dev` serves http://localhost:3000 and expects the backend on http://localhost:8000.
Usually you start both with `audit\local\start-all.ps1` from the repository root instead.
`npm test` runs the Node test runner on `tests/*.test.mjs` (pure modules in `src/lib`).

## Configuration

One variable, read only in `src/lib/config.ts`: `NEXT_PUBLIC_API_URL` (default
`http://localhost:8000`). Next.js builds it into the bundle, so restart `npm run dev` or
rebuild after changing it. Template: `.env.example` (copy to the git-ignored `.env.local`).

## Layout

- `src/app/` - pages: `chat`, `repositories`, `architecture`, `semantic-search` (Files), `history`, `settings`, `not-found`; each folder's `layout.tsx` sets the page title.
- `src/components/layout/` - app shell: `AppShell`, `Sidebar` (backend status), `Topbar`, `FileExplorer`.
- `src/components/features/` - `CodeEditor` (Monaco, bundled locally), `ArchitectureFlow` (React Flow).
- `src/lib/` - `api/client.ts` (every backend call), `config.ts`, `sources.ts`, `importGraph.ts`, `chatHistory.ts`, `preferences.ts`, `health.ts` / `useHealth.ts`, `repoId.ts`, `indexing.ts`, `fileTree.ts`, `repoSummary.ts`.
- `tests/` - one `*.test.mjs` per module in `src/lib`.

`next dev` writes an `AGENTS.md` here on every start; it is git-ignored.

# Frontend Architecture (`frontend/`)

- **Stack:** React 18, TypeScript, Vite 6, Tailwind CSS 3, React Router v6, Lucide React.
- **API Integration:** Typed REST client in `src/api/client.ts` proxied to FastAPI (`/api/v1/*` → `http://127.0.0.1:8000`) with `ApiError` handling.
- **Design Principle:** Zero business logic, ranking math, or confidence calculation in React; all scores, provisional flags, confidence tiers, and exports come directly from FastAPI.
- **Routes:**
  - `/` — `DiscoveryWorkspacePage` (phrase input, Demo / Manual Import / Authorised selector, recent runs)
  - `/runs/:runId/progress` — `RunProgressPage` (8-step pipeline stepper, polling with cleanup, retry & AI trigger)
  - `/runs/:runId/posts` — `DiscoveredPostsPage` (5 posts, date sorting, `DEMO` disclosure)
  - `/results` & `/runs/:runId/results` — `ResultsDashboardPage` (Supported / Provisional / Insufficient Evidence tables, filters, sorting, CSV/JSON export, `ProfileDetailDrawer`)
  - `/history` — `SearchHistoryPage` (paginated runs, retry, delete with confirmation)
  - `/imports` — `ImportsPage` (CSV/JSON upload with provenance attestation)
  - `/diagnostics` — `DiagnosticsPage` (live `/api/v1/diagnostics` status)

# EDXSO School Influencer Discovery Tool — Dashboard Output Remediation Report

**Date:** 2026-12-26  
**Target Run Verified:** `f10a8a43-e735-4c33-929f-00c2fd3a7e10` (and `9bdb3ab1-18e3-4a34-9196-01a5e93d153c`)  
**Live Endpoints:** Frontend `http://127.0.0.1:5173/`, Backend `http://127.0.0.1:8000/`

---

## 1. Root-Cause Findings (Phase 1–2)

Backend inspection confirmed that real MiniLM (`sentence-transformers/all-MiniLM-L6-v2`) and Qwen3 (`qwen3:4b-instruct-2507-q4_K_M`) results were already persisted in SQLite for run `f10a8a43-e735-4c33-929f-00c2fd3a7e10` (`5` posts, `7` deduplicated people: `2` sufficiently supported, `3` provisional, `2` insufficient evidence).

Tracing `Database -> Backend API -> Frontend API Client -> React State -> UI` identified the following frontend integration and UX issues:

1. **No loading state & premature empty-state flash (`ResultsDashboardPage.tsx`):** Navigating to `/results` rendered `"No ranked search runs found."` while `api.listRuns(20, 0)` was still in flight, and `.catch(() => {})` silently swallowed list errors.
2. **No run selector or browser-refresh persistence from `/results`:** Evaluators could not switch between completed runs (`9bdb3ab1...` vs `f10a8a43...`) directly from the dashboard, nor copy the Run ID.
3. **Polling infinite loop (`RunProgressPage.tsx`):** `useEffect` depended on `[fetchRun, run]`, causing `setRun(detail)` to re-trigger `fetchRun()` on every render.
4. **Missing HR/evaluator-facing summary & traceability:** The dashboard lacked the 6 key metrics cards (Posts Analyzed, Unique People, Enriched Profiles, Supported, Provisional, Insufficient), an HR-friendly explanation of the 6-criterion rubric / coverage / confidence / `NULL` score semantics, human-readable indicator/status labels, and an inline Source Posts overview.
5. **Export handler mismatch (`ResultsDashboardPage.tsx`):** `api.downloadExport` already downloads the blob and returns `filename: string`, whereas `ResultsDashboardPage.tsx` attempted to destructure `{ blob, filename }` (caught by `tsc -b`).

---

## 2. Implemented Fixes (Phase 3–4)

- **[ResultsDashboardPage.tsx](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/frontend/src/pages/ResultsDashboardPage.tsx):**
  - Added explicit `loadingRuns` and `loadingResults` states and surfaced API errors with a direct `"Open Run Progress"` fallback CTA.
  - Added a **Select Search Run** dropdown that navigates to `/runs/:runId/results` so browser refreshes preserve the selected run.
  - Added a **Search Summary** header with phrase, status badge, acquisition mode, provenance badge, rubric badge, copyable Run ID, completion timestamp, and active embedding/LLM model identifiers.
  - Added **6 Key Metrics** cards: `Posts Analyzed`, `Unique People`, `Enriched Profiles`, `Supported (>=50% Cov)`, `Provisional (<50%)`, and `Insufficient Evidence`.
  - Added a collapsible **How Ranking, Evidence Coverage, and Confidence Work** guide explaining the 6-criterion weights, `NOT_ASSESSABLE` vs `0`, `Evidence Coverage` vs `Operational Confidence`, and `NULL` for insufficient evidence.
  - Replaced raw indicator/status keys in the table with readable labels (`Leadership`, `Consulting`, `Decision-Makers`, `Sufficiently Assessed`, etc.) and tightened column widths so all columns fit cleanly on desktop.
  - Added a **Source Posts Analyzed** section listing each post's author, reference, snippet, and commenter count.
  - Fixed `handleExport` to await `api.downloadExport(activeRunId, format)` directly.
- **[RunProgressPage.tsx](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/frontend/src/pages/RunProgressPage.tsx):** Replaced `[fetchRun, run]` effect dependency with a `statusRef` so polling only runs during `queued`/`running` states without infinite re-fetches.
- **[SearchHistoryPage.tsx](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/frontend/src/pages/SearchHistoryPage.tsx):** Updated completed-run action button label to `"View Results"`.

---

## 3. Verification Results (Real Data & Regressions)

- **Live UI Verification (Playwright against live `127.0.0.1:5173` + `127.0.0.1:8000` with real persisted run `f10a8a43-e735-4c33-929f-00c2fd3a7e10`):**
  - Desktop `1280x800`: `7` rows rendered (`2` Supported, `3` Provisional, `2` Insufficient Evidence); Run Selector switched cleanly to `f10a8a43-e735-4c33-929f-00c2fd3a7e10` and persisted across `page.reload()`.
  - Profile Drawers: Opened and verified 6-criterion breakdowns, evidence claims, and associated posts.
  - Filters & Sorting: Name/role filter (`"Sanjay"` -> `1` row) and A–Z sort verified.
  - Exports: CSV (`edxso_run_f10a8a43-e735-4c.csv`, `8` lines) and JSON (`edxso_run_f10a8a43-e735-4c.json`) downloaded cleanly.
  - Search History Round-Trip: `/history` -> `View Results` navigated to `/runs/9bdb3ab1-18e3-4a34-9196-01a5e93d153c/results`.
  - Mobile `390x844`: `7` rows rendered cleanly with `0` console errors, `0` page errors, and `0` API `>=400` failures.
  - QA Screenshots saved to `frontend/test-results/` (ignored by `.gitignore`).
- **Backend Tests (`backend\.venv-ai\Scripts\python.exe -m pytest -q`):** `85 passed, 3 skipped` (the 3 skipped tests are gated by `EDXSO_RUN_REAL_AI_TESTS`).
- **Frontend Build (`npm run build`):** `tsc -b && vite build` passed (`dist/assets/index-BW9rSHZi.js 251.24 kB`).
- **Playwright E2E (`npx playwright test --reporter=list`):** `2 passed (12.9s)` (using isolated `e2e_test.db` + `EDXSO_E2E_TEST_AI_DOUBLES=true`).

---

## 4. Git & Compliance Check

- Existing staged release area (`148` staged files) was preserved; no commits or pushes were made.
- Synthetic demonstration records remain explicitly labelled `SYNTHETIC` with operational confidence `N/A`; `USER_ATTESTED` records remain disclosed as `SOURCE_GROUNDED` rather than independently verified; `INSUFFICIENT_EVIDENCE` profiles retain `relevance_score = NULL`.

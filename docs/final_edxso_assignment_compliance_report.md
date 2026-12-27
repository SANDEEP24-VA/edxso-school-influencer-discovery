# EDXSO School Influencer Discovery Tool — Final Independent Assignment Compliance Report

**Audit Date:** 2026-12-27  
**Evaluator Role:** Independent Technical Evaluator (Audit-Only; no code, configuration, database, or Git staging modifications performed)  
**Final Verdict:** **SUBSTANTIALLY COMPLIANT WITH LIMITATIONS**

---

## 1. Executive Summary

The **EDXSO School Influencer Discovery Tool** is a well-engineered, compliance-first full-stack application (`React + TypeScript + Vite + Tailwind CSS` frontend; `FastAPI + SQLAlchemy 2.0 + SQLite WAL` backend; `all-MiniLM-L6-v2` + `Ollama qwen3:4b-instruct-2507-q4_K_M` AI pipeline). All core software engineering layers—phrase input, provider abstraction, identity resolution, profile enrichment, real local AI inference, evidence validation, 6-criterion explainable ranking, formula-safe CSV/JSON exports, and the HR-facing dashboard—are implemented and operationally verified on persisted run `f10a8a43-e735-4c33-929f-00c2fd3a7e10`.

However, **original assignment compliance is constrained by three external/submission gaps**:
1. **Live LinkedIn automated post discovery and commenter extraction** are **BLOCKED BY EXTERNAL AUTHORISATION** (`AuthorisedProvider` is disabled/fail-closed because no official LinkedIn or licensed partner API credentials are provisioned, and scraping/auth bypass is prohibited).
2. **Real-world benchmark accuracy** is **NOT VERIFIABLE** yet (two Kaggle datasets were audited and rejected for insufficient K12 coverage and unverified rights; the permissioned intake and blinded evaluation infrastructure is built, but `80–100` real human-labelled profiles have not yet been curated).
3. **Submission deliverables** are incomplete locally: the Git repository has `150` staged files on `main` with `0` commits and no GitHub remote pushed, no public live URL is deployed, and no 5–10 minute demonstration video (`.mp4`/`.webm`) has been recorded.

---

## 2. Original Assignment Requirements

1. **Search phrase input** (primary test phrase: `"K12 B2B Sales"`).
2. **Discover five recent relevant LinkedIn posts** matching the phrase.
3. **Extract commenters** from the discovered posts.
4. **Deduplicate people** commenting across multiple posts while preserving post-to-commenter links.
5. **Analyse professional information** (name, role, organisation, location, experience, school leadership, consultants/advisors, directors/owners, trustees, education entrepreneurs, multi-school professionals, decision-maker relationships).
6. **AI-based relevance ranking** (embeddings/LLM rather than exact keyword matching alone).
7. **Explainable ranking** traceable to profile fields, evidence, indicators, posts, and coverage/missing data.
8. **CSV and JSON exports** (one row per deduplicated person, post traceability, formula-safe CSV).
9. **Working application** end-to-end.
10. **Deliverables** (working MVP / live URL, GitHub repository, 5–10 min demo video, technical note).

---

## 3. Requirement-by-Requirement Compliance Scorecard

| Req | Original Requirement | Status | Actual Implementation & Evidence | Test / Execution Evidence | Remaining Limitation | Exact Action for Full Compliance |
|---|---|---|---|---|---|---|
| **1** | Search phrase input (`"K12 B2B Sales"`) | **FULLY MET** | `POST /api/v1/runs`, `DiscoveryWorkspacePage.tsx`, CLI `edxso run` | Live run `f10a8a43-e735-4c33-929f-00c2fd3a7e10` + `test_m1_runs.py` | None | None |
| **2** | Discover 5 recent relevant LinkedIn posts | **BLOCKED BY EXTERNAL AUTHORISATION** | `ManualImportProvider`, `DemoProvider` (`data/demo/k12_b2b_sales.json`), fail-closed `AuthorisedProvider` (`authorised_provider.py:12-41`) | Live diagnostics confirm `Authorised Provider: DISABLED`; demo run has 5 synthetic posts | Automated live LinkedIn discovery is unavailable without licensed API credentials | Provision an authorised LinkedIn/partner API and implement `AuthorisedProvider.discover_posts` |
| **3** | Extract commenters from posts | **BLOCKED BY EXTERNAL AUTHORISATION** (Live) / **PARTIALLY MET** (Import/Demo) | `ManualImportProvider` + `DemoProvider` + `worker.py` | `f10a8a43` extracted commenters across 5 synthetic posts; `test_m2_worker_and_pipeline.py` | Works via manual CSV/JSON import and demo mode; automated live LinkedIn extraction is disabled | Implement `AuthorisedProvider.extract_commenters` with licensed credentials |
| **4** | Deduplicate people across posts | **FULLY MET** | `identity_resolution.py` (provider ID, canonical LinkedIn URL, demo ref; `UNIQUE(post_id, person_id)`) | `f10a8a43` deduplicated commenters into 7 unique `Person` records with preserved post links; `test_m2_identity_resolution.py` | Name-only ambiguity flags `identity_needs_review` without auto-merging (by design) | None |
| **5** | Analyse professional info & distinguish provenance | **FULLY MET** | `profile_enrichment.py`, `entities.py`, `ResultsDashboardPage.tsx`, `ProfileDetailDrawer.tsx` | Live `f10a8a43` + `test_m2_profile_enrichment.py`; distinguishes `VERIFIED`, `USER_ATTESTED`, `UNVERIFIED`, `SYNTHETIC`, and missing fields | Real-world profiles require manual import or authorised provider | None |
| **6** | AI-based relevance ranking (MiniLM + Qwen3) | **PARTIALLY MET** (Inference verified; real-world accuracy **NOT VERIFIABLE**) | `embedder.py` (`all-MiniLM-L6-v2`), `qwen_classifier.py` (`qwen3:4b-instruct-2507-q4_K_M`), `evidence_validation.py`, `ranking.py` (`rubric_v2.2`) | Live `f10a8a43` produced 2 Supported, 3 Provisional, 2 Insufficient (`NULL`); `benchmark_runner.py` + `102 passed, 3 skipped` | Real-world accuracy is unmeasured (`0` human-labelled real profiles in `data/eval/real/`) | Curate `80–100` permissioned profiles, complete dual annotation, and run `edxso eval compare` |
| **7** | Explainable ranking | **FULLY MET** | `ranking.py` (`explanation`, `criterion_assessments`, `evidence_coverage`), `evidence_validation.py`, `ProfileDetailDrawer.tsx` | Verified live on `f10a8a43` (`ResultsDashboardPage.tsx` + drawer + `test_m3_evidence_sufficiency_ranking_confidence.py`) | None | None |
| **8** | CSV & JSON exports | **FULLY MET** | `csv_exporter.py` (`sanitize_csv_cell` OWASP formula-injection protection), `json_exporter.py`, `GET /api/v1/runs/{id}/export/{csv,json}` | Live audit verified `CSV: 200 (8 lines)` and `JSON: 200` on `f10a8a43`; `test_m4_exports_and_formula_safety.py` | None | None |
| **9** | Working application end-to-end | **FULLY MET** (Local) | FastAPI (`127.0.0.1:8000`), React/Vite (`127.0.0.1:5173`), SQLite WAL, single-worker pipeline, real MiniLM + Ollama/Qwen3 | Live HTTP `200` verified during this audit on both backend and frontend + `f10a8a43` results | Localhost only; not deployed to a public URL | Deploy to hosting environment if a public URL is required |
| **10** | Deliverables (MVP, GitHub, 5–10m Video, Tech Note) | **PARTIALLY MET** | `docs/TECHNICAL_NOTE.md`, `README.md`, `backend/pyproject.toml`, `frontend/package.json` exist; local Git initialized on `main` (`150` staged files) | Verified via file checks and `git log -n 1` / `git remote -v` | `0` Git commits, no GitHub remote pushed, no public live URL, and **0 demo video files** (only `docs/demo_script.md`) | Commit and push to GitHub, record 5–10 min demo video, optionally deploy live URL |

---

## 4. Actual Code, Implementation, Test & Execution Evidence

- **Backend Live Verification (2026-12-27):** `GET http://127.0.0.1:8000/api/v1/diagnostics` returned `AVAILABLE` for `Python Runtime`, `API Server`, `SQLite Database`, `Sentence Transformers`, `Embedding Model`, `Ollama Service`, and `Configured LLM Model`, and `DISABLED` for `Authorised Provider`.
- **Persisted Real-AI Run (`f10a8a43-e735-4c33-929f-00c2fd3a7e10`):**
  - `status = completed`, `source_mode = demo`, `provenance_status = SYNTHETIC`.
  - `5` synthetic posts, `7` deduplicated people (`2` Supported, `3` Provisional, `2` Insufficient Evidence with `relevance_score = NULL`).
  - Models recorded in `ranking_version`: `sentence-transformers/all-MiniLM-L6-v2` + `qwen3:4b-instruct-2507-q4_K_M`, `rubric_v2.2`.
  - Exports verified live: `GET .../export/csv` returned `200` (`8` lines: header + 7 people); `GET .../export/json` returned `200` with `schema_version`, `run`, `data_source_disclosure`, `ranking_version`, `posts`, and `ranked_people`.
- **Frontend Live Verification (2026-12-27):** `http://127.0.0.1:5173/` returned `HTTP 200`.
- **Historical Test Suites (Reported in Prior Audit Steps; Not Re-run in This Read-Only Audit):**
  - Backend `pytest`: `102 passed, 3 skipped` (3 real-AI integration tests gated by `EDXSO_RUN_REAL_AI_TESTS`).
  - Frontend build & Playwright E2E (`EDXSO_E2E_TEST_AI_DOUBLES=true`): `tsc -b && vite build` passed; `2 passed`.

---

## 5. Live LinkedIn Discovery, AI/ML & Data-Access Assessment

- **Live LinkedIn Discovery Status:** **Disabled / Fail-Closed.** `AuthorisedProvider` raises `AuthorisedProviderNotConfiguredError`. No authentication bypass, CAPTCHA circumvention, rate-limit evasion, cookie reuse, or unauthorised scraping exists anywhere in the codebase.
- **AI/ML & Ranking Assessment:** Real local inference (`all-MiniLM-L6-v2` + `qwen3:4b-instruct-2507-q4_K_M`) is operational, evidence-grounded (`SOURCE_GROUNDED` vs `INDEPENDENTLY_VERIFIED`), prompt-injection hardened, and preserves `NULL` for `INSUFFICIENT_EVIDENCE` (`A = ∅`). However, **real-world ranking accuracy remains unverified** until `80–100` permissioned profiles are human-annotated and evaluated.
- **Data-Access & Privacy Assessment:** Synthetic records are explicitly tagged `SYNTHETIC` with `N/A` confidence; manual imports are tagged `USER_ATTESTED`; `.gitignore` excludes `.env`, `*.db*`, `data/eval/real/`, `packets/`, `submissions/`, `adjudications/`, `benchmarks/`, and `voluntary_submissions/`.

---

## 6. Three-Level Completion Evaluation

- **A. Engineering Implementation:** **~95%** — Full backend, SQLite WAL schema, single-worker pipeline, real MiniLM + Qwen3 inference, evidence validation, 6-criterion ranking, formula-safe CSV/JSON exports, HR-facing React dashboard, Typer CLI, and evaluation/intake/annotation/benchmark infrastructure are implemented.
- **B. Operational Functionality:** **~85%** — Live FastAPI + Vite + SQLite + MiniLM + Ollama/Qwen3 pipeline runs end-to-end locally with persisted run `f10a8a43-e735-4c33-929f-00c2fd3a7e10` and verified UI/exports; only live LinkedIn API ingestion and real-world human benchmark execution are absent.
- **C. Original Assignment Compliance:** **~65%** — Reduced from engineering completion because automated live LinkedIn discovery is blocked by external authorisation, real-world AI accuracy is unverified, GitHub commit/push has not been executed, no public live URL is deployed, and no 5–10 minute demo video exists yet.

---

## 7. Independent Technical Scoring (Out of 10)

*(Independent engineering assessment, not official EDXSO marks.)*

| Dimension | Score (/10) | Justification |
|---|---:|---|
| Search phrase handling | **9.5** | Trimmed non-empty validation, length bounds, API/UI/CLI parity verified. |
| LinkedIn post discovery | **4.0** | Clean provider abstraction + manual/demo modes, but live automated LinkedIn discovery is blocked/disabled. |
| Commenter extraction | **5.5** | Complete pipeline extraction for imported/demo posts; live LinkedIn extraction disabled. |
| Identity resolution & deduplication | **9.5** | Multi-key resolution (provider ID, canonical URL, demo ref), never name-only, `UNIQUE(post_id, person_id)`. |
| Professional profile analysis | **9.0** | Enriches and preserves missing fields (`NOT_ASSESSABLE` vs `0`) and strict provenance tiers. |
| AI/ML implementation | **8.5** | Real MiniLM + Qwen3 verified locally with injection hardening; real-world benchmark accuracy not yet measured. |
| Ranking explainability | **9.5** | 6-criterion breakdown, verbatim evidence spans, coverage vs confidence, `NULL` on empty $A$. |
| CSV/JSON exports | **9.5** | Deduplicated rows, post traceability, OWASP formula-injection sanitization verified live. |
| Frontend user experience | **9.0** | Clean HR-facing dashboard, 6 metric cards, run selector, drawers, mobile-responsive. |
| Backend engineering | **9.5** | Modular FastAPI/SQLAlchemy 2.0/WAL/single-worker architecture with clean error handling. |
| Security & responsible data access | **9.5** | Strict no-scraping compliance, SSRF URL checks, PII minimization, `.gitignore` protections. |
| Reproducibility | **9.0** | Pinning, `.env.example`, `edxso doctor`, `RankingVersion` persistence. |
| Documentation | **9.5** | Thorough architecture, technical note, user/deployment/protocol/audit docs. |
| Submission deliverables | **4.5** | Local MVP & Technical Note ready, but 0 Git commits/no remote push, no public URL, and no demo video. |

---

## 8. Remaining Blockers & Exact Minimum Actions for Full Compliance

1. **GitHub Repository Deliverable:** Make the initial Git commit from the staged files and push to a GitHub repository (`git commit` + `git remote add origin` + `git push`).
2. **Demonstration Video Deliverable:** Record a 5–10 minute walkthrough video following [demo_script.md](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/docs/demo_script.md).
3. **Live URL (Optional/If Required):** Deploy the MVP or clearly document local-only reproducibility in the submission.
4. **Live LinkedIn Discovery & Real-World Benchmark (External/Data Blockers):** Provision an authorised LinkedIn/partner API for `AuthorisedProvider`, and curate `80–100` permissioned profiles through `edxso eval validate-intake` -> `prepare-packets` -> `adjudicate` -> `compare` to establish real-world ranking accuracy.

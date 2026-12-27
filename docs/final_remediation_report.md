# Final Remediation Report

**Date:** 2026-12-26  
**Audit Baseline:** `docs/final_production_readiness_audit.md`

## Remediations Implemented
1. **F-01 (P1) — Process-Level Embedding Model Cache (`backend/app/ml/embedder.py`):** Added thread-safe `_MODEL_CACHE` keyed by `model_id`, reducing subsequent `SentenceTransformerBackend.encode()` calls from `9038.7 ms` (cold load) to `5.8 ms` (warm cached).
2. **F-02 (P1) — Retention-Expiry Governance Sweep (`backend/app/services/governance.py`, `backend/app/main.py`):** Implemented `purge_expired_records()` executed on FastAPI lifespan startup to delete expired `CommentEvent`, non-running `SearchRun`, and unreferenced `ImportBatch` rows, verified by `backend/tests/unit/test_governance_and_cache.py`.
3. **F-03 (P1) — Idempotent Additive SQLite Column Upgrade (`backend/app/db/init_db.py`):** Added `PRAGMA table_info` + `ALTER TABLE ADD COLUMN` checks for `evidence_claim` (`claim_trust_level`, `provenance_status`, `requires_review`) so pre-existing SQLite `.db` files upgrade cleanly.
4. **F-04 (P1) — Global Structured 500 Exception Handler (`backend/app/main.py`):** Added global handler returning `{ "detail": { "error_code": "INTERNAL_SERVER_ERROR", "message": "..." } }` without exposing stack traces.
5. **F-05 (P2) — Frontend Progress & Disclosure Polish (`RunProgressPage.tsx`, `ResultsDashboardPage.tsx`):** Highlighted step 6 (`AI Analysis`) as the active next step when `READY_FOR_ANALYSIS`, and added top-level `SYNTHETIC` / `USER-SUPPLIED` disclosure banners on the Results dashboard.
6. **F-06 (P2) — Authorised Provider Integration Contract (`docs/authorised_provider_contract.md`):** Documented activation gates, pagination, rate-limit mapping, and provenance requirements for future licensed providers.

# Final Production-Readiness Audit

**Date:** 2026-12-26  
**Scope:** End-to-end inspection of backend, frontend, database, AI/ML, exports, security, and documentation against `EDXSO_ARCHITECTURE_v2.2.md` and the original EDXSO assignment PDF.

---

## Findings Summary

| ID | Severity | Area | Problem & Evidence | Impact | Safe to Fix Now? |
| :-: | :-: | :--- | :--- | :--- | :--- |
| **F-01** | **P1** | AI Performance (`embedder.py`) | `SentenceTransformerBackend._load()` instantiates a fresh `SentenceTransformer` per `FieldAwareSemanticEmbedder` call (~8.4s reload per `/analyze` or `/rank`). | Unnecessary ~8.4s latency and repeated disk/RAM churn on every analysis or re-rank. | **Yes** — thread-safe process-level model cache keyed by `model_id`. |
| **F-02** | **P1** | Data Governance (`main.py`, `db/`) | `SearchRun.retention_expires_at`, `ImportBatch.retention_expires_at`, and `CommentEvent.retention_expires_at` are persisted, but no startup purge deletes expired rows. | Expired PII/run records would remain in SQLite past their configured TTL. | **Yes** — add `purge_expired_records()` in `governance.py` invoked on lifespan startup. |
| **F-03** | **P1** | DB Schema Evolution (`init_db.py`) | `Base.metadata.create_all` does not add new columns (such as `evidence_claim.claim_trust_level`) to pre-existing SQLite `.db` files. | Upgrading an existing local `.db` causes `OperationalError: no such column`. | **Yes** — add idempotent additive column migration check in `init_db.py`. |
| **F-04** | **P1** | API Error Envelope (`main.py`) | Unhandled 500 exceptions return FastAPI plain-text `"Internal Server Error"` rather than `{error_code, message}`. | Inconsistent error parsing in frontend/CLI clients. | **Yes** — add global exception handler returning structured JSON without stack traces. |
| **F-05** | **P2** | Frontend UX (`RunProgressPage.tsx`, `ResultsDashboardPage.tsx`) | `READY_FOR_ANALYSIS` highlights step 5 instead of step 6 (`AI Analysis`) as next; `ResultsDashboardPage` can surface a clearer top-level `SYNTHETIC` / `USER_ATTESTED` banner. | Minor UX ambiguity during demo and review. | **Yes** — refine stepper logic and disclosure banner. |
| **F-06** | **P2** | Provider Docs (`providers/authorised_provider.py`) | Future licensed provider integration requirements (pagination, rate limits, error mapping, provenance) are only briefly noted. | Slows future partner onboarding. | **Yes** — document in `docs/authorised_provider_contract.md`. |
| **F-07** | **P2** | External Data & Eval (`data/eval/`) | No authorised live LinkedIn discovery provider is configured; `data/eval/` awaits human-labelled real-world profiles. | Live automated discovery and real-world benchmark accuracy cannot be claimed. | **No (External)** — requires partner authorization & human annotation. |
| **F-08** | **P3** | Network Boundary (`main.py`) | Local single-user MVP has no user auth or rate limiting. | Safe for `127.0.0.1` local use; unsafe if exposed publicly without reverse-proxy auth/TLS. | **Documented** in `docs/deployment_guide.md` & `README.md`. |

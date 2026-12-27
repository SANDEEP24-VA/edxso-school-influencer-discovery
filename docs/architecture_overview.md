# EDXSO School Influencer Discovery Tool — Architecture Overview

This document summarizes the implemented architecture of the EDXSO School Influencer Discovery Tool (`Architecture v2.2`, `rubric_v2.2`).

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript + Vite UI"] --> API["FastAPI REST API (/api/v1)"]
    CLI["Typer CLI (edxso)"] --> API
    CLI --> EVAL["Evaluation, Annotation & Benchmark Suite"]

    subgraph Ingestion["Provider-Independent Ingestion"]
        MAN["ManualImportProvider (USER_ATTESTED)"]
        DEMO["DemoProvider (SYNTHETIC)"]
        AUTH["AuthorisedProvider (DISABLED / Fail-Closed)"]
    end

    API --> Ingestion
    API --> DB[("SQLite (WAL Mode)")]
    WORKER["Single-Worker Background Pipeline"] <--> DB
    WORKER --> ID["Identity Resolution & Profile Enrichment"]

    subgraph AI["Local AI & Explainable Ranking Pipeline"]
        MINILM["Field-Aware MiniLM (all-MiniLM-L6-v2)"]
        QWEN["Local Ollama Qwen3 (qwen3:4b-instruct-2507-q4_K_M)"]
        EVID["Verbatim & Adversarial Evidence Validation"]
        RANK["6-Criterion Deterministic Ranking Engine"]
    end

    WORKER --> AI
    API --> EXP["Formula-Safe CSV & Schema 2.2 JSON Exporters"]
    DB --> EXP
```

---

## 2. Component Responsibilities

| Layer | Module(s) | Responsibility |
|---|---|---|
| **Frontend Dashboard** | `frontend/src/pages/*`, `ProfileDetailDrawer.tsx` | Discovery Workspace, Run Progress, Ranked Results Dashboard (Supported / Provisional / Insufficient), Data Imports, Search History, System Diagnostics. |
| **REST API & CLI** | `backend/app/api/routes/*`, `backend/app/cli.py` | Validated `/api/v1` endpoints for imports, runs, analysis, ranking, results, exports, diagnostics, and `edxso` / `edxso eval` CLI commands. |
| **Provider Abstraction** | `backend/app/providers/*` | `ManualImportProvider` (validated CSV/JSON), `DemoProvider` (`data/demo/k12_b2b_sales.json`), and fail-closed `AuthorisedProvider` (`DISABLED` without licensed credentials). |
| **Identity & Enrichment** | `identity_resolution.py`, `profile_enrichment.py`, `url_validator.py` | Deduplicates people per `SearchRun` via `provider_person_id`, canonicalized LinkedIn URL, or `demo_reference` (never by name alone); enforces `UNIQUE(post_id, person_id)`; preserves missing fields. |
| **Persistence & Worker** | `models/entities.py`, `worker.py`, `governance.py` | Single-worker SQLite WAL execution with heartbeats, retryable failure handling, and configurable retention cleanup. |
| **AI/ML & Ranking** | `embedder.py`, `qwen_classifier.py`, `evidence_validation.py`, `ranking.py`, `confidence.py` | Field-aware MiniLM pooling, Qwen3 untrusted-data extraction, verbatim span/negation/injection checks, 6-criterion weighted scoring (`rubric_v2.2`), and categorical Operational Confidence (`N/A`, `LOW`, `MODERATE`, `HIGH`). |
| **Exports** | `csv_exporter.py`, `json_exporter.py` | One-row-per-person CSV with OWASP formula-injection sanitization and structured JSON (`schema_version: 2.2`). |
| **Evaluation & Intake** | `evaluation.py`, `annotation_workflow.py`, `benchmark_runner.py`, `intake_validation.py` | Query-scoped `Precision@5` / `NDCG@10`, Union-Find leakage-free splitting, AI-blinded dual annotation, adjudication, 3-model benchmark runner, and permissioned intake validation. |

---

## 3. End-to-End Data & AI Pipeline

1. **Ingestion (`POST /api/v1/imports`, `POST /api/v1/runs`):** Validates phrase (`1–200` trimmed chars), source mode (`demo` or `manual_import`; `authorised` fails closed), and SSRF-safe LinkedIn HTTPS URLs.
2. **Deduplication & Enrichment:** Extracts up to 5 posts and their commenters, resolves unique `Person` records per `SearchRun`, preserves `PostCommenter` links, and populates available fields without fabrication.
3. **Field-Aware MiniLM Embeddings:** Encodes `current_role` (`0.30`), `headline` (`0.25`), `organisation` (`0.20`), `experience_summary` (`0.15`), and `school_evidence` (`0.10`), renormalising weights when fields are missing.
4. **Qwen3 Classification & Evidence Validation:** Wraps profile fields inside `<untrusted_profile_data>` tags, validates extracted claims verbatim against source fields, flags injection/negation anomalies, and distinguishes `SOURCE_GROUNDED` (`USER_ATTESTED`/`SYNTHETIC`) from `INDEPENDENTLY_VERIFIED`.
5. **Six-Criterion Explainable Ranking (`rubric_v2.2`):**
   - School leadership & ownership: `25%`
   - Multi-school consulting & advisory: `25%`
   - School decision-maker relationships: `15%`
   - Education entrepreneurship: `15%`
   - K12 B2B commercial relevance: `10%`
   - Semantic professional relevance: `10%`
   - Formula over assessable criteria $A$: $R = 100 \times \frac{\sum_{i \in A} W_i (R_i / 5)}{\sum_{i \in A} W_i}$; returns `relevance_score = NULL` (`INSUFFICIENT_EVIDENCE`) when $A = \emptyset$.

---

## 4. Database Schema Core Entities

- `SearchRun`, `DataSourceRecord`, `Post`, `Person`, `PostCommenter` (`UNIQUE(post_id, person_id)`), `ProfileAnalysis`, `EvidenceClaim`, `RankingVersion`, and `ImportBatch` (see [database_schema.md](database_schema.md)).

---

## 5. Current Architectural Limitations

1. **Live LinkedIn Discovery Disabled:** `AuthorisedProvider` is disabled pending official LinkedIn or licensed partner API credentials; scraping and auth/CAPTCHA bypass are strictly prohibited.
2. **Real-World Benchmark Pending:** Evaluation and annotation infrastructure is implemented, while `80–100` curated human-labelled profiles remain pending.
3. **Local Single-User Deployment:** Designed for local `127.0.0.1` execution with `--workers 1` for SQLite WAL; multi-user production hosting requires external auth, TLS, and rate limiting.

# EDXSO School Influencer Discovery Tool

An AI-powered professional discovery and explainable ranking system designed to identify potentially relevant K12 school-network outreach professionals using semantic embeddings, structured LLM analysis, and evidence-grounded ranking.

**Stack:** React · TypeScript · Vite · Tailwind CSS · FastAPI · SQLAlchemy 2.0 · SQLite (WAL) · Typer · Sentence Transformers (`all-MiniLM-L6-v2`) · Ollama (`qwen3`) · Pytest · Playwright

---

## Project Status Disclosure

> **Local AI-Powered MVP — Compliance-First Architecture**
> - **Supported Ingestion Modes:** Lawful **Manual Import** (`USER_ATTESTED` CSV/JSON) and clearly labelled **Synthetic Demonstration** mode (`SYNTHETIC`).
> - **Live LinkedIn Discovery:** **Disabled** (`AuthorisedProvider` fails closed; no LinkedIn scraping, auth/CAPTCHA bypass, or cookie reuse is implemented).
> - **Real AI Inference:** Verified locally with `sentence-transformers/all-MiniLM-L6-v2` and Ollama `qwen3:4b-instruct-2507-q4_K_M`.
> - **Real-World Benchmark:** **REAL-WORLD HUMAN-LABELLED BENCHMARK: PENDING** (evaluation, annotation, and intake infrastructure is complete; real benchmark curation is pending).
> - **Deployment Scope:** Designed for local `127.0.0.1` execution.

---

## Problem Statement

Identifying high-relevance K12 school-network decision-makers—such as school principals, trustees, owners, multi-school advisors, education entrepreneurs, and K12 B2B commercial leaders—is slow and error-prone when done manually.

- **Why keyword matching fails:** Simple keyword filters conflate classroom teachers or generic enterprise SaaS titles with multi-school decision-makers and ignore missing context.
- **Why explainability & evidence matter:** Outreach teams need to know *why* a candidate scored well, *which* source fields support each claim, and *when* profile data is simply too sparse (`INSUFFICIENT_EVIDENCE` / `NULL`) rather than fabricating qualifications.

---

## Key Features

- **Search Phrase Workflow:** Accepts trimmed non-empty search phrases (`1–200` characters, demonstrated with `"K12 B2B Sales"`).
- **Provider-Independent Ingestion:** Clean `DataProvider` abstraction separating `ManualImportProvider`, `DemoProvider`, and disabled `AuthorisedProvider` from AI and ranking logic.
- **Manual CSV/JSON Imports:** Strict schema, size (`5 MB`), and SSRF-safe LinkedIn HTTPS URL validation with explicit provenance metadata.
- **Identity Resolution & Deduplication:** Resolves commenters across posts within a `SearchRun` using `provider_person_id`, canonicalized profile URL, or `demo_reference` (never by name alone), preserving `UNIQUE(post_id, person_id)`.
- **Profile Enrichment:** Populates available professional fields while explicitly tracking `profile_completeness` and `missing_fields` without fabrication.
- **Field-Aware MiniLM Embeddings:** Weighted multi-vector pooling across `current_role`, `headline`, `organisation`, `experience_summary`, and `school_evidence` with dynamic missing-field renormalisation.
- **Qwen3 Structured Classification & Evidence Validation:** Prompt-injection-hardened extraction with verbatim span checking, negation guards, and `SOURCE_GROUNDED` vs `INDEPENDENTLY_VERIFIED` provenance tracking.
- **Six-Criterion Explainable Ranking (`rubric_v2.2`):** Deterministic weighted scoring, explicit `NOT_ASSESSABLE` vs `SCORE_ZERO` distinction, `NULL` score when no criteria are assessable, `Evidence Coverage`, and categorical `Operational Confidence` (`N/A`, `LOW`, `MODERATE`, `HIGH`).
- **Persistent Background Worker:** Single-worker SQLite WAL pipeline with stage tracking, heartbeats, retryable failures, and retention cleanup.
- **Interactive Results Dashboard & Detail Drawers:** Displays Supported, Provisional, and Insufficient Evidence groups, 6 summary metrics, filters, sorting, and source-linked evidence inspection.
- **Formula-Safe CSV & Schema 2.2 JSON Exports:** One row per deduplicated person with linked post traceability and OWASP CSV formula-injection sanitization.
- **Evaluation, Annotation & Benchmark Suite:** `eval_pilot_v2` schema, AI-blinded dual-annotator packets, adjudication workflow, leakage-free Union-Find splitting, and 3-model benchmark runner.

---

## Application Screenshots

> *Note: The screenshots below were captured during the Playwright end-to-end verification of the synthetic `"K12 B2B Sales"` demonstration workflow (`SYNTHETIC` data).*

| Discovery Workspace | Pipeline Progress |
|---|---|
| ![Discovery Workspace](docs/screenshots/01_discovery_desktop.png) | ![Pipeline Progress](docs/screenshots/02_progress_desktop.png) |
| *Search phrase input, source mode selector, and synthetic disclosure.* | *8-stage pipeline stepper, heartbeat, and extraction completeness.* |

| Ranked Results Dashboard | Profile Intelligence Drawer |
|---|---|
| ![Ranked Results Dashboard](docs/screenshots/03_results_desktop.png) | ![Profile Detail Drawer](docs/screenshots/04_profile_drawer_desktop.png) |
| *6 key metrics, Supported / Provisional / Insufficient groups, and filters.* | *6-criterion breakdown, verbatim evidence claims, and linked posts.* |

| System Diagnostics | Mobile Discovery View |
|---|---|
| ![System Diagnostics](docs/screenshots/05_diagnostics_desktop.png) | ![Mobile Discovery View](docs/screenshots/06_discovery_mobile.png) |
| *Live runtime, database, AI dependency, and provider status checks.* | *Responsive mobile layout (`390x844`).* |

---

## Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons, React Router
- **Backend:** Python (`>=3.11`), FastAPI, SQLAlchemy 2.0, Pydantic v2, SQLite (WAL mode), Typer
- **AI/ML:** Sentence Transformers (`sentence-transformers/all-MiniLM-L6-v2`), Ollama (`qwen3:4b-instruct-2507-q4_K_M` / `qwen3:4b`)
- **Testing:** Pytest, Playwright

---

## Architecture Overview

See [docs/architecture_overview.md](docs/architecture_overview.md) for the complete architecture guide.

```mermaid
flowchart LR
    UI["React + TypeScript UI"] --> API["FastAPI REST API (/api/v1)"]
    CLI["Typer CLI (edxso)"] --> API

    subgraph Ingestion["Provider-Independent Ingestion"]
        MAN["ManualImportProvider (USER_ATTESTED)"]
        DEMO["DemoProvider (SYNTHETIC)"]
        AUTH["AuthorisedProvider (DISABLED)"]
    end

    API --> Ingestion
    API --> DB[("SQLite WAL")]
    WORKER["Single-Worker Pipeline"] <--> DB
    WORKER --> ID["Identity Resolution & Enrichment"]
    WORKER --> MINILM["MiniLM Embeddings"]
    WORKER --> QWEN["Ollama Qwen3 Classifier"]
    QWEN --> EVID["Evidence Validation"]
    MINILM --> RANK["6-Criterion Ranking Engine"]
    EVID --> RANK
    RANK --> DB
    DB --> EXP["Formula-Safe CSV & JSON Exporters"]
```

---

## AI/ML & Ranking Methodology

1. **MiniLM Semantic Embeddings (`all-MiniLM-L6-v2`):** Encodes `current_role` (`0.30`), `headline` (`0.25`), `organisation` (`0.20`), `experience_summary` (`0.15`), and `school_evidence` (`0.10`), renormalising weights over present fields and returning `INSUFFICIENT_EVIDENCE` when text is too sparse.
2. **Qwen3 Structured Classification:** Wraps untrusted profile fields inside `<untrusted_profile_data>` delimiters, extracts structured criterion support with verbatim evidence spans, and returns `NOT_ASSESSABLE` when evidence is insufficient.
3. **Six-Criterion Weighted Rubric (`rubric_v2.2`):**
   - School leadership and ownership: **25%**
   - Multi-school consulting and advisory: **25%**
   - School decision-maker relationships: **15%**
   - Education entrepreneurship: **15%**
   - K12 B2B commercial relevance: **10%**
   - Semantic professional relevance: **10%**
4. **Integrity Rules:**
   - **`NOT_ASSESSABLE` vs `SCORE_ZERO`:** Missing fields yield `NOT_ASSESSABLE` (excluded from the denominator), never `0`.
   - **Empty Assessment (`A = ∅`):** Returns `relevance_score = NULL`, `evidence_coverage = 0`, `assessment_status = INSUFFICIENT_EVIDENCE`.
   - **Provisional Threshold:** Profiles with `evidence_coverage < 50%` are separated as **Provisional**.
   - **Operational Confidence & Provenance:** Categorical (`N/A` for synthetic, `LOW`, `MODERATE`, `HIGH`—never a probability). User-supplied claims are tagged `SOURCE_GROUNDED`, not `INDEPENDENTLY_VERIFIED`.

---

## Data Workflow

1. **Manual Import (`USER_ATTESTED`):** Upload a validated CSV/JSON batch via `POST /api/v1/imports` with `original_source`, `authorization_basis`, and `permitted_use`, then launch a run referencing `import_id`.
2. **Synthetic Demo (`SYNTHETIC`):** Launch a demo run (`source_mode="demo"`) using the 5-post `"K12 B2B Sales"` fixture (`demo://` references).
3. **Processing:** The single-worker pipeline executes post discovery, commenter extraction, cross-post deduplication, profile enrichment, MiniLM + Qwen3 analysis, evidence validation, and ranking.
4. **Live LinkedIn Discovery:** Currently **disabled**; `AuthorisedProvider` raises `AuthorisedProviderNotConfiguredError` until licensed API credentials are configured.

---

## Installation & Quick Start (Windows)

### Prerequisites
- **Mandatory:** Python `3.11+` (verified on `3.14.4`), Node.js `20+` and npm
- **Optional (Required for live local AI inference):** [Ollama](https://ollama.com) with `qwen3:4b-instruct-2507-q4_K_M` (CPU execution is supported; GPU acceleration is optional)

### 1. Backend Setup
```powershell
copy .env.example backend\.env
python -m venv backend\.venv-ai
backend\.venv-ai\Scripts\python.exe -m pip install -e "backend[ml,dev]" --extra-index-url https://download.pytorch.org/whl/cpu
```
If using a local `qwen3:4b-instruct-2507-q4_K_M` model in Ollama, set `EDXSO_LLM_MODEL=qwen3:4b-instruct-2507-q4_K_M` in `backend\.env` and start Ollama:
```powershell
ollama serve
ollama pull qwen3:4b-instruct-2507-q4_K_M
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
```

### 3. Run the Application (Local `127.0.0.1` Only)
```powershell
# Terminal 1 — Backend (single worker required for SQLite WAL)
cd backend
.\.venv-ai\Scripts\python.exe -m uvicorn app.main:app --workers 1 --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```
- **Dashboard UI:** `http://127.0.0.1:5173/`
- **API Docs (Swagger):** `http://127.0.0.1:8000/docs`
- **CLI Diagnostics & Demo Run:**
  ```powershell
  cd backend
  .\.venv-ai\Scripts\python.exe -m app.cli doctor
  .\.venv-ai\Scripts\python.exe -m app.cli run --phrase "K12 B2B Sales" --source-mode demo
  ```

---

## Testing & Verification

| Suite | Command | Latest Recorded Evidence |
|---|---|---|
| **Backend Unit & Integration** | `cd backend; .\.venv-ai\Scripts\python.exe -m pytest -v` | `102 passed, 3 skipped` ([final_github_release_report.md](docs/final_github_release_report.md)) |
| **Real AI Runtime Integration** | `$env:EDXSO_RUN_REAL_AI_TESTS="1"; .\.venv-ai\Scripts\python.exe -m pytest tests/integration/test_real_ai_runtime.py -v` | Verified with real `all-MiniLM-L6-v2` + `qwen3:4b-instruct-2507-q4_K_M` ([real_ai_runtime_verification.md](docs/real_ai_runtime_verification.md)) |
| **Frontend Build** | `cd frontend; npm run build` | `tsc -b && vite build` passed ([dashboard_output_remediation_report.md](docs/dashboard_output_remediation_report.md)) |
| **Playwright E2E (Test Doubles)** | `cd frontend; npx playwright test --reporter=list` | `2 passed` using isolated `EDXSO_E2E_TEST_AI_DOUBLES=true` & `e2e_test.db` ([dashboard_output_remediation_report.md](docs/dashboard_output_remediation_report.md)) |

*Note: Synthetic E2E tests verify UI and pipeline behaviour using isolated test doubles and do not represent live LinkedIn discovery.*

---

## Evaluation Framework

**REAL-WORLD HUMAN-LABELLED BENCHMARK: PENDING**

The evaluation and governance infrastructure is implemented and unit-tested (`data/eval/`):
- **Annotation Schema (`eval_pilot_v2`):** Graded relevance (`0–3` plus `INSUFFICIENT_INFORMATION`) and 6 criterion labels (`SUPPORTED` with evidence refs, `NOT_SUPPORTED`, `NOT_ASSESSABLE`).
- **Blinded Dual Review & Adjudication:** `edxso eval prepare-packets` exports allowlisted AI-blinded packets for Reviewer A and Reviewer B; `edxso eval agreement` computes quadratic weighted Cohen's $\kappa$ and per-criterion nominal $\kappa$; `edxso eval adjudicate` preserves original submissions immutably.
- **Leakage-Free Splitting & 3-Model Runner:** Union-Find connected-component splitting (`20%` dev / `80%` held-out eval) and `edxso eval compare` comparing TF-IDF (dev-fit), MiniLM, and MiniLM + Qwen3 via `Precision@5` and `NDCG@10`.

---

## Security, Privacy & Limitations

- **Security Controls:** Strict SSRF URL validation, OWASP CSV formula-injection neutralization, `<untrusted_profile_data>` prompt-injection isolation, `.env` exclusion, and local-only `127.0.0.1` binding.
- **Privacy & Retention:** Minimal personal data retention, configurable expiry cleanup (`governance.py`), and `.gitignore` exclusions for `.env`, `*.db*`, and all real/submitted evaluation datasets.
- **Known Limitations:**
  1. Live automated LinkedIn discovery is **disabled** (`AuthorisedProvider` requires licensed credentials).
  2. Real-world human-labelled benchmark results are **pending**.
  3. Public multi-user deployment (auth, TLS, rate limiting) is not configured.
  4. Synthetic demonstration records are not real LinkedIn profiles.

---

## Roadmap

- Integrate an authorised LinkedIn or licensed partner data provider when credentials and reuse rights are provisioned.
- Curate `80–100` permissioned K12 + hard-negative profiles and complete blinded two-annotator labelling.
- Execute and publish comparative TF-IDF vs MiniLM vs MiniLM + Qwen3 benchmark results.
- Add authentication, TLS, and rate-limiting middleware if deployed beyond localhost.

---

## Documentation Navigation

- **Architecture & Design:** [Architecture Overview](docs/architecture_overview.md) · [Technical Note](docs/TECHNICAL_NOTE.md) · [Database Schema](docs/database_schema.md) · [Frontend Architecture](docs/frontend_architecture.md)
- **API & Usage:** [API Reference](docs/api_reference.md) · [User Guide](docs/user_guide.md) · [CLI Guide](docs/cli_guide.md) · [Demo Script](docs/demo_script.md)
- **AI & Ranking:** [AI Methodology](docs/ai_methodology.md) · [Embedding Methodology](docs/embedding_methodology.md) · [Ranking Methodology](docs/ranking_methodology.md) · [Evidence Validation](docs/evidence_validation.md) · [Operational Confidence](docs/operational_confidence.md)
- **Security & Governance:** [Security Audit Report](docs/security_audit_report.md) · [Privacy & Data Governance](docs/privacy_and_data_governance.md) · [Data Feasibility Decision](docs/data_feasibility_decision.md)
- **Evaluation & Benchmarking:** [Evaluation Protocol](docs/evaluation_protocol.md) · [Human Annotation Protocol](docs/human_annotation_protocol.md) · [Human Adjudication Protocol](docs/human_adjudication_protocol.md) · [Permissioned Collection Guide](docs/permissioned_benchmark_data_collection.md) · [Automated Benchmark Runner Report](docs/automated_benchmark_runner_report.md)

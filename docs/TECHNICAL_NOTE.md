# EDXSO School Influencer Discovery Tool — Technical Note

## 1. Problem Statement & Six-Stage Workflow
EDXSO needs to identify K12 school-ecosystem influencers starting from a search phrase (e.g., `"K12 B2B Sales"`) rather than a reference profile. The application executes six core stages:
1. **Phrase Input** (UI & Typer CLI, 1–200 chars trimmed)
2. **Post Discovery** (up to 5 recent posts)
3. **Commenter Extraction** (+ sub-stages: **Identity Resolution** & **Profile Enrichment**)
4. **AI Analysis** (Field-aware MiniLM + Qwen3 + Evidence Span Validation)
5. **Ranking** (6-criterion 0–5 rubric + Operational Confidence)
6. **Results & Export** (Dashboard, formula-safe CSV, schema v2.2 JSON)

## 2. System & Data Acquisition Architecture
- **Stack:** React + TypeScript + Vite + Tailwind CSS; Python + FastAPI + SQLAlchemy 2.0 + SQLite (WAL mode, `ThreadPoolExecutor(max_workers=1)`); Typer CLI.
- **Data Access Reality:** Official LinkedIn Posts and Comments APIs are permission-gated and do not provide unrestricted phrase-based discovery of arbitrary public posts or third-party post comments. Therefore, the MVP implements a provider-independent `DataProvider` interface with three modes:
  - **Manual Import Mode (`USER_ATTESTED`):** User-supplied CSV/JSON via `POST /api/v1/imports` with SSRF-safe HTTPS LinkedIn URL validation and zero server-side URL fetching.
  - **Clearly Labelled Demo Mode (`SYNTHETIC`):** Deterministic 5-post `"K12 B2B Sales"` fixture using reserved `demo://` references.
  - **Authorised Provider Mode (`VERIFIED`):** Disabled stub failing closed until licensed partner credentials & DPA are configured.

## 3. Identity Resolution, AI/ML & Ranking Mathematics
- **Deduplication:** Scoped per `SearchRun` using `provider_person_id` → canonical `profile_url` → `demo_reference`, enforced by `UNIQUE(post_id, person_id)`. Never merges by `full_name` alone.
- **Field-Aware Embeddings (`all-MiniLM-L6-v2`):** Encodes `current_role` (0.30), `headline` (0.25), `organisation` (0.20), `experience_summary` (0.15), and `school_evidence` (0.10) separately, renormalizes over present fields, L2-pools, clamps cosine similarities $S_k = \max(0, \cos(\mathbf{v}, \mathbf{p}_k))$, and computes $S_{\text{agg}} = 0.70 \max_k S_k + 0.30 \text{mean}(\text{top}_2)$.
- **Qwen3 Classification & Evidence Validation:** Untrusted fields are isolated inside `<untrusted_profile_data>` delimiters (`temperature=0`, JSON schema). Every claim must pass exact normalized substring verification against `Person` / `DataSourceRecord` or is rejected (`REJECTED_UNGROUNDED`).
- **6-Criterion Rubric & Scoring:** `leadership` (25%), `consulting` (25%), `relationships` (15%), `entrepreneurship` (15%), `commercial` (10%), `semantic` (10%). Missing data defaults to `NOT_ASSESSABLE` (not `0`). If $A = \emptyset$, `relevance_score = NULL` (`INSUFFICIENT_EVIDENCE`). Otherwise:
  $$R = 100 \times \frac{\sum_{i \in A} W_i (R_i / 5)}{\sum_{i \in A} W_i}, \qquad \text{Cov} = \frac{\sum_{i \in A} W_i}{100}$$
- **Operational Confidence:** Categorical (`N/A` for synthetic → `LOW` → `HIGH` → `MODERATE`), separate from $R$ and $\text{Cov}$, never a probability.

## 4. Data Privacy, Limitations & Setup
- **Privacy:** Minimized PII (no emails, phones, or default comment bodies), configurable retention TTLs, cascading `DELETE`, and OWASP CSV formula-injection neutralization.
- **Known Limitations:** No live automated LinkedIn search; `sentence-transformers` and `Ollama` (`qwen3:4b`) must be installed locally for live AI inference; evaluation dataset `data/eval/` awaits compliant human-labelled profiles.
- **Setup:** See [README.md](../README.md) and [docs/deployment_guide.md](deployment_guide.md).

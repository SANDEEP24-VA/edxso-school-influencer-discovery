# Milestone 3 Completion Report

**Project:** EDXSO School Influencer Discovery Tool  
**Milestone:** M3 — AI/ML Analysis, Evidence Validation, Sufficiency, Confidence, Ranking & Evaluation

## 1. Features Implemented
- **Persona Taxonomy (`backend/app/ml/taxonomy.py`):** Versioned `persona_taxonomy_v1` with 5 categories and 14 specific indicators.
- **Field-Aware Embeddings (`backend/app/ml/embedder.py`):** `all-MiniLM-L6-v2` (`field_weighted_v1`), weight renormalization, L2 pooling, persona similarity clamping/aggregation, and fixed MVP thresholds `[0.20, 0.32, 0.44, 0.56, 0.68]`.
- **Qwen3 Structured Classifier (`backend/app/ml/qwen_classifier.py`):** Ollama `/api/chat` client (`temperature=0`, JSON schema, `<untrusted_profile_data>` prompt-injection isolation, bounded retries).
- **Evidence Validation (`backend/app/services/evidence_validation.py`):** Exact substring & source-record verification (`VERIFIED`, `REJECTED_UNGROUNDED`, `CONFLICTING`, `NOT_AVAILABLE`).
- **Sufficiency, Ranking & Confidence (`backend/app/services/ranking.py`, `confidence.py`, `analysis_service.py`):** Minimum sufficiency rules, `R=NULL` / `INSUFFICIENT_EVIDENCE` empty case, anti-double-counting, deterministic confidence precedence, and `POST /runs/{id}/rank` + `GET /runs/{id}/results`.
- **Evaluation Harness (`backend/app/ml/evaluation.py`, `data/eval/`):** `Precision@5`, `NDCG@10`, `P/R/F1`, Weighted Cohen's $\kappa$, TF-IDF baseline, and group-aware dev/eval split.

## 2. Actual Test Results & Environment Note
- `python -m pytest -v`: **64 passed, 0 failed** in 3.03s (using deterministic fake embedding/LLM backends for offline CI reproducibility).
- **Environment Observation:** `sentence-transformers` is not installed in the current Python environment and Ollama is not running on `127.0.0.1:11434`. As designed, `/rank` returns `503 EMBEDDING_MODEL_UNAVAILABLE` rather than faking semantic scores, and `embedding_fallback` triggers cleanly when Ollama is unreachable. No evaluation benchmarks are claimed because `data/eval/` awaits compliant human-labelled profiles.

## 3. Deferred Work (Milestones 4–6)
- CLI workflow, formula-safe CSV & JSON exports, `DELETE /runs/{id}` governance endpoints, React dashboard, and Playwright E2E tests.

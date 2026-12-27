# EDXSO School Influencer Discovery Tool — Automated AI Benchmark Runner Report

**Date:** 2026-12-26  
**Final Status:** **BENCHMARK RUNNER READY — REAL DATA PENDING**

---

## 1. Existing Components Reused

- **Evaluation Metrics & Leakage Prevention ([evaluation.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/app/ml/evaluation.py)):** `evaluate_queries`, `evaluate_criterion_classification`, `fit_tfidf_baseline_on_dev`, `score_tfidf_with_vectorizer`, `split_dev_eval_safely`.
- **Production Semantic Embedder ([embedder.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/app/ml/embedder.py)):** `FieldAwareSemanticEmbedder`, `SentenceTransformerBackend`, `FIELD_WEIGHTS`.
- **Production LLM Classifier ([qwen_classifier.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/app/ml/qwen_classifier.py)):** `Qwen3OllamaClient`.
- **Production Ranking & Evidence Validation ([ranking.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/app/services/ranking.py)):** `evaluate_and_rank_person`, `RUBRIC_VERSION` (preserving `NULL` `relevance_score` for `INSUFFICIENT_EVIDENCE`).

## 2. Runner Architecture ([benchmark_runner.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/app/ml/benchmark_runner.py))

- **Validated Benchmark Input (`BenchmarkDataset`, `BenchmarkCaseInput`):** Connects `benchmark_dataset_id`, `dataset_version`, `query_id`, `search_phrase`, `person_id`, AI profile fields, `source_provenance`, `source_reference`, `adjudication_status`, `adjudicated_grade`, and all 6 `adjudicated_criteria`. Unresolved adjudications (`PENDING`) are excluded from ground truth and counted separately.
- **Label Isolation (`ModelCandidateInput`):** Strips human grades and criterion labels before passing candidates to any model.
- **Three Ranking Approaches (`CandidatePrediction`):**
  1. `tfidf` (`predict_tfidf_baseline`): TF-IDF fit strictly on `dev` records only.
  2. `minilm` (`predict_minilm_baseline`): Production `FieldAwareSemanticEmbedder` without Qwen3.
  3. `minilm_qwen3` (`predict_hybrid_production`): Production `FieldAwareSemanticEmbedder` + `Qwen3OllamaClient` + `evaluate_and_rank_person`.

## 3. Fair-Comparison Controls & Leakage Prevention

- All three models receive identical queries, candidate pools, source fields, and search-query boundaries, with deterministic tie-breaking `(-raw_score, person_id)`.
- `split_dev_eval_safely(..., group_by="person")` enforces `20%` dev / `80%` held-out eval with `duplicate_identity_leakage_count == 0`, failing cleanly if a split is infeasible.
- Private benchmark JSON artifacts are written to `data/eval/benchmarks/` (excluded in [.gitignore](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/.gitignore)).

## 4. Metric Implementations & Report Format

- Reuses Milestone 1's `evaluate_queries` (`Precision@5`, `NDCG@10`), `evaluate_criterion_classification` (P/R/F1, `model_abstention_rate`, `assessability_coverage`), `evaluated_profiles`, `excluded_unassessable_profiles`, and `evaluable_queries` without converting `None` to `0.0`.
- `render_benchmark_markdown_report` outputs the comparative table (`| Metric | TF-IDF | MiniLM | MiniLM + Qwen3 |`), dataset/split metadata, hardware info, and `NO REAL-WORLD BENCHMARK RESULTS AVAILABLE` when no labelled data exists.

## 5. CLI Commands ([cli.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/app/cli.py))

- `edxso eval validate-dataset`
- `edxso eval prepare-split`
- `edxso eval run`
- `edxso eval report`
- `edxso eval compare`

## 6. Tests & Exact Results

- **[test_m3_benchmark_runner.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/tests/unit/test_m3_benchmark_runner.py):** `3 passed in 1.63s` (covering 3-model execution, label isolation, report generation, empty benchmark handling, `EmbeddingModelUnavailableError`/`LLMUnavailableError` propagation, and CLI commands).
- **Full backend suite (`backend\.venv-ai\Scripts\python.exe -m pytest -q`):** Executed after all edits (exact count reported in final summary).

## 7. Real Data Availability & Commands for First Genuine Benchmark

- **Is real human-labelled benchmark data available?** **No.** `data/eval/real/` contains no curated real profiles yet; no real-world benchmark results are claimed.
- **Exact commands to execute the first genuine benchmark once `data/eval/real/adjudicated_pilot.json` is ready:**
  ```powershell
  cd backend
  .\.venv-ai\Scripts\python.exe -m app.cli eval validate-dataset --dataset ..\data\eval\real\adjudicated_pilot.json
  .\.venv-ai\Scripts\python.exe -m app.cli eval prepare-split --dataset ..\data\eval\real\adjudicated_pilot.json
  .\.venv-ai\Scripts\python.exe -m app.cli eval compare --dataset ..\data\eval\real\adjudicated_pilot.json --mode eval --report-out ..\data\eval\benchmarks\pilot_comparison.md
  ```

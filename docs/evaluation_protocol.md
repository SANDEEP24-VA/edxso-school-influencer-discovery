# Exploratory AI Evaluation Protocol (`backend/app/ml/evaluation.py`)

## 1. Data Separation & Compliance
- `data/eval/` is strictly isolated from `data/demo/`. Synthetic demonstration records must never be used as real-world evaluation observations.
- No real-world benchmark metrics are claimed until compliant, non-scraped human-labelled profiles are curated (`60–100` pilot target across `10–20` K12 outreach queries).

## 2. Human Relevance Grades & Positive Threshold
- `0`: Not relevant (with sufficient evidence to judge)
- `1`: Weakly or indirectly relevant
- `2`: Relevant to school-network outreach (**default binary positive threshold: `grade >= 2`**)
- `3`: Strongly relevant
- `INSUFFICIENT_INFORMATION`: Cannot be assessed from available profile data (never treated as grade `0`).

## 3. Handling Unassessable Profiles
- `evaluate_precision_at_k` excludes `INSUFFICIENT_INFORMATION` and missing labels from the assessable ranking while preserving relative AI order, uses the actual assessable count as the denominator when `< k`, and reports `original_top_k_count`, `assessable_top_k_count`, `unassessable_top_k_count`, and `top_k_assessability_coverage`.
- `evaluate_ndcg_at_k` restricts DCG and IDCG to assessable `0–3` candidates from the **same** search query's candidate pool, using `gain(rel) = 2^rel - 1` and `discount(pos) = log2(pos + 1)` (1-indexed positions `1..k`). When `IDCG == 0` or `assessable_count == 0`, it returns `score = None` with an explicit reason (`ZERO_IDCG_ALL_GRADES_ZERO` or `NO_ASSESSABLE_CANDIDATES`).

## 4. Per-Query & Macro-Average Aggregation
- `evaluate_queries` evaluates each `query_id` independently (never merging unrelated queries into one ranking) and computes `macro_precision_at_5` and `macro_ndcg_at_10` strictly over queries with defined scores, reporting `evaluable_precision_queries`, `evaluable_ndcg_queries`, `skipped_queries`, `insufficient_label_queries`, and `overall_assessability_coverage`.

## 5. Criterion Classification & Agreement
- `evaluate_criterion_classification` uses `"SUPPORTED"` as the positive class, excludes human `"NOT_ASSESSABLE"` labels from the ground-truth denominator, separates end-to-end vs selective precision/recall/F1, tracks model `"NOT_ASSESSABLE"` abstentions (`prediction_coverage`), and returns `None` on zero division.
- `evaluate_ordinal_agreement` / `weighted_cohens_kappa` computes quadratic weighted Cohen's $\kappa$ strictly on mutually assessable `0–3` pairs while reporting `unassessable_pair_count` separately.
- `categorical_cohens_kappa` computes unweighted categorical Cohen's $\kappa$ for nominal criterion labels (`SUPPORTED`, `NOT_SUPPORTED`, `NOT_ASSESSABLE`).

## 6. Identity Grouping & Leakage Prevention
- `build_identity_components` and `split_dev_eval_safely` construct Union-Find connected components across normalized identity aliases (`person_id`, `canonical_profile_url` with normalized host/trailing slash, `provider_person_id`), plus optional `group_by="organisation"` or `group_by="query"` modes.
- A person never appears in both the `20%` development split and `80%` held-out evaluation split (`duplicate_identity_leakage_count == 0`). Unusable splits (`< 2` components or empty partition) fail clearly with `status="UNUSABLE_SPLIT"`.
- `fit_tfidf_baseline_on_dev` fits the TF-IDF vocabulary strictly on the development split before scoring held-out evaluation profiles (`score_tfidf_with_vectorizer`).

## 7. API Backward Compatibility & Limitations
- Legacy helpers (`precision_at_k`, `ndcg_at_k`, `classification_prf1`, `weighted_cohens_kappa`, `group_split_dev_eval`, `tfidf_keyword_baseline_scores`) are retained for existing callers/tests. `weighted_cohens_kappa` now returns `None` (instead of raising `IndexError`) when all pairs are `INSUFFICIENT_INFORMATION`, and `group_split_dev_eval` raises `ValueError` if a dataset cannot produce a non-empty split.
- Small pilot datasets (`60–100` profiles) carry wide confidence intervals; threshold tuning must remain restricted to the `20%` dev split.

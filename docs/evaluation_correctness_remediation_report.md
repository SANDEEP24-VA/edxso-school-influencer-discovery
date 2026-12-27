# EDXSO School Influencer Discovery Tool — Evaluation Correctness & Data Leakage Remediation Report

**Date:** 2026-12-26  
**Scope:** Milestone 1 — P0 Evaluation Metric Correctness & Identity Leakage Remediation  
**Files Modified:** `backend/app/ml/evaluation.py`, `backend/tests/unit/test_m3_evaluation.py`, `docs/evaluation_protocol.md`  
**Final Decision:** **P0 REMEDIATION COMPLETE**

---

## 1. Original Defects

1. **Silent penalty for `INSUFFICIENT_INFORMATION` and missing labels:** `ndcg_at_k` (`grades.get(pid, 0)`) and `precision_at_k` treated unassessable or unlabelled profiles as grade `0` (irrelevant).
2. **Cross-query IDCG contamination:** `ndcg_at_k` computed `ideal_rels` from `sorted(grades.values(), reverse=True)[:k]` across all keys in `grades` instead of the evaluated query's candidate pool, and returned `0.0` instead of undefined when `IDCG == 0`.
3. **Missing per-query aggregation & classification abstention tracking:** No multi-query macro aggregation existed; `classification_prf1` had no `NOT_ASSESSABLE` exclusion, support counts, or model abstention reporting; `weighted_cohens_kappa` raised `IndexError` on `INSUFFICIENT_INFORMATION`.
4. **Identity data leakage in `group_split_dev_eval`:** Grouping by `organisation` or `person_id` allowed the same person to split across `20%` dev and `80%` eval when `organisation` varied or was missing, or when duplicate `canonical_profile_url` / `provider_person_id` aliases existed. TF-IDF fitting had no dev-only vectorizer API.

---

## 2. Corrected Metric Definitions

- **`evaluate_precision_at_k`:** Excludes `INSUFFICIENT_INFORMATION` and missing labels, preserves AI order, uses `grade >= 2` (configurable) as positive, uses `min(k, len(assessable_ranked))` as `effective_denominator`, and reports `original_top_k_count`, `assessable_top_k_count`, `unassessable_top_k_count`, and `top_k_assessability_coverage`.
- **`evaluate_ndcg_at_k`:** Uses `gain(rel) = 2^rel - 1` and `discount(pos) = log2(pos + 1)` over assessable `0–3` candidates from the same query pool; returns `score=None` with `ZERO_IDCG_ALL_GRADES_ZERO` or `NO_ASSESSABLE_CANDIDATES` when undefined.
- **`evaluate_queries`:** Evaluates each `query_id` independently and computes `macro_precision_at_5` and `macro_ndcg_at_10` strictly over evaluable queries without converting `None` to `0.0`.
- **`evaluate_criterion_classification`:** Excludes human `NOT_ASSESSABLE` labels, sets positive class to `SUPPORTED`, reports `assessable_support`, `excluded_not_assessable`, `model_abstentions`, `prediction_coverage`, `tp`/`fp`/`fn`, end-to-end P/R/F1, and selective P/R/F1 with `None` on zero division.
- **`evaluate_ordinal_agreement` & `categorical_cohens_kappa`:** Computes quadratic weighted Cohen's $\kappa$ on mutually assessable `0–3` pairs while reporting `unassessable_pair_count` separately, plus nominal categorical $\kappa$ for criterion labels.

---

## 3. Implementation Changes

- Updated [evaluation.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/app/ml/evaluation.py) with the structured evaluators, Union-Find identity component builder (`build_identity_components`), `split_dev_eval_safely`, and dev-only TF-IDF vectorizer (`fit_tfidf_baseline_on_dev`, `score_tfidf_with_vectorizer`).
- Preserved backward-compatible wrappers (`precision_at_k`, `ndcg_at_k`, `classification_prf1`, `weighted_cohens_kappa`, `group_split_dev_eval`, `tfidf_keyword_baseline_scores`).
- Updated [evaluation_protocol.md](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/docs/evaluation_protocol.md).

---

## 4. Identity Leakage Prevention Design

- `normalize_eval_profile_url` lowercases hostnames, normalizes `linkedin.com` → `www.linkedin.com`, strips query/fragments, and strips trailing slashes.
- `build_identity_components` builds Union-Find connected components across `person_id`, normalized `canonical_profile_url`, and `provider_person_id` (default `group_by="person"`), with optional `group_by="organisation"` and `group_by="query"` modes.
- `split_dev_eval_safely` reports `component_count`, `component_sizes`, `largest_component_size`, `dev_group_count`, `eval_group_count`, `duplicate_identity_leakage_count`, `organisation_overlap_count`, and `query_overlap_count`, returning `status="UNUSABLE_SPLIT"` if `< 2` components exist.

---

## 5. Tests Added & Existing Tests Retained

- **Existing tests retained (3/3):** `test_ranking_and_classification_metrics`, `test_weighted_cohens_kappa_and_tfidf_baseline`, `test_group_split_prevents_org_leakage_and_handles_missing_eval_file`.
- **New regression tests added (7) in [test_m3_evaluation.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/tests/unit/test_m3_evaluation.py):**
  1. `test_precision_at_k_excludes_insufficient_and_missing_labels_and_uses_threshold`
  2. `test_ndcg_query_scoped_ideal_ranking_and_zero_idcg`
  3. `test_multi_query_macro_aggregation_skips_undefined_without_zeroing`
  4. `test_classification_excludes_human_not_assessable_and_tracks_abstention`
  5. `test_kappa_with_insufficient_information_and_categorical_agreement`
  6. `test_identity_leakage_prevention_across_urls_provider_ids_and_changing_orgs`
  7. `test_tfidf_dev_only_fitting_prevents_eval_vocabulary_leakage`

---

## 6. Test Execution Results

- `backend\.venv-ai\Scripts\python.exe -m pytest tests/unit/test_m3_evaluation.py -v`: **10 passed in 0.10s**.
- `backend\.venv-ai\Scripts\python.exe -m pytest -q`: **92 passed, 3 skipped** (the 3 skipped tests are gated by `EDXSO_RUN_REAL_AI_TESTS`).

---

## 7. Remaining Limitations & Confirmations

- **Remaining limitations:** Annotation UI/schema `eval_pilot_v2`, CLI evaluation runner (`edxso evaluate`), and actual curated human-labelled profiles (`data/eval/`) are out of scope for this milestone and remain to be implemented/collected.
- **No fabricated real-world scores:** Confirmed — no real-world model accuracy or human labels were fabricated.
- **Git staging preserved:** Confirmed — `git add`, `git commit`, and `git push` were not executed; the 150-file staged release index remains intact.

**Final Decision:** **P0 REMEDIATION COMPLETE.**

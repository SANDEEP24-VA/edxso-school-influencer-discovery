# EDXSO School Influencer Discovery Tool — Human Evaluation Infrastructure Audit

**Date:** 2026-12-26  
**Scope:** Real-world evaluation readiness, annotation methodology, human review workflow, metric correctness, data leakage prevention, and pilot benchmark design.  
**Status:** Audit-only (no application source code modified; no benchmark results fabricated; no real-world model accuracy claimed).

---

## 1. Existing Evaluation Components

| Artifact / Module | Path | Current Role |
|---|---|---|
| Evaluation Directory Guide | `data/eval/README.md` | Documents strict isolation from `data/demo/`, pilot size (`60–100`), and 20% dev / 80% eval split. |
| Annotation Template | `data/eval/annotation_template.json` | Empty stub (`schema_version: "eval_pilot_v1"`, `profiles: []`). |
| Evaluation Protocol Doc | `docs/evaluation_protocol.md` | High-level summary of baselines, metrics, and `group_split_dev_eval`. |
| Evaluation Core Module | `backend/app/ml/evaluation.py` | Implements `precision_at_k`, `ndcg_at_k`, `classification_prf1`, `weighted_cohens_kappa`, `group_split_dev_eval`, `tfidf_keyword_baseline_scores`, `EvaluationReport`, and `load_and_check_eval_dataset`. |
| Unit Tests | `backend/tests/unit/test_m3_evaluation.py` | Verifies metric helper math on synthetic toy inputs and missing-file handling. |

---

## 2. Verified Working Functionality

- **`precision_at_k` (`backend/app/ml/evaluation.py:9-16`):** Correctly computes top-`k` hit rate (`hits / k`) for a single ranked list.
- **`ndcg_at_k` (`backend/app/ml/evaluation.py:19-30`):** Correctly uses graded gain (`2**rel - 1`) and logarithmic discount (`math.log2(idx + 1)`).
- **`classification_prf1` (`backend/app/ml/evaluation.py:33-52`):** Correctly computes per-label precision, recall, and F1 over multi-label sets when all labels are assessable.
- **`weighted_cohens_kappa` (`backend/app/ml/evaluation.py:55-88`):** Correctly implements quadratic and linear weighted Cohen's $\kappa$ for ordinal integer ratings `0..num_categories-1`.
- **`tfidf_keyword_baseline_scores` (`backend/app/ml/evaluation.py:121-150`):** Provides a deterministic pure-Python TF-IDF cosine baseline without external dependencies.
- **`load_and_check_eval_dataset` (`backend/app/ml/evaluation.py:167-202`):** Safely returns `status="INSUFFICIENT_DATA"` when the dataset file is missing or `profiles` is empty, without fabricating metrics.

---

## 3. Missing or Incomplete Functionality

1. **No End-to-End Evaluation Runner / CLI Command:** No script, CLI command (`edxso evaluate`), or service executes TF-IDF, MiniLM, and MiniLM + Qwen3 (`ranking.py`) against `data/eval/` and populates `EvaluationReport.metrics` (currently `load_and_check_eval_dataset` always returns `metrics={}`).
2. **Incomplete Annotation Schema (`data/eval/annotation_template.json`):** Lacks per-item fields for `person_id`, `query_id`, `annotator_id`, `annotated_at`, `relevance_grade`, `INSUFFICIENT_INFORMATION`, 6 criterion-level labels (`SUPPORTED` / `NOT_SUPPORTED` / `NOT_ASSESSABLE`), `supporting_evidence_ref`, `rationale`, `dataset_version`, and `adjudication_status`.
3. **No Blind Human-Review Workflow:** No export/view strips AI `relevance_score`, `criterion_assessments`, and model rank before human review, and no disagreement/adjudication workflow exists.
4. **No Per-Query Aggregation:** Metrics operate on a single flat list rather than aggregating across `10–20` search queries.

---

## 4. Metric Correctness Findings

1. **`INSUFFICIENT_INFORMATION` Silently Treated as Irrelevant (`ndcg_at_k`, `precision_at_k`):**
   - `ndcg_at_k` uses `grades.get(pid, 0)`, which silently assigns grade `0` (irrelevant) to any profile lacking a numeric grade or marked `INSUFFICIENT_INFORMATION`.
   - `precision_at_k` penalizes `INSUFFICIENT_INFORMATION` profiles in `ranked_ids[:k]` as non-relevant false positives.
   - **Required fix:** Separate `INSUFFICIENT_INFORMATION` from grade `0` (explicitly irrelevant), report the unassessable rate, and compute `Precision@5` / `NDCG@10` on assessable candidates (plus sensitivity bounds).
2. **`ndcg_at_k` Ideal DCG Pool Mismatch (`backend/app/ml/evaluation.py:26`):**
   - `ideal_rels = sorted(grades.values(), reverse=True)[:k]` draws from all keys in `grades` rather than restricting to the candidate pool of the evaluated `query_id`.
3. **`precision_at_k` Small-Pool & Missing-Query Aggregation (`backend/app/ml/evaluation.py:9-16`):**
   - Divides by `k` even when `len(ranked_ids) < k`, and provides no macro-average across queries.
4. **`classification_prf1` Missing Support Counts & `NOT_ASSESSABLE` Handling (`backend/app/ml/evaluation.py:33-52`):**
   - Returns `0.0` when `tp + fp == 0` or `tp + fn == 0` without reporting `support` (`tp + fn`) or marking undefined F1/precision as `None` (`N/A`). Does not exclude `NOT_ASSESSABLE` criteria.
5. **`weighted_cohens_kappa` Input Guard (`backend/app/ml/evaluation.py:55-88`):**
   - Raises `IndexError` if non-integer or `INSUFFICIENT_INFORMATION` labels are passed. Needs separate assessability agreement ($\kappa$ on assessable vs `INSUFFICIENT_INFORMATION`) and ordinal weighted $\kappa$ on mutually assessable `0..3` items, both with sample size `n`.
6. **`tfidf_keyword_baseline_scores` Tokenization & Field Coverage (`backend/app/ml/evaluation.py:121-150`):**
   - Uses naive `.split()` without punctuation stripping (e.g., `"B2B,"` != `"B2B"`) and omits `about` and `school_related_evidence`.

---

## 5. Annotation Methodology Findings

- **Overall Relevance Grades:** `annotation_template.json` defines `0–3` only; it must add `INSUFFICIENT_INFORMATION` as an explicit non-numeric category so incomplete profiles are never forced into `0` (irrelevant).
- **Six Approved Criteria:** `annotation_template.json` has no per-criterion fields for:
  1. School leadership and ownership
  2. Multi-school consulting and advisory
  3. School decision-maker relationships
  4. Education entrepreneurship
  5. K12 B2B commercial relevance
  6. Semantic relevance
  Each criterion must support `SUPPORTED`, `NOT_SUPPORTED`, and `NOT_ASSESSABLE`.
- **Two-Annotator & Adjudication Support:** Currently unsupported. Annotators must score blinded profile packets independently (hiding AI scores, ranks, and rationales to prevent confirmation bias), followed by automated disagreement detection and an adjudicator record (`adjudicated_by`, `adjudicated_at`, `final_grade`, `final_criteria`, `adjudication_notes`).

---

## 6. Data Leakage Risks (`group_split_dev_eval`, `backend/app/ml/evaluation.py:91-118`)

1. **Same Person Across Splits:** `key = org if org else f"person:{rec.get('person_id', id(rec))}"` groups by `organisation` *before* `person_id`. If the same person appears in two records with slightly different or missing `organisation` strings, they can split across `dev` and `eval`.
2. **Duplicate Identity Leakage:** No grouping by `canonical_profile_url` or `provider_person_id`.
3. **Unnormalized Organisation Strings:** `"Kapoor Vidya Mandir"` vs `"Kapoor Vidya Mandir Group"` create separate groups.
4. **Query-Level & Candidate-Pool Splitting:** Splitting individual `(query_id, person_id)` rows by `org` alone can fragment a query's candidate list across `dev` and `eval`, breaking per-query `Precision@5` / `NDCG@10` and leaking query phrasing.
5. **Recommended Fix:** Build connected-component groups across `(person_id, canonical_profile_url, normalized_organisation)` so every record for a person or shared organisation stays in the same partition, and keep `dev` (`20%`) and held-out `eval` (`80%`) strictly separated at the `query_id` / entity-component boundary. Never inspect held-out `eval` labels during threshold tuning.

---

## 7. Recommended Benchmark Dataset Structure

Each record in `data/eval/` should represent a `(query_id, person_id)` evaluation unit inside a versioned JSON schema (`eval_pilot_v2`):

- **Dataset Header:** `schema_version`, `dataset_version`, `created_at`, `provenance_policy` (documenting lawful non-scraped origin, retrieval date, and reuse basis).
- **Queries (`queries[]`):** `query_id`, `phrase`, `intent_notes`.
- **Candidates (`candidates[]`):** `person_id`, `canonical_profile_url` (or `null`), `organisation_normalized`, `profile_fields` (`full_name` or de-identified ID, `current_role`, `headline`, `organisation`, `location`, `about`, `experience_summary`, `school_related_evidence`), `provenance_status`, `source_retrieval_date`.
- **Annotations (`annotations[]`):** `query_id`, `person_id`, `annotator_id`, `annotated_at`, `relevance_grade` (`0 | 1 | 2 | 3 | "INSUFFICIENT_INFORMATION"`), `criterion_labels` (all 6 criteria mapped to `"SUPPORTED" | "NOT_SUPPORTED" | "NOT_ASSESSABLE"`), `supporting_evidence_ref`, `rationale`.
- **Adjudications (`adjudications[]`):** `query_id`, `person_id`, `adjudicator_id`, `adjudicated_at`, `adjudication_status` (`"AGREED" | "ADJUDICATED"`), `final_relevance_grade`, `final_criterion_labels`, `adjudication_notes`.

**Pilot Benchmark Requirements:**
- **Size:** `60–100` genuine, compliantly sourced profiles across `10–20` K12 outreach search phrases.
- **Class Balance & Hard Negatives:** Include all 5 persona types plus hard negatives (K12 classroom teachers without leadership/B2B authority, non-K12 SaaS sales reps, generic commenters) to avoid selection bias.
- **Minimum Completeness & Limitations:** Require at least `current_role` or `headline` for assessable profiles, while intentionally retaining a realistic subset of sparse profiles to test `INSUFFICIENT_INFORMATION` / `NOT_ASSESSABLE` handling. Report sample sizes and small-sample confidence limits honestly.

---

## 8. Prioritised Improvements (P0 / P1 / P2 / P3)

| Priority | Improvement | Target |
|---|---|---|
| **P0** | Exclude `INSUFFICIENT_INFORMATION` from silent `0` fallback in `ndcg_at_k` / `precision_at_k` and report unassessable rate separately. | `backend/app/ml/evaluation.py` |
| **P0** | Fix `group_split_dev_eval` using connected components over `(person_id, canonical_profile_url, normalized_organisation)` and query-aware partitioning. | `backend/app/ml/evaluation.py` |
| **P1** | Upgrade `annotation_template.json` to `eval_pilot_v2` with `INSUFFICIENT_INFORMATION`, 6 criterion labels, provenance, annotator, and adjudication fields. | `data/eval/annotation_template.json` |
| **P1** | Implement blind annotation packet export (stripping AI scores/ranks), dual-annotator agreement (`weighted_cohens_kappa` + assessability $\kappa$), and adjudication loader. | `backend/app/ml/evaluation.py` |
| **P1** | Build an end-to-end evaluation runner (`edxso evaluate`) comparing TF-IDF, MiniLM, and MiniLM + Qwen3 per query with `Precision@5`, `NDCG@10`, and per-criterion P/R/F1 + support counts. | `backend/app/ml/evaluation.py`, `backend/app/cli.py` |
| **P2** | Normalize tokenization (punctuation stripping) and include `about` / `school_related_evidence` in `tfidf_keyword_baseline_scores`. | `backend/app/ml/evaluation.py` |
| **P2** | Restrict `ndcg_at_k` `ideal_rels` to the evaluated query's candidate pool and support `min(k, len(ranked_ids))` reporting. | `backend/app/ml/evaluation.py` |
| **P3** | Add bootstrap confidence intervals for `NDCG@10` / `Precision@5` once `>= 60` adjudicated profiles are collected. | `backend/app/ml/evaluation.py` |

---

## 9. Recommended Implementation Sequence

1. **Step 1:** Upgrade `data/eval/annotation_template.json` to `eval_pilot_v2` and document the annotator rubric in `docs/evaluation_protocol.md`.
2. **Step 2:** Fix `evaluation.py` metric edge cases (`INSUFFICIENT_INFORMATION`, `ideal_rels` pool, support counts, TF-IDF tokenization) and `group_split_dev_eval` connected-component leakage guard, with unit tests in `test_m3_evaluation.py`.
3. **Step 3:** Add blind annotation packet exporter + dual-annotator agreement/adjudication CLI tooling.
4. **Step 4:** Add the `edxso evaluate` runner comparing TF-IDF vs MiniLM vs MiniLM + Qwen3 on `dev` (only) and finally on held-out `eval`.

---

## 10. Exact Next Steps Before Genuine Human Evaluation Begins

1. Approve and implement Steps 1–4 above (without modifying the 6-criterion ranking formula).
2. Curate `60–100` compliant, non-scraped candidate profiles across `10–20` K12 outreach queries with documented provenance.
3. Export blinded annotation packets and have **two independent human annotators** label all candidates without seeing AI scores or ranks.
4. Compute inter-annotator agreement (assessability agreement + quadratic weighted Cohen's $\kappa$ on `0–3` grades) and resolve disagreements via a single **adjudicator**.
5. Run the evaluation pipeline once on the `20%` dev split (for sanity/limited threshold check) and once on the untouched `80%` held-out eval split, publishing exact sample sizes and limitations.

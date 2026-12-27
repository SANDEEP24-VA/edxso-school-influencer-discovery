# EDXSO School Influencer Discovery Tool — Human Annotation Workflow Report

**Date:** 2026-12-26  
**Status:** **HUMAN ANNOTATION WORKFLOW READY**  
**Note:** No human-labelled real-world benchmark dataset has been collected or scored in this milestone; all tests use clearly labelled synthetic fixtures solely to verify software correctness.

---

## 1. Schema Changes (`eval_pilot_v2`)

Upgraded [annotation_template.json](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/data/eval/annotation_template.json) and implemented Pydantic v2 models (`CriterionAssessmentInput`, `HumanAnnotationRecord`, `AnnotationPacket`, `AdjudicationRecord`) in [annotation_workflow.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/app/ml/annotation_workflow.py):
- Every record includes `benchmark_dataset_id`, `dataset_version`, `query_id`, `person_id`, `annotation_case_id`, `annotator_id`, `annotated_at`, `overall_relevance_grade` (`0 | 1 | 2 | 3 | "INSUFFICIENT_INFORMATION"`), `criterion_assessments` (all 6 criteria with `SUPPORTED | NOT_SUPPORTED | NOT_ASSESSABLE`, `evidence_refs`, `rationale`), `supporting_evidence_refs`, `rationale`, `annotation_status`, `source_provenance`, and `adjudication_status`.
- Any criterion marked `SUPPORTED` requires at least one non-empty `evidence_refs` entry.

## 2. Blinded Export Implementation

- `build_blinded_case` and `export_blinded_annotation_packets` enforce a **strict allowlist** (`ALLOWED_BLINDED_PROFILE_FIELDS`), constructing packets solely from permitted source fields (`full_name`, `current_role`, `headline`, `organisation`, `location`, `about`, `experience_summary`, `school_related_evidence`, `permitted_source_refs`, `provenance_status`) plus `query_id` and `search_phrase`.
- Nested or top-level AI scores, MiniLM similarities, Qwen3 classifications, explanations, confidence tiers, ranks, and other reviewers' annotations cannot leak into blinded packets.
- Stable opaque `annotation_case_id` (`case_<sha256_16>`) is deterministic per `(benchmark_dataset_id, dataset_version, query_id, person_id)`, while presentation order is independently shuffled per reviewer.

## 3. Annotation Import & Validation

- `import_and_validate_annotations` parses JSON and CSV submissions, validates `eval_pilot_v2`, `annotator_id`, `dataset_version`, `annotation_case_id` membership, all 6 criterion labels, `SUPPORTED` evidence references, and rejects duplicate cases, missing cases (unless `allow_partial=True`), or tampered immutable identity fields (`query_id`, `person_id`, `benchmark_dataset_id`, `dataset_version`).
- `INSUFFICIENT_INFORMATION` is preserved as-is and never converted to `0`.

## 4. Two-Reviewer Workflow & Agreement Calculations

- `compute_two_annotator_agreement` matches Reviewer A and Reviewer B by `annotation_case_id` and reuses Milestone 1's `evaluate_ordinal_agreement` (quadratic weighted Cohen's $\kappa$ on mutually assessable `0–3` grades) and `categorical_cohens_kappa` (nominal agreement per criterion), reporting raw percentage agreement, mutually assessable counts, `INSUFFICIENT_INFORMATION` counts, and `NOT_ASSESSABLE` frequencies separately.

## 5. Adjudication Implementation

- `list_disagreements` surfaces all cases with grade or criterion label differences alongside original Reviewer A/B records and source evidence.
- `record_adjudication` writes adjudication decisions (`adjudicator_id`, `adjudicated_at`, `final_overall_relevance_grade`, `final_criterion_assessments`, `adjudication_rationale`) to a separate file without modifying original submissions.
- `export_adjudicated_dataset` exports agreed + adjudicated gold-standard labels and fails if unresolved disagreements remain.

## 6. CLI Commands (`backend/app/cli.py`)

Added the `edxso eval` Typer subcommand group:
- `edxso eval prepare-packets`
- `edxso eval validate-annotations`
- `edxso eval import-submission`
- `edxso eval agreement`
- `edxso eval disagreements`
- `edxso eval adjudicate`
- `edxso eval export-adjudicated`

## 7. Privacy Protections

- Updated [.gitignore](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/.gitignore) to exclude `data/eval/real/`, `data/eval/packets/`, `data/eval/submissions/`, `data/eval/adjudications/`, `data/eval/*_real*.json`, and `data/eval/*_real*.csv`, while keeping `data/eval/README.md`, `data/eval/annotation_template.json`, and protocol docs tracked.
- Documented protocol and retention rules in [human_annotation_protocol.md](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/docs/human_annotation_protocol.md), [human_adjudication_protocol.md](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/docs/human_adjudication_protocol.md), and [README.md](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/data/eval/README.md).

## 8. Tests & Results

- Added [test_m2_annotation_workflow.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/tests/unit/test_m2_annotation_workflow.py) (`4 passed in 1.39s`).
- Full backend `pytest` suite (`backend\.venv-ai\Scripts\python.exe -m pytest -q`) executed after all edits (results reported in final summary).

## 9. Remaining Requirements Before Genuine Human Evaluation

1. Curate `60–100` compliant, non-scraped candidate profiles across `10–20` K12 search phrases in `data/eval/real/`.
2. Generate blinded packets for two independent human reviewers using `edxso eval prepare-packets`.
3. Collect independent submissions, compute agreement (`edxso eval agreement`), adjudicate disagreements (`edxso eval adjudicate`), and export the final gold-standard benchmark (`edxso eval export-adjudicated`).

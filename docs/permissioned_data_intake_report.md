# Permissioned Data Intake Infrastructure Report

**Date:** 2026-12-26  
**Status:** Intake & Permission Validation Infrastructure Ready (No actual real-world profiles collected yet; no benchmark claimed)

---

## 1. Templates & Schemas Created

- **Source Registry Template:** [source_registry_template.json](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/data/eval/source_registry_template.json) (`source_registry_v1`) supporting `source_id`, `source_name`, `source_owner`, `source_url`, `licence_name`, `licence_url`, `permission_basis`, `permission_reference`, `permission_date`, `permitted_ai_processing`, `permitted_human_annotation`, `permitted_local_storage`, `permitted_aggregate_reporting`, `retention_period`, `revocation_conditions`, `rights_status` (`PENDING_VERIFICATION | APPROVED | REJECTED | EXPIRED | REVOKED`), `reviewer`, and `verification_timestamp`.
- **Candidate Intake Template:** [candidate_intake_template.json](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/data/eval/candidate_intake_template.json) (`candidate_intake_v1`) with pseudonymous `person_id`, `query_id`, `search_phrase`, professional/evidence fields, optional `location`, `source_url`, `source_reference`, `collection_date`, `source_id`, `provenance_status`, and `rights_status`.
- **Voluntary Profile Submission Template:** [voluntary_submission_template.json](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/data/eval/voluntary_submission_template.json) (`voluntary_submission_v1`, `LOCAL_OFFLINE_ONLY`) with full disclosures on benchmark purpose, collected/excluded fields, local MiniLM + Qwen3 processing, dual human annotation, retention, and deletion requests.
- **Collection Guide:** [permissioned_benchmark_data_collection.md](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/docs/permissioned_benchmark_data_collection.md).

## 2. Validation Rules ([intake_validation.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/app/ml/intake_validation.py) & `edxso eval validate-intake`)

- Unknown rights default to `PENDING_VERIFICATION` and are never treated as `APPROVED`.
- Rejects candidates unless `dataset_version` is present, required profile/reference fields are non-empty, `(query_id, person_id)` pairs are unique, `source_url` uses safe public `https://`, and the linked `SourceRegistryEntry` has `rights_status == "APPROVED"`, `permitted_ai_processing == True`, and `permitted_human_annotation == True`.
- Rejects forbidden PII fields (`phone`, `email`, `home_address`, `photograph`, `age`, `gender`, etc.).
- Separate `software_testing_mode=True` validates synthetic fixtures with `is_real_world_benchmark=False`, while real mode rejects `SYNTHETIC` records.

## 3. Privacy Protections & Git Exclusions ([.gitignore](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/.gitignore))

- Excluded from Git: `data/eval/real/`, `data/eval/packets/`, `data/eval/submissions/`, `data/eval/adjudications/`, `data/eval/benchmarks/`, `data/eval/voluntary_submissions/`, `data/eval/source_registry.local.json`, `data/eval/*_real*.json`, `data/eval/*_real*.csv`.
- Public templates and documentation remain safely trackable; existing 150-file Git staging area was preserved untouched.

## 4. Tests Executed

- [test_m4_intake_validation.py](file:///c:/Users/Sandeep/OneDrive/Documents/edxso-school-influencer-discovery/backend/tests/unit/test_m4_intake_validation.py): `3 passed in 1.73s` (covering default `PENDING_VERIFICATION`, unapproved/missing permission rejection, PII rejection, unsafe URL rejection, duplicate `(query_id, person_id)` rejection, synthetic-in-real-mode rejection, `software_testing_mode`, valid permissioned intake, `.gitignore` rules, and `edxso eval validate-intake`).
- Full backend `pytest` suite executed after all edits (exact count reported in final summary).

## 5. Remaining Manual Permission Requirements

1. Obtain written/consented permissions for `80–100` genuine K12 + hard-negative candidate profiles and record them in `data/eval/source_registry.local.json` with `rights_status = "APPROVED"`.
2. Populate `data/eval/real/intake.json`, validate with `edxso eval validate-intake`, and proceed to blinded two-annotator labelling (`edxso eval prepare-packets`).

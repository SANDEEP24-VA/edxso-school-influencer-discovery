# Permissioned Benchmark Data Collection Guide (80–100 Profiles)

## 1. Acceptable Data Sources
- Consented voluntary professional submissions (`voluntary_submission_template.json`).
- Authorised partner / institutional directories with explicit written permission for AI evaluation and human annotation.
- User-attested exports from lawful first-party CRM/outreach records where permission and retention terms are documented.
- **Prohibited:** LinkedIn scraping, institutional website scraping, unverified Kaggle dumps, or synthetic `data/demo/` records masquerading as real data.

## 2. Permission Verification
Every source must be registered in a local `source_registry.local.json` (excluded from Git) using `source_registry_template.json` before intake:
- Record `permission_basis`, `permission_reference`, `permission_date`, `retention_period`, and `revocation_conditions`.
- Unknown rights default to `PENDING_VERIFICATION` and are rejected by `validate_candidate_intake`.
- A source is usable only when `rights_status == "APPROVED"` and both `permitted_ai_processing` and `permitted_human_annotation` are `true`.

## 3. Candidate Selection (Positive Coverage)
Curate `80–100` genuine candidates across all six EDXSO criteria:
- School leadership & ownership (Principals, Directors, Trustees, School Owners).
- Multi-school consultants & advisors.
- School decision-maker relationship holders.
- K12 / EdTech entrepreneurs.
- K12 B2B commercial & institutional sales professionals.

## 4. Hard-Negative Selection
Include realistic hard negatives so the benchmark tests discrimination rather than keyword matching:
- K12 classroom teachers without leadership, advisory, or B2B procurement roles.
- Non-K12 B2B SaaS / enterprise sales executives.
- Higher-education / corporate L&D professionals outside K12.
- Sparse profiles testing `INSUFFICIENT_INFORMATION` / `NOT_ASSESSABLE` handling.

## 5. Search-Query Assignment
Assign candidates across `10–20` realistic K12 outreach `query_id` / `search_phrase` pairs (e.g., `"K12 B2B Sales"`, `"CBSE school principal network"`, `"K12 edtech partnerships"`), ensuring no person leaks across `20%` dev and `80%` eval splits.

## 6. Data Minimisation
Collect only `person_id` (pseudonymous), `query_id`, `search_phrase`, `professional_role`, `organisation`, `professional_summary`, `relevant_experience`, `school_sector_evidence`, optional `location`, `source_url`, `source_reference`, `collection_date`, `source_id`, `provenance_status`, and `rights_status`. **Never** collect phone numbers, personal emails, home addresses, or photographs.

## 7. Provenance Recording
Tag each record with `VERIFIED` (independently verified source) or `USER_ATTESTED` (consented/user-supplied source), preserving `source_id` and `source_reference`.

## 8. Rights Validation
Run:
```powershell
cd backend
.\.venv-ai\Scripts\python.exe -m app.cli eval validate-intake --intake ..\data\eval\real\intake.json --registry ..\data\eval\source_registry.local.json
```

## 9. Human Annotation Readiness
Once intake validation passes, export AI-blinded packets via `edxso eval prepare-packets` for independent Reviewer A and Reviewer B annotation.

## 10. Data Retention & Deletion
- Retain real candidate records locally for up to `90` days post-benchmark completion (or shorter if specified in `retention_period`).
- Delete records within `7` days upon participant or source-owner revocation, updating `rights_status` to `REVOKED` and purging `data/eval/real/`, `packets/`, `submissions/`, `adjudications/`, and `voluntary_submissions/`.

# Database Schema Documentation (Architecture v2.2)

- **Engine:** SQLite (`PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`, `PRAGMA foreign_keys=ON`)
- **ORM:** SQLAlchemy 2.0 (synchronous `SessionLocal`)

## Core Entities

1. **`import_batch`**: Validated user-supplied CSV/JSON uploads with provenance metadata (`original_source`, `authorization_basis`, `permitted_use`, `retrieval_date`, `provenance_status="USER_ATTESTED"`), `retention_expires_at`, `created_at`, `updated_at`.
2. **`search_run`**: Tracks phrase, `source_mode`, `import_batch_id` (FK `RESTRICT`), `status` (`queued` default in M1), `current_stage` (`phrase_input` default in M1), heartbeat/retry metadata, `retention_expires_at`, `created_at`, `updated_at`, `completed_at`.
3. **`data_source_record`**: Per-run provider disclosure (`provider_name`, `source_mode`, `provenance_status`, `extraction_completeness`, `limitations_disclosed`, `fetched_at`).
4. **`post`**: Discovered or imported posts (`canonical_url` nullable for synthetic demo posts, `demo_reference` nullable, `author_name`, `published_at`, `snippet`). Partial unique indexes on `(search_run_id, canonical_url)` and `(search_run_id, demo_reference)`.
5. **`person`**: Deduplicated commenters per run (`provider_person_id`, `canonical_profile_url`, `demo_reference`, `full_name`, nullable `current_role`, `organisation`, `location`, `headline`, `experience_summary`, `provenance_status`, `identity_needs_review`, `profile_completeness`, `created_at`, `updated_at`). Partial unique indexes on `(search_run_id, canonical_profile_url)` and `(search_run_id, provider_person_id)`. Never deduplicated by `full_name` alone.
6. **`post_commenter`**: Many-to-many join with `UNIQUE(post_id, person_id)`. Full comment bodies are **not** stored in the mandatory MVP schema.
7. **`comment_event`** *(optional extension)*: Stores comment text/hash with mandatory `retention_expires_at` only if justified by an authorised provider.
8. **`ranking_version`**: Reproducibility metadata (`version_tag`, `embedding_model_id`, `preprocessing_version`, `llm_model`, `weights_config`, `semantic_thresholds`).
9. **`profile_analysis`**: Ranking outputs (`relevance_score` nullable for `INSUFFICIENT_EVIDENCE`, `evidence_coverage`, `assessment_status`, `is_provisional`, `operational_confidence`, `engagement_breadth`, `analysis_mode`, `explanation`).
10. **`evidence_claim`**: Traceable evidence spans (`criterion_key`, `claim`, `source_record_id`, `source_field`, `supporting_text`, `validation_status`).

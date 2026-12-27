# CSV Export Schema (`backend/app/exports/csv_exporter.py`)

One row per deduplicated `Person` in the `SearchRun`, ordered by:
1. Sufficiently Assessed (`relevance_score DESC`)
2. Provisional (`relevance_score DESC`)
3. `INSUFFICIENT_EVIDENCE` (`relevance_score = ""`)

## Columns (25)
`search_run_id`, `person_id`, `full_name`, `profile_url`, `current_role`, `organisation`, `location`, `headline`, `persona_indicators` (pipe-delimited), `criterion_scores` (JSON with `NOT_ASSESSABLE` preserved), `criterion_assessment_statuses` (JSON), `relevance_score` (empty when `NULL`), `assessment_status`, `evidence_coverage`, `is_provisional`, `operational_confidence`, `engagement_breadth` (`N/M`), `linked_post_count`, `linked_post_ids` (pipe-delimited `|`), `linked_post_urls` (pipe-delimited `|`), `analysis_mode`, `data_source`, `provenance_disclosure`, `ranking_version`, `explanation`.

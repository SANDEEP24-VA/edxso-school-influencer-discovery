# Privacy & Data Governance Policy

- **Data Minimization:** Stores only professional outreach fields (`full_name`, `canonical_profile_url`, `current_role`, `organisation`, `location`, `headline`, `experience_summary`). Excludes personal emails, phone numbers, and full comment bodies by default (`COMMENT_EVENT` is an optional TTL-gated extension).
- **Provenance Transparency:** Every record carries `VERIFIED`, `USER_ATTESTED`, `UNVERIFIED`, or `SYNTHETIC`. User-attested imports are never presented as independently verified.
- **Retention & Cascading Deletion:** Configurable TTLs (`EDXSO_RUN_RETENTION_DAYS=30`, `EDXSO_IMPORT_RETENTION_DAYS=30`, `EDXSO_COMMENT_EVENT_RETENTION_DAYS=7`). `DELETE /api/v1/runs/{id}` cascades cleanly across `DataSourceRecord`, `Post`, `Person`, `PostCommenter`, `RankingVersion`, `ProfileAnalysis`, and `EvidenceClaim`.
- **Zero-Disk Exports:** CSV and JSON exports stream directly from memory via `StreamingResponse`.

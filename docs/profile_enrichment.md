# Profile Enrichment (`backend/app/services/profile_enrichment.py`)

## Principles
- **Zero Fabrication:** Only normalizes fields supplied by the active `DataProvider` (`DemoDatasetProvider`, `ManualImportProvider`, or future `AuthorisedProvider`).
- **Missing-Data Handling:** Tracks missing fields among `["canonical_profile_url", "current_role", "organisation", "location", "headline", "about", "experience_summary"]` and computes `profile_completeness` without converting nulls to defaults.
- **No Null Overwrites:** Incoming `None`/empty values never overwrite existing non-null values.
- **Conflict Preservation:** If two sources supply different non-null values for `current_role`, `organisation`, `location`, or `headline`, both values are preserved in `conflicting_fields` and `identity_needs_review = True` is set.
- **PII Minimization:** Full comment bodies are not stored in the mandatory MVP schema.

# Identity Resolution & Deduplication (`backend/app/services/identity_resolution.py`)

## Matching Priority (Scoped per `SearchRun`)
1. **Stable `provider_person_id`**: Exact match within `search_run_id`.
2. **Canonical LinkedIn Profile URL**: Normalized via `validate_and_canonicalize_linkedin_url(..., expected_kind="profile")` (HTTPS, `www.linkedin.com`, strips query/fragment/trailing slash).
3. **Reserved Demo Reference**: Exact `demo_reference` match for `SYNTHETIC` records (`canonical_profile_url` remains `NULL`).
4. **No Name-Only Merging**: If no stable ID/URL/demo reference matches, a new `Person` record is created and `identity_needs_review = True` is set.

## Conflict & Ambiguity Handling
- If an incoming record's `provider_person_id` and `canonical_profile_url` match *two different* existing `Person` records in the same run, neither is silently merged; both are flagged `identity_needs_review = True`.
- `link_post_commenter_idempotent` checks for an existing `(post_id, person_id)` row before inserting, enforcing `UNIQUE(post_id, person_id)` across retries.

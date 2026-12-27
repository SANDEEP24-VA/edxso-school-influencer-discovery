# Authorised Provider Integration Contract

This document defines the requirements for enabling `AuthorisedProvider` (`backend/app/providers/authorised_provider.py`) in production.

## 1. Activation Gate
`AuthorisedProvider` fails closed (`AuthorisedProviderNotConfiguredError` → `503 AUTHORISED_PROVIDER_UNAVAILABLE`) unless:
1. `EDXSO_AUTHORISED_PROVIDER_ENABLED=true` and `EDXSO_AUTHORISED_PROVIDER_NAME` are set.
2. Contractual authorization (official LinkedIn Partner API or licensed third-party DPA) explicitly permits post discovery, commenter retrieval, storage, and B2B outreach evaluation.

## 2. Required Interface & Capabilities
Implement `DataProvider` (`backend/app/providers/base.py`):
- `discover_posts(phrase: str, limit: int = 5) -> DiscoveryResult`: Must return up to `limit` posts with HTTPS `canonical_url`, `author_name`, `published_at`, `snippet`, and `provenance_status="VERIFIED"`.
- `extract_commenters(post: ProviderPost) -> CommenterExtractionResult`: Must handle provider pagination internally, disclose `extraction_completeness="partial"` if capped by API limits, and never fabricate missing fields.
- `enrich_profile(person: ProviderCommenter) -> ProviderCommenter`: Populate only fields actually returned by the API; leave unavailable fields `None`.

## 3. Rate Limits, Errors & Provenance
- Map transient HTTP `429` / `503` / network timeouts to `RetryablePipelineError` (triggering bounded worker backoff).
- Map `401` / `403` / invalid credentials to permanent `AuthorisedProviderNotConfiguredError`.
- Record exact `provider_name`, `fetched_at`, and `limitations_disclosed` in `DataSourceRecord`.

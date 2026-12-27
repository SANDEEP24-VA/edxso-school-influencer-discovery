# Data Acquisition Feasibility Decision (Milestone 1)

**Date:** 2026-12-26  
**Project:** EDXSO School Influencer Discovery Tool (Architecture v2.2)

---

## 1. Executive Decision

- **LIVE AUTOMATED DISCOVERY: `NO-GO`**
- **MANUAL IMPORT MODE: `GO`**
- **LABELLED DEMO MODE: `GO`**

No authorised live LinkedIn discovery API or licensed third-party data provider is currently configured or contractually provisioned for this workspace. Accordingly, the MVP operates exclusively via **Manual Import Mode** (`USER_ATTESTED`) and **Clearly Labelled Demo Mode** (`SYNTHETIC`), while retaining a disabled, fail-closed `AuthorisedProvider` interface for future production integration.

---

## 2. Detailed Evaluation of Candidate Data Sources

### A. Official LinkedIn APIs
- **Data Provided:** Organization posts, organization page statistics, member profile basics (only with explicit OAuth member consent), and comments on organization-owned posts.
- **Required Permissions:** LinkedIn Partner Program approval (e.g., Community Management API / Marketing Developer Platform) and explicit OAuth 2.0 scopes (`r_organization_social`, `r_liteprofile`, etc.).
- **Phrase-Based Post Discovery:** **Not available** for arbitrary public posts across LinkedIn.
- **Comment Retrieval:** Restricted to organization-owned or authorized member-owned posts; **not available** for arbitrary third-party posts.
- **Profile Information:** Restricted to authenticated/consented members; no unrestricted lookup of arbitrary commenters.
- **Data Storage & Reuse Permissions:** Strictly governed by LinkedIn API Terms of Use; short caching windows; no unauthorized redistribution or scraping fallback.
- **Known Limitations:** Cannot satisfy the end-to-end arbitrary phrase search + third-party commenter extraction workflow without special partner agreements.
- **Implementation Feasibility:** **NO-GO for MVP** (no partner credentials available).

### B. Licensed Third-Party Providers
- **Data Provided:** Varies by vendor; some B2B data providers offer public post/comment or professional profile enrichment APIs.
- **Required Permissions:** Commercial subscription, API key, and an explicit Data Processing Agreement (DPA) / Terms of Service permitting downstream storage and B2B outreach use.
- **Phrase-Based Post Discovery:** Vendor-dependent (often limited or rate-capped).
- **Comment Retrieval:** Vendor-dependent; frequently partial or unavailable for arbitrary posts.
- **Profile Information:** Available in enrichment tiers, subject to vendor licensing.
- **Data Storage & Reuse Permissions:** Paid access does **not** automatically grant permission for persistent storage or B2B outreach reuse; requires explicit contractual verification.
- **Known Limitations:** Cost, vendor ToS restrictions, and coverage gaps.
- **Implementation Feasibility:** **NO-GO for MVP** (no licensed provider provisioned).

### C. User-Supplied LinkedIn Post URLs
- **Data Provided:** Exact post URLs supplied by a user who lawfully viewed them, paired with user-supplied metadata.
- **Required Permissions:** User's own lawful access and attestation of permitted use.
- **Phrase-Based Post Discovery:** Performed manually by the user; backend validates and matches supplied snippets against the search phrase.
- **Comment Retrieval:** Requires user-supplied/exported commenter records (backend never fetches or scrapes user-supplied URLs).
- **Profile Information:** Only what the user lawfully supplies; missing fields remain `NULL`.
- **Data Storage & Reuse Permissions:** Governed by user-attested `authorization_basis` and `permitted_use`, plus configurable retention TTLs.
- **Known Limitations:** Manual step required; extraction completeness is `partial`.
- **Implementation Feasibility:** **GO** (integrated into Manual Import Mode).

### D. Authorised CSV/JSON Imports (`POST /api/v1/imports`)
- **Data Provided:** Structured posts, commenter references, and available profile fields exported lawfully by the user.
- **Required Permissions:** Documented `original_source`, `authorization_basis`, `permitted_use`, and `retrieval_date` per batch.
- **Phrase-Based Post Discovery:** Validated against user-supplied posts in the import batch (explicitly disclosed as user-supplied, never as live discovery).
- **Comment Retrieval:** Complete with respect to the supplied import file.
- **Profile Information:** Nullable fields (`current_role`, `organisation`, `location`, `headline`, `experience_summary`).
- **Data Storage & Reuse Permissions:** `USER_ATTESTED` provenance; subject to retention/deletion governance (`DELETE /api/v1/imports/{id}`).
- **Known Limitations:** Not live automated discovery; relies on user-provided exports.
- **Implementation Feasibility:** **GO (Primary User-Supplied Mode)**.

### E. Clearly Labelled Synthetic Demonstration Data (`data/demo/`)
- **Data Provided:** Deterministic, fully synthetic `"K12 B2B Sales"` dataset (5 posts, cross-post commenters, complete and partial profiles, ambiguous identity case).
- **Required Permissions:** None (synthetic data, no real-world personal data).
- **Phrase-Based Post Discovery:** Deterministic matching against the 5 synthetic posts.
- **Comment Retrieval:** Complete across all 5 synthetic posts.
- **Profile Information:** Synthetic roles, organisations, and headlines spanning target K12 personas.
- **Data Storage & Reuse Permissions:** Unrestricted for local testing and demo; strictly labelled `SYNTHETIC` with reserved `demo://` references (zero fabricated `linkedin.com` URLs).
- **Known Limitations:** Synthetic snapshot only; confidence tier is `N/A`.
- **Implementation Feasibility:** **GO (Primary Offline Demo & Test Mode)**.

---

## 3. Path to Production
To enable live automated discovery in production, provision an approved LinkedIn Partner API or licensed third-party provider with verified DPA/reuse rights, implement its SDK inside `backend/app/providers/authorised_provider.py`, and enable `EDXSO_AUTHORISED_PROVIDER_ENABLED=true`.

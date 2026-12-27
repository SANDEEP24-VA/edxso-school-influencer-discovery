# Kaggle Dataset Suitability Report — LinkedIn Profiles and Jobs Data

**Date:** 2026-12-26  
**Status:** Inspection Complete (No records imported into SQLite; no human labels generated; original download unaltered)  
**Rights & Provenance Clearance:** **NOT CLEARED FOR BENCHMARK USE**  
**Eligibility Classification:** **C. SUITABLE ONLY FOR SOFTWARE TESTING** (not suitable as the primary real-world 6-criterion ranking pilot)

---

## 1. Dataset Identity & Location Gap

- **Expected Location:** `data/eval/real/raw/kaggle_linkedin_profiles/` — **Directory not found** on disk.
- **Actual Observed Location:** `%USERPROFILE%\Downloads\archive (4).zip` (`3,392,259` bytes, timestamp `2026-12-26 16:44:46`), inspected read-only in memory without altering the archive.
- **Extracted File Inventory:** Single CSV file `dump.csv` (`16,848,152` bytes uncompressed).

---

## 2. Source, Version, and Licence Findings

- **Included Metadata:** The archive contains **no** `README.md`, **no** `LICENSE` file, **no** attribution notice, **no** Kaggle dataset URL, and **no** dataset version metadata.
- **Kaggle Uploader Licence vs. Original Source Rights:** Even where a Kaggle page displays a permissive uploader licence badge, this dataset (`memberUrn`, `companyUrn`, `positionId`) originates from LinkedIn member/company profile data. Original LinkedIn terms, member consent, and downstream benchmark redistribution/evaluation rights remain **unverified**.
- **Clearance Decision:** Flagged **NOT CLEARED FOR BENCHMARK USE** until original source provenance, lawful collection basis, and permitted evaluation reuse are verified.

---

## 3. Dataset Size & Duplicate Structure

- **Total Position Rows:** `39,537` (`0` exact duplicate rows; `39,537` unique `positionId` values).
- **Unique People (`memberUrn`):** `6,853` unique `memberUrn` identifiers (`6,402` members have `>1` position row, i.e., multi-position employment history).

---

## 4. Column Inventory & Missing-Value Summary (`27` Columns)

- **Title / Organisation / Location:** `mbrTitle` (0.00% missing, string), `posTitle` (0.00% missing, string), `companyName` (0.01% missing, string), `country` (0.00% missing, string), `mbrLocation` (0.00% missing, string), `mbrLocationCode` (0.37% missing, string), `posLocation` (28.14% missing, string), `posLocationCode` (57.09% missing, string).
- **Employment Dates & Identifiers:** `memberUrn` (0.00% missing), `positionId` (0.00% missing), `companyUrn` (0.00% missing), `companyUrl` (5.28% missing), `startDate` (0.04% missing), `endDate` (22.54% missing), `avgMemberPosDuration` (0.57% missing), `avgCompanyPosDuration` (2.15% missing), unnamed index column `""` (0.00% missing).
- **Network / Demographic Estimates (Not for Ranking):** `ageEstimate` (0.00% missing), `genderEstimate` (10.04% missing), `connectionsCount` (0.00% missing), `followersCount` (0.00% missing), `followable` (0.00% missing), `isPremium` (0.00% missing), `hasPicture` (25.13% missing), `companyFollowerCount` (3.71% missing), `companyHasLogo` (7.92% missing), `companyStaffCount` (2.87% missing).
- **Absent Critical Fields:** No `about` / professional summary, no `experience_description`, no `skills`, no `industry`, no `full_name`, and no `canonical_profile_url` / post-commenter context.

---

## 5. Data Quality Results

- **Geography:** `100%` (`39,537 / 39,537`) `country = 'au'` (Australia only).
- **Data Age:** `startDate` spans `1962-01-01` to `2019-02-01`; `endDate` spans `1970-02-01` to `2019-02-01` (~7+ years old).
- **Industry Field:** Not present (`0` industry column).
- **Education & K12 Coverage (Title/Company Keyword Check Only):**
  - Broad education keywords (`education`, `school`, `k-12`, `k12`, `principal`, `academy`, `edtech`): `2,663` rows / `988` unique `memberUrn`.
  - K12-specific keywords (`k-12`, `k12`, `primary school`, `secondary school`, `high school`, `elementary school`, `school principal`): `46` rows / **`14`** unique `memberUrn`.

---

## 6. Six-Criterion Coverage Assessment

| Criterion | Coverage Assessment |
|---|---|
| 1. School leadership & ownership | **Partial (title-only):** `mbrTitle` / `posTitle` + `companyName` can surface titles like Principal/Director, but ownership/trustee scope is rarely verifiable without `about` or descriptions. |
| 2. Multi-school consulting & advisory | **Very Low:** No `about` or `experience_description` to verify multi-school advisory scope. |
| 3. School decision-maker relationships | **Not Assessable:** No narrative context, posts, or partnership descriptions. |
| 4. Education entrepreneurship | **Very Low:** Title `Founder` + `companyName` lacks K12/edtech venture narrative. |
| 5. K12 B2B commercial relevance | **Very Low:** Without `industry` or experience descriptions, B2B K12 commercial scope cannot be distinguished from general sales. |
| 6. Semantic relevance | **Degraded:** `FieldAwareSemanticEmbedder` loses `experience_summary` and `school_evidence`, operating only on short title/company strings. |

---

## 7. Suitability Decision & Unresolved Issues

- **Decision:** **C. SUITABLE ONLY FOR SOFTWARE TESTING** (and **NOT CLEARED FOR BENCHMARK USE**).
- **Reasons:** (1) Unverified original LinkedIn/source reuse rights and missing licence/README; (2) missing `about`, `experience_description`, `industry`, and `skills` fields; (3) ~2019 Australian-only snapshot with only `14` K12-specific `memberUrn` records.
- Even if rights were cleared, this dataset could not support the full 6-criterion human-labelled pilot (`60–100` K12-relevant profiles); human annotation would still be required for any supplementary use.

---

## 8. Safe Preprocessing Plan (If Cleared for Software Testing Only)

1. Group `dump.csv` rows by `memberUrn` so multi-position rows become one candidate record (preventing person-level duplication).
2. Map fields without demographic estimates (`ageEstimate`, `genderEstimate` excluded):
   - `person_id`: pseudonymous SHA-256 hash of `memberUrn`
   - `query_id` / `search_phrase`: assigned per benchmark query
   - `current_role`: latest `posTitle` (where `endDate` is empty or latest `startDate`)
   - `organisation`: corresponding `companyName`
   - `profile_summary`: `mbrTitle`
   - `experience`: formatted list of `(posTitle, companyName, startDate, endDate)`
   - `location`: `mbrLocation` / `country`
   - `source_reference`: `kaggle:linkedin_profiles_jobs_data:<memberUrn_hash>`
   - `provenance`: `UNVERIFIED`
   - `dataset_version`: recorded Kaggle version once verified
3. Do not assign human labels automatically and do not alter the original `archive (4).zip`.

---

## 9. Recommended Next Action

1. **Do not** use `dump.csv` as our primary real-world benchmark dataset.
2. Source a compliant, licence-cleared K12/education dataset (or user-attested/authorised exports with role, headline, organisation, and experience summaries) containing at least `60–100` K12-relevant + hard-negative profiles, then run the Milestone 2 blinded annotation workflow (`edxso eval prepare-packets`).

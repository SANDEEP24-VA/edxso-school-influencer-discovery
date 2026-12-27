# Kaggle Dataset Suitability Report — LinkedIn Dataset (`heet9022/linkedin-dataset`)

**Date:** 2026-12-26  
**Status:** Read-Only Inspection Complete (No DB ingestion; no human labels; original archive unaltered)  
**Provenance Clearance:** **NOT CLEARED FOR BENCHMARK USE**  
**Eligibility Classification:** **C. SUITABLE ONLY FOR SOFTWARE TESTING** (and **not** suitable for genuine EDXSO K12 target-domain outreach evaluation)

---

## 1. Dataset Details & Location Gap

- **Kaggle URL:** `https://www.kaggle.com/datasets/heet9022/linkedin-dataset` (uploader: `heet9022` / Heet Sakaria)
- **Expected Local Location:** `data/eval/real/raw/kaggle_linkedin_summaries/` — **Directory not found** on disk.
- **Actual Observed Location:** `%USERPROFILE%\Downloads\archive (5).zip` (`427,025` bytes, `2026-12-26 16:54:56`), inspected read-only in memory.
- **Contained File:** `linkedin.csv` (`1,568,561` bytes uncompressed; CSV format).

---

## 2. Dataset Size, Column Inventory & Missing-Value Analysis

- **Total Rows:** `1,251` (`0` exact duplicate rows)
- **Unique `linkedin` URLs:** `1,224` (`27` duplicate profile URLs across rows; `1,209` approximate unique `(Name, location, summary_prefix)` entries)

| Column | Type | Missing Count / % | Availability |
|---|---|---|---|
| `index` | int/str | 0 / 1,251 (0.00%) | 100.00% |
| `category` | str | 0 / 1,251 (0.00%) | 100.00% (used as industry/domain label; 50 `"Education"` rows) |
| `linkedin` | str (URL) | 0 / 1,251 (0.00%) | 100.00% |
| `profile_picture` | str (URL) | 12 / 1,251 (0.96%) | 99.04% |
| `Name` | str | 12 / 1,251 (0.96%) | 99.04% |
| `position` | str | 12 / 1,251 (0.96%) | 99.04% (current role/headline) |
| `location` | str | 12 / 1,251 (0.96%) | 99.04% (India-focused: Mumbai 110, Bengaluru 74, etc.) |
| `Experience` | str | 25 / 1,251 (2.00%) | 98.00% (employment history / organisation text) |
| `description` | str | 581 / 1,251 (46.44%) | 53.56% (professional summary) |
| `skills` | str | 438 / 1,251 (35.01%) | 64.99% |
| `clean_skills` | str | 0 / 1,251 (0.00%) | 100.00% |

---

## 3. Profile Quality & General Signal Availability

- **Richness vs. Previous Dataset:** Substantially richer than `dump.csv` (`archive (4).zip`): `99.04%` have `position`, `98.00%` have `Experience`, `53.56%` have `description`, and `64.99%` have `skills`.
- **General Professional Signals (Keyword Scan Across Text):**
  - Leadership terms: `248 / 1,251`
  - Consultancy/advisory terms: `162 / 1,251`
  - Entrepreneurship/founder terms: `52 / 1,251`

---

## 4. Target-Domain (K12 School Ecosystem) Coverage

- **Broad Education Mentions:** `138 / 1,251` profiles mention general education/academic terms (`50` rows in `category = "Education"`).
- **K12-Specific Mentions:** Only **`3 / 1,251`** profiles contain K12-specific terms (`k-12`, `k12`, `primary school`, `secondary school`, `high school`, `elementary school`, `cbse`, `icse`, `school principal`).
- **Six-Criterion K12 Evidence Breakdown (Excluding Generic Titles like `Manager`/`Director`):**
  - School leadership & ownership: `0 / 1,251`
  - Multi-school consulting & advisory: `0 / 1,251`
  - School decision-maker relationships: `0 / 1,251`
  - Education entrepreneurship: `0 / 1,251`
  - K12 B2B commercial relevance: `0 / 1,251`
  - Semantic relevance: Can be evaluated on general `position` + `Experience` + `description` text, but lacks K12 positive examples.

---

## 5. Licence, Provenance & Privacy Concerns

- **Archive Contents:** No `README`, no `LICENSE` file, and no collection-permission documentation are included in `archive (5).zip`.
- **Underlying Source Rights:** Public descriptions of `heet9022/linkedin-dataset` indicate scraped LinkedIn profile data intended for NLP/classification experiments. A Kaggle listing does **not** grant original LinkedIn or member reuse rights for human annotation or commercial/outreach AI evaluation.
- **Privacy Concerns:** `linkedin.csv` contains real personal identifiers (`Name`, `linkedin` profile URLs, `profile_picture` URLs) across `1,224` unique individuals. It must **never** be committed to Git or exposed in reports.
- **Clearance Status:** **NOT CLEARED FOR BENCHMARK USE**.

---

## 6. Suitability Decision: Profile-Text Ranking vs. K12 Outreach Evaluation

- **Classification:** **C. SUITABLE ONLY FOR SOFTWARE TESTING** (and **NOT CLEARED FOR BENCHMARK USE**).
- **Profile-Text Ranking vs. K12 Outreach Evaluation:**
  - While `linkedin.csv` has enough narrative fields (`position`, `Experience`, `description`, `skills`) to exercise *generic* profile-text ranking mechanics in software tests, **only `3` of `1,251` profiles** even mention K12 terms and **`0`** show explicit evidence across our five K12-specific outreach criteria.
  - Therefore, evaluating MiniLM + Qwen3 on this dataset would test general occupation/keyword filtering rather than **EDXSO's actual K12 school-network outreach relevance**.

---

## 7. Exact Next Actions

1. **Do not** preprocess, annotate, or import `archive (5).zip` into the production database or real-world benchmark.
2. Curate `60–100` **compliant, licence-cleared** K12 education ecosystem profiles (e.g. from user-attested/authorised institutional exports or consented pilot outreach records with role, headline, organisation, and experience summaries) so all 6 K12 criteria have genuine positive and hard-negative examples.
3. Once curated in `data/eval/real/`, run `edxso eval prepare-packets` for blind two-annotator human labelling.

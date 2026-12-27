# EDXSO Human Annotation Protocol (`eval_pilot_v2`)

## 1. Purpose & AI-Blinding Rule
This protocol governs independent human evaluation of candidate profiles for the EDXSO School Influencer Discovery Tool.
- **Strict Blinding:** Reviewers **must not** view AI relevance scores, MiniLM similarity scores, Qwen3 classifications, AI explanations, model ranks, or the other reviewer's assessments before submitting their completed annotation packet.
- **Identity Visibility Note:** This is **AI-blinded** annotation (not identity-blinded): candidate names, roles, headlines, organisations, and permitted source references remain visible so reviewers can judge real-world K12 ecosystem relevance.

## 2. Overall Relevance Grades
Assign exactly one overall grade per `(query_id, person_id)` case:
- `0` (`NOT_RELEVANT`): Sufficient profile information exists, and the candidate is clearly not relevant to K12 school-network outreach (e.g., non-K12 software engineer).
- `1` (`WEAKLY_RELEVANT`): Indirect or peripheral K12 relevance without clear school-network decision or advisory reach.
- `2` (`RELEVANT`): Relevant K12 ecosystem professional (school leadership, multi-school advisory, or K12 B2B commercial role).
- `3` (`STRONGLY_RELEVANT`): High-priority school-network influencer (e.g., multi-school founder/trustee, senior principal, or school-group procurement/partnership leader).
- `INSUFFICIENT_INFORMATION`: Available profile fields lack enough evidence to judge relevance. **Never convert `INSUFFICIENT_INFORMATION` to `0`.**

## 3. Six Criterion-Level Assessments
For every case, label all six criteria as:
- `SUPPORTED`: Clear positive evidence in the provided source fields. **Must include at least one `evidence_refs` entry** (e.g., `profile.current_role`, `profile.headline`).
- `NOT_SUPPORTED`: Sufficient relevant profile information was examined, and it does not support this criterion.
- `NOT_ASSESSABLE`: Profile information is missing or too sparse to assess this criterion. **Never classify missing information as `NOT_SUPPORTED`.**

The six criteria are:
1. `school_leadership_and_ownership` — School leadership and ownership
2. `multi_school_consulting_and_advisory` — Multi-school consulting and advisory
3. `school_decision_maker_relationships` — School decision-maker relationships
4. `education_entrepreneurship` — Education entrepreneurship
5. `k12_b2b_commercial_relevance` — K12 B2B commercial relevance
6. `semantic_relevance` — Semantic relevance to the search phrase

## 4. Illustrative Examples (Synthetic — Not Real Benchmark Data)
- **Example A (Illustrative — `grade = 3`):** Role `"Managing Trustee & Founder"`, Organisation `"Illustrative Vidya Mandir Group (5 K12 Schools)"` → `school_leadership_and_ownership = SUPPORTED` (`evidence_refs: ["profile.current_role"]`), `overall_relevance_grade = 3`.
- **Example B (Illustrative — `grade = INSUFFICIENT_INFORMATION`):** Role `null`, Headline `null`, Organisation `null` → all 6 criteria `NOT_ASSESSABLE`, `overall_relevance_grade = "INSUFFICIENT_INFORMATION"`.

## 5. Completing & Returning a Packet
1. Receive your blinded packet (e.g. `blinded_<dataset>_<version>_reviewer_a.json`) generated via `edxso eval prepare-packets`.
2. Fill `overall_relevance_grade`, all 6 `criterion_assessments`, `supporting_evidence_refs`, and `rationale` without altering `annotation_case_id`, `query_id`, `person_id`, `benchmark_dataset_id`, or `dataset_version`.
3. Validate locally with `edxso eval validate-annotations --file <submission> --reference <packet>`.

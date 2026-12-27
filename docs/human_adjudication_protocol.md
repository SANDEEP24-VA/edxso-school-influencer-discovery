# EDXSO Human Adjudication Protocol (`eval_pilot_v2`)

## 1. Objective
Resolve disagreements between two independent human reviewers (`Reviewer A` and `Reviewer B`) while preserving both original submissions as immutable audit records.

## 2. Identifying Disagreements
Run:
```bash
edxso eval disagreements --reviewer-a <sub_a.json> --reviewer-b <sub_b.json> --reference <packet_a.json>
```
A case is flagged if Reviewer A and Reviewer B differ on `overall_relevance_grade` or on any of the six `criterion_assessments` labels.

## 3. Adjudication Rules
1. **Inspect Both Original Records & Source Evidence:** Review Reviewer A's grade/criteria/rationale, Reviewer B's grade/criteria/rationale, and the blinded source profile fields.
2. **Never Overwrite Originals:** Original submissions in `data/eval/submissions/` are immutable. Adjudicated decisions are written separately to `data/eval/adjudications/adjudications.json`.
3. **Preserve `INSUFFICIENT_INFORMATION`:** Do not force an `INSUFFICIENT_INFORMATION` case into `0` (`NOT_RELEVANT`) unless legitimate source evidence in the packet clearly resolves it.
4. **No Silent Majority Voting:** Every disagreement requires an explicit `adjudicator_id`, `adjudicated_at` timestamp, `final_overall_relevance_grade`, all 6 `final_criterion_assessments` (with `evidence_refs` for any `SUPPORTED` criterion), and `adjudication_rationale`.

## 4. Recording & Exporting Adjudicated Labels
1. Record a decision:
   ```bash
   edxso eval adjudicate --reviewer-a <sub_a.json> --reviewer-b <sub_b.json> --case-id <case_id> --adjudicator-id <adj_id> --decision-file <decision.json>
   ```
2. Export the final agreed + adjudicated gold-standard dataset:
   ```bash
   edxso eval export-adjudicated --reviewer-a <sub_a.json> --reviewer-b <sub_b.json> --output data/eval/real/final_adjudicated.json
   ```
   Export fails if any disagreement case remains unresolved.

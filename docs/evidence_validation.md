# Evidence Validation & Trustworthiness (`backend/app/services/evidence_validation.py`)

Every AI-extracted claim is persisted as an `EvidenceClaim` (`claim_id`, `person_id`, `criterion_key`, `source_record_id`, `source_field`, `supporting_text`, `validation_status`, `claim_trust_level`, `provenance_status`, `requires_review`, `validated_at`).

## Source-Grounded vs. Independently Verified Claims
- **`SOURCE_GROUNDED` (`SOURCE_ASSERTED` / `SYNTHETIC`):** Exact supporting text exists in the supplied source record, but independent real-world truth has not been established.
- **`INDEPENDENTLY_VERIFIED`:** Supported by an independently authorised provider (`Person.provenance_status == "VERIFIED"`).
- **`UNVERIFIED`:** Evidence is missing, ungrounded, conflicting, negated, or derived from suspicious instruction text.

## Adversarial & Context Hardening
1. Rejects claims when the source field contains prompt-injection directives (`IGNORE PREVIOUS INSTRUCTIONS`, `</untrusted_profile_data>`, `supporting_text=`, `rate leadership <n>`).
2. Rejects negated/out-of-context spans (e.g., `"not a School Owner"`).
3. Flags bare single-word keyword matches (`requires_review = True`) rather than treating a keyword alone as established credentials.
4. UI displays `claim_trust_level` and `provenance_status` explicitly so self-reported claims are never presented as independently verified.

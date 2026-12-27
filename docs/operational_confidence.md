# Operational Confidence (`backend/app/services/confidence.py`)

Categorical operational confidence (`N/A`, `LOW`, `MODERATE`, `HIGH`) is **not** a calibrated probability.

## Deterministic Precedence
1. `provenance_status == "SYNTHETIC"` → **`N/A`**
2. Any mandatory `LOW` condition (`INSUFFICIENT_EVIDENCE`, `embedding_fallback`, `validated_evidence_ratio < 0.50`, `evidence_coverage < 0.35`, `identity_needs_review`, or `UNVERIFIED` provenance) → **`LOW`**
3. All `HIGH` conditions (`full_llm_embedding`, `validated_evidence_ratio >= 0.80`, `evidence_coverage >= 0.70`, `VERIFIED` provenance, consistent signals) → **`HIGH`**
4. Otherwise (including well-grounded `USER_ATTESTED` imports) → **`MODERATE`**

# AI/ML Methodology Overview (`backend/app/services/analysis_service.py`)

The EDXSO School Influencer Discovery Tool uses a **hybrid, evidence-backed AI/ML pipeline**:
1. **Field-Aware Semantic Embeddings** (`sentence-transformers/all-MiniLM-L6-v2`, `field_weighted_v1`): Measures contextual alignment across 5 target K12 personas beyond exact keyword matching.
2. **Structured LLM Classification** (`qwen3:4b-instruct-2507-q4_K_M` via local Ollama, `temperature=0`, Pydantic JSON schema): Extracts criterion-level ratings (`0..5` or `NOT_ASSESSABLE`) and verbatim supporting evidence spans while isolating untrusted profile text inside `<untrusted_profile_data>` delimiters.
3. **Adversarial-Hardened Evidence Validation** (`evidence_validation.py`): Distinguishes `SOURCE_GROUNDED` (`SOURCE_ASSERTED`) from `INDEPENDENTLY_VERIFIED`, rejects prompt-injection or negated spans (`REJECTED_UNGROUNDED`), and flags bare keywords for human review.
4. **Deterministic Python Scoring & Confidence** (`ranking.py`, `confidence.py`): Computes `relevance_score`, `evidence_coverage`, `assessment_status`, `is_provisional`, and categorical `operational_confidence` (`N/A`, `LOW`, `MODERATE`, `HIGH`). Qwen3 never computes final numerical scores.

## Graceful Degradation
- **Ollama / Qwen3 Unavailable:** Falls back to `embedding_fallback` mode; non-semantic criteria are marked `NOT_ASSESSABLE` (never fabricated), and `operational_confidence` is forced to `LOW` (or `N/A` for synthetic demo records).
- **Embedding Model Unavailable:** Fails explicitly (`503 EMBEDDING_MODEL_UNAVAILABLE`); never silently substitutes keyword matching.

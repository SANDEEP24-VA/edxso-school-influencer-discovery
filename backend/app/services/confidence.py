from dataclasses import dataclass


ALLOWED_CONFIDENCE_TIERS = ("LOW", "MODERATE", "HIGH", "N/A")
ALLOWED_PROVENANCE_STATUSES = ("VERIFIED", "USER_ATTESTED", "UNVERIFIED", "SYNTHETIC")


@dataclass(slots=True)
class ConfidenceDecision:
    tier: str  # N/A | LOW | HIGH | MODERATE
    reason: str


def compute_operational_confidence(
    *,
    provenance_status: str,
    assessment_status: str,
    analysis_mode: str,
    validated_evidence_ratio: float,
    evidence_coverage: float,
    identity_needs_review: bool,
    signals_consistent: bool = True,
) -> ConfidenceDecision:
    """Deterministic operational confidence tier (never a calibrated probability).

    Precedence:
    1. SYNTHETIC -> N/A
    2. Any mandatory LOW condition -> LOW
    3. All HIGH conditions satisfied -> HIGH
    4. Otherwise -> MODERATE
    """
    if provenance_status == "SYNTHETIC":
        return ConfidenceDecision(tier="N/A", reason="Synthetic demonstration record.")

    # Mandatory LOW conditions
    if assessment_status == "INSUFFICIENT_EVIDENCE":
        return ConfidenceDecision(tier="LOW", reason="Insufficient evidence to assess criteria.")
    if analysis_mode == "embedding_fallback":
        return ConfidenceDecision(tier="LOW", reason="Degraded embedding-only fallback mode.")
    if validated_evidence_ratio < 0.50:
        return ConfidenceDecision(tier="LOW", reason="Validated evidence ratio below 0.50.")
    if evidence_coverage < 0.35:
        return ConfidenceDecision(tier="LOW", reason="Evidence coverage below 0.35.")
    if identity_needs_review:
        return ConfidenceDecision(tier="LOW", reason="Unresolved identity or conflicting profile fields.")
    if provenance_status == "UNVERIFIED":
        return ConfidenceDecision(tier="LOW", reason="Record provenance is UNVERIFIED.")

    # Mandatory HIGH conditions
    if (
        analysis_mode == "full_llm_embedding"
        and validated_evidence_ratio >= 0.80
        and evidence_coverage >= 0.70
        and provenance_status == "VERIFIED"
        and signals_consistent
    ):
        return ConfidenceDecision(
            tier="HIGH",
            reason="Verified provenance, full LLM+Embedding mode, >=80% grounded evidence, >=70% coverage.",
        )

    return ConfidenceDecision(
        tier="MODERATE",
        reason="Moderate operational confidence (e.g., USER_ATTESTED provenance or partial coverage/grounding).",
    )

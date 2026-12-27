from dataclasses import dataclass, field

from app.ml.embedder import SemanticProfileResult
from app.ml.qwen_classifier import ExtractedCriterionOutput, LLMClassificationResponse
from app.models.entities import DataSourceRecord, Person
from app.services.evidence_validation import ValidatedClaimResult, validate_claim_against_person

RUBRIC_VERSION = "rubric_v2.2"

DEFAULT_CRITERION_WEIGHTS: dict[str, int] = {
    "leadership": 25,
    "consulting": 25,
    "relationships": 15,
    "entrepreneurship": 15,
    "commercial": 10,
    "semantic": 10,
}

CRITERION_ORDER: tuple[str, ...] = (
    "leadership",
    "consulting",
    "relationships",
    "entrepreneurship",
    "commercial",
    "semantic",
)


@dataclass(slots=True)
class CriterionAssessment:
    criterion_key: str
    weight: int
    assessment_status: str  # ASSESSED | NOT_ASSESSABLE
    rating: int | None  # 0..5 if ASSESSED else None
    available_fields: list[str]
    sufficiency_reason: str
    validation_status: str  # VERIFIED | NOT_APPLICABLE | DEGRADED | REJECTED_UNGROUNDED
    supporting_text: str | None = None


@dataclass(slots=True)
class RankingEvaluationResult:
    relevance_score: float | None
    evidence_coverage: float
    assessment_status: str  # SUFFICIENTLY_ASSESSED | PARTIALLY_ASSESSED | INSUFFICIENT_EVIDENCE
    is_provisional: bool
    semantic_agg_score: float | None
    validated_evidence_ratio: float
    analysis_mode: str  # full_llm_embedding | embedding_fallback | llm_only | failed
    criterion_assessments: dict[str, dict]
    validated_claims: list[ValidatedClaimResult] = field(default_factory=list)
    explanation: str = ""


def _present_fields(person: Person) -> list[str]:
    fields = ("current_role", "organisation", "location", "headline", "about", "experience_summary")
    return [f for f in fields if getattr(person, f, None)]


def check_criterion_sufficiency(person: Person, criterion_key: str, semantic: SemanticProfileResult | None) -> tuple[bool, str]:
    """Minimum evidence sufficiency rules before SCORE_ZERO or positive rating can be assigned."""
    has_role = bool(person.current_role)
    has_org = bool(person.organisation)
    has_headline = bool(person.headline)
    has_exp = bool(person.experience_summary)
    has_about = bool(person.about)

    if criterion_key in ("leadership", "entrepreneurship", "commercial"):
        ok = has_role and (has_org or has_headline or has_exp)
        return ok, (
            "Sufficient role and context fields present."
            if ok
            else "Requires current_role plus organisation, headline, or experience_summary."
        )

    if criterion_key == "consulting":
        ok = has_headline or has_exp or (has_role and has_org)
        return ok, (
            "Sufficient advisory context fields present."
            if ok
            else "Requires headline, experience_summary, or current_role + organisation."
        )

    if criterion_key == "relationships":
        ok = has_exp or has_about or has_headline
        return ok, (
            "Sufficient narrative context fields present."
            if ok
            else "Requires experience_summary, about, or headline."
        )

    if criterion_key == "semantic":
        ok = semantic is not None and semantic.status == "ASSESSED" and semantic.semantic_rating is not None
        return ok, (
            "Sufficient multi-field text for semantic embedding."
            if ok
            else "Insufficient non-empty fields or tokens for semantic embedding."
        )

    return False, "Unknown criterion."


def _span_overlaps(field_name: str, text: str, used_spans: list[tuple[str, str]]) -> bool:
    norm = " ".join(text.split()).strip().lower()
    if not norm:
        return False
    for used_field, used_norm in used_spans:
        if used_field == field_name and (norm in used_norm or used_norm in norm):
            return True
    return False


def evaluate_and_rank_person(
    *,
    person: Person,
    source_record: DataSourceRecord | None,
    semantic: SemanticProfileResult | None,
    llm_response: LLMClassificationResponse | None,
    weights: dict[str, int] | None = None,
    analysis_mode: str = "full_llm_embedding",
) -> RankingEvaluationResult:
    """Compute deterministic 6-criterion assessment, R, Cov, and evidence-backed explanation."""
    w = weights or DEFAULT_CRITERION_WEIGHTS
    avail_fields = _present_fields(person)
    assessments: dict[str, CriterionAssessment] = {}
    validated_claims: list[ValidatedClaimResult] = []
    used_spans: list[tuple[str, str]] = []

    llm_by_key: dict[str, ExtractedCriterionOutput] = {}
    if llm_response:
        for item in llm_response.criteria:
            if item.criterion_key not in llm_by_key:
                llm_by_key[item.criterion_key] = item

    # Evaluate the 5 LLM-assisted criteria
    for key in ("leadership", "consulting", "relationships", "entrepreneurship", "commercial"):
        sufficient, reason = check_criterion_sufficiency(person, key, semantic)

        if llm_response is None or analysis_mode == "embedding_fallback":
            assessments[key] = CriterionAssessment(
                criterion_key=key,
                weight=w[key],
                assessment_status="NOT_ASSESSABLE",
                rating=None,
                available_fields=avail_fields,
                sufficiency_reason="LLM unavailable (embedding_fallback mode); non-semantic criterion not assessed.",
                validation_status="DEGRADED",
            )
            continue

        if not sufficient:
            assessments[key] = CriterionAssessment(
                criterion_key=key,
                weight=w[key],
                assessment_status="NOT_ASSESSABLE",
                rating=None,
                available_fields=avail_fields,
                sufficiency_reason=reason,
                validation_status="NOT_APPLICABLE",
            )
            continue

        llm_item = llm_by_key.get(key)
        if not llm_item or llm_item.detection_status == "NOT_ASSESSABLE":
            assessments[key] = CriterionAssessment(
                criterion_key=key,
                weight=w[key],
                assessment_status="NOT_ASSESSABLE",
                rating=None,
                available_fields=avail_fields,
                sufficiency_reason="Classifier returned NOT_ASSESSABLE.",
                validation_status="NOT_APPLICABLE",
            )
            continue

        if llm_item.detection_status == "NOT_SUPPORTED":
            assessments[key] = CriterionAssessment(
                criterion_key=key,
                weight=w[key],
                assessment_status="ASSESSED",
                rating=0,
                available_fields=avail_fields,
                sufficiency_reason=reason,
                validation_status="VERIFIED",
            )
            continue

        # SUPPORTED or CONFLICTING_EVIDENCE -> validate evidence span
        claim_res = validate_claim_against_person(
            person=person,
            source_record=source_record,
            item=llm_item,
        )
        validated_claims.append(claim_res)

        if claim_res.validation_status != "VERIFIED":
            assessments[key] = CriterionAssessment(
                criterion_key=key,
                weight=w[key],
                assessment_status="NOT_ASSESSABLE",
                rating=None,
                available_fields=avail_fields,
                sufficiency_reason=f"Evidence claim {claim_res.validation_status}; excluded from score.",
                validation_status=claim_res.validation_status,
            )
            continue

        # Anti-double-counting check
        if _span_overlaps(claim_res.source_field, claim_res.supporting_text, used_spans):
            assessments[key] = CriterionAssessment(
                criterion_key=key,
                weight=w[key],
                assessment_status="NOT_ASSESSABLE",
                rating=None,
                available_fields=avail_fields,
                sufficiency_reason="Evidence span already counted toward a higher-priority criterion (anti-double-counting).",
                validation_status="REJECTED_DOUBLE_COUNT",
            )
            continue

        used_spans.append((claim_res.source_field, " ".join(claim_res.supporting_text.split()).lower()))
        rating = llm_item.suggested_rating if llm_item.suggested_rating is not None else 3
        assessments[key] = CriterionAssessment(
            criterion_key=key,
            weight=w[key],
            assessment_status="ASSESSED",
            rating=max(0, min(5, rating)),
            available_fields=avail_fields,
            sufficiency_reason=reason,
            validation_status="VERIFIED",
            supporting_text=claim_res.supporting_text,
        )

    # Evaluate Criterion 6: Semantic professional relevance (10%)
    sem_sufficient, sem_reason = check_criterion_sufficiency(person, "semantic", semantic)
    if sem_sufficient and semantic is not None and semantic.semantic_rating is not None:
        assessments["semantic"] = CriterionAssessment(
            criterion_key="semantic",
            weight=w["semantic"],
            assessment_status="ASSESSED",
            rating=semantic.semantic_rating,
            available_fields=semantic.present_fields,
            sufficiency_reason=sem_reason,
            validation_status="VERIFIED",
        )
    else:
        assessments["semantic"] = CriterionAssessment(
            criterion_key="semantic",
            weight=w["semantic"],
            assessment_status="NOT_ASSESSABLE",
            rating=None,
            available_fields=avail_fields,
            sufficiency_reason=sem_reason,
            validation_status="NOT_APPLICABLE",
        )

    assessed = [a for a in assessments.values() if a.assessment_status == "ASSESSED" and a.rating is not None]
    assessed_weight_sum = sum(a.weight for a in assessed)

    if assessed_weight_sum == 0:
        relevance_score = None
        evidence_coverage = 0.0
        assessment_status = "INSUFFICIENT_EVIDENCE"
        is_provisional = True
    else:
        weighted_sum = sum(a.weight * (a.rating / 5.0) for a in assessed if a.rating is not None)
        relevance_score = round(100.0 * weighted_sum / assessed_weight_sum, 2)
        evidence_coverage = round(assessed_weight_sum / 100.0, 4)
        is_provisional = evidence_coverage < 0.50
        assessment_status = "PARTIALLY_ASSESSED" if is_provisional else "SUFFICIENTLY_ASSESSED"

    if validated_claims:
        verified_n = sum(1 for c in validated_claims if c.validation_status == "VERIFIED")
        validated_ratio = round(verified_n / len(validated_claims), 4)
    else:
        validated_ratio = 1.0 if assessment_status != "INSUFFICIENT_EVIDENCE" else 0.0

    # Build concise, evidence-backed explanation
    if assessment_status == "INSUFFICIENT_EVIDENCE":
        explanation = "Insufficient reliable profile information to assess K12 school-ecosystem relevance."
    else:
        matched_parts = [
            f"{a.criterion_key} ({a.rating}/5)"
            for a in assessed
            if (a.rating or 0) > 0
        ]
        if matched_parts:
            prefix = "Provisional match — " if is_provisional else "Matched on "
            explanation = f"{prefix}{', '.join(matched_parts)} [Coverage: {int(evidence_coverage * 100)}%]."
        else:
            explanation = f"Examined available profile fields; no qualifying K12 school-ecosystem indicators found [Coverage: {int(evidence_coverage * 100)}%]."

    assessments_json = {
        k: {
            "weight": v.weight,
            "assessment_status": v.assessment_status,
            "rating": v.rating,
            "available_fields": v.available_fields,
            "sufficiency_reason": v.sufficiency_reason,
            "validation_status": v.validation_status,
            "supporting_text": v.supporting_text,
        }
        for k, v in assessments.items()
    }

    return RankingEvaluationResult(
        relevance_score=relevance_score,
        evidence_coverage=evidence_coverage,
        assessment_status=assessment_status,
        is_provisional=is_provisional,
        semantic_agg_score=semantic.semantic_agg_score if semantic else None,
        validated_evidence_ratio=validated_ratio,
        analysis_mode=analysis_mode,
        criterion_assessments=assessments_json,
        validated_claims=validated_claims,
        explanation=explanation,
    )

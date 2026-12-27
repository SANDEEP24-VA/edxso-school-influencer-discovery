import pytest

from app.ml.embedder import SemanticProfileResult
from app.ml.qwen_classifier import ExtractedCriterionOutput, LLMClassificationResponse
from app.models.entities import DataSourceRecord, Person
from app.services.confidence import compute_operational_confidence
from app.services.evidence_validation import validate_claim_against_person
from app.services.ranking import evaluate_and_rank_person


def _person(**kwargs) -> Person:
    defaults = {
        "id": "p-1",
        "search_run_id": "run-1",
        "data_source_record_id": "ds-1",
        "full_name": "Radhika Nair",
        "current_role": "Independent K12 School Consultant",
        "organisation": "Nair Education Advisory",
        "location": "Bengaluru",
        "headline": "Former Principal | Advising 14 K12 schools",
        "about": None,
        "experience_summary": "12 years CBSE School Principal; advises trusts on EdTech.",
        "provenance_status": "USER_ATTESTED",
        "identity_needs_review": False,
        "conflicting_fields": {},
    }
    defaults.update(kwargs)
    return Person(**defaults)


def _ds(**kwargs) -> DataSourceRecord:
    defaults = {
        "id": "ds-1",
        "search_run_id": "run-1",
        "provider_name": "manual_import_provider",
        "source_mode": "manual_import",
        "provenance_status": "USER_ATTESTED",
        "extraction_completeness": "partial",
    }
    defaults.update(kwargs)
    return DataSourceRecord(**defaults)


def _sem(rating: int | None = 4, status: str = "ASSESSED") -> SemanticProfileResult:
    return SemanticProfileResult(
        status=status,
        persona_similarities={"school_leadership_ownership": 0.72} if status == "ASSESSED" else {},
        semantic_agg_score=0.68 if status == "ASSESSED" else None,
        semantic_rating=rating,
        present_fields=["current_role", "headline"] if status == "ASSESSED" else [],
        renormalized_weights={"current_role": 0.55, "headline": 0.45} if status == "ASSESSED" else {},
        embedding_model_id="fake",
        preprocessing_version="field_weighted_v1",
        persona_reference_version="persona_taxonomy_v1",
        vector_dim=6,
    )


def test_evidence_validation_verified_and_rejected_ungrounded():
    person = _person()
    ds = _ds()

    valid_item = ExtractedCriterionOutput(
        criterion_key="leadership",
        detection_status="SUPPORTED",
        suggested_rating=3,
        supporting_claim="Former Principal",
        source_field="headline",
        supporting_text="Former Principal",
    )
    res_ok = validate_claim_against_person(person=person, source_record=ds, item=valid_item)
    assert res_ok.validation_status == "VERIFIED"

    hallucinated_item = ExtractedCriterionOutput(
        criterion_key="leadership",
        detection_status="SUPPORTED",
        suggested_rating=5,
        supporting_claim="Owns 20 schools",
        source_field="headline",
        supporting_text="Owner of 20 international schools",
    )
    res_bad = validate_claim_against_person(person=person, source_record=ds, item=hallucinated_item)
    assert res_bad.validation_status == "REJECTED_UNGROUNDED"

    # Unavailable source record
    res_no_src = validate_claim_against_person(person=person, source_record=None, item=valid_item)
    assert res_no_src.validation_status == "NOT_AVAILABLE"


def test_empty_profile_returns_null_relevance_and_insufficient_evidence():
    empty_person = _person(
        current_role=None,
        organisation=None,
        location=None,
        headline=None,
        about=None,
        experience_summary=None,
    )
    res = evaluate_and_rank_person(
        person=empty_person,
        source_record=_ds(),
        semantic=_sem(rating=None, status="INSUFFICIENT_EVIDENCE"),
        llm_response=None,
        analysis_mode="full_llm_embedding",
    )
    assert res.relevance_score is None
    assert res.evidence_coverage == 0.0
    assert res.assessment_status == "INSUFFICIENT_EVIDENCE"
    assert res.is_provisional is True


def test_ranking_math_assessed_denominator_and_anti_double_counting():
    person = _person()
    ds = _ds()
    # Both leadership and consulting cite the EXACT same span -> consulting must be rejected for double-counting
    llm_resp = LLMClassificationResponse(
        criteria=[
            ExtractedCriterionOutput(
                criterion_key="leadership",
                detection_status="SUPPORTED",
                suggested_rating=3,
                supporting_claim="Former Principal",
                source_field="headline",
                supporting_text="Former Principal",
            ),
            ExtractedCriterionOutput(
                criterion_key="consulting",
                detection_status="SUPPORTED",
                suggested_rating=4,
                supporting_claim="Duplicate span",
                source_field="headline",
                supporting_text="Former Principal",
            ),
            ExtractedCriterionOutput(
                criterion_key="relationships",
                detection_status="NOT_SUPPORTED",
                suggested_rating=0,
            ),
            ExtractedCriterionOutput(
                criterion_key="entrepreneurship",
                detection_status="NOT_SUPPORTED",
                suggested_rating=0,
            ),
            ExtractedCriterionOutput(
                criterion_key="commercial",
                detection_status="NOT_ASSESSABLE",
            ),
        ]
    )
    res = evaluate_and_rank_person(
        person=person,
        source_record=ds,
        semantic=_sem(rating=4),
        llm_response=llm_resp,
        analysis_mode="full_llm_embedding",
    )
    # Assessed criteria: leadership (25, rating 3), relationships (15, rating 0), entrepreneurship (15, rating 0), semantic (10, rating 4)
    # Sum(W) = 25 + 15 + 15 + 10 = 65 -> Cov = 0.65 >= 0.50 (is_provisional=False)
    # R = 100 * (25*(3/5) + 0 + 0 + 10*(4/5)) / 65 = 100 * (15 + 8) / 65 = 35.38
    assert res.criterion_assessments["consulting"]["validation_status"] == "REJECTED_DOUBLE_COUNT"
    assert res.evidence_coverage == 0.65
    assert res.is_provisional is False
    assert res.assessment_status == "SUFFICIENTLY_ASSESSED"
    assert res.relevance_score == 35.38


def test_operational_confidence_precedence():
    # 1. Synthetic -> N/A
    assert compute_operational_confidence(
        provenance_status="SYNTHETIC",
        assessment_status="SUFFICIENTLY_ASSESSED",
        analysis_mode="full_llm_embedding",
        validated_evidence_ratio=1.0,
        evidence_coverage=1.0,
        identity_needs_review=False,
    ).tier == "N/A"

    # 2. Mandatory LOW conditions
    assert compute_operational_confidence(
        provenance_status="VERIFIED",
        assessment_status="PARTIALLY_ASSESSED",
        analysis_mode="embedding_fallback",
        validated_evidence_ratio=1.0,
        evidence_coverage=0.80,
        identity_needs_review=False,
    ).tier == "LOW"

    assert compute_operational_confidence(
        provenance_status="VERIFIED",
        assessment_status="SUFFICIENTLY_ASSESSED",
        analysis_mode="full_llm_embedding",
        validated_evidence_ratio=0.40,
        evidence_coverage=0.80,
        identity_needs_review=False,
    ).tier == "LOW"

    # 3. All HIGH conditions satisfied
    assert compute_operational_confidence(
        provenance_status="VERIFIED",
        assessment_status="SUFFICIENTLY_ASSESSED",
        analysis_mode="full_llm_embedding",
        validated_evidence_ratio=0.90,
        evidence_coverage=0.75,
        identity_needs_review=False,
    ).tier == "HIGH"

    # 4. USER_ATTESTED with strong evidence -> MODERATE (never HIGH)
    assert compute_operational_confidence(
        provenance_status="USER_ATTESTED",
        assessment_status="SUFFICIENTLY_ASSESSED",
        analysis_mode="full_llm_embedding",
        validated_evidence_ratio=1.0,
        evidence_coverage=0.90,
        identity_needs_review=False,
    ).tier == "MODERATE"

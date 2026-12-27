from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.ml.embedder import EmbeddingBackend, EmbeddingModelUnavailableError, FieldAwareSemanticEmbedder
from app.ml.qwen_classifier import (
    ClassifierBackend,
    LLMOutputMalformedError,
    LLMUnavailableError,
    Qwen3OllamaClient,
)
from app.ml.taxonomy import TAXONOMY_VERSION
from app.models.entities import (
    DataSourceRecord,
    EvidenceClaim,
    Person,
    ProfileAnalysis,
    RankingVersion,
    SearchRun,
)
from app.services.confidence import compute_operational_confidence
from app.services.ranking import DEFAULT_CRITERION_WEIGHTS, RUBRIC_VERSION, evaluate_and_rank_person


def run_analysis_and_ranking(
    db: Session,
    *,
    run: SearchRun,
    weights: dict[str, int] | None = None,
    embedding_backend: EmbeddingBackend | None = None,
    classifier_backend: ClassifierBackend | None = None,
) -> RankingVersion:
    """Execute Milestone 3 AI analysis & ranking transactionally for a SearchRun.

    - Supports graceful degradation to `embedding_fallback` if Qwen3/Ollama is unavailable.
    - Never silently substitutes keyword matching if embeddings are unavailable.
    - Replaces prior RankingVersion/ProfileAnalysis rows for the same run/version tag idempotently.
    """
    active_weights = weights or dict(DEFAULT_CRITERION_WEIGHTS)
    embedder = FieldAwareSemanticEmbedder(backend=embedding_backend, thresholds=list(settings.semantic_thresholds))
    classifier: ClassifierBackend = classifier_backend or Qwen3OllamaClient()

    ds_record = db.scalars(
        select(DataSourceRecord).where(DataSourceRecord.search_run_id == run.id)
    ).first()

    people = db.scalars(
        select(Person)
        .options(selectinload(Person.post_links))
        .where(Person.search_run_id == run.id)
    ).all()

    # Clear prior analyses for idempotent re-ranking
    old_versions = db.scalars(select(RankingVersion).where(RankingVersion.search_run_id == run.id)).all()
    for ov in old_versions:
        old_analyses = db.scalars(select(ProfileAnalysis).where(ProfileAnalysis.ranking_version_id == ov.id)).all()
        for oa in old_analyses:
            db.delete(oa)
        db.delete(ov)
    db.flush()

    rv = RankingVersion(
        search_run_id=run.id,
        version_tag=f"{RUBRIC_VERSION}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        rubric_version=RUBRIC_VERSION,
        persona_reference_version=TAXONOMY_VERSION,
        embedding_model_id=embedder.backend.model_id,
        preprocessing_version=settings.preprocessing_version,
        llm_model=classifier.model_name,
        weights_config=active_weights,
        semantic_thresholds=list(embedder.thresholds),
    )
    db.add(rv)
    db.flush()

    for person in people:
        fields = {
            "current_role": person.current_role,
            "headline": person.headline,
            "organisation": person.organisation,
            "experience_summary": person.experience_summary,
            "school_evidence": person.about,
        }

        # Embeddings must be available; never substitute keyword matching silently
        semantic_res = embedder.evaluate_profile(fields)

        llm_res = None
        analysis_mode = "full_llm_embedding"
        try:
            llm_res = classifier.classify(
                {
                    "current_role": person.current_role,
                    "organisation": person.organisation,
                    "location": person.location,
                    "headline": person.headline,
                    "about": person.about,
                    "experience_summary": person.experience_summary,
                }
            )
        except (LLMUnavailableError, LLMOutputMalformedError):
            analysis_mode = "embedding_fallback"

        ranked = evaluate_and_rank_person(
            person=person,
            source_record=ds_record,
            semantic=semantic_res,
            llm_response=llm_res,
            weights=active_weights,
            analysis_mode=analysis_mode,
        )

        conf = compute_operational_confidence(
            provenance_status=person.provenance_status,
            assessment_status=ranked.assessment_status,
            analysis_mode=ranked.analysis_mode,
            validated_evidence_ratio=ranked.validated_evidence_ratio,
            evidence_coverage=ranked.evidence_coverage,
            identity_needs_review=person.identity_needs_review,
        )

        pa = ProfileAnalysis(
            person_id=person.id,
            ranking_version_id=rv.id,
            semantic_agg_score=ranked.semantic_agg_score,
            relevance_score=ranked.relevance_score,
            evidence_coverage=ranked.evidence_coverage,
            assessment_status=ranked.assessment_status,
            is_provisional=ranked.is_provisional,
            operational_confidence=conf.tier,
            validated_evidence_ratio=ranked.validated_evidence_ratio,
            criterion_assessments=ranked.criterion_assessments,
            engagement_breadth=len(person.post_links),
            analysis_mode=ranked.analysis_mode,
            explanation=ranked.explanation,
        )
        db.add(pa)
        db.flush()

        for claim in ranked.validated_claims:
            db.add(
                EvidenceClaim(
                    id=claim.claim_id,
                    profile_analysis_id=pa.id,
                    source_record_id=claim.source_record_id,
                    criterion_key=claim.criterion_key,
                    claim=claim.claim,
                    source_field=claim.source_field,
                    supporting_text=claim.supporting_text,
                    validation_status=claim.validation_status,
                    claim_trust_level=claim.claim_trust_level,
                    provenance_status=claim.provenance_status,
                    requires_review=claim.requires_review,
                    validated_at=claim.validated_at,
                )
            )

    run.status = "completed"
    run.current_stage = "ranking"
    run.current_progress = 100
    run.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(rv)
    return rv

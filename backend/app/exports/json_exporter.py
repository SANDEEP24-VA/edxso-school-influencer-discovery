from datetime import datetime
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.exports.csv_exporter import _load_export_context
from app.models.entities import Post


class JsonExportLinkedPost(BaseModel):
    post_id: str
    canonical_url: str | None = None
    demo_reference: str | None = None
    commented_at: datetime | None = None


class JsonExportEvidenceClaim(BaseModel):
    claim_id: str
    criterion_key: str
    claim: str
    source_record_id: str
    source_field: str
    supporting_text: str
    validation_status: str


class JsonExportPerson(BaseModel):
    person_id: str
    provider_person_id: str | None = None
    canonical_profile_url: str | None = None
    demo_reference: str | None = None
    full_name: str
    current_role: str | None = None
    organisation: str | None = None
    location: str | None = None
    headline: str | None = None
    about: str | None = None
    experience_summary: str | None = None
    provenance_status: str
    identity_needs_review: bool
    profile_completeness: float
    criterion_assessments: dict
    persona_indicators: list[str]
    evidence_claims: list[JsonExportEvidenceClaim]
    relevance_score: float | None = None
    evidence_coverage: float
    assessment_status: str
    is_provisional: bool
    operational_confidence: str
    engagement_breadth: int
    analysis_mode: str
    explanation: str
    linked_posts: list[JsonExportLinkedPost]


class JsonExportPost(BaseModel):
    post_id: str
    canonical_url: str | None = None
    demo_reference: str | None = None
    author_name: str | None = None
    published_at: datetime | None = None
    snippet: str | None = None


class JsonExportDocument(BaseModel):
    schema_version: Literal["2.2"] = "2.2"
    run: dict
    data_source_disclosure: dict
    ranking_version: dict
    posts: list[JsonExportPost]
    ranked_people: list[JsonExportPerson]


def build_json_export(db: Session, run_id: str) -> JsonExportDocument:
    """Build and Pydantic-validate the Architecture v2.2 JSON export document."""
    run, rv, ds, analyses, people_by_id, _ = _load_export_context(db, run_id)

    posts = db.scalars(
        select(Post).where(Post.search_run_id == run_id).order_by(Post.published_at.desc().nullslast())
    ).all()

    ranked_people: list[JsonExportPerson] = []
    for pa in analyses:
        person = people_by_id.get(pa.person_id)
        if not person:
            continue

        indicators = sorted({
            ec.criterion_key
            for ec in pa.evidence_claims
            if ec.validation_status == "VERIFIED"
        })
        sorted_links = sorted(person.post_links, key=lambda l: l.post_id)

        ranked_people.append(
            JsonExportPerson(
                person_id=person.id,
                provider_person_id=person.provider_person_id,
                canonical_profile_url=person.canonical_profile_url,
                demo_reference=person.demo_reference,
                full_name=person.full_name,
                current_role=person.current_role,
                organisation=person.organisation,
                location=person.location,
                headline=person.headline,
                about=person.about,
                experience_summary=person.experience_summary,
                provenance_status=person.provenance_status,
                identity_needs_review=person.identity_needs_review,
                profile_completeness=person.profile_completeness,
                criterion_assessments=dict(pa.criterion_assessments or {}),
                persona_indicators=indicators,
                evidence_claims=[
                    JsonExportEvidenceClaim(
                        claim_id=ec.id,
                        criterion_key=ec.criterion_key,
                        claim=ec.claim,
                        source_record_id=ec.source_record_id,
                        source_field=ec.source_field,
                        supporting_text=ec.supporting_text,
                        validation_status=ec.validation_status,
                    )
                    for ec in pa.evidence_claims
                ],
                relevance_score=pa.relevance_score,
                evidence_coverage=pa.evidence_coverage,
                assessment_status=pa.assessment_status,
                is_provisional=pa.is_provisional,
                operational_confidence=pa.operational_confidence,
                engagement_breadth=len(sorted_links),
                analysis_mode=pa.analysis_mode,
                explanation=pa.explanation,
                linked_posts=[
                    JsonExportLinkedPost(
                        post_id=l.post_id,
                        canonical_url=l.post.canonical_url,
                        demo_reference=l.post.demo_reference,
                        commented_at=l.commented_at,
                    )
                    for l in sorted_links
                ],
            )
        )

    doc = JsonExportDocument(
        schema_version="2.2",
        run={
            "run_id": run.id,
            "phrase": run.phrase,
            "source_mode": run.source_mode,
            "status": run.status,
            "created_at": run.created_at.isoformat(),
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        },
        data_source_disclosure={
            "provider_name": ds.provider_name if ds else run.source_mode,
            "provenance_status": ds.provenance_status if ds else "UNVERIFIED",
            "extraction_completeness": ds.extraction_completeness if ds else "unknown",
            "limitations_disclosed": ds.limitations_disclosed if ds else {},
        },
        ranking_version={
            "ranking_version_id": rv.id,
            "version_tag": rv.version_tag,
            "rubric_version": rv.rubric_version,
            "persona_reference_version": rv.persona_reference_version,
            "embedding_model_id": rv.embedding_model_id,
            "preprocessing_version": rv.preprocessing_version,
            "llm_model": rv.llm_model,
            "weights_config": dict(rv.weights_config),
            "semantic_thresholds": list(rv.semantic_thresholds),
        },
        posts=[
            JsonExportPost(
                post_id=p.id,
                canonical_url=p.canonical_url,
                demo_reference=p.demo_reference,
                author_name=p.author_name,
                published_at=p.published_at,
                snippet=p.snippet,
            )
            for p in posts
        ],
        ranked_people=ranked_people,
    )
    return doc

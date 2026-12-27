from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator

from app.config import settings


class SearchRunCreateRequest(BaseModel):
    phrase: str
    source_mode: Literal["manual_import", "demo", "authorised"]
    import_id: str | None = None

    @field_validator("phrase")
    @classmethod
    def _validate_phrase(cls, v: str) -> str:
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("phrase must not be empty or whitespace-only")
        if len(trimmed) > settings.max_phrase_length:
            raise ValueError(f"phrase must not exceed {settings.max_phrase_length} characters")
        return trimmed


class SearchRunRetryRequest(BaseModel):
    from_stage: Literal["failed_stage", "restart"] = "failed_stage"


class DataSourceRecordOut(BaseModel):
    provider_name: str
    source_mode: str
    provenance_status: str
    extraction_completeness: str
    limitations_disclosed: dict
    fetched_at: datetime


class SearchRunCreateResponse(BaseModel):
    run_id: str
    phrase: str
    source_mode: str
    import_id: str | None = None
    status: str
    current_stage: str
    current_progress: int
    created_at: datetime


class SearchRunSummaryOut(BaseModel):
    run_id: str
    phrase: str
    source_mode: str
    status: str
    current_stage: str
    current_progress: int
    post_count: int = 0
    people_count: int = 0
    created_at: datetime
    completed_at: datetime | None = None


class SearchRunsListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[SearchRunSummaryOut]


class SearchRunRetryResponse(BaseModel):
    run_id: str
    status: str
    current_stage: str
    retry_count: int


class SearchRunStatusResponse(BaseModel):
    run_id: str
    status: str
    current_stage: str
    current_progress: int
    last_heartbeat_at: datetime | None = None
    retry_count: int
    is_retryable: bool
    started_at: datetime | None = None
    completed_at: datetime | None = None
    failed_stage: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class SearchRunDetailResponse(BaseModel):
    run_id: str
    phrase: str
    source_mode: str
    import_id: str | None = None
    status: str
    current_stage: str
    current_progress: int
    last_heartbeat_at: datetime | None = None
    retry_count: int
    is_retryable: bool
    started_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    failed_stage: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    data_source_record: DataSourceRecordOut | None = None


class PostOut(BaseModel):
    post_id: str
    canonical_url: str | None = None
    demo_reference: str | None = None
    author_name: str | None = None
    published_at: datetime | None = None
    snippet: str | None = None
    commenter_count: int


class RunPostsResponse(BaseModel):
    run_id: str
    posts: list[PostOut]
    extraction_completeness: str


class LinkedPostRefOut(BaseModel):
    post_id: str
    canonical_url: str | None = None
    demo_reference: str | None = None
    commented_at: datetime | None = None


class PersonWithPostsOut(BaseModel):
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
    missing_fields: list[str]
    conflicting_fields: dict[str, list[str]]
    enriched_at: datetime | None = None
    engagement_breadth: int
    linked_posts: list[LinkedPostRefOut]


class RunPeopleResponse(BaseModel):
    run_id: str
    total: int
    people: list[PersonWithPostsOut]


class CriterionWeightsRequest(BaseModel):
    leadership: int = Field(default=25, ge=0, le=100)
    consulting: int = Field(default=25, ge=0, le=100)
    relationships: int = Field(default=15, ge=0, le=100)
    entrepreneurship: int = Field(default=15, ge=0, le=100)
    commercial: int = Field(default=10, ge=0, le=100)
    semantic: int = Field(default=10, ge=0, le=100)


class RankRunRequest(BaseModel):
    weights: CriterionWeightsRequest | None = None


class RankRunResponse(BaseModel):
    ranking_version_id: str
    version_tag: str
    run_status: str


class EvidenceClaimOut(BaseModel):
    claim_id: str
    criterion_key: str
    claim: str
    source_record_id: str
    source_field: str
    supporting_text: str
    validation_status: str
    claim_trust_level: str = "SOURCE_GROUNDED"
    provenance_status: str = "SOURCE_ASSERTED"
    requires_review: bool = False


class RankedPersonOut(BaseModel):
    person: PersonWithPostsOut
    relevance_score: float | None = None
    evidence_coverage: float
    assessment_status: str
    is_provisional: bool
    operational_confidence: str
    validated_evidence_ratio: float
    analysis_mode: str
    explanation: str
    criterion_assessments: dict
    evidence_claims: list[EvidenceClaimOut]


class RankingVersionOut(BaseModel):
    ranking_version_id: str
    version_tag: str
    rubric_version: str
    persona_reference_version: str
    embedding_model_id: str
    preprocessing_version: str
    llm_model: str
    weights_config: dict
    semantic_thresholds: list[float]


class RunResultsResponse(BaseModel):
    run: SearchRunDetailResponse
    posts: list[PostOut]
    ranking_version: RankingVersionOut
    supported_people: list[RankedPersonOut]
    provisional_people: list[RankedPersonOut]
    insufficient_people: list[RankedPersonOut]

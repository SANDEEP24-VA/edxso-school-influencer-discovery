from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid_str() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class ImportBatch(Base):
    __tablename__ = "import_batch"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    original_source: Mapped[str] = mapped_column(String(255), nullable=False)
    authorization_basis: Mapped[str] = mapped_column(String(255), nullable=False)
    permitted_use: Mapped[str] = mapped_column(String(255), nullable=False)
    retrieval_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False, default="USER_ATTESTED")
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="VALID")
    raw_payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    search_runs: Mapped[list["SearchRun"]] = relationship(back_populates="import_batch")


class SearchRun(Base):
    __tablename__ = "search_run"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    import_batch_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("import_batch.id", ondelete="RESTRICT"), nullable=True
    )
    phrase: Mapped[str] = mapped_column(String(200), nullable=False)
    source_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    current_stage: Mapped[str] = mapped_column(String(32), nullable=False, default="phrase_input")
    current_progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_retryable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    failed_stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    import_batch: Mapped[ImportBatch | None] = relationship(back_populates="search_runs")
    data_source_records: Mapped[list["DataSourceRecord"]] = relationship(
        back_populates="search_run", cascade="all, delete-orphan", passive_deletes=True
    )
    posts: Mapped[list["Post"]] = relationship(
        back_populates="search_run", cascade="all, delete-orphan", passive_deletes=True
    )
    people: Mapped[list["Person"]] = relationship(
        back_populates="search_run", cascade="all, delete-orphan", passive_deletes=True
    )
    ranking_versions: Mapped[list["RankingVersion"]] = relationship(
        back_populates="search_run", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (Index("idx_run_status", "status", "created_at"),)


class DataSourceRecord(Base):
    __tablename__ = "data_source_record"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    search_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("search_run.id", ondelete="CASCADE"), nullable=False
    )
    provider_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False)
    extraction_completeness: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    limitations_disclosed: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    search_run: Mapped[SearchRun] = relationship(back_populates="data_source_records")


class Post(Base):
    __tablename__ = "post"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    search_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("search_run.id", ondelete="CASCADE"), nullable=False
    )
    data_source_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("data_source_record.id", ondelete="CASCADE"), nullable=False
    )
    canonical_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    demo_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    author_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)

    search_run: Mapped[SearchRun] = relationship(back_populates="posts")
    commenter_links: Mapped[list["PostCommenter"]] = relationship(
        back_populates="post", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index(
            "uq_post_run_url",
            "search_run_id",
            "canonical_url",
            unique=True,
            sqlite_where=text("canonical_url IS NOT NULL"),
        ),
        Index(
            "uq_post_run_demo_ref",
            "search_run_id",
            "demo_reference",
            unique=True,
            sqlite_where=text("demo_reference IS NOT NULL"),
        ),
        Index("idx_post_run", "search_run_id"),
    )


class Person(Base):
    __tablename__ = "person"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    search_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("search_run.id", ondelete="CASCADE"), nullable=False
    )
    data_source_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("data_source_record.id", ondelete="CASCADE"), nullable=False
    )
    provider_person_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    canonical_profile_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    demo_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    current_role: Mapped[str | None] = mapped_column(String(255), nullable=True)
    organisation: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    headline: Mapped[str | None] = mapped_column(Text, nullable=True)
    about: Mapped[str | None] = mapped_column(Text, nullable=True)
    experience_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNVERIFIED")
    identity_needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    profile_completeness: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    missing_fields: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    conflicting_fields: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    enriched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    search_run: Mapped[SearchRun] = relationship(back_populates="people")
    post_links: Mapped[list["PostCommenter"]] = relationship(
        back_populates="person", cascade="all, delete-orphan", passive_deletes=True
    )
    analyses: Mapped[list["ProfileAnalysis"]] = relationship(
        back_populates="person", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        Index(
            "uq_person_run_url",
            "search_run_id",
            "canonical_profile_url",
            unique=True,
            sqlite_where=text("canonical_profile_url IS NOT NULL"),
        ),
        Index(
            "uq_person_run_provider_id",
            "search_run_id",
            "provider_person_id",
            unique=True,
            sqlite_where=text("provider_person_id IS NOT NULL"),
        ),
        Index(
            "uq_person_run_demo_ref",
            "search_run_id",
            "demo_reference",
            unique=True,
            sqlite_where=text("demo_reference IS NOT NULL"),
        ),
    )


class PostCommenter(Base):
    __tablename__ = "post_commenter"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    post_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("post.id", ondelete="CASCADE"), nullable=False
    )
    person_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("person.id", ondelete="CASCADE"), nullable=False
    )
    commented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    post: Mapped[Post] = relationship(back_populates="commenter_links")
    person: Mapped[Person] = relationship(back_populates="post_links")

    __table_args__ = (
        UniqueConstraint("post_id", "person_id", name="uq_post_commenter_post_person"),
        Index("idx_pc_person", "person_id"),
    )


class CommentEvent(Base):
    """Optional extension table enabled only when justified by an authorised provider with explicit TTL."""

    __tablename__ = "comment_event"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    post_commenter_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("post_commenter.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    comment_text: Mapped[str] = mapped_column(Text, nullable=False)
    comment_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    retention_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RankingVersion(Base):
    __tablename__ = "ranking_version"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    search_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("search_run.id", ondelete="CASCADE"), nullable=False
    )
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False, default="rubric_v2.2")
    persona_reference_version: Mapped[str] = mapped_column(String(32), nullable=False, default="persona_taxonomy_v1")
    embedding_model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    preprocessing_version: Mapped[str] = mapped_column(String(64), nullable=False)
    llm_model: Mapped[str] = mapped_column(String(64), nullable=False)
    weights_config: Mapped[dict] = mapped_column(JSON, nullable=False)
    semantic_thresholds: Mapped[list] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    search_run: Mapped[SearchRun] = relationship(back_populates="ranking_versions")


class ProfileAnalysis(Base):
    __tablename__ = "profile_analysis"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    person_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("person.id", ondelete="CASCADE"), nullable=False
    )
    ranking_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ranking_version.id", ondelete="CASCADE"), nullable=False
    )
    semantic_agg_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    relevance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidence_coverage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    assessment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="INSUFFICIENT_EVIDENCE")
    is_provisional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    operational_confidence: Mapped[str] = mapped_column(String(16), nullable=False, default="LOW")
    validated_evidence_ratio: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    criterion_assessments: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    engagement_breadth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    analysis_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)

    person: Mapped[Person] = relationship(back_populates="analyses")
    evidence_claims: Mapped[list["EvidenceClaim"]] = relationship(
        back_populates="profile_analysis", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (Index("idx_pa_rank_score", "ranking_version_id", "relevance_score"),)


class EvidenceClaim(Base):
    __tablename__ = "evidence_claim"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid_str)
    profile_analysis_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("profile_analysis.id", ondelete="CASCADE"), nullable=False
    )
    source_record_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("data_source_record.id", ondelete="CASCADE"), nullable=False
    )
    criterion_key: Mapped[str] = mapped_column(String(64), nullable=False)
    claim: Mapped[str] = mapped_column(String(255), nullable=False)
    source_field: Mapped[str] = mapped_column(String(64), nullable=False)
    supporting_text: Mapped[str] = mapped_column(Text, nullable=False)
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    claim_trust_level: Mapped[str] = mapped_column(String(32), nullable=False, default="SOURCE_GROUNDED")
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False, default="SOURCE_ASSERTED")
    requires_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    profile_analysis: Mapped[ProfileAnalysis] = relationship(back_populates="evidence_claims")

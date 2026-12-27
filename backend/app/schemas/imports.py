from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class ImportedCommenterRecord(BaseModel):
    provider_person_id: str | None = Field(default=None, max_length=255)
    profile_url: str | None = Field(default=None, max_length=512)
    full_name: str = Field(min_length=1, max_length=255)
    current_role: str | None = Field(default=None, max_length=255)
    organisation: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    headline: str | None = Field(default=None, max_length=2000)
    experience_summary: str | None = Field(default=None, max_length=4000)
    comment_snippet: str | None = Field(default=None, max_length=1000)
    commented_at: datetime | None = None
    source_reference: str | None = Field(default=None, max_length=255)

    @field_validator("full_name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("full_name must not be empty")
        return trimmed


class ImportedPostRecord(BaseModel):
    post_url: str = Field(min_length=1, max_length=512)
    author_name: str | None = Field(default=None, max_length=255)
    published_at: datetime | None = None
    snippet: str | None = Field(default=None, max_length=2000)
    commenters: list[ImportedCommenterRecord] = Field(default_factory=list)


class ImportPayload(BaseModel):
    posts: list[ImportedPostRecord] = Field(min_length=1, max_length=5)


class ImportCreateResponse(BaseModel):
    import_id: str
    format: Literal["json", "csv"]
    byte_size: int
    provenance_status: Literal["USER_ATTESTED"]
    post_count: int
    commenter_count: int
    warnings: list[str] = Field(default_factory=list)


class ImportDetailResponse(BaseModel):
    import_id: str
    file_name: str
    format: str
    byte_size: int
    original_source: str
    authorization_basis: str
    permitted_use: str
    retrieval_date: datetime
    provenance_status: str
    validation_status: str
    created_at: datetime

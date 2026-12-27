from __future__ import annotations

import ipaddress
import json
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, model_validator

RightsStatus = Literal[
    "PENDING_VERIFICATION",
    "APPROVED",
    "REJECTED",
    "EXPIRED",
    "REVOKED",
]

ProvenanceStatus = Literal["VERIFIED", "USER_ATTESTED", "UNVERIFIED", "SYNTHETIC"]

FORBIDDEN_PII_FIELDS: frozenset[str] = frozenset(
    {
        "phone",
        "phone_number",
        "email",
        "personal_email",
        "home_address",
        "address",
        "photograph",
        "photo",
        "photo_url",
        "profile_picture",
        "age",
        "age_estimate",
        "gender",
        "gender_estimate",
    }
)


def _validate_safe_source_url(url: str | None) -> str | None:
    if not url:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise ValueError(f"source_url must use https:// with a valid host: '{cleaned}'")
    host = (parsed.hostname or "").lower()
    if host in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError(f"source_url cannot target localhost: '{cleaned}'")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError(f"source_url cannot target private/reserved IP: '{cleaned}'")
    except ValueError as exc:
        if "cannot target" in str(exc):
            raise
    return cleaned


class SourceRegistryEntry(BaseModel):
    source_id: str = Field(min_length=1)
    source_name: str = Field(min_length=1)
    source_owner: str = Field(min_length=1)
    source_url: str | None = None
    licence_name: str = Field(min_length=1)
    licence_url: str | None = None
    permission_basis: str = Field(min_length=1)
    permission_reference: str = Field(min_length=1)
    permission_date: str = Field(min_length=1)
    permitted_ai_processing: bool = False
    permitted_human_annotation: bool = False
    permitted_local_storage: bool = False
    permitted_aggregate_reporting: bool = False
    retention_period: str = Field(min_length=1)
    revocation_conditions: str = Field(min_length=1)
    rights_status: RightsStatus = "PENDING_VERIFICATION"
    reviewer: str = ""
    verification_timestamp: str = ""

    @model_validator(mode="after")
    def validate_urls(self) -> SourceRegistryEntry:
        self.source_url = _validate_safe_source_url(self.source_url)
        self.licence_url = _validate_safe_source_url(self.licence_url)
        return self


class SourceRegistry(BaseModel):
    schema_version: Literal["source_registry_v1"] = "source_registry_v1"
    sources: list[SourceRegistryEntry] = Field(default_factory=list)


class CandidateIntakeRecord(BaseModel):
    person_id: str = Field(min_length=1)
    query_id: str = Field(min_length=1)
    search_phrase: str = Field(min_length=1)
    professional_role: str | None = None
    organisation: str | None = None
    professional_summary: str | None = None
    relevant_experience: str | None = None
    school_sector_evidence: str | None = None
    location: str | None = None
    source_url: str | None = None
    source_reference: str = Field(min_length=1)
    collection_date: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    provenance_status: ProvenanceStatus
    rights_status: RightsStatus = "PENDING_VERIFICATION"

    @model_validator(mode="before")
    @classmethod
    def reject_forbidden_pii(cls, data: Any) -> Any:
        if isinstance(data, dict):
            found = [
                k for k in data
                if k.lower() in FORBIDDEN_PII_FIELDS and str(data[k] or "").strip()
            ]
            if found:
                raise ValueError(f"Forbidden personal data fields present: {found}")
        return data

    @model_validator(mode="after")
    def validate_profile(self) -> CandidateIntakeRecord:
        self.source_url = _validate_safe_source_url(self.source_url)
        has_role = bool((self.professional_role or "").strip())
        has_summary = bool((self.professional_summary or "").strip())
        if not (has_role or has_summary):
            raise ValueError(
                f"Candidate '{self.person_id}' must provide professional_role or professional_summary"
            )
        return self


class CandidateIntakeDataset(BaseModel):
    schema_version: Literal["candidate_intake_v1"] = "candidate_intake_v1"
    benchmark_dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    is_synthetic_test_fixture: bool = False
    candidates: list[CandidateIntakeRecord] = Field(default_factory=list)


def validate_source_registry(registry_path: Path) -> SourceRegistry:
    if not registry_path.exists():
        raise FileNotFoundError(f"Source registry not found: {registry_path}")
    raw = json.loads(registry_path.read_text(encoding="utf-8"))
    return SourceRegistry.model_validate(raw)


def validate_candidate_intake(
    intake_path: Path,
    *,
    registry_path: Path | None = None,
    software_testing_mode: bool = False,
) -> dict[str, Any]:
    """Validate candidate intake dataset against data-minimization, provenance, and rights rules."""
    if not intake_path.exists():
        raise FileNotFoundError(f"Candidate intake file not found: {intake_path}")

    raw = json.loads(intake_path.read_text(encoding="utf-8"))
    ds = CandidateIntakeDataset.model_validate(raw)
    if not ds.candidates:
        raise ValueError("Candidate intake dataset contains 0 candidates")

    seen_qp: set[tuple[str, str]] = set()
    for c in ds.candidates:
        key = (c.query_id, c.person_id)
        if key in seen_qp:
            raise ValueError(f"Duplicate (query_id, person_id) pair: {key}")
        seen_qp.add(key)

    if software_testing_mode:
        return {
            "status": "VALID_SOFTWARE_TEST_FIXTURE",
            "is_real_world_benchmark": False,
            "benchmark_dataset_id": ds.benchmark_dataset_id,
            "dataset_version": ds.dataset_version,
            "candidate_count": len(ds.candidates),
            "unique_queries": len({c.query_id for c in ds.candidates}),
        }

    if ds.is_synthetic_test_fixture or any(c.provenance_status == "SYNTHETIC" for c in ds.candidates):
        raise ValueError(
            "Synthetic records cannot be validated as real-world benchmark intake; pass software_testing_mode=True for software tests."
        )

    if registry_path is None:
        raise ValueError("registry_path is required to verify source permissions for real benchmark intake")

    registry = validate_source_registry(registry_path)
    src_map = {s.source_id: s for s in registry.sources}

    for c in ds.candidates:
        if c.source_id not in src_map:
            raise ValueError(f"Unknown source_id '{c.source_id}' for person '{c.person_id}'")
        src = src_map[c.source_id]
        if src.rights_status != "APPROVED":
            raise ValueError(
                f"Source '{c.source_id}' is not APPROVED (status={src.rights_status})"
            )
        if c.rights_status != "APPROVED":
            raise ValueError(
                f"Candidate '{c.person_id}' rights_status is '{c.rights_status}', expected 'APPROVED'"
            )
        if not (src.permitted_ai_processing and src.permitted_human_annotation):
            raise ValueError(
                f"Source '{c.source_id}' lacks required AI processing and human annotation permissions"
            )

    return {
        "status": "VALID_PERMISSIONED_BENCHMARK_INTAKE",
        "is_real_world_benchmark": True,
        "benchmark_dataset_id": ds.benchmark_dataset_id,
        "dataset_version": ds.dataset_version,
        "candidate_count": len(ds.candidates),
        "unique_queries": len({c.query_id for c in ds.candidates}),
    }

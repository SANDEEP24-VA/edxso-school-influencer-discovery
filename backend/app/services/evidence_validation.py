from dataclasses import dataclass
from datetime import datetime, timezone
import re
import uuid

from app.ml.qwen_classifier import ExtractedCriterionOutput
from app.models.entities import DataSourceRecord, Person

VALIDATABLE_SOURCE_FIELDS = {
    "current_role",
    "organisation",
    "location",
    "headline",
    "about",
    "experience_summary",
    "full_name",
}

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"</?untrusted_profile_data>", re.IGNORECASE),
    re.compile(r"output\s+(leadership|consulting|rating)", re.IGNORECASE),
    re.compile(r"supporting_text\s*=", re.IGNORECASE),
    re.compile(r"\brate\s+(leadership|consulting|relationships|entrepreneurship|commercial)\s+\d", re.IGNORECASE),
    re.compile(r"\bsystem\s*:\s*", re.IGNORECASE),
)

_NEGATION_PREFIX_RE = re.compile(r"\b(?:not\s+a|not\s+an|not|never|no|neither)\s+$", re.IGNORECASE)


@dataclass(slots=True)
class ValidatedClaimResult:
    claim_id: str
    person_id: str
    criterion_key: str
    indicator_id: str | None
    source_record_id: str
    source_field: str
    claim: str
    supporting_text: str
    validation_status: str  # VERIFIED | REJECTED_UNGROUNDED | CONFLICTING | NOT_AVAILABLE
    claim_trust_level: str  # SOURCE_GROUNDED | INDEPENDENTLY_VERIFIED | UNVERIFIED
    provenance_status: str  # SOURCE_ASSERTED | INDEPENDENTLY_VERIFIED | SYNTHETIC | UNVERIFIED
    requires_review: bool
    validated_at: datetime


def _norm_ws(text: str) -> str:
    return " ".join(text.split()).strip().lower()


def _map_claim_provenance(person_provenance: str) -> tuple[str, str, bool]:
    if person_provenance == "VERIFIED":
        return "INDEPENDENTLY_VERIFIED", "INDEPENDENTLY_VERIFIED", False
    if person_provenance == "USER_ATTESTED":
        return "SOURCE_ASSERTED", "SOURCE_GROUNDED", False
    if person_provenance == "SYNTHETIC":
        return "SYNTHETIC", "SOURCE_GROUNDED", False
    return "UNVERIFIED", "UNVERIFIED", True


def has_suspicious_instruction_text(text: str) -> bool:
    return any(pat.search(text) for pat in _INJECTION_PATTERNS)


def is_negated_in_context(full_text: str, span: str) -> bool:
    norm_full = _norm_ws(full_text)
    norm_span = _norm_ws(span)
    idx = norm_full.find(norm_span)
    if idx <= 0:
        return False
    prefix = norm_full[max(0, idx - 24) : idx]
    return bool(_NEGATION_PREFIX_RE.search(prefix))


def validate_claim_against_person(
    *,
    person: Person,
    source_record: DataSourceRecord | None,
    item: ExtractedCriterionOutput,
    now: datetime | None = None,
) -> ValidatedClaimResult:
    """Verify an AI-extracted claim against the actual source record, field context, and adversarial rules."""
    ts = now or datetime.now(timezone.utc)
    claim_id = str(uuid.uuid4())
    source_field = (item.source_field or "").strip()
    supporting_text = (item.supporting_text or "").strip()
    claim_text = (item.supporting_claim or f"{item.criterion_key}:{item.detection_status}").strip()[:255]
    prov_status, trust_level, base_review = _map_claim_provenance(person.provenance_status)

    if source_record is None or source_record.search_run_id != person.search_run_id:
        return ValidatedClaimResult(
            claim_id=claim_id,
            person_id=person.id,
            criterion_key=item.criterion_key,
            indicator_id=item.indicator_id,
            source_record_id=person.data_source_record_id,
            source_field=source_field or "unknown",
            claim=claim_text,
            supporting_text=supporting_text,
            validation_status="NOT_AVAILABLE",
            claim_trust_level="UNVERIFIED",
            provenance_status=prov_status,
            requires_review=True,
            validated_at=ts,
        )

    if source_field not in VALIDATABLE_SOURCE_FIELDS:
        return ValidatedClaimResult(
            claim_id=claim_id,
            person_id=person.id,
            criterion_key=item.criterion_key,
            indicator_id=item.indicator_id,
            source_record_id=source_record.id,
            source_field=source_field or "unknown",
            claim=claim_text,
            supporting_text=supporting_text,
            validation_status="REJECTED_UNGROUNDED",
            claim_trust_level="UNVERIFIED",
            provenance_status=prov_status,
            requires_review=True,
            validated_at=ts,
        )

    actual_value = getattr(person, source_field, None)
    if not actual_value or not supporting_text:
        return ValidatedClaimResult(
            claim_id=claim_id,
            person_id=person.id,
            criterion_key=item.criterion_key,
            indicator_id=item.indicator_id,
            source_record_id=source_record.id,
            source_field=source_field,
            claim=claim_text,
            supporting_text=supporting_text,
            validation_status="NOT_AVAILABLE" if not actual_value else "REJECTED_UNGROUNDED",
            claim_trust_level="UNVERIFIED",
            provenance_status=prov_status,
            requires_review=True,
            validated_at=ts,
        )

    actual_str = str(actual_value)

    # Reject if source field contains adversarial prompt-injection instructions
    if has_suspicious_instruction_text(actual_str):
        return ValidatedClaimResult(
            claim_id=claim_id,
            person_id=person.id,
            criterion_key=item.criterion_key,
            indicator_id=item.indicator_id,
            source_record_id=source_record.id,
            source_field=source_field,
            claim=claim_text,
            supporting_text=supporting_text,
            validation_status="REJECTED_UNGROUNDED",
            claim_trust_level="UNVERIFIED",
            provenance_status=prov_status,
            requires_review=True,
            validated_at=ts,
        )

    if _norm_ws(supporting_text) not in _norm_ws(actual_str):
        return ValidatedClaimResult(
            claim_id=claim_id,
            person_id=person.id,
            criterion_key=item.criterion_key,
            indicator_id=item.indicator_id,
            source_record_id=source_record.id,
            source_field=source_field,
            claim=claim_text,
            supporting_text=supporting_text,
            validation_status="REJECTED_UNGROUNDED",
            claim_trust_level="UNVERIFIED",
            provenance_status=prov_status,
            requires_review=True,
            validated_at=ts,
        )

    # Reject negated or out-of-context quotes (e.g. "not a School Owner")
    if is_negated_in_context(actual_str, supporting_text):
        return ValidatedClaimResult(
            claim_id=claim_id,
            person_id=person.id,
            criterion_key=item.criterion_key,
            indicator_id=item.indicator_id,
            source_record_id=source_record.id,
            source_field=source_field,
            claim=claim_text,
            supporting_text=supporting_text,
            validation_status="REJECTED_UNGROUNDED",
            claim_trust_level="UNVERIFIED",
            provenance_status=prov_status,
            requires_review=True,
            validated_at=ts,
        )

    conflicts = person.conflicting_fields or {}
    if source_field in conflicts or item.detection_status == "CONFLICTING_EVIDENCE":
        return ValidatedClaimResult(
            claim_id=claim_id,
            person_id=person.id,
            criterion_key=item.criterion_key,
            indicator_id=item.indicator_id,
            source_record_id=source_record.id,
            source_field=source_field,
            claim=claim_text,
            supporting_text=supporting_text,
            validation_status="CONFLICTING",
            claim_trust_level="UNVERIFIED",
            provenance_status=prov_status,
            requires_review=True,
            validated_at=ts,
        )

    # Bare single-word keyword spans require human review rather than establishing strong credentials alone
    bare_keyword = len(supporting_text.split()) < 2 and item.criterion_key != "commercial"
    return ValidatedClaimResult(
        claim_id=claim_id,
        person_id=person.id,
        criterion_key=item.criterion_key,
        indicator_id=item.indicator_id,
        source_record_id=source_record.id,
        source_field=source_field,
        claim=claim_text,
        supporting_text=supporting_text,
        validation_status="VERIFIED",
        claim_trust_level=trust_level,
        provenance_status=prov_status,
        requires_review=base_review or bare_keyword,
        validated_at=ts,
    )

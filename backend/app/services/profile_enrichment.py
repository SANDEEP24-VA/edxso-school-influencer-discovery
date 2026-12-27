from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.models.entities import Person
from app.providers.base import ProviderCommenter

PROFILE_TRACKED_FIELDS = (
    "canonical_profile_url",
    "current_role",
    "organisation",
    "location",
    "headline",
    "about",
    "experience_summary",
)


class EnrichedProfileSummary(BaseModel):
    person_id: str
    full_name: str
    profile_completeness: float = Field(ge=0.0, le=1.0)
    missing_fields: list[str]
    conflicting_fields: dict[str, list[str]]
    identity_needs_review: bool


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split()).strip()
    return cleaned or None


def enrich_person_from_provider(
    person: Person,
    incoming: ProviderCommenter,
    *,
    now: datetime | None = None,
) -> EnrichedProfileSummary:
    """Populate available professional fields without fabricating or overwriting reliable data.

    - Null/empty incoming values never overwrite existing non-null values.
    - Conflicting non-null values across sources are preserved in `conflicting_fields`
      and flag `identity_needs_review = True`.
    """
    timestamp = now or datetime.now(timezone.utc)
    conflicts: dict[str, list[str]] = dict(person.conflicting_fields or {})

    field_updates = {
        "current_role": _clean_text(incoming.current_role),
        "organisation": _clean_text(incoming.organisation),
        "location": _clean_text(incoming.location),
        "headline": _clean_text(incoming.headline),
        "experience_summary": _clean_text(incoming.experience_summary),
    }

    for field_name, incoming_val in field_updates.items():
        if incoming_val is None:
            continue
        existing_val = getattr(person, field_name)
        if existing_val is None:
            setattr(person, field_name, incoming_val)
        elif existing_val != incoming_val:
            recorded = list(conflicts.get(field_name, [existing_val]))
            if incoming_val not in recorded:
                recorded.append(incoming_val)
            conflicts[field_name] = recorded
            person.identity_needs_review = True

    person.conflicting_fields = conflicts

    missing = [f for f in PROFILE_TRACKED_FIELDS if getattr(person, f) is None]
    present_count = len(PROFILE_TRACKED_FIELDS) - len(missing)
    person.missing_fields = missing
    person.profile_completeness = round(present_count / len(PROFILE_TRACKED_FIELDS), 4)
    person.enriched_at = timestamp

    return EnrichedProfileSummary(
        person_id=person.id,
        full_name=person.full_name,
        profile_completeness=person.profile_completeness,
        missing_fields=person.missing_fields,
        conflicting_fields=person.conflicting_fields,
        identity_needs_review=person.identity_needs_review,
    )

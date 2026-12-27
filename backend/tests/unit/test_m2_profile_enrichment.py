from app.models.entities import Person
from app.providers.base import ProviderCommenter
from app.services.profile_enrichment import enrich_person_from_provider


def _make_person(**kwargs) -> Person:
    defaults = {
        "id": "person-1",
        "search_run_id": "run-1",
        "data_source_record_id": "ds-1",
        "full_name": "Radhika Nair",
        "provenance_status": "USER_ATTESTED",
        "identity_needs_review": False,
        "conflicting_fields": {},
        "missing_fields": [],
    }
    defaults.update(kwargs)
    return Person(**defaults)


def test_complete_profile_enrichment():
    person = _make_person(canonical_profile_url="https://www.linkedin.com/in/radhika")
    incoming = ProviderCommenter(
        provider_person_id="p1",
        canonical_profile_url="https://www.linkedin.com/in/radhika",
        demo_reference=None,
        full_name="Radhika Nair",
        current_role="K12 Consultant",
        organisation="Nair Advisory",
        location="Bengaluru",
        headline="Former Principal advising 14 schools",
        experience_summary="12 years Principal",
    )
    summary = enrich_person_from_provider(person, incoming)
    assert summary.missing_fields == ["about"]
    assert summary.profile_completeness > 0.8
    assert person.enriched_at is not None


def test_missing_role_org_location_and_all_optional_missing():
    person = _make_person()
    incoming = ProviderCommenter(
        provider_person_id=None,
        canonical_profile_url=None,
        demo_reference=None,
        full_name="Minimal Person",
        current_role=None,
        organisation=None,
        location=None,
        headline=None,
        experience_summary=None,
    )
    summary = enrich_person_from_provider(person, incoming)
    assert person.current_role is None
    assert person.organisation is None
    assert person.location is None
    assert summary.profile_completeness == 0.0
    assert len(summary.missing_fields) == 7


def test_conflicting_profile_info_preserved_and_flagged():
    person = _make_person(current_role="Principal", organisation="School A")
    incoming = ProviderCommenter(
        provider_person_id="p1",
        canonical_profile_url=None,
        demo_reference=None,
        full_name="Radhika Nair",
        current_role="Director",
        organisation="School B",
    )
    summary = enrich_person_from_provider(person, incoming)
    assert person.current_role == "Principal"
    assert summary.conflicting_fields["current_role"] == ["Principal", "Director"]
    assert summary.conflicting_fields["organisation"] == ["School A", "School B"]
    assert summary.identity_needs_review is True


def test_null_values_do_not_overwrite_and_provenance_preserved():
    person = _make_person(current_role="Trustee", location="Pune", provenance_status="SYNTHETIC")
    incoming = ProviderCommenter(
        provider_person_id=None,
        canonical_profile_url=None,
        demo_reference="demo://person/1",
        full_name="Sanjay Kapoor",
        current_role=None,
        location=None,
    )
    enrich_person_from_provider(person, incoming)
    assert person.current_role == "Trustee"
    assert person.location == "Pune"
    assert person.provenance_status == "SYNTHETIC"
    assert person.organisation is None  # Never fabricated

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Person, Post, PostCommenter
from app.providers.base import ProviderCommenter
from app.services.url_validator import validate_and_canonicalize_linkedin_url


def normalize_profile_url(raw_url: str | None, *, is_synthetic: bool) -> str | None:
    """Canonicalize real LinkedIn profile URLs; never treat synthetic demo refs as LinkedIn URLs."""
    if not raw_url:
        return None
    if is_synthetic:
        return None
    return validate_and_canonicalize_linkedin_url(raw_url, expected_kind="profile")


def resolve_person_identity(
    db: Session,
    *,
    search_run_id: str,
    data_source_record_id: str,
    commenter: ProviderCommenter,
    provenance_status: str,
) -> tuple[Person, bool]:
    """Resolve a commenter to a unique Person within `search_run_id`.

    Matching priority:
    1. Stable `provider_person_id`
    2. Canonicalized LinkedIn `profile_url`
    3. Reserved `demo_reference` (for synthetic records)
    4. Create new Person and flag `identity_needs_review=True` if no stable identifier exists.

    Never merges people by `full_name` alone.
    Returns `(person, created_new)`.
    """
    is_synthetic = provenance_status == "SYNTHETIC"
    canon_url = normalize_profile_url(commenter.canonical_profile_url, is_synthetic=is_synthetic)
    provider_id = (commenter.provider_person_id or "").strip() or None
    demo_ref = (commenter.demo_reference or "").strip() or None

    by_provider: Person | None = None
    by_url: Person | None = None
    by_demo: Person | None = None

    if provider_id:
        by_provider = db.scalars(
            select(Person).where(
                Person.search_run_id == search_run_id,
                Person.provider_person_id == provider_id,
            )
        ).first()

    if canon_url:
        by_url = db.scalars(
            select(Person).where(
                Person.search_run_id == search_run_id,
                Person.canonical_profile_url == canon_url,
            )
        ).first()

    if demo_ref and is_synthetic:
        by_demo = db.scalars(
            select(Person).where(
                Person.search_run_id == search_run_id,
                Person.demo_reference == demo_ref,
            )
        ).first()

    # Detect ambiguous conflict if two distinct existing records match different identifiers
    if by_provider and by_url and by_provider.id != by_url.id:
        by_provider.identity_needs_review = True
        by_url.identity_needs_review = True
        db.flush()
        return by_provider, False

    matched = by_provider or by_url or by_demo
    if matched:
        if provider_id and not matched.provider_person_id:
            matched.provider_person_id = provider_id
        if canon_url and not matched.canonical_profile_url:
            matched.canonical_profile_url = canon_url
        if demo_ref and is_synthetic and not matched.demo_reference:
            matched.demo_reference = demo_ref
        db.flush()
        return matched, False

    needs_review = (provider_id is None and canon_url is None and demo_ref is None)
    person = Person(
        search_run_id=search_run_id,
        data_source_record_id=data_source_record_id,
        provider_person_id=provider_id,
        canonical_profile_url=canon_url,
        demo_reference=demo_ref if is_synthetic else None,
        full_name=commenter.full_name.strip(),
        provenance_status=provenance_status,
        identity_needs_review=needs_review,
    )
    db.add(person)
    db.flush()
    return person, True


def link_post_commenter_idempotent(
    db: Session,
    *,
    post: Post,
    person: Person,
    commenter: ProviderCommenter,
) -> PostCommenter:
    """Create a PostCommenter link if not already present (enforcing UNIQUE(post_id, person_id))."""
    existing = db.scalars(
        select(PostCommenter).where(
            PostCommenter.post_id == post.id,
            PostCommenter.person_id == person.id,
        )
    ).first()
    if existing:
        return existing

    link = PostCommenter(
        post_id=post.id,
        person_id=person.id,
        commented_at=commenter.commented_at,
        source_reference=commenter.source_reference,
    )
    db.add(link)
    db.flush()
    return link

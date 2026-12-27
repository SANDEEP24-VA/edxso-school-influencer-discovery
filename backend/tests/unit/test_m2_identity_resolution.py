import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.models.entities import Base, DataSourceRecord, Person, Post, PostCommenter, SearchRun
from app.providers.base import ProviderCommenter
from app.services.identity_resolution import (
    link_post_commenter_idempotent,
    normalize_profile_url,
    resolve_person_identity,
)
from app.services.url_validator import UnsafeURLError


@pytest.fixture()
def session():
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    s = Session()
    try:
        yield s
    finally:
        s.close()


def _setup_run_and_posts(session):
    run = SearchRun(phrase="K12 B2B Sales", source_mode="manual_import")
    session.add(run)
    session.flush()
    ds = DataSourceRecord(
        search_run_id=run.id,
        provider_name="manual_import_provider",
        source_mode="manual_import",
        provenance_status="USER_ATTESTED",
        extraction_completeness="partial",
    )
    session.add(ds)
    session.flush()
    p1 = Post(search_run_id=run.id, data_source_record_id=ds.id, canonical_url="https://www.linkedin.com/posts/p1")
    p2 = Post(search_run_id=run.id, data_source_record_id=ds.id, canonical_url="https://www.linkedin.com/posts/p2")
    session.add_all([p1, p2])
    session.flush()
    return run, ds, p1, p2


def test_same_provider_id_across_multiple_posts(session):
    run, ds, p1, p2 = _setup_run_and_posts(session)
    c1 = ProviderCommenter(provider_person_id="pid-1", canonical_profile_url=None, demo_reference=None, full_name="Asha Rao")
    c2 = ProviderCommenter(provider_person_id="pid-1", canonical_profile_url=None, demo_reference=None, full_name="Asha Rao")

    person1, created1 = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c1, provenance_status="USER_ATTESTED")
    person2, created2 = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c2, provenance_status="USER_ATTESTED")
    assert created1 is True and created2 is False
    assert person1.id == person2.id

    link_post_commenter_idempotent(session, post=p1, person=person1, commenter=c1)
    link_post_commenter_idempotent(session, post=p2, person=person2, commenter=c2)
    session.commit()
    assert session.query(Person).count() == 1
    assert session.query(PostCommenter).count() == 2


def test_same_canonical_url_across_multiple_posts(session):
    run, ds, p1, p2 = _setup_run_and_posts(session)
    c1 = ProviderCommenter(provider_person_id=None, canonical_profile_url="https://linkedin.com/in/radhika-nair/?utm_source=x", demo_reference=None, full_name="Radhika Nair")
    c2 = ProviderCommenter(provider_person_id=None, canonical_profile_url="https://www.linkedin.com/in/radhika-nair/", demo_reference=None, full_name="Radhika Nair")

    p_a, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c1, provenance_status="USER_ATTESTED")
    p_b, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c2, provenance_status="USER_ATTESTED")
    assert p_a.id == p_b.id
    assert p_a.canonical_profile_url == "https://www.linkedin.com/in/radhika-nair"


def test_same_name_different_urls_stay_separate(session):
    run, ds, _, _ = _setup_run_and_posts(session)
    c1 = ProviderCommenter(provider_person_id=None, canonical_profile_url="https://www.linkedin.com/in/john-1", demo_reference=None, full_name="John Smith")
    c2 = ProviderCommenter(provider_person_id=None, canonical_profile_url="https://www.linkedin.com/in/john-2", demo_reference=None, full_name="John Smith")

    p_a, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c1, provenance_status="USER_ATTESTED")
    p_b, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c2, provenance_status="USER_ATTESTED")
    assert p_a.id != p_b.id


def test_missing_identifiers_never_merge_and_flag_review(session):
    run, ds, _, _ = _setup_run_and_posts(session)
    c1 = ProviderCommenter(provider_person_id=None, canonical_profile_url=None, demo_reference=None, full_name="Kiran Rao")
    c2 = ProviderCommenter(provider_person_id=None, canonical_profile_url=None, demo_reference=None, full_name="Kiran Rao")

    p_a, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c1, provenance_status="USER_ATTESTED")
    p_b, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c2, provenance_status="USER_ATTESTED")
    assert p_a.id != p_b.id
    assert p_a.identity_needs_review is True
    assert p_b.identity_needs_review is True


def test_ambiguous_conflicting_provider_id_and_url_flagged(session):
    run, ds, _, _ = _setup_run_and_posts(session)
    c1 = ProviderCommenter(provider_person_id="pid-1", canonical_profile_url=None, demo_reference=None, full_name="Person One")
    c2 = ProviderCommenter(provider_person_id=None, canonical_profile_url="https://www.linkedin.com/in/person-two", demo_reference=None, full_name="Person Two")
    p1, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c1, provenance_status="USER_ATTESTED")
    p2, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c2, provenance_status="USER_ATTESTED")

    ambig = ProviderCommenter(provider_person_id="pid-1", canonical_profile_url="https://www.linkedin.com/in/person-two", demo_reference=None, full_name="Ambiguous")
    resolved, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=ambig, provenance_status="USER_ATTESTED")
    assert resolved.identity_needs_review is True
    assert p1.identity_needs_review is True and p2.identity_needs_review is True


def test_invalid_url_and_url_canonicalisation():
    with pytest.raises(UnsafeURLError):
        normalize_profile_url("https://evil.com/in/bad", is_synthetic=False)
    assert normalize_profile_url("https://linkedin.com/in/abc/?trk=1#top", is_synthetic=False) == "https://www.linkedin.com/in/abc"
    assert normalize_profile_url("https://www.linkedin.com/in/abc", is_synthetic=True) is None


def test_duplicate_relationship_prevention(session):
    run, ds, p1, _ = _setup_run_and_posts(session)
    c1 = ProviderCommenter(provider_person_id="pid-dup", canonical_profile_url=None, demo_reference=None, full_name="Dup Tester")
    person, _ = resolve_person_identity(session, search_run_id=run.id, data_source_record_id=ds.id, commenter=c1, provenance_status="USER_ATTESTED")
    l1 = link_post_commenter_idempotent(session, post=p1, person=person, commenter=c1)
    l2 = link_post_commenter_idempotent(session, post=p1, person=person, commenter=c1)
    assert l1.id == l2.id
    assert session.query(PostCommenter).count() == 1


def test_multiple_search_run_isolation(session):
    run1, ds1, _, _ = _setup_run_and_posts(session)
    run2, ds2, _, _ = _setup_run_and_posts(session)
    c = ProviderCommenter(provider_person_id="pid-shared", canonical_profile_url="https://www.linkedin.com/in/shared", demo_reference=None, full_name="Shared User")
    p_r1, created1 = resolve_person_identity(session, search_run_id=run1.id, data_source_record_id=ds1.id, commenter=c, provenance_status="USER_ATTESTED")
    p_r2, created2 = resolve_person_identity(session, search_run_id=run2.id, data_source_record_id=ds2.id, commenter=c, provenance_status="USER_ATTESTED")
    assert created1 is True and created2 is True
    assert p_r1.id != p_r2.id

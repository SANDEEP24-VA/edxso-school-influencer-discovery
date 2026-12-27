import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.models.entities import (
    Base,
    DataSourceRecord,
    Person,
    Post,
    PostCommenter,
    SearchRun,
)


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    try:
        yield session, engine
    finally:
        session.close()


def test_database_tables_initialized(db_session):
    _, engine = db_session
    tables = set(inspect(engine).get_table_names())
    expected = {
        "import_batch",
        "search_run",
        "data_source_record",
        "post",
        "person",
        "post_commenter",
        "comment_event",
        "ranking_version",
        "profile_analysis",
        "evidence_claim",
    }
    assert expected.issubset(tables)


def test_foreign_key_constraint_enforced(db_session):
    session, _ = db_session
    bad_post = Post(
        search_run_id="non-existent-run",
        data_source_record_id="non-existent-ds",
        canonical_url="https://www.linkedin.com/posts/1",
    )
    session.add(bad_post)
    with pytest.raises(IntegrityError):
        session.commit()


def test_unique_post_person_and_dedup_rules(db_session):
    session, _ = db_session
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

    # Same person commenting on 2 posts -> 1 Person, 2 PostCommenter rows
    person_a = Person(
        search_run_id=run.id,
        data_source_record_id=ds.id,
        canonical_profile_url="https://www.linkedin.com/in/alex-k12",
        full_name="Alex Kumar",
        current_role=None,  # Nullable field
        organisation=None,
        provenance_status="USER_ATTESTED",
    )
    # Same name, different profile URL -> distinct Person allowed
    person_b = Person(
        search_run_id=run.id,
        data_source_record_id=ds.id,
        canonical_profile_url="https://www.linkedin.com/in/alex-k12-other",
        full_name="Alex Kumar",
        provenance_status="USER_ATTESTED",
    )
    # Ambiguous identity with missing URL -> distinct Person with identity_needs_review=True
    person_c = Person(
        search_run_id=run.id,
        data_source_record_id=ds.id,
        canonical_profile_url=None,
        provider_person_id=None,
        full_name="Alex Kumar",
        identity_needs_review=True,
        provenance_status="USER_ATTESTED",
    )
    session.add_all([person_a, person_b, person_c])
    session.flush()

    session.add_all([
        PostCommenter(post_id=p1.id, person_id=person_a.id),
        PostCommenter(post_id=p2.id, person_id=person_a.id),
    ])
    session.commit()

    # Duplicate (post_id, person_id) must fail UNIQUE(post_id, person_id)
    session.add(PostCommenter(post_id=p1.id, person_id=person_a.id))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    # Deleting SearchRun cascades to Posts, People, and PostCommenters
    session.delete(run)
    session.commit()
    assert session.query(Post).count() == 0
    assert session.query(Person).count() == 0
    assert session.query(PostCommenter).count() == 0

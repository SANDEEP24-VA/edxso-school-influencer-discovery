from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.entities import Base, CommentEvent, DataSourceRecord, ImportBatch, Person, Post, PostCommenter, SearchRun
from app.services.governance import purge_expired_records


def test_purge_expired_records_respects_ttl_and_active_runs():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    now = datetime.now(timezone.utc)
    past = now - timedelta(days=2)
    future = now + timedelta(days=10)

    with Session() as db:
        imp_exp = ImportBatch(
            file_name="old.json",
            format="json",
            byte_size=10,
            original_source="Test",
            authorization_basis="Test",
            permitted_use="Test",
            retrieval_date=past,
            raw_payload={"posts": []},
            retention_expires_at=past,
        )
        run_exp = SearchRun(phrase="Old", source_mode="demo", status="completed", retention_expires_at=past)
        run_active = SearchRun(phrase="Active", source_mode="demo", status="running", retention_expires_at=past)
        run_fresh = SearchRun(phrase="Fresh", source_mode="demo", status="completed", retention_expires_at=future)
        db.add_all([imp_exp, run_exp, run_active, run_fresh])
        db.flush()

        ds = DataSourceRecord(search_run_id=run_fresh.id, provider_name="demo", source_mode="demo", provenance_status="SYNTHETIC")
        db.add(ds)
        db.flush()
        post = Post(search_run_id=run_fresh.id, data_source_record_id=ds.id, demo_reference="demo://p1")
        person = Person(search_run_id=run_fresh.id, data_source_record_id=ds.id, full_name="Demo User")
        db.add_all([post, person])
        db.flush()
        pc = PostCommenter(post_id=post.id, person_id=person.id)
        db.add(pc)
        db.flush()
        db.add(CommentEvent(post_commenter_id=pc.id, comment_text="old", comment_hash="abc", retention_expires_at=past))
        db.commit()

    counts = purge_expired_records(Session, now=now)
    assert counts["comment_events"] == 1
    assert counts["search_runs"] == 1
    assert counts["import_batches"] == 1

    with Session() as db:
        assert db.query(SearchRun).count() == 2  # run_active + run_fresh preserved
        assert db.query(CommentEvent).count() == 0

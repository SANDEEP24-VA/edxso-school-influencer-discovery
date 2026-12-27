from datetime import datetime, timedelta, timezone
import json
import threading
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.runs import router as runs_router
from app.api.routes.imports import router as imports_router
from app.db.session import get_db
from app.main import create_app
from app.models.entities import Base, DataSourceRecord, Person, Post, PostCommenter, SearchRun
from app.providers.base import CommenterExtractionResult, DataProvider, DiscoveryResult, ProviderCommenter, ProviderPost
from app.services.worker import RetryablePipelineError, SingleWorkerManager, execute_run_pipeline, recover_stale_runs


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def _create_queued_run(session_factory, *, phrase="K12 B2B Sales", source_mode="demo", import_id=None) -> str:
    with session_factory() as db:
        run = SearchRun(
            phrase=phrase,
            source_mode=source_mode,
            import_batch_id=import_id,
            status="queued",
            current_stage="phrase_input",
        )
        db.add(run)
        db.flush()
        db.add(
            DataSourceRecord(
                search_run_id=run.id,
                provider_name="demo_dataset_provider" if source_mode == "demo" else "manual_import_provider",
                source_mode=source_mode,
                provenance_status="SYNTHETIC" if source_mode == "demo" else "USER_ATTESTED",
                extraction_completeness="complete",
                limitations_disclosed={"is_synthetic": source_mode == "demo"},
            )
        )
        db.commit()
        return run.id


def test_end_to_end_demo_k12_b2b_sales_reaches_ready_for_analysis(session_factory):
    run_id = _create_queued_run(session_factory, phrase="K12 B2B Sales", source_mode="demo")
    final_status = execute_run_pipeline(session_factory, run_id)
    assert final_status == "READY_FOR_ANALYSIS"

    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        assert run.status == "READY_FOR_ANALYSIS"
        assert run.current_stage == "profile_enrichment"
        assert run.current_progress == 100
        assert run.last_heartbeat_at is not None

        posts = db.scalars(select(Post).where(Post.search_run_id == run_id)).all()
        assert len(posts) == 5

        people = db.scalars(select(Person).where(Person.search_run_id == run_id)).all()
        links = db.scalars(select(PostCommenter)).all()
        # 5 posts * 2 commenters = 10 links; repeated commenters (Radhika, Sanjay, Priya) deduplicated -> 7 unique Person rows
        assert len(links) == 10
        assert len(people) == 7
        assert all(p.provenance_status == "SYNTHETIC" for p in people)
        assert all(p.canonical_profile_url is None for p in people)


def test_manual_import_pipeline_execution_and_api_retrieval(session_factory):
    app = create_app(start_worker=False)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as client:
        payload = {
            "posts": [
                {
                    "post_url": "https://www.linkedin.com/posts/k12-m2-01",
                    "author_name": "Author 1",
                    "snippet": "K12 B2B Sales",
                    "commenters": [
                        {"profile_url": "https://www.linkedin.com/in/m2-person-1", "full_name": "Person One", "current_role": "Principal"}
                    ],
                },
                {
                    "post_url": "https://www.linkedin.com/posts/k12-m2-02",
                    "author_name": "Author 2",
                    "snippet": "K12 B2B Sales",
                    "commenters": [
                        {"profile_url": "https://www.linkedin.com/in/m2-person-1", "full_name": "Person One", "organisation": "Oakridge School"}
                    ],
                },
            ]
        }
        imp = client.post(
            "/api/v1/imports",
            files={"file": ("m2.json", json.dumps(payload).encode("utf-8"), "application/json")},
            data={
                "original_source": "LinkedIn Export",
                "authorization_basis": "User account",
                "permitted_use": "Outreach",
                "retrieval_date": "2026-12-26T10:00:00Z",
            },
        )
        import_id = imp.json()["import_id"]
        run_resp = client.post("/api/v1/runs", json={"phrase": "K12 B2B Sales", "source_mode": "manual_import", "import_id": import_id})
        run_id = run_resp.json()["run_id"]

        assert execute_run_pipeline(session_factory, run_id) == "READY_FOR_ANALYSIS"

        status_resp = client.get(f"/api/v1/runs/{run_id}/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["status"] == "READY_FOR_ANALYSIS"

        posts_resp = client.get(f"/api/v1/runs/{run_id}/posts")
        assert len(posts_resp.json()["posts"]) == 2

        people_resp = client.get(f"/api/v1/runs/{run_id}/people")
        assert people_resp.json()["total"] == 1
        person = people_resp.json()["people"][0]
        assert person["engagement_breadth"] == 2
        assert person["current_role"] == "Principal"
        assert person["organisation"] == "Oakridge School"
        assert person["provenance_status"] == "USER_ATTESTED"


def test_permanent_failure_and_retry_rejection(session_factory):
    run_id = _create_queued_run(session_factory, phrase="K12", source_mode="authorised")
    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        run.source_mode = "authorised"
        db.commit()

    status_out = execute_run_pipeline(session_factory, run_id)
    assert status_out == "failed"

    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        assert run.is_retryable is False
        assert run.error_code == "PERMANENT_PIPELINE_ERROR"

    app = create_app(start_worker=False)
    app.dependency_overrides[get_db] = lambda: session_factory()
    with TestClient(app) as client:
        retry_resp = client.post(f"/api/v1/runs/{run_id}/retry")
        assert retry_resp.status_code == 409
        assert retry_resp.json()["detail"]["error_code"] == "PERMANENT_FAILURE_NOT_RETRYABLE"


def test_retryable_failure_recovery_and_idempotent_retry(session_factory):
    class FlakyProvider(DataProvider):
        def __init__(self):
            self.calls = 0

        def discover_posts(self, phrase: str, limit: int = 5) -> DiscoveryResult:
            return DiscoveryResult(
                posts=[ProviderPost(canonical_url=None, demo_reference="demo://post/flaky-1", author_name="A", published_at=None, snippet="K12")],
                provider_name="flaky",
                source_mode="demo",
                provenance_status="SYNTHETIC",
                extraction_completeness="partial",
            )

        def extract_commenters(self, post: ProviderPost) -> CommenterExtractionResult:
            self.calls += 1
            if self.calls == 1:
                raise RetryablePipelineError("Simulated transient timeout")
            return CommenterExtractionResult(
                post_key=post.demo_reference or "",
                commenters=[ProviderCommenter(provider_person_id="fp-1", canonical_profile_url=None, demo_reference="demo://person/fp-1", full_name="Flaky User")],
                extraction_completeness="partial",
            )

        def enrich_profile(self, person: ProviderCommenter) -> ProviderCommenter:
            return person

    run_id = _create_queued_run(session_factory, phrase="K12", source_mode="demo")
    flaky = FlakyProvider()

    with pytest.raises(RetryablePipelineError):
        execute_run_pipeline(session_factory, run_id, provider_override=flaky)

    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        assert run.status == "failed"
        assert run.is_retryable is True
        run.status = "queued"
        db.commit()

    # Retry succeeds idempotently without duplicating the Post row created on attempt 1
    assert execute_run_pipeline(session_factory, run_id, provider_override=flaky) == "READY_FOR_ANALYSIS"
    with session_factory() as db:
        assert db.query(Post).filter(Post.search_run_id == run_id).count() == 1
        assert db.query(Person).filter(Person.search_run_id == run_id).count() == 1


def test_stale_heartbeat_restart_recovery_and_graceful_shutdown(session_factory):
    run_id = _create_queued_run(session_factory, phrase="K12", source_mode="demo")
    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        run.status = "running"
        run.current_stage = "commenter_extraction"
        run.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(seconds=120)
        db.commit()

    recovered = recover_stale_runs(session_factory, stale_seconds=60)
    assert recovered == 1
    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        assert run.status == "failed"
        assert run.error_code == "WORKER_INTERRUPTED"
        assert run.is_retryable is True
        assert run.failed_stage == "commenter_extraction"

    # SingleWorkerManager start & graceful stop
    worker = SingleWorkerManager(session_factory=session_factory, poll_interval=0.05)
    worker.start()
    worker.stop(timeout=2.0)


def test_database_error_during_pipeline_is_retryable(session_factory):
    class DbErrorProvider(DataProvider):
        def discover_posts(self, phrase: str, limit: int = 5):
            raise OperationalError("SELECT 1", {}, Exception("database is locked"))

        def extract_commenters(self, post: ProviderPost):
            raise NotImplementedError

        def enrich_profile(self, person: ProviderCommenter):
            return person

    run_id = _create_queued_run(session_factory, phrase="K12", source_mode="demo")
    with pytest.raises(OperationalError):
        execute_run_pipeline(session_factory, run_id, provider_override=DbErrorProvider())

    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        assert run.status == "failed"
        assert run.is_retryable is True

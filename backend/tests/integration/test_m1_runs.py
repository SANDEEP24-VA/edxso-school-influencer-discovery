import json
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import create_app
from app.models.entities import Base


@pytest.fixture()
def client():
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
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    app = create_app(start_worker=False)

    def _override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as tc:
        yield tc


def test_create_demo_run_and_short_phrase(client: TestClient):
    resp = client.post("/api/v1/runs", json={"phrase": "  K12  ", "source_mode": "demo"})
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["phrase"] == "K12"
    assert body["status"] == "queued"
    assert body["current_stage"] == "phrase_input"

    detail = client.get(f"/api/v1/runs/{body['run_id']}")
    assert detail.status_code == 200
    assert detail.json()["data_source_record"]["provenance_status"] == "SYNTHETIC"


def test_create_run_rejects_empty_and_oversized_phrase(client: TestClient):
    empty = client.post("/api/v1/runs", json={"phrase": "   ", "source_mode": "demo"})
    assert empty.status_code == 422

    too_long = client.post("/api/v1/runs", json={"phrase": "x" * 201, "source_mode": "demo"})
    assert too_long.status_code == 422


def test_create_manual_import_run_requires_valid_import_id(client: TestClient):
    missing = client.post("/api/v1/runs", json={"phrase": "K12 B2B Sales", "source_mode": "manual_import"})
    assert missing.status_code == 422

    invalid = client.post(
        "/api/v1/runs",
        json={"phrase": "K12 B2B Sales", "source_mode": "manual_import", "import_id": "does-not-exist"},
    )
    assert invalid.status_code == 404


def test_create_authorised_run_fails_when_unconfigured(client: TestClient):
    resp = client.post("/api/v1/runs", json={"phrase": "K12 B2B Sales", "source_mode": "authorised"})
    assert resp.status_code == 503
    assert resp.json()["detail"]["error_code"] == "AUTHORISED_PROVIDER_UNAVAILABLE"

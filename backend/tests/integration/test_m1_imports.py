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


def _prov_data():
    return {
        "original_source": "User LinkedIn Export",
        "authorization_basis": "User account export",
        "permitted_use": "Internal outreach evaluation",
        "retrieval_date": "2026-12-26T10:00:00Z",
    }


def test_import_lifecycle_json_and_delete(client: TestClient):
    payload = {
        "posts": [
            {
                "post_url": "https://www.linkedin.com/posts/k12-sales-101?utm_source=abc",
                "author_name": "Test Author",
                "snippet": "K12 B2B Sales discussion",
                "commenters": [
                    {
                        "profile_url": "https://linkedin.com/in/jane-doe/",
                        "full_name": "Jane Doe",
                        "current_role": "School Consultant",
                    }
                ],
            }
        ]
    }
    resp = client.post(
        "/api/v1/imports",
        files={"file": ("import.json", json.dumps(payload).encode("utf-8"), "application/json")},
        data=_prov_data(),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["provenance_status"] == "USER_ATTESTED"
    assert body["post_count"] == 1
    assert body["commenter_count"] == 1
    import_id = body["import_id"]

    get_resp = client.get(f"/api/v1/imports/{import_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["original_source"] == "User LinkedIn Export"

    del_resp = client.delete(f"/api/v1/imports/{import_id}")
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/imports/{import_id}").status_code == 404


def test_import_valid_csv(client: TestClient):
    csv_content = (
        "post_url,author_name,snippet,profile_url,full_name,current_role\n"
        "https://www.linkedin.com/posts/k12-01,Author A,K12 B2B Sales,https://www.linkedin.com/in/ravi-k,Ravi K,Principal\n"
    )
    resp = client.post(
        "/api/v1/imports",
        files={"file": ("import.csv", csv_content.encode("utf-8"), "text/csv")},
        data=_prov_data(),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["format"] == "csv"
    assert resp.json()["post_count"] == 1


def test_import_rejects_invalid_json_and_csv(client: TestClient):
    bad_json = client.post(
        "/api/v1/imports",
        files={"file": ("bad.json", b"{not valid json", "application/json")},
        data=_prov_data(),
    )
    assert bad_json.status_code == 422

    bad_csv = client.post(
        "/api/v1/imports",
        files={"file": ("bad.csv", b"col1,col2\nval1,val2\n", "text/csv")},
        data=_prov_data(),
    )
    assert bad_csv.status_code == 422


def test_import_rejects_oversized_upload(client: TestClient, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "max_import_bytes", 100)
    resp = client.post(
        "/api/v1/imports",
        files={"file": ("big.json", b"{" + b" " * 150 + b"}", "application/json")},
        data=_prov_data(),
    )
    assert resp.status_code == 413


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://www.linkedin.com/posts/1",
        "https://127.0.0.1/posts/1",
        "https://192.168.1.10/posts/1",
        "https://evil.com/posts/1",
        "https://linkedin.com.evil.com/posts/1",
    ],
)
def test_import_rejects_unsafe_urls(client: TestClient, bad_url: str):
    payload = {"posts": [{"post_url": bad_url, "commenters": [{"full_name": "Test User"}]}]}
    resp = client.post(
        "/api/v1/imports",
        files={"file": ("bad.json", json.dumps(payload).encode("utf-8"), "application/json")},
        data=_prov_data(),
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["error_code"] == "UNSAFE_OR_INVALID_URL"


def test_import_rejects_missing_provenance_and_duplicates(client: TestClient):
    payload = {"posts": [{"post_url": "https://www.linkedin.com/posts/p1", "commenters": [{"full_name": "A"}]}]}
    no_prov = client.post(
        "/api/v1/imports",
        files={"file": ("ok.json", json.dumps(payload).encode("utf-8"), "application/json")},
        data={"original_source": "Only one field"},
    )
    assert no_prov.status_code == 422

    dup_payload = {
        "posts": [
            {
                "post_url": "https://www.linkedin.com/posts/p1",
                "commenters": [
                    {"profile_url": "https://www.linkedin.com/in/same", "full_name": "Same User"},
                    {"profile_url": "https://linkedin.com/in/same/", "full_name": "Same User"},
                ],
            }
        ]
    }
    dup_resp = client.post(
        "/api/v1/imports",
        files={"file": ("dup.json", json.dumps(dup_payload).encode("utf-8"), "application/json")},
        data=_prov_data(),
    )
    assert dup_resp.status_code == 422
    assert dup_resp.json()["detail"]["error_code"] == "DUPLICATE_COMMENTER_IN_POST"

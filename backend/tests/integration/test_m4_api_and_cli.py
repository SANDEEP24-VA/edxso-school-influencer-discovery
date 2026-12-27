import json
from pathlib import Path
from fastapi.testclient import TestClient
import numpy as np
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from typer.testing import CliRunner

from app import cli as cli_module
from app.db.session import get_db
from app.main import create_app
from app.ml.qwen_classifier import ExtractedCriterionOutput, LLMClassificationResponse
from app.models.entities import Base, SearchRun
from app.services.analysis_service import run_analysis_and_ranking
from app.services.worker import execute_run_pipeline


class _FakeEmb:
    model_id = "fake-minilm"
    model_version = "1.0"
    vector_dim = 4

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.tile(np.array([0.8, 0.4, 0.2, 0.1], dtype=np.float32), (len(texts), 1))


class _FakeLLM:
    model_name = "qwen3:fake"

    def classify(self, profile_fields: dict[str, str | None]) -> LLMClassificationResponse:
        if profile_fields.get("current_role"):
            return LLMClassificationResponse(
                criteria=[
                    ExtractedCriterionOutput(
                        criterion_key="leadership",
                        detection_status="SUPPORTED",
                        suggested_rating=4,
                        supporting_claim="K12 Leader",
                        source_field="current_role",
                        supporting_text=profile_fields["current_role"],
                    )
                ]
            )
        return LLMClassificationResponse(criteria=[])


@pytest.fixture()
def test_env(monkeypatch):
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
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    app = create_app(start_worker=False)

    def _override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    monkeypatch.setattr(cli_module, "SessionLocal", Session)
    monkeypatch.setattr(cli_module, "_get_client", lambda: TestClient(app))
    monkeypatch.setattr(cli_module, "init_db", lambda: None)
    return Session, app


def test_api_runs_list_filtering_exports_and_delete(test_env):
    Session, app = test_env
    with TestClient(app) as client:
        r1 = client.post("/api/v1/runs", json={"phrase": "K12 B2B Sales", "source_mode": "demo"})
        assert r1.status_code == 202
        run_id = r1.json()["run_id"]

        # Unranked export -> 409
        assert client.get(f"/api/v1/runs/{run_id}/export/csv").status_code == 409
        assert client.get(f"/api/v1/runs/{run_id}/export/json").status_code == 409

        # List runs
        listed = client.get("/api/v1/runs?limit=10&offset=0")
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        # Execute M2 & M3 with fake backends
        assert execute_run_pipeline(Session, run_id) == "READY_FOR_ANALYSIS"
        with Session() as db:
            run = db.get(SearchRun, run_id)
            run_analysis_and_ranking(db, run=run, embedding_backend=_FakeEmb(), classifier_backend=_FakeLLM())

        # Results filtering
        res_filtered = client.get(f"/api/v1/runs/{run_id}/results?include_provisional=false")
        assert res_filtered.status_code == 200
        assert res_filtered.json()["provisional_people"] == []
        assert res_filtered.json()["insufficient_people"] == []

        # Streaming CSV & JSON exports
        csv_resp = client.get(f"/api/v1/runs/{run_id}/export/csv")
        assert csv_resp.status_code == 200
        assert "attachment; filename=" in csv_resp.headers["content-disposition"]
        assert "Radhika Nair (Synthetic)" in csv_resp.text

        json_resp = client.get(f"/api/v1/runs/{run_id}/export/json")
        assert json_resp.status_code == 200
        assert json_resp.json()["schema_version"] == "2.2"

        # Delete run
        del_resp = client.delete(f"/api/v1/runs/{run_id}")
        assert del_resp.status_code == 204
        assert client.get(f"/api/v1/runs/{run_id}").status_code == 404


def test_cli_end_to_end_demo_and_exports(test_env, tmp_path: Path, monkeypatch):
    from app.ml.embedder import EmbeddingModelUnavailableError, SentenceTransformerBackend

    Session, _ = test_env
    runner = CliRunner()

    doc_res = runner.invoke(cli_module.app, ["doctor"])
    assert doc_res.exit_code == 0
    assert "EDXSO Runtime Diagnostics" in doc_res.output

    run_res = runner.invoke(cli_module.app, ["run", "--phrase", "K12 B2B Sales", "--source-mode", "demo"])
    assert run_res.exit_code == 0
    # Extract run_id from output
    run_id = run_res.output.split("run_id=")[1].split()[0]

    assert runner.invoke(cli_module.app, ["status", run_id]).exit_code == 0
    assert runner.invoke(cli_module.app, ["posts", run_id]).exit_code == 0
    assert runner.invoke(cli_module.app, ["people", run_id]).exit_code == 0

    # Simulate missing embedder -> analyze exits cleanly with code 1 and clear error
    def _fail_encode(self, texts):
        raise EmbeddingModelUnavailableError("Simulated missing embedder")

    with monkeypatch.context() as mp:
        mp.setattr(SentenceTransformerBackend, "encode", _fail_encode)
        ana_missing = runner.invoke(cli_module.app, ["analyze", run_id])
        assert ana_missing.exit_code == 1
        assert "EMBEDDING_MODEL_UNAVAILABLE" in ana_missing.output

    # Run analysis with fake backends, then test CLI results & exports
    with Session() as db:
        run = db.get(SearchRun, run_id)
        run_analysis_and_ranking(db, run=run, embedding_backend=_FakeEmb(), classifier_backend=_FakeLLM())

    res_cli = runner.invoke(cli_module.app, ["results", run_id])
    assert res_cli.exit_code == 0
    assert "Ranked Results" in res_cli.output

    csv_out = tmp_path / "out.csv"
    exp_csv = runner.invoke(cli_module.app, ["export", run_id, "--format", "csv", "--output", str(csv_out)])
    assert exp_csv.exit_code == 0
    assert csv_out.exists()

    # Overwrite protection
    exp_dup = runner.invoke(cli_module.app, ["export", run_id, "--format", "csv", "--output", str(csv_out)])
    assert exp_dup.exit_code == 1

    json_out = tmp_path / "out.json"
    exp_json = runner.invoke(cli_module.app, ["export", run_id, "--format", "json", "--output", str(json_out)])
    assert exp_json.exit_code == 0
    assert json.loads(json_out.read_text(encoding="utf-8"))["schema_version"] == "2.2"

from fastapi.testclient import TestClient
import numpy as np
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import create_app
from app.ml.qwen_classifier import ExtractedCriterionOutput, LLMClassificationResponse, LLMUnavailableError
from app.models.entities import Base, DataSourceRecord, EvidenceClaim, ProfileAnalysis, RankingVersion, SearchRun
from app.services.analysis_service import run_analysis_and_ranking
from app.services.worker import execute_run_pipeline


class FakeEmbeddingBackend:
    model_id = "fake-minilm-v2"
    model_version = "1.0"
    vector_dim = 4

    def encode(self, texts: list[str]) -> np.ndarray:
        out = []
        for t in texts:
            tl = t.lower()
            v = np.array(
                [
                    1.0 if ("k12" in tl or "school" in tl or "principal" in tl) else 0.1,
                    1.0 if ("consultant" in tl or "advis" in tl) else 0.1,
                    1.0 if ("founder" in tl or "trustee" in tl) else 0.1,
                    1.0 if ("fintech" in tl or "cloud" in tl) else 0.0,
                ],
                dtype=np.float32,
            )
            out.append(v / (np.linalg.norm(v) or 1.0))
        return np.vstack(out)


class FakeQwenClient:
    model_name = "qwen3:4b-fake"

    def classify(self, profile_fields: dict[str, str | None]) -> LLMClassificationResponse:
        headline = profile_fields.get("headline") or ""
        role = profile_fields.get("current_role") or ""
        if "Principal" in headline:
            return LLMClassificationResponse(
                criteria=[
                    ExtractedCriterionOutput(
                        criterion_key="leadership",
                        detection_status="SUPPORTED",
                        suggested_rating=3,
                        supporting_claim="Former Principal",
                        source_field="headline",
                        supporting_text="Former Principal",
                    ),
                    ExtractedCriterionOutput(
                        criterion_key="consulting",
                        detection_status="SUPPORTED",
                        suggested_rating=4,
                        supporting_claim="K12 School Consultant",
                        source_field="current_role",
                        supporting_text="Independent K12 School Consultant",
                    ),
                ]
            )
        if "Trustee" in role:
            return LLMClassificationResponse(
                criteria=[
                    ExtractedCriterionOutput(
                        criterion_key="leadership",
                        detection_status="SUPPORTED",
                        suggested_rating=5,
                        supporting_claim="Managing Trustee & School Founder",
                        source_field="current_role",
                        supporting_text="Managing Trustee & School Founder",
                    )
                ]
            )
        return LLMClassificationResponse(criteria=[])


class UnavailableQwenClient:
    model_name = "qwen3:4b"

    def classify(self, profile_fields: dict[str, str | None]) -> LLMClassificationResponse:
        raise LLMUnavailableError("Ollama offline")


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


def _create_ready_demo_run(session_factory) -> str:
    with session_factory() as db:
        run = SearchRun(phrase="K12 B2B Sales", source_mode="demo", status="queued", current_stage="phrase_input")
        db.add(run)
        db.flush()
        db.add(
            DataSourceRecord(
                search_run_id=run.id,
                provider_name="demo_dataset_provider",
                source_mode="demo",
                provenance_status="SYNTHETIC",
                extraction_completeness="complete",
                limitations_disclosed={"is_synthetic": True},
            )
        )
        db.commit()
        run_id = run.id
    assert execute_run_pipeline(session_factory, run_id) == "READY_FOR_ANALYSIS"
    return run_id


def test_full_m3_analysis_ranking_results_and_idempotency(session_factory):
    run_id = _create_ready_demo_run(session_factory)

    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        rv1 = run_analysis_and_ranking(
            db,
            run=run,
            embedding_backend=FakeEmbeddingBackend(),
            classifier_backend=FakeQwenClient(),
        )
        assert rv1.rubric_version == "rubric_v2.2"
        assert run.status == "completed"

        # Idempotent re-rank replaces prior RankingVersion/ProfileAnalysis cleanly
        rv2 = run_analysis_and_ranking(
            db,
            run=run,
            embedding_backend=FakeEmbeddingBackend(),
            classifier_backend=FakeQwenClient(),
        )
        assert db.query(RankingVersion).filter(RankingVersion.search_run_id == run_id).count() == 1
        assert db.query(ProfileAnalysis).filter(ProfileAnalysis.ranking_version_id == rv2.id).count() == 7
        assert db.query(EvidenceClaim).count() >= 2

    # Verify /results partitioning via FastAPI TestClient
    app = create_app(start_worker=False)
    app.dependency_overrides[get_db] = lambda: session_factory()
    with TestClient(app) as client:
        resp = client.get(f"/api/v1/runs/{run_id}/results")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ranking_version"]["rubric_version"] == "rubric_v2.2"
        # Kiran Rao (ambiguous-kiran-01) has all fields missing -> insufficient_people
        assert len(body["insufficient_people"]) >= 1
        assert all(p["relevance_score"] is None for p in body["insufficient_people"])
        assert all(p["operational_confidence"] == "N/A" for p in body["supported_people"] + body["provisional_people"] + body["insufficient_people"])


def test_graceful_degradation_when_ollama_unavailable(session_factory):
    run_id = _create_ready_demo_run(session_factory)
    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        rv = run_analysis_and_ranking(
            db,
            run=run,
            embedding_backend=FakeEmbeddingBackend(),
            classifier_backend=UnavailableQwenClient(),
        )
        analyses = db.scalars(select(ProfileAnalysis).where(ProfileAnalysis.ranking_version_id == rv.id)).all()
        assert all(a.analysis_mode == "embedding_fallback" for a in analyses)
        # Synthetic demo records still get N/A confidence; non-semantic criteria are NOT_ASSESSABLE
        for a in analyses:
            assert a.criterion_assessments["leadership"]["assessment_status"] == "NOT_ASSESSABLE"


def test_rank_endpoint_validates_weights_and_503_when_embedder_missing(session_factory, monkeypatch):
    from app.ml.embedder import EmbeddingModelUnavailableError, SentenceTransformerBackend

    def _fail_encode(self, texts):
        raise EmbeddingModelUnavailableError("Simulated missing embedder")

    monkeypatch.setattr(SentenceTransformerBackend, "encode", _fail_encode)

    run_id = _create_ready_demo_run(session_factory)
    app = create_app(start_worker=False)
    app.dependency_overrides[get_db] = lambda: session_factory()
    with TestClient(app) as client:
        bad_weights = client.post(
            f"/api/v1/runs/{run_id}/rank",
            json={"weights": {"leadership": 50, "consulting": 50, "relationships": 10, "entrepreneurship": 0, "commercial": 0, "semantic": 0}},
        )
        assert bad_weights.status_code == 422

        no_emb = client.post(f"/api/v1/runs/{run_id}/rank")
        assert no_emb.status_code == 503
        assert no_emb.json()["detail"]["error_code"] == "EMBEDDING_MODEL_UNAVAILABLE"

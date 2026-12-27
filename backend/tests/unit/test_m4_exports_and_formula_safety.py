import csv
import io
import json
import numpy as np
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.exports.csv_exporter import CSV_COLUMNS, iter_csv_export, sanitize_csv_cell
from app.exports.json_exporter import JsonExportDocument, build_json_export
from app.ml.qwen_classifier import ExtractedCriterionOutput, LLMClassificationResponse
from app.models.entities import Base, DataSourceRecord, ImportBatch, Person, SearchRun
from app.services.analysis_service import run_analysis_and_ranking
from app.services.worker import execute_run_pipeline


@pytest.mark.parametrize(
    "payload,expected_prefix",
    [
        ("=1+1", "'=1+1"),
        ("+SUM(1,2)", "'+SUM(1,2)"),
        ("-1+2", "'-1+2"),
        ("@SUM(A1:A2)", "'@SUM(A1:A2)"),
        ("\t=1+1", "'\t=1+1"),
        ("   =1+1", "'   =1+1"),
        ("\r=1+1", "'\r=1+1"),
    ],
)
def test_csv_formula_injection_neutralization(payload: str, expected_prefix: str):
    assert sanitize_csv_cell(payload) == expected_prefix


def test_csv_sanitizer_preserves_numbers_booleans_and_safe_text():
    assert sanitize_csv_cell(None) == ""
    assert sanitize_csv_cell(85.5) == "85.5"
    assert sanitize_csv_cell(True) == "true"
    assert sanitize_csv_cell("K12 School Principal, Bengaluru") == "K12 School Principal, Bengaluru"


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
                        supporting_claim="Principal",
                        source_field="current_role",
                        supporting_text=profile_fields["current_role"],
                    )
                ]
            )
        return LLMClassificationResponse(criteria=[])


@pytest.fixture()
def ranked_session():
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
    db = Session()
    try:
        from datetime import datetime, timezone

        batch = ImportBatch(
            file_name="evil_names.json",
            format="json",
            byte_size=100,
            original_source="Test",
            authorization_basis="Test",
            permitted_use="Test",
            retrieval_date=datetime.now(timezone.utc),
            raw_payload={
                "posts": [
                    {
                        "post_url": "https://www.linkedin.com/posts/m4-1",
                        "author_name": "=CMD()",
                        "snippet": "Line1\nLine2, \"quoted\" unicode: शिक्षिका",
                        "commenters": [
                            {
                                "profile_url": "https://www.linkedin.com/in/evil-1",
                                "full_name": "=1+1",
                                "current_role": "School Principal",
                                "organisation": "   +SUM(1,2)",
                                "headline": "Former Principal, \"K12\"",
                            }
                        ],
                    },
                    {
                        "post_url": "https://www.linkedin.com/posts/m4-2",
                        "author_name": "Author 2",
                        "snippet": "Second post",
                        "commenters": [
                            {
                                "profile_url": "https://www.linkedin.com/in/evil-1",
                                "full_name": "=1+1",
                            },
                            {
                                "profile_url": "https://www.linkedin.com/in/sparse-2",
                                "full_name": "Sparse User",
                            },
                        ],
                    },
                ]
            },
        )
        db.add(batch)
        db.flush()
        run = SearchRun(phrase="K12 B2B Sales", source_mode="manual_import", import_batch_id=batch.id)
        db.add(run)
        db.flush()
        db.add(
            DataSourceRecord(
                search_run_id=run.id,
                provider_name="manual_import_provider",
                source_mode="manual_import",
                provenance_status="USER_ATTESTED",
                extraction_completeness="partial",
                limitations_disclosed={"disclosure": "User-supplied"},
            )
        )
        db.commit()
        run_id = run.id
    finally:
        db.close()

    execute_run_pipeline(Session, run_id)
    with Session() as db:
        run = db.get(SearchRun, run_id)
        run_analysis_and_ranking(db, run=run, embedding_backend=_FakeEmb(), classifier_backend=_FakeLLM())
    yield Session, run_id


def test_csv_and_json_exports_preserve_traceability_and_formula_safety(ranked_session):
    Session, run_id = ranked_session
    with Session() as db:
        csv_text = "".join(iter_csv_export(db, run_id))
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        assert tuple(rows[0].keys()) == CSV_COLUMNS
        assert len(rows) == 2

        evil_row = next(r for r in rows if r["full_name"] == "'=1+1")
        assert evil_row["organisation"] == "'+SUM(1,2)"
        assert evil_row["linked_post_count"] == "2"
        assert len(evil_row["linked_post_urls"].split("|")) == 2

        sparse_row = next(r for r in rows if r["full_name"] == "Sparse User")
        assert sparse_row["relevance_score"] == ""
        assert sparse_row["assessment_status"] == "INSUFFICIENT_EVIDENCE"
        assert "NOT_ASSESSABLE" in sparse_row["criterion_scores"]

        # DB value must remain untouched by CSV sanitization
        db_person = db.query(Person).filter(Person.id == evil_row["person_id"]).one()
        assert db_person.full_name == "=1+1"

        # JSON export must NOT have CSV single-quote prefixes and must validate against schema
        json_doc = build_json_export(db, run_id)
        assert isinstance(json_doc, JsonExportDocument)
        assert json_doc.schema_version == "2.2"
        json_evil = next(p for p in json_doc.ranked_people if p.full_name == "=1+1")
        assert json_evil.organisation == "+SUM(1,2)"  # normalized whitespace, not CSV-quoted
        assert len(json_evil.linked_posts) == 2

        json_sparse = next(p for p in json_doc.ranked_people if p.full_name == "Sparse User")
        assert json_sparse.relevance_score is None
        assert json_sparse.assessment_status == "INSUFFICIENT_EVIDENCE"

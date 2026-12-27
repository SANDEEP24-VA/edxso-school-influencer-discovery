import logging
import sys
import threading
import types

from fastapi.testclient import TestClient
import numpy as np
import pytest
from sqlalchemy import create_engine, text

from app.db.init_db import init_db
from app.main import create_app
from app.ml import embedder as embedder_mod
from app.ml.embedder import EmbeddingModelUnavailableError, SentenceTransformerBackend
from app.services.governance import purge_expired_records


def test_concurrent_minilm_init_single_load_and_failure_not_cached(monkeypatch):
    load_count = 0
    count_lock = threading.Lock()

    class FakeST:
        def __init__(self, model_id: str):
            nonlocal load_count
            with count_lock:
                load_count += 1
            if model_id == "broken-model":
                raise RuntimeError("corrupt weights")

        def encode(self, texts, normalize_embeddings=True):
            return np.ones((len(texts), 384), dtype=np.float32)

    fake_pkg = types.ModuleType("sentence_transformers")
    fake_pkg.SentenceTransformer = FakeST  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_pkg)
    monkeypatch.setattr(embedder_mod, "_MODEL_CACHE", {})

    # 1. Failed load must NOT poison cache
    broken = SentenceTransformerBackend(model_id="broken-model")
    with pytest.raises(EmbeddingModelUnavailableError):
        broken.encode(["hello"])
    assert "broken-model" not in embedder_mod._MODEL_CACHE

    # 2. Concurrent threads initialize model exactly once
    load_count = 0
    barrier = threading.Barrier(4)
    results = []

    def _worker():
        barrier.wait()
        b = SentenceTransformerBackend(model_id="concurrent-test-model")
        vec = b.encode(["K12 School Principal"])
        results.append(vec.shape)

    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert load_count == 1
    assert results == [(1, 384)] * 4


def test_existing_sqlite_schema_upgrade_preserves_rows_and_is_idempotent(tmp_path):
    db_path = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{db_path}", future=True)
    with eng.begin() as conn:
        # Simulate pre-hardening evidence_claim table without claim_trust_level/provenance_status/requires_review
        conn.execute(text("""
            CREATE TABLE evidence_claim (
                id VARCHAR(36) PRIMARY KEY,
                profile_analysis_id VARCHAR(36) NOT NULL,
                source_record_id VARCHAR(36) NOT NULL,
                criterion_key VARCHAR(64) NOT NULL,
                claim VARCHAR(255) NOT NULL,
                source_field VARCHAR(64) NOT NULL,
                supporting_text TEXT NOT NULL,
                validation_status VARCHAR(32) NOT NULL,
                validated_at DATETIME
            );
        """))
        conn.execute(text("""
            INSERT INTO evidence_claim (id, profile_analysis_id, source_record_id, criterion_key, claim, source_field, supporting_text, validation_status)
            VALUES ('ec-1', 'pa-1', 'ds-1', 'leadership', 'Former Principal', 'headline', 'Former Principal', 'VERIFIED');
        """))

    init_db(target_engine=eng)
    init_db(target_engine=eng)  # Repeated upgrade must be idempotent

    with eng.connect() as conn:
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(evidence_claim);")).fetchall()}
        assert {"claim_trust_level", "provenance_status", "requires_review"}.issubset(cols)
        row = conn.execute(text("SELECT id, claim, claim_trust_level, provenance_status, requires_review FROM evidence_claim WHERE id='ec-1';")).fetchone()
        assert row == ("ec-1", "Former Principal", "SOURCE_GROUNDED", "SOURCE_ASSERTED", 0)
    eng.dispose()


def test_api_error_responses_and_safe_500_logging(caplog):
    app = create_app(start_worker=False)

    @app.get("/_test_boom")
    def _boom():
        raise RuntimeError("sensitive internal db password or path")

    with TestClient(app, raise_server_exceptions=False) as client:
        # Normal 404 must remain 404 (not swallowed into 500)
        r404 = client.get("/api/v1/runs/does-not-exist")
        assert r404.status_code == 404
        assert r404.json()["detail"]["error_code"] == "RUN_NOT_FOUND"

        # Unhandled 500 must hide internal message from client while logging server-side
        with caplog.at_level(logging.ERROR, logger="edxso.api"):
            r500 = client.get("/_test_boom")
        assert r500.status_code == 500
        assert r500.json()["detail"]["error_code"] == "INTERNAL_SERVER_ERROR"
        assert "sensitive internal" not in r500.text
        assert any("sensitive internal" in rec.exc_text for rec in caplog.records if rec.exc_text)

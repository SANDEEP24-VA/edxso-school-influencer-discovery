import json
from pathlib import Path
import numpy as np
import pytest
from typer.testing import CliRunner

from app.cli import app as cli_app
from app.ml.annotation_workflow import SIX_CRITERIA
from app.ml.benchmark_runner import (
    BenchmarkDataset,
    render_benchmark_markdown_report,
    run_benchmark,
    validate_benchmark_dataset,
)
from app.ml.embedder import EmbeddingModelUnavailableError
from app.ml.evaluation import INSUFFICIENT_INFORMATION
from app.ml.qwen_classifier import ExtractedCriterionOutput, LLMClassificationResponse, LLMUnavailableError


class _FakeEmbeddingBackend:
    model_id = "fake-minilm-test"
    model_version = "1.0"
    vector_dim = 4

    def encode(self, texts: list[str]) -> np.ndarray:
        vecs = []
        for t in texts:
            tl = t.lower()
            if "principal" in tl or "trustee" in tl or "school" in tl:
                vecs.append([0.9, 0.2, 0.1, 0.0])
            else:
                vecs.append([0.1, 0.1, 0.9, 0.1])
        return np.asarray(vecs, dtype=np.float32)


class _SpyLLMBackend:
    model_name = "fake-qwen3-test"

    def __init__(self):
        self.received_payloads: list[dict] = []

    def classify(self, profile_fields: dict[str, str | None]) -> LLMClassificationResponse:
        self.received_payloads.append(dict(profile_fields))
        role = profile_fields.get("current_role") or ""
        if "Principal" in role:
            return LLMClassificationResponse(
                criteria=[
                    ExtractedCriterionOutput(
                        criterion_key="leadership",
                        detection_status="SUPPORTED",
                        suggested_rating=4,
                        indicator_id="principal",
                        supporting_claim="Serves as Principal",
                        source_field="current_role",
                        supporting_text=role,
                    ),
                    ExtractedCriterionOutput(criterion_key="consulting", detection_status="NOT_SUPPORTED", suggested_rating=0),
                    ExtractedCriterionOutput(criterion_key="relationships", detection_status="NOT_ASSESSABLE"),
                    ExtractedCriterionOutput(criterion_key="entrepreneurship", detection_status="NOT_SUPPORTED", suggested_rating=0),
                    ExtractedCriterionOutput(criterion_key="commercial", detection_status="NOT_SUPPORTED", suggested_rating=0),
                ]
            )
        return LLMClassificationResponse(
            criteria=[
                ExtractedCriterionOutput(criterion_key="leadership", detection_status="NOT_ASSESSABLE"),
                ExtractedCriterionOutput(criterion_key="consulting", detection_status="NOT_ASSESSABLE"),
                ExtractedCriterionOutput(criterion_key="relationships", detection_status="NOT_ASSESSABLE"),
                ExtractedCriterionOutput(criterion_key="entrepreneurship", detection_status="NOT_ASSESSABLE"),
                ExtractedCriterionOutput(criterion_key="commercial", detection_status="NOT_ASSESSABLE"),
            ]
        )


def _crit(pos: bool = False) -> dict[str, str]:
    out = {c: "NOT_SUPPORTED" for c in SIX_CRITERIA}
    if pos:
        out["school_leadership_and_ownership"] = "SUPPORTED"
        out["semantic_relevance"] = "SUPPORTED"
    return out


def _synthetic_benchmark_payload() -> dict:
    """Synthetic test fixture only — never real benchmark evidence."""
    return {
        "benchmark_dataset_id": "syn_bench",
        "dataset_version": "v1.0",
        "is_synthetic_test_fixture": True,
        "human_agreement_metadata": {"weighted_kappa": 0.82},
        "cases": [
            {
                "benchmark_dataset_id": "syn_bench",
                "dataset_version": "v1.0",
                "query_id": "q1",
                "search_phrase": "K12 B2B Sales",
                "person_id": "p_dev_1",
                "current_role": "School Principal",
                "headline": "Principal at Dev Academy",
                "organisation": "Dev Academy",
                "source_provenance": "SYNTHETIC",
                "source_reference": "demo://p_dev_1",
                "adjudication_status": "ADJUDICATED",
                "adjudicated_grade": 3,
                "adjudicated_criteria": _crit(pos=True),
            },
            {
                "benchmark_dataset_id": "syn_bench",
                "dataset_version": "v1.0",
                "query_id": "q1",
                "search_phrase": "K12 B2B Sales",
                "person_id": "p_eval_1",
                "current_role": "School Principal",
                "headline": "Principal at Eval Academy",
                "organisation": "Eval Academy",
                "source_provenance": "SYNTHETIC",
                "source_reference": "demo://p_eval_1",
                "adjudication_status": "AGREED",
                "adjudicated_grade": 3,
                "adjudicated_criteria": _crit(pos=True),
            },
            {
                "benchmark_dataset_id": "syn_bench",
                "dataset_version": "v1.0",
                "query_id": "q1",
                "search_phrase": "K12 B2B Sales",
                "person_id": "p_eval_2",
                "current_role": "Pastry Chef",
                "headline": "Artisan Baker",
                "organisation": "Bakery Co",
                "source_provenance": "SYNTHETIC",
                "source_reference": "demo://p_eval_2",
                "adjudication_status": "ADJUDICATED",
                "adjudicated_grade": 0,
                "adjudicated_criteria": _crit(pos=False),
            },
            {
                "benchmark_dataset_id": "syn_bench",
                "dataset_version": "v1.0",
                "query_id": "q2",
                "search_phrase": "K12 EdTech Partnerships",
                "person_id": "p_eval_3",
                "current_role": None,
                "headline": None,
                "organisation": None,
                "source_provenance": "SYNTHETIC",
                "source_reference": "demo://p_eval_3",
                "adjudication_status": "ADJUDICATED",
                "adjudicated_grade": INSUFFICIENT_INFORMATION,
                "adjudicated_criteria": {c: "NOT_ASSESSABLE" for c in SIX_CRITERIA},
            },
            {
                "benchmark_dataset_id": "syn_bench",
                "dataset_version": "v1.0",
                "query_id": "q2",
                "search_phrase": "K12 EdTech Partnerships",
                "person_id": "p_unresolved",
                "current_role": "Teacher",
                "headline": "Teacher",
                "organisation": "School Z",
                "source_provenance": "SYNTHETIC",
                "source_reference": "demo://p_unresolved",
                "adjudication_status": "PENDING",
                "adjudicated_grade": 1,
                "adjudicated_criteria": _crit(pos=False),
            },
        ],
    }


def test_benchmark_runner_three_models_label_isolation_and_report(tmp_path: Path):
    ds_file = tmp_path / "syn_bench.json"
    ds_file.write_text(json.dumps(_synthetic_benchmark_payload()), encoding="utf-8")

    ds, unresolved = validate_benchmark_dataset(ds_file)
    assert unresolved == 1
    assert len(ds.cases) == 4

    spy_llm = _SpyLLMBackend()
    report = run_benchmark(
        dataset=ds,
        unresolved_adjudication_count=unresolved,
        split_mode="eval",
        embedding_backend=_FakeEmbeddingBackend(),
        llm_backend=spy_llm,
        output_dir=tmp_path / "out",
    )
    assert report["status"] == "SYNTHETIC_SOFTWARE_TEST"
    assert report["duplicate_identity_leakage_count"] == 0
    assert report["unresolved_adjudication_count"] == 1
    assert set(report["results"].keys()) == {"tfidf", "minilm", "minilm_qwen3"}

    # Verify human labels never reached the LLM backend
    for payload in spy_llm.received_payloads:
        assert "adjudicated_grade" not in payload
        assert "adjudicated_criteria" not in payload

    md = render_benchmark_markdown_report(report)
    assert "| Metric | TF-IDF | MiniLM | MiniLM + Qwen3 |" in md
    assert "SYNTHETIC TEST FIXTURE OUTPUT" in md


def test_empty_benchmark_and_model_failure_handling():
    empty_ds = BenchmarkDataset(benchmark_dataset_id="empty", dataset_version="v1", cases=[])
    empty_rep = run_benchmark(dataset=empty_ds)
    assert empty_rep["status"] == "NO_REAL_WORLD_BENCHMARK_RESULTS_AVAILABLE"
    assert "NO REAL-WORLD BENCHMARK RESULTS AVAILABLE" in render_benchmark_markdown_report(empty_rep)

    class _FailingEmbedder:
        model_id = "missing-minilm"
        model_version = "1.0"
        vector_dim = 384

        def encode(self, texts: list[str]) -> np.ndarray:
            raise EmbeddingModelUnavailableError("missing sentence-transformers")

    class _FailingLLM:
        model_name = "missing-qwen3"

        def classify(self, profile_fields):
            raise LLMUnavailableError("ollama down")

    ds = BenchmarkDataset.model_validate(_synthetic_benchmark_payload())
    ds.cases = [c for c in ds.cases if c.adjudication_status != "PENDING"]

    with pytest.raises(EmbeddingModelUnavailableError):
        run_benchmark(dataset=ds, models=("minilm",), embedding_backend=_FailingEmbedder())

    with pytest.raises(LLMUnavailableError):
        run_benchmark(
            dataset=ds,
            models=("minilm_qwen3",),
            embedding_backend=_FakeEmbeddingBackend(),
            llm_backend=_FailingLLM(),
        )


def test_cli_eval_benchmark_commands(tmp_path: Path):
    ds_file = tmp_path / "syn_bench.json"
    ds_file.write_text(json.dumps(_synthetic_benchmark_payload()), encoding="utf-8")
    runner = CliRunner()

    r_val = runner.invoke(cli_app, ["eval", "validate-dataset", "--dataset", str(ds_file)])
    assert r_val.exit_code == 0, r_val.output
    assert "unresolved_excluded=1" in r_val.output

    r_split = runner.invoke(cli_app, ["eval", "prepare-split", "--dataset", str(ds_file)])
    assert r_split.exit_code == 0, r_split.output
    assert "leakage=0" in r_split.output

    out_dir = tmp_path / "benchmarks"
    r_run = runner.invoke(
        cli_app,
        ["eval", "run", "--dataset", str(ds_file), "--models", "tfidf", "--output-dir", str(out_dir)],
    )
    assert r_run.exit_code == 0, r_run.output
    saved_files = list(out_dir.glob("benchmark_*.json"))
    assert len(saved_files) == 1

    md_out = tmp_path / "report.md"
    r_rep = runner.invoke(cli_app, ["eval", "report", "--input", str(saved_files[0]), "--output", str(md_out)])
    assert r_rep.exit_code == 0, r_rep.output
    assert "| Metric | TF-IDF | MiniLM | MiniLM + Qwen3 |" in md_out.read_text(encoding="utf-8")

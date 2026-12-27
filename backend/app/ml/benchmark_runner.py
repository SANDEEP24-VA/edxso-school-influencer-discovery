from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field, model_validator

from app.config import settings
from app.ml.annotation_workflow import SIX_CRITERIA
from app.ml.embedder import (
    EmbeddingBackend,
    FieldAwareSemanticEmbedder,
    SentenceTransformerBackend,
)
from app.ml.evaluation import (
    CRITERION_NOT_ASSESSABLE,
    CRITERION_NOT_SUPPORTED,
    CRITERION_SUPPORTED,
    INSUFFICIENT_INFORMATION,
    evaluate_criterion_classification,
    evaluate_queries,
    fit_tfidf_baseline_on_dev,
    score_tfidf_with_vectorizer,
    split_dev_eval_safely,
)
from app.ml.qwen_classifier import ClassifierBackend, Qwen3OllamaClient
from app.models.entities import DataSourceRecord, Person
from app.services.ranking import RUBRIC_VERSION, evaluate_and_rank_person

BENCHMARK_CODE_VERSION = "benchmark_runner_v1"

# Maps evaluation criterion keys to production ranking criterion keys.
EVAL_TO_PROD_CRITERION: dict[str, str] = {
    "school_leadership_and_ownership": "leadership",
    "multi_school_consulting_and_advisory": "consulting",
    "school_decision_maker_relationships": "relationships",
    "education_entrepreneurship": "entrepreneurship",
    "k12_b2b_commercial_relevance": "commercial",
    "semantic_relevance": "semantic",
}


class BenchmarkCaseInput(BaseModel):
    benchmark_dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    query_id: str = Field(min_length=1)
    search_phrase: str = Field(min_length=1)
    person_id: str = Field(min_length=1)
    canonical_profile_url: str | None = None
    provider_person_id: str | None = None
    full_name: str = Field(default="De-identified Candidate")
    current_role: str | None = None
    headline: str | None = None
    organisation: str | None = None
    location: str | None = None
    about: str | None = None
    experience_summary: str | None = None
    school_evidence: str | None = None
    source_provenance: Literal["VERIFIED", "USER_ATTESTED", "UNVERIFIED", "SYNTHETIC"]
    source_reference: str = Field(min_length=1)
    adjudication_status: Literal["AGREED", "ADJUDICATED", "PENDING"] = "ADJUDICATED"
    adjudicated_grade: int | str
    adjudicated_criteria: dict[str, Literal["SUPPORTED", "NOT_SUPPORTED", "NOT_ASSESSABLE"]]

    @model_validator(mode="after")
    def validate_case(self) -> BenchmarkCaseInput:
        if self.adjudicated_grade != INSUFFICIENT_INFORMATION:
            if (
                isinstance(self.adjudicated_grade, bool)
                or not isinstance(self.adjudicated_grade, int)
                or self.adjudicated_grade not in (0, 1, 2, 3)
            ):
                raise ValueError(
                    "adjudicated_grade must be 0, 1, 2, 3, or 'INSUFFICIENT_INFORMATION'"
                )
        missing = [c for c in SIX_CRITERIA if c not in self.adjudicated_criteria]
        if missing:
            raise ValueError(f"Missing adjudicated_criteria keys: {missing}")
        return self


class BenchmarkDataset(BaseModel):
    benchmark_dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    is_synthetic_test_fixture: bool = False
    human_agreement_metadata: dict[str, Any] = Field(default_factory=dict)
    cases: list[BenchmarkCaseInput] = Field(default_factory=list)


@dataclass(slots=True)
class ModelCandidateInput:
    """Label-free candidate view passed to ranking models (no human grades or criteria)."""
    query_id: str
    search_phrase: str
    person_id: str
    full_name: str
    current_role: str | None
    headline: str | None
    organisation: str | None
    location: str | None
    about: str | None
    experience_summary: str | None
    school_evidence: str | None
    source_provenance: str
    source_reference: str


@dataclass(slots=True)
class CandidatePrediction:
    query_id: str
    person_id: str
    model_name: str
    raw_score: float | None
    rank: int | None
    assessment_status: str
    predicted_criteria: dict[str, str]
    model_version: str
    model_config: dict[str, Any]
    inference_timestamp: str


def _to_model_input(case: BenchmarkCaseInput) -> ModelCandidateInput:
    return ModelCandidateInput(
        query_id=case.query_id,
        search_phrase=case.search_phrase,
        person_id=case.person_id,
        full_name=case.full_name,
        current_role=case.current_role,
        headline=case.headline,
        organisation=case.organisation,
        location=case.location,
        about=case.about,
        experience_summary=case.experience_summary,
        school_evidence=case.school_evidence,
        source_provenance=case.source_provenance,
        source_reference=case.source_reference,
    )


def _rank_predictions_deterministically(preds: list[CandidatePrediction]) -> list[CandidatePrediction]:
    """Rank assessable candidates by (-raw_score, person_id); leave unassessable unranked (None)."""
    scored = [p for p in preds if p.raw_score is not None]
    unscored = [p for p in preds if p.raw_score is None]
    scored.sort(key=lambda p: (-float(p.raw_score), p.person_id))  # type: ignore[arg-type]
    for idx, p in enumerate(scored, start=1):
        p.rank = idx
    unscored.sort(key=lambda p: p.person_id)
    for p in unscored:
        p.rank = None
    return scored + unscored


def predict_tfidf_baseline(
    *,
    dev_inputs: list[ModelCandidateInput],
    eval_inputs: list[ModelCandidateInput],
) -> list[CandidatePrediction]:
    """Fit TF-IDF strictly on dev_inputs and score each query's eval_inputs independently."""
    dev_dicts = [
        {
            "person_id": d.person_id,
            "current_role": d.current_role,
            "headline": d.headline,
            "organisation": d.organisation,
            "experience_summary": d.experience_summary,
            "about": d.about,
            "school_related_evidence": d.school_evidence,
        }
        for d in dev_inputs
    ]
    vectorizer = fit_tfidf_baseline_on_dev(dev_dicts)
    ts = datetime.now(timezone.utc).isoformat()
    cfg = {"dev_vocab_size": len(vectorizer.doc_freq), "dev_docs": vectorizer.n_docs}

    by_query: dict[str, list[ModelCandidateInput]] = {}
    for item in eval_inputs:
        by_query.setdefault(item.query_id, []).append(item)

    all_preds: list[CandidatePrediction] = []
    for qid, q_items in sorted(by_query.items()):
        phrase = q_items[0].search_phrase
        prof_dicts = [
            {
                "person_id": x.person_id,
                "current_role": x.current_role,
                "headline": x.headline,
                "organisation": x.organisation,
                "experience_summary": x.experience_summary,
                "about": x.about,
                "school_related_evidence": x.school_evidence,
            }
            for x in q_items
        ]
        scores = score_tfidf_with_vectorizer(vectorizer, prof_dicts, phrase)
        q_preds: list[CandidatePrediction] = []
        for x in q_items:
            has_text = any(
                bool((getattr(x, f) or "").strip())
                for f in ("current_role", "headline", "organisation", "experience_summary", "about", "school_evidence")
            )
            raw_score = scores[x.person_id] if has_text else None
            q_preds.append(
                CandidatePrediction(
                    query_id=qid,
                    person_id=x.person_id,
                    model_name="tfidf",
                    raw_score=raw_score,
                    rank=None,
                    assessment_status="ASSESSED" if has_text else "INSUFFICIENT_EVIDENCE",
                    predicted_criteria={c: CRITERION_NOT_ASSESSABLE for c in SIX_CRITERIA},
                    model_version="tfidf_dev_fit_v1",
                    model_config=cfg,
                    inference_timestamp=ts,
                )
            )
        all_preds.extend(_rank_predictions_deterministically(q_preds))
    return all_preds


def predict_minilm_baseline(
    *,
    eval_inputs: list[ModelCandidateInput],
    embedding_backend: EmbeddingBackend | None = None,
) -> list[CandidatePrediction]:
    """Run the production field-aware MiniLM embedder without Qwen3."""
    backend = embedding_backend or SentenceTransformerBackend()
    embedder = FieldAwareSemanticEmbedder(backend=backend)
    ts = datetime.now(timezone.utc).isoformat()
    cfg = {
        "embedding_model_id": backend.model_id,
        "preprocessing_version": settings.preprocessing_version,
        "thresholds": list(embedder.thresholds),
    }

    by_query: dict[str, list[ModelCandidateInput]] = {}
    for item in eval_inputs:
        by_query.setdefault(item.query_id, []).append(item)

    all_preds: list[CandidatePrediction] = []
    for qid, q_items in sorted(by_query.items()):
        q_preds: list[CandidatePrediction] = []
        for x in q_items:
            sem = embedder.evaluate_profile(
                {
                    "current_role": x.current_role,
                    "headline": x.headline,
                    "organisation": x.organisation,
                    "experience_summary": x.experience_summary,
                    "school_evidence": x.school_evidence,
                }
            )
            crit_map = {c: CRITERION_NOT_ASSESSABLE for c in SIX_CRITERIA}
            if sem.status == "ASSESSED" and sem.semantic_rating is not None:
                crit_map["semantic_relevance"] = (
                    CRITERION_SUPPORTED if sem.semantic_rating >= 2 else CRITERION_NOT_SUPPORTED
                )
            q_preds.append(
                CandidatePrediction(
                    query_id=qid,
                    person_id=x.person_id,
                    model_name="minilm",
                    raw_score=sem.semantic_agg_score,
                    rank=None,
                    assessment_status=sem.status,
                    predicted_criteria=crit_map,
                    model_version=backend.model_id,
                    model_config=cfg,
                    inference_timestamp=ts,
                )
            )
        all_preds.extend(_rank_predictions_deterministically(q_preds))
    return all_preds


def _map_prod_criteria_to_eval(prod_assessments: dict[str, dict]) -> dict[str, str]:
    mapped: dict[str, str] = {}
    for eval_key, prod_key in EVAL_TO_PROD_CRITERION.items():
        ca = prod_assessments.get(prod_key) or {}
        if ca.get("assessment_status") != "ASSESSED" or ca.get("rating") is None:
            mapped[eval_key] = CRITERION_NOT_ASSESSABLE
        elif int(ca["rating"]) >= 1:
            mapped[eval_key] = CRITERION_SUPPORTED
        else:
            mapped[eval_key] = CRITERION_NOT_SUPPORTED
    return mapped


def predict_hybrid_production(
    *,
    eval_inputs: list[ModelCandidateInput],
    embedding_backend: EmbeddingBackend | None = None,
    llm_backend: ClassifierBackend | None = None,
) -> list[CandidatePrediction]:
    """Run the actual production MiniLM + Qwen3 + evidence validation + 6-criterion ranking service."""
    emb_backend = embedding_backend or SentenceTransformerBackend()
    llm_client = llm_backend or Qwen3OllamaClient()
    embedder = FieldAwareSemanticEmbedder(backend=emb_backend)
    ts = datetime.now(timezone.utc).isoformat()
    cfg = {
        "embedding_model_id": emb_backend.model_id,
        "llm_model": llm_client.model_name,
        "rubric_version": RUBRIC_VERSION,
        "preprocessing_version": settings.preprocessing_version,
    }

    by_query: dict[str, list[ModelCandidateInput]] = {}
    for item in eval_inputs:
        by_query.setdefault(item.query_id, []).append(item)

    all_preds: list[CandidatePrediction] = []
    for qid, q_items in sorted(by_query.items()):
        q_preds: list[CandidatePrediction] = []
        for x in q_items:
            person = Person(
                id=x.person_id,
                search_run_id=f"bench_{qid}",
                data_source_record_id=f"bench_src_{x.person_id}",
                full_name=x.full_name,
                current_role=x.current_role,
                organisation=x.organisation,
                location=x.location,
                headline=x.headline,
                about=x.about,
                experience_summary=x.experience_summary,
                provenance_status=x.source_provenance,
            )
            src_rec = DataSourceRecord(
                id=f"bench_src_{x.person_id}",
                provider_name="benchmark_eval",
                source_mode="manual_import",
                provenance_status=x.source_provenance,
                extraction_completeness="FULL",
            )
            sem = embedder.evaluate_profile(
                {
                    "current_role": x.current_role,
                    "headline": x.headline,
                    "organisation": x.organisation,
                    "experience_summary": x.experience_summary,
                    "school_evidence": x.school_evidence,
                }
            )
            llm_resp = llm_client.classify(
                {
                    "current_role": x.current_role,
                    "organisation": x.organisation,
                    "location": x.location,
                    "headline": x.headline,
                    "about": x.about,
                    "experience_summary": x.experience_summary,
                }
            )
            rank_res = evaluate_and_rank_person(
                person=person,
                source_record=src_rec,
                semantic=sem,
                llm_response=llm_resp,
                analysis_mode="full_llm_embedding",
            )
            q_preds.append(
                CandidatePrediction(
                    query_id=qid,
                    person_id=x.person_id,
                    model_name="minilm_qwen3",
                    raw_score=rank_res.relevance_score,
                    rank=None,
                    assessment_status=rank_res.assessment_status,
                    predicted_criteria=_map_prod_criteria_to_eval(rank_res.criterion_assessments),
                    model_version=f"{emb_backend.model_id}+{llm_client.model_name}",
                    model_config=cfg,
                    inference_timestamp=ts,
                )
            )
        all_preds.extend(_rank_predictions_deterministically(q_preds))
    return all_preds


def _evaluate_model_predictions(
    *,
    cases: list[BenchmarkCaseInput],
    predictions: list[CandidatePrediction],
) -> dict[str, Any]:
    pred_by_qp = {(p.query_id, p.person_id): p for p in predictions}
    cases_by_query: dict[str, list[BenchmarkCaseInput]] = {}
    for c in cases:
        cases_by_query.setdefault(c.query_id, []).append(c)

    query_inputs: list[dict[str, Any]] = []
    assessed_pred_count = 0
    abstained_pred_count = 0

    for qid, q_cases in sorted(cases_by_query.items()):
        q_preds = [pred_by_qp[(qid, c.person_id)] for c in q_cases]
        ranked_only = [p for p in q_preds if p.rank is not None]
        ranked_only.sort(key=lambda p: int(p.rank))  # type: ignore[arg-type]
        assessed_pred_count += len(ranked_only)
        abstained_pred_count += len(q_preds) - len(ranked_only)

        # Include unranked abstentions at tail ONLY for assessability coverage accounting;
        # evaluate_precision_at_k / evaluate_ndcg_at_k preserve order and exclude unassessable labels.
        ordered_ids = [p.person_id for p in ranked_only] + [
            p.person_id for p in sorted(q_preds, key=lambda x: x.person_id) if p.rank is None
        ]
        grades = {c.person_id: c.adjudicated_grade for c in q_cases}
        query_inputs.append({"query_id": qid, "ranked_ids": ordered_ids, "grades": grades})

    q_agg = evaluate_queries(query_inputs, precision_k=5, ndcg_k=10, relevance_threshold=2)

    human_crit = [c.adjudicated_criteria for c in cases]
    model_crit = [pred_by_qp[(c.query_id, c.person_id)].predicted_criteria for c in cases]
    crit_res = evaluate_criterion_classification(human_crit, model_crit, list(SIX_CRITERIA))

    precs = [r.precision for r in crit_res.values() if r.precision is not None]
    recs = [r.recall for r in crit_res.values() if r.recall is not None]
    f1s = [r.f1 for r in crit_res.values() if r.f1 is not None]

    total_cases = len(cases)
    excluded_unassessable = sum(1 for c in cases if c.adjudicated_grade == INSUFFICIENT_INFORMATION)

    return {
        "macro_precision_at_5": q_agg.macro_precision_at_5,
        "macro_ndcg_at_10": q_agg.macro_ndcg_at_10,
        "macro_criterion_precision": round(sum(precs) / len(precs), 4) if precs else None,
        "macro_criterion_recall": round(sum(recs) / len(recs), 4) if recs else None,
        "macro_criterion_f1": round(sum(f1s) / len(f1s), 4) if f1s else None,
        "assessability_coverage": q_agg.overall_assessability_coverage,
        "model_abstention_rate": round(abstained_pred_count / total_cases, 4) if total_cases > 0 else None,
        "evaluated_profiles": total_cases - excluded_unassessable,
        "excluded_unassessable_profiles": excluded_unassessable,
        "evaluable_precision_queries": q_agg.evaluable_precision_queries,
        "evaluable_ndcg_queries": q_agg.evaluable_ndcg_queries,
        "skipped_queries": q_agg.skipped_queries,
        "per_query": {
            qid: {
                "precision_at_5": val["precision_at_k"].score,
                "precision_reason": val["precision_at_k"].reason,
                "ndcg_at_10": val["ndcg_at_k"].score,
                "ndcg_reason": val["ndcg_at_k"].reason,
            }
            for qid, val in q_agg.per_query.items()
        },
        "per_criterion": {
            k: {
                "assessable_support": v.assessable_support,
                "excluded_not_assessable": v.excluded_not_assessable,
                "model_abstentions": v.model_abstentions,
                "prediction_coverage": v.prediction_coverage,
                "precision": v.precision,
                "recall": v.recall,
                "f1": v.f1,
            }
            for k, v in crit_res.items()
        },
    }


def validate_benchmark_dataset(dataset_path: Path) -> tuple[BenchmarkDataset, int]:
    """Validate dataset schema and filter out unresolved adjudications (reporting their count)."""
    if not dataset_path.exists():
        raise FileNotFoundError(f"Benchmark dataset not found: {dataset_path}")
    raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    ds = BenchmarkDataset.model_validate(raw)
    resolved = [c for c in ds.cases if c.adjudication_status in ("AGREED", "ADJUDICATED")]
    unresolved_count = len(ds.cases) - len(resolved)
    ds.cases = resolved
    return ds, unresolved_count


def run_benchmark(
    *,
    dataset: BenchmarkDataset,
    unresolved_adjudication_count: int = 0,
    split_mode: Literal["eval", "dev"] = "eval",
    models: tuple[str, ...] = ("tfidf", "minilm", "minilm_qwen3"),
    dev_ratio: float = 0.20,
    seed: int = 42,
    embedding_backend: EmbeddingBackend | None = None,
    llm_backend: ClassifierBackend | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Execute fair, leakage-free comparative benchmark across TF-IDF, MiniLM, and MiniLM+Qwen3."""
    run_id = str(uuid.uuid4())
    executed_at = datetime.now(timezone.utc).isoformat()

    if not dataset.cases:
        return {
            "status": "NO_REAL_WORLD_BENCHMARK_RESULTS_AVAILABLE",
            "banner": "NO REAL-WORLD BENCHMARK RESULTS AVAILABLE",
            "benchmark_run_id": run_id,
            "dataset_version": dataset.dataset_version,
            "is_synthetic_test_fixture": dataset.is_synthetic_test_fixture,
            "unresolved_adjudication_count": unresolved_adjudication_count,
            "executed_at": executed_at,
            "results": {},
        }

    records_for_split = [
        {
            "person_id": c.person_id,
            "canonical_profile_url": c.canonical_profile_url,
            "provider_person_id": c.provider_person_id,
            "organisation": c.organisation,
            "query_id": c.query_id,
            "_case": c,
        }
        for c in dataset.cases
    ]
    split = split_dev_eval_safely(records_for_split, dev_ratio=dev_ratio, seed=seed, group_by="person")
    if split.status != "OK":
        raise ValueError(f"Group split infeasible: {split.reason}")

    dev_cases: list[BenchmarkCaseInput] = [r["_case"] for r in split.dev_split]
    eval_cases: list[BenchmarkCaseInput] = [r["_case"] for r in split.eval_split]
    target_cases = eval_cases if split_mode == "eval" else dev_cases

    dev_inputs = [_to_model_input(c) for c in dev_cases]
    target_inputs = [_to_model_input(c) for c in target_cases]

    model_results: dict[str, Any] = {}
    model_versions: dict[str, str] = {}

    if "tfidf" in models:
        preds = predict_tfidf_baseline(dev_inputs=dev_inputs, eval_inputs=target_inputs)
        model_results["tfidf"] = _evaluate_model_predictions(cases=target_cases, predictions=preds)
        model_versions["tfidf"] = preds[0].model_version if preds else "tfidf_dev_fit_v1"

    if "minilm" in models:
        preds = predict_minilm_baseline(eval_inputs=target_inputs, embedding_backend=embedding_backend)
        model_results["minilm"] = _evaluate_model_predictions(cases=target_cases, predictions=preds)
        model_versions["minilm"] = preds[0].model_version if preds else settings.embedding_model_id

    if "minilm_qwen3" in models:
        preds = predict_hybrid_production(
            eval_inputs=target_inputs,
            embedding_backend=embedding_backend,
            llm_backend=llm_backend,
        )
        model_results["minilm_qwen3"] = _evaluate_model_predictions(cases=target_cases, predictions=preds)
        model_versions["minilm_qwen3"] = (
            preds[0].model_version
            if preds
            else f"{settings.embedding_model_id}+{settings.llm_model}"
        )

    cfg_payload = {
        "dataset_id": dataset.benchmark_dataset_id,
        "dataset_version": dataset.dataset_version,
        "split_mode": split_mode,
        "dev_ratio": dev_ratio,
        "seed": seed,
        "models": list(models),
        "rubric_version": RUBRIC_VERSION,
        "code_version": BENCHMARK_CODE_VERSION,
    }
    config_hash = hashlib.sha256(json.dumps(cfg_payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    report: dict[str, Any] = {
        "status": "SYNTHETIC_SOFTWARE_TEST" if dataset.is_synthetic_test_fixture else "COMPLETED",
        "benchmark_run_id": run_id,
        "benchmark_dataset_id": dataset.benchmark_dataset_id,
        "dataset_version": dataset.dataset_version,
        "is_synthetic_test_fixture": dataset.is_synthetic_test_fixture,
        "split_mode": split_mode,
        "dataset_size": len(dataset.cases),
        "query_count": len({c.query_id for c in target_cases}),
        "dev_size": len(dev_cases),
        "eval_size": len(eval_cases),
        "identity_components": split.component_count,
        "duplicate_identity_leakage_count": split.duplicate_identity_leakage_count,
        "unresolved_adjudication_count": unresolved_adjudication_count,
        "human_agreement_metadata": dataset.human_agreement_metadata,
        "model_versions": model_versions,
        "config_hash": config_hash,
        "evaluation_code_version": BENCHMARK_CODE_VERSION,
        "executed_at": executed_at,
        "hardware": {
            "platform": platform.platform(),
            "python": platform.python_version(),
        },
        "results": model_results,
    }

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        out_json = output_dir / f"benchmark_{dataset.benchmark_dataset_id}_{dataset.dataset_version}_{split_mode}_{run_id[:8]}.json"
        out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    return report


def _fmt(val: Any) -> str:
    if val is None:
        return "N/A"
    if isinstance(val, float):
        return f"{val:.4f}"
    return str(val)


def render_benchmark_markdown_report(report: dict[str, Any]) -> str:
    """Render comparative Markdown report strictly from actual benchmark execution output."""
    if report.get("status") == "NO_REAL_WORLD_BENCHMARK_RESULTS_AVAILABLE" or not report.get("results"):
        return (
            "# EDXSO AI Benchmark Comparison Report\n\n"
            "**NO REAL-WORLD BENCHMARK RESULTS AVAILABLE**\n\n"
            f"- Dataset Version: `{report.get('dataset_version', 'N/A')}`\n"
            f"- Unresolved Adjudications: `{report.get('unresolved_adjudication_count', 0)}`\n"
        )

    res = report["results"]
    t = res.get("tfidf", {})
    m = res.get("minilm", {})
    h = res.get("minilm_qwen3", {})

    header_note = (
        "> **SYNTHETIC TEST FIXTURE OUTPUT (NOT REAL-WORLD BENCHMARK EVIDENCE)**\n\n"
        if report.get("is_synthetic_test_fixture")
        else ""
    )

    lines = [
        "# EDXSO AI Benchmark Comparison Report",
        "",
        header_note,
        f"- **Benchmark Run ID:** `{report['benchmark_run_id']}`",
        f"- **Dataset:** `{report['benchmark_dataset_id']}` (`{report['dataset_version']}`)",
        f"- **Split Mode:** `{report['split_mode']}` (Dev: `{report['dev_size']}`, Held-Out Eval: `{report['eval_size']}`, Identity Components: `{report['identity_components']}`, Identity Leakage: `{report['duplicate_identity_leakage_count']}`)",
        f"- **Evaluated Queries:** `{report['query_count']}` | **Unresolved Adjudications Excluded:** `{report['unresolved_adjudication_count']}`",
        f"- **Config Hash:** `{report['config_hash']}` | **Executed At:** `{report['executed_at']}`",
        f"- **Hardware:** `{report['hardware']['platform']}` (Python `{report['hardware']['python']}`)",
        "",
        "## Comparative Metrics",
        "",
        "| Metric | TF-IDF | MiniLM | MiniLM + Qwen3 |",
        "|---|---|---|---|",
        f"| Precision@5 | {_fmt(t.get('macro_precision_at_5'))} | {_fmt(m.get('macro_precision_at_5'))} | {_fmt(h.get('macro_precision_at_5'))} |",
        f"| NDCG@10 | {_fmt(t.get('macro_ndcg_at_10'))} | {_fmt(m.get('macro_ndcg_at_10'))} | {_fmt(h.get('macro_ndcg_at_10'))} |",
        f"| Precision | {_fmt(t.get('macro_criterion_precision'))} | {_fmt(m.get('macro_criterion_precision'))} | {_fmt(h.get('macro_criterion_precision'))} |",
        f"| Recall | {_fmt(t.get('macro_criterion_recall'))} | {_fmt(m.get('macro_criterion_recall'))} | {_fmt(h.get('macro_criterion_recall'))} |",
        f"| F1 | {_fmt(t.get('macro_criterion_f1'))} | {_fmt(m.get('macro_criterion_f1'))} | {_fmt(h.get('macro_criterion_f1'))} |",
        f"| Assessability coverage | {_fmt(t.get('assessability_coverage'))} | {_fmt(m.get('assessability_coverage'))} | {_fmt(h.get('assessability_coverage'))} |",
        "",
        "## Model Versions & Abstentions",
        "",
    ]
    for key, label in (("tfidf", "TF-IDF"), ("minilm", "MiniLM"), ("minilm_qwen3", "MiniLM + Qwen3")):
        if key in res:
            lines.append(
                f"- **{label}** (`{report['model_versions'].get(key, 'N/A')}`): "
                f"evaluated={res[key]['evaluated_profiles']}, excluded_unassessable={res[key]['excluded_unassessable_profiles']}, "
                f"abstention_rate={_fmt(res[key]['model_abstention_rate'])}"
            )
    return "\n".join(lines) + "\n"

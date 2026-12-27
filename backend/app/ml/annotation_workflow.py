from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.ml.evaluation import (
    CRITERION_NOT_ASSESSABLE,
    CRITERION_NOT_SUPPORTED,
    CRITERION_SUPPORTED,
    INSUFFICIENT_INFORMATION,
    categorical_cohens_kappa,
    evaluate_ordinal_agreement,
)

SCHEMA_VERSION = "eval_pilot_v2"

SIX_CRITERIA: tuple[str, ...] = (
    "school_leadership_and_ownership",
    "multi_school_consulting_and_advisory",
    "school_decision_maker_relationships",
    "education_entrepreneurship",
    "k12_b2b_commercial_relevance",
    "semantic_relevance",
)

CRITERION_DISPLAY_NAMES: dict[str, str] = {
    "school_leadership_and_ownership": "School leadership and ownership",
    "multi_school_consulting_and_advisory": "Multi-school consulting and advisory",
    "school_decision_maker_relationships": "School decision-maker relationships",
    "education_entrepreneurship": "Education entrepreneurship",
    "k12_b2b_commercial_relevance": "K12 B2B commercial relevance",
    "semantic_relevance": "Semantic relevance",
}

VALID_CRITERION_LABELS = frozenset(
    {CRITERION_SUPPORTED, CRITERION_NOT_SUPPORTED, CRITERION_NOT_ASSESSABLE}
)

OVERALL_GRADE_LABELS: dict[int | str, str] = {
    0: "NOT_RELEVANT",
    1: "WEAKLY_RELEVANT",
    2: "RELEVANT",
    3: "STRONGLY_RELEVANT",
    INSUFFICIENT_INFORMATION: INSUFFICIENT_INFORMATION,
}

# Strict allowlist of source profile fields permitted inside blinded annotation packets.
ALLOWED_BLINDED_PROFILE_FIELDS: tuple[str, ...] = (
    "full_name",
    "current_role",
    "headline",
    "organisation",
    "location",
    "about",
    "experience_summary",
    "school_related_evidence",
    "permitted_source_refs",
    "provenance_status",
)


def make_annotation_case_id(
    benchmark_dataset_id: str,
    dataset_version: str,
    query_id: str,
    person_id: str,
) -> str:
    """Create a stable opaque case ID without exposing ranking position or scores."""
    raw = f"{benchmark_dataset_id}|{dataset_version}|{query_id}|{person_id}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"case_{digest}"


def _validate_overall_grade(value: Any) -> int | str:
    if value == INSUFFICIENT_INFORMATION:
        return INSUFFICIENT_INFORMATION
    if isinstance(value, bool):
        raise ValueError("overall_relevance_grade cannot be boolean")
    if isinstance(value, int) and value in (0, 1, 2, 3):
        return value
    raise ValueError(
        "overall_relevance_grade must be 0, 1, 2, 3, or 'INSUFFICIENT_INFORMATION'"
    )


class CriterionAssessmentInput(BaseModel):
    label: Literal["SUPPORTED", "NOT_SUPPORTED", "NOT_ASSESSABLE"]
    evidence_refs: list[str] = Field(default_factory=list)
    rationale: str = ""

    @model_validator(mode="after")
    def require_evidence_for_supported(self) -> CriterionAssessmentInput:
        if self.label == CRITERION_SUPPORTED:
            cleaned = [ref.strip() for ref in self.evidence_refs if ref and ref.strip()]
            if not cleaned:
                raise ValueError(
                    "Criterion marked SUPPORTED must include at least one non-empty evidence_ref"
                )
            self.evidence_refs = cleaned
        return self


class HumanAnnotationRecord(BaseModel):
    benchmark_dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    query_id: str = Field(min_length=1)
    person_id: str = Field(min_length=1)
    annotation_case_id: str = Field(min_length=1)
    annotator_id: str = Field(min_length=1)
    annotated_at: str = Field(min_length=1)
    overall_relevance_grade: int | str
    criterion_assessments: dict[str, CriterionAssessmentInput]
    supporting_evidence_refs: list[str] = Field(default_factory=list)
    rationale: str = ""
    annotation_status: Literal["COMPLETED", "PARTIAL"] = "COMPLETED"
    source_provenance: str = Field(min_length=1)
    adjudication_status: Literal["PENDING", "AGREED", "ADJUDICATED"] = "PENDING"

    @model_validator(mode="after")
    def validate_fields(self) -> HumanAnnotationRecord:
        self.overall_relevance_grade = _validate_overall_grade(self.overall_relevance_grade)
        datetime.fromisoformat(self.annotated_at.replace("Z", "+00:00"))
        missing = [c for c in SIX_CRITERIA if c not in self.criterion_assessments]
        extra = [c for c in self.criterion_assessments if c not in SIX_CRITERIA]
        if missing:
            raise ValueError(f"Missing criterion_assessments keys: {missing}")
        if extra:
            raise ValueError(f"Unknown criterion_assessments keys: {extra}")
        return self


class AnnotationPacket(BaseModel):
    schema_version: Literal["eval_pilot_v2"] = SCHEMA_VERSION
    benchmark_dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    annotator_id: str = Field(min_length=1)
    blinded_notice: str = (
        "AI-blinded annotation packet. AI scores, rankings, similarities, explanations, "
        "and other reviewers' annotations are excluded. Names/organisations may be visible."
    )
    annotations: list[HumanAnnotationRecord]


class AdjudicationRecord(BaseModel):
    schema_version: Literal["eval_pilot_v2"] = SCHEMA_VERSION
    benchmark_dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    query_id: str = Field(min_length=1)
    person_id: str = Field(min_length=1)
    annotation_case_id: str = Field(min_length=1)
    adjudicator_id: str = Field(min_length=1)
    adjudicated_at: str = Field(min_length=1)
    final_overall_relevance_grade: int | str
    final_criterion_assessments: dict[str, CriterionAssessmentInput]
    adjudication_rationale: str = Field(min_length=1)
    reviewer_a_annotation: HumanAnnotationRecord
    reviewer_b_annotation: HumanAnnotationRecord

    @model_validator(mode="after")
    def validate_adjudication(self) -> AdjudicationRecord:
        self.final_overall_relevance_grade = _validate_overall_grade(
            self.final_overall_relevance_grade
        )
        datetime.fromisoformat(self.adjudicated_at.replace("Z", "+00:00"))
        missing = [c for c in SIX_CRITERIA if c not in self.final_criterion_assessments]
        if missing:
            raise ValueError(f"Missing final_criterion_assessments keys: {missing}")
        return self


def build_blinded_case(
    raw_case: dict[str, Any],
    *,
    benchmark_dataset_id: str,
    dataset_version: str,
) -> dict[str, Any]:
    """Construct a blinded case strictly from allowlisted source fields (no AI outputs)."""
    query_id = str(raw_case["query_id"]).strip()
    person_id = str(raw_case["person_id"]).strip()
    if not query_id or not person_id:
        raise ValueError("Each candidate case must include non-empty query_id and person_id")

    case_id = make_annotation_case_id(benchmark_dataset_id, dataset_version, query_id, person_id)
    src_profile = raw_case.get("profile") if isinstance(raw_case.get("profile"), dict) else raw_case

    allowlisted_profile: dict[str, Any] = {}
    for field_name in ALLOWED_BLINDED_PROFILE_FIELDS:
        if field_name in src_profile:
            allowlisted_profile[field_name] = src_profile[field_name]
        else:
            allowlisted_profile[field_name] = [] if field_name == "permitted_source_refs" else None

    return {
        "annotation_case_id": case_id,
        "benchmark_dataset_id": benchmark_dataset_id,
        "dataset_version": dataset_version,
        "query_id": query_id,
        "person_id": person_id,
        "search_phrase": str(raw_case.get("search_phrase") or raw_case.get("phrase") or ""),
        "source_provenance": str(
            raw_case.get("source_provenance")
            or allowlisted_profile.get("provenance_status")
            or "UNVERIFIED"
        ),
        "profile": allowlisted_profile,
        "annotation_template": {
            "overall_relevance_grade": None,
            "criterion_assessments": {
                c: {"label": None, "evidence_refs": [], "rationale": ""}
                for c in SIX_CRITERIA
            },
            "supporting_evidence_refs": [],
            "rationale": "",
        },
    }


def export_blinded_annotation_packets(
    cases: list[dict[str, Any]],
    *,
    benchmark_dataset_id: str,
    dataset_version: str,
    reviewer_ids: tuple[str, ...] = ("reviewer_a", "reviewer_b"),
    output_dir: Path | None = None,
    seed: int = 42,
) -> dict[str, dict[str, Any]]:
    """Generate independently shuffled AI-blinded annotation packets for each reviewer."""
    if not cases:
        raise ValueError("Cannot export blinded annotation packets from an empty case list")

    blinded_base = [
        build_blinded_case(
            c,
            benchmark_dataset_id=benchmark_dataset_id,
            dataset_version=dataset_version,
        )
        for c in cases
    ]

    packets: dict[str, dict[str, Any]] = {}
    for rev_id in reviewer_ids:
        rev_seed = seed + int(hashlib.sha256(rev_id.encode("utf-8")).hexdigest()[:8], 16)
        rng = random.Random(rev_seed)
        shuffled = [json.loads(json.dumps(item)) for item in blinded_base]
        rng.shuffle(shuffled)

        packet = {
            "schema_version": SCHEMA_VERSION,
            "benchmark_dataset_id": benchmark_dataset_id,
            "dataset_version": dataset_version,
            "annotator_id": rev_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "blinded_notice": (
                "AI-blinded annotation packet. Do not view AI scores or other reviewers' "
                "assessments before completing this file."
            ),
            "cases": shuffled,
        }
        packets[rev_id] = packet
        if output_dir is not None:
            output_dir.mkdir(parents=True, exist_ok=True)
            out_path = output_dir / f"blinded_{benchmark_dataset_id}_{dataset_version}_{rev_id}.json"
            out_path.write_text(json.dumps(packet, indent=2), encoding="utf-8")

    return packets


def _parse_csv_annotations(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError("CSV annotation file contains no rows")

    first = rows[0]
    annotations: list[dict[str, Any]] = []
    for row in rows:
        raw_grade = (row.get("overall_relevance_grade") or "").strip()
        grade: int | str
        if raw_grade == INSUFFICIENT_INFORMATION:
            grade = INSUFFICIENT_INFORMATION
        elif raw_grade in {"0", "1", "2", "3"}:
            grade = int(raw_grade)
        else:
            raise ValueError(f"Invalid CSV overall_relevance_grade '{raw_grade}'")

        criteria: dict[str, Any] = {}
        for c in SIX_CRITERIA:
            lbl = (row.get(f"{c}__label") or "").strip()
            refs_raw = (row.get(f"{c}__evidence_refs") or "").strip()
            refs = [r.strip() for r in refs_raw.split(";") if r.strip()] if refs_raw else []
            rat = (row.get(f"{c}__rationale") or "").strip()
            criteria[c] = {"label": lbl, "evidence_refs": refs, "rationale": rat}

        sup_raw = (row.get("supporting_evidence_refs") or "").strip()
        annotations.append(
            {
                "benchmark_dataset_id": row.get("benchmark_dataset_id", ""),
                "dataset_version": row.get("dataset_version", ""),
                "query_id": row.get("query_id", ""),
                "person_id": row.get("person_id", ""),
                "annotation_case_id": row.get("annotation_case_id", ""),
                "annotator_id": row.get("annotator_id", ""),
                "annotated_at": row.get("annotated_at", ""),
                "overall_relevance_grade": grade,
                "criterion_assessments": criteria,
                "supporting_evidence_refs": [s.strip() for s in sup_raw.split(";") if s.strip()],
                "rationale": row.get("rationale", ""),
                "annotation_status": row.get("annotation_status") or "COMPLETED",
                "source_provenance": row.get("source_provenance", ""),
                "adjudication_status": row.get("adjudication_status") or "PENDING",
            }
        )

    return {
        "schema_version": first.get("schema_version") or SCHEMA_VERSION,
        "benchmark_dataset_id": first.get("benchmark_dataset_id", ""),
        "dataset_version": first.get("dataset_version", ""),
        "annotator_id": first.get("annotator_id", ""),
        "annotations": annotations,
    }


def import_and_validate_annotations(
    submission_path: Path,
    *,
    reference_cases: list[dict[str, Any]] | None = None,
    expected_annotator_id: str | None = None,
    expected_dataset_version: str | None = None,
    allow_partial: bool = False,
) -> tuple[AnnotationPacket, list[str]]:
    """Load and strictly validate a JSON or CSV annotation submission without mutating it."""
    if not submission_path.exists():
        raise FileNotFoundError(f"Submission file not found: {submission_path}")

    if submission_path.suffix.lower() == ".csv":
        raw_payload = _parse_csv_annotations(submission_path)
    else:
        raw_payload = json.loads(submission_path.read_text(encoding="utf-8"))

    packet = AnnotationPacket.model_validate(raw_payload)

    if expected_annotator_id and packet.annotator_id != expected_annotator_id:
        raise ValueError(
            f"Annotator mismatch: expected '{expected_annotator_id}', got '{packet.annotator_id}'"
        )
    if expected_dataset_version and packet.dataset_version != expected_dataset_version:
        raise ValueError(
            f"Dataset version mismatch: expected '{expected_dataset_version}', got '{packet.dataset_version}'"
        )

    seen_cases: set[str] = set()
    for rec in packet.annotations:
        if rec.annotator_id != packet.annotator_id:
            raise ValueError(
                f"Record annotator_id '{rec.annotator_id}' does not match packet '{packet.annotator_id}'"
            )
        if rec.dataset_version != packet.dataset_version:
            raise ValueError(
                f"Record dataset_version '{rec.dataset_version}' does not match packet '{packet.dataset_version}'"
            )
        if rec.annotation_case_id in seen_cases:
            raise ValueError(f"Duplicate submission for annotation_case_id '{rec.annotation_case_id}'")
        seen_cases.add(rec.annotation_case_id)

    warnings: list[str] = []
    if reference_cases is not None:
        ref_by_id = {c["annotation_case_id"]: c for c in reference_cases}
        for rec in packet.annotations:
            if rec.annotation_case_id not in ref_by_id:
                raise ValueError(
                    f"Unknown annotation_case_id '{rec.annotation_case_id}' not in reference cases"
                )
            ref = ref_by_id[rec.annotation_case_id]
            if (
                rec.query_id != ref["query_id"]
                or rec.person_id != ref["person_id"]
                or rec.benchmark_dataset_id != ref["benchmark_dataset_id"]
                or rec.dataset_version != ref["dataset_version"]
            ):
                raise ValueError(
                    f"Immutable identity field mismatch for '{rec.annotation_case_id}'"
                )

        missing_ids = sorted(set(ref_by_id.keys()) - seen_cases)
        if missing_ids:
            if not allow_partial:
                raise ValueError(
                    f"Missing {len(missing_ids)} annotation cases: {missing_ids[:5]}"
                )
            warnings.append(f"Partial submission: {len(missing_ids)} cases not yet annotated.")

    return packet, warnings


def compute_two_annotator_agreement(
    packet_a: AnnotationPacket,
    packet_b: AnnotationPacket,
) -> dict[str, Any]:
    """Compute overall weighted Cohen's kappa and per-criterion nominal agreement."""
    map_a = {r.annotation_case_id: r for r in packet_a.annotations}
    map_b = {r.annotation_case_id: r for r in packet_b.annotations}
    shared_ids = sorted(set(map_a.keys()) & set(map_b.keys()))

    if not shared_ids:
        return {
            "status": "UNAVAILABLE",
            "reason": "NO_SHARED_ANNOTATION_CASES",
            "shared_cases": 0,
        }

    grades_a = [map_a[cid].overall_relevance_grade for cid in shared_ids]
    grades_b = [map_b[cid].overall_relevance_grade for cid in shared_ids]
    ord_res = evaluate_ordinal_agreement(grades_a, grades_b, num_categories=4, weight_type="quadratic")

    mutually_assessable_pairs = [
        (a, b)
        for a, b in zip(grades_a, grades_b)
        if isinstance(a, int) and isinstance(b, int)
    ]
    raw_pct_agreement = (
        round(sum(1 for a, b in mutually_assessable_pairs if a == b) / len(mutually_assessable_pairs), 4)
        if mutually_assessable_pairs
        else None
    )

    insufficient_a = sum(1 for g in grades_a if g == INSUFFICIENT_INFORMATION)
    insufficient_b = sum(1 for g in grades_b if g == INSUFFICIENT_INFORMATION)

    criterion_metrics: dict[str, Any] = {}
    for c in SIX_CRITERIA:
        labels_a = [map_a[cid].criterion_assessments[c].label for cid in shared_ids]
        labels_b = [map_b[cid].criterion_assessments[c].label for cid in shared_ids]
        cat_res = categorical_cohens_kappa(labels_a, labels_b)
        criterion_metrics[c] = {
            "kappa": cat_res.kappa,
            "observed_agreement": cat_res.observed_agreement,
            "reason": cat_res.reason,
            "reviewer_a_counts": {
                CRITERION_SUPPORTED: labels_a.count(CRITERION_SUPPORTED),
                CRITERION_NOT_SUPPORTED: labels_a.count(CRITERION_NOT_SUPPORTED),
                CRITERION_NOT_ASSESSABLE: labels_a.count(CRITERION_NOT_ASSESSABLE),
            },
            "reviewer_b_counts": {
                CRITERION_SUPPORTED: labels_b.count(CRITERION_SUPPORTED),
                CRITERION_NOT_SUPPORTED: labels_b.count(CRITERION_NOT_SUPPORTED),
                CRITERION_NOT_ASSESSABLE: labels_b.count(CRITERION_NOT_ASSESSABLE),
            },
        }

    return {
        "status": "COMPUTED" if ord_res.kappa is not None else "UNAVAILABLE",
        "reason": ord_res.reason,
        "shared_cases": len(shared_ids),
        "overall_grade": {
            "weighted_cohens_kappa": ord_res.kappa,
            "weighting_method": ord_res.weight_type,
            "mutually_assessable_cases": ord_res.paired_assessable_count,
            "raw_percentage_agreement": raw_pct_agreement,
            "unassessable_pair_count": ord_res.unassessable_pair_count,
            "reviewer_a_insufficient_count": insufficient_a,
            "reviewer_b_insufficient_count": insufficient_b,
        },
        "criteria": criterion_metrics,
    }


def list_disagreements(
    packet_a: AnnotationPacket,
    packet_b: AnnotationPacket,
    *,
    reference_cases: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Identify all shared cases where Reviewer A and Reviewer B disagree on grade or criteria."""
    map_a = {r.annotation_case_id: r for r in packet_a.annotations}
    map_b = {r.annotation_case_id: r for r in packet_b.annotations}
    ref_map = {c["annotation_case_id"]: c for c in (reference_cases or [])}
    disagreements: list[dict[str, Any]] = []

    for cid in sorted(set(map_a.keys()) & set(map_b.keys())):
        ra, rb = map_a[cid], map_b[cid]
        diff_criteria = [
            c
            for c in SIX_CRITERIA
            if ra.criterion_assessments[c].label != rb.criterion_assessments[c].label
        ]
        grade_differs = ra.overall_relevance_grade != rb.overall_relevance_grade
        if grade_differs or diff_criteria:
            disagreements.append(
                {
                    "annotation_case_id": cid,
                    "query_id": ra.query_id,
                    "person_id": ra.person_id,
                    "grade_disagreement": grade_differs,
                    "criterion_disagreements": diff_criteria,
                    "reviewer_a": ra.model_dump(),
                    "reviewer_b": rb.model_dump(),
                    "source_case": ref_map.get(cid),
                }
            )
    return disagreements


def record_adjudication(
    *,
    packet_a: AnnotationPacket,
    packet_b: AnnotationPacket,
    annotation_case_id: str,
    adjudicator_id: str,
    final_overall_relevance_grade: int | str,
    final_criterion_assessments: dict[str, dict[str, Any]],
    adjudication_rationale: str,
    adjudications_file: Path,
) -> AdjudicationRecord:
    """Record an adjudicated decision separately without modifying original reviewer submissions."""
    map_a = {r.annotation_case_id: r for r in packet_a.annotations}
    map_b = {r.annotation_case_id: r for r in packet_b.annotations}
    if annotation_case_id not in map_a or annotation_case_id not in map_b:
        raise ValueError(f"Case '{annotation_case_id}' must exist in both Reviewer A and Reviewer B packets")

    ra = map_a[annotation_case_id]
    rb = map_b[annotation_case_id]
    record = AdjudicationRecord(
        benchmark_dataset_id=ra.benchmark_dataset_id,
        dataset_version=ra.dataset_version,
        query_id=ra.query_id,
        person_id=ra.person_id,
        annotation_case_id=annotation_case_id,
        adjudicator_id=adjudicator_id,
        adjudicated_at=datetime.now(timezone.utc).isoformat(),
        final_overall_relevance_grade=final_overall_relevance_grade,
        final_criterion_assessments={
            k: CriterionAssessmentInput.model_validate(v)
            for k, v in final_criterion_assessments.items()
        },
        adjudication_rationale=adjudication_rationale,
        reviewer_a_annotation=ra,
        reviewer_b_annotation=rb,
    )

    existing: list[dict[str, Any]] = []
    if adjudications_file.exists():
        existing = json.loads(adjudications_file.read_text(encoding="utf-8")).get("adjudications", [])
    existing = [e for e in existing if e.get("annotation_case_id") != annotation_case_id]
    existing.append(record.model_dump())

    adjudications_file.parent.mkdir(parents=True, exist_ok=True)
    adjudications_file.write_text(
        json.dumps({"schema_version": SCHEMA_VERSION, "adjudications": existing}, indent=2),
        encoding="utf-8",
    )
    return record


def export_adjudicated_dataset(
    *,
    packet_a: AnnotationPacket,
    packet_b: AnnotationPacket,
    adjudications_file: Path | None,
    output_path: Path,
) -> dict[str, Any]:
    """Export final agreed + adjudicated gold-standard labels without mutating original submissions."""
    map_a = {r.annotation_case_id: r for r in packet_a.annotations}
    map_b = {r.annotation_case_id: r for r in packet_b.annotations}
    adj_map: dict[str, dict[str, Any]] = {}
    if adjudications_file and adjudications_file.exists():
        for item in json.loads(adjudications_file.read_text(encoding="utf-8")).get("adjudications", []):
            adj_map[item["annotation_case_id"]] = item

    final_records: list[dict[str, Any]] = []
    unresolved: list[str] = []

    for cid in sorted(set(map_a.keys()) & set(map_b.keys())):
        ra, rb = map_a[cid], map_b[cid]
        if cid in adj_map:
            adj = adj_map[cid]
            final_records.append(
                {
                    "annotation_case_id": cid,
                    "benchmark_dataset_id": ra.benchmark_dataset_id,
                    "dataset_version": ra.dataset_version,
                    "query_id": ra.query_id,
                    "person_id": ra.person_id,
                    "adjudication_status": "ADJUDICATED",
                    "overall_relevance_grade": adj["final_overall_relevance_grade"],
                    "criterion_assessments": adj["final_criterion_assessments"],
                    "adjudicated_by": adj["adjudicator_id"],
                    "adjudicated_at": adj["adjudicated_at"],
                }
            )
            continue

        same_grade = ra.overall_relevance_grade == rb.overall_relevance_grade
        same_criteria = all(
            ra.criterion_assessments[c].label == rb.criterion_assessments[c].label
            for c in SIX_CRITERIA
        )
        if same_grade and same_criteria:
            final_records.append(
                {
                    "annotation_case_id": cid,
                    "benchmark_dataset_id": ra.benchmark_dataset_id,
                    "dataset_version": ra.dataset_version,
                    "query_id": ra.query_id,
                    "person_id": ra.person_id,
                    "adjudication_status": "AGREED",
                    "overall_relevance_grade": ra.overall_relevance_grade,
                    "criterion_assessments": {
                        c: ra.criterion_assessments[c].model_dump() for c in SIX_CRITERIA
                    },
                }
            )
        else:
            unresolved.append(cid)

    if unresolved:
        raise ValueError(f"Unresolved disagreement cases remain: {unresolved}")

    payload = {
        "schema_version": SCHEMA_VERSION,
        "benchmark_dataset_id": packet_a.benchmark_dataset_id,
        "dataset_version": packet_a.dataset_version,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "total_cases": len(final_records),
        "records": final_records,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload

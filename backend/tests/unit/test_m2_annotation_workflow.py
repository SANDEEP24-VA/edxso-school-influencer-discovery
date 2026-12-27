import csv
import json
from pathlib import Path
import pytest
from typer.testing import CliRunner

from app.cli import app as cli_app
from app.ml.annotation_workflow import (
    SCHEMA_VERSION,
    SIX_CRITERIA,
    compute_two_annotator_agreement,
    export_adjudicated_dataset,
    export_blinded_annotation_packets,
    import_and_validate_annotations,
    list_disagreements,
    make_annotation_case_id,
    record_adjudication,
)
from app.ml.evaluation import INSUFFICIENT_INFORMATION


def _synthetic_cases() -> list[dict]:
    """Clearly labelled synthetic test fixtures — never genuine real-world benchmark data."""
    return [
        {
            "query_id": "q1",
            "search_phrase": "K12 B2B Sales",
            "person_id": "syn_p1",
            "source_provenance": "SYNTHETIC",
            "full_name": "Synthetic Candidate One",
            "current_role": "School Principal",
            "headline": "Principal at Synthetic Academy",
            "organisation": "Synthetic Academy",
            "location": "Pune",
            "about": "Leading K12 school operations",
            "experience_summary": "10 years principal",
            "school_related_evidence": "Principal at Synthetic Academy",
            "permitted_source_refs": ["demo://post/1"],
            "provenance_status": "SYNTHETIC",
            # Deliberate AI & nested prediction leakage traps:
            "relevance_score": 88.5,
            "minilm_similarity": 0.91,
            "qwen_classification": {"leadership": True},
            "explanation": "AI says strong match",
            "operational_confidence": "N/A",
            "rank": 1,
            "nested_ai": {"relevance_score": 99, "human_annotations": [{"grade": 3}]},
            "other_reviewer": {"grade": 3},
        },
        {
            "query_id": "q1",
            "search_phrase": "K12 B2B Sales",
            "person_id": "syn_p2",
            "source_provenance": "SYNTHETIC",
            "full_name": "Synthetic Candidate Two",
            "current_role": "Education Consultant",
            "headline": "Advising 5 K12 schools",
            "organisation": "Synthetic Advisory",
            "provenance_status": "SYNTHETIC",
            "relevance_score": 65.0,
        },
        {
            "query_id": "q2",
            "search_phrase": "K12 EdTech Partnerships",
            "person_id": "syn_p3",
            "source_provenance": "SYNTHETIC",
            "full_name": "Synthetic Candidate Three",
            "current_role": None,
            "headline": None,
            "organisation": None,
            "provenance_status": "SYNTHETIC",
            "relevance_score": None,
        },
    ]


def _make_criteria(label: str = "NOT_SUPPORTED", ref: str = "profile.current_role") -> dict:
    return {
        c: {
            "label": label,
            "evidence_refs": [ref] if label == "SUPPORTED" else [],
            "rationale": f"Test rationale for {c}",
        }
        for c in SIX_CRITERIA
    }


def _build_submission(
    packet: dict,
    annotator_id: str,
    grades_by_person: dict[str, int | str],
    criteria_overrides: dict[str, dict] | None = None,
) -> dict:
    annotations = []
    for case in packet["cases"]:
        pid = case["person_id"]
        crit = _make_criteria("NOT_SUPPORTED")
        if criteria_overrides and pid in criteria_overrides:
            crit.update(criteria_overrides[pid])
        annotations.append(
            {
                "benchmark_dataset_id": packet["benchmark_dataset_id"],
                "dataset_version": packet["dataset_version"],
                "query_id": case["query_id"],
                "person_id": pid,
                "annotation_case_id": case["annotation_case_id"],
                "annotator_id": annotator_id,
                "annotated_at": "2026-12-26T10:00:00+00:00",
                "overall_relevance_grade": grades_by_person[pid],
                "criterion_assessments": crit,
                "supporting_evidence_refs": ["profile.current_role"],
                "rationale": "Blinded human assessment",
                "annotation_status": "COMPLETED",
                "source_provenance": case["source_provenance"],
                "adjudication_status": "PENDING",
            }
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "benchmark_dataset_id": packet["benchmark_dataset_id"],
        "dataset_version": packet["dataset_version"],
        "annotator_id": annotator_id,
        "annotations": annotations,
    }


def test_blinded_export_strips_nested_ai_and_shuffles_independently():
    cases = _synthetic_cases()
    packets = export_blinded_annotation_packets(
        cases,
        benchmark_dataset_id="syn_ds",
        dataset_version="v2.0.0",
        reviewer_ids=("reviewer_a", "reviewer_b"),
        seed=123,
    )
    pa, pb = packets["reviewer_a"], packets["reviewer_b"]
    assert pa["schema_version"] == SCHEMA_VERSION
    assert len(pa["cases"]) == 3
    assert len(pb["cases"]) == 3

    # Stable case IDs match across packets
    ids_a = {c["annotation_case_id"] for c in pa["cases"]}
    ids_b = {c["annotation_case_id"] for c in pb["cases"]}
    assert ids_a == ids_b
    assert make_annotation_case_id("syn_ds", "v2.0.0", "q1", "syn_p1") in ids_a

    # Strict allowlist: no AI or nested prediction keys anywhere
    dumped = json.dumps(pa)
    for forbidden in (
        "relevance_score",
        "minilm_similarity",
        "qwen_classification",
        "AI says strong match",
        "operational_confidence",
        "nested_ai",
        "other_reviewer",
        "human_annotations",
    ):
        assert forbidden not in dumped


def test_annotation_import_validation_csv_duplicates_partial_and_tampering(tmp_path: Path):
    cases = _synthetic_cases()
    packets = export_blinded_annotation_packets(
        cases, benchmark_dataset_id="syn_ds", dataset_version="v2.0.0"
    )
    pa = packets["reviewer_a"]

    # Valid JSON submission with INSUFFICIENT_INFORMATION preserved
    sub_a = _build_submission(
        pa,
        "reviewer_a",
        {"syn_p1": 3, "syn_p2": 2, "syn_p3": INSUFFICIENT_INFORMATION},
        criteria_overrides={"syn_p1": {"school_leadership_and_ownership": {"label": "SUPPORTED", "evidence_refs": ["profile.current_role"], "rationale": "Principal"}}},
    )
    json_path = tmp_path / "sub_a.json"
    json_path.write_text(json.dumps(sub_a), encoding="utf-8")
    parsed, warnings = import_and_validate_annotations(json_path, reference_cases=pa["cases"])
    assert warnings == []
    p3_rec = next(r for r in parsed.annotations if r.person_id == "syn_p3")
    assert p3_rec.overall_relevance_grade == INSUFFICIENT_INFORMATION

    # Missing evidence_refs for SUPPORTED -> rejected
    bad_ev = json.loads(json.dumps(sub_a))
    bad_ev["annotations"][0]["criterion_assessments"]["school_leadership_and_ownership"] = {
        "label": "SUPPORTED",
        "evidence_refs": [],
        "rationale": "Missing ref",
    }
    bad_ev_path = tmp_path / "bad_ev.json"
    bad_ev_path.write_text(json.dumps(bad_ev), encoding="utf-8")
    with pytest.raises(Exception):
        import_and_validate_annotations(bad_ev_path, reference_cases=pa["cases"])

    # Duplicate annotation_case_id -> rejected
    dup = json.loads(json.dumps(sub_a))
    dup["annotations"].append(dup["annotations"][0])
    dup_path = tmp_path / "dup.json"
    dup_path.write_text(json.dumps(dup), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        import_and_validate_annotations(dup_path, reference_cases=pa["cases"])

    # Partial submission rejected unless allow_partial=True
    partial = json.loads(json.dumps(sub_a))
    partial["annotations"] = partial["annotations"][:2]
    partial_path = tmp_path / "partial.json"
    partial_path.write_text(json.dumps(partial), encoding="utf-8")
    with pytest.raises(ValueError, match="Missing"):
        import_and_validate_annotations(partial_path, reference_cases=pa["cases"], allow_partial=False)
    _, p_warn = import_and_validate_annotations(partial_path, reference_cases=pa["cases"], allow_partial=True)
    assert len(p_warn) == 1

    # Tampered immutable person_id -> rejected
    tampered = json.loads(json.dumps(sub_a))
    tampered["annotations"][0]["person_id"] = "tampered_id"
    tampered_path = tmp_path / "tampered.json"
    tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="Immutable identity"):
        import_and_validate_annotations(tampered_path, reference_cases=pa["cases"])

    # Valid CSV submission
    csv_path = tmp_path / "sub_a.csv"
    fieldnames = [
        "schema_version", "benchmark_dataset_id", "dataset_version", "query_id", "person_id",
        "annotation_case_id", "annotator_id", "annotated_at", "overall_relevance_grade",
        "supporting_evidence_refs", "rationale", "annotation_status", "source_provenance", "adjudication_status",
    ]
    for c in SIX_CRITERIA:
        fieldnames.extend([f"{c}__label", f"{c}__evidence_refs", f"{c}__rationale"])
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for rec in sub_a["annotations"]:
            row = {k: rec[k] for k in fieldnames if k in rec}
            row["schema_version"] = SCHEMA_VERSION
            row["supporting_evidence_refs"] = ";".join(rec["supporting_evidence_refs"])
            for c in SIX_CRITERIA:
                ca = rec["criterion_assessments"][c]
                row[f"{c}__label"] = ca["label"]
                row[f"{c}__evidence_refs"] = ";".join(ca["evidence_refs"])
                row[f"{c}__rationale"] = ca["rationale"]
            writer.writerow(row)
    csv_pkt, _ = import_and_validate_annotations(csv_path, reference_cases=pa["cases"])
    assert len(csv_pkt.annotations) == 3


def test_agreement_disagreements_and_immutable_adjudication(tmp_path: Path):
    cases = _synthetic_cases()
    packets = export_blinded_annotation_packets(
        cases, benchmark_dataset_id="syn_ds", dataset_version="v2.0.0"
    )
    pa_raw, pb_raw = packets["reviewer_a"], packets["reviewer_b"]

    sub_a = _build_submission(pa_raw, "reviewer_a", {"syn_p1": 3, "syn_p2": 2, "syn_p3": INSUFFICIENT_INFORMATION})
    sub_b = _build_submission(pb_raw, "reviewer_b", {"syn_p1": 3, "syn_p2": 1, "syn_p3": INSUFFICIENT_INFORMATION})
    fa, fb = tmp_path / "a.json", tmp_path / "b.json"
    fa.write_text(json.dumps(sub_a), encoding="utf-8")
    fb.write_text(json.dumps(sub_b), encoding="utf-8")
    a_before = fa.read_text(encoding="utf-8")
    b_before = fb.read_text(encoding="utf-8")

    pkt_a, _ = import_and_validate_annotations(fa, reference_cases=pa_raw["cases"])
    pkt_b, _ = import_and_validate_annotations(fb, reference_cases=pb_raw["cases"])

    agreement = compute_two_annotator_agreement(pkt_a, pkt_b)
    assert agreement["overall_grade"]["mutually_assessable_cases"] == 2
    assert agreement["overall_grade"]["reviewer_a_insufficient_count"] == 1
    assert agreement["overall_grade"]["weighted_cohens_kappa"] is not None
    assert "school_leadership_and_ownership" in agreement["criteria"]

    diffs = list_disagreements(pkt_a, pkt_b, reference_cases=pa_raw["cases"])
    assert len(diffs) == 1
    diff_case_id = diffs[0]["annotation_case_id"]
    assert diffs[0]["person_id"] == "syn_p2"

    adj_file = tmp_path / "adjudications.json"
    record_adjudication(
        packet_a=pkt_a,
        packet_b=pkt_b,
        annotation_case_id=diff_case_id,
        adjudicator_id="lead_adj",
        final_overall_relevance_grade=2,
        final_criterion_assessments=_make_criteria("NOT_SUPPORTED"),
        adjudication_rationale="Verified multi-school advisory scope",
        adjudications_file=adj_file,
    )
    # Original submissions remain immutable
    assert fa.read_text(encoding="utf-8") == a_before
    assert fb.read_text(encoding="utf-8") == b_before

    final_out = tmp_path / "final_gold.json"
    gold = export_adjudicated_dataset(
        packet_a=pkt_a, packet_b=pkt_b, adjudications_file=adj_file, output_path=final_out
    )
    assert gold["total_cases"] == 3
    statuses = {r["person_id"]: r["adjudication_status"] for r in gold["records"]}
    assert statuses["syn_p1"] == "AGREED"
    assert statuses["syn_p2"] == "ADJUDICATED"


def test_gitignore_privacy_exclusions_and_cli_eval_workflow(tmp_path: Path):
    gitignore = (Path(__file__).resolve().parents[3] / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("data/eval/real/", "data/eval/packets/", "data/eval/submissions/", "data/eval/adjudications/"):
        assert pattern in gitignore

    runner = CliRunner()
    src_file = tmp_path / "synthetic_source.json"
    src_file.write_text(json.dumps({"cases": _synthetic_cases()}), encoding="utf-8")
    pkt_dir = tmp_path / "packets"

    res1 = runner.invoke(cli_app, ["eval", "prepare-packets", "--source", str(src_file), "--dataset-id", "syn_cli", "--output-dir", str(pkt_dir)])
    assert res1.exit_code == 0, res1.output

    pkt_a_path = pkt_dir / "blinded_syn_cli_v2.0.0_reviewer_a.json"
    pkt_b_path = pkt_dir / "blinded_syn_cli_v2.0.0_reviewer_b.json"
    pa_raw = json.loads(pkt_a_path.read_text(encoding="utf-8"))
    pb_raw = json.loads(pkt_b_path.read_text(encoding="utf-8"))

    sub_a = _build_submission(pa_raw, "reviewer_a", {"syn_p1": 3, "syn_p2": 2, "syn_p3": INSUFFICIENT_INFORMATION})
    sub_b = _build_submission(pb_raw, "reviewer_b", {"syn_p1": 3, "syn_p2": 1, "syn_p3": INSUFFICIENT_INFORMATION})
    fa, fb = tmp_path / "sub_a.json", tmp_path / "sub_b.json"
    fa.write_text(json.dumps(sub_a), encoding="utf-8")
    fb.write_text(json.dumps(sub_b), encoding="utf-8")

    assert runner.invoke(cli_app, ["eval", "validate-annotations", "--file", str(fa), "--reference", str(pkt_a_path)]).exit_code == 0
    store_dir = tmp_path / "submissions"
    assert runner.invoke(cli_app, ["eval", "import-submission", "--file", str(fa), "--reference", str(pkt_a_path), "--store-dir", str(store_dir)]).exit_code == 0
    assert runner.invoke(cli_app, ["eval", "agreement", "--reviewer-a", str(fa), "--reviewer-b", str(fb)]).exit_code == 0
    res_dis = runner.invoke(cli_app, ["eval", "disagreements", "--reviewer-a", str(fa), "--reviewer-b", str(fb)])
    assert res_dis.exit_code == 0
    assert "1 disagreement case(s)" in res_dis.output

    adj_file = tmp_path / "adjudications.json"
    decision_file = tmp_path / "decision.json"
    decision_file.write_text(
        json.dumps(
            {
                "final_overall_relevance_grade": 2,
                "final_criterion_assessments": _make_criteria("NOT_SUPPORTED"),
                "adjudication_rationale": "Adjudicated via CLI",
            }
        ),
        encoding="utf-8",
    )
    diff_cid = make_annotation_case_id("syn_cli", "v2.0.0", "q1", "syn_p2")
    assert runner.invoke(
        cli_app,
        [
            "eval", "adjudicate",
            "--reviewer-a", str(fa),
            "--reviewer-b", str(fb),
            "--case-id", diff_cid,
            "--adjudicator-id", "adj_1",
            "--decision-file", str(decision_file),
            "--adjudications-file", str(adj_file),
        ],
    ).exit_code == 0

    final_gold = tmp_path / "final_gold.json"
    assert runner.invoke(
        cli_app,
        [
            "eval", "export-adjudicated",
            "--reviewer-a", str(fa),
            "--reviewer-b", str(fb),
            "--adjudications-file", str(adj_file),
            "--output", str(final_gold),
        ],
    ).exit_code == 0
    assert final_gold.exists()

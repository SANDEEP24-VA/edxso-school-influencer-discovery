import json
from pathlib import Path
import pytest
from typer.testing import CliRunner

from app.cli import app as cli_app
from app.ml.intake_validation import SourceRegistryEntry, validate_candidate_intake


def _registry_payload(status: str = "APPROVED", ai: bool = True, human: bool = True) -> dict:
    return {
        "schema_version": "source_registry_v1",
        "sources": [
            {
                "source_id": "src_perm_1",
                "source_name": "Consented Pilot Cohort",
                "source_owner": "EDXSO Pilot",
                "source_url": "https://example.org/pilot",
                "licence_name": "Written Participant Consent",
                "licence_url": "https://example.org/consent",
                "permission_basis": "written_consent",
                "permission_reference": "CONSENT-001",
                "permission_date": "2026-12-26",
                "permitted_ai_processing": ai,
                "permitted_human_annotation": human,
                "permitted_local_storage": True,
                "permitted_aggregate_reporting": True,
                "retention_period": "90 days",
                "revocation_conditions": "Delete on request",
                "rights_status": status,
                "reviewer": "eval_lead",
                "verification_timestamp": "2026-12-26T12:00:00Z",
            }
        ],
    }


def _intake_payload(provenance: str = "USER_ATTESTED", rights: str = "APPROVED", extra: dict | None = None) -> dict:
    cand = {
        "person_id": "pseudo_001",
        "query_id": "q01",
        "search_phrase": "K12 B2B Sales",
        "professional_role": "School Principal",
        "organisation": "Example Vidya Mandir",
        "professional_summary": "Leading K12 school operations",
        "relevant_experience": "10 years principal",
        "school_sector_evidence": "Principal of K12 school",
        "location": "Pune, India",
        "source_url": "https://example.org/p/1",
        "source_reference": "consent_rec_1",
        "collection_date": "2026-12-26",
        "source_id": "src_perm_1",
        "provenance_status": provenance,
        "rights_status": rights,
    }
    if extra:
        cand.update(extra)
    return {
        "schema_version": "candidate_intake_v1",
        "benchmark_dataset_id": "edxso_k12_pilot",
        "dataset_version": "v2.0.0",
        "is_synthetic_test_fixture": False,
        "candidates": [cand],
    }


def test_unknown_rights_default_to_pending_and_reject_unapproved(tmp_path: Path):
    entry = SourceRegistryEntry(
        source_id="s1",
        source_name="Test",
        source_owner="Owner",
        licence_name="Licence",
        permission_basis="written_consent",
        permission_reference="REF-1",
        permission_date="2026-12-26",
        retention_period="90 days",
        revocation_conditions="Delete on request",
    )
    assert entry.rights_status == "PENDING_VERIFICATION"

    reg = tmp_path / "reg.json"
    intake = tmp_path / "intake.json"
    reg.write_text(json.dumps(_registry_payload(status="PENDING_VERIFICATION")), encoding="utf-8")
    intake.write_text(json.dumps(_intake_payload()), encoding="utf-8")
    with pytest.raises(ValueError, match="not APPROVED"):
        validate_candidate_intake(intake, registry_path=reg)

    reg.write_text(json.dumps(_registry_payload(status="APPROVED", ai=False, human=True)), encoding="utf-8")
    with pytest.raises(ValueError, match="lacks required AI processing"):
        validate_candidate_intake(intake, registry_path=reg)


def test_rejects_forbidden_pii_unsafe_urls_duplicates_and_synthetic_in_real_mode(tmp_path: Path):
    reg = tmp_path / "reg.json"
    intake = tmp_path / "intake.json"
    reg.write_text(json.dumps(_registry_payload()), encoding="utf-8")

    # Forbidden PII
    intake.write_text(json.dumps(_intake_payload(extra={"email": "a@b.com"})), encoding="utf-8")
    with pytest.raises(ValueError, match="Forbidden personal data"):
        validate_candidate_intake(intake, registry_path=reg)

    # Unsafe URL
    intake.write_text(json.dumps(_intake_payload(extra={"source_url": "http://127.0.0.1/p"})), encoding="utf-8")
    with pytest.raises(ValueError, match="https://"):
        validate_candidate_intake(intake, registry_path=reg)

    # Duplicate (query_id, person_id)
    dup = _intake_payload()
    dup["candidates"].append(dict(dup["candidates"][0]))
    intake.write_text(json.dumps(dup), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        validate_candidate_intake(intake, registry_path=reg)

    # Synthetic rejected in real mode, allowed only in software_testing_mode
    syn = _intake_payload(provenance="SYNTHETIC")
    syn["is_synthetic_test_fixture"] = True
    intake.write_text(json.dumps(syn), encoding="utf-8")
    with pytest.raises(ValueError, match="Synthetic records"):
        validate_candidate_intake(intake, registry_path=reg, software_testing_mode=False)

    res_test = validate_candidate_intake(intake, software_testing_mode=True)
    assert res_test["is_real_world_benchmark"] is False
    assert res_test["status"] == "VALID_SOFTWARE_TEST_FIXTURE"


def test_valid_permissioned_intake_cli_and_gitignore(tmp_path: Path):
    gitignore = (Path(__file__).resolve().parents[3] / ".gitignore").read_text(encoding="utf-8")
    assert "data/eval/voluntary_submissions/" in gitignore
    assert "data/eval/source_registry.local.json" in gitignore

    reg = tmp_path / "reg.json"
    intake = tmp_path / "intake.json"
    reg.write_text(json.dumps(_registry_payload()), encoding="utf-8")
    intake.write_text(json.dumps(_intake_payload()), encoding="utf-8")

    res = validate_candidate_intake(intake, registry_path=reg)
    assert res["status"] == "VALID_PERMISSIONED_BENCHMARK_INTAKE"
    assert res["is_real_world_benchmark"] is True

    runner = CliRunner()
    cli_res = runner.invoke(
        cli_app,
        ["eval", "validate-intake", "--intake", str(intake), "--registry", str(reg)],
    )
    assert cli_res.exit_code == 0, cli_res.output
    assert "VALID_PERMISSIONED_BENCHMARK_INTAKE" in cli_res.output

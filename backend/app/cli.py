from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys
from typing import Optional

from fastapi.testclient import TestClient
import httpx
from rich.console import Console
from rich.table import Table
from sqlalchemy import text
import typer

from app.config import settings
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.exports.csv_exporter import iter_csv_export
from app.exports.json_exporter import build_json_export
from app.main import create_app
from app.models.entities import SearchRun
from app.services.worker import execute_run_pipeline

app = typer.Typer(
    name="edxso",
    help="EDXSO School Influencer Discovery Tool CLI (Architecture v2.2)",
    no_args_is_help=True,
)
console = Console()
err_console = Console(stderr=True)


def _get_client() -> TestClient:
    init_db()
    return TestClient(create_app(start_worker=False))


def _print_error_and_exit(resp) -> None:
    try:
        detail = resp.json().get("detail", resp.json())
    except Exception:
        detail = resp.text
    err_console.print(f"[red]Error ({resp.status_code}):[/red] {detail}")
    raise typer.Exit(code=1)


@app.command()
def doctor() -> None:
    """Check Python environment, SQLite database, AI dependencies, and provider status."""
    table = Table(title="EDXSO Runtime Diagnostics")
    table.add_column("Component", style="bold")
    table.add_column("Status")
    table.add_column("Details")

    table.add_row("Python", "OK", sys.version.split()[0])
    table.add_row("Database URL", "CONFIGURED", settings.database_url)

    try:
        init_db()
        with SessionLocal() as db:
            mode = db.execute(text("PRAGMA journal_mode;")).scalar()
        table.add_row("SQLite Connectivity", "OK", f"journal_mode={mode}")
    except Exception as exc:
        table.add_row("SQLite Connectivity", "FAIL", str(exc))

    has_st = bool(importlib.util.find_spec("sentence_transformers"))
    table.add_row(
        "sentence-transformers",
        "OK" if has_st else "MISSING",
        settings.embedding_model_id if has_st else "Install with: pip install sentence-transformers",
    )

    ollama_status = "UNREACHABLE"
    ollama_detail = f"Not reachable at {settings.ollama_base_url}"
    try:
        with httpx.Client(timeout=2.0) as client:
            r = client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")
            if r.status_code == 200:
                models = [m.get("name", "") for m in r.json().get("models", [])]
                has_qwen = any(settings.llm_model in m for m in models)
                ollama_status = "OK" if has_qwen else "MODEL_MISSING"
                ollama_detail = (
                    f"Model '{settings.llm_model}' ready"
                    if has_qwen
                    else f"Ollama up, but '{settings.llm_model}' not pulled (run: ollama pull {settings.llm_model})"
                )
    except Exception:
        pass
    table.add_row("Ollama / Qwen3", ollama_status, ollama_detail)

    table.add_row(
        "Authorised Provider",
        "ENABLED" if settings.authorised_provider_enabled else "DISABLED",
        "Manual Import & Demo modes active",
    )
    console.print(table)


@app.command("import")
def import_file(
    file: Path = typer.Option(..., "--file", exists=True, readable=True, help="Path to .csv or .json import file"),
    original_source: str = typer.Option(..., "--original-source", help="Origin of the exported data"),
    authorization_basis: str = typer.Option(..., "--authorization-basis", help="Lawful access/authorization basis"),
    permitted_use: str = typer.Option(..., "--permitted-use", help="Permitted processing/outreach scope"),
    retrieval_date: str = typer.Option(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        help="ISO-8601 retrieval timestamp",
    ),
) -> None:
    """Validate and upload a CSV or JSON import batch."""
    mime = "text/csv" if file.suffix.lower() == ".csv" else "application/json"
    with _get_client() as client:
        resp = client.post(
            f"{settings.api_prefix}/imports",
            files={"file": (file.name, file.read_bytes(), mime)},
            data={
                "original_source": original_source,
                "authorization_basis": authorization_basis,
                "permitted_use": permitted_use,
                "retrieval_date": retrieval_date,
            },
        )
    if resp.status_code != 201:
        _print_error_and_exit(resp)
    data = resp.json()
    console.print(f"[green]Import created:[/green] import_id={data['import_id']} (posts={data['post_count']}, commenters={data['commenter_count']})")


@app.command()
def run(
    phrase: str = typer.Option(..., "--phrase", help="Search phrase (e.g. 'K12 B2B Sales')"),
    source_mode: str = typer.Option("demo", "--source-mode", help="demo | manual_import | authorised"),
    import_id: Optional[str] = typer.Option(None, "--import-id", help="Required when source-mode is manual_import"),
    execute: bool = typer.Option(True, "--execute/--no-execute", help="Run ingestion & enrichment pipeline immediately"),
) -> None:
    """Create a search run and optionally execute stages 2-4."""
    with _get_client() as client:
        resp = client.post(
            f"{settings.api_prefix}/runs",
            json={"phrase": phrase, "source_mode": source_mode, "import_id": import_id},
        )
    if resp.status_code != 202:
        _print_error_and_exit(resp)
    data = resp.json()
    run_id = data["run_id"]
    console.print(f"[green]SearchRun queued:[/green] run_id={run_id} phrase='{data['phrase']}' mode={data['source_mode']}")

    if execute:
        final_status = execute_run_pipeline(SessionLocal, run_id)
        console.print(f"Pipeline execution finished with status: [bold]{final_status}[/bold]")


@app.command()
def status(run_id: str = typer.Argument(..., help="SearchRun ID")) -> None:
    """Show execution status and data-source disclosure for a SearchRun."""
    with _get_client() as client:
        resp = client.get(f"{settings.api_prefix}/runs/{run_id}")
    if resp.status_code != 200:
        _print_error_and_exit(resp)
    d = resp.json()
    console.print(
        f"run_id={d['run_id']} | phrase='{d['phrase']}' | mode={d['source_mode']} | "
        f"status={d['status']} | stage={d['current_stage']} ({d['current_progress']}%) | "
        f"heartbeat={d['last_heartbeat_at']}"
    )
    if d.get("error_code"):
        console.print(f"[red]Error:[/red] {d['error_code']} - {d.get('error_message')}")


@app.command()
def posts(run_id: str = typer.Argument(..., help="SearchRun ID")) -> None:
    """Display discovered posts for a SearchRun."""
    with _get_client() as client:
        resp = client.get(f"{settings.api_prefix}/runs/{run_id}/posts")
    if resp.status_code != 200:
        _print_error_and_exit(resp)
    d = resp.json()
    table = Table(title=f"Posts for Run {run_id[:8]} (completeness: {d['extraction_completeness']})")
    table.add_column("Reference / URL")
    table.add_column("Author")
    table.add_column("Commenters", justify="right")
    table.add_column("Snippet")
    for p in d["posts"]:
        ref = p.get("canonical_url") or p.get("demo_reference") or p["post_id"]
        table.add_row(ref, p.get("author_name") or "-", str(p["commenter_count"]), (p.get("snippet") or "")[:60])
    console.print(table)


@app.command()
def people(run_id: str = typer.Argument(..., help="SearchRun ID")) -> None:
    """Display deduplicated people and their linked post counts."""
    with _get_client() as client:
        resp = client.get(f"{settings.api_prefix}/runs/{run_id}/people")
    if resp.status_code != 200:
        _print_error_and_exit(resp)
    d = resp.json()
    table = Table(title=f"Deduplicated People ({d['total']})")
    table.add_column("Name")
    table.add_column("Role")
    table.add_column("Organisation")
    table.add_column("Posts", justify="right")
    table.add_column("Review?")
    for p in d["people"]:
        table.add_row(
            p["full_name"],
            p.get("current_role") or "-",
            p.get("organisation") or "-",
            str(p["engagement_breadth"]),
            "YES" if p["identity_needs_review"] else "no",
        )
    console.print(table)


@app.command()
def analyze(run_id: str = typer.Argument(..., help="SearchRun ID")) -> None:
    """Run AI analysis and default ranking for a READY_FOR_ANALYSIS SearchRun."""
    with _get_client() as client:
        resp = client.post(f"{settings.api_prefix}/runs/{run_id}/analyze")
    if resp.status_code != 200:
        _print_error_and_exit(resp)
    d = resp.json()
    console.print(f"[green]Analysis complete:[/green] version={d['version_tag']} status={d['run_status']}")


@app.command()
def rank(run_id: str = typer.Argument(..., help="SearchRun ID")) -> None:
    """Execute ranking for a SearchRun."""
    with _get_client() as client:
        resp = client.post(f"{settings.api_prefix}/runs/{run_id}/rank")
    if resp.status_code != 200:
        _print_error_and_exit(resp)
    d = resp.json()
    console.print(f"[green]Ranking complete:[/green] version={d['version_tag']} status={d['run_status']}")


@app.command()
def results(run_id: str = typer.Argument(..., help="SearchRun ID")) -> None:
    """Display ranked people and evidence summaries."""
    with _get_client() as client:
        resp = client.get(f"{settings.api_prefix}/runs/{run_id}/results")
    if resp.status_code != 200:
        _print_error_and_exit(resp)
    d = resp.json()
    all_rows = (
        [("SUPPORTED", r) for r in d["supported_people"]]
        + [("PROVISIONAL", r) for r in d["provisional_people"]]
        + [("INSUFFICIENT", r) for r in d["insufficient_people"]]
    )
    table = Table(title=f"Ranked Results — '{d['run']['phrase']}'")
    table.add_column("Group")
    table.add_column("Name")
    table.add_column("Score", justify="right")
    table.add_column("Coverage", justify="right")
    table.add_column("Confidence")
    table.add_column("Breadth", justify="right")
    table.add_column("Explanation")
    for grp, r in all_rows:
        score_str = f"{r['relevance_score']:.1f}" if r["relevance_score"] is not None else "NULL"
        table.add_row(
            grp,
            r["person"]["full_name"],
            score_str,
            f"{int(r['evidence_coverage'] * 100)}%",
            r["operational_confidence"],
            str(r["person"]["engagement_breadth"]),
            r["explanation"][:60],
        )
    console.print(table)


@app.command()
def export(
    run_id: str = typer.Argument(..., help="SearchRun ID"),
    fmt: str = typer.Option("csv", "--format", help="csv | json"),
    output: Path = typer.Option(..., "--output", help="Destination file path"),
    overwrite: bool = typer.Option(False, "--overwrite", help="Allow overwriting an existing file"),
) -> None:
    """Export ranked results to formula-safe CSV or structured JSON."""
    fmt_lower = fmt.strip().lower()
    if fmt_lower not in ("csv", "json"):
        err_console.print("[red]Error:[/red] --format must be 'csv' or 'json'")
        raise typer.Exit(code=2)

    if output.exists() and not overwrite:
        err_console.print(f"[red]Error:[/red] Output file '{output}' already exists. Pass --overwrite to replace.")
        raise typer.Exit(code=1)

    output.parent.mkdir(parents=True, exist_ok=True)
    with _get_client() as client:
        resp = client.get(f"{settings.api_prefix}/runs/{run_id}/export/{fmt_lower}")
    if resp.status_code != 200:
        _print_error_and_exit(resp)

    output.write_bytes(resp.content)
    console.print(f"[green]Exported {fmt_lower.upper()} to:[/green] {output}")


@app.command()
def retry(run_id: str = typer.Argument(..., help="SearchRun ID")) -> None:
    """Retry an eligible failed SearchRun."""
    with _get_client() as client:
        resp = client.post(f"{settings.api_prefix}/runs/{run_id}/retry")
    if resp.status_code != 202:
        _print_error_and_exit(resp)
    d = resp.json()
    final_status = execute_run_pipeline(SessionLocal, run_id)
    console.print(f"[green]Retry executed:[/green] retry_count={d['retry_count']} status={final_status}")


eval_app = typer.Typer(
    name="eval",
    help="Human-labelled annotation, agreement, and adjudication workflow (eval_pilot_v2)",
    no_args_is_help=True,
)
app.add_typer(eval_app, name="eval")


@eval_app.command("prepare-packets")
def eval_prepare_packets(
    source_file: Path = typer.Option(..., "--source", exists=True, readable=True, help="Source candidate cases JSON file"),
    dataset_id: str = typer.Option("edxso_k12_pilot", "--dataset-id", help="Benchmark dataset ID"),
    dataset_version: str = typer.Option("v2.0.0", "--dataset-version", help="Dataset version"),
    output_dir: Path = typer.Option(Path("data/eval/packets"), "--output-dir", help="Directory for blinded reviewer packets"),
    reviewers: str = typer.Option("reviewer_a,reviewer_b", "--reviewers", help="Comma-separated reviewer IDs"),
    seed: int = typer.Option(42, "--seed", help="Base random seed for independent shuffling"),
) -> None:
    """Export independently shuffled AI-blinded annotation packets for reviewers."""
    from app.ml.annotation_workflow import export_blinded_annotation_packets

    payload = json.loads(source_file.read_text(encoding="utf-8"))
    cases = payload.get("cases", payload.get("profiles", []))
    rev_ids = tuple(r.strip() for r in reviewers.split(",") if r.strip())
    if not rev_ids:
        err_console.print("[red]Error:[/red] At least one reviewer ID is required.")
        raise typer.Exit(code=2)
    try:
        packets = export_blinded_annotation_packets(
            cases,
            benchmark_dataset_id=dataset_id,
            dataset_version=dataset_version,
            reviewer_ids=rev_ids,
            output_dir=output_dir,
            seed=seed,
        )
    except Exception as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)
    for rev_id, pkt in packets.items():
        console.print(f"[green]Packet ready:[/green] reviewer={rev_id} cases={len(pkt['cases'])} dir={output_dir}")


@eval_app.command("validate-annotations")
def eval_validate_annotations(
    submission: Path = typer.Option(..., "--file", exists=True, readable=True, help="Submitted JSON or CSV annotation file"),
    reference: Optional[Path] = typer.Option(None, "--reference", exists=True, readable=True, help="Blinded packet JSON for immutable field verification"),
    annotator_id: Optional[str] = typer.Option(None, "--annotator-id", help="Expected annotator ID"),
    dataset_version: Optional[str] = typer.Option(None, "--dataset-version", help="Expected dataset version"),
    allow_partial: bool = typer.Option(False, "--allow-partial", help="Allow partial submissions with missing cases"),
) -> None:
    """Validate a reviewer's submitted annotation packet without modifying it."""
    from app.ml.annotation_workflow import import_and_validate_annotations

    ref_cases = None
    if reference is not None:
        ref_cases = json.loads(reference.read_text(encoding="utf-8")).get("cases", [])
    try:
        packet, warnings = import_and_validate_annotations(
            submission,
            reference_cases=ref_cases,
            expected_annotator_id=annotator_id,
            expected_dataset_version=dataset_version,
            allow_partial=allow_partial,
        )
    except Exception as exc:
        err_console.print(f"[red]Validation failed:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print(
        f"[green]Valid submission:[/green] annotator={packet.annotator_id} "
        f"cases={len(packet.annotations)} version={packet.dataset_version}"
    )
    for w in warnings:
        console.print(f"[yellow]Warning:[/yellow] {w}")


@eval_app.command("import-submission")
def eval_import_submission(
    submission: Path = typer.Option(..., "--file", exists=True, readable=True, help="Submitted JSON or CSV annotation file"),
    reference: Path = typer.Option(..., "--reference", exists=True, readable=True, help="Blinded packet JSON for verification"),
    store_dir: Path = typer.Option(Path("data/eval/submissions"), "--store-dir", help="Immutable local submissions directory"),
    allow_partial: bool = typer.Option(False, "--allow-partial", help="Allow partial submissions"),
) -> None:
    """Validate and archive a reviewer submission into an immutable local record."""
    from app.ml.annotation_workflow import import_and_validate_annotations

    ref_cases = json.loads(reference.read_text(encoding="utf-8")).get("cases", [])
    try:
        packet, warnings = import_and_validate_annotations(
            submission, reference_cases=ref_cases, allow_partial=allow_partial
        )
    except Exception as exc:
        err_console.print(f"[red]Import rejected:[/red] {exc}")
        raise typer.Exit(code=1)

    store_dir.mkdir(parents=True, exist_ok=True)
    dest = store_dir / f"{packet.benchmark_dataset_id}_{packet.dataset_version}_{packet.annotator_id}.json"
    if dest.exists():
        err_console.print(f"[red]Error:[/red] Immutable submission already exists at '{dest}'.")
        raise typer.Exit(code=1)
    dest.write_text(json.dumps(packet.model_dump(), indent=2), encoding="utf-8")
    console.print(f"[green]Archived immutable submission:[/green] {dest} ({len(packet.annotations)} cases)")
    for w in warnings:
        console.print(f"[yellow]Warning:[/yellow] {w}")


@eval_app.command("agreement")
def eval_agreement(
    reviewer_a_file: Path = typer.Option(..., "--reviewer-a", exists=True, readable=True, help="Reviewer A submission"),
    reviewer_b_file: Path = typer.Option(..., "--reviewer-b", exists=True, readable=True, help="Reviewer B submission"),
) -> None:
    """Compute quadratic weighted Cohen's kappa and per-criterion nominal agreement."""
    from app.ml.annotation_workflow import compute_two_annotator_agreement, import_and_validate_annotations

    try:
        pa, _ = import_and_validate_annotations(reviewer_a_file, allow_partial=True)
        pb, _ = import_and_validate_annotations(reviewer_b_file, allow_partial=True)
        report = compute_two_annotator_agreement(pa, pb)
    except Exception as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print_json(json.dumps(report, indent=2))


@eval_app.command("disagreements")
def eval_disagreements(
    reviewer_a_file: Path = typer.Option(..., "--reviewer-a", exists=True, readable=True, help="Reviewer A submission"),
    reviewer_b_file: Path = typer.Option(..., "--reviewer-b", exists=True, readable=True, help="Reviewer B submission"),
    reference: Optional[Path] = typer.Option(None, "--reference", exists=True, readable=True, help="Optional blinded packet JSON for source evidence"),
) -> None:
    """List all cases where Reviewer A and Reviewer B disagree."""
    from app.ml.annotation_workflow import import_and_validate_annotations, list_disagreements

    ref_cases = json.loads(reference.read_text(encoding="utf-8")).get("cases", []) if reference else None
    try:
        pa, _ = import_and_validate_annotations(reviewer_a_file, allow_partial=True)
        pb, _ = import_and_validate_annotations(reviewer_b_file, allow_partial=True)
        diffs = list_disagreements(pa, pb, reference_cases=ref_cases)
    except Exception as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print(f"Found [bold]{len(diffs)}[/bold] disagreement case(s).")
    for d in diffs:
        console.print(
            f"- {d['annotation_case_id']} (query={d['query_id']}, person={d['person_id']}) "
            f"grade_diff={d['grade_disagreement']} criteria_diff={d['criterion_disagreements']}"
        )


@eval_app.command("adjudicate")
def eval_adjudicate(
    reviewer_a_file: Path = typer.Option(..., "--reviewer-a", exists=True, readable=True, help="Reviewer A submission"),
    reviewer_b_file: Path = typer.Option(..., "--reviewer-b", exists=True, readable=True, help="Reviewer B submission"),
    case_id: str = typer.Option(..., "--case-id", help="annotation_case_id to adjudicate"),
    adjudicator_id: str = typer.Option(..., "--adjudicator-id", help="Adjudicator identifier"),
    decision_file: Path = typer.Option(..., "--decision-file", exists=True, readable=True, help="JSON file with final_overall_relevance_grade, final_criterion_assessments, and adjudication_rationale"),
    adjudications_file: Path = typer.Option(Path("data/eval/adjudications/adjudications.json"), "--adjudications-file", help="Separate adjudication log file"),
) -> None:
    """Record an adjudicated decision without overwriting original reviewer submissions."""
    from app.ml.annotation_workflow import import_and_validate_annotations, record_adjudication

    try:
        pa, _ = import_and_validate_annotations(reviewer_a_file, allow_partial=True)
        pb, _ = import_and_validate_annotations(reviewer_b_file, allow_partial=True)
        decision = json.loads(decision_file.read_text(encoding="utf-8"))
        rec = record_adjudication(
            packet_a=pa,
            packet_b=pb,
            annotation_case_id=case_id,
            adjudicator_id=adjudicator_id,
            final_overall_relevance_grade=decision["final_overall_relevance_grade"],
            final_criterion_assessments=decision["final_criterion_assessments"],
            adjudication_rationale=decision["adjudication_rationale"],
            adjudications_file=adjudications_file,
        )
    except Exception as exc:
        err_console.print(f"[red]Adjudication failed:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print(f"[green]Adjudicated:[/green] case={rec.annotation_case_id} saved to {adjudications_file}")


@eval_app.command("export-adjudicated")
def eval_export_adjudicated(
    reviewer_a_file: Path = typer.Option(..., "--reviewer-a", exists=True, readable=True, help="Reviewer A submission"),
    reviewer_b_file: Path = typer.Option(..., "--reviewer-b", exists=True, readable=True, help="Reviewer B submission"),
    adjudications_file: Optional[Path] = typer.Option(Path("data/eval/adjudications/adjudications.json"), "--adjudications-file", help="Adjudications JSON file"),
    output: Path = typer.Option(..., "--output", help="Destination path for final adjudicated dataset"),
) -> None:
    """Export final agreed + adjudicated gold-standard labels."""
    from app.ml.annotation_workflow import export_adjudicated_dataset, import_and_validate_annotations

    try:
        pa, _ = import_and_validate_annotations(reviewer_a_file, allow_partial=True)
        pb, _ = import_and_validate_annotations(reviewer_b_file, allow_partial=True)
        res = export_adjudicated_dataset(
            packet_a=pa,
            packet_b=pb,
            adjudications_file=adjudications_file,
            output_path=output,
        )
    except Exception as exc:
        err_console.print(f"[red]Export failed:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print(f"[green]Exported {res['total_cases']} adjudicated cases to:[/green] {output}")


@eval_app.command("validate-dataset")
def eval_validate_dataset(
    dataset_file: Path = typer.Option(..., "--dataset", exists=True, readable=True, help="Adjudicated benchmark dataset JSON file"),
) -> None:
    """Validate benchmark dataset schema, provenance, and adjudication completeness."""
    from app.ml.benchmark_runner import validate_benchmark_dataset

    try:
        ds, unresolved = validate_benchmark_dataset(dataset_file)
    except Exception as exc:
        err_console.print(f"[red]Validation failed:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print(
        f"[green]Valid dataset:[/green] id={ds.benchmark_dataset_id} version={ds.dataset_version} "
        f"resolved_cases={len(ds.cases)} unresolved_excluded={unresolved}"
    )


@eval_app.command("prepare-split")
def eval_prepare_split(
    dataset_file: Path = typer.Option(..., "--dataset", exists=True, readable=True, help="Adjudicated benchmark dataset JSON file"),
    dev_ratio: float = typer.Option(0.20, "--dev-ratio", help="Development split ratio (default 0.20)"),
    seed: int = typer.Option(42, "--seed", help="Random seed for deterministic grouping"),
) -> None:
    """Inspect identity-aware 20% dev / 80% held-out eval split diagnostics without leaking labels."""
    from app.ml.benchmark_runner import validate_benchmark_dataset
    from app.ml.evaluation import split_dev_eval_safely

    try:
        ds, unresolved = validate_benchmark_dataset(dataset_file)
        recs = [
            {
                "person_id": c.person_id,
                "canonical_profile_url": c.canonical_profile_url,
                "provider_person_id": c.provider_person_id,
                "organisation": c.organisation,
                "query_id": c.query_id,
            }
            for c in ds.cases
        ]
        split = split_dev_eval_safely(recs, dev_ratio=dev_ratio, seed=seed, group_by="person")
    except Exception as exc:
        err_console.print(f"[red]Split failed:[/red] {exc}")
        raise typer.Exit(code=1)
    if split.status != "OK":
        err_console.print(f"[red]Split infeasible:[/red] {split.reason}")
        raise typer.Exit(code=1)
    console.print(
        f"[green]Split ready:[/green] dev={len(split.dev_split)} eval={len(split.eval_split)} "
        f"components={split.component_count} leakage={split.duplicate_identity_leakage_count} unresolved_excluded={unresolved}"
    )


@eval_app.command("run")
def eval_run_benchmark(
    dataset_file: Path = typer.Option(..., "--dataset", exists=True, readable=True, help="Adjudicated benchmark dataset JSON file"),
    mode: str = typer.Option("eval", "--mode", help="eval | dev"),
    models: str = typer.Option("tfidf,minilm,minilm_qwen3", "--models", help="Comma-separated models: tfidf,minilm,minilm_qwen3"),
    output_dir: Path = typer.Option(Path("data/eval/benchmarks"), "--output-dir", help="Private output directory for benchmark JSON"),
    seed: int = typer.Option(42, "--seed", help="Split seed"),
) -> None:
    """Run automated comparative benchmark across TF-IDF, MiniLM, and MiniLM+Qwen3."""
    from app.ml.benchmark_runner import run_benchmark, validate_benchmark_dataset

    if mode not in ("eval", "dev"):
        err_console.print("[red]Error:[/red] --mode must be 'eval' or 'dev'")
        raise typer.Exit(code=2)
    selected_models = tuple(m.strip() for m in models.split(",") if m.strip())
    try:
        ds, unresolved = validate_benchmark_dataset(dataset_file)
        report = run_benchmark(
            dataset=ds,
            unresolved_adjudication_count=unresolved,
            split_mode=mode,  # type: ignore[arg-type]
            models=selected_models,
            seed=seed,
            output_dir=output_dir,
        )
    except Exception as exc:
        err_console.print(f"[red]Benchmark failed:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print_json(json.dumps(report, indent=2))


@eval_app.command("report")
def eval_benchmark_report(
    benchmark_json: Path = typer.Option(..., "--input", exists=True, readable=True, help="Benchmark result JSON file"),
    output: Optional[Path] = typer.Option(None, "--output", help="Optional Markdown report path"),
) -> None:
    """Render a comparative Markdown report from an actual benchmark JSON output."""
    from app.ml.benchmark_runner import render_benchmark_markdown_report

    report = json.loads(benchmark_json.read_text(encoding="utf-8"))
    md = render_benchmark_markdown_report(report)
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(md, encoding="utf-8")
        console.print(f"[green]Report written to:[/green] {output}")
    else:
        console.print(md)


@eval_app.command("compare")
def eval_compare(
    dataset_file: Path = typer.Option(..., "--dataset", exists=True, readable=True, help="Adjudicated benchmark dataset JSON file"),
    mode: str = typer.Option("eval", "--mode", help="eval | dev"),
    output_dir: Path = typer.Option(Path("data/eval/benchmarks"), "--output-dir", help="Private output directory"),
    report_out: Optional[Path] = typer.Option(None, "--report-out", help="Optional Markdown report output path"),
) -> None:
    """Run all three models and immediately render the comparative Markdown report."""
    from app.ml.benchmark_runner import render_benchmark_markdown_report, run_benchmark, validate_benchmark_dataset

    try:
        ds, unresolved = validate_benchmark_dataset(dataset_file)
        report = run_benchmark(
            dataset=ds,
            unresolved_adjudication_count=unresolved,
            split_mode=mode,  # type: ignore[arg-type]
            output_dir=output_dir,
        )
        md = render_benchmark_markdown_report(report)
    except Exception as exc:
        err_console.print(f"[red]Compare failed:[/red] {exc}")
        raise typer.Exit(code=1)
    if report_out is not None:
        report_out.parent.mkdir(parents=True, exist_ok=True)
        report_out.write_text(md, encoding="utf-8")
        console.print(f"[green]Comparison report saved to:[/green] {report_out}")
    else:
        console.print(md)


@eval_app.command("validate-intake")
def eval_validate_intake(
    intake_file: Path = typer.Option(..., "--intake", exists=True, readable=True, help="Candidate intake JSON file"),
    registry_file: Optional[Path] = typer.Option(None, "--registry", exists=True, readable=True, help="Source registry JSON file"),
    software_testing_mode: bool = typer.Option(False, "--software-testing", help="Allow synthetic fixtures strictly for software testing"),
) -> None:
    """Validate candidate intake records against permissions, provenance, and data-minimization rules."""
    from app.ml.intake_validation import validate_candidate_intake

    try:
        summary = validate_candidate_intake(
            intake_file,
            registry_path=registry_file,
            software_testing_mode=software_testing_mode,
        )
    except Exception as exc:
        err_console.print(f"[red]Intake validation failed:[/red] {exc}")
        raise typer.Exit(code=1)
    console.print_json(json.dumps(summary, indent=2))


if __name__ == "__main__":
    app()

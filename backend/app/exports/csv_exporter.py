import csv
import io
import json
from typing import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.entities import (
    DataSourceRecord,
    Person,
    Post,
    PostCommenter,
    ProfileAnalysis,
    RankingVersion,
    SearchRun,
)

FORMULA_PREFIX_CHARS = ("=", "+", "-", "@", "\t", "\r")
FORMULA_TRIGGER_CHARS = ("=", "+", "-", "@")

CSV_COLUMNS: tuple[str, ...] = (
    "search_run_id",
    "person_id",
    "full_name",
    "profile_url",
    "current_role",
    "organisation",
    "location",
    "headline",
    "persona_indicators",
    "criterion_scores",
    "criterion_assessment_statuses",
    "relevance_score",
    "assessment_status",
    "evidence_coverage",
    "is_provisional",
    "operational_confidence",
    "engagement_breadth",
    "linked_post_count",
    "linked_post_ids",
    "linked_post_urls",
    "analysis_mode",
    "data_source",
    "provenance_disclosure",
    "ranking_version",
    "explanation",
)


def sanitize_csv_cell(value: object) -> str:
    """Neutralize untrusted text values against spreadsheet formula injection (OWASP CSV Injection).

    - Numeric and boolean values are serialized as-is without prefixing.
    - Strings starting with =, +, -, @, TAB, CR (or leading whitespace/control chars before =, +, -, @)
      are prefixed with a single quote (').
    - Never mutates the stored database value.
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)

    text = str(value)
    if not text:
        return ""

    stripped = text.lstrip(" \t\r\n\x00\x0b\x0c")
    if text[0] in FORMULA_PREFIX_CHARS or (stripped and stripped[0] in FORMULA_TRIGGER_CHARS):
        return "'" + text
    return text


def _load_export_context(db: Session, run_id: str):
    run = db.get(SearchRun, run_id)
    if not run:
        raise LookupError(f"SearchRun '{run_id}' not found")

    rv = db.scalars(
        select(RankingVersion)
        .where(RankingVersion.search_run_id == run_id)
        .order_by(RankingVersion.created_at.desc())
    ).first()
    if not rv:
        raise ValueError("SearchRun has not been analyzed/ranked yet")

    ds = db.scalars(select(DataSourceRecord).where(DataSourceRecord.search_run_id == run_id)).first()
    analyses = db.scalars(
        select(ProfileAnalysis)
        .options(selectinload(ProfileAnalysis.evidence_claims))
        .where(ProfileAnalysis.ranking_version_id == rv.id)
    ).all()

    people = db.scalars(
        select(Person)
        .options(selectinload(Person.post_links).selectinload(PostCommenter.post))
        .where(Person.search_run_id == run_id)
    ).all()
    people_by_id = {p.id: p for p in people}
    total_posts = db.query(Post).filter(Post.search_run_id == run_id).count()

    # Sort: sufficiently assessed DESC, provisional DESC, insufficient at end
    def _sort_key(pa: ProfileAnalysis):
        group = 2 if pa.assessment_status == "INSUFFICIENT_EVIDENCE" else (1 if pa.is_provisional else 0)
        score = -(pa.relevance_score if pa.relevance_score is not None else -1.0)
        return (group, score, (people_by_id[pa.person_id].full_name if pa.person_id in people_by_id else ""))

    analyses.sort(key=_sort_key)
    return run, rv, ds, analyses, people_by_id, total_posts


def iter_csv_export(db: Session, run_id: str) -> Iterator[str]:
    """Stream formula-safe CSV rows with zero temporary disk files."""
    run, rv, ds, analyses, people_by_id, total_posts = _load_export_context(db, run_id)

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(CSV_COLUMNS), quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    writer.writeheader()
    yield buf.getvalue()
    buf.seek(0)
    buf.truncate(0)

    disclosure = ""
    if ds and ds.limitations_disclosed:
        disclosure = ds.limitations_disclosed.get("disclosure") or json.dumps(ds.limitations_disclosed, ensure_ascii=False)

    for pa in analyses:
        person = people_by_id.get(pa.person_id)
        if not person:
            continue

        assessments = dict(pa.criterion_assessments or {})
        criterion_scores = {
            k: (v.get("rating") if v.get("assessment_status") == "ASSESSED" else "NOT_ASSESSABLE")
            for k, v in assessments.items()
        }
        criterion_statuses = {k: v.get("assessment_status", "NOT_ASSESSABLE") for k, v in assessments.items()}

        indicators = sorted({
            ec.criterion_key
            for ec in pa.evidence_claims
            if ec.validation_status == "VERIFIED"
        })

        sorted_links = sorted(person.post_links, key=lambda l: l.post_id)
        post_ids = [l.post_id for l in sorted_links]
        post_urls = [
            (l.post.canonical_url or l.post.demo_reference or l.post_id)
            for l in sorted_links
        ]

        row = {
            "search_run_id": sanitize_csv_cell(run.id),
            "person_id": sanitize_csv_cell(person.id),
            "full_name": sanitize_csv_cell(person.full_name),
            "profile_url": sanitize_csv_cell(person.canonical_profile_url or person.demo_reference or ""),
            "current_role": sanitize_csv_cell(person.current_role),
            "organisation": sanitize_csv_cell(person.organisation),
            "location": sanitize_csv_cell(person.location),
            "headline": sanitize_csv_cell(person.headline),
            "persona_indicators": sanitize_csv_cell("|".join(indicators)),
            "criterion_scores": sanitize_csv_cell(json.dumps(criterion_scores, sort_keys=True)),
            "criterion_assessment_statuses": sanitize_csv_cell(json.dumps(criterion_statuses, sort_keys=True)),
            "relevance_score": "" if pa.relevance_score is None else str(pa.relevance_score),
            "assessment_status": sanitize_csv_cell(pa.assessment_status),
            "evidence_coverage": str(pa.evidence_coverage),
            "is_provisional": "true" if pa.is_provisional else "false",
            "operational_confidence": sanitize_csv_cell(pa.operational_confidence),
            "engagement_breadth": sanitize_csv_cell(f"{len(post_ids)}/{total_posts}"),
            "linked_post_count": str(len(post_ids)),
            "linked_post_ids": sanitize_csv_cell("|".join(post_ids)),
            "linked_post_urls": sanitize_csv_cell("|".join(post_urls)),
            "analysis_mode": sanitize_csv_cell(pa.analysis_mode),
            "data_source": sanitize_csv_cell(ds.provider_name if ds else run.source_mode),
            "provenance_disclosure": sanitize_csv_cell(f"{person.provenance_status}: {disclosure}".strip(": ")),
            "ranking_version": sanitize_csv_cell(rv.version_tag),
            "explanation": sanitize_csv_cell(pa.explanation),
        }
        writer.writerow(row)
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)

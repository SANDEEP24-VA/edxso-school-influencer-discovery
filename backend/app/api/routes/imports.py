import csv
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import get_db
from app.models.entities import ImportBatch, SearchRun
from app.schemas.imports import (
    ImportCreateResponse,
    ImportDetailResponse,
    ImportPayload,
    ImportedCommenterRecord,
    ImportedPostRecord,
)
from app.services.url_validator import UnsafeURLError, validate_and_canonicalize_linkedin_url

router = APIRouter(prefix="/imports", tags=["imports"])

ALLOWED_EXTENSIONS = {".json", ".csv"}


def _parse_csv_import(raw_text: str) -> ImportPayload:
    reader = csv.DictReader(io.StringIO(raw_text))
    if not reader.fieldnames or "post_url" not in reader.fieldnames or "full_name" not in reader.fieldnames:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error_code": "INVALID_CSV_HEADERS", "message": "CSV must include at least post_url and full_name columns"},
        )

    posts_map: dict[str, ImportedPostRecord] = {}
    for row_num, row in enumerate(reader, start=2):
        post_url = (row.get("post_url") or "").strip()
        if not post_url:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"error_code": "INVALID_CSV_ROW", "message": f"Row {row_num}: post_url is required"},
            )
        try:
            if post_url not in posts_map:
                posts_map[post_url] = ImportedPostRecord(
                    post_url=post_url,
                    author_name=(row.get("author_name") or "").strip() or None,
                    published_at=datetime.fromisoformat(row["published_at"].strip()) if (row.get("published_at") or "").strip() else None,
                    snippet=(row.get("snippet") or "").strip() or None,
                    commenters=[],
                )
            posts_map[post_url].commenters.append(
                ImportedCommenterRecord(
                    provider_person_id=(row.get("provider_person_id") or "").strip() or None,
                    profile_url=(row.get("profile_url") or "").strip() or None,
                    full_name=(row.get("full_name") or "").strip(),
                    current_role=(row.get("current_role") or "").strip() or None,
                    organisation=(row.get("organisation") or "").strip() or None,
                    location=(row.get("location") or "").strip() or None,
                    headline=(row.get("headline") or "").strip() or None,
                    experience_summary=(row.get("experience_summary") or "").strip() or None,
                    comment_snippet=(row.get("comment_snippet") or "").strip() or None,
                    commented_at=datetime.fromisoformat(row["commented_at"].strip()) if (row.get("commented_at") or "").strip() else None,
                    source_reference=(row.get("source_reference") or "").strip() or None,
                )
            )
        except (ValidationError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"error_code": "INVALID_CSV_ROW", "message": f"Row {row_num}: {exc}"},
            ) from exc

    return ImportPayload(posts=list(posts_map.values()))


@router.post("", response_model=ImportCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_import(
    file: Annotated[UploadFile, File(...)],
    original_source: Annotated[str, Form(min_length=1, max_length=255)],
    authorization_basis: Annotated[str, Form(min_length=1, max_length=255)],
    permitted_use: Annotated[str, Form(min_length=1, max_length=255)],
    retrieval_date: Annotated[datetime, Form(...)],
    db: Session = Depends(get_db),
):
    raw_filename = (file.filename or "upload.json").strip()
    filename = Path(raw_filename.replace("\\", "/")).name or "upload.json"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "UNSUPPORTED_FILE_TYPE", "message": "Only .json and .csv imports are supported"},
        )

    raw_bytes = await file.read()
    byte_size = len(raw_bytes)
    if byte_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "EMPTY_FILE", "message": "Uploaded file is empty"},
        )
    if byte_size > settings.max_import_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"error_code": "FILE_TOO_LARGE", "message": f"Import exceeds {settings.max_import_bytes} bytes"},
        )

    try:
        raw_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error_code": "INVALID_ENCODING", "message": "File must be UTF-8 encoded"},
        ) from exc

    try:
        if ext == ".json":
            payload = ImportPayload.model_validate(json.loads(raw_text))
        else:
            payload = _parse_csv_import(raw_text)
    except (json.JSONDecodeError, ValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error_code": "INVALID_IMPORT_SCHEMA", "message": str(exc)},
        ) from exc

    total_commenters = sum(len(p.commenters) for p in payload.posts)
    if total_commenters > settings.max_import_commenters:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error_code": "TOO_MANY_COMMENTERS", "message": f"Max {settings.max_import_commenters} commenters allowed"},
        )

    warnings: list[str] = []
    normalized_posts: list[dict] = []
    seen_post_urls: set[str] = set()
    try:
        for post_idx, post in enumerate(payload.posts):
            canon_post_url = validate_and_canonicalize_linkedin_url(post.post_url, expected_kind="post")
            if canon_post_url in seen_post_urls:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"error_code": "DUPLICATE_POST_IN_IMPORT", "message": f"Post {post_idx + 1}: duplicate post_url '{canon_post_url}'"},
                )
            seen_post_urls.add(canon_post_url)

            seen_post_identities: set[tuple[str, str]] = set()
            norm_commenters = []
            for c_idx, c in enumerate(post.commenters):
                canon_profile = (
                    validate_and_canonicalize_linkedin_url(c.profile_url, expected_kind="profile")
                    if c.profile_url
                    else None
                )
                if c.provider_person_id:
                    key = ("id", c.provider_person_id)
                    if key in seen_post_identities:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail={"error_code": "DUPLICATE_COMMENTER_IN_POST", "message": f"Post {post_idx + 1}, commenter {c_idx + 1}: duplicate provider_person_id '{c.provider_person_id}'"},
                        )
                    seen_post_identities.add(key)
                if canon_profile:
                    key = ("url", canon_profile)
                    if key in seen_post_identities:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail={"error_code": "DUPLICATE_COMMENTER_IN_POST", "message": f"Post {post_idx + 1}, commenter {c_idx + 1}: duplicate profile_url '{canon_profile}'"},
                        )
                    seen_post_identities.add(key)
                if not canon_profile and not c.provider_person_id:
                    warnings.append(f"Commenter '{c.full_name}' lacks profile_url and provider_person_id; will require review.")
                c_dict = c.model_dump(mode="json")
                c_dict["profile_url"] = canon_profile
                norm_commenters.append(c_dict)

            p_dict = post.model_dump(mode="json")
            p_dict["post_url"] = canon_post_url
            p_dict["commenters"] = norm_commenters
            normalized_posts.append(p_dict)
    except UnsafeURLError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"error_code": "UNSAFE_OR_INVALID_URL", "message": str(exc)},
        ) from exc

    now = datetime.now(timezone.utc)
    batch = ImportBatch(
        file_name=filename,
        format=ext.lstrip("."),
        byte_size=byte_size,
        original_source=original_source.strip(),
        authorization_basis=authorization_basis.strip(),
        permitted_use=permitted_use.strip(),
        retrieval_date=retrieval_date,
        provenance_status="USER_ATTESTED",
        validation_status="VALID",
        raw_payload={"posts": normalized_posts},
        retention_expires_at=now + timedelta(days=settings.import_retention_days),
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)

    return ImportCreateResponse(
        import_id=batch.id,
        format=batch.format,  # type: ignore[arg-type]
        byte_size=batch.byte_size,
        provenance_status="USER_ATTESTED",
        post_count=len(normalized_posts),
        commenter_count=total_commenters,
        warnings=warnings[:20],
    )


@router.get("/{import_id}", response_model=ImportDetailResponse)
def get_import(import_id: str, db: Session = Depends(get_db)):
    batch = db.get(ImportBatch, import_id)
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error_code": "NOT_FOUND", "message": "ImportBatch not found"})
    return ImportDetailResponse(
        import_id=batch.id,
        file_name=batch.file_name,
        format=batch.format,
        byte_size=batch.byte_size,
        original_source=batch.original_source,
        authorization_basis=batch.authorization_basis,
        permitted_use=batch.permitted_use,
        retrieval_date=batch.retrieval_date,
        provenance_status=batch.provenance_status,
        validation_status=batch.validation_status,
        created_at=batch.created_at,
    )


@router.delete("/{import_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_import(
    import_id: str,
    cascade: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    batch = db.get(ImportBatch, import_id)
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"error_code": "NOT_FOUND", "message": "ImportBatch not found"})

    linked_runs = db.scalars(select(SearchRun).where(SearchRun.import_batch_id == import_id)).all()
    if linked_runs and not cascade:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": "IMPORT_IN_USE", "message": "ImportBatch is referenced by SearchRuns; pass cascade=true to delete"},
        )
    if linked_runs and cascade:
        if any(r.status == "running" for r in linked_runs):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"error_code": "RUN_ACTIVE", "message": "Cannot cascade delete while a linked SearchRun is running"},
            )
        for r in linked_runs:
            db.delete(r)
        db.flush()

    db.delete(batch)
    db.commit()

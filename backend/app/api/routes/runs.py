from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.db.session import get_db
from app.models.entities import (
    DataSourceRecord,
    ImportBatch,
    Person,
    Post,
    PostCommenter,
    ProfileAnalysis,
    RankingVersion,
    SearchRun,
)
from app.ml.embedder import EmbeddingModelUnavailableError
from app.schemas.runs import (
    DataSourceRecordOut,
    EvidenceClaimOut,
    LinkedPostRefOut,
    PersonWithPostsOut,
    PostOut,
    RankRunRequest,
    RankRunResponse,
    RankedPersonOut,
    RankingVersionOut,
    RunPeopleResponse,
    RunPostsResponse,
    RunResultsResponse,
    SearchRunCreateRequest,
    SearchRunCreateResponse,
    SearchRunDetailResponse,
    SearchRunRetryRequest,
    SearchRunRetryResponse,
    SearchRunsListResponse,
    SearchRunStatusResponse,
    SearchRunSummaryOut,
)
from app.services.analysis_service import run_analysis_and_ranking

router = APIRouter(prefix="/runs", tags=["runs"])


@router.post("", response_model=SearchRunCreateResponse, status_code=status.HTTP_202_ACCEPTED)
def create_search_run(payload: SearchRunCreateRequest, request: Request, db: Session = Depends(get_db)):
    import_batch: ImportBatch | None = None

    if payload.source_mode == "manual_import":
        if not payload.import_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"error_code": "MISSING_IMPORT_ID", "message": "import_id is required for manual_import mode"},
            )
        import_batch = db.get(ImportBatch, payload.import_id)
        if not import_batch:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"error_code": "IMPORT_NOT_FOUND", "message": f"ImportBatch '{payload.import_id}' not found"},
            )
        provider_name = "manual_import_provider"
        provenance_status = import_batch.provenance_status
        completeness = "partial"
        limitations = {
            "is_synthetic": False,
            "disclosure": "User-supplied authorised import; not live LinkedIn phrase discovery.",
            "original_source": import_batch.original_source,
        }
    elif payload.source_mode == "demo":
        provider_name = "demo_dataset_provider"
        provenance_status = "SYNTHETIC"
        completeness = "complete"
        limitations = {
            "is_synthetic": True,
            "disclosure": "Clearly labelled synthetic demonstration dataset; not real LinkedIn data.",
        }
    else:  # authorised
        if not settings.authorised_provider_enabled:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "error_code": "AUTHORISED_PROVIDER_UNAVAILABLE",
                    "message": "No authorised live LinkedIn discovery provider is configured. Use manual_import or demo mode.",
                },
            )
        provider_name = settings.authorised_provider_name or "authorised_provider"
        provenance_status = "VERIFIED"
        completeness = "unknown"
        limitations = {}

    now = datetime.now(timezone.utc)
    run = SearchRun(
        import_batch_id=import_batch.id if import_batch else None,
        phrase=payload.phrase,
        source_mode=payload.source_mode,
        status="queued",
        current_stage="phrase_input",
        current_progress=0,
        retention_expires_at=now + timedelta(days=settings.run_retention_days),
    )
    db.add(run)
    db.flush()

    ds_record = DataSourceRecord(
        search_run_id=run.id,
        provider_name=provider_name,
        source_mode=payload.source_mode,
        provenance_status=provenance_status,
        extraction_completeness=completeness,
        limitations_disclosed=limitations,
    )
    db.add(ds_record)
    db.commit()
    db.refresh(run)

    worker = getattr(request.app.state, "worker", None)
    if worker is not None:
        worker.wake()

    return SearchRunCreateResponse(
        run_id=run.id,
        phrase=run.phrase,
        source_mode=run.source_mode,
        import_id=run.import_batch_id,
        status=run.status,
        current_stage=run.current_stage,
        current_progress=run.current_progress,
        created_at=run.created_at,
    )


@router.get("", response_model=SearchRunsListResponse)
def list_search_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    total = db.scalar(select(func.count()).select_from(SearchRun)) or 0
    runs = db.scalars(
        select(SearchRun)
        .order_by(SearchRun.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return SearchRunsListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            SearchRunSummaryOut(
                run_id=r.id,
                phrase=r.phrase,
                source_mode=r.source_mode,
                status=r.status,
                current_stage=r.current_stage,
                current_progress=r.current_progress,
                post_count=db.scalar(select(func.count()).select_from(Post).where(Post.search_run_id == r.id)) or 0,
                people_count=db.scalar(select(func.count()).select_from(Person).where(Person.search_run_id == r.id)) or 0,
                created_at=r.created_at,
                completed_at=r.completed_at,
            )
            for r in runs
        ],
    )


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_search_run(run_id: str, db: Session = Depends(get_db)):
    run = db.get(SearchRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "RUN_NOT_FOUND", "message": f"SearchRun '{run_id}' not found"},
        )
    if run.status == "running":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": "RUN_ACTIVE", "message": "Cannot delete a SearchRun while it is running"},
        )
    db.delete(run)
    db.commit()


@router.get("/{run_id}", response_model=SearchRunDetailResponse)
def get_search_run(run_id: str, db: Session = Depends(get_db)):
    run = db.get(SearchRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "RUN_NOT_FOUND", "message": f"SearchRun '{run_id}' not found"},
        )

    ds_record = db.scalars(
        select(DataSourceRecord).where(DataSourceRecord.search_run_id == run.id)
    ).first()

    return SearchRunDetailResponse(
        run_id=run.id,
        phrase=run.phrase,
        source_mode=run.source_mode,
        import_id=run.import_batch_id,
        status=run.status,
        current_stage=run.current_stage,
        current_progress=run.current_progress,
        last_heartbeat_at=run.last_heartbeat_at,
        retry_count=run.retry_count,
        is_retryable=run.is_retryable,
        started_at=run.started_at,
        created_at=run.created_at,
        updated_at=run.updated_at,
        completed_at=run.completed_at,
        failed_stage=run.failed_stage,
        error_code=run.error_code,
        error_message=run.error_message,
        data_source_record=(
            DataSourceRecordOut(
                provider_name=ds_record.provider_name,
                source_mode=ds_record.source_mode,
                provenance_status=ds_record.provenance_status,
                extraction_completeness=ds_record.extraction_completeness,
                limitations_disclosed=ds_record.limitations_disclosed,
                fetched_at=ds_record.fetched_at,
            )
            if ds_record
            else None
        ),
    )


@router.get("/{run_id}/status", response_model=SearchRunStatusResponse)
def get_search_run_status(run_id: str, db: Session = Depends(get_db)):
    run = db.get(SearchRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "RUN_NOT_FOUND", "message": f"SearchRun '{run_id}' not found"},
        )
    return SearchRunStatusResponse(
        run_id=run.id,
        status=run.status,
        current_stage=run.current_stage,
        current_progress=run.current_progress,
        last_heartbeat_at=run.last_heartbeat_at,
        retry_count=run.retry_count,
        is_retryable=run.is_retryable,
        started_at=run.started_at,
        completed_at=run.completed_at,
        failed_stage=run.failed_stage,
        error_code=run.error_code,
        error_message=run.error_message,
    )


@router.post("/{run_id}/retry", response_model=SearchRunRetryResponse, status_code=status.HTTP_202_ACCEPTED)
def retry_search_run(
    run_id: str,
    request: Request,
    payload: SearchRunRetryRequest | None = None,
    db: Session = Depends(get_db),
):
    run = db.get(SearchRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "RUN_NOT_FOUND", "message": f"SearchRun '{run_id}' not found"},
        )

    if run.status not in ("failed", "cancelled"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "RUN_NOT_RETRYABLE_STATE",
                "message": f"Cannot retry SearchRun in state '{run.status}'",
            },
        )

    if run.status == "failed" and not run.is_retryable:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "PERMANENT_FAILURE_NOT_RETRYABLE",
                "message": f"Run failed with permanent error '{run.error_code}' and cannot be retried",
            },
        )

    mode = payload.from_stage if payload else "failed_stage"
    run.status = "queued"
    if mode == "restart":
        run.current_stage = "phrase_input"
        run.current_progress = 0
    run.retry_count += 1
    run.error_code = None
    run.error_message = None
    db.commit()
    db.refresh(run)

    worker = getattr(request.app.state, "worker", None)
    if worker is not None:
        worker.wake()

    return SearchRunRetryResponse(
        run_id=run.id,
        status=run.status,
        current_stage=run.current_stage,
        retry_count=run.retry_count,
    )


@router.get("/{run_id}/posts", response_model=RunPostsResponse)
def get_run_posts(run_id: str, db: Session = Depends(get_db)):
    run = db.get(SearchRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "RUN_NOT_FOUND", "message": f"SearchRun '{run_id}' not found"},
        )

    ds_record = db.scalars(
        select(DataSourceRecord).where(DataSourceRecord.search_run_id == run.id)
    ).first()
    posts = db.scalars(
        select(Post)
        .options(selectinload(Post.commenter_links))
        .where(Post.search_run_id == run.id)
        .order_by(Post.published_at.desc().nullslast())
    ).all()

    return RunPostsResponse(
        run_id=run.id,
        posts=[
            PostOut(
                post_id=p.id,
                canonical_url=p.canonical_url,
                demo_reference=p.demo_reference,
                author_name=p.author_name,
                published_at=p.published_at,
                snippet=p.snippet,
                commenter_count=len(p.commenter_links),
            )
            for p in posts
        ],
        extraction_completeness=ds_record.extraction_completeness if ds_record else "unknown",
    )


@router.get("/{run_id}/people", response_model=RunPeopleResponse)
def get_run_people(run_id: str, db: Session = Depends(get_db)):
    run = db.get(SearchRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "RUN_NOT_FOUND", "message": f"SearchRun '{run_id}' not found"},
        )

    people = db.scalars(
        select(Person)
        .options(selectinload(Person.post_links).selectinload(PostCommenter.post))
        .where(Person.search_run_id == run.id)
        .order_by(Person.full_name.asc())
    ).all()

    return RunPeopleResponse(
        run_id=run.id,
        total=len(people),
        people=[
            PersonWithPostsOut(
                person_id=person.id,
                provider_person_id=person.provider_person_id,
                canonical_profile_url=person.canonical_profile_url,
                demo_reference=person.demo_reference,
                full_name=person.full_name,
                current_role=person.current_role,
                organisation=person.organisation,
                location=person.location,
                headline=person.headline,
                about=person.about,
                experience_summary=person.experience_summary,
                provenance_status=person.provenance_status,
                identity_needs_review=person.identity_needs_review,
                profile_completeness=person.profile_completeness,
                missing_fields=list(person.missing_fields or []),
                conflicting_fields=dict(person.conflicting_fields or {}),
                enriched_at=person.enriched_at,
                engagement_breadth=len(person.post_links),
                linked_posts=[
                    LinkedPostRefOut(
                        post_id=link.post.id,
                        canonical_url=link.post.canonical_url,
                        demo_reference=link.post.demo_reference,
                        commented_at=link.commented_at,
                    )
                    for link in person.post_links
                ],
            )
            for person in people
        ],
    )


@router.post("/{run_id}/analyze", response_model=RankRunResponse)
def analyze_search_run(run_id: str, db: Session = Depends(get_db)):
    """Execute AI analysis & default rubric ranking using the shared analysis service."""
    return rank_search_run(run_id, payload=None, db=db)


@router.post("/{run_id}/rank", response_model=RankRunResponse)
def rank_search_run(
    run_id: str,
    payload: RankRunRequest | None = None,
    db: Session = Depends(get_db),
):
    run = db.get(SearchRun, run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "RUN_NOT_FOUND", "message": f"SearchRun '{run_id}' not found"},
        )
    if run.status not in ("READY_FOR_ANALYSIS", "completed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error_code": "RUN_NOT_READY_FOR_RANKING",
                "message": f"Run in status '{run.status}' is not ready for ranking.",
            },
        )

    weights_dict: dict[str, int] | None = None
    if payload and payload.weights:
        weights_dict = payload.weights.model_dump()
        if sum(weights_dict.values()) != 100:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"error_code": "INVALID_WEIGHTS", "message": "Criterion weights must sum to 100."},
            )

    try:
        emb_backend = None
        cls_backend = None
        if settings.e2e_test_ai_doubles:
            import numpy as np
            from app.ml.qwen_classifier import ExtractedCriterionOutput, LLMClassificationResponse

            class _E2ETestEmb:
                model_id = "e2e-test-minilm-double"
                model_version = "test"
                vector_dim = 4

                def encode(self, texts: list[str]) -> np.ndarray:
                    vecs = []
                    for t in texts:
                        tl = t.lower()
                        v = np.array([
                            1.0 if ("principal" in tl or "trustee" in tl or "school" in tl) else 0.1,
                            1.0 if ("consultant" in tl or "advis" in tl) else 0.1,
                            1.0 if ("founder" in tl or "director" in tl) else 0.1,
                            1.0 if ("k12" in tl or "edtech" in tl or "b2b" in tl) else 0.1,
                        ], dtype=np.float32)
                        vecs.append(v / (np.linalg.norm(v) or 1.0))
                    return np.vstack(vecs)

            class _E2ETestLLM:
                model_name = "e2e-test-qwen3-double"

                def classify(self, profile_fields: dict[str, str | None]) -> LLMClassificationResponse:
                    role = profile_fields.get("current_role") or ""
                    headline = profile_fields.get("headline") or ""
                    criteria = []
                    if "Principal" in headline or "Trustee" in role:
                        txt = "Former Principal" if "Principal" in headline else role
                        fld = "headline" if "Principal" in headline else "current_role"
                        criteria.append(ExtractedCriterionOutput(
                            criterion_key="leadership",
                            detection_status="SUPPORTED",
                            suggested_rating=4,
                            supporting_claim=txt,
                            source_field=fld,
                            supporting_text=txt,
                        ))
                    if "Consultant" in role:
                        criteria.append(ExtractedCriterionOutput(
                            criterion_key="consulting",
                            detection_status="SUPPORTED",
                            suggested_rating=4,
                            supporting_claim="Independent K12 School Consultant",
                            source_field="current_role",
                            supporting_text=role,
                        ))
                    if "Co-Founder" in role or "Founder" in headline:
                        txt = role if "Founder" in role else "EdTech Founder"
                        fld = "current_role" if "Founder" in role else "headline"
                        criteria.append(ExtractedCriterionOutput(
                            criterion_key="entrepreneurship",
                            detection_status="SUPPORTED",
                            suggested_rating=4,
                            supporting_claim="Education Entrepreneur",
                            source_field=fld,
                            supporting_text=txt,
                        ))
                    return LLMClassificationResponse(criteria=criteria)

            emb_backend = _E2ETestEmb()
            cls_backend = _E2ETestLLM()

        rv = run_analysis_and_ranking(
            db,
            run=run,
            weights=weights_dict,
            embedding_backend=emb_backend,
            classifier_backend=cls_backend,
        )
    except EmbeddingModelUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error_code": "EMBEDDING_MODEL_UNAVAILABLE", "message": str(exc)},
        ) from exc

    return RankRunResponse(
        ranking_version_id=rv.id,
        version_tag=rv.version_tag,
        run_status=run.status,
    )


@router.get("/{run_id}/results", response_model=RunResultsResponse)
def get_run_results(
    run_id: str,
    assessment_status: str | None = Query(default=None),
    confidence: str | None = Query(default=None),
    min_score: float | None = Query(default=None, ge=0.0, le=100.0),
    persona_indicator: str | None = Query(default=None),
    include_provisional: bool = Query(default=True),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    run_detail = get_search_run(run_id, db)
    rv = db.scalars(
        select(RankingVersion)
        .where(RankingVersion.search_run_id == run_id)
        .order_by(RankingVersion.created_at.desc())
    ).first()
    if not rv:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": "RUN_NOT_RANKED", "message": "SearchRun has not been analyzed/ranked yet."},
        )

    posts_resp = get_run_posts(run_id, db)
    people_resp = get_run_people(run_id, db)
    people_by_id = {p.person_id: p for p in people_resp.people}

    analyses = db.scalars(
        select(ProfileAnalysis)
        .options(selectinload(ProfileAnalysis.evidence_claims))
        .where(ProfileAnalysis.ranking_version_id == rv.id)
    ).all()

    supported: list[RankedPersonOut] = []
    provisional: list[RankedPersonOut] = []
    insufficient: list[RankedPersonOut] = []

    for pa in analyses:
        person_out = people_by_id.get(pa.person_id)
        if not person_out:
            continue
        if assessment_status and pa.assessment_status != assessment_status:
            continue
        if confidence and pa.operational_confidence != confidence:
            continue
        if not include_provisional and pa.is_provisional:
            continue
        if min_score is not None and (pa.relevance_score is None or pa.relevance_score < min_score):
            continue
        if persona_indicator:
            verified_keys = {ec.criterion_key for ec in pa.evidence_claims if ec.validation_status == "VERIFIED"}
            if persona_indicator not in verified_keys:
                continue
        item = RankedPersonOut(
            person=person_out,
            relevance_score=pa.relevance_score,
            evidence_coverage=pa.evidence_coverage,
            assessment_status=pa.assessment_status,
            is_provisional=pa.is_provisional,
            operational_confidence=pa.operational_confidence,
            validated_evidence_ratio=pa.validated_evidence_ratio,
            analysis_mode=pa.analysis_mode,
            explanation=pa.explanation,
            criterion_assessments=dict(pa.criterion_assessments or {}),
            evidence_claims=[
                EvidenceClaimOut(
                    claim_id=ec.id,
                    criterion_key=ec.criterion_key,
                    claim=ec.claim,
                    source_record_id=ec.source_record_id,
                    source_field=ec.source_field,
                    supporting_text=ec.supporting_text,
                    validation_status=ec.validation_status,
                    claim_trust_level=ec.claim_trust_level,
                    provenance_status=ec.provenance_status,
                    requires_review=ec.requires_review,
                )
                for ec in pa.evidence_claims
            ],
        )
        if pa.assessment_status == "INSUFFICIENT_EVIDENCE":
            insufficient.append(item)
        elif pa.is_provisional:
            provisional.append(item)
        else:
            supported.append(item)

    supported.sort(key=lambda x: x.relevance_score or -1.0, reverse=True)
    provisional.sort(key=lambda x: x.relevance_score or -1.0, reverse=True)

    supported = supported[offset : offset + limit]
    provisional = provisional[offset : offset + limit]
    insufficient = insufficient[offset : offset + limit]

    return RunResultsResponse(
        run=run_detail,
        posts=posts_resp.posts,
        ranking_version=RankingVersionOut(
            ranking_version_id=rv.id,
            version_tag=rv.version_tag,
            rubric_version=rv.rubric_version,
            persona_reference_version=rv.persona_reference_version,
            embedding_model_id=rv.embedding_model_id,
            preprocessing_version=rv.preprocessing_version,
            llm_model=rv.llm_model,
            weights_config=dict(rv.weights_config),
            semantic_thresholds=list(rv.semantic_thresholds),
        ),
        supported_people=supported,
        provisional_people=provisional,
        insufficient_people=insufficient,
    )

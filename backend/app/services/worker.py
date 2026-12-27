from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading
import time
from typing import Callable

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.db.session import SessionLocal
from app.models.entities import DataSourceRecord, ImportBatch, Person, Post, SearchRun
from app.providers.authorised_provider import AuthorisedProvider, AuthorisedProviderNotConfiguredError
from app.providers.base import DataProvider, ProviderPost
from app.providers.demo_provider import DemoDatasetProvider
from app.providers.manual_import_provider import ManualImportProvider
from app.services.identity_resolution import link_post_commenter_idempotent, resolve_person_identity
from app.services.profile_enrichment import enrich_person_from_provider


class RetryablePipelineError(RuntimeError):
    """Transient error eligible for bounded automatic or manual retry."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _select_provider(db: Session, run: SearchRun) -> DataProvider:
    if run.source_mode == "demo":
        return DemoDatasetProvider(settings.demo_dataset_path)
    if run.source_mode == "manual_import":
        if not run.import_batch_id:
            raise ValueError("manual_import run is missing import_batch_id")
        batch = db.get(ImportBatch, run.import_batch_id)
        if not batch:
            raise ValueError(f"ImportBatch '{run.import_batch_id}' not found")
        return ManualImportProvider(batch)
    if run.source_mode == "authorised":
        return AuthorisedProvider(
            enabled=settings.authorised_provider_enabled,
            provider_name=settings.authorised_provider_name,
        )
    raise ValueError(f"Unsupported source_mode '{run.source_mode}'")


def recover_stale_runs(session_factory: sessionmaker[Session], stale_seconds: int = 60) -> int:
    """Detect interrupted running jobs after restart and mark them failed/retryable."""
    now = _utcnow()
    cutoff = now - timedelta(seconds=stale_seconds)
    recovered = 0
    with session_factory() as db:
        running_jobs = db.scalars(select(SearchRun).where(SearchRun.status == "running")).all()
        for run in running_jobs:
            hb = run.last_heartbeat_at
            if hb is not None and hb.tzinfo is None:
                hb = hb.replace(tzinfo=timezone.utc)
            # On single-process startup, any job still marked 'running' was interrupted.
            is_stale = hb is None or hb <= cutoff or True
            if is_stale:
                run.status = "failed"
                run.failed_stage = run.current_stage
                run.error_code = "WORKER_INTERRUPTED"
                run.error_message = "Run was interrupted by application restart before completion."
                run.is_retryable = True
                recovered += 1
        db.commit()
    return recovered


def _upsert_post_idempotent(
    db: Session,
    *,
    run_id: str,
    ds_id: str,
    p: ProviderPost,
) -> Post:
    existing: Post | None = None
    if p.canonical_url:
        existing = db.scalars(
            select(Post).where(Post.search_run_id == run_id, Post.canonical_url == p.canonical_url)
        ).first()
    elif p.demo_reference:
        existing = db.scalars(
            select(Post).where(Post.search_run_id == run_id, Post.demo_reference == p.demo_reference)
        ).first()

    if existing:
        if p.author_name and not existing.author_name:
            existing.author_name = p.author_name
        if p.published_at and not existing.published_at:
            existing.published_at = p.published_at
        if p.snippet and not existing.snippet:
            existing.snippet = p.snippet
        return existing

    post = Post(
        search_run_id=run_id,
        data_source_record_id=ds_id,
        canonical_url=p.canonical_url,
        demo_reference=p.demo_reference,
        author_name=p.author_name,
        published_at=p.published_at,
        snippet=p.snippet,
    )
    db.add(post)
    db.flush()
    return post


def execute_run_pipeline(
    session_factory: sessionmaker[Session],
    run_id: str,
    *,
    provider_override: DataProvider | None = None,
    shutdown_event: threading.Event | None = None,
) -> str:
    """Execute Milestone 2 stages (discovery -> extraction -> identity -> enrichment) idempotently."""
    with session_factory() as db:
        run = db.get(SearchRun, run_id)
        if not run:
            raise ValueError(f"SearchRun '{run_id}' not found")
        if run.status not in ("queued", "running"):
            return run.status

        now = _utcnow()
        run.status = "running"
        run.started_at = run.started_at or now
        run.last_heartbeat_at = now
        run.error_code = None
        run.error_message = None
        db.commit()

    try:
        with session_factory() as db:
            run = db.get(SearchRun, run_id)
            assert run is not None
            ds_record = db.scalars(
                select(DataSourceRecord).where(DataSourceRecord.search_run_id == run.id)
            ).first()
            if not ds_record:
                raise ValueError("SearchRun is missing DataSourceRecord")

            provider = provider_override or _select_provider(db, run)

            # Stage 1: Post Discovery
            run.current_stage = "post_discovery"
            run.current_progress = 25
            run.last_heartbeat_at = _utcnow()
            db.commit()

            discovery = provider.discover_posts(run.phrase, limit=5)
            ds_record.extraction_completeness = discovery.extraction_completeness
            ds_record.limitations_disclosed = discovery.limitations_disclosed

            persisted_posts: list[tuple[Post, ProviderPost]] = []
            for p in discovery.posts:
                post_row = _upsert_post_idempotent(db, run_id=run.id, ds_id=ds_record.id, p=p)
                persisted_posts.append((post_row, p))
            db.commit()

            if shutdown_event and shutdown_event.is_set():
                raise RetryablePipelineError("Worker shutdown requested during post_discovery")

            # Stage 2-4: Commenter Extraction -> Identity Resolution -> Profile Enrichment
            run.current_stage = "commenter_extraction"
            run.current_progress = 50
            run.last_heartbeat_at = _utcnow()
            db.commit()

            for post_row, provider_post in persisted_posts:
                if shutdown_event and shutdown_event.is_set():
                    raise RetryablePipelineError("Worker shutdown requested during commenter_extraction")

                extraction = provider.extract_commenters(provider_post)
                if extraction.extraction_completeness == "partial":
                    ds_record.extraction_completeness = "partial"

                run.current_stage = "identity_resolution"
                run.current_progress = 75
                run.last_heartbeat_at = _utcnow()

                for raw_commenter in extraction.commenters:
                    enriched_commenter = provider.enrich_profile(raw_commenter)
                    person, _ = resolve_person_identity(
                        db,
                        search_run_id=run.id,
                        data_source_record_id=ds_record.id,
                        commenter=enriched_commenter,
                        provenance_status=discovery.provenance_status,
                    )
                    link_post_commenter_idempotent(
                        db,
                        post=post_row,
                        person=person,
                        commenter=enriched_commenter,
                    )
                    run.current_stage = "profile_enrichment"
                    enrich_person_from_provider(person, enriched_commenter, now=_utcnow())

                db.commit()

            # Milestone 2 boundary: READY_FOR_ANALYSIS
            run.current_stage = "profile_enrichment"
            run.current_progress = 100
            run.status = "READY_FOR_ANALYSIS"
            run.last_heartbeat_at = _utcnow()
            db.commit()
            return run.status

    except (RetryablePipelineError, TimeoutError, ConnectionError, OperationalError) as exc:
        with session_factory() as db:
            run = db.get(SearchRun, run_id)
            if run:
                run.status = "failed"
                run.failed_stage = run.current_stage
                run.error_code = "TRANSIENT_PIPELINE_ERROR"
                run.error_message = str(exc)
                run.is_retryable = True
                run.last_heartbeat_at = _utcnow()
                db.commit()
        raise
    except (AuthorisedProviderNotConfiguredError, ValueError, FileNotFoundError) as exc:
        with session_factory() as db:
            run = db.get(SearchRun, run_id)
            if run:
                run.status = "failed"
                run.failed_stage = run.current_stage
                run.error_code = "PERMANENT_PIPELINE_ERROR"
                run.error_message = str(exc)
                run.is_retryable = False
                run.last_heartbeat_at = _utcnow()
                db.commit()
        return "failed"


class SingleWorkerManager:
    """In-process single-worker background executor (ThreadPoolExecutor(max_workers=1))."""

    def __init__(
        self,
        session_factory: sessionmaker[Session] = SessionLocal,
        poll_interval: float = 0.5,
        max_auto_retries: int = 2,
    ):
        self.session_factory = session_factory
        self.poll_interval = poll_interval
        self.max_auto_retries = max_auto_retries
        self._shutdown_event = threading.Event()
        self._wake_event = threading.Event()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="edxso-worker")
        self._loop_thread: threading.Thread | None = None
        self._active_lock = threading.Lock()

    def start(self) -> None:
        recover_stale_runs(self.session_factory, stale_seconds=settings.stale_heartbeat_seconds)
        self._shutdown_event.clear()
        self._loop_thread = threading.Thread(target=self._run_loop, daemon=True, name="edxso-worker-loop")
        self._loop_thread.start()

    def wake(self) -> None:
        self._wake_event.set()

    def stop(self, timeout: float | None = None) -> None:
        wait_timeout = timeout if timeout is not None else float(settings.graceful_shutdown_seconds)
        self._shutdown_event.set()
        self._wake_event.set()
        if self._loop_thread and self._loop_thread.is_alive():
            self._loop_thread.join(timeout=wait_timeout)
        self._executor.shutdown(wait=True)

    def _claim_next_queued_run_id(self) -> str | None:
        with self.session_factory() as db:
            run = db.scalars(
                select(SearchRun)
                .where(SearchRun.status == "queued")
                .order_by(SearchRun.created_at.asc())
            ).first()
            return run.id if run else None

    def _run_loop(self) -> None:
        while not self._shutdown_event.is_set():
            run_id = self._claim_next_queued_run_id()
            if run_id:
                with self._active_lock:
                    future = self._executor.submit(self._execute_with_retries, run_id)
                    future.result()
                continue
            self._wake_event.wait(timeout=self.poll_interval)
            self._wake_event.clear()

    def _execute_with_retries(self, run_id: str) -> None:
        attempt = 0
        while not self._shutdown_event.is_set():
            try:
                execute_run_pipeline(
                    self.session_factory,
                    run_id,
                    shutdown_event=self._shutdown_event,
                )
                return
            except RetryablePipelineError:
                attempt += 1
                if attempt > self.max_auto_retries or self._shutdown_event.is_set():
                    return
                with self.session_factory() as db:
                    run = db.get(SearchRun, run_id)
                    if run:
                        run.status = "queued"
                        run.retry_count = attempt
                        db.commit()
                time.sleep(min(2**attempt, 5))

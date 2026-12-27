from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.entities import CommentEvent, ImportBatch, SearchRun


def purge_expired_records(session_factory: sessionmaker[Session], *, now: datetime | None = None) -> dict[str, int]:
    """Delete expired CommentEvent, SearchRun, and unreferenced ImportBatch rows per retention TTLs."""
    cutoff = now or datetime.now(timezone.utc)
    deleted_events = 0
    deleted_runs = 0
    deleted_imports = 0

    with session_factory() as db:
        expired_events = db.scalars(
            select(CommentEvent).where(CommentEvent.retention_expires_at < cutoff)
        ).all()
        for ev in expired_events:
            db.delete(ev)
            deleted_events += 1

        expired_runs = db.scalars(
            select(SearchRun).where(
                SearchRun.retention_expires_at.is_not(None),
                SearchRun.retention_expires_at < cutoff,
                SearchRun.status != "running",
            )
        ).all()
        for run in expired_runs:
            db.delete(run)
            deleted_runs += 1
        db.flush()

        expired_imports = db.scalars(
            select(ImportBatch).where(
                ImportBatch.retention_expires_at.is_not(None),
                ImportBatch.retention_expires_at < cutoff,
            )
        ).all()
        for batch in expired_imports:
            in_use = db.scalars(
                select(SearchRun.id).where(SearchRun.import_batch_id == batch.id)
            ).first()
            if not in_use:
                db.delete(batch)
                deleted_imports += 1

        db.commit()

    return {
        "comment_events": deleted_events,
        "search_runs": deleted_runs,
        "import_batches": deleted_imports,
    }

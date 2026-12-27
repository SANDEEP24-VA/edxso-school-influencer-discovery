import json
import re

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.exports.csv_exporter import iter_csv_export
from app.exports.json_exporter import build_json_export

router = APIRouter(prefix="/runs", tags=["exports"])

_SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9_-]")


def _safe_filename(run_id: str, ext: str) -> str:
    cleaned = _SAFE_ID_RE.sub("", run_id)[:16] or "run"
    return f"edxso_run_{cleaned}.{ext}"


@router.get("/{run_id}/export/csv")
def export_run_csv(run_id: str, db: Session = Depends(get_db)):
    try:
        iterator = iter_csv_export(db, run_id)
        # Prime first chunk (header) so 404/409 errors raise before streaming starts
        first_chunk = next(iterator)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "RUN_NOT_FOUND", "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": "RUN_NOT_RANKED", "message": str(exc)},
        ) from exc

    def _stream():
        yield first_chunk
        yield from iterator

    filename = _safe_filename(run_id, "csv")
    return StreamingResponse(
        _stream(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{run_id}/export/json")
def export_run_json(run_id: str, db: Session = Depends(get_db)):
    try:
        doc = build_json_export(db, run_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error_code": "RUN_NOT_FOUND", "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error_code": "RUN_NOT_RANKED", "message": str(exc)},
        ) from exc

    payload_bytes = json.dumps(doc.model_dump(mode="json"), ensure_ascii=False, indent=2).encode("utf-8")
    filename = _safe_filename(run_id, "json")
    return StreamingResponse(
        iter([payload_bytes]),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

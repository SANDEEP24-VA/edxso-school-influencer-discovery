from fastapi import APIRouter

from app.services.diagnostics import SystemDiagnosticsResponse, collect_system_diagnostics

router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])


@router.get("", response_model=SystemDiagnosticsResponse)
def get_diagnostics():
    return collect_system_diagnostics()

import importlib.util
import sys

import httpx
from pydantic import BaseModel
from sqlalchemy import text

from app.config import settings
from app.db.init_db import init_db
from app.db.session import SessionLocal


class DiagnosticCheck(BaseModel):
    component: str
    status: str  # AVAILABLE | MISSING | UNAVAILABLE | DISABLED | NOT_CONFIGURED
    details: str


class SystemDiagnosticsResponse(BaseModel):
    api_status: str
    checks: list[DiagnosticCheck]
    e2e_test_doubles_active: bool


def collect_system_diagnostics() -> SystemDiagnosticsResponse:
    checks: list[DiagnosticCheck] = [
        DiagnosticCheck(component="Python Runtime", status="AVAILABLE", details=f"Python {sys.version.split()[0]}"),
        DiagnosticCheck(component="API Server", status="AVAILABLE", details=settings.app_name),
    ]

    try:
        init_db()
        with SessionLocal() as db:
            mode = db.execute(text("PRAGMA journal_mode;")).scalar()
        checks.append(DiagnosticCheck(component="SQLite Database", status="AVAILABLE", details=f"journal_mode={mode}"))
    except Exception as exc:
        checks.append(DiagnosticCheck(component="SQLite Database", status="UNAVAILABLE", details=str(exc)))

    has_st = bool(importlib.util.find_spec("sentence_transformers"))
    checks.append(
        DiagnosticCheck(
            component="Sentence Transformers",
            status="AVAILABLE" if has_st else "MISSING",
            details=settings.embedding_model_id if has_st else "Not installed (pip install sentence-transformers)",
        )
    )
    checks.append(
        DiagnosticCheck(
            component="Embedding Model",
            status="AVAILABLE" if has_st else "UNAVAILABLE",
            details=settings.embedding_model_id if has_st else "Cannot load without sentence-transformers",
        )
    )

    ollama_status = "UNAVAILABLE"
    ollama_detail = f"Unreachable at {settings.ollama_base_url}"
    model_status = "UNAVAILABLE"
    model_detail = f"Configured model: {settings.llm_model}"
    try:
        with httpx.Client(timeout=1.5) as client:
            r = client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")
            if r.status_code == 200:
                ollama_status = "AVAILABLE"
                ollama_detail = f"Connected at {settings.ollama_base_url}"
                models = [m.get("name", "") for m in r.json().get("models", [])]
                if any(settings.llm_model in m for m in models):
                    model_status = "AVAILABLE"
                    model_detail = f"Model '{settings.llm_model}' pulled and ready"
                else:
                    model_status = "MISSING"
                    model_detail = f"Model '{settings.llm_model}' not pulled (ollama pull {settings.llm_model})"
    except Exception:
        pass

    checks.append(DiagnosticCheck(component="Ollama Service", status=ollama_status, details=ollama_detail))
    checks.append(DiagnosticCheck(component="Configured LLM Model", status=model_status, details=model_detail))
    checks.append(
        DiagnosticCheck(
            component="Authorised Provider",
            status="AVAILABLE" if settings.authorised_provider_enabled else "DISABLED",
            details=settings.authorised_provider_name or "Not configured; Manual Import & Demo modes active",
        )
    )

    return SystemDiagnosticsResponse(
        api_status="AVAILABLE",
        checks=checks,
        e2e_test_doubles_active=settings.e2e_test_ai_doubles,
    )

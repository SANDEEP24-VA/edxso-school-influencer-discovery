from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.diagnostics import router as diagnostics_router
from app.api.routes.exports import router as exports_router
from app.api.routes.imports import router as imports_router
from app.api.routes.runs import router as runs_router
from app.config import settings
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.services.governance import purge_expired_records
from app.services.worker import SingleWorkerManager


logger = logging.getLogger("edxso.api")


def create_app(*, start_worker: bool = True) -> FastAPI:
    worker = SingleWorkerManager(session_factory=SessionLocal) if start_worker else None

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        init_db()
        purge_expired_records(SessionLocal)
        if worker is not None:
            worker.start()
            app_instance.state.worker = worker
        try:
            yield
        finally:
            if worker is not None:
                worker.stop()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.worker = worker
    app.include_router(imports_router, prefix=settings.api_prefix)
    app.include_router(runs_router, prefix=settings.api_prefix)
    app.include_router(exports_router, prefix=settings.api_prefix)
    app.include_router(diagnostics_router, prefix=settings.api_prefix)

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={
                "detail": {
                    "error_code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected internal error occurred.",
                }
            },
        )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()

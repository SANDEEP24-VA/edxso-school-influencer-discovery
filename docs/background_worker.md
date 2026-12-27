# Single-Worker Background Pipeline (`backend/app/services/worker.py`)

## Architecture
- **Process Model:** Single ASGI process (`uvicorn --workers 1`) using `ThreadPoolExecutor(max_workers=1)`, SQLite WAL mode, and synchronous SQLAlchemy `SessionLocal`.
- **Deployment Limitation:** In-process execution is designed for single-node local MVP deployment and does not scale horizontally across multiple worker processes.

## Job Lifecycle & Recovery
- **States:** `queued` → `running` → `READY_FOR_ANALYSIS` (Milestone 2 completion boundary) or `failed`.
- **Stages:** `phrase_input` → `post_discovery` (25%) → `commenter_extraction` (50%) → `identity_resolution` (75%) → `profile_enrichment` (100%).
- **Heartbeats & Restart Recovery:** `last_heartbeat_at` is updated on every stage transition. On startup, `recover_stale_runs` transitions any interrupted `running` jobs to `failed` with `error_code="WORKER_INTERRUPTED"` and `is_retryable=True`.
- **Retries:** Transient errors (`RetryablePipelineError`, `TimeoutError`, `ConnectionError`, `OperationalError`) auto-retry up to 2 times and allow manual `POST /api/v1/runs/{run_id}/retry`. Permanent errors (`AuthorisedProviderNotConfiguredError`, `ValueError`, `FileNotFoundError`) set `is_retryable=False` and reject retries with `409 Conflict`.
- **Idempotency:** Posts are upserted by `(search_run_id, canonical_url)` / `(search_run_id, demo_reference)`; people are resolved deterministically; `PostCommenter` links are checked before insert.
- **Graceful Shutdown:** Lifespan `stop()` sets `shutdown_event` and waits up to `15s` for the active unit of work to finish cleanly.

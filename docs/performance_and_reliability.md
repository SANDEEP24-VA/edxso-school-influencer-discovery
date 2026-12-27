# Performance and Reliability Assessment

## 1. Measured Local Timings (5-Post `"K12 B2B Sales"` Demo Dataset)
Measured in-process via FastAPI `TestClient` + SQLite (`selectinload` eager loading, zero N+1 on `/results` and `/people`):
- `POST /api/v1/runs`: `47.42 ms`
- Milestone 2 pipeline (discovery, extraction, dedup, enrichment): `33.04 ms`
- Milestone 3 ranking (using deterministic test doubles): `9.17 ms`
- `GET /api/v1/runs/{id}/results`: `15.12 ms`
- `GET /api/v1/runs/{id}/export/csv`: `12.46 ms`
- `GET /api/v1/runs/{id}/export/json`: `9.65 ms`

*Note:* Live `all-MiniLM-L6-v2` and `qwen3:4b` inference was not measured locally because those runtime dependencies are not installed/running; real LLM inference typically adds 1–5s per profile depending on CPU/GPU hardware.

## 2. Reliability Controls
- **SQLite Concurrency:** `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`, `PRAGMA foreign_keys=ON`, single-worker `ThreadPoolExecutor(max_workers=1)`.
- **Recovery:** Startup `recover_stale_runs` flags interrupted `running` jobs as `WORKER_INTERRUPTED` (`is_retryable=True`); `15s` graceful shutdown.

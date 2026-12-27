# REST API Reference (`/api/v1`)

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

## Imports
- `POST /api/v1/imports` — Upload `.csv`/`.json` (max 5 MB) with provenance form fields (`original_source`, `authorization_basis`, `permitted_use`, `retrieval_date`). Returns `201`.
- `GET /api/v1/imports/{import_id}` — Retrieve import metadata (`200` / `404`).
- `DELETE /api/v1/imports/{import_id}?cascade=false` — Delete import (`204` / `409` if in use).

## Search Runs & Lifecycle
- `POST /api/v1/runs` — Create run (`phrase` 1..200 chars, `source_mode`: `demo | manual_import | authorised`, optional `import_id`). Returns `202`.
- `GET /api/v1/runs?limit=20&offset=0` — Paginated list of runs (`200`).
- `GET /api/v1/runs/{run_id}` — Full run detail & `DataSourceRecord` disclosure (`200` / `404`).
- `GET /api/v1/runs/{run_id}/status` — Worker state, stage, progress, heartbeat, and error info (`200` / `404`).
- `POST /api/v1/runs/{run_id}/retry` — Retry eligible failed/cancelled run (`202` / `409`).
- `DELETE /api/v1/runs/{run_id}` — Cascading delete of run and all child records (`204` / `409` if `running`).

## Discovery, Analysis, Ranking & Exports
- `GET /api/v1/runs/{run_id}/posts` — Discovered posts & completeness (`200`).
- `GET /api/v1/runs/{run_id}/people` — Deduplicated people with linked posts & engagement breadth (`200`).
- `POST /api/v1/runs/{run_id}/analyze` — Run AI analysis & default rubric ranking (`200` / `409` / `503`).
- `POST /api/v1/runs/{run_id}/rank` — Run ranking with optional custom weights summing to 100 (`200` / `409` / `422` / `503`).
- `GET /api/v1/runs/{run_id}/results` — Partitioned `supported_people`, `provisional_people`, `insufficient_people` with filters (`assessment_status`, `confidence`, `min_score`, `persona_indicator`, `include_provisional`, `limit`, `offset`).
- `GET /api/v1/runs/{run_id}/export/csv` — Zero-disk streaming formula-safe CSV (`200` / `409`).
- `GET /api/v1/runs/{run_id}/export/json` — Zero-disk streaming schema v2.2 JSON (`200` / `409`).

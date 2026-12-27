# Deployment Guide

## 1. Recommended Deployment Mode for Assignment Submission
Because no authorised live LinkedIn API is provisioned and local AI inference (`Ollama`) is designed for privacy-preserving local execution, **reproducible local execution** is the recommended submission mode.

## 2. Local Production-Style Startup
```powershell
# 1. Configure environment
copy .env.example .env

# 2. Initialize SQLite database & start backend (single ASGI worker required)
cd backend
python -c "from app.db.init_db import init_db; init_db()"
uvicorn app.main:app --workers 1 --host 127.0.0.1 --port 8000

# 3. Build & preview frontend (in a second terminal)
cd frontend
npm install
npm run build
npm run preview -- --host 127.0.0.1 --port 5173
```

## 3. Health & Recovery
- Health endpoint: `GET /health` → `{"status": "ok"}`
- Runtime diagnostics: `GET /api/v1/diagnostics` or `python -m app.cli doctor`
- **Production Hosting Note:** If deployed to a single-node VM (e.g., Docker Compose with Nginx + Uvicorn `--workers 1` + Ollama sidecar), keep `EDXSO_E2E_TEST_AI_DOUBLES=false` and restrict CORS origins to the production domain.

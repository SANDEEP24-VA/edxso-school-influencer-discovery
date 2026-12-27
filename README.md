# EDXSO School Influencer Discovery Tool

An AI-powered B2B prospect intelligence application that identifies relevant professionals in the K12 school education ecosystem from a search phrase (demonstrated with `"K12 B2B Sales"`).

## 1. Problem & How It Works
Manual discovery of K12 school-ecosystem decision-makers (principals, trustees, directors, multi-school consultants, education entrepreneurs) is slow. Starting from a search phrase, the tool executes six stages:
1. **Phrase Input** (UI & CLI, 1–200 chars trimmed)
2. **Post Discovery** (up to 5 recent qualifying posts)
3. **Commenter Extraction** (+ **Identity Resolution** via `UNIQUE(post_id, person_id)` & **Profile Enrichment** without fabrication)
4. **AI Analysis** (Field-aware `all-MiniLM-L6-v2` embeddings + local `Ollama` `qwen3:4b-instruct-2507-q4_K_M` classification + substring/adversarial evidence validation)
5. **Explainable Ranking** (6-criterion 0–5 rubric: Leadership 25%, Consulting 25%, Decision-Maker Relationships 15%, Entrepreneurship 15%, K12 Commercial 10%, Semantic Relevance 10%; `NOT_ASSESSABLE` vs `SCORE_ZERO`; `NULL` when $A=\emptyset$; categorical Operational Confidence `N/A`/`LOW`/`MODERATE`/`HIGH`)
6. **Results & Export** (Partitioned dashboard + formula-safe CSV & schema `2.2` JSON exports)

## 2. Installation & Setup
- **Prerequisites:** Python `3.11+` (verified on `3.14.4` in `backend\.venv-ai`), Node.js `20+`, and optional local [Ollama](https://ollama.com) for live LLM inference.
- **Backend:**
  ```powershell
  copy .env.example backend\.env
  python -m venv backend\.venv-ai
  backend\.venv-ai\Scripts\python.exe -m pip install -e backend[ml] --extra-index-url https://download.pytorch.org/whl/cpu
  ```
- **Local LLM (Optional for live AI):**
  ```powershell
  ollama serve
  ollama pull qwen3:4b-instruct-2507-q4_K_M
  ```
- **Frontend:**
  ```powershell
  cd frontend
  npm install
  ```

## 3. Running the Application
- **Backend (`uvicorn --workers 1` required for single-worker SQLite WAL):**
  ```powershell
  cd backend
  .\.venv-ai\Scripts\python.exe -m uvicorn app.main:app --workers 1 --host 127.0.0.1 --port 8000
  ```
  API Docs: `http://127.0.0.1:8000/docs`
- **Frontend:**
  ```powershell
  cd frontend
  npm run dev
  ```
  UI URL: `http://127.0.0.1:5173`
- **CLI:**
  ```powershell
  cd backend
  .\.venv-ai\Scripts\python.exe -m app.cli doctor
  .\.venv-ai\Scripts\python.exe -m app.cli run --phrase "K12 B2B Sales" --source-mode demo
  ```

## 4. Using Demo & Manual-Import Modes
- **Demo Mode (`SYNTHETIC`):** Built-in 5-post `"K12 B2B Sales"` dataset using reserved `demo://` references (zero real LinkedIn URLs; operational confidence `N/A`).
- **Manual Import Mode (`USER_ATTESTED`):** Upload lawfully exported CSV/JSON via **Data Imports** (`POST /api/v1/imports`) with provenance metadata (`original_source`, `authorization_basis`, `permitted_use`). Claims are `SOURCE_GROUNDED`, not independently verified.

## 5. Running Tests
```powershell
# Backend unit & integration tests
cd backend
.\.venv-ai\Scripts\python.exe -m pytest -v

# Real MiniLM + Ollama Qwen3 integration tests
$env:EDXSO_RUN_REAL_AI_TESTS="1"
.\.venv-ai\Scripts\python.exe -m pytest tests/integration/test_real_ai_runtime.py -v

# Frontend build & Playwright E2E
cd frontend
npm run build
npx playwright test --reporter=list
```

## 6. Known Limitations
- **No Live LinkedIn Scraping:** Official LinkedIn APIs do not provide unrestricted phrase-based discovery or third-party comment retrieval (`LIVE AUTOMATED DISCOVERY: NO-GO`).
- **Local Single-User Boundary:** Designed for local `127.0.0.1` execution; public deployment requires reverse-proxy auth, TLS, and rate limiting.
- **Evaluation Dataset:** `data/eval/` awaits curated human-labelled real-world profiles before reporting real-world benchmark accuracy.

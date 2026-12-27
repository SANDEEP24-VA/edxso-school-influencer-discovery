# Final Test Report

## 1. Backend Unit & Integration Suite (Pytest)
- **Command:** `cd backend; python -m pytest -v`
- **Result:** **75 passed, 0 failed** (7.45s)
- **Breakdown:**
  - Unit tests (`tests/unit/`): Database schema/FKs, URL/SSRF validation, Identity Resolution, Profile Enrichment, Field-Aware Embeddings (test backend), Qwen3 Schema & Prompt-Injection (mocked HTTP), Evidence Validation, Sufficiency/Ranking/Confidence, Evaluation Metrics, and CSV Formula-Injection (7 vectors + JSON 2.2 schema).
  - Integration tests (`tests/integration/`): Imports API, Runs API, Single-Worker Lifecycle & Recovery, Analysis/Ranking API (deterministic test doubles), and CLI End-to-End.

## 2. Frontend Production Build
- **Command:** `cd frontend; npm run build`
- **Result:** **Passed** (`tsc -b && vite build`, 3.23s).

## 3. Browser End-to-End Suite (Playwright)
- **Command:** `cd frontend; npx playwright test --reporter=list`
- **Configuration:** Isolated `EDXSO_E2E_TEST_AI_DOUBLES=true`, `EDXSO_DATABASE_URL=sqlite:///./e2e_test.db`.
- **Result:** **2 passed, 0 failed** (13.9s, `0` console errors) — covers full `"K12 B2B Sales"` demo workflow, 5 posts, ranked groups (`NULL` handling), detail drawer, CSV/JSON downloads, diagnostics, history deletion, mobile (`390x844`), and manual import validation.

## 4. Real AI Runtime Verification
- **Status:** **BLOCKED** (not executed) — `torch` and `sentence-transformers` are not installed on Python `3.14.4`, and `Ollama` is not running locally. See [docs/real_ai_runtime_verification.md](real_ai_runtime_verification.md).

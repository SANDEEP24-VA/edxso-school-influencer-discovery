# Dependency Security Audit Report

**Date:** 2026-12-26  
**Scope:** Frontend (`frontend/package.json`, `frontend/package-lock.json`) and Backend + AI Runtime (`backend/pyproject.toml`, `backend/.venv-ai`).

---

## 1. Initial Baseline Findings

### A. Frontend (`npm audit --json`)
- **Total Advisories:** `2` (`0` critical, `1` high, `1` moderate)
- **`react-router-dom` (`^6.28.0` → direct production dependency, moderate):** Affected range `6.0.0-alpha.0 - 7.17.0`.
- **`react-router` (transitive via `react-router-dom`, high):** Affected range `6.0.0 - 7.18.2`. Advisories included open redirect via backslash/tab in `<Link>`/`useNavigate`/`redirect()`, arbitrary constructor injection in SSR hydration, and ReDoS in `matchPath`/`matchRoutes`.

### B. Backend & AI Runtime (`pip-audit` in isolated `backend/.venv-audit`)
- Audited all **63** installed packages in `backend/.venv-ai` (FastAPI, Uvicorn, SQLAlchemy, Pydantic, Typer, PyTorch `2.16.0`, Transformers `5.27.1`, Sentence Transformers `6.3.0`, NumPy `2.5.5`, SciPy `1.18.1`, Scikit-Learn `1.10.0`, HTTPX, Pytest).
- **Result:** `No known vulnerabilities found` (`0` vulnerable packages).

---

## 2. Safe Remediation Applied
- **Frontend:** Upgraded `react-router-dom` from `^6.28.0` to `^7.18.8` (`npm install react-router-dom@^7.18.8`), regenerating `frontend/package-lock.json`.
  - *Compatibility Analysis:* The frontend uses `<BrowserRouter>`, `<Routes>`, `<Route>`, `<NavLink>`, `useNavigate()`, and `useParams()`, all of which remain API-compatible in React Router v7.
- **Backend / AI Runtime:** No changes required (`0` vulnerabilities).

---

## 3. Final Audit & Regression Results
- **`npm audit` (after remediation):** `found 0 vulnerabilities` (`0` critical, `0` high, `0` moderate, `0` low).
- **`pip-audit` (63 packages):** `No known vulnerabilities found` (`0` vulnerabilities).
- **Frontend Build (`npm run build`):** Passed in `2.77s`.
- **Playwright E2E (`npx playwright test --reporter=list`):** `2 passed` in `33.6s`.
- **Backend Regression (`python -m pytest -q`):** `81 passed, 3 skipped` in `23.05s`.
- **Real AI Integration (`EDXSO_RUN_REAL_AI_TESTS=1`):** Executed separately against `all-MiniLM-L6-v2` and `qwen3:4b-instruct-2507-q4_K_M`.

## 4. Remaining Notes
- `pip-audit` ran with `--no-deps --disable-pip` against the cleaned `pip list --format=freeze` export of `backend/.venv-ai` (stripping the `+cpu` local PyTorch index suffix and editable local package entry).
- `npm` reported `1` dev-only install-script notice for `esbuild@0.25.12` (not a vulnerability advisory).

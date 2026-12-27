# Milestone 4 Test Report

**Command Executed:** `python -m pytest -v` (from `backend/`)  
**Result:** **75 passed, 0 failed** (8.34s)

| Suite | File | Cases | Status |
| :--- | :--- | :---: | :--- |
| **M1–M3 Regression** | `test_m1_*.py`, `test_m2_*.py`, `test_m3_*.py` | 64 | Passed |
| **M4 CSV Formula-Injection & Export Schemas** | `tests/unit/test_m4_exports_and_formula_safety.py` | 9 | Passed (`=1+1`, `+SUM(1,2)`, `-1+2`, `@SUM(A1:A2)`, `\t=1+1`, `   =1+1`, `\r=1+1`, JSON 2.2 schema) |
| **M4 API & CLI End-to-End** | `tests/integration/test_m4_api_and_cli.py` | 2 | Passed (full API list/filter/export/delete & Typer CLI workflow) |

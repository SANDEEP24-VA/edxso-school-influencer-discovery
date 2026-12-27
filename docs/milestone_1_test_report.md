# Milestone 1 Test Report

**Command Executed:** `python -m pytest -v` (from `backend/`)  
**Python / Pytest:** Python 3.14.4, pytest 9.1.1  
**Result:** **30 passed, 0 failed** (1.52s)

## Test Coverage Summary

| Suite | File | Cases | Status |
| :--- | :--- | :---: | :--- |
| **Database & Dedup Unit Tests** | `tests/unit/test_m1_database.py` | 3 | Passed (tables init, FK enforcement, `UNIQUE(post_id, person_id)`, multi-post dedup, same-name distinct-URL separation, ambiguous identity, cascade delete) |
| **URL/SSRF, Demo & Provider Unit Tests** | `tests/unit/test_m1_validation.py` | 13 | Passed (canonicalization, HTTP/IP/loopback/private/evil/misleading-host rejection, 5 synthetic demo posts, zero `linkedin.com` URLs, `AuthorisedProvider` fail-closed) |
| **Import API Integration Tests** | `tests/integration/test_m1_imports.py` | 10 | Passed (JSON upload/get/delete, CSV upload, invalid JSON/CSV, 413 oversized upload, unsafe URLs, missing provenance, duplicate commenter rejection) |
| **Search Run API Integration Tests** | `tests/integration/test_m1_runs.py` | 4 | Passed (demo run + short `"K12"` phrase, empty/oversized phrase rejection, missing/404 `import_id`, unconfigured `authorised` provider 503) |

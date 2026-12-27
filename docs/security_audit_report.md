# Security Audit Report

**Audit Scope:** Secret management, file import/SSRF, API, AI prompt injection, CSV formula injection, and dependency security.

## 1. Findings & Controls Verified
| Domain | Control Verified | Status |
| :--- | :--- | :--- |
| **Secret Management** | `.gitignore` excludes `.env` and `*.db`; `.env.example` uses placeholders only; zero API keys or session cookies in codebase. | **PASS** |
| **File Import & SSRF** | `POST /api/v1/imports` enforces 5 MB limit, `.csv`/`.json` content parsing, path-traversal filename sanitization, `https://` + `linkedin.com` allowlist, rejects IP literals/loopback/private/misleading hosts, and never fetches user-supplied URLs. | **PASS** |
| **API & Isolation** | All queries scoped by `search_run_id`; `DELETE /runs/{id}` blocked (`409`) while running; CORS restricted to `localhost:5173` / `127.0.0.1:5173`. | **PASS** |
| **AI Prompt Injection** | Untrusted profile fields isolated inside `<untrusted_profile_data>` delimiters; tags escaped; `EVIDENCE_CLAIM` substring validation rejects ungrounded claims (`REJECTED_UNGROUNDED`). | **PASS** |
| **CSV Formula Injection** | `sanitize_csv_cell` prefixes `'` on `=`, `+`, `-`, `@`, `\t`, `\r` and leading-whitespace/control-char triggers without mutating DB or JSON exports. Verified with 7 attack vectors. | **PASS** |
| **Dependencies (`npm audit`)** | `npm audit --json` reported `2` dev-dependency advisories (`1 moderate`, `1 high`, `0 critical`). `pip-audit` not installed in Python environment (`pip_audit: False`). | **PARTIAL** (dev-only npm advisories; `pip-audit` not run) |

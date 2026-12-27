# Repository Guidelines (AGENTS.md)

1. **Governing Architecture:** All changes must remain consistent with `EDXSO_ARCHITECTURE_v2.2.md`.
2. **Compliance Boundary:** Never implement LinkedIn scraping, auth/CAPTCHA/rate-limit bypassing, cookie reuse, or fabricated real-world profiles.
3. **Evidence & Scoring Integrity:** Never convert `NOT_ASSESSABLE` into `SCORE_ZERO`; return `relevance_score = NULL` when $A = \emptyset$; never present `USER_ATTESTED` imports as independently `VERIFIED`.
4. **Testing:** Run `python -m pytest -v` (in `backend/`) and `npm run build` + `npx playwright test` (in `frontend/`) before committing.

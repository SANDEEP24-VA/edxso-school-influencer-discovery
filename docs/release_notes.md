# Release Notes — v1.0.0-mvp

## Summary
First complete MVP release of the **EDXSO School Influencer Discovery Tool** implementing Architecture v2.2 across Milestones 1–6.

## Included Capabilities
- **Compliant Data Acquisition:** Three-mode `DataProvider` (`ManualImportProvider`, `DemoDatasetProvider`, fail-closed `AuthorisedProvider` stub).
- **Identity & Enrichment:** Cross-post deduplication (`UNIQUE(post_id, person_id)`), no name-only merging, conflict preservation, minimized PII.
- **AI/ML & Explainable Ranking:** Field-aware `all-MiniLM-L6-v2` + `Qwen3` structured rubric, `EVIDENCE_CLAIM` span validation, `NOT_ASSESSABLE` vs `SCORE_ZERO`, `R = NULL` for `INSUFFICIENT_EVIDENCE`, categorical `Operational Confidence` (`N/A`, `LOW`, `MODERATE`, `HIGH`), and pilot evaluation harness.
- **Interfaces & Exports:** FastAPI `/api/v1` REST API, 11-command Typer CLI, formula-safe streaming CSV & schema-validated JSON (`2.2`) exports, and React + Tailwind dashboard.

## Known Limitations
- Live LinkedIn phrase search is not active (`LIVE AUTOMATED DISCOVERY: NO-GO`).
- Local `sentence-transformers` and `Ollama` (`qwen3:4b`) must be installed by the operator for live AI inference.

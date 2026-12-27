# Milestone 3 Test Report

**Command Executed:** `python -m pytest -v` (from `backend/`)  
**Result:** **64 passed, 0 failed** (3.03s)

| Suite | File | Cases | Status |
| :--- | :--- | :---: | :--- |
| **M1 & M2 Regression** | `test_m1_*.py`, `test_m2_*.py` | 48 | Passed |
| **M3 Embeddings & Qwen3 LLM** | `tests/unit/test_m3_embeddings_and_llm.py` | 6 | Passed (with injected fake embedding & HTTP mocks) |
| **M3 Evidence, Sufficiency, Ranking & Confidence** | `tests/unit/test_m3_evidence_sufficiency_ranking_confidence.py` | 4 | Passed |
| **M3 Evaluation & Metrics** | `tests/unit/test_m3_evaluation.py` | 3 | Passed |
| **M3 Analysis & Results Integration** | `tests/integration/test_m3_analysis_and_results.py` | 3 | Passed (including Ollama-unavailable degradation & 503 embedder check) |

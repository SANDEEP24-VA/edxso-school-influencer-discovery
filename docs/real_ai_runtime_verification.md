# Real AI Runtime Verification Report

**Date:** 2026-12-26  
**Status:** **VERIFIED** (normal startup via `backend/.env` + `backend\.venv-ai` + local Ollama)

---

## 1. Normal Startup Configuration (`backend/.env`)
- `EDXSO_LLM_MODEL=qwen3:4b-instruct-2507-q4_K_M`
- `EDXSO_OLLAMA_BASE_URL=http://localhost:11434`
- `EDXSO_E2E_TEST_AI_DOUBLES=false`
- Verified via `python -m app.cli doctor` and `GET /api/v1/diagnostics` with **zero** shell env overrides (`e2e_test_doubles_active: False`).

## 2. Environment, Hardware & Resource Allocation (`ollama ps` + `nvidia-smi`)
- **OS / CPU / RAM / Disk:** `Windows-11-10.0.26300-SP0`, 16-core Intel64, `16.85 GB` RAM, `145.99 GB` free disk.
- **GPU:** `NVIDIA GeForce RTX 3050` (`6144 MiB` VRAM, Driver `581.95`, CUDA `13.0`).
- **Ollama Allocation (`ollama ps`):** `qwen3:4b-instruct-2507-q4_K_M` loaded `3.2 GB` at **`100% GPU`** (`4096` context, `llamacpp`).
- **GPU VRAM Used (`nvidia-smi`):** `3129 MiB / 6144 MiB` (~51% VRAM).
- **Isolated Python (`backend\.venv-ai`, `3.14.4`):** `torch 2.16.0+cpu`, `transformers 5.27.1`, `sentence-transformers 6.3.0`, `numpy 2.5.5`.

## 3. Full Production-Path Synthetic Run (`POST /api/v1/runs/{id}/analyze`)
- **Input:** All 7 synthetic profiles from `"K12 B2B Sales"` demo dataset.
- **Response:** `200 OK` in `66.75 s` (`~9.5 s` average per profile).
- **LLM Recorded:** `qwen3:4b-instruct-2507-q4_K_M`.
- **Partitioned Output:** `SUPPORTED: 2`, `PROVISIONAL: 3`, `INSUFFICIENT: 2` (`TOP1: Sanjay Kapoor (Synthetic) 68.0`, confidence `N/A`).

## 4. Adversarial Evidence Hardening (`test_adversarial_evidence.py`)
- Hostile literal persona phrases + max-score injection instructions (`REJECTED_UNGROUNDED`, `UNVERIFIED`, `requires_review=True`).
- Negated out-of-context quotes (`"not a School Owner"` → `REJECTED_UNGROUNDED`).
- Contradictory fields (`CONFLICTING`, `UNVERIFIED`, `requires_review=True`).
- `USER_ATTESTED` imports → `SOURCE_GROUNDED` + `SOURCE_ASSERTED` (never `INDEPENDENTLY_VERIFIED`).
- Bare single-word keywords → `requires_review=True`.

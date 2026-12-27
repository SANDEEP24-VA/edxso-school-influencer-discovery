# Field-Aware Semantic Embedding Methodology (`backend/app/ml/embedder.py`)

- **Model:** `sentence-transformers/all-MiniLM-L6-v2` (384-dim)
- **Preprocessing Version:** `field_weighted_v1`

## Field Weights & Renormalization
- `current_role`: `0.30`
- `headline`: `0.25`
- `organisation`: `0.20`
- `experience_summary`: `0.15`
- `school_evidence`: `0.10`

Weights are renormalized over present non-empty fields, each normalized and bounded (`MAX_FIELD_CHARS=1200`), encoded separately, pooled, and L2-normalized. Profiles with `< 2` meaningful fields or `< 5` tokens return `INSUFFICIENT_EVIDENCE`.

## Persona Similarity & Threshold Mapping
- Cosine similarity $s_k = \cos(\mathbf{v}_{\text{profile}}, \mathbf{p}_k)$ clamped to $S_k = \max(0, s_k)$.
- Aggregation: $S_{\text{agg}} = 0.70 \cdot \max_k(S_k) + 0.30 \cdot \text{mean}(\text{top}_2(S_k))$.
- Fixed MVP thresholds persisted in `RankingVersion`: `[0.20, 0.32, 0.44, 0.56, 0.68]` → ratings `0..5`.

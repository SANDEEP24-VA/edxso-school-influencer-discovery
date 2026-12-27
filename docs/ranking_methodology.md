# Explainable Ranking Methodology (`backend/app/services/ranking.py`)

**Rubric Version:** `rubric_v2.2`

## Criterion Weights
- `leadership`: 25% · `consulting`: 25% · `relationships`: 15% · `entrepreneurship`: 15% · `commercial`: 10% · `semantic`: 10%

## Formulas
Let $A$ be the set of `ASSESSED` criteria:
- **If $A = \emptyset$:** `relevance_score = NULL`, `evidence_coverage = 0.0`, `assessment_status = "INSUFFICIENT_EVIDENCE"`, `is_provisional = TRUE`.
- **If $A \neq \emptyset$:**
  $$R = 100 \times \frac{\sum_{i \in A} W_i \cdot (R_i / 5)}{\sum_{i \in A} W_i}, \qquad \text{Cov} = \frac{\sum_{i \in A} W_i}{100}$$
  - $\text{Cov} \ge 0.50 \implies$ `SUFFICIENTLY_ASSESSED` (`is_provisional = FALSE`)
  - $0 < \text{Cov} < 0.50 \implies$ `PARTIALLY_ASSESSED` (`is_provisional = TRUE`)

## Anti-Double-Counting
Each verified `supporting_text` span is counted toward at most one primary criterion unless distinct non-overlapping spans exist.

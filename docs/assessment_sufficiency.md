# Assessment Sufficiency Rules (`backend/app/services/ranking.py`)

Missing profile information defaults to `NOT_ASSESSABLE` (excluded from the denominator), **never** `SCORE_ZERO`.

| Criterion | Minimum Sufficiency Required Before `SCORE_ZERO` or Positive Rating |
| :--- | :--- |
| `leadership`, `entrepreneurship`, `commercial` | `current_role` AND (`organisation` OR `headline` OR `experience_summary`) |
| `consulting` | `headline` OR `experience_summary` OR (`current_role` AND `organisation`) |
| `relationships` | `experience_summary` OR `about` OR `headline` |
| `semantic` | $\ge 2$ non-empty fields totaling $\ge 5$ tokens |

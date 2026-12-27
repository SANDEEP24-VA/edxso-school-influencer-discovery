# Evaluation Dataset Directory (`data/eval/`)

This directory is strictly separated from `data/demo/` (synthetic demonstration data).

## Tracked Public Files
- `README.md`: Directory governance and privacy rules.
- `annotation_template.json`: Empty `eval_pilot_v2` schema template.

## Local-Only Private Subdirectories (Excluded via `.gitignore`)
Real candidate profiles, blinded packets containing real profiles, completed reviewer submissions, and adjudication logs **must never be committed to Git**:
- `data/eval/real/`: Curated compliant real candidate datasets (`60–100` pilot target).
- `data/eval/packets/`: Generated AI-blinded packets for Reviewer A and Reviewer B.
- `data/eval/submissions/`: Immutable archived reviewer submissions.
- `data/eval/adjudications/`: Separate adjudication decision logs.

## Access, Retention & Deletion
- Access is restricted to authorised project evaluators on local workstations.
- Delete local `data/eval/real/`, `packets/`, `submissions/`, and `adjudications/` directories upon completion of the evaluation cycle or when data retention expires.
- **Strict Rule:** Never copy synthetic `data/demo/` records into real evaluation results or fabricate real-world profiles.

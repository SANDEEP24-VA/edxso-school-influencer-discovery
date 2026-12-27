# JSON Export Schema (`backend/app/exports/json_exporter.py`)

Validated against `JsonExportDocument` (`schema_version = "2.2"`):
```json
{
  "schema_version": "2.2",
  "run": { "run_id": "...", "phrase": "...", "source_mode": "...", "status": "..." },
  "data_source_disclosure": { "provider_name": "...", "provenance_status": "...", "extraction_completeness": "...", "limitations_disclosed": {} },
  "ranking_version": { "ranking_version_id": "...", "rubric_version": "rubric_v2.2", "weights_config": {}, "semantic_thresholds": [] },
  "posts": [],
  "ranked_people": [
    {
      "person_id": "...",
      "relevance_score": null,
      "assessment_status": "INSUFFICIENT_EVIDENCE",
      "operational_confidence": "N/A",
      "linked_posts": [],
      "evidence_claims": []
    }
  ]
}
```
Full comment bodies are not exported by default.

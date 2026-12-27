export type SourceMode = "demo" | "manual_import" | "authorised";

export interface DiagnosticCheck {
  component: string;
  status: "AVAILABLE" | "MISSING" | "UNAVAILABLE" | "DISABLED" | "NOT_CONFIGURED";
  details: string;
}

export interface SystemDiagnostics {
  api_status: string;
  checks: DiagnosticCheck[];
  e2e_test_doubles_active: boolean;
}

export interface ImportCreateResponse {
  import_id: string;
  format: "json" | "csv";
  byte_size: number;
  provenance_status: "USER_ATTESTED";
  post_count: number;
  commenter_count: number;
  warnings: string[];
}

export interface DataSourceRecord {
  provider_name: string;
  source_mode: string;
  provenance_status: "VERIFIED" | "USER_ATTESTED" | "UNVERIFIED" | "SYNTHETIC";
  extraction_completeness: string;
  limitations_disclosed: Record<string, unknown>;
  fetched_at: string;
}

export interface SearchRunSummary {
  run_id: string;
  phrase: string;
  source_mode: SourceMode;
  status: string;
  current_stage: string;
  current_progress: number;
  post_count: number;
  people_count: number;
  created_at: string;
  completed_at: string | null;
}

export interface SearchRunsListResponse {
  total: number;
  limit: number;
  offset: number;
  items: SearchRunSummary[];
}

export interface SearchRunDetail {
  run_id: string;
  phrase: string;
  source_mode: SourceMode;
  import_id: string | null;
  status: string;
  current_stage: string;
  current_progress: number;
  last_heartbeat_at: string | null;
  retry_count: number;
  is_retryable: boolean;
  started_at: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  failed_stage: string | null;
  error_code: string | null;
  error_message: string | null;
  data_source_record: DataSourceRecord | null;
}

export interface PostItem {
  post_id: string;
  canonical_url: string | null;
  demo_reference: string | null;
  author_name: string | null;
  published_at: string | null;
  snippet: string | null;
  commenter_count: number;
}

export interface RunPostsResponse {
  run_id: string;
  posts: PostItem[];
  extraction_completeness: string;
}

export interface LinkedPostRef {
  post_id: string;
  canonical_url: string | null;
  demo_reference: string | null;
  commented_at: string | null;
}

export interface PersonWithPosts {
  person_id: string;
  provider_person_id: string | null;
  canonical_profile_url: string | null;
  demo_reference: string | null;
  full_name: string;
  current_role: string | null;
  organisation: string | null;
  location: string | null;
  headline: string | null;
  about: string | null;
  experience_summary: string | null;
  provenance_status: "VERIFIED" | "USER_ATTESTED" | "UNVERIFIED" | "SYNTHETIC";
  identity_needs_review: boolean;
  profile_completeness: number;
  missing_fields: string[];
  conflicting_fields: Record<string, string[]>;
  enriched_at: string | null;
  engagement_breadth: number;
  linked_posts: LinkedPostRef[];
}

export interface EvidenceClaim {
  claim_id: string;
  criterion_key: string;
  claim: string;
  source_record_id: string;
  source_field: string;
  supporting_text: string;
  validation_status: string;
  claim_trust_level?: string;
  provenance_status?: string;
  requires_review?: boolean;
}

export interface CriterionAssessment {
  weight: number;
  assessment_status: "ASSESSED" | "NOT_ASSESSABLE";
  rating: number | null;
  available_fields: string[];
  sufficiency_reason: string;
  validation_status: string;
  supporting_text: string | null;
}

export interface RankedPerson {
  person: PersonWithPosts;
  relevance_score: number | null;
  evidence_coverage: number;
  assessment_status: "SUFFICIENTLY_ASSESSED" | "PARTIALLY_ASSESSED" | "INSUFFICIENT_EVIDENCE";
  is_provisional: boolean;
  operational_confidence: "LOW" | "MODERATE" | "HIGH" | "N/A";
  validated_evidence_ratio: number;
  analysis_mode: string;
  explanation: string;
  criterion_assessments: Record<string, CriterionAssessment>;
  evidence_claims: EvidenceClaim[];
}

export interface RankingVersion {
  ranking_version_id: string;
  version_tag: string;
  rubric_version: string;
  persona_reference_version: string;
  embedding_model_id: string;
  preprocessing_version: string;
  llm_model: string;
  weights_config: Record<string, number>;
  semantic_thresholds: number[];
}

export interface RunResultsResponse {
  run: SearchRunDetail;
  posts: PostItem[];
  ranking_version: RankingVersion;
  supported_people: RankedPerson[];
  provisional_people: RankedPerson[];
  insufficient_people: RankedPerson[];
}

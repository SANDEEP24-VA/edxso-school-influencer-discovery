import React, { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { AlertCircle, CheckCircle2, Clock, Cpu, FileText, RefreshCw } from "lucide-react";
import { api, ApiError } from "../api/client";
import { StatusBadge, variantForStatus } from "../components/StatusBadge";
import type { SearchRunDetail } from "../types/api";

const WORKFLOW_STEPS = [
  { key: "phrase_input", label: "1. Phrase Input" },
  { key: "post_discovery", label: "2. Post Discovery" },
  { key: "commenter_extraction", label: "3. Commenter Extraction" },
  { key: "identity_resolution", label: "4. Identity Resolution" },
  { key: "profile_enrichment", label: "5. Profile Enrichment" },
  { key: "ai_analysis", label: "6. AI Analysis" },
  { key: "ranking", label: "7. Ranking" },
  { key: "results", label: "8. Results" },
];

function stageIndex(run: SearchRunDetail): number {
  if (run.status === "completed") return 7;
  if (run.status === "READY_FOR_ANALYSIS") return 4;
  const idx = WORKFLOW_STEPS.findIndex((s) => s.key === run.current_stage);
  return idx >= 0 ? idx : 0;
}

export const RunProgressPage: React.FC = () => {
  const { runId } = useParams<{ runId: string }>();
  const navigate = useNavigate();
  const [run, setRun] = useState<SearchRunDetail | null>(null);
  const [postCount, setPostCount] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);

  const fetchRun = useCallback(async () => {
    if (!runId) return;
    try {
      const detail = await api.getRun(runId);
      setRun(detail);
      if (detail.status === "READY_FOR_ANALYSIS" || detail.status === "completed") {
        const posts = await api.getRunPosts(runId);
        setPostCount(posts.posts.length);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load run status.");
    }
  }, [runId]);

  const statusRef = React.useRef<string | undefined>(undefined);
  statusRef.current = run?.status;

  useEffect(() => {
    fetchRun();
    const timer = setInterval(() => {
      if (statusRef.current === "queued" || statusRef.current === "running") {
        fetchRun();
      }
    }, 1500);
    return () => clearInterval(timer);
  }, [fetchRun]);

  const handleAnalyze = async () => {
    if (!runId) return;
    setError(null);
    setAnalyzing(true);
    try {
      await api.analyzeRun(runId);
      await fetchRun();
      navigate(`/runs/${runId}/results`);
    } catch (err) {
      setError(err instanceof ApiError ? `${err.errorCode}: ${err.message}` : "AI analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleRetry = async () => {
    if (!runId) return;
    setError(null);
    try {
      await api.retryRun(runId);
      await fetchRun();
    } catch (err) {
      setError(err instanceof ApiError ? `${err.errorCode}: ${err.message}` : "Retry failed.");
    }
  };

  if (!run) {
    return (
      <div className="edxso-card p-6 text-sm text-slate-600">
        {error ? <span className="text-red-700">{error}</span> : "Loading run status..."}
      </div>
    );
  }

  const activeIdx = stageIndex(run);

  return (
    <div className="space-y-6">
      <div className="edxso-card p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="text-xs text-slate-500">Run ID: <code>{run.run_id}</code></div>
            <h2 className="text-lg font-semibold text-slate-900 mt-0.5">&ldquo;{run.phrase}&rdquo;</h2>
            <div className="flex flex-wrap gap-2 mt-2">
              <StatusBadge label={run.status} variant={variantForStatus(run.status)} />
              <StatusBadge label={`Mode: ${run.source_mode}`} variant="neutral" />
              {run.data_source_record && (
                <StatusBadge
                  label={`Provenance: ${run.data_source_record.provenance_status}`}
                  variant={variantForStatus(run.data_source_record.provenance_status)}
                />
              )}
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {(run.status === "READY_FOR_ANALYSIS" || run.status === "completed") && (
              <button
                type="button"
                onClick={() => navigate(`/runs/${run.run_id}/posts`)}
                className="edxso-btn-secondary"
              >
                <FileText className="w-4 h-4" />
                View Posts {postCount !== null ? `(${postCount})` : ""}
              </button>
            )}
            {run.status === "READY_FOR_ANALYSIS" && (
              <button type="button" onClick={handleAnalyze} disabled={analyzing} className="edxso-btn-primary">
                <Cpu className="w-4 h-4" />
                {analyzing ? "Running AI Analysis..." : "Run AI Analysis & Ranking"}
              </button>
            )}
            {run.status === "completed" && (
              <button
                type="button"
                onClick={() => navigate(`/runs/${run.run_id}/results`)}
                className="edxso-btn-primary"
              >
                View Ranked Results
              </button>
            )}
            {run.status === "failed" && run.is_retryable && (
              <button type="button" onClick={handleRetry} className="edxso-btn-primary">
                <RefreshCw className="w-4 h-4" />
                Retry Failed Run
              </button>
            )}
          </div>
        </div>

        {/* 8-Step Pipeline Stepper */}
        <div className="mt-6 grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
          {WORKFLOW_STEPS.map((step, i) => {
            const done = run.status === "completed" ? true : i <= activeIdx && run.status !== "failed";
            const current =
              (run.status === "READY_FOR_ANALYSIS" && i === activeIdx + 1) ||
              (run.status === "running" && i === activeIdx);
            return (
              <div
                key={step.key}
                className={`p-2.5 rounded-md border text-xs ${
                  done
                    ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                    : current
                    ? "bg-blue-50 border-blue-200 text-blue-900"
                    : "bg-slate-50 border-slate-200 text-slate-500"
                }`}
              >
                <div className="flex items-center gap-1.5 font-medium">
                  {done ? <CheckCircle2 className="w-3.5 h-3.5 shrink-0 text-emerald-600" /> : <Clock className="w-3.5 h-3.5 shrink-0" />}
                  <span className="truncate">{step.label}</span>
                </div>
              </div>
            );
          })}
        </div>

        <div className="mt-4 text-xs text-slate-600 flex flex-wrap gap-4 border-t border-slate-200 pt-3">
          <span>Current Stage: <strong>{run.current_stage}</strong></span>
          <span>Last Heartbeat: <strong>{run.last_heartbeat_at ? new Date(run.last_heartbeat_at).toLocaleString() : "Pending"}</strong></span>
          <span>Completeness: <strong>{run.data_source_record?.extraction_completeness ?? "unknown"}</strong></span>
        </div>

        {(error || run.error_message) && (
          <div role="alert" className="mt-4 flex items-start gap-2 p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-800">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <div className="font-semibold">{run.error_code || "Analysis Error"}</div>
              <div>{error || run.error_message}</div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

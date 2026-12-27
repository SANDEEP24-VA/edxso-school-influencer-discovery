import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { api, ApiError } from "../api/client";
import { StatusBadge, variantForStatus } from "../components/StatusBadge";
import type { PostItem, SearchRunDetail } from "../types/api";

export const DiscoveredPostsPage: React.FC = () => {
  const { runId } = useParams<{ runId: string }>();
  const navigate = useNavigate();
  const [run, setRun] = useState<SearchRunDetail | null>(null);
  const [posts, setPosts] = useState<PostItem[]>([]);
  const [completeness, setCompleteness] = useState("unknown");
  const [sortAsc, setSortAsc] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!runId) return;
    Promise.all([api.getRun(runId), api.getRunPosts(runId)])
      .then(([r, p]) => {
        setRun(r);
        setPosts(p.posts);
        setCompleteness(p.extraction_completeness);
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load posts."));
  }, [runId]);

  const sortedPosts = [...posts].sort((a, b) => {
    const ta = a.published_at ? new Date(a.published_at).getTime() : 0;
    const tb = b.published_at ? new Date(b.published_at).getTime() : 0;
    return sortAsc ? ta - tb : tb - ta;
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button type="button" onClick={() => navigate(`/runs/${runId}/progress`)} className="edxso-btn-secondary">
          <ArrowLeft className="w-4 h-4" /> Back to Run
        </button>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => setSortAsc((s) => !s)} className="edxso-btn-secondary">
            Sort Date: {sortAsc ? "Oldest First" : "Newest First"}
          </button>
          {run?.status === "completed" && (
            <button type="button" onClick={() => navigate(`/runs/${runId}/results`)} className="edxso-btn-primary">
              View Ranked Results
            </button>
          )}
        </div>
      </div>

      {error && <div className="p-3 rounded bg-red-50 border border-red-200 text-sm text-red-800">{error}</div>}

      <div className="edxso-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-4 border-b border-slate-200">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Discovered Posts ({posts.length}) — &ldquo;{run?.phrase}&rdquo;
            </h2>
            <p className="text-xs text-slate-500">Extraction completeness: {completeness}</p>
          </div>
          {run?.data_source_record && (
            <StatusBadge
              label={run.data_source_record.provenance_status}
              variant={variantForStatus(run.data_source_record.provenance_status)}
            />
          )}
        </div>

        <div className="divide-y divide-slate-200">
          {sortedPosts.map((p) => {
            const isSynthetic = !p.canonical_url && Boolean(p.demo_reference);
            return (
              <div key={p.post_id} className="py-4 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-sm text-slate-900">{p.author_name || "Unknown Author"}</span>
                    {isSynthetic && <StatusBadge label="DEMO" variant="amber" />}
                  </div>
                  <div className="flex items-center gap-3 text-xs text-slate-500">
                    <span>{p.published_at ? new Date(p.published_at).toLocaleDateString() : "Date unknown"}</span>
                    <StatusBadge label={`${p.commenter_count} commenters`} variant="blue" />
                  </div>
                </div>
                <p className="text-sm text-slate-700">{p.snippet || "No snippet available."}</p>
                <div className="text-xs">
                  {p.canonical_url ? (
                    <a
                      href={p.canonical_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-brand-600 hover:underline"
                    >
                      Open Original Post <ExternalLink className="w-3 h-3" />
                    </a>
                  ) : (
                    <span className="text-slate-500">Synthetic Reference: <code>{p.demo_reference}</code></span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { RefreshCw, Trash2 } from "lucide-react";
import { api, ApiError } from "../api/client";
import { StatusBadge, variantForStatus } from "../components/StatusBadge";
import type { SearchRunSummary } from "../types/api";

export const SearchHistoryPage: React.FC = () => {
  const navigate = useNavigate();
  const [runs, setRuns] = useState<SearchRunSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const limit = 10;

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await api.listRuns(limit, offset);
      setRuns(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load history.");
    }
  }, [offset]);

  useEffect(() => {
    load();
  }, [load]);

  const handleDelete = async (run: SearchRunSummary) => {
    if (!window.confirm(`Delete search run "${run.phrase}" and all associated records?`)) return;
    try {
      await api.deleteRun(run.run_id);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    }
  };

  const handleRetry = async (runId: string) => {
    try {
      await api.retryRun(runId);
      navigate(`/runs/${runId}/progress`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Retry failed.");
    }
  };

  return (
    <div className="space-y-4">
      {error && <div className="p-3 rounded bg-red-50 border border-red-200 text-sm text-red-800">{error}</div>}
      <div className="edxso-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
              <tr>
                <th className="px-4 py-3 text-left">Phrase</th>
                <th className="px-4 py-3 text-left">Mode</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-right">Posts</th>
                <th className="px-4 py-3 text-right">People</th>
                <th className="px-4 py-3 text-left">Created</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {runs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-6 text-center text-slate-500">No search runs recorded.</td>
                </tr>
              ) : (
                runs.map((r) => (
                  <tr key={r.run_id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-medium text-slate-900">{r.phrase}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">{r.source_mode}</td>
                    <td className="px-4 py-3">
                      <StatusBadge label={r.status} variant={variantForStatus(r.status)} />
                    </td>
                    <td className="px-4 py-3 text-right text-slate-700">{r.post_count}</td>
                    <td className="px-4 py-3 text-right text-slate-700">{r.people_count}</td>
                    <td className="px-4 py-3 text-xs text-slate-500">{new Date(r.created_at).toLocaleString()}</td>
                    <td className="px-4 py-3 text-right space-x-2">
                      <button
                        type="button"
                        onClick={() => navigate(r.status === "completed" ? `/runs/${r.run_id}/results` : `/runs/${r.run_id}/progress`)}
                        className="text-xs font-medium text-brand-600 hover:underline"
                      >
                        {r.status === "completed" ? "View Results" : "Open"}
                      </button>
                      {r.status === "failed" && (
                        <button
                          type="button"
                          onClick={() => handleRetry(r.run_id)}
                          className="text-xs font-medium text-amber-700 hover:underline inline-flex items-center gap-1"
                        >
                          <RefreshCw className="w-3 h-3" /> Retry
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={r.status === "running"}
                        onClick={() => handleDelete(r)}
                        className="text-xs font-medium text-red-600 hover:underline disabled:opacity-40 inline-flex items-center gap-1"
                      >
                        <Trash2 className="w-3 h-3" /> Delete
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="px-4 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
          <span>Showing {runs.length} of {total}</span>
          <div className="space-x-2">
            <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))} className="edxso-btn-secondary py-1 px-2.5 text-xs">
              Previous
            </button>
            <button type="button" disabled={offset + limit >= total} onClick={() => setOffset(offset + limit)} className="edxso-btn-secondary py-1 px-2.5 text-xs">
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api, ApiError } from "../api/client";
import { StatusBadge, variantForStatus } from "../components/StatusBadge";
import type { SystemDiagnostics } from "../types/api";

export const DiagnosticsPage: React.FC = () => {
  const [diag, setDiag] = useState<SystemDiagnostics | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setError(null);
    api.getDiagnostics()
      .then(setDiag)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to reach diagnostics API."));
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-5 max-w-4xl">
      <div className="edxso-card p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Runtime & AI Dependency Diagnostics</h2>
            <p className="text-xs text-slate-500">
              Live status reported directly by the backend. Unavailable AI dependencies are never hidden.
            </p>
          </div>
          <button type="button" onClick={load} className="edxso-btn-secondary">
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
        </div>

        {error && <div className="p-3 rounded bg-red-50 border border-red-200 text-sm text-red-800">{error}</div>}

        {diag && (
          <>
            {diag.e2e_test_doubles_active && (
              <div className="mb-4 p-3 rounded bg-amber-50 border border-amber-200 text-xs text-amber-900">
                <strong>TEST CONFIGURATION NOTICE:</strong> Isolated E2E deterministic AI test doubles are active.
              </div>
            )}
            <div className="border border-slate-200 rounded-md divide-y divide-slate-200">
              {diag.checks.map((c) => (
                <div key={c.component} className="px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-sm">
                  <div>
                    <div className="font-medium text-slate-900">{c.component}</div>
                    <div className="text-xs text-slate-500">{c.details}</div>
                  </div>
                  <StatusBadge label={c.status} variant={variantForStatus(c.status)} />
                </div>
              ))}
            </div>
          </>
        )}
      </div>

      <div className="edxso-card p-5 text-sm text-slate-700 space-y-2">
        <h3 className="font-semibold text-slate-900">Local AI Runtime Setup</h3>
        <pre className="bg-slate-900 text-slate-100 rounded-md p-3 text-xs overflow-x-auto">
{`pip install sentence-transformers
ollama serve
ollama pull qwen3:4b`}
        </pre>
      </div>
    </div>
  );
};

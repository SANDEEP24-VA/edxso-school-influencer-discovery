import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, ArrowRight, Play, ShieldAlert } from "lucide-react";
import { api, ApiError } from "../api/client";
import { StatusBadge, variantForStatus } from "../components/StatusBadge";
import type { SearchRunSummary, SourceMode, SystemDiagnostics } from "../types/api";

export const DiscoveryWorkspacePage: React.FC = () => {
  const navigate = useNavigate();
  const [phrase, setPhrase] = useState("K12 B2B Sales");
  const [sourceMode, setSourceMode] = useState<SourceMode>("demo");
  const [importId, setImportId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [origSource, setOrigSource] = useState("User LinkedIn Export");
  const [authBasis, setAuthBasis] = useState("Lawful user account export");
  const [permUse, setPermUse] = useState("Internal K12 B2B outreach evaluation");

  const [diagnostics, setDiagnostics] = useState<SystemDiagnostics | null>(null);
  const [recentRuns, setRecentRuns] = useState<SearchRunSummary[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getDiagnostics().then(setDiagnostics).catch(() => {});
    api.listRuns(5, 0).then((r) => setRecentRuns(r.items)).catch(() => {});
  }, []);

  const authCheck = diagnostics?.checks.find((c) => c.component === "Authorised Provider");
  const authorisedEnabled = authCheck?.status === "AVAILABLE";

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const trimmed = phrase.trim();
    if (!trimmed) {
      setError("Please enter a non-empty search phrase.");
      return;
    }
    if (trimmed.length > 200) {
      setError("Search phrase must not exceed 200 characters.");
      return;
    }

    setSubmitting(true);
    try {
      let activeImportId: string | null = importId.trim() || null;

      if (sourceMode === "manual_import" && !activeImportId) {
        if (!file) {
          setError("Please upload a CSV/JSON file or enter an existing validated import ID.");
          setSubmitting(false);
          return;
        }
        const fd = new FormData();
        fd.append("file", file);
        fd.append("original_source", origSource.trim());
        fd.append("authorization_basis", authBasis.trim());
        fd.append("permitted_use", permUse.trim());
        fd.append("retrieval_date", new Date().toISOString());
        const imp = await api.uploadImport(fd);
        activeImportId = imp.import_id;
      }

      const created = await api.createRun({
        phrase: trimmed,
        source_mode: sourceMode,
        import_id: sourceMode === "manual_import" ? activeImportId : null,
      });
      navigate(`/runs/${created.run_id}/progress`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(`${err.errorCode}: ${err.message}`);
      } else {
        setError("Failed to start discovery run.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="edxso-card p-6">
        <div className="max-w-3xl">
          <h2 className="text-base font-semibold text-slate-900">
            Identify K12 School-Ecosystem Influencers
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            Enter a topic phrase to discover five recent posts, deduplicate commenters across posts,
            evaluate professional relevance with evidence-backed AI, and export traceable results.
          </p>
        </div>

        <form onSubmit={handleStart} className="mt-6 space-y-5">
          <div>
            <label htmlFor="search-phrase" className="block text-sm font-medium text-slate-700 mb-1">
              Search Phrase
            </label>
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                id="search-phrase"
                type="text"
                value={phrase}
                onChange={(e) => setPhrase(e.target.value)}
                placeholder="e.g. K12 B2B Sales"
                maxLength={200}
                className="edxso-input flex-1"
              />
              <button
                type="button"
                onClick={() => setPhrase("K12 B2B Sales")}
                className="edxso-btn-secondary shrink-0"
              >
                Use Demo Phrase
              </button>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Accepts any non-empty phrase (1–200 characters). Surrounding whitespace is trimmed automatically.
            </p>
          </div>

          <div>
            <span className="block text-sm font-medium text-slate-700 mb-2">Data Source Mode</span>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <button
                type="button"
                onClick={() => setSourceMode("demo")}
                className={`text-left p-3.5 rounded-lg border transition-colors ${
                  sourceMode === "demo"
                    ? "border-brand-600 bg-brand-50/50 ring-1 ring-brand-600"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-slate-900">Demo Dataset</span>
                  <StatusBadge label="SYNTHETIC" variant="amber" />
                </div>
                <p className="text-xs text-slate-600 mt-1">
                  SYNTHETIC DEMONSTRATION DATA — Offline 5-post K12 B2B Sales fixture.
                </p>
              </button>

              <button
                type="button"
                onClick={() => setSourceMode("manual_import")}
                className={`text-left p-3.5 rounded-lg border transition-colors ${
                  sourceMode === "manual_import"
                    ? "border-brand-600 bg-brand-50/50 ring-1 ring-brand-600"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-slate-900">Manual Import</span>
                  <StatusBadge label="USER-SUPPLIED" variant="amber" />
                </div>
                <p className="text-xs text-slate-600 mt-1">
                  USER-SUPPLIED DATA — Upload lawfully exported CSV/JSON records.
                </p>
              </button>

              <button
                type="button"
                disabled={!authorisedEnabled}
                onClick={() => setSourceMode("authorised")}
                className={`text-left p-3.5 rounded-lg border transition-colors ${
                  !authorisedEnabled
                    ? "border-slate-200 bg-slate-100 opacity-60 cursor-not-allowed"
                    : sourceMode === "authorised"
                    ? "border-brand-600 bg-brand-50/50 ring-1 ring-brand-600"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-slate-900">Authorised Provider</span>
                  <StatusBadge label={authorisedEnabled ? "AVAILABLE" : "DISABLED"} variant={authorisedEnabled ? "green" : "neutral"} />
                </div>
                <p className="text-xs text-slate-600 mt-1">
                  {authorisedEnabled
                    ? "Configured licensed API provider."
                    : "Requires configured LinkedIn Partner or licensed provider."}
                </p>
              </button>
            </div>
          </div>

          {sourceMode === "demo" && (
            <div className="flex items-start gap-2.5 p-3 rounded-md bg-amber-50 border border-amber-200 text-xs text-amber-900">
              <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-amber-700" />
              <span>
                <strong>SYNTHETIC DEMONSTRATION DATA:</strong> Records in Demo Mode are synthetic fixtures with
                reserved <code>demo://</code> references and receive operational confidence <code>N/A</code>.
              </span>
            </div>
          )}

          {sourceMode === "manual_import" && (
            <div className="p-4 rounded-lg border border-slate-200 bg-slate-50 space-y-3">
              <div className="text-xs font-medium text-amber-900 bg-amber-50 border border-amber-200 rounded px-3 py-2">
                <strong>USER-SUPPLIED DATA:</strong> Imported posts are user-supplied and never fetched or scraped by the server.
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Upload CSV / JSON (max 5 MB)</label>
                  <input
                    type="file"
                    accept=".csv,.json"
                    onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                    className="block w-full text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border file:border-slate-300 file:bg-white file:text-xs file:font-medium"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Or Existing Import ID</label>
                  <input
                    type="text"
                    value={importId}
                    onChange={(e) => setImportId(e.target.value)}
                    placeholder="Optional UUID"
                    className="edxso-input"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Original Source</label>
                  <input type="text" value={origSource} onChange={(e) => setOrigSource(e.target.value)} className="edxso-input" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Authorization Basis</label>
                  <input type="text" value={authBasis} onChange={(e) => setAuthBasis(e.target.value)} className="edxso-input" />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium text-slate-700 mb-1">Permitted Use</label>
                  <input type="text" value={permUse} onChange={(e) => setPermUse(e.target.value)} className="edxso-input" />
                </div>
              </div>
            </div>
          )}

          {error && (
            <div role="alert" className="flex items-start gap-2 p-3 rounded-md bg-red-50 border border-red-200 text-sm text-red-800">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex items-center justify-end">
            <button type="submit" disabled={submitting} className="edxso-btn-primary">
              <Play className="w-4 h-4" />
              {submitting ? "Starting..." : "Start Discovery"}
            </button>
          </div>
        </form>
      </div>

      {/* Recent Runs */}
      <div className="edxso-card p-5">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-slate-900">Recent Search Runs</h3>
          <button type="button" onClick={() => navigate("/history")} className="text-xs font-medium text-brand-600 hover:underline">
            View all history
          </button>
        </div>
        {recentRuns.length === 0 ? (
          <p className="text-sm text-slate-500">No search runs yet. Start a discovery run above.</p>
        ) : (
          <div className="divide-y divide-slate-200">
            {recentRuns.map((r) => (
              <div key={r.run_id} className="py-2.5 flex flex-wrap items-center justify-between gap-2 text-sm">
                <div className="min-w-0">
                  <span className="font-medium text-slate-900">{r.phrase}</span>
                  <span className="text-xs text-slate-500 ml-2">({r.source_mode})</span>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge label={r.status} variant={variantForStatus(r.status)} />
                  <button
                    type="button"
                    onClick={() => navigate(r.status === "completed" ? `/runs/${r.run_id}/results` : `/runs/${r.run_id}/progress`)}
                    className="text-xs font-medium text-brand-600 inline-flex items-center gap-1 hover:underline"
                  >
                    Open <ArrowRight className="w-3 h-3" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

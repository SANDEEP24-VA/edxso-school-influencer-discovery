import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, CheckCircle2, FileUp } from "lucide-react";
import { api, ApiError } from "../api/client";
import type { ImportCreateResponse } from "../types/api";

export const ImportsPage: React.FC = () => {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [origSource, setOrigSource] = useState("User LinkedIn Export");
  const [authBasis, setAuthBasis] = useState("Lawful user account export");
  const [permUse, setPermUse] = useState("Internal K12 outreach evaluation");
  const [result, setResult] = useState<ImportCreateResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setResult(null);
    if (!file) {
      setError("Please select a .csv or .json file.");
      return;
    }
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("original_source", origSource.trim());
      fd.append("authorization_basis", authBasis.trim());
      fd.append("permitted_use", permUse.trim());
      fd.append("retrieval_date", new Date().toISOString());
      const res = await api.uploadImport(fd);
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? `${err.errorCode}: ${err.message}` : "Import failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div className="edxso-card p-6">
        <h2 className="text-base font-semibold text-slate-900">Upload Authorised CSV / JSON Import</h2>
        <p className="text-sm text-slate-600 mt-1">
          Uploaded files are validated against strict LinkedIn HTTPS URL and schema rules. User-supplied records
          are tagged <code>USER_ATTESTED</code> and never fetched by the server.
        </p>

        <form onSubmit={handleUpload} className="mt-5 space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Import File (.csv or .json, max 5 MB)</label>
            <input
              type="file"
              accept=".csv,.json"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-full text-sm text-slate-600 file:mr-3 file:py-2 file:px-3 file:rounded-md file:border file:border-slate-300 file:bg-white file:text-sm file:font-medium"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Original Source</label>
            <input type="text" value={origSource} onChange={(e) => setOrigSource(e.target.value)} className="edxso-input" required />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Authorization Basis</label>
            <input type="text" value={authBasis} onChange={(e) => setAuthBasis(e.target.value)} className="edxso-input" required />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Permitted Use</label>
            <input type="text" value={permUse} onChange={(e) => setPermUse(e.target.value)} className="edxso-input" required />
          </div>

          {error && (
            <div role="alert" className="flex items-start gap-2 p-3 rounded bg-red-50 border border-red-200 text-sm text-red-800">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <button type="submit" disabled={loading} className="edxso-btn-primary">
            <FileUp className="w-4 h-4" />
            {loading ? "Validating..." : "Validate & Upload Import"}
          </button>
        </form>

        {result && (
          <div className="mt-5 p-4 rounded-md bg-emerald-50 border border-emerald-200 text-sm text-emerald-900 space-y-2">
            <div className="flex items-center gap-2 font-semibold">
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              Import Validated ({result.provenance_status})
            </div>
            <div>Import ID: <code>{result.import_id}</code></div>
            <div>Posts: {result.post_count} · Commenters: {result.commenter_count}</div>
            <button type="button" onClick={() => navigate("/")} className="edxso-btn-secondary mt-2">
              Use in Discovery Workspace
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

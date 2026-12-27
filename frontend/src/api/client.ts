import type {
  ImportCreateResponse,
  RunPostsResponse,
  RunResultsResponse,
  SearchRunDetail,
  SearchRunsListResponse,
  SourceMode,
  SystemDiagnostics,
} from "../types/api";

const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  errorCode: string;
  details: unknown;

  constructor(status: number, errorCode: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.errorCode = errorCode;
    this.details = details;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let code = "API_ERROR";
    let msg = `Request failed with status ${res.status}`;
    let details: unknown = undefined;
    try {
      const body = await res.json();
      const d = body.detail ?? body;
      if (typeof d === "object" && d !== null) {
        code = d.error_code ?? code;
        msg = d.message ?? msg;
        details = d.details ?? d;
      } else if (typeof d === "string") {
        msg = d;
      }
    } catch {
      // ignore non-json error bodies
    }
    throw new ApiError(res.status, code, msg, details);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  getDiagnostics: () => requestJson<SystemDiagnostics>("/diagnostics"),

  uploadImport: (formData: FormData) =>
    requestJson<ImportCreateResponse>("/imports", {
      method: "POST",
      body: formData,
    }),

  createRun: (payload: { phrase: string; source_mode: SourceMode; import_id?: string | null }) =>
    requestJson<{ run_id: string; status: string; current_stage: string }>("/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  listRuns: (limit = 20, offset = 0) =>
    requestJson<SearchRunsListResponse>(`/runs?limit=${limit}&offset=${offset}`),

  getRun: (runId: string) => requestJson<SearchRunDetail>(`/runs/${runId}`),

  retryRun: (runId: string) =>
    requestJson<{ run_id: string; status: string }>(`/runs/${runId}/retry`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ from_stage: "failed_stage" }),
    }),

  deleteRun: (runId: string) =>
    requestJson<void>(`/runs/${runId}`, { method: "DELETE" }),

  getRunPosts: (runId: string) => requestJson<RunPostsResponse>(`/runs/${runId}/posts`),

  analyzeRun: (runId: string) =>
    requestJson<{ ranking_version_id: string; version_tag: string; run_status: string }>(
      `/runs/${runId}/analyze`,
      { method: "POST" }
    ),

  getRunResults: (runId: string, params?: Record<string, string>) => {
    const qs = params ? "?" + new URLSearchParams(params).toString() : "";
    return requestJson<RunResultsResponse>(`/runs/${runId}/results${qs}`);
  },

  downloadExport: async (runId: string, format: "csv" | "json") => {
    const res = await fetch(`${API_BASE}/runs/${runId}/export/${format}`);
    if (!res.ok) {
      let msg = `Export failed (${res.status})`;
      try {
        const body = await res.json();
        msg = body.detail?.message ?? msg;
      } catch {
        // ignore
      }
      throw new ApiError(res.status, "EXPORT_FAILED", msg);
    }
    const disposition = res.headers.get("Content-Disposition") ?? "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : `edxso_run_${runId.slice(0, 8)}.${format}`;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    return filename;
  },
};

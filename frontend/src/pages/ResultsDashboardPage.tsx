import React, { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  Eye,
  FileJson,
  Info,
  Search,
} from "lucide-react";
import { api, ApiError } from "../api/client";
import { ProfileDetailDrawer } from "../components/ProfileDetailDrawer";
import { StatusBadge, variantForStatus } from "../components/StatusBadge";
import type { RankedPerson, RunResultsResponse, SearchRunSummary } from "../types/api";

const INDICATOR_LABELS: Record<string, string> = {
  leadership: "Leadership",
  consulting: "Consulting",
  relationships: "Decision-Makers",
  entrepreneurship: "Entrepreneurship",
  commercial: "K12 B2B",
  semantic: "Semantic",
};

const ASSESSMENT_LABELS: Record<string, string> = {
  SUFFICIENTLY_ASSESSED: "Sufficiently Assessed",
  PARTIALLY_ASSESSED: "Partially Assessed",
  INSUFFICIENT_EVIDENCE: "Insufficient Evidence",
};

export const ResultsDashboardPage: React.FC = () => {
  const { runId: routeRunId } = useParams<{ runId: string }>();
  const navigate = useNavigate();

  const [runsList, setRunsList] = useState<SearchRunSummary[]>([]);
  const [activeRunId, setActiveRunId] = useState<string | null>(routeRunId ?? null);
  const [loadingRuns, setLoadingRuns] = useState<boolean>(true);
  const [loadingResults, setLoadingResults] = useState<boolean>(false);
  const [data, setData] = useState<RunResultsResponse | null>(null);
  const [selected, setSelected] = useState<RankedPerson | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [exportMsg, setExportMsg] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<boolean>(false);
  const [showGuide, setShowGuide] = useState<boolean>(false);

  // Filters
  const [query, setQuery] = useState("");
  const [personaFilter, setPersonaFilter] = useState("");
  const [confidenceFilter, setConfidenceFilter] = useState("");
  const [minScore, setMinScore] = useState("");
  const [includeProvisional, setIncludeProvisional] = useState(true);
  const [sortBy, setSortBy] = useState<"score" | "coverage" | "breadth" | "name">("score");

  useEffect(() => {
    let cancelled = false;
    setLoadingRuns(true);
    api
      .listRuns(20, 0)
      .then((res) => {
        if (cancelled) return;
        setRunsList(res.items);
        if (routeRunId) {
          setActiveRunId(routeRunId);
        } else {
          const completed = res.items.find((r) => r.status === "completed") ?? res.items[0];
          setActiveRunId(completed ? completed.run_id : null);
        }
      })
      .catch((err) => {
        if (cancelled) return;
        setError(
          err instanceof ApiError
            ? `${err.errorCode}: ${err.message}`
            : "Failed to load search runs."
        );
      })
      .finally(() => {
        if (!cancelled) setLoadingRuns(false);
      });
    return () => {
      cancelled = true;
    };
  }, [routeRunId]);

  const loadResults = useCallback(async () => {
    if (!activeRunId) return;
    setError(null);
    setLoadingResults(true);
    try {
      const params: Record<string, string> = {
        include_provisional: includeProvisional ? "true" : "false",
      };
      if (personaFilter) params.persona_indicator = personaFilter;
      if (confidenceFilter) params.confidence = confidenceFilter;
      if (minScore) params.min_score = minScore;
      const res = await api.getRunResults(activeRunId, params);
      setData(res);
    } catch (err) {
      setData(null);
      setError(
        err instanceof ApiError
          ? `${err.errorCode}: ${err.message}`
          : "Failed to load results."
      );
    } finally {
      setLoadingResults(false);
    }
  }, [activeRunId, personaFilter, confidenceFilter, minScore, includeProvisional]);

  useEffect(() => {
    loadResults();
  }, [loadResults]);

  const handleCopyRunId = async (runId: string) => {
    try {
      await navigator.clipboard.writeText(runId);
      setCopiedId(true);
      setTimeout(() => setCopiedId(false), 2000);
    } catch {
      setCopiedId(false);
    }
  };

  const handleSelectRun = (nextRunId: string) => {
    if (!nextRunId) return;
    setActiveRunId(nextRunId);
    navigate(`/runs/${nextRunId}/results`);
  };

  const handleExport = async (format: "csv" | "json") => {
    if (!activeRunId) return;
    setExportMsg(null);
    setError(null);
    try {
      const filename = await api.downloadExport(activeRunId, format);
      setExportMsg(`Exported ${filename}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Export failed.");
    }
  };

  const filterAndSort = (items: RankedPerson[]): RankedPerson[] => {
    const q = query.trim().toLowerCase();
    const filtered = q
      ? items.filter((item) => {
          const p = item.person;
          return (
            p.full_name.toLowerCase().includes(q) ||
            (p.current_role || "").toLowerCase().includes(q) ||
            (p.organisation || "").toLowerCase().includes(q) ||
            (p.headline || "").toLowerCase().includes(q)
          );
        })
      : items;

    return [...filtered].sort((a, b) => {
      if (sortBy === "name") return a.person.full_name.localeCompare(b.person.full_name);
      if (sortBy === "coverage") return b.evidence_coverage - a.evidence_coverage;
      if (sortBy === "breadth") return b.person.engagement_breadth - a.person.engagement_breadth;
      const sa = a.relevance_score ?? -1;
      const sb = b.relevance_score ?? -1;
      return sb - sa;
    });
  };

  const renderGroup = (
    title: string,
    subtitle: string,
    rows: RankedPerson[],
    startRank: number
  ) => (
    <div className="edxso-card overflow-hidden">
      <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          <p className="text-xs text-slate-500">{subtitle}</p>
        </div>
        <StatusBadge label={`${rows.length} ${rows.length === 1 ? "profile" : "profiles"}`} variant="neutral" />
      </div>
      {rows.length === 0 ? (
        <div className="p-5 text-sm text-slate-500">
          No profiles in this group match the current filters.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs sm:text-sm">
            <thead className="bg-slate-50 text-[11px] font-semibold text-slate-600 uppercase">
              <tr>
                <th className="px-2.5 py-2.5 text-left">Rank</th>
                <th className="px-2.5 py-2.5 text-left">Name</th>
                <th className="px-2.5 py-2.5 text-left">Role & Organisation</th>
                <th className="px-2.5 py-2.5 text-left">Location</th>
                <th className="px-2.5 py-2.5 text-left">Indicators</th>
                <th className="px-2.5 py-2.5 text-right">Score</th>
                <th className="px-2.5 py-2.5 text-right">Cov</th>
                <th className="px-2.5 py-2.5 text-left">Confidence</th>
                <th className="px-2.5 py-2.5 text-right">Breadth</th>
                <th className="px-2.5 py-2.5 text-left">Status</th>
                <th className="px-2.5 py-2.5 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {rows.map((item, idx) => {
                const indicators = Array.from(
                  new Set(
                    item.evidence_claims
                      .filter((c) => c.validation_status === "VERIFIED")
                      .map((c) => c.criterion_key)
                  )
                );
                return (
                  <tr key={item.person.person_id} className="hover:bg-slate-50">
                    <td className="px-2 py-2.5 text-slate-500 font-medium">
                      {item.relevance_score !== null ? `#${startRank + idx}` : "—"}
                    </td>
                    <td className="px-2 py-2.5 max-w-[140px]">
                      <div className="font-medium text-slate-900 truncate">
                        {item.person.full_name}
                      </div>
                      <div className="text-xs text-slate-500 truncate">
                        {item.person.headline || "No headline"}
                      </div>
                    </td>
                    <td className="px-2 py-2.5 max-w-[140px]">
                      <div className="text-slate-800 truncate">
                        {item.person.current_role || "Not disclosed"}
                      </div>
                      <div className="text-xs text-slate-500 truncate">
                        {item.person.organisation || "—"}
                      </div>
                    </td>
                    <td className="px-2 py-2.5 text-slate-600 text-xs whitespace-nowrap">
                      {item.person.location || "—"}
                    </td>
                    <td className="px-2.5 py-2.5">
                      <div className="flex flex-wrap gap-1">
                        {indicators.length > 0 ? (
                          indicators.map((ind) => (
                            <StatusBadge
                              key={ind}
                              label={INDICATOR_LABELS[ind] || ind}
                              variant="blue"
                            />
                          ))
                        ) : (
                          <span className="text-xs text-slate-400">None</span>
                        )}
                      </div>
                    </td>
                    <td className="px-2.5 py-2.5 text-right font-semibold text-slate-900 whitespace-nowrap">
                      {item.relevance_score !== null
                        ? item.relevance_score.toFixed(1)
                        : "NULL"}
                    </td>
                    <td className="px-2.5 py-2.5 text-right text-slate-700 whitespace-nowrap">
                      {Math.round(item.evidence_coverage * 100)}%
                    </td>
                    <td className="px-2.5 py-2.5 whitespace-nowrap">
                      <StatusBadge
                        label={item.operational_confidence}
                        variant={variantForStatus(item.operational_confidence)}
                      />
                    </td>
                    <td className="px-2.5 py-2.5 text-right text-slate-700 whitespace-nowrap">
                      {item.person.engagement_breadth}/{data?.posts.length ?? 0}
                    </td>
                    <td className="px-2.5 py-2.5">
                      <div className="flex flex-col gap-1">
                        <StatusBadge
                          label={
                            ASSESSMENT_LABELS[item.assessment_status] ||
                            item.assessment_status
                          }
                          variant={variantForStatus(item.assessment_status)}
                        />
                        {item.analysis_mode === "embedding_fallback" && (
                          <StatusBadge label="Embedding Fallback" variant="amber" />
                        )}
                      </div>
                    </td>
                    <td className="px-2.5 py-2.5 text-right whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => setSelected(item)}
                        className="edxso-btn-secondary py-1 px-2 text-xs"
                        aria-label={`Inspect ${item.person.full_name}`}
                      >
                        <Eye className="w-3.5 h-3.5" /> Inspect
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );

  if (loadingRuns && !activeRunId) {
    return (
      <div className="edxso-card p-6 text-sm text-slate-600">
        Loading search runs...
      </div>
    );
  }

  if (!activeRunId) {
    return (
      <div className="space-y-4">
        {error && (
          <div className="p-3 rounded bg-red-50 border border-red-200 text-sm text-red-800">
            {error}
          </div>
        )}
        <div className="edxso-card p-6 text-sm text-slate-600">
          No ranked search runs found.{" "}
          <button
            type="button"
            onClick={() => navigate("/")}
            className="text-brand-600 font-medium hover:underline"
          >
            Start a discovery run
          </button>
          .
        </div>
      </div>
    );
  }

  const supported = data ? filterAndSort(data.supported_people) : [];
  const provisional = data ? filterAndSort(data.provisional_people) : [];
  const insufficient = data ? filterAndSort(data.insufficient_people) : [];

  const totalUniquePeople = data
    ? data.supported_people.length +
      data.provisional_people.length +
      data.insufficient_people.length
    : 0;
  const enrichedProfilesCount = data
    ? [
        ...data.supported_people,
        ...data.provisional_people,
        ...data.insufficient_people,
      ].filter((p) => p.person.profile_completeness > 0 || p.person.enriched_at !== null)
        .length
    : 0;

  return (
    <div className="space-y-5">
      {/* Run Selector & Search Summary */}
      <div className="edxso-card p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold text-slate-900">
                {data ? `“${data.run.phrase}”` : "Loading Run Results..."}
              </h2>
              {data && (
                <>
                  <StatusBadge
                    label={data.run.status}
                    variant={variantForStatus(data.run.status)}
                  />
                  <StatusBadge
                    label={`Mode: ${data.run.source_mode}`}
                    variant="neutral"
                  />
                  {data.run.data_source_record && (
                    <StatusBadge
                      label={data.run.data_source_record.provenance_status}
                      variant={variantForStatus(
                        data.run.data_source_record.provenance_status
                      )}
                    />
                  )}
                  <StatusBadge
                    label={`Rubric: ${data.ranking_version.rubric_version}`}
                    variant="neutral"
                  />
                </>
              )}
            </div>

            {data && (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
                <span className="inline-flex items-center gap-1.5">
                  Run ID: <code className="bg-slate-100 px-1.5 py-0.5 rounded">{data.run.run_id}</code>
                  <button
                    type="button"
                    onClick={() => handleCopyRunId(data.run.run_id)}
                    className="inline-flex items-center gap-1 text-brand-600 hover:underline"
                    aria-label="Copy Run ID"
                  >
                    {copiedId ? (
                      <>
                        <Check className="w-3 h-3" /> Copied
                      </>
                    ) : (
                      <>
                        <Copy className="w-3 h-3" /> Copy
                      </>
                    )}
                  </button>
                </span>
                <span>
                  Completed:{" "}
                  <strong>
                    {data.run.completed_at
                      ? new Date(data.run.completed_at).toLocaleString()
                      : new Date(data.run.created_at).toLocaleString()}
                  </strong>
                </span>
                <span>
                  Models:{" "}
                  <strong>
                    {data.ranking_version.embedding_model_id} +{" "}
                    {data.ranking_version.llm_model}
                  </strong>
                </span>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {runsList.length > 0 && (
              <select
                value={activeRunId}
                onChange={(e) => handleSelectRun(e.target.value)}
                className="edxso-input text-xs py-1.5 max-w-[260px]"
                aria-label="Select Search Run"
              >
                {runsList.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.phrase} ({r.status}) — {r.run_id.slice(0, 8)}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              onClick={() => handleExport("csv")}
              disabled={!data}
              className="edxso-btn-secondary"
            >
              <Download className="w-4 h-4" /> Export CSV
            </button>
            <button
              type="button"
              onClick={() => handleExport("json")}
              disabled={!data}
              className="edxso-btn-secondary"
            >
              <FileJson className="w-4 h-4" /> Export JSON
            </button>
          </div>
        </div>

        {/* 6 Key Metrics */}
        {data && (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 pt-2 border-t border-slate-200">
            <div className="rounded-md bg-slate-50 border border-slate-200 p-3">
              <div className="text-[11px] font-medium text-slate-500 uppercase">
                Posts Analyzed
              </div>
              <div className="text-xl font-semibold text-slate-900 mt-0.5">
                {data.posts.length}
              </div>
            </div>
            <div className="rounded-md bg-slate-50 border border-slate-200 p-3">
              <div className="text-[11px] font-medium text-slate-500 uppercase">
                Unique People
              </div>
              <div className="text-xl font-semibold text-slate-900 mt-0.5">
                {totalUniquePeople}
              </div>
            </div>
            <div className="rounded-md bg-slate-50 border border-slate-200 p-3">
              <div className="text-[11px] font-medium text-slate-500 uppercase">
                Enriched Profiles
              </div>
              <div className="text-xl font-semibold text-slate-900 mt-0.5">
                {enrichedProfilesCount}
              </div>
            </div>
            <div className="rounded-md bg-emerald-50 border border-emerald-200 p-3">
              <div className="text-[11px] font-medium text-emerald-700 uppercase">
                Supported (&ge;50% Cov)
              </div>
              <div className="text-xl font-semibold text-emerald-900 mt-0.5">
                {data.supported_people.length}
              </div>
            </div>
            <div className="rounded-md bg-amber-50 border border-amber-200 p-3">
              <div className="text-[11px] font-medium text-amber-700 uppercase">
                Provisional (&lt;50%)
              </div>
              <div className="text-xl font-semibold text-amber-900 mt-0.5">
                {data.provisional_people.length}
              </div>
            </div>
            <div className="rounded-md bg-slate-50 border border-slate-200 p-3">
              <div className="text-[11px] font-medium text-slate-600 uppercase">
                Insufficient Evidence
              </div>
              <div className="text-xl font-semibold text-slate-900 mt-0.5">
                {data.insufficient_people.length}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Provenance Disclosures */}
      {data && data.run.data_source_record?.provenance_status === "SYNTHETIC" && (
        <div className="p-3 rounded-md bg-amber-50 border border-amber-200 text-xs text-amber-900">
          <strong>SYNTHETIC DEMONSTRATION DATA:</strong> These results use synthetic demo fixtures (not real LinkedIn profiles) and carry operational confidence <code>N/A</code>.
        </div>
      )}
      {data && data.run.data_source_record?.provenance_status === "USER_ATTESTED" && (
        <div className="p-3 rounded-md bg-amber-50 border border-amber-200 text-xs text-amber-900">
          <strong>USER-SUPPLIED DATA:</strong> These records were uploaded via manual import; claims are <code>SOURCE_GROUNDED</code> (source-asserted), not independently verified.
        </div>
      )}

      {/* HR Methodology & Trust Guide */}
      <div className="edxso-card px-4 py-3">
        <button
          type="button"
          onClick={() => setShowGuide((v) => !v)}
          className="w-full flex items-center justify-between text-xs font-medium text-slate-700 hover:text-slate-900"
        >
          <span className="inline-flex items-center gap-1.5">
            <Info className="w-4 h-4 text-brand-600" />
            How Ranking, Evidence Coverage, and Confidence Work
          </span>
          <span className="text-brand-600">{showGuide ? "Hide" : "Show"}</span>
        </button>
        {showGuide && (
          <div className="mt-3 pt-3 border-t border-slate-200 grid grid-cols-1 md:grid-cols-3 gap-4 text-xs text-slate-600">
            <div>
              <div className="font-semibold text-slate-800 mb-1">6-Criterion Weighted Score</div>
              <p>
                Scores (0–100) reflect School Leadership &amp; Ownership (25%), Multi-School Consulting (25%),
                Decision-Maker Relationships (15%), Education Entrepreneurship (15%), K12 B2B Commercial (10%),
                and Semantic Profile Relevance (10%). Missing criteria are marked <code>NOT_ASSESSABLE</code>, never 0.
              </p>
            </div>
            <div>
              <div className="font-semibold text-slate-800 mb-1">Coverage vs. Operational Confidence</div>
              <p>
                <strong>Evidence Coverage</strong> shows what share of the 100% rubric weight had assessable profile text.
                Profiles under 50% coverage are marked <strong>Provisional</strong>. <strong>Confidence</strong> (<code>HIGH</code> / <code>MODERATE</code> / <code>LOW</code> / <code>N/A</code>) reflects source provenance and claim grounding, not a statistical probability.
              </p>
            </div>
            <div>
              <div className="font-semibold text-slate-800 mb-1">Insufficient Evidence (NULL)</div>
              <p>
                When no criteria can be assessed from available profile data, the relevance score is <code>NULL</code> rather than <code>0</code> so incomplete profiles are never mislabelled as irrelevant.
              </p>
            </div>
          </div>
        )}
      </div>

      {exportMsg && (
        <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200 text-xs text-emerald-800">
          {exportMsg}
        </div>
      )}
      {error && (
        <div className="p-3 rounded bg-red-50 border border-red-200 text-sm text-red-800 flex flex-wrap items-center justify-between gap-2">
          <span>{error}</span>
          {activeRunId && (
            <button
              type="button"
              onClick={() => navigate(`/runs/${activeRunId}/progress`)}
              className="edxso-btn-secondary text-xs py-1 px-2.5"
            >
              Open Run Progress
            </button>
          )}
        </div>
      )}
      {loadingResults && !data && (
        <div className="edxso-card p-6 text-sm text-slate-600">
          Loading ranked results...
        </div>
      )}

      {/* Filter Bar */}
      <div className="edxso-card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        <div className="lg:col-span-2 relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by name, role, or organisation..."
            className="edxso-input pl-9"
          />
        </div>
        <select
          value={personaFilter}
          onChange={(e) => setPersonaFilter(e.target.value)}
          className="edxso-input"
          aria-label="Filter by indicator"
        >
          <option value="">All Indicators</option>
          <option value="leadership">Leadership &amp; Ownership</option>
          <option value="consulting">Consulting &amp; Advisory</option>
          <option value="relationships">Decision-Maker Ties</option>
          <option value="entrepreneurship">Education Entrepreneurship</option>
          <option value="commercial">K12 B2B Commercial</option>
        </select>
        <select
          value={confidenceFilter}
          onChange={(e) => setConfidenceFilter(e.target.value)}
          className="edxso-input"
          aria-label="Filter by confidence"
        >
          <option value="">All Confidence Tiers</option>
          <option value="HIGH">HIGH</option>
          <option value="MODERATE">MODERATE</option>
          <option value="LOW">LOW</option>
          <option value="N/A">N/A (Demo)</option>
        </select>
        <input
          type="number"
          min={0}
          max={100}
          value={minScore}
          onChange={(e) => setMinScore(e.target.value)}
          placeholder="Min score"
          className="edxso-input"
        />
        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
          className="edxso-input"
          aria-label="Sort results"
        >
          <option value="score">Sort: Relevance Score</option>
          <option value="coverage">Sort: Evidence Coverage</option>
          <option value="breadth">Sort: Engagement Breadth</option>
          <option value="name">Sort: Name (A–Z)</option>
        </select>
        <label className="flex items-center gap-2 text-xs text-slate-700 sm:col-span-2 lg:col-span-6">
          <input
            type="checkbox"
            checked={includeProvisional}
            onChange={(e) => setIncludeProvisional(e.target.checked)}
          />
          Include Provisional &amp; Insufficient Evidence groups
        </label>
      </div>

      {/* Ranked Influencer Groups */}
      {data && (
        <div className="space-y-5">
          {renderGroup(
            "Sufficiently Supported Matches",
            "Evidence Coverage >= 50%",
            supported,
            1
          )}
          {includeProvisional &&
            renderGroup(
              "Provisional Matches",
              "Evidence Coverage < 50% — Interpret cautiously",
              provisional,
              supported.length + 1
            )}
          {includeProvisional &&
            renderGroup(
              "Insufficient Evidence",
              "relevance_score = NULL (not treated as zero irrelevance)",
              insufficient,
              supported.length + provisional.length + 1
            )}

          {/* Discovered / Source Posts Traceability */}
          <div className="edxso-card overflow-hidden">
            <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Source Posts Analyzed ({data.posts.length})
                </h3>
                <p className="text-xs text-slate-500">
                  Posts from which commenters were extracted and deduplicated
                </p>
              </div>
              <button
                type="button"
                onClick={() => navigate(`/runs/${data.run.run_id}/posts`)}
                className="text-xs font-medium text-brand-600 hover:underline inline-flex items-center gap-1"
              >
                Full Posts View <ExternalLink className="w-3 h-3" />
              </button>
            </div>
            <ul className="divide-y divide-slate-200 bg-white">
              {data.posts.map((post, i) => (
                <li key={post.post_id} className="px-5 py-3 text-xs flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1 max-w-3xl">
                    <div className="font-medium text-slate-900">
                      Post #{i + 1}: {post.author_name || "Unknown Author"}{" "}
                      <span className="font-normal text-slate-500">
                        ({post.canonical_url || post.demo_reference || post.post_id})
                      </span>
                    </div>
                    {post.snippet && <p className="text-slate-600">{post.snippet}</p>}
                  </div>
                  <StatusBadge label={`${post.commenter_count} commenters`} variant="neutral" />
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      <ProfileDetailDrawer item={selected} onClose={() => setSelected(null)} />
    </div>
  );
};

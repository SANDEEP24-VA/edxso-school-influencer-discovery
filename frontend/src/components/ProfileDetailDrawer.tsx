import React from "react";
import { X } from "lucide-react";
import type { RankedPerson } from "../types/api";
import { StatusBadge, variantForStatus } from "./StatusBadge";

const CRITERION_LABELS: Record<string, string> = {
  leadership: "School leadership & ownership",
  consulting: "Multi-school consulting & advisory",
  relationships: "School decision-maker relationships",
  entrepreneurship: "Education entrepreneurship",
  commercial: "K12 B2B commercial relevance",
  semantic: "Semantic professional relevance",
};

export const ProfileDetailDrawer: React.FC<{
  item: RankedPerson | null;
  onClose: () => void;
}> = ({ item, onClose }) => {
  if (!item) return null;
  const { person } = item;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label={`Profile Intelligence: ${person.full_name}`}
    >
      <div className="fixed inset-0 bg-slate-900/40" onClick={onClose} />
      <div className="relative z-10 w-full max-w-2xl bg-white h-full overflow-y-auto shadow-xl border-l border-slate-200 p-6 space-y-6">
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 pb-4">
          <div>
            <h2 className="text-xl font-semibold text-slate-900">{person.full_name}</h2>
            <p className="text-sm text-slate-600 mt-0.5">
              {person.current_role || "Role not disclosed"}
              {person.organisation ? ` · ${person.organisation}` : ""}
            </p>
            <div className="flex flex-wrap gap-2 mt-2">
              <StatusBadge label={person.provenance_status} variant={variantForStatus(person.provenance_status)} />
              <StatusBadge label={`Confidence: ${item.operational_confidence}`} variant={variantForStatus(item.operational_confidence)} />
              <StatusBadge label={item.assessment_status} variant={variantForStatus(item.assessment_status)} />
              {item.is_provisional && <StatusBadge label="Provisional Evidence" variant="amber" />}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-md text-slate-500 hover:bg-slate-100"
            aria-label="Close profile drawer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Explanation Summary */}
        <section className="bg-slate-50 border border-slate-200 rounded-md p-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1">
            Match Explanation
          </h3>
          <p className="text-sm text-slate-800">{item.explanation}</p>
          <div className="mt-2 text-xs text-slate-600 flex flex-wrap gap-4">
            <span>
              Relevance Score:{" "}
              <strong>{item.relevance_score !== null ? `${item.relevance_score.toFixed(1)} / 100` : "NULL (Insufficient Evidence)"}</strong>
            </span>
            <span>Evidence Coverage: <strong>{Math.round(item.evidence_coverage * 100)}%</strong></span>
            <span>Analysis Mode: <strong>{item.analysis_mode}</strong></span>
          </div>
        </section>

        {/* Professional Info */}
        <section>
          <h3 className="text-sm font-semibold text-slate-900 mb-2">Professional Information</h3>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs text-slate-500">Location</dt>
              <dd className="text-slate-800">{person.location || "Not disclosed"}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Profile Reference</dt>
              <dd className="text-slate-800 truncate">
                {person.canonical_profile_url ? (
                  <a
                    href={person.canonical_profile_url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-brand-600 hover:underline"
                  >
                    {person.canonical_profile_url}
                  </a>
                ) : (
                  person.demo_reference || "Not available"
                )}
              </dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs text-slate-500">Headline</dt>
              <dd className="text-slate-800">{person.headline || "Not disclosed"}</dd>
            </div>
          </dl>
        </section>

        {/* Six-Criterion Relevance Breakdown */}
        <section>
          <h3 className="text-sm font-semibold text-slate-900 mb-2">6-Criterion Relevance Breakdown</h3>
          <div className="border border-slate-200 rounded-md divide-y divide-slate-200">
            {Object.entries(item.criterion_assessments).map(([key, c]) => (
              <div key={key} className="p-3 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-slate-800">
                    {CRITERION_LABELS[key] || key} ({c.weight}%)
                  </span>
                  <div className="flex items-center gap-2">
                    <StatusBadge
                      label={c.assessment_status === "ASSESSED" ? `${c.rating ?? 0} / 5` : "NOT_ASSESSABLE"}
                      variant={c.assessment_status === "ASSESSED" ? "blue" : "neutral"}
                    />
                  </div>
                </div>
                <p className="text-xs text-slate-500 mt-1">{c.sufficiency_reason}</p>
                {c.supporting_text && (
                  <p className="text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded px-2 py-1 mt-1.5">
                    Evidence: &ldquo;{c.supporting_text}&rdquo;
                  </p>
                )}
              </div>
            ))}
          </div>
        </section>

        {/* Verified Evidence Claims */}
        <section>
          <h3 className="text-sm font-semibold text-slate-900 mb-2">
            Source-Linked Evidence Claims ({item.evidence_claims.length})
          </h3>
          {item.evidence_claims.length === 0 ? (
            <p className="text-xs text-slate-500">No verified indicator claims extracted.</p>
          ) : (
            <ul className="space-y-2">
              {item.evidence_claims.map((ec) => (
                <li key={ec.claim_id} className="text-xs border border-slate-200 rounded p-2.5 bg-slate-50">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-800">{ec.criterion_key}: {ec.claim}</span>
                    <StatusBadge label={ec.validation_status} variant={variantForStatus(ec.validation_status)} />
                  </div>
                  <div className="text-slate-600 mt-1">
                    Field: <code>{ec.source_field}</code> · Trust:{" "}
                    <strong>{ec.claim_trust_level || "SOURCE_GROUNDED"}</strong> ({ec.provenance_status || "SOURCE_ASSERTED"})
                    {ec.requires_review && " · Needs Review"}
                    {" · "}Span: &ldquo;{ec.supporting_text}&rdquo;
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Associated Posts */}
        <section>
          <h3 className="text-sm font-semibold text-slate-900 mb-2">
            Associated Posts ({person.linked_posts.length})
          </h3>
          <ul className="space-y-1.5 text-xs">
            {person.linked_posts.map((lp) => (
              <li key={lp.post_id} className="flex items-center justify-between border border-slate-200 rounded px-3 py-2">
                <span className="truncate text-slate-700">
                  {lp.canonical_url || lp.demo_reference || lp.post_id}
                </span>
                <StatusBadge label="Commented" variant="blue" />
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
};

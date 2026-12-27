import React from "react";

type Variant = "neutral" | "blue" | "green" | "amber" | "red" | "purple";

const STYLES: Record<Variant, string> = {
  neutral: "bg-slate-100 text-slate-700 border-slate-200",
  blue: "bg-blue-50 text-blue-700 border-blue-200",
  green: "bg-emerald-50 text-emerald-700 border-emerald-200",
  amber: "bg-amber-50 text-amber-800 border-amber-200",
  red: "bg-red-50 text-red-700 border-red-200",
  purple: "bg-indigo-50 text-indigo-700 border-indigo-200",
};

export const StatusBadge: React.FC<{ label: string; variant?: Variant }> = ({
  label,
  variant = "neutral",
}) => (
  <span
    className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded border ${STYLES[variant]}`}
  >
    {label}
  </span>
);

export function variantForStatus(status: string): Variant {
  switch (status) {
    case "completed":
    case "AVAILABLE":
    case "HIGH":
    case "VERIFIED":
    case "SUFFICIENTLY_ASSESSED":
      return "green";
    case "READY_FOR_ANALYSIS":
    case "running":
    case "queued":
      return "blue";
    case "PARTIALLY_ASSESSED":
    case "MODERATE":
    case "USER_ATTESTED":
    case "SYNTHETIC":
    case "MISSING":
    case "DISABLED":
      return "amber";
    case "failed":
    case "LOW":
    case "UNAVAILABLE":
    case "REJECTED_UNGROUNDED":
      return "red";
    default:
      return "neutral";
  }
}

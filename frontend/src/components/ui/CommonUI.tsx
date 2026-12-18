import React from "react";

export type BadgeTone = "red" | "amber" | "green" | "blue" | "slate";

const TONE_CLASSES: Record<BadgeTone, string> = {
  red: "bg-red-100 text-red-800 border-red-200",
  amber: "bg-amber-100 text-amber-800 border-amber-200",
  green: "bg-emerald-100 text-emerald-800 border-emerald-200",
  blue: "bg-blue-100 text-blue-800 border-blue-200",
  slate: "bg-slate-100 text-slate-700 border-slate-200",
};

export function StatusBadge({
  label,
  tone = "slate",
}: {
  label: string;
  tone?: BadgeTone;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-wide ${TONE_CLASSES[tone]}`}
    >
      {label}
    </span>
  );
}

export function ProvenanceBadge({
  source,
  freshness,
}: {
  source?: string | null;
  freshness?: string | null;
}) {
  const src = source || "UNKNOWN";
  const srcTone: BadgeTone =
    src === "LIVE"
      ? "green"
      : src === "MANUAL"
        ? "blue"
        : src === "SIMULATED"
          ? "amber"
          : "slate";

  const freshTone: BadgeTone =
    freshness === "FRESH"
      ? "green"
      : freshness === "AGING"
        ? "amber"
        : freshness === "STALE"
          ? "red"
          : "slate";

  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <StatusBadge label={src} tone={srcTone} />
      {freshness ? <StatusBadge label={freshness} tone={freshTone} /> : null}
    </span>
  );
}

export function MetricCard({
  title,
  value,
  subtitle,
  tone = "blue",
}: {
  title: string;
  value: string | number;
  subtitle?: string;
  tone?: BadgeTone;
}) {
  const accent: Record<BadgeTone, string> = {
    red: "border-l-red-600",
    amber: "border-l-amber-500",
    green: "border-l-emerald-600",
    blue: "border-l-blue-600",
    slate: "border-l-slate-500",
  };
  return (
    <div
      className={`rounded-lg border border-slate-200 border-l-4 bg-white p-4 shadow-sm ${accent[tone]}`}
    >
      <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
        {title}
      </p>
      <p className="mt-1 text-2xl font-bold text-slate-900">{value}</p>
      {subtitle ? <p className="mt-1 text-xs text-slate-500">{subtitle}</p> : null}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 border-b border-slate-200 pb-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-xl font-bold text-slate-900 sm:text-2xl">{title}</h1>
        {subtitle ? <p className="mt-1 text-sm text-slate-600">{subtitle}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function LoadingState({ message = "Loading operational data..." }: { message?: string }) {
  return (
    <div
      role="status"
      className="flex items-center justify-center rounded-lg border border-slate-200 bg-white p-8 text-sm text-slate-600"
    >
      <span className="mr-2 h-4 w-4 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
      {message}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"
    >
      <p className="font-semibold">Unable to load data</p>
      <p className="mt-1">{message}</p>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded bg-red-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-800"
        >
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({
  title = "No records found",
  description,
}: {
  title?: string;
  description?: string;
}) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
      <p className="text-sm font-semibold text-slate-800">{title}</p>
      {description ? <p className="mt-1 text-xs text-slate-500">{description}</p> : null}
    </div>
  );
}

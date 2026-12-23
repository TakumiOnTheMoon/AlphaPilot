"use client";

import { qualityStatusMeta } from "@/lib/format";

export function LoadingState({ label = "加载中…" }: { label?: string }) {
  return (
    <div data-testid="loading" className="py-10 text-center text-sm text-slate-500">
      {label}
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
      data-testid="error-state"
      className="rounded-lg border border-red-200 bg-red-50 p-6 text-center dark:border-red-900 dark:bg-red-950"
    >
      <p className="font-medium text-red-700 dark:text-red-300">加载失败</p>
      <p className="mt-1 text-sm text-red-600 dark:text-red-400">{message}</p>
      <p className="mt-2 text-xs text-slate-500">
        请确认后端仍在运行（默认 http://localhost:8000）且已执行 seed。
      </p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded bg-red-600 px-3 py-1 text-sm text-white"
        >
          重试
        </button>
      )}
    </div>
  );
}

export function EmptyState({ message, hint }: { message: string; hint?: string }) {
  return (
    <div
      data-testid="empty-state"
      className="rounded-lg border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-slate-700"
    >
      <p>{message}</p>
      {hint && <p className="mt-1 text-xs">{hint}</p>}
    </div>
  );
}

export function QualityBadge({ status }: { status: string | null | undefined }) {
  if (!status) return null;
  const meta = qualityStatusMeta(status);
  return (
    <span
      data-testid="quality-badge"
      className={`inline-block rounded px-1.5 py-0.5 text-xs font-medium ${meta.className}`}
    >
      {meta.label}
    </span>
  );
}

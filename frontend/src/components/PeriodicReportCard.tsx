"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { DURATIONS_MS } from "@/lib/motion";
import {
  ApiError,
  exportPeriodicReportMd,
  postNotificationDispatch,
  postPeriodicReportPreview,
  type PeriodicReportResponse,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

/** U18: weekly/monthly review report card (preview, copy, download, push). */
export default function PeriodicReportCard() {
  const [period, setPeriod] = useState<"weekly" | "monthly">("weekly");
  const [report, setReport] = useState<PeriodicReportResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const copyTimer = useRef<number | null>(null);

  useEffect(() => () => {
    if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
  }, []);

  const load = useCallback(async (p: "weekly" | "monthly") => {
    setBusy(true);
    setError(null);
    try {
      setReport(await postPeriodicReportPreview({ period: p }));
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load(period);
  }, [period, load]);

  async function onCopy() {
    if (!report) return;
    try {
      await navigator.clipboard?.writeText(report.markdown_report);
      setNotice("已复制 Markdown 复盘报告");
      setCopied(true);
      if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopied(false), DURATIONS_MS.success);
    } catch {
      setError("复制失败，请使用下载");
    }
  }

  async function onDownload() {
    setBusy(true);
    setError(null);
    try {
      await exportPeriodicReportMd({ period });
      setNotice("Markdown 复盘报告已下载");
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  async function onPush() {
    if (!report) return;
    setBusy(true);
    setError(null);
    try {
      await postNotificationDispatch({
        kind: "custom",
        channels: [],
        title: report.title,
        markdown_body: report.markdown_report,
      });
      setNotice("复盘报告已推送至已启用渠道");
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      data-testid="periodic-report-card"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">周期复盘报告</h2>
        <div className="flex gap-1 rounded-full border border-slate-200 p-0.5 text-xs dark:border-white/10">
          {(["weekly", "monthly"] as const).map((p) => (
            <button
              key={p}
              type="button"
              data-testid={`periodic-report-${p}`}
              aria-pressed={period === p}
              onClick={() => setPeriod(p)}
              className={`rounded-full px-2.5 py-0.5 ${period === p ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900" : "text-slate-500"}`}
            >
              {p === "weekly" ? "周报" : "月报"}
            </button>
          ))}
        </div>
        <div className="ml-auto flex flex-wrap gap-1.5 text-xs">
          <button
            type="button"
            data-testid="periodic-copy"
            data-copied={copied ? "true" : "false"}
            disabled={busy || !report}
            onClick={() => void onCopy()}
            className="ap-press rounded border border-slate-300 px-2 py-1 disabled:opacity-40 dark:border-white/10"
          >
            {copied ? (
              <span className="ap-pop inline-flex items-center gap-1" data-testid="periodic-copy-done">
                <svg aria-hidden="true" viewBox="0 0 16 16" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="m3 8 3.5 3.5L13 5" />
                </svg>
                已复制
              </span>
            ) : (
              "一键复制"
            )}
          </button>
          <button type="button" data-testid="periodic-download" disabled={busy || !report} onClick={() => void onDownload()} className="ap-press rounded border border-slate-300 px-2 py-1 disabled:opacity-40 dark:border-white/10">
            下载 .md
          </button>
          <button type="button" data-testid="periodic-push" disabled={busy || !report} onClick={() => void onPush()} className="ap-press rounded border border-slate-300 px-2 py-1 disabled:opacity-40 dark:border-white/10">
            推送到已启用渠道
          </button>
        </div>
      </div>
      <pre
        data-testid="periodic-report-preview"
        className="max-h-60 overflow-auto rounded-lg bg-slate-50 p-3 text-[11px] leading-relaxed whitespace-pre-wrap tabular-nums dark:bg-white/[0.03]"
      >
        {report?.markdown_report ?? (busy ? "生成中…" : "暂无复盘报告")}
      </pre>
      {error && <p data-testid="periodic-error" className="mt-2 text-xs text-red-600">{error}</p>}
      {notice && <p data-testid="periodic-notice" className="mt-2 text-xs text-emerald-600">{notice}</p>}
    </section>
  );
}

"use client";

import { useState } from "react";
import {
  ApiError,
  downloadDataQualityAuditCsv,
  runDataQualityAudit,
  type DataQualityAuditResponse,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

const SEVERITY_BADGE_STYLES: Record<string, string> = {
  critical: "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-200",
  warning: "bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200",
  info: "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300",
};

interface FlatIssue {
  symbolLabel: string;
  symbolId: string;
  issueCode: string;
  severity: string;
  tradeDate: string;
  message: string;
  fixCode: string;
}

/** Phase Y Stage 4: data-quality audit panel (issue distribution + fix suggestions). */
export default function DataQualityAuditPanel() {
  const [data, setData] = useState<DataQualityAuditResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [severityFilter, setSeverityFilter] = useState("");

  async function onRun() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await runDataQualityAudit({ limit: 20, persist: true });
      setData(res);
      setNotice(`已巡检 ${res.audited_symbols} 个标的，共 ${res.total_issues} 个问题。`);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  function copyFix(fixCode: string, symbolLabel: string) {
    const text = `数据质量修复建议：${fixCode}（标的 ${symbolLabel}）`;
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      void navigator.clipboard.writeText(text);
    }
    setNotice(`已复制修复建议：${fixCode}`);
  }

  async function onExport() {
    setBusy(true);
    setError(null);
    try {
      await downloadDataQualityAuditCsv();
      setNotice("巡检 CSV 已导出。");
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  const flatIssues: FlatIssue[] =
    data?.reports.flatMap((r) =>
      r.issues
        .filter((i) => !severityFilter || i.severity === severityFilter)
        .map((i) => ({
          symbolLabel: r.code ?? r.symbol,
          symbolId: r.symbol,
          issueCode: i.code,
          severity: i.severity,
          tradeDate: i.trade_date,
          message: i.message,
          fixCode: i.fix_code,
        })),
    ) ?? [];

  return (
    <section
      data-testid="data-quality-panel"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-medium">数据质量巡检</h2>
        <button
          type="button"
          data-testid="run-data-quality-audit"
          aria-label="运行数据质量巡检"
          onClick={() => void onRun()}
          disabled={busy}
          className="ml-auto rounded bg-slate-900 px-3 py-1 text-xs text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "巡检中…" : "运行数据质量巡检"}
        </button>
        <button
          type="button"
          data-testid="export-data-quality-csv"
          aria-label="导出巡检 CSV"
          onClick={() => void onExport()}
          disabled={busy}
          className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          {busy ? "导出中…" : "导出巡检 CSV"}
        </button>
      </div>

      {error && (
        <p data-testid="dq-error" className="mb-2 text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
      {notice && (
        <p data-testid="dq-notice" className="mb-2 text-xs text-emerald-600 dark:text-emerald-400">
          {notice}
        </p>
      )}

      {!data && (
        <div
          data-testid="dq-initial-empty"
          className="rounded-lg border border-dashed border-slate-200 p-3 text-xs text-slate-500 dark:border-white/10"
        >
          <p>尚无巡检报告；可立即执行首次数据质量巡检，了解当前行情完整性。</p>
          <button
            type="button"
            data-testid="dq-empty-cta"
            onClick={() => void onRun()}
            disabled={busy}
            className="mt-2 rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
          >
            立即执行首次巡检
          </button>
        </div>
      )}

      {data && (
        <>
          <div data-testid="dq-summary" className="mb-2 flex flex-wrap items-center gap-2 text-xs">
            {Object.entries(data.summary_counts ?? {}).map(([level, count]) => (
              <span key={`sev-${level}`} className="rounded border border-slate-200 px-2 py-0.5 tabular-nums dark:border-white/10">
                {level}: {count}
              </span>
            ))}
            {Object.entries(data.by_code).map(([code, count]) => (
              <span key={code} className="rounded bg-slate-100 px-2 py-0.5 tabular-nums dark:bg-white/10">
                {code}: {count}
              </span>
            ))}
            {Object.keys(data.by_code).length === 0 && (
              <span className="text-emerald-600 dark:text-emerald-400">未发现数据质量问题</span>
            )}
          </div>

          <div className="mb-2 flex items-center gap-2">
            <label className="text-xs text-slate-500">严重级别筛选</label>
            <select
              data-testid="dq-severity-filter"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
            >
              <option value="">全部</option>
              <option value="critical">critical</option>
              <option value="warning">warning</option>
              <option value="info">info</option>
            </select>
          </div>

          {flatIssues.length === 0 ? (
            <div data-testid="dq-empty" className="text-xs text-slate-500">
              <p>无匹配问题。</p>
              <button
                type="button"
                data-testid="dq-empty-rerun"
                onClick={() => void onRun()}
                disabled={busy}
                className="mt-2 rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
              >
                立即执行首次巡检
              </button>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
              <table data-testid="dq-issues-table" className="w-full text-xs">
                <thead className="text-slate-500">
                  <tr>
                    <th className="px-2 py-1 text-left">标的</th>
                    <th className="px-2 py-1 text-left">日期</th>
                    <th className="px-2 py-1 text-left">类型</th>
                    <th className="px-2 py-1 text-left">级别</th>
                    <th className="px-2 py-1 text-left">信息</th>
                    <th className="px-2 py-1 text-left">建议</th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {flatIssues.map((i, idx) => (
                    <tr
                      key={`${i.symbolId}-${i.issueCode}-${idx}`}
                      className="border-t border-slate-100 dark:border-white/5"
                    >
                      <td className="px-2 py-1">{i.symbolLabel}</td>
                      <td className="px-2 py-1 whitespace-nowrap font-mono text-[11px] text-slate-500">
                        {i.tradeDate}
                      </td>
                      <td className="px-2 py-1 font-mono text-[11px]">{i.issueCode}</td>
                      <td className="px-2 py-1">
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[11px] ${
                            SEVERITY_BADGE_STYLES[i.severity] ?? SEVERITY_BADGE_STYLES.info
                          }`}
                        >
                          {i.severity}
                        </span>
                      </td>
                      <td className="px-2 py-1">{i.message}</td>
                      <td className="px-2 py-1">
                        <button
                          type="button"
                          data-testid="dq-copy-fix"
                          onClick={() => copyFix(i.fixCode, i.symbolLabel)}
                          className="rounded border border-slate-300 px-2 py-0.5 font-mono text-[11px] hover:bg-slate-100 dark:border-white/10 dark:hover:bg-white/[0.06]"
                        >
                          {i.fixCode}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {data.notice && <p className="mt-2 text-[11px] text-slate-500">{data.notice}</p>}
        </>
      )}
    </section>
  );
}


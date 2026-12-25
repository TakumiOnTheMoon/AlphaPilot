"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ApiError,
  exportAnalyticsLeaderboardCsv,
  fetchAnalyticsLeaderboard,
  type AnalyticsLeaderboardResponse,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmt(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toFixed(digits);
}

function signedClass(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "text-slate-400";
  if (value > 0) return "text-emerald-600 dark:text-emerald-400";
  if (value < 0) return "text-red-500 dark:text-red-400";
  return "";
}

const SORT_OPTIONS = [
  { value: "trend_score", label: "趋势评分" },
  { value: "sharpe", label: "夏普比率" },
  { value: "annualized_volatility", label: "年化波动率" },
  { value: "max_drawdown", label: "最大回撤" },
  { value: "beta", label: "Beta" },
];

/** F02: cross-symbol analytics leaderboard (latest snapshot per symbol). */
export default function AnalyticsLeaderboard() {
  const [sortBy, setSortBy] = useState("trend_score");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [tag, setTag] = useState("");
  const [data, setData] = useState<AnalyticsLeaderboardResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState(false);
  const [exportNotice, setExportNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetchAnalyticsLeaderboard({
        sort_by: sortBy,
        order,
        tag: tag.trim() || undefined,
        limit: 50,
      });
      setData(res);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }, [sortBy, order, tag]);

  useEffect(() => {
    void load();
  }, [load]);

  async function onExport() {
    setExportBusy(true);
    setExportNotice(null);
    setError(null);
    try {
      await exportAnalyticsLeaderboardCsv({
        sort_by: sortBy,
        order,
        tag: tag.trim() || undefined,
        limit: 50,
      });
      setExportNotice("榜单 CSV 已导出。");
    } catch (err) {
      setError(errText(err));
    } finally {
      setExportBusy(false);
    }
  }

  return (
    <section
      data-testid="analytics-leaderboard"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-medium">Analytics 评分榜</h2>
        <span className="text-[11px] text-slate-500">每只标的最新快照</span>
        <select
          data-testid="leaderboard-sort"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value)}
          aria-label="排行榜排序字段"
          className="rounded border border-slate-300 px-2 py-1 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:bg-white/[0.04]"
        >
          {SORT_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          data-testid="leaderboard-order"
          onClick={() => setOrder((o) => (o === "desc" ? "asc" : "desc"))}
          aria-label="切换排行榜升降序"
          className="rounded border border-slate-300 px-2 py-1 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10"
        >
          {order === "desc" ? "降序 ↓" : "升序 ↑"}
        </button>
        <input
          data-testid="leaderboard-tag"
          value={tag}
          onChange={(e) => setTag(e.target.value)}
          aria-label="自选标签筛选"
          placeholder="自选标签（可选）"
          className="w-36 rounded border border-slate-300 px-2 py-1 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:bg-white/[0.04]"
        />
        <button
          type="button"
          data-testid="leaderboard-refresh"
          aria-label="刷新排行榜"
          onClick={() => void load()}
          disabled={busy}
          className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          {busy ? "加载中…" : "刷新"}
        </button>
        <button
          type="button"
          data-testid="leaderboard-export-csv"
          aria-label="导出榜单 CSV"
          onClick={() => void onExport()}
          disabled={exportBusy}
          className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
        >
          {exportBusy ? "导出中…" : "导出榜单 CSV"}
        </button>
      </div>

      {exportNotice && (
        <p data-testid="leaderboard-export-notice" className="mb-2 text-xs text-emerald-600 dark:text-emerald-400">
          {exportNotice}
        </p>
      )}

      {error && (
        <p data-testid="leaderboard-error" className="mb-2 text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      {data && data.items.length === 0 ? (
        <div data-testid="leaderboard-empty" className="rounded-lg border border-dashed border-slate-200 p-3 text-xs text-slate-500 dark:border-white/10">
          <p>{tag.trim() ? "当前标签筛选下暂无分析快照。" : "暂无分析快照；可在标的详情页生成快照后再查看榜单。"}</p>
          {tag.trim() ? (
            <button
              type="button"
              data-testid="leaderboard-reset-tag"
              onClick={() => setTag("")}
              className="mt-2 rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              清空标签筛选
            </button>
          ) : (
            <Link
              data-testid="leaderboard-empty-cta"
              href="/securities"
              className="mt-2 inline-block rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              前往标的详情生成快照
            </Link>
          )}
        </div>
      ) : data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
          <table data-testid="leaderboard-table" className="w-full text-xs tabular-nums">
            <thead className="text-slate-500">
              <tr>
                <th className="px-2 py-1 text-left whitespace-nowrap">标的</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">趋势评分</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">夏普</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">年化波动率</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">最大回撤</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">Beta</th>
                <th className="px-2 py-1 text-left whitespace-nowrap">截至</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((row) => (
                <tr key={row.symbol} className="border-t border-slate-100 dark:border-white/5">
                  <td className="px-2 py-1 whitespace-nowrap">
                    {row.security_id ? (
                      <Link
                        href={`/securities/${row.security_id}`}
                        className="text-blue-600 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:text-blue-400"
                      >
                        {row.code ?? row.symbol} {row.name ?? ""}
                      </Link>
                    ) : (
                      row.code ?? row.symbol
                    )}
                  </td>
                  <td className={`px-2 py-1 text-right ${signedClass(row.trend_score)}`}>
                    {fmt(row.trend_score)}
                  </td>
                  <td className={`px-2 py-1 text-right ${signedClass(row.sharpe_ratio)}`}>
                    {fmt(row.sharpe_ratio)}
                  </td>
                  <td className="px-2 py-1 text-right">{fmt(row.annualized_volatility_pct)}%</td>
                  <td className="px-2 py-1 text-right text-slate-500">
                    {fmt(row.max_drawdown_pct)}%
                  </td>
                  <td className="px-2 py-1 text-right">{fmt(row.beta, 3)}</td>
                  <td className="px-2 py-1 whitespace-nowrap text-slate-500">{row.as_of_date}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

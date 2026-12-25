"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  fetchSymbolAnalyticsHistory,
  saveSymbolAnalyticsSnapshot,
  type SymbolAnalyticsHistoryResponse,
  type SymbolAnalyticsSnapshot,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmt(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return value.toFixed(digits);
}

function fmtPct(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "--";
  return `${value.toFixed(2)}%`;
}

const ALIGNMENT_LABEL: Record<string, string> = {
  bullish: "多头排列",
  bearish: "空头排列",
  mixed: "均线纠缠",
};

/** Phase W: per-symbol analytics snapshot card (latest metrics + save + history). */
export default function SymbolAnalyticsCard({ securityId }: { securityId: number }) {
  const [history, setHistory] = useState<SymbolAnalyticsHistoryResponse | null>(null);
  const [latest, setLatest] = useState<SymbolAnalyticsSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchSymbolAnalyticsHistory(securityId, 30);
      setHistory(res);
      setLatest(res.items[0] ?? null);
    } catch (err) {
      setError(errText(err));
    } finally {
      setLoading(false);
    }
  }, [securityId]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  async function onSave() {
    setSaving(true);
    setError(null);
    try {
      const snap = await saveSymbolAnalyticsSnapshot(securityId);
      setLatest(snap);
      await loadHistory();
    } catch (err) {
      setError(errText(err));
    } finally {
      setSaving(false);
    }
  }

  const m = latest?.metrics_json;
  const items = history?.items ?? [];

  return (
    <section
      data-testid="symbol-analytics-card"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-medium">分析快照</h2>
        <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-900 dark:text-amber-200">
          研究辅助 · 不构成投资建议
        </span>
        <button
          type="button"
          data-testid="save-analytics-snapshot"
          onClick={() => void onSave()}
          disabled={saving}
          className="ml-auto rounded bg-slate-900 px-3 py-1.5 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {saving ? "保存中…" : "保存当前快照"}
        </button>
      </div>

      {error && (
        <p data-testid="analytics-error" className="mb-2 text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      {loading && !latest && (
        <p data-testid="analytics-loading" className="text-xs text-slate-500">
          加载中…
        </p>
      )}

      {m ? (
        <>
          <p data-testid="analytics-as-of" className="mb-2 text-xs text-slate-500">
            截至 {latest?.as_of_date} · {m.bar_count} 个交易日 · 数据源 {latest?.data_source}
          </p>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
            <Metric label="年化波动率" value={fmtPct(m.annualized_volatility_pct)} />
            <Metric label="Beta" value={fmt(m.beta, 3)} />
            <Metric label="夏普比率" value={fmt(m.sharpe_ratio)} />
            <Metric label="最大回撤" value={fmtPct(m.max_drawdown_pct)} />
            <Metric
              label="均线排列"
              value={m.ma_alignment ? (ALIGNMENT_LABEL[m.ma_alignment] ?? m.ma_alignment) : "--"}
            />
            <Metric label="RSI(14)" value={fmt(m.rsi_14)} />
            <Metric label="布林位置" value={fmt(m.bollinger_position, 3)} />
            <Metric label="趋势评分" value={fmt(m.trend_score)} />
            <Metric label="最新收盘" value={fmt(m.last_close)} />
            <Metric label="MA20" value={fmt(m.ma20)} />
          </div>
          {latest?.notice && (
            <p className="mt-2 text-[11px] text-slate-500">{latest.notice}</p>
          )}
        </>
      ) : (
        !loading && (
          <p data-testid="analytics-empty" className="text-sm text-slate-500">
            暂无分析快照，点击「保存当前快照」基于本地可信日线生成。
          </p>
        )
      )}

      {items.length > 0 && (
        <div className="mt-4">
          <h3 className="mb-1 text-sm font-medium">历史对比（近 {items.length} 条）</h3>
          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
            <table className="w-full text-xs">
              <thead className="text-slate-500">
                <tr>
                  <th className="px-2 py-1 text-left">日期</th>
                  <th className="px-2 py-1 text-right">波动率</th>
                  <th className="px-2 py-1 text-right">夏普</th>
                  <th className="px-2 py-1 text-right">回撤</th>
                  <th className="px-2 py-1 text-right">RSI</th>
                  <th className="px-2 py-1 text-right">趋势分</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {items.map((it) => (
                  <tr key={it.id} className="border-t border-slate-100 dark:border-white/5">
                    <td className="px-2 py-1">{it.as_of_date}</td>
                    <td className="px-2 py-1 text-right">
                      {fmtPct(it.metrics_json.annualized_volatility_pct)}
                    </td>
                    <td className="px-2 py-1 text-right">{fmt(it.metrics_json.sharpe_ratio)}</td>
                    <td className="px-2 py-1 text-right">
                      {fmtPct(it.metrics_json.max_drawdown_pct)}
                    </td>
                    <td className="px-2 py-1 text-right">{fmt(it.metrics_json.rsi_14)}</td>
                    <td className="px-2 py-1 text-right">{fmt(it.metrics_json.trend_score)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-0.5 font-semibold tabular-nums">{value}</div>
    </div>
  );
}

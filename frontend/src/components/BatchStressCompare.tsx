"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  fetchSecurities,
  runBatchStressTest,
  type BatchStressResponse,
  type SecuritySummary,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmt(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(2)}%`;
}

const SCENARIOS = [
  { value: "", label: "全部 4 情景" },
  { value: "equity_crash_20", label: "急跌 -20%" },
  { value: "vol_spike_2x", label: "波动率翻倍" },
  { value: "correlation_to_one", label: "相关性收敛" },
  { value: "liquidity_slippage", label: "高滑点" },
];

/** F03: cross-symbol batch stress comparison summary. */
export default function BatchStressCompare() {
  const [securities, setSecurities] = useState<SecuritySummary[]>([]);
  const [selected, setSelected] = useState<number[]>([]);
  const [scenario, setScenario] = useState("");
  const [sortBy, setSortBy] = useState<"total_return_pct" | "sharpe_ratio" | "max_drawdown_pct">(
    "total_return_pct",
  );
  const [result, setResult] = useState<BatchStressResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchSecurities({ limit: 20 })
      .then((res) => {
        const stocks = res.items.filter((s) => s.security_type === "stock").slice(0, 10);
        setSecurities(stocks);
        setSelected(stocks.slice(0, 3).map((s) => s.security_id));
      })
      .catch(() => setSecurities([]));
  }, []);

  async function onRun() {
    if (selected.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      const res = await runBatchStressTest({
        symbols: selected,
        scenario: scenario ? [scenario] : undefined,
      });
      setResult(res);
    } catch (err) {
      setError(errText(err));
    } finally {
      setBusy(false);
    }
  }

  const rows = result?.rows.map((r) => ({ ...r, scenario: r.scenarios[0] })) ?? [];
  rows.sort((a, b) => {
    const av = a.scenario?.after[sortBy] ?? -Infinity;
    const bv = b.scenario?.after[sortBy] ?? -Infinity;
    return bv - av;
  });

  return (
    <section
      data-testid="batch-stress-compare"
      className="mb-4 rounded-xl border border-slate-200 p-3 dark:border-white/10"
    >
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-medium">多标的压力测试对比</h2>
        <select
          data-testid="batch-stress-scenario"
          value={scenario}
          onChange={(e) => setScenario(e.target.value)}
          className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
        >
          {SCENARIOS.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
        <select
          data-testid="batch-stress-sort"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
          className="rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]"
        >
          <option value="total_return_pct">按收益排序</option>
          <option value="sharpe_ratio">按夏普排序</option>
          <option value="max_drawdown_pct">按回撤排序</option>
        </select>
        <button
          type="button"
          data-testid="batch-stress-run"
          onClick={() => void onRun()}
          disabled={busy || selected.length === 0}
          className="ml-auto rounded bg-slate-900 px-3 py-1 text-xs text-white disabled:opacity-40 dark:bg-slate-100 dark:text-slate-900"
        >
          {busy ? "计算中…" : `对比 ${selected.length} 只标的`}
        </button>
      </div>

      <div className="mb-2 flex flex-wrap gap-1.5">
        {securities.map((s) => {
          const checked = selected.includes(s.security_id);
          return (
            <button
              key={s.security_id}
              type="button"
              data-testid={`batch-stress-symbol-${s.security_id}`}
              onClick={() =>
                setSelected((prev) =>
                  checked
                    ? prev.filter((x) => x !== s.security_id)
                    : prev.length < 20
                      ? [...prev, s.security_id]
                      : prev,
                )
              }
              className={`rounded-full px-2 py-0.5 text-[11px] ${
                checked
                  ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                  : "border border-slate-300 text-slate-500 dark:border-white/10"
              }`}
            >
              {s.code}
            </button>
          );
        })}
      </div>

      {error && (
        <p data-testid="batch-stress-error" className="mb-2 text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
      {result && result.failed > 0 && (
        <p className="mb-2 text-[11px] text-amber-600 dark:text-amber-400">
          {result.failed} 只标的缺数据或计算失败，已跳过。
        </p>
      )}
      {result && rows.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
          <table data-testid="batch-stress-table" className="w-full text-xs tabular-nums">
            <thead className="text-slate-500">
              <tr>
                <th className="px-2 py-1 text-left whitespace-nowrap">标的</th>
                <th className="px-2 py-1 text-left whitespace-nowrap">情景</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">冲击后收益</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">夏普</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">最大回撤</th>
                <th className="px-2 py-1 text-right whitespace-nowrap">VaR95→CVaR95</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.security_id} className="border-t border-slate-100 dark:border-white/5">
                  <td className="px-2 py-1 whitespace-nowrap">
                    {r.code} {r.name}
                  </td>
                  <td className="px-2 py-1 whitespace-nowrap text-slate-500">{r.scenario?.scenario}</td>
                  <td className="px-2 py-1 text-right">{fmt(r.scenario?.after.total_return_pct)}</td>
                  <td className="px-2 py-1 text-right">
                    {r.scenario?.after.sharpe_ratio?.toFixed(2) ?? "—"}
                  </td>
                  <td className="px-2 py-1 text-right">{fmt(r.scenario?.after.max_drawdown_pct)}</td>
                  <td className="px-2 py-1 text-right">
                    {fmt(r.scenario?.after.var_95)} → {fmt(r.scenario?.after.cvar_95)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}


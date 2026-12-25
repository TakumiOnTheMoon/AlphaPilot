"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  exportPortfolioMixCsv,
  mixPortfolioStrategies,
  type BacktestRun,
  type PortfolioMixResponse,
} from "@/lib/api";

function errText(err: unknown): string {
  return err instanceof ApiError ? `${err.code}: ${err.message}` : "unknown error";
}

function fmtPct(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "--";
  return `${value.toFixed(2)}%`;
}

function fmtRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "--";
  return value.toFixed(2);
}

function corrColor(value: number | null): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "#e5e7eb";
  // Blue for negative, white near 0, red for positive (simple, muted).
  const clamped = Math.max(-1, Math.min(1, value));
  if (clamped >= 0) {
    const alpha = clamped * 0.75;
    return `rgba(220, 38, 38, ${alpha.toFixed(2)})`;
  }
  const alpha = -clamped * 0.75;
  return `rgba(37, 99, 235, ${alpha.toFixed(2)})`;
}

const MAX_MIX_RUNS = 5;

/** Phase X Stage 5: multi-strategy weight mixer + correlation matrix (pure simulation). */
export default function StrategyMixPanel({ runs }: { runs: BacktestRun[] }) {
  const [selectedIds, setSelectedIds] = useState<number[]>(() =>
    runs.slice(0, Math.min(3, runs.length)).map((r) => r.id),
  );
  const [weights, setWeights] = useState<Record<number, number>>(() =>
    Object.fromEntries(runs.map((r) => [r.id, 100])),
  );
  const [result, setResult] = useState<PortfolioMixResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const selectedRuns = useMemo(
    () => runs.filter((r) => selectedIds.includes(r.id)),
    [runs, selectedIds],
  );
  const weightSum = selectedRuns.reduce((sum, r) => sum + (weights[r.id] ?? 0), 0);

  function toggleRun(id: number, checked: boolean) {
    setSelectedIds((prev) => {
      if (checked) {
        if (prev.includes(id) || prev.length >= MAX_MIX_RUNS) return prev;
        return [...prev, id];
      }
      return prev.filter((x) => x !== id);
    });
  }

  function setWeight(id: number, value: number) {
    setWeights((prev) => ({ ...prev, [id]: Number.isFinite(value) && value >= 0 ? value : 0 }));
  }

  function equalWeight() {
    setWeights((prev) => {
      const next = { ...prev };
      for (const r of selectedRuns) next[r.id] = 100;
      return next;
    });
  }

  async function onExport() {
    if (weightSum <= 0) {
      setError("请至少为一条已选回测设置大于 0 的权重");
      return;
    }
    setError(null);
    try {
      await exportPortfolioMixCsv({
        items: selectedRuns.map((r) => ({
          strategy: r.strategy_name,
          label: `${r.strategy_name} #${r.id}`,
          weight: weights[r.id] ?? 0,
          run_id: r.id,
        })),
      });
      setNotice("组合报告 CSV 已导出（权重 + 核心指标 + 相关性矩阵）。");
    } catch (err) {
      setError(errText(err));
    }
  }

  // Debounced live recompute whenever selection or weights change.
  useEffect(() => {
    if (selectedRuns.length === 0) {
      setResult(null);
      return;
    }
    if (weightSum <= 0) {
      setResult(null);
      return;
    }
    setBusy(true);
    setError(null);
    const timer = setTimeout(() => {
      void (async () => {
        try {
          const res = await mixPortfolioStrategies({
            items: selectedRuns.map((r) => ({
              strategy: r.strategy_name,
              label: `${r.strategy_name} #${r.id}`,
              weight: weights[r.id] ?? 0,
              run_id: r.id,
            })),
          });
          setResult(res);
        } catch (err) {
          setError(errText(err));
        } finally {
          setBusy(false);
        }
      })();
    }, 250);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIds, weights]);

  const inputClass =
    "w-full rounded border border-slate-300 px-2 py-1 text-xs dark:border-white/10 dark:bg-white/[0.04]";

  return (
    <section
      data-testid="strategy-mix-panel"
      className="mb-6 rounded-xl border border-slate-200 p-4 dark:border-white/10"
    >
      <h2 className="mb-1 text-lg font-medium">多策略组合权重微调器（纯模拟）</h2>
      <p className="mb-3 text-xs text-slate-500">
        勾选已保存回测（1~{MAX_MIX_RUNS} 条），拖动滑块调整权重；权重自动归一化（全零无效）。
        实时计算组合核心指标与子策略相关性矩阵。仅历史模拟，不构成投资建议。
      </p>

      {runs.length === 0 ? (
        <p className="text-sm text-slate-500">暂无可用于组合微调的回测记录。</p>
      ) : (
        <>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <button
              type="button"
              data-testid="mix-equal-weight"
              onClick={() => equalWeight()}
              disabled={selectedRuns.length === 0}
              className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              等权分配
            </button>
            <button
              type="button"
              data-testid="mix-export-csv"
              onClick={() => void onExport()}
              disabled={selectedRuns.length === 0 || weightSum <= 0}
              className="rounded border border-slate-300 px-3 py-1 text-xs hover:bg-slate-100 disabled:opacity-40 dark:border-white/10 dark:hover:bg-white/[0.06]"
            >
              导出组合报告 CSV
            </button>
            <span data-testid="mix-weight-sum" className="text-xs text-slate-500 tabular-nums">
              当前权重和：{weightSum.toFixed(0)}
            </span>
            {weightSum <= 0 && (
              <span data-testid="mix-weight-hint" className="text-xs text-amber-600 dark:text-amber-400">
                请至少为一条已选回测设置大于 0 的权重
              </span>
            )}
            {busy && <span className="text-xs text-slate-500">计算中…</span>}
            {notice && (
              <span data-testid="mix-notice" className="text-xs text-emerald-600 dark:text-emerald-400">
                {notice}
              </span>
            )}
            {error && (
              <span data-testid="mix-error" className="text-xs text-red-600 dark:text-red-400">
                {error}
              </span>
            )}
          </div>

          <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
            <table className="w-full text-xs">
              <thead className="text-slate-500">
                <tr>
                  <th className="px-2 py-1 text-left">选择</th>
                  <th className="px-2 py-1 text-left">回测</th>
                  <th className="px-2 py-1 text-left">权重</th>
                  <th className="px-2 py-1 text-right">归一化%</th>
                </tr>
              </thead>
              <tbody>
                {runs.slice(0, 12).map((r) => {
                  const checked = selectedIds.includes(r.id);
                  const w = weights[r.id] ?? 0;
                  const norm = weightSum > 0 ? (w / weightSum) * 100 : 0;
                  return (
                    <tr key={r.id} className="border-t border-slate-100 dark:border-white/5">
                      <td className="px-2 py-1">
                        <input
                          type="checkbox"
                          data-testid={`mix-select-${r.id}`}
                          checked={checked}
                          onChange={(e) => toggleRun(r.id, e.target.checked)}
                        />
                      </td>
                      <td className="px-2 py-1">
                        #{r.id} {r.strategy_name} · {r.code} {r.name}
                      </td>
                      <td className="px-2 py-1">
                        <input
                          type="range"
                          data-testid={`mix-weight-range-${r.id}`}
                          min={0}
                          max={200}
                          step={5}
                          value={w}
                          disabled={!checked}
                          onChange={(e) => setWeight(r.id, Number(e.target.value))}
                          className="mr-2 align-middle"
                        />
                        <input
                          type="number"
                          data-testid={`mix-weight-input-${r.id}`}
                          value={w}
                          disabled={!checked}
                          onChange={(e) => setWeight(r.id, Number(e.target.value))}
                          className={`${inputClass} inline-block w-16`}
                        />
                      </td>
                      <td className="px-2 py-1 text-right tabular-nums">
                        {checked ? `${norm.toFixed(1)}%` : "--"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {result && (
            <div className="mt-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <MixMetric label="组合总收益" value={fmtPct(result.total_return_pct)} />
                <MixMetric label="年化收益" value={fmtPct(result.annualized_return_pct)} />
                <MixMetric label="夏普比率" value={fmtRatio(result.sharpe_ratio)} />
                <MixMetric label="最大回撤" value={fmtPct(result.max_drawdown_pct)} />
              </div>

              <h3 className="mb-1 mt-4 text-sm font-medium">子策略相关性矩阵</h3>
              <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-white/10">
                <table data-testid="mix-correlation-matrix" className="w-full text-xs">
                  <thead>
                    <tr>
                      <th className="px-2 py-1"></th>
                      {result.correlation_labels.map((lbl) => (
                        <th key={lbl} className="px-2 py-1 text-center">
                          {lbl}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {result.correlation_labels.map((rowLbl) => (
                      <tr key={rowLbl}>
                        <th className="px-2 py-1 text-left text-slate-500">{rowLbl}</th>
                        {result.correlation_labels.map((colLbl) => {
                          const v = result.correlation_matrix[rowLbl]?.[colLbl] ?? null;
                          return (
                            <td
                              key={colLbl}
                              data-testid={`mix-corr-${rowLbl}-${colLbl}`}
                              className="px-2 py-1 text-center tabular-nums"
                              style={{ backgroundColor: corrColor(v) }}
                              title={v === null ? "--" : v.toFixed(3)}
                            >
                              {v === null ? "--" : v.toFixed(2)}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="mt-2 text-[11px] text-slate-500">{result.notice}</p>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function MixMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-200 p-2 dark:border-white/10">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-0.5 font-semibold tabular-nums">{value}</div>
    </div>
  );
}

